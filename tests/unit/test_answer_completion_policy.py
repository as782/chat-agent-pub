"""Answer completion policy 单元测试。"""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessageChunk

from app.agent.answering.completion_policy import StreamingAnswerCompletionPolicy
from app.agent.core.state import ChatExecutionRequest, PreparedContext
from app.clients.llm_client import LlmInputMessage
from app.core.exceptions import AppException


class _FakeRunnable:
    def __init__(self, chunks: list[AIMessageChunk]) -> None:
        self._chunks = chunks

    async def astream(self, messages: list[object], config=None):
        del messages, config
        for chunk in self._chunks:
            yield chunk


class _FakeLlmClient:
    def __init__(self, chunks: list[AIMessageChunk]) -> None:
        self._chunks = chunks
        self.built_messages: list[object] | None = None

    def _build_langchain_messages(self, messages: list[object], model_name: str | None):
        del model_name
        self.built_messages = list(messages)
        return list(messages)

    def create_runnable(self, **kwargs: object) -> _FakeRunnable:
        del kwargs
        return _FakeRunnable(self._chunks)


class _FakeSettings:
    resolved_openai_api_key_value = "test-key"
    resolved_openai_base_url = "https://example.invalid"
    openai_timeout_seconds = 30


def _build_execution_request() -> ChatExecutionRequest:
    return ChatExecutionRequest(
        session_id="session-001",
        need_session_memory=False,
        latest_user_message="你好",
        input_messages=[LlmInputMessage(role="user", content="你好")],
        model_name="test-model",
        requested_tool_names=None,
        tool_choice=None,
    )


@pytest.mark.asyncio
async def test_streaming_answer_completion_policy_merges_chunks() -> None:
    policy = StreamingAnswerCompletionPolicy(
        llm_client=_FakeLlmClient(
            [
                AIMessageChunk(content="第一段"),
                AIMessageChunk(content="第二段"),
            ]
        ),
        settings=_FakeSettings(),
    )

    result = await policy.generate_completion(
        prepared_context=PreparedContext(
            messages=[LlmInputMessage(role="user", content="你好")],
            used_session_memory=False,
        ),
        execution_request=_build_execution_request(),
        config=None,
    )

    assert result.content == "第一段第二段"


@pytest.mark.asyncio
async def test_streaming_answer_completion_policy_accepts_reasoning_only_response() -> None:
    policy = StreamingAnswerCompletionPolicy(
        llm_client=_FakeLlmClient(
            [
                AIMessageChunk(
                    content="",
                    additional_kwargs={"reasoning_content": "先分析"},
                )
            ]
        ),
        settings=_FakeSettings(),
    )

    result = await policy.generate_completion(
        prepared_context=PreparedContext(messages=[], used_session_memory=False),
        execution_request=_build_execution_request(),
        config=None,
    )

    assert result.additional_kwargs["reasoning_content"] == "先分析"


@pytest.mark.asyncio
async def test_streaming_answer_completion_policy_rejects_empty_response() -> None:
    policy = StreamingAnswerCompletionPolicy(
        llm_client=_FakeLlmClient([AIMessageChunk(content="")]),
        settings=_FakeSettings(),
    )

    with pytest.raises(AppException) as exc_info:
        await policy.generate_completion(
            prepared_context=PreparedContext(messages=[], used_session_memory=False),
            execution_request=_build_execution_request(),
            config=None,
        )

    assert exc_info.value.error_code == "invalid_llm_response"
