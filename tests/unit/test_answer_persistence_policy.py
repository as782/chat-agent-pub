"""Answer persistence policy 单元测试。"""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.agent.answering.persistence_policy import AnswerPersistencePolicy
from app.tools.registry import ExecutedToolCall


class _FakeMessageRepository:
    def __init__(self) -> None:
        self.created: list[dict[str, object]] = []

    async def create(self, **kwargs: object) -> None:
        self.created.append(dict(kwargs))


@pytest.mark.asyncio
async def test_answer_persistence_policy_persists_tool_calls_message() -> None:
    repository = _FakeMessageRepository()
    policy = AnswerPersistencePolicy(
        message_repository=repository,
        generate_identifier=lambda: "message-001",
    )
    message = AIMessage(
        content="调用工具",
        tool_calls=[{"id": "call-1", "name": "calculator", "args": {"expression": "1+1"}}],
    )

    await policy.persist_assistant_tool_calls(
        session_id="session-001",
        completion_result=message,
        extract_message_text=lambda msg: str(msg.content),
        serialize_tool_calls=lambda msg: [{"tool_call_id": "call-1"}],
    )

    assert repository.created == [
        {
            "message_id": "message-001",
            "session_id": "session-001",
            "role": "assistant",
            "content": "调用工具",
            "message_metadata": {"tool_calls": [{"tool_call_id": "call-1"}]},
        }
    ]


@pytest.mark.asyncio
async def test_answer_persistence_policy_persists_completion_and_builds_result() -> None:
    repository = _FakeMessageRepository()
    policy = AnswerPersistencePolicy(
        message_repository=repository,
        generate_identifier=lambda: "message-002",
    )
    completion_result = AIMessage(
        content="最终回答",
        response_metadata={"finish_reason": "stop", "model_name": "test-model"},
        usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
    )

    result = await policy.persist_completion_result(
        session_id="session-002",
        completion_result=completion_result,
        executed_tool_calls=[
            ExecutedToolCall(
                tool_call_id="call-2",
                tool_name="calculator",
                arguments={"expression": "1+1"},
                output="2",
            )
        ],
        used_session_memory=True,
        extract_message_text=lambda msg: str(msg.content),
        extract_reasoning_text=lambda msg: "推理内容",
        serialize_tool_calls=lambda msg: [],
    )

    assert repository.created[0]["message_id"] == "message-002"
    assert result.content == "最终回答"
    assert result.model_name == "test-model"
    assert result.total_tokens == 15
    assert result.reasoning_content == "推理内容"
    assert result.tool_calls[0].tool_name == "calculator"
    assert result.used_session_memory is True
