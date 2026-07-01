"""上下文构建工具。

负责组装最终发送给模型的消息列表，并提供安全的 token 估算与上下文截断能力。
"""

from __future__ import annotations

from collections.abc import Sequence

from app.agent import context_messages
from app.agent.answering.message_utils import (
    _estimate_text_tokens_locally,
    estimate_messages_tokens,
    truncate_text_to_token_budget,
)
from app.agent.history_utils import MAX_CONTEXT_TURNS, limit_messages_to_recent_turns
from app.agent.prompts import (
    MEMORY_SUMMARY_PROMPT_PREFIX,
)
from app.agent.state import PreparedContext
from app.clients.llm_client import LlmInputMessage

# 当前本地 qwen3535ba3b 的 SGLang 服务虽然配置了 262144 上下文窗口，
# 但业务侧保守控制在 80k 内，给输出、工具轮次、估算误差和并发显存留余量。
MAX_PROMPT_TOKENS = 80_000

# 路线规划上下文包含路线、服务区、管制、收费站和拥堵明细，高峰期容易膨胀。
MAX_ROUTE_CONTEXT_TOKENS = 25_000

# 路况上下文可能按多条道路展开，每条道路又包含拥堵、管制、收费站等事件。
MAX_TRAFFIC_CONTEXT_TOKENS = 25_000

# 普通意图被分类/兜底进入 report 时，先使用较保守的 report_content 预算。
MAX_REPORT_CONTEXT_TOKENS = 30_000

# 明确 scheduled_route=report 时，用户通常需要全网/全省报表，允许更完整的上下文。
MAX_SCHEDULED_REPORT_CONTEXT_TOKENS = 80_000

# 执行节点结果只保留组织最终回答所需的 compact 信息，避免和专用上下文重复。
MAX_EXECUTOR_RESULTS_TOKENS = 8_000

# MCP、知识库、服务区、会话记忆属于辅助上下文，避免挤占 route/traffic/report 预算。
MAX_MCP_CONTEXT_TOKENS = 10_000
MAX_KNOWLEDGE_CONTEXT_TOKENS = 10_000
MAX_SERVICE_CONTEXT_TOKENS = 10_000
MAX_MEMORY_SUMMARY_TOKENS = 8_000

# 整体 prompt 兜底压缩时，每条被截断的非 user 消息至少保留这部分上下文。
MIN_TRUNCATED_MESSAGE_TOKENS = 512

_TRUNCATION_NOTICE_TEMPLATE = (
    "\n\n[系统提示：{label} 数据量较大，后续明细已省略；"
    "请基于已保留的统计、重点异常和代表性明细回答，不要编造被省略的数据。]"
)


