"""历史上下文装配。

负责会话记忆启用时的历史轮次截断、去重和上下文组装。
"""

from __future__ import annotations

from collections.abc import Sequence

from app.agent.answering.message_utils import estimate_messages_tokens
from app.agent.core.history import limit_messages_to_recent_turns
from app.agent.core.state import PreparedContext
from app.clients.llm_client import LlmInputMessage


def assemble_context_with_session_memory(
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
    enforce_prompt_token_budget,
) -> PreparedContext:
    """构建启用会话记忆时的上下文消息。"""
    deduplicated_recent_messages = drop_overlapped_recent_suffix(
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
    context_messages = enforce_prompt_token_budget(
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


def drop_overlapped_recent_suffix(
    *,
    recent_messages: Sequence[LlmInputMessage],
    input_messages: Sequence[LlmInputMessage],
) -> list[LlmInputMessage]:
    """移除会话历史尾部重复消息。"""
    overlap_size = min(len(recent_messages), len(input_messages))
    while overlap_size > 0:
        if list(recent_messages[-overlap_size:]) == list(input_messages[-overlap_size:]):
            return list(recent_messages[:-overlap_size])
        overlap_size -= 1
    return list(recent_messages)
