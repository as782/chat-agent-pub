"""Prompt token 预算保护。

在整个 prompt 组装完成后提供最后一层 token 预算兜底截断。
"""

from __future__ import annotations

from collections.abc import Sequence

from app.agent.answering.message_utils import (
    _estimate_text_tokens_locally,
    estimate_messages_tokens,
    truncate_text_to_token_budget,
)
from app.agent.context.constants import MAX_PROMPT_TOKENS, MIN_TRUNCATED_MESSAGE_TOKENS
from app.clients.llm_client import LlmInputMessage


def enforce_prompt_token_budget(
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