class ContextBuilder:
    """Build the final prompt context for the current turn."""

    @staticmethod
    def _split_system_messages(
        messages: Sequence[LlmInputMessage],
    ) -> tuple[list[LlmInputMessage], list[LlmInputMessage]]:
        """Split system and non-system messages."""

        system_messages = [message for message in messages if message.role == "system"]
        non_system_messages = [message for message in messages if message.role != "system"]
        return system_messages, non_system_messages

    @staticmethod
    def _build_internal_system_messages(
        *,
        answer_instruction: str | None,
        current_datetime_context: str | None,
        executor_results_context: str | None,
        memory_summary: str | None,
        knowledge_context: str | None,
        route_context: str | None,
        mcp_context: str | None,
        traffic_context: str | None,
        service_context: str | None,
        report_context: str | None,
    ) -> list[LlmInputMessage]:
        """Construct internally injected system messages."""

        system_messages: list[LlmInputMessage] = []
        if answer_instruction:
            system_messages.append(LlmInputMessage(role="system", content=answer_instruction))
        if current_datetime_context:
            system_messages.append(LlmInputMessage(role="system", content=current_datetime_context))
        if executor_results_context:
            system_messages.append(
                LlmInputMessage(role="system", content=executor_results_context)
            )
        if memory_summary:
            system_messages.append(
                LlmInputMessage(
                    role="system",
                    content=f"{MEMORY_SUMMARY_PROMPT_PREFIX}{memory_summary}",
                )
            )
        if knowledge_context:
            system_messages.append(LlmInputMessage(role="system", content=knowledge_context))
        if route_context:
            system_messages.append(LlmInputMessage(role="system", content=route_context))
        if mcp_context:
            system_messages.append(LlmInputMessage(role="system", content=mcp_context))
        if traffic_context:
            system_messages.append(LlmInputMessage(role="system", content=traffic_context))
        if service_context:
            system_messages.append(LlmInputMessage(role="system", content=service_context))
        if report_context:
            system_messages.append(LlmInputMessage(role="system", content=report_context))
        return system_messages

    @staticmethod
    def _enforce_prompt_token_budget(
        messages: Sequence[LlmInputMessage],
        *,
        model_name: str | None,
        max_tokens: int = MAX_PROMPT_TOKENS,
    ) -> list[LlmInputMessage]:
        """在分块截断之后，对整个 prompt 再做最后一层预算保护。"""

        fitted_messages = list(messages)
        current_tokens = estimate_messages_tokens(fitted_messages, model_name=model_name)
        if current_tokens <= max_tokens:
            return fitted_messages

        for _ in range(len(fitted_messages) * 2):
            current_tokens = estimate_messages_tokens(fitted_messages, model_name=model_name)
            if current_tokens <= max_tokens:
                break

            candidates: list[tuple[int, int]] = []
            for index, message in enumerate(fitted_messages):
                if message.role == "user":
                    continue
                message_tokens = _estimate_text_tokens_locally(message.content)
                if message_tokens > MIN_TRUNCATED_MESSAGE_TOKENS:
                    candidates.append((message_tokens, index))

            if not candidates:
                break

            message_tokens, index = max(candidates)
            overflow_tokens = current_tokens - max_tokens
            next_budget = max(
                MIN_TRUNCATED_MESSAGE_TOKENS,
                message_tokens - overflow_tokens - 1_000,
            )
            message = fitted_messages[index]
            fitted_messages[index] = LlmInputMessage(
                role=message.role,
                content=truncate_text_to_token_budget(
                    message.content,
                    max_tokens=next_budget,
                    label="整体上下文",
                )
                or "",
                name=message.name,
                tool_call_id=message.tool_call_id,
                tool_calls=message.tool_calls,
            )

        return fitted_messages

    def build_context(
        self,
        *,
        input_messages: Sequence[LlmInputMessage],
        recent_messages: Sequence[LlmInputMessage],
        memory_summary: str | None,
        need_session_memory: bool,
        max_turns: int = MAX_CONTEXT_TURNS,
        model_name: str | None = None,
        answer_instruction: str | None = None,
        executor_results_context: str | None = None,
        knowledge_context: str | None = None,
        route_context: str | None = None,
        mcp_context: str | None = None,
        traffic_context: str | None = None,
        service_context: str | None = None,
        report_context: str | None = None,
        report_context_max_tokens: int = MAX_REPORT_CONTEXT_TOKENS,
    ) -> PreparedContext:
        """构建当前轮次最终发送给模型的上下文消息。"""

        executor_results_context = truncate_text_to_token_budget(
            executor_results_context,
            max_tokens=MAX_EXECUTOR_RESULTS_TOKENS,
            label="执行节点结果",
        )
        memory_summary = truncate_text_to_token_budget(
            memory_summary,
            max_tokens=MAX_MEMORY_SUMMARY_TOKENS,
            label="会话记忆",
        )
        knowledge_context = truncate_text_to_token_budget(
            knowledge_context,
            max_tokens=MAX_KNOWLEDGE_CONTEXT_TOKENS,
            label="知识库上下文",
        )
        route_context = truncate_text_to_token_budget(
            route_context,
            max_tokens=MAX_ROUTE_CONTEXT_TOKENS,
            label="路线规划上下文",
        )
        mcp_context = truncate_text_to_token_budget(
            mcp_context,
            max_tokens=MAX_MCP_CONTEXT_TOKENS,
            label="MCP 上下文",
        )
        traffic_context = truncate_text_to_token_budget(
            traffic_context,
            max_tokens=MAX_TRAFFIC_CONTEXT_TOKENS,
            label="路况上下文",
        )
        service_context = truncate_text_to_token_budget(
            service_context,
            max_tokens=MAX_SERVICE_CONTEXT_TOKENS,
            label="服务区上下文",
        )
        report_context = truncate_text_to_token_budget(
            report_context,
            max_tokens=report_context_max_tokens,
            label="report_content",
        )

        internal_system_messages = self._build_internal_system_messages(
            answer_instruction=answer_instruction,
            current_datetime_context=context_messages.build_current_datetime_context(),
            executor_results_context=executor_results_context,
            memory_summary=memory_summary if need_session_memory else None,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
        )
        input_system_messages, input_non_system_messages = self._split_system_messages(
            input_messages
        )

        if not need_session_memory:
            return self._build_context_without_session_memory(
                internal_system_messages=internal_system_messages,
                input_system_messages=input_system_messages,
                input_non_system_messages=input_non_system_messages,
                max_turns=max_turns,
                model_name=model_name,
                knowledge_context=knowledge_context,
                route_context=route_context,
                mcp_context=mcp_context,
                traffic_context=traffic_context,
                service_context=service_context,
                report_context=report_context,
                answer_instruction=answer_instruction,
                executor_results_context=executor_results_context,
            )

        recent_system_messages, recent_non_system_messages = self._split_system_messages(
            recent_messages
        )

        return self._build_context_with_session_memory(
            internal_system_messages=internal_system_messages,
            input_system_messages=input_system_messages,
            input_non_system_messages=input_non_system_messages,
            recent_system_messages=recent_system_messages,
            recent_non_system_messages=recent_non_system_messages,
            memory_summary=memory_summary,
            max_turns=max_turns,
            model_name=model_name,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
            answer_instruction=answer_instruction,
            executor_results_context=executor_results_context,
        )

    def _build_context_without_session_memory(
        self,
        *,
        internal_system_messages: Sequence[LlmInputMessage],
        input_system_messages: Sequence[LlmInputMessage],
        input_non_system_messages: Sequence[LlmInputMessage],
        max_turns: int,
        model_name: str | None,
        knowledge_context: str | None,
        route_context: str | None,
        mcp_context: str | None,
        traffic_context: str | None,
        service_context: str | None,
        report_context: str | None,
        answer_instruction: str | None,
        executor_results_context: str | None,
    ) -> PreparedContext:
        """Build prompt context when session memory is disabled."""

        context_messages = [
            *internal_system_messages,
            *input_system_messages,
            *input_non_system_messages,
        ]
        context_messages = limit_messages_to_recent_turns(
            context_messages,
            max_turns=max_turns,
        )
        context_messages = self._enforce_prompt_token_budget(
            context_messages,
            model_name=model_name,
        )
        return PreparedContext(
            messages=context_messages,
            used_session_memory=False,
            estimated_prompt_tokens=estimate_messages_tokens(
                context_messages,
                model_name=model_name,
            ),
            memory_summary=None,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
            answer_instruction=answer_instruction,
            executor_results_context=executor_results_context,
        )

    def _build_context_with_session_memory(
        self,
        *,
        internal_system_messages: Sequence[LlmInputMessage],
        input_system_messages: Sequence[LlmInputMessage],
        input_non_system_messages: Sequence[LlmInputMessage],
        recent_system_messages: Sequence[LlmInputMessage],
        recent_non_system_messages: Sequence[LlmInputMessage],
        memory_summary: str | None,
        max_turns: int,
        model_name: str | None,
        knowledge_context: str | None,
        route_context: str | None,
        mcp_context: str | None,
        traffic_context: str | None,
        service_context: str | None,
        report_context: str | None,
        answer_instruction: str | None,
        executor_results_context: str | None,
    ) -> PreparedContext:
        """Build prompt context when session memory is enabled."""

        # Keep history system messages before non-system ones and remove duplicate suffixes.
        deduplicated_recent_messages = self._drop_overlapped_recent_suffix(
            recent_messages=recent_non_system_messages,
            input_messages=input_non_system_messages,
        )
        context_messages = [
            *internal_system_messages,
            *input_system_messages,
            *recent_system_messages,
            *deduplicated_recent_messages,
            *input_non_system_messages,
        ]
        context_messages = limit_messages_to_recent_turns(
            context_messages,
            max_turns=max_turns,
        )
        context_messages = self._enforce_prompt_token_budget(
            context_messages,
            model_name=model_name,
        )
        return PreparedContext(
            messages=context_messages,
            used_session_memory=bool(
                memory_summary or recent_system_messages or deduplicated_recent_messages
            ),
            estimated_prompt_tokens=estimate_messages_tokens(
                context_messages,
                model_name=model_name,
            ),
            memory_summary=memory_summary,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
            answer_instruction=answer_instruction,
            executor_results_context=executor_results_context,
        )

    def _drop_overlapped_recent_suffix(
        self,
        *,
        recent_messages: Sequence[LlmInputMessage],
        input_messages: Sequence[LlmInputMessage],
    ) -> list[LlmInputMessage]:
        """Remove duplicated suffix messages from session history."""

        overlap_size = min(len(recent_messages), len(input_messages))
        while overlap_size > 0:
            if list(recent_messages[-overlap_size:]) == list(input_messages[-overlap_size:]):
                return list(recent_messages[:-overlap_size])
            overlap_size -= 1
        return list(recent_messages)
