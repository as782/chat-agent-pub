"""OpenAI 兼容 SSE 流式响应构造器。

负责将 LangChain 增量块转换为 OpenAI 兼容的 SSE chunk 事件。
"""

from __future__ import annotations

from datetime import UTC, datetime
from json import dumps
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessageChunk


def _remove_none_values(payload: object) -> object:
    """递归移除负载中的空值字段。"""

    if isinstance(payload, dict):
        return {
            key: _remove_none_values(value)
            for key, value in payload.items()
            if value is not None
        }
    if isinstance(payload, list):
        return [_remove_none_values(item) for item in payload]
    return payload


def _format_payload(payload: dict[str, object]) -> str:
    """将字典负载转换为 SSE 文本格式。"""

    compact_payload = _remove_none_values(payload)
    return f"data: {dumps(compact_payload, ensure_ascii=False)}\n\n"


def build_stream_error_payload(message: str, error_code: str, details: object | None = None) -> str:
    """构造流式错误事件，避免客户端因连接中断直接报 aborted。"""

    return _format_payload(
        {
            "error": {
                "message": message,
                "type": "stream_error",
                "code": error_code,
                "details": details or None,
            }
        }
    )


class _OpenAIStreamChunkBuilder:
    """OpenAI SSE 事件构造器。"""

    default_model_name: str
    response_id: str = ""
    created_at: int = 0
    resolved_model_name: str = ""
    has_emitted_finish: bool = False
    saw_tool_call_chunk: bool = False
    reasoning_tag_open: bool = False

    def __init__(self, *, default_model_name: str) -> None:
        self.default_model_name = default_model_name
        self.response_id = f"chatcmpl-{uuid4().hex}"
        self.created_at = int(datetime.now(UTC).timestamp())
        self.resolved_model_name = default_model_name

    def consume_chunk(
        self,
        chunk: AIMessageChunk,
        *,
        role: str = "assistant",
        include_finish_reason: bool = True,
    ) -> list[str]:
        """将 LangChain 增量块转换为一个或多个 OpenAI 兼容 chunk。"""

        response_metadata = chunk.response_metadata or {}
        model_name = response_metadata.get("model_name") or response_metadata.get("model")
        if model_name:
            self.resolved_model_name = model_name

        payloads: list[str] = []
        # 提取内容增量
        content_delta = ""
        reasoning_delta = ""
        if isinstance(chunk.content, str):
            content_delta = chunk.content
        elif isinstance(chunk.content, list):
            for part in chunk.content:
                if isinstance(part, dict) and part.get("type") == "text":
                    content_delta += part.get("text", "")

        additional_kwargs = chunk.additional_kwargs or {}
        if isinstance(additional_kwargs.get("reasoning_content"), str):
            reasoning_delta = additional_kwargs["reasoning_content"]

        finish_reason = response_metadata.get("finish_reason")
        if finish_reason is None and chunk.tool_calls:
             finish_reason = "tool_calls"

        rendered_content_delta = self._build_rendered_content_delta(
            reasoning_delta=reasoning_delta,
            content_delta=content_delta,
            should_close_reasoning=bool(chunk.tool_call_chunks or finish_reason),
        )

        if rendered_content_delta or reasoning_delta or chunk.tool_call_chunks:
            delta: dict[str, object] = {"role": role}

            if rendered_content_delta:
                delta["content"] = rendered_content_delta

            if chunk.tool_call_chunks:
                self.saw_tool_call_chunk = True
                delta["tool_calls"] = [
                    self._build_stream_tool_call_payload(index, tc_chunk)
                    for index, tc_chunk in enumerate(chunk.tool_call_chunks)
                ]

            payloads.append(
                _format_payload(
                    {
                        "id": self.response_id,
                        "object": "chat.completion.chunk",
                        "created": self.created_at,
                        "model": self.resolved_model_name,
                        "choices": [
                            {
                                "index": 0,
                                "delta": delta,
                                "finish_reason": None,
                            }
                        ],
                    }
                )
            )

        if include_finish_reason and finish_reason:
            payloads.append(self._build_finish_payload(finish_reason))

        return payloads

    def finalize(self, finish_reason: str | None = None) -> list[str]:
        """在流结束时补齐结束事件和 [DONE]。"""

        payloads: list[str] = []
        if self.reasoning_tag_open:
            payloads.append(self._build_content_payload("</think>"))
            self.reasoning_tag_open = False
        if not self.has_emitted_finish:
            payloads.append(
                self._build_finish_payload(
                    finish_reason or ("tool_calls" if self.saw_tool_call_chunk else "stop")
                )
            )
        payloads.append("data: [DONE]\n\n")
        return payloads

    def _build_finish_payload(self, finish_reason: str) -> str:
        """构造结束 chunk。"""

        self.has_emitted_finish = True
        return _format_payload(
            {
                "id": self.response_id,
                "object": "chat.completion.chunk",
                "created": self.created_at,
                "model": self.resolved_model_name,
                "choices": [
                    {
                        "index": 0,
                        "delta": {},
                        "finish_reason": finish_reason,
                    }
                ],
            }
        )

    def _build_content_payload(self, content: str, *, role: str = "assistant") -> str:
        """构造只包含 content 增量的 chunk。"""

        return _format_payload(
            {
                "id": self.response_id,
                "object": "chat.completion.chunk",
                "created": self.created_at,
                "model": self.resolved_model_name,
                "choices": [
                    {
                        "index": 0,
                        "delta": {
                            "role": role,
                            "content": content,
                        },
                        "finish_reason": None,
                    }
                ],
            }
        )

    def _build_rendered_content_delta(
        self,
        *,
        reasoning_delta: str,
        content_delta: str,
        should_close_reasoning: bool,
    ) -> str:
        """将 reasoning_content 同步折叠到 content 可视化增量中。"""

        rendered_parts: list[str] = []

        if reasoning_delta:
            if not self.reasoning_tag_open:
                rendered_parts.append("<think>")
                self.reasoning_tag_open = True
            rendered_parts.append(reasoning_delta)

        if self.reasoning_tag_open and (content_delta or should_close_reasoning):
            rendered_parts.append("</think>")
            self.reasoning_tag_open = False

        if content_delta:
            rendered_parts.append(content_delta)

        return "".join(rendered_parts)

    @staticmethod
    def _build_stream_tool_call_payload(
        index: int,
        tool_call_chunk: dict[str, Any],
    ) -> dict[str, object]:
        """构造单个流式工具调用片段。"""

        function_payload: dict[str, object] = {}
        if tool_call_chunk.get("name") is not None:
            function_payload["name"] = tool_call_chunk["name"]
        if tool_call_chunk.get("args") is not None:
            function_payload["arguments"] = tool_call_chunk["args"]

        return _remove_none_values(
            {
                "index": tool_call_chunk.get("index", index),
                "id": tool_call_chunk.get("id"),
                "type": "function",
                "function": function_payload or None,
            }
        )
