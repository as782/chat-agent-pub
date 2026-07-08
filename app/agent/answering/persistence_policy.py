"""AnswerNode 持久化与结果组装策略。"""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.messages import AIMessage

from app.agent.core.state import ChatTurnResult
from app.persistence.message_repo import MessageRepository
from app.tools.registry import ExecutedToolCall


class AnswerPersistencePolicy:
    """负责回答结果持久化与 ChatTurnResult 组装。"""

    def __init__(
        self,
        *,
        message_repository: MessageRepository,
        generate_identifier: Callable[[], str],
    ) -> None:
        self._message_repository = message_repository
        self._generate_identifier = generate_identifier

    async def persist_assistant_tool_calls(
        self,
        *,
        session_id: str,
        completion_result: AIMessage,
        extract_message_text: Callable[[AIMessage], str],
        serialize_tool_calls: Callable[[AIMessage], list[dict[str, object]]],
    ) -> None:
        """持久化助手的工具调用消息。"""

        if not completion_result.tool_calls:
            return

        await self._message_repository.create(
            message_id=self._generate_identifier(),
            session_id=session_id,
            role="assistant",
            content=extract_message_text(completion_result),
            message_metadata={
                "tool_calls": serialize_tool_calls(completion_result),
            },
        )

    async def persist_completion_result(
        self,
        *,
        session_id: str,
        completion_result: AIMessage,
        executed_tool_calls: list[ExecutedToolCall],
        used_session_memory: bool,
        extract_message_text: Callable[[AIMessage], str],
        extract_reasoning_text: Callable[[AIMessage], str | None],
        serialize_tool_calls: Callable[[AIMessage], list[dict[str, object]]],
    ) -> ChatTurnResult:
        """持久化最终回答并返回结构化 ChatTurnResult。"""

        await self._message_repository.create(
            message_id=self._generate_identifier(),
            session_id=session_id,
            role="assistant",
            content=extract_message_text(completion_result),
            message_metadata={
                "tool_calls": serialize_tool_calls(completion_result),
                "response_metadata": completion_result.response_metadata,
                "usage_metadata": completion_result.usage_metadata,
            },
        )

        usage_metadata = completion_result.usage_metadata or {}
        response_metadata = completion_result.response_metadata or {}
        prompt_tokens = int(usage_metadata.get("input_tokens") or 0)
        completion_tokens = int(usage_metadata.get("output_tokens") or 0)
        total_tokens = int(
            usage_metadata.get("total_tokens") or (prompt_tokens + completion_tokens)
        )
        return ChatTurnResult(
            session_id=session_id,
            content=extract_message_text(completion_result),
            model_name=str(
                response_metadata.get("model_name") or response_metadata.get("model") or ""
            ),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            finish_reason=str(
                response_metadata.get("finish_reason")
                or ("tool_calls" if completion_result.tool_calls else "stop")
            ),
            route="answer",
            reasoning_content=extract_reasoning_text(completion_result),
            tool_calls=list(executed_tool_calls),
            used_session_memory=used_session_memory,
        )
