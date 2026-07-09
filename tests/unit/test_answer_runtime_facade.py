from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.agent.answering.runtime_facade import AnswerRuntimeFacade
from app.agent.core.state import ChatExecutionRequest, ChatTurnResult


class _FakePersistencePolicy:
    def __init__(self) -> None:
        self.persist_completion_calls: list[dict[str, object]] = []
        self.persist_tool_call_calls: list[dict[str, object]] = []

    async def persist_completion_result(self, **kwargs: object) -> ChatTurnResult:
        self.persist_completion_calls.append(dict(kwargs))
        return ChatTurnResult(
            session_id=str(kwargs["session_id"]),
            content="done",
            model_name="test-model",
            prompt_tokens=1,
            completion_tokens=1,
            total_tokens=2,
            finish_reason="stop",
            route="answer",
        )

    async def persist_assistant_tool_calls(self, **kwargs: object) -> None:
        self.persist_tool_call_calls.append(dict(kwargs))


def _build_facade(policy: _FakePersistencePolicy) -> AnswerRuntimeFacade:
    return AnswerRuntimeFacade(
        persistence_policy=policy,
        fallback_model_name="fallback-model",
        extract_message_text=lambda message: str(message.content),
        extract_reasoning_text=lambda message: None,
        serialize_tool_calls=lambda message: [{"name": "tool"}],
    )


def test_answer_runtime_facade_builds_execution_request_with_fallback_model() -> None:
    facade = _build_facade(_FakePersistencePolicy())

    request = facade.build_execution_request_from_state(
        {
            "session_id": "session-1",
            "latest_user_message": "你好",
            "input_messages": [],
            "need_session_memory": False,
        }
    )

    assert isinstance(request, ChatExecutionRequest)
    assert request.model_name == "fallback-model"
    assert request.latest_user_message == "你好"


@pytest.mark.asyncio
async def test_answer_runtime_facade_persist_stream_result_uses_empty_tool_calls() -> None:
    policy = _FakePersistencePolicy()
    facade = _build_facade(policy)

    result = await facade.persist_stream_result(
        session_id="session-2",
        completion_result=AIMessage(content="stream result"),
        used_session_memory=False,
    )

    assert result.content == "done"
    assert policy.persist_completion_calls[0]["executed_tool_calls"] == []


@pytest.mark.asyncio
async def test_answer_runtime_facade_persists_assistant_tool_calls() -> None:
    policy = _FakePersistencePolicy()
    facade = _build_facade(policy)

    await facade.persist_assistant_tool_calls(
        session_id="session-3",
        completion_result=AIMessage(content="tool call result"),
    )

    assert policy.persist_tool_call_calls[0]["session_id"] == "session-3"
