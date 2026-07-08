"""上下文构建工具。

负责组装最终发送给模型的消息列表，并提供安全的 token 估算与上下文截断能力。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.agent.answering.message_utils import (
    estimate_messages_tokens,
    truncate_text_to_token_budget,
)
from app.agent.context.constants import (
    MAX_EXECUTOR_RESULTS_TOKENS,
    MAX_KNOWLEDGE_CONTEXT_TOKENS,
    MAX_MCP_CONTEXT_TOKENS,
    MAX_MEMORY_SUMMARY_TOKENS,
    MAX_PROMPT_TOKENS,
    MAX_REPORT_CONTEXT_TOKENS,
    MAX_ROUTE_CONTEXT_TOKENS,
    MAX_SCHEDULED_REPORT_CONTEXT_TOKENS,  # noqa: F401 - re-exported for test access
    MAX_SERVICE_CONTEXT_TOKENS,
    MAX_TRAFFIC_CONTEXT_TOKENS,
    MIN_TRUNCATED_MESSAGE_TOKENS,  # noqa: F401 - re-exported for test access
)
from app.agent.context.history_assembler import (
    assemble_context_with_session_memory,
    drop_overlapped_recent_suffix,
)
from app.agent.context.knowledge_assembler import build_internal_system_messages
from app.agent.context.messages import build_current_datetime_context
from app.agent.context.token_budget import enforce_prompt_token_budget
from app.agent.core.history import MAX_CONTEXT_TURNS, limit_messages_to_recent_turns
from app.agent.core.state import PreparedContext
from app.clients.llm_client import LlmInputMessage


@dataclass
class _TruncatedContexts:
    """截断后的上下文字段集合。"""

    executor_results_context: str | None
    memory_summary: str | None
    knowledge_context: str | None
    route_context: str | None
    mcp_context: str | None
    traffic_context: str | None
    service_context: str | None
    report_context: str | None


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
        """构造内部注入的 system 消息（委托至 knowledge_assembler）。"""
        return build_internal_system_messages(
            answer_instruction=answer_instruction,
            current_datetime_context=current_datetime_context,
            executor_results_context=executor_results_context,
            memory_summary=memory_summary,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
        )

    @staticmethod
    def _enforce_prompt_token_budget(
        messages: Sequence[LlmInputMessage],
        *,
        model_name: str | None,
        max_tokens: int = MAX_PROMPT_TOKENS,
    ) -> list[LlmInputMessage]:
        """在分块截断之后，对整个 prompt 再做最后一层预算保护（委托至 token_budget）。"""
        return enforce_prompt_token_budget(
            messages,
            model_name=model_name,
            max_tokens=max_tokens,
        )

    @staticmethod
    def _apply_context_truncation(
        *,
        executor_results_context: str | None,
        memory_summary: str | None,
        knowledge_context: str | None,
        route_context: str | None,
        mcp_context: str | None,
        traffic_context: str | None,
        service_context: str | None,
        report_context: str | None,
        report_context_max_tokens: int = MAX_REPORT_CONTEXT_TOKENS,
    ) -> _TruncatedContexts:
        """对所有上下文字段执行 token 预算截断。"""
        return _TruncatedContexts(
            executor_results_context=truncate_text_to_token_budget(
                executor_results_context,
                max_tokens=MAX_EXECUTOR_RESULTS_TOKENS,
                label="执行节点结果",
            ),
            memory_summary=truncate_text_to_token_budget(
                memory_summary,
                max_tokens=MAX_MEMORY_SUMMARY_TOKENS,
                label="会话记忆",
            ),
            knowledge_context=truncate_text_to_token_budget(
                knowledge_context,
                max_tokens=MAX_KNOWLEDGE_CONTEXT_TOKENS,
                label="知识库上下文",
            ),
            route_context=truncate_text_to_token_budget(
                route_context,
                max_tokens=MAX_ROUTE_CONTEXT_TOKENS,
                label="路线规划上下文",
            ),
            mcp_context=truncate_text_to_token_budget(
                mcp_context,
                max_tokens=MAX_MCP_CONTEXT_TOKENS,
                label="MCP 上下文",
            ),
            traffic_context=truncate_text_to_token_budget(
                traffic_context,
                max_tokens=MAX_TRAFFIC_CONTEXT_TOKENS,
                label="路况上下文",
            ),
            service_context=truncate_text_to_token_budget(
                service_context,
                max_tokens=MAX_SERVICE_CONTEXT_TOKENS,
                label="服务区上下文",
            ),
            report_context=truncate_text_to_token_budget(
                report_context,
                max_tokens=report_context_max_tokens,
                label="report_content",
            ),
        )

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
        truncated = self._apply_context_truncation(
            executor_results_context=executor_results_context,
            memory_summary=memory_summary,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
            report_context_max_tokens=report_context_max_tokens,
        )

        internal_system_messages = self._build_internal_system_messages(
            answer_instruction=answer_instruction,
            current_datetime_context=build_current_datetime_context(),
            executor_results_context=truncated.executor_results_context,
            memory_summary=truncated.memory_summary if need_session_memory else None,
            knowledge_context=truncated.knowledge_context,
            route_context=truncated.route_context,
            mcp_context=truncated.mcp_context,
            traffic_context=truncated.traffic_context,
            service_context=truncated.service_context,
            report_context=truncated.report_context,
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
                knowledge_context=truncated.knowledge_context,
                route_context=truncated.route_context,
                mcp_context=truncated.mcp_context,
                traffic_context=truncated.traffic_context,
                service_context=truncated.service_context,
                report_context=truncated.report_context,
                answer_instruction=answer_instruction,
                executor_results_context=truncated.executor_results_context,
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
            memory_summary=truncated.memory_summary,
            max_turns=max_turns,
            model_name=model_name,
            knowledge_context=truncated.knowledge_context,
            route_context=truncated.route_context,
            mcp_context=truncated.mcp_context,
            traffic_context=truncated.traffic_context,
            service_context=truncated.service_context,
            report_context=truncated.report_context,
            answer_instruction=answer_instruction,
            executor_results_context=truncated.executor_results_context,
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
        """构建启用会话记忆时的上下文（委托至 history_assembler）。"""
        return assemble_context_with_session_memory(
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
            enforce_prompt_token_budget=self._enforce_prompt_token_budget,
        )

    @staticmethod
    def _drop_overlapped_recent_suffix(
        *,
        recent_messages: Sequence[LlmInputMessage],
        input_messages: Sequence[LlmInputMessage],
    ) -> list[LlmInputMessage]:
        """移除会话历史尾部重复消息（委托至 history_assembler）。"""
        return drop_overlapped_recent_suffix(
            recent_messages=recent_messages,
            input_messages=input_messages,
        )
