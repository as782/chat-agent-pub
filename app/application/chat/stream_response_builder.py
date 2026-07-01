"""LangGraph 流式事件到 OpenAI-compatible SSE 的构建器。"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field, replace
from time import perf_counter
from typing import Any

from langchain_core.messages import AIMessageChunk

from app.agent.state import ChatTurnResult

GRAPH_NODE_NAMES = {
    "planner_node",
    "argument_node",
    "scheduler_node",
    "router_node",
    "route_node",
    "tool_node",
    "ragflow_node",
    "mcp_node",
    "traffic_node",
    "service_node",
    "report_node",
    "answer_node",
    "memory_node",
}
USER_VISIBLE_STREAM_NODES = {"answer_node"}
ROOT_GRAPH_RUNNABLE_NAME = "LangGraph"
STREAM_NODE_ROLE_MAPPING = {
    "answer_node": "assistant",
    "tool_node": "assistant",
}


@dataclass(slots=True)
class GraphStreamState:
    """封装图流式处理过程中的中间状态。"""

    first_payload_duration_ms: float | None = None
    final_result: ChatTurnResult | None = None
    checkpoint_payload: dict[str, object] | None = None
    has_emitted_payload: bool = False
    emitted_content: str = ""
    active_node_stack: list[str] = field(default_factory=list)
    visited_nodes: list[str] = field(default_factory=list)
    tool_round_chunks: list[AIMessageChunk] = field(default_factory=list)


class StreamResponseBuilder:
    """负责将 LangGraph stream event 转换为 OpenAI-compatible SSE payload。"""

    @staticmethod
    def resolve_chunk_finish_reason(chunk: AIMessageChunk) -> str | None:
        """从增量块中解析结束原因。"""

        response_metadata = chunk.response_metadata or {}
        finish_reason = response_metadata.get("finish_reason")
        if isinstance(finish_reason, str) and finish_reason:
            return finish_reason
        if chunk.tool_calls:
            return "tool_calls"
        return None

    @staticmethod
    def filter_tool_round_chunk_for_tool_calls(
        chunk: AIMessageChunk,
    ) -> AIMessageChunk | None:
        """tool_calls 轮次仅输出工具调用结构与结束信号。"""

        response_metadata = chunk.response_metadata or {}
        finish_reason = response_metadata.get("finish_reason")
        has_tool_payload = bool(chunk.tool_call_chunks or chunk.tool_calls)
        if not has_tool_payload and finish_reason != "tool_calls":
            return None
        if not has_tool_payload or not chunk.content:
            return chunk
        return chunk.model_copy(update={"content": ""})

    @staticmethod
    def enter_graph_node(stream_state: GraphStreamState, runnable_name: str) -> None:
        """记录进入图节点的事件。"""

        stream_state.active_node_stack.append(runnable_name)
        if runnable_name not in stream_state.visited_nodes:
            stream_state.visited_nodes.append(runnable_name)

    @staticmethod
    def exit_graph_node(stream_state: GraphStreamState, runnable_name: str) -> None:
        """记录离开图节点的事件。"""

        if stream_state.active_node_stack and stream_state.active_node_stack[-1] == runnable_name:
            stream_state.active_node_stack.pop()
            return
        if runnable_name in stream_state.active_node_stack:
            stream_state.active_node_stack.remove(runnable_name)

    @staticmethod
    def get_current_graph_node(stream_state: GraphStreamState) -> str | None:
        """获取当前活跃的图节点。"""

        return stream_state.active_node_stack[-1] if stream_state.active_node_stack else None

    def flush_tool_round_chunks(
        self,
        stream_state: GraphStreamState,
        *,
        tool_calls_only: bool,
    ) -> list[AIMessageChunk]:
        """刷新当前 tool_node 轮次中缓冲的 chunk。"""

        if not stream_state.tool_round_chunks:
            return []

        if tool_calls_only:
            chunks_to_emit = [
                filtered_chunk
                for buffered_chunk in stream_state.tool_round_chunks
                if (
                    filtered_chunk := self.filter_tool_round_chunk_for_tool_calls(buffered_chunk)
                )
                is not None
            ]
        else:
            chunks_to_emit = list(stream_state.tool_round_chunks)
        stream_state.tool_round_chunks.clear()
        return chunks_to_emit

    def collect_chunks_from_stream_event(
        self,
        *,
        stream_state: GraphStreamState,
        current_node: str | None,
        event: dict[str, Any],
    ) -> list[AIMessageChunk]:
        """根据单个 LangGraph 事件提取需要对外输出的 chunk。"""

        if event["event"] != "on_chat_model_stream":
            return []

        chunk = event["data"]["chunk"]
        if not isinstance(chunk, AIMessageChunk):
            return []

        if current_node == "tool_node":
            stream_state.tool_round_chunks.append(chunk)
            finish_reason = self.resolve_chunk_finish_reason(chunk)
            if finish_reason is None:
                return []
            return self.flush_tool_round_chunks(
                stream_state,
                tool_calls_only=finish_reason == "tool_calls",
            )

        if current_node in USER_VISIBLE_STREAM_NODES:
            return [chunk]
        return []

    @staticmethod
    def resolve_stream_chunk_role(current_node: str | None) -> str:
        """根据当前图节点解析对外流式 chunk 的消息角色。"""

        return STREAM_NODE_ROLE_MAPPING.get(current_node or "", "assistant")

    @staticmethod
    def extract_chunk_text(chunk: AIMessageChunk) -> str:
        """把流式 chunk 的内容归一化为纯文本。"""

        if isinstance(chunk.content, str):
            return chunk.content
        if isinstance(chunk.content, list):
            text_parts: list[str] = []
            for part in chunk.content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text_parts.append(str(part.get("text", "")))
                else:
                    text_parts.append(str(part))
            return "".join(text_parts)
        return str(chunk.content or "")

    async def emit_stream_payloads(
        self,
        *,
        stream_state: GraphStreamState,
        request_start_time: float,
        chunk_builder: Any,
        chunks: list[AIMessageChunk],
        role: str,
        track_emitted_content: bool = False,
        include_finish_reason: bool = True,
    ) -> AsyncIterator[str]:
        """把 chunk 列表统一转换为 OpenAI-compatible SSE。"""

        for emit_chunk in chunks:
            if track_emitted_content:
                stream_state.emitted_content += self.extract_chunk_text(emit_chunk)
            for payload in chunk_builder.consume_chunk(
                emit_chunk,
                role=role,
                include_finish_reason=include_finish_reason,
            ):
                if stream_state.first_payload_duration_ms is None:
                    stream_state.first_payload_duration_ms = (
                        perf_counter() - request_start_time
                    ) * 1000
                stream_state.has_emitted_payload = True
                yield payload

    def capture_graph_completion(
        self,
        stream_state: GraphStreamState,
        *,
        output: object,
    ) -> None:
        """从根图输出中提取最终结果与 checkpoint。"""

        if not isinstance(output, Mapping):
            return

        final_result = output.get("final_result")
        normalized_final_result = self.coerce_chat_turn_result(final_result)
        if normalized_final_result is not None:
            stream_state.final_result = normalized_final_result

        checkpoint_payload = output.get("checkpoint_payload")
        if isinstance(checkpoint_payload, dict):
            stream_state.checkpoint_payload = checkpoint_payload

    @classmethod
    def coerce_chat_turn_result(cls, value: object) -> ChatTurnResult | None:
        """Normalize graph outputs that may serialize `ChatTurnResult` into a plain dict."""

        if isinstance(value, ChatTurnResult):
            return replace(
                value,
                content=cls.sanitize_network_report_content(value.content),
            )
        if not isinstance(value, Mapping):
            return None

        content = value.get("content")
        model_name = value.get("model_name")
        finish_reason = value.get("finish_reason")
        if not isinstance(content, str) or not content.strip():
            return None

        try:
            prompt_tokens = int(value.get("prompt_tokens") or 0)
            completion_tokens = int(value.get("completion_tokens") or 0)
            total_tokens = int(value.get("total_tokens") or (prompt_tokens + completion_tokens))
        except (TypeError, ValueError):
            return None

        return ChatTurnResult(
            session_id=str(value.get("session_id") or ""),
            content=cls.sanitize_network_report_content(content),
            model_name=str(model_name or ""),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason=str(finish_reason or "stop"),
            route=str(value.get("route") or "answer"),
            reasoning_content=(
                str(value["reasoning_content"])
                if isinstance(value.get("reasoning_content"), str)
                and str(value.get("reasoning_content")).strip()
                else None
            ),
            tool_calls=[],
            used_session_memory=bool(value.get("used_session_memory")),
        )

    @staticmethod
    def sanitize_network_report_content(content: str) -> str:
        """去除路网播报回答中可能重复出现的总结前缀。"""

        normalized_content = content.strip()
        for prefix in (
            "AI播报总结：",
            "AI播报总结:",
            "播报总结：",
            "播报总结:",
            "总结：",
            "总结:",
        ):
            if normalized_content.startswith(prefix):
                normalized_content = normalized_content[len(prefix) :].lstrip()
        return normalized_content

    async def emit_final_result_payload_if_needed(
        self,
        *,
        stream_state: GraphStreamState,
        request_start_time: float,
        chunk_builder: object,
    ) -> AsyncIterator[str]:
        """在流结束时，把 final_result 中尚未发出的尾部内容补发出来。"""

        final_result = stream_state.final_result
        if final_result is None:
            return

        final_content = str(final_result.content or "")
        if not final_content:
            return

        emitted_content = stream_state.emitted_content
        if emitted_content and final_content.startswith(emitted_content):
            payload_content = final_content[len(emitted_content) :]
        elif emitted_content:
            payload_content = self.extract_final_result_suffix_for_stream(
                final_content=final_content,
                emitted_content=emitted_content,
            )
            if payload_content is None:
                return
        elif not stream_state.has_emitted_payload:
            payload_content = final_content
        else:
            return

        if not payload_content:
            return

        if stream_state.first_payload_duration_ms is None:
            stream_state.first_payload_duration_ms = (
                perf_counter() - request_start_time
            ) * 1000
        stream_state.has_emitted_payload = True
        yield chunk_builder._build_content_payload(payload_content)

    @staticmethod
    def extract_final_result_suffix_for_stream(
        *,
        final_content: str,
        emitted_content: str,
    ) -> str | None:
        """处理 final_result 比已流式输出多出播报前缀的报表回答。"""

        for prefix in (
            "AI播报总结：",
            "AI播报总结:",
            "播报总结：",
            "播报总结:",
        ):
            if not final_content.startswith(prefix):
                continue
            stripped_content = final_content[len(prefix) :].lstrip("\n")
            if stripped_content.startswith(emitted_content):
                return stripped_content[len(emitted_content) :]
        return None
