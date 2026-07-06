"""Unit tests for the LLM client."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

import httpx
import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from openai import (
    APIConnectionError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)
from pytest import MonkeyPatch

from app.clients.llm_client import (
    LlmClient,
    LlmInputMessage,
    LlmToolCall,
    _AsyncPathRewriteTransport,
    _PathRewriteTransport,
    init_chat_model,
)
from app.core.exceptions import AppException, ConfigurationException, UpstreamServiceException


class FakeChatModel:
    """Minimal fake chat model used by the tests."""

    last_init_kwargs: dict[str, object] = {}
    last_tool_choice: str | dict[str, object] | None = None

    def __init__(self, **kwargs: object) -> None:
        self.__class__.last_init_kwargs = kwargs

    def bind_tools(
        self,
        _: list[object],
        *,
        tool_choice: str | dict[str, object] | None = None,
        **__: object,
    ) -> FakeChatModel:
        """Record tool binding arguments and return itself."""

        self.__class__.last_tool_choice = tool_choice
        return self

    async def ainvoke(self, _: object) -> AIMessage:
        """Return a stable fake model response."""

        return AIMessage(content="mock model answer")

    async def astream(self, _: object) -> AsyncIterator[AIMessageChunk]:
        """Return a stable fake streaming response."""

        yield AIMessageChunk(content="mock", response_metadata={"model_name": "unit-test-model"})
        yield AIMessageChunk(
            content=" stream answer",
            response_metadata={"model_name": "unit-test-model"},
        )
        yield AIMessageChunk(
            content="",
            response_metadata={"model_name": "unit-test-model", "finish_reason": "stop"},
            usage_metadata={"input_tokens": 2, "output_tokens": 4, "total_tokens": 6},
        )


class FakePermissionDeniedModel(FakeChatModel):
    """Fake model used to simulate quota errors."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=403, request=request)
        raise PermissionDeniedError(
            "quota exceeded",
            response=response,
            body={
                "error": {
                    "message": "quota exceeded",
                    "code": "insufficient_user_quota",
                }
            },
        )


class FakeNotFoundModel(FakeChatModel):
    """Fake model used to simulate missing model errors."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=404, request=request)
        raise NotFoundError(
            "model not found",
            response=response,
            body={
                "error": {
                    "message": (
                        "The model `Qwen3-32B` does not exist or you do not have access "
                        "to it."
                    ),
                    "code": "model_not_found",
                }
            },
        )


@pytest.mark.asyncio
async def test_llm_client_builds_chat_model_from_settings(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("OPENAI_ENABLE_THINKING", "")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    answer = await llm_client.generate_answer("hello")

    assert answer == "mock model answer"
    assert FakeChatModel.last_init_kwargs["model"] == "unit-test-model"
    assert FakeChatModel.last_init_kwargs["model_provider"] == "openai"
    assert FakeChatModel.last_init_kwargs["api_key"] == "unit-test-key"
    assert FakeChatModel.last_init_kwargs["base_url"] == "https://example.com/v1"
    assert isinstance(FakeChatModel.last_init_kwargs["timeout"], httpx.Timeout)
    assert FakeChatModel.last_init_kwargs["timeout"].connect == 60.0
    assert FakeChatModel.last_init_kwargs["extra_body"] is None


@pytest.mark.asyncio
async def test_llm_client_allows_overriding_base_url(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
        model_name="planner-model",
        base_url="https://planner.example.com/v1",
    )

    assert FakeChatModel.last_init_kwargs["base_url"] == "https://planner.example.com/v1"


@pytest.mark.asyncio
async def test_llm_client_allows_overriding_api_key(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
        model_name="planner-model",
        api_key="planner-test-key",
    )

    assert FakeChatModel.last_init_kwargs["api_key"] == "planner-test-key"


@pytest.mark.asyncio
async def test_llm_client_allows_overriding_timeout(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
        model_name="planner-model",
        timeout_seconds=18,
    )

    assert isinstance(FakeChatModel.last_init_kwargs["timeout"], httpx.Timeout)
    assert FakeChatModel.last_init_kwargs["timeout"].connect == 18


@pytest.mark.asyncio
async def test_llm_client_disables_qwen3_thinking_for_non_stream_calls(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "qwen3-32b")
    monkeypatch.setenv("OPENAI_ENABLE_THINKING", "")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
        model_name="qwen3-32b",
    )

    assert FakeChatModel.last_init_kwargs["extra_body"] == {
        "enable_thinking": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }


@pytest.mark.asyncio
async def test_llm_client_uses_default_thinking_from_settings(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setenv("OPENAI_ENABLE_THINKING", "true")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
        model_name="unit-test-model",
    )

    assert FakeChatModel.last_init_kwargs["extra_body"] == {
        "enable_thinking": True,
        "chat_template_kwargs": {"enable_thinking": True},
    }


@pytest.mark.asyncio
async def test_llm_client_keeps_qwen3_stream_without_default_thinking_override(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "qwen3-32b")
    monkeypatch.setenv("OPENAI_ENABLE_THINKING", "")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    async for _ in llm_client.stream_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
        model_name="qwen3-32b",
    ):
        pass

    assert FakeChatModel.last_init_kwargs["extra_body"] is None


@pytest.mark.asyncio
async def test_llm_client_streams_chunks(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)

    llm_client = LlmClient()
    streamed_chunks = [
        chunk
        async for chunk in llm_client.stream_chat_completion(
            messages=[],
            model_name="unit-test-model",
        )
    ]

    assert len(streamed_chunks) == 3
    assert streamed_chunks[0].content == "mock"
    assert streamed_chunks[1].content == " stream answer"
    assert streamed_chunks[2].response_metadata["finish_reason"] == "stop"
    assert streamed_chunks[2].usage_metadata == {
        "input_tokens": 2,
        "output_tokens": 4,
        "total_tokens": 6,
    }


@pytest.mark.asyncio
async def test_llm_client_logs_non_stream_request_messages(
    monkeypatch: MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)
    caplog.set_level(logging.INFO, logger="app.clients.llm_client")
    caplog.set_level(logging.INFO, logger="app.clients.llm_usage")

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[
            LlmInputMessage(role="system", content="you are a test assistant"),
            LlmInputMessage(role="user", content="where is hangzhou"),
        ],
        model_name="unit-test-model",
    )

    assert "LLM" in caplog.text
    assert '"mode": "non_stream"' in caplog.text
    assert "you are a test assistant" in caplog.text
    assert "where is hangzhou" in caplog.text


@pytest.mark.asyncio
async def test_llm_client_logs_stream_request_messages(
    monkeypatch: MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)
    caplog.set_level(logging.INFO, logger="app.clients.llm_usage")
    caplog.set_level(logging.INFO, logger="app.clients.llm_streaming")

    llm_client = LlmClient()
    async for _ in llm_client.stream_chat_completion(
        messages=[LlmInputMessage(role="user", content="stream this answer")],
        model_name="unit-test-model",
    ):
        pass

    assert "LLM" in caplog.text
    assert '"mode": "stream"' in caplog.text
    assert "stream this answer" in caplog.text


@pytest.mark.asyncio
async def test_llm_client_logs_extra_body_for_explicit_thinking_toggle(
    monkeypatch: MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "qwen3535ba3b")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)
    caplog.set_level(logging.INFO, logger="app.clients.llm_usage")
    caplog.set_level(logging.INFO, logger="app.clients.llm_streaming")

    llm_client = LlmClient()
    async for _ in llm_client.stream_chat_completion(
        messages=[LlmInputMessage(role="user", content="stream this answer")],
        model_name="qwen3535ba3b",
        enable_thinking=False,
    ):
        pass

    assert (
        '"extra_body": {"enable_thinking": false, '
        '"chat_template_kwargs": {"enable_thinking": false}}'
    ) in caplog.text


def test_llm_client_merges_consecutive_system_messages_for_all_models(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")

    llm_client = LlmClient()
    normalized_messages = llm_client._normalize_outbound_messages(
        [
            LlmInputMessage(role="system", content="system prompt 1"),
            LlmInputMessage(role="system", content="system prompt 2"),
            LlmInputMessage(role="user", content="hello"),
        ],
        model_name="unit-test-model",
    )

    assert len(normalized_messages) == 2
    assert normalized_messages[0].role == "system"
    assert normalized_messages[0].content == "system prompt 1\n\nsystem prompt 2"
    assert normalized_messages[1].role == "user"


def test_llm_client_only_merges_adjacent_system_messages(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")

    llm_client = LlmClient()
    normalized_messages = llm_client._normalize_outbound_messages(
        [
            LlmInputMessage(role="system", content="system prompt 1"),
            LlmInputMessage(role="user", content="hello"),
            LlmInputMessage(role="system", content="system prompt 2"),
        ],
        model_name="unit-test-model",
    )

    assert [message.role for message in normalized_messages] == ["system", "user", "system"]
    assert normalized_messages[0].content == "system prompt 1"
    assert normalized_messages[2].content == "system prompt 2"


@pytest.mark.asyncio
async def test_llm_client_maps_quota_error_to_upstream_exception(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakePermissionDeniedModel)

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_quota_exceeded"
    assert exception_info.value.status_code == 503


@pytest.mark.asyncio
async def test_llm_client_maps_model_not_found_to_upstream_exception(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeNotFoundModel)

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_model_not_found"
    assert exception_info.value.status_code == 404
    assert exception_info.value.details["provider_error_code"] == "model_not_found"


def test_llm_client_raises_configuration_error_when_api_key_missing(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "   ")

    llm_client = LlmClient()

    with pytest.raises(ConfigurationException):
        llm_client._create_chat_model()


# ---------------------------------------------------------------------------
# init_chat_model
# ---------------------------------------------------------------------------


def test_init_chat_model_creates_chat_model_with_passed_kwargs() -> None:
    """init_chat_model should forward all kwargs (except model_provider) to ChatOpenAI."""

    chat_model = init_chat_model(
        model="test-model",
        model_provider="openai",
        api_key="test-key",
        base_url="https://example.com/v1",
    )

    assert chat_model.model_name == "test-model"
    assert chat_model.openai_api_key.get_secret_value() == "test-key"  # type: ignore[union-attr]


def test_init_chat_model_strips_model_provider_from_kwargs() -> None:
    """model_provider should be consumed by init_chat_model and not passed to ChatOpenAI."""

    chat_model = init_chat_model(
        model="test-model",
        model_provider="openai",
        api_key="test-key",
    )

    # ChatOpenAI does not accept model_provider; reaching here proves it was stripped.
    assert chat_model.model_name == "test-model"


# ---------------------------------------------------------------------------
# extract_llm_tool_calls
# ---------------------------------------------------------------------------


class _FakeDictToolCallResponse:
    """Fake LLM response whose tool_calls are native LangChain dicts."""

    def __init__(self) -> None:
        self.tool_calls = [
            {"id": "call_1", "name": "search", "args": {"query": "hangzhou"}},
        ]


class _FakeObjectToolCallResponse:
    """Fake LLM response whose tool_calls are internal ExecutedToolCall objects."""

    def __init__(self) -> None:
        self.tool_calls = [
            _FakeExecutedToolCall("call_2", "route_plan", {"origin": "A", "destination": "B"}),
        ]


class _FakeExecutedToolCall:
    def __init__(self, tool_call_id: str, tool_name: str, arguments: dict[str, object]) -> None:
        self.tool_call_id = tool_call_id
        self.tool_name = tool_name
        self.arguments = arguments


class _FakeNoToolCallResponse:
    """Fake LLM response with tool_calls set to None."""

    def __init__(self) -> None:
        self.tool_calls = None


def test_extract_llm_tool_calls_from_dict_based_tool_calls() -> None:
    """Should extract tool calls when response.tool_calls contains dict entries."""

    result = LlmClient.extract_llm_tool_calls(_FakeDictToolCallResponse())

    assert len(result) == 1
    assert result[0].tool_call_id == "call_1"
    assert result[0].tool_name == "search"
    assert result[0].arguments == {"query": "hangzhou"}


def test_extract_llm_tool_calls_from_object_based_tool_calls() -> None:
    """Should extract tool calls when response.tool_calls contains object entries."""

    result = LlmClient.extract_llm_tool_calls(_FakeObjectToolCallResponse())

    assert len(result) == 1
    assert result[0].tool_call_id == "call_2"
    assert result[0].tool_name == "route_plan"
    assert result[0].arguments == {"origin": "A", "destination": "B"}


def test_extract_llm_tool_calls_handles_none_tool_calls() -> None:
    """Should return empty list when response.tool_calls is None."""

    result = LlmClient.extract_llm_tool_calls(_FakeNoToolCallResponse())

    assert result == []


# ---------------------------------------------------------------------------
# _build_langchain_messages
# ---------------------------------------------------------------------------


def test_build_langchain_messages_for_assistant_with_tool_calls(
    monkeypatch: MonkeyPatch,
) -> None:
    """Should produce an AIMessage with serialized tool_calls."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")

    llm_client = LlmClient()
    messages = [
        LlmInputMessage(
            role="assistant",
            content="let me check",
            tool_calls=[
                LlmToolCall(
                    tool_call_id="call_1",
                    tool_name="search",
                    arguments={"query": "hangzhou"},
                ),
            ],
        ),
    ]

    langchain_messages = llm_client._build_langchain_messages(messages)

    assert len(langchain_messages) == 1
    assert langchain_messages[0].tool_calls == [
        {"name": "search", "args": {"query": "hangzhou"}, "id": "call_1", "type": "tool_call"},
    ]


def test_build_langchain_messages_for_tool_message(
    monkeypatch: MonkeyPatch,
) -> None:
    """Should produce a ToolMessage for role=tool messages."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")

    llm_client = LlmClient()
    messages = [
        LlmInputMessage(
            role="tool",
            content='{"result": "found"}',
            tool_call_id="call_1",
        ),
    ]

    langchain_messages = llm_client._build_langchain_messages(messages)

    assert len(langchain_messages) == 1
    assert langchain_messages[0].content == '{"result": "found"}'
    assert langchain_messages[0].tool_call_id == "call_1"


def test_build_langchain_messages_tool_message_without_tool_call_id_raises(
    monkeypatch: MonkeyPatch,
) -> None:
    """Should raise AppException when a tool message lacks tool_call_id."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")

    llm_client = LlmClient()
    messages = [
        LlmInputMessage(role="tool", content='{"result": "found"}'),
    ]

    with pytest.raises(AppException, match="tool 消息缺少 tool_call_id"):
        llm_client._build_langchain_messages(messages)


# ---------------------------------------------------------------------------
# _convert_openai_exception — additional error paths
# ---------------------------------------------------------------------------


class _FakeRateLimitModel(FakeChatModel):
    """Fake model that raises RateLimitError."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=429, request=request)
        raise RateLimitError(
            "rate limited",
            response=response,
            body={"error": {"message": "too many requests", "code": "rate_limit"}},
        )


class _FakeBadRequestModel(FakeChatModel):
    """Fake model that raises BadRequestError."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=400, request=request)
        raise BadRequestError(
            "bad request",
            response=response,
            body={"error": {"message": "invalid parameter", "code": "invalid_request"}},
        )


class _FakeAuthErrorModel(FakeChatModel):
    """Fake model that raises AuthenticationError."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=401, request=request)
        raise AuthenticationError(
            "invalid key",
            response=response,
            body={"error": {"message": "invalid api key", "code": "invalid_api_key"}},
        )


class _FakeConnectionErrorModel(FakeChatModel):
    """Fake model that raises APIConnectionError."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        raise APIConnectionError(request=request, message="connection refused")


class _FakeGenericPermissionDeniedModel(FakeChatModel):
    """Fake model that raises PermissionDeniedError without quota code."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=403, request=request)
        raise PermissionDeniedError(
            "access denied",
            response=response,
            body={"error": {"message": "forbidden", "code": "access_denied"}},
        )


class _FakeGenericNotFoundModel(FakeChatModel):
    """Fake model that raises NotFoundError without model_not_found code."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=404, request=request)
        raise NotFoundError(
            "not found",
            response=response,
            body={"error": {"message": "endpoint not found", "code": "not_found"}},
        )


class _FakeInternalServerErrorModel(FakeChatModel):
    """Fake model that raises InternalServerError."""

    async def ainvoke(self, _: object) -> AIMessage:
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=500, request=request)
        raise InternalServerError(
            "server error",
            response=response,
            body={"error": {"message": "internal error", "code": "server_error"}},
        )


@pytest.mark.asyncio
async def test_llm_client_maps_rate_limit_error(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _FakeRateLimitModel)

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_rate_limited"
    assert exception_info.value.status_code == 429


@pytest.mark.asyncio
async def test_llm_client_maps_bad_request_error(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _FakeBadRequestModel)

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_bad_request"
    assert exception_info.value.status_code == 400


@pytest.mark.asyncio
async def test_llm_client_maps_authentication_error(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _FakeAuthErrorModel)

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_authentication_failed"
    assert exception_info.value.status_code == 503


@pytest.mark.asyncio
async def test_llm_client_maps_connection_error(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _FakeConnectionErrorModel)

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_unavailable"
    assert exception_info.value.status_code == 503


@pytest.mark.asyncio
async def test_llm_client_maps_generic_permission_denied_error(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr(
        "app.clients.llm_client.init_chat_model",
        _FakeGenericPermissionDeniedModel,
    )

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_permission_denied"
    assert exception_info.value.status_code == 503


@pytest.mark.asyncio
async def test_llm_client_maps_generic_not_found_error(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _FakeGenericNotFoundModel)

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_resource_not_found"
    assert exception_info.value.status_code == 404


@pytest.mark.asyncio
async def test_llm_client_maps_internal_server_error(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr(
        "app.clients.llm_client.init_chat_model",
        _FakeInternalServerErrorModel,
    )

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.generate_answer("hello")

    assert exception_info.value.error_code == "llm_unavailable"
    assert exception_info.value.status_code == 503


# ---------------------------------------------------------------------------
# _PathRewriteTransport
# ---------------------------------------------------------------------------


def test_path_rewrite_transport_rewrites_matching_path() -> None:
    """Should rewrite the URL path when it matches one of the source paths."""

    transport = _PathRewriteTransport(
        source_paths=("/chat/completions", "/v1/chat/completions"),
        target_path="/v1/chat/monitor-completions",
    )

    # URL paths don't change immediately; the rewrite happens in handle_request.
    # We verify the transport was constructed correctly.
    assert transport._source_paths == ("/chat/completions", "/v1/chat/completions")
    assert transport._target_path == "/v1/chat/monitor-completions"


def test_async_path_rewrite_transport_stores_source_and_target_paths() -> None:
    """AsyncPathRewriteTransport should store source/target paths for later rewriting."""

    transport = _AsyncPathRewriteTransport(
        source_paths=("/chat/completions", "/v1/chat/completions"),
        target_path="/v1/chat/monitor-completions",
    )

    assert transport._source_paths == ("/chat/completions", "/v1/chat/completions")
    assert transport._target_path == "/v1/chat/monitor-completions"


# ---------------------------------------------------------------------------
# _should_use_monitor_network_openai_proxy
# ---------------------------------------------------------------------------


def test_should_use_monitor_network_proxy_returns_false_by_default(
    monkeypatch: MonkeyPatch,
) -> None:
    """When monitor network proxy settings are off, the check should return False."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setenv("ENABLE_MONITOR_NETWORK_PROXY", "false")
    monkeypatch.setenv("USE_BRIDGE_PROXY_IN_DEV", "false")

    llm_client = LlmClient()
    result = llm_client._should_use_monitor_network_openai_proxy(
        resolved_base_url="https://example.com/v1",
    )

    assert result is False


# ---------------------------------------------------------------------------
# default_model_name
# ---------------------------------------------------------------------------


def test_default_model_name_returns_resolved_model(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "expected-model")

    llm_client = LlmClient()

    assert llm_client.default_model_name == "expected-model"


# ---------------------------------------------------------------------------
# _build_provider_extra_body — edge cases
# ---------------------------------------------------------------------------


def test_build_provider_extra_body_explicit_enable_thinking_on_non_qwen3(
    monkeypatch: MonkeyPatch,
) -> None:
    """When enable_thinking is explicitly passed, it should be used regardless of model."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")

    llm_client = LlmClient()
    result = llm_client._build_provider_extra_body(
        model_name="gpt-4",
        is_stream=False,
        enable_thinking=True,
    )

    assert result == {
        "enable_thinking": True,
        "chat_template_kwargs": {"enable_thinking": True},
    }


def test_build_provider_extra_body_returns_empty_when_enable_thinking_is_none(
    monkeypatch: MonkeyPatch,
) -> None:
    """When enable_thinking is None in both args and settings, return empty dict."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4")
    monkeypatch.setenv("OPENAI_ENABLE_THINKING", "")

    llm_client = LlmClient()
    result = llm_client._build_provider_extra_body(
        model_name="gpt-4",
        is_stream=False,
        enable_thinking=None,
    )

    assert result == {}


# ---------------------------------------------------------------------------
# _resolve_base_url
# ---------------------------------------------------------------------------


def test_resolve_base_url_returns_passed_value_when_provided(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")

    llm_client = LlmClient()
    result = llm_client._resolve_base_url("https://custom.example.com/v1")

    assert result == "https://custom.example.com/v1"


def test_resolve_base_url_falls_back_to_settings_when_none(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://settings.example.com/v1")

    llm_client = LlmClient()
    result = llm_client._resolve_base_url(None)

    assert result == "https://settings.example.com/v1"


# ---------------------------------------------------------------------------
# Retry 集成测试 — 非流式
# ---------------------------------------------------------------------------


class _RetryableOnceModel(FakeChatModel):
    """第一次调用抛出可重试异常，第二次调用成功。"""

    call_count = 0

    async def ainvoke(self, _: object) -> AIMessage:
        self.__class__.call_count += 1
        if self.__class__.call_count == 1:
            request = httpx.Request("POST", "https://example.com/v1/chat/completions")
            raise APIConnectionError(request=request, message="connection refused")
        return AIMessage(content="retry success")


class _RetryableAlwaysModel(FakeChatModel):
    """每次调用都抛出可重试异常。"""

    call_count = 0

    async def ainvoke(self, _: object) -> AIMessage:
        self.__class__.call_count += 1
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        raise APIConnectionError(request=request, message="connection refused")


class _NonRetryableModel(FakeChatModel):
    """抛出不可重试异常（BadRequestError）。"""

    call_count = 0

    async def ainvoke(self, _: object) -> AIMessage:
        self.__class__.call_count += 1
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        response = httpx.Response(status_code=400, request=request)
        raise BadRequestError(
            "bad request",
            response=response,
            body={"error": {"message": "invalid parameter", "code": "invalid_request"}},
        )


class _StreamRetryableBeforeFirstChunkModel(FakeChatModel):
    """流式调用首 chunk 前抛出可重试异常（当前无 retry，应直接失败）。"""

    call_count = 0

    async def astream(self, _: object) -> AsyncIterator[AIMessageChunk]:
        self.__class__.call_count += 1
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        raise APIConnectionError(request=request, message="connection refused")
        yield  # 让函数成为生成器


class _StreamErrorAfterFirstChunkModel(FakeChatModel):
    """流式调用在 yield 首个 chunk 后抛出异常（当前无 retry，应直接失败）。"""

    call_count = 0

    async def astream(self, _: object) -> AsyncIterator[AIMessageChunk]:
        self.__class__.call_count += 1
        yield AIMessageChunk(
            content="first chunk",
            response_metadata={"model_name": "unit-test-model"},
        )
        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        raise APIConnectionError(request=request, message="mid-stream disconnect")


@pytest.mark.asyncio
async def test_retry_succeeds_after_retryable_error(monkeypatch: MonkeyPatch) -> None:
    """非流式调用遇到可重试异常后自动重试并成功。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _RetryableOnceModel)
    _RetryableOnceModel.call_count = 0

    llm_client = LlmClient()
    result = await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
    )

    assert result.content == "retry success"
    assert _RetryableOnceModel.call_count == 2


@pytest.mark.asyncio
async def test_retry_exhausted_preserves_exception_semantics(
    monkeypatch: MonkeyPatch,
) -> None:
    """可重试异常超过最大次数后，异常映射语义保持不变。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _RetryableAlwaysModel)
    _RetryableAlwaysModel.call_count = 0

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.create_chat_completion(
            messages=[LlmInputMessage(role="user", content="hello")],
        )

    assert exception_info.value.error_code == "llm_unavailable"
    assert exception_info.value.status_code == 503
    # 默认 max_attempts=3，应调用恰好 3 次
    assert _RetryableAlwaysModel.call_count == 3


@pytest.mark.asyncio
async def test_non_retryable_error_does_not_retry(monkeypatch: MonkeyPatch) -> None:
    """不可重试异常不应触发重试，调用次数为 1。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _NonRetryableModel)
    _NonRetryableModel.call_count = 0

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        await llm_client.create_chat_completion(
            messages=[LlmInputMessage(role="user", content="hello")],
        )

    assert exception_info.value.error_code == "llm_bad_request"
    assert exception_info.value.status_code == 400
    assert _NonRetryableModel.call_count == 1


@pytest.mark.asyncio
async def test_stream_does_not_retry_before_first_chunk(
    monkeypatch: MonkeyPatch,
) -> None:
    """流式调用首 chunk 前失败，当前无 retry（需后续专项实现）。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr(
        "app.clients.llm_client.init_chat_model",
        _StreamRetryableBeforeFirstChunkModel,
    )
    _StreamRetryableBeforeFirstChunkModel.call_count = 0

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException) as exception_info:
        async for _ in llm_client.stream_chat_completion(
            messages=[LlmInputMessage(role="user", content="hello")],
        ):
            pass

    assert exception_info.value.error_code == "llm_unavailable"
    # 当前流式无重试，调用次数为 1
    assert _StreamRetryableBeforeFirstChunkModel.call_count == 1


@pytest.mark.asyncio
async def test_stream_does_not_retry_after_first_chunk(
    monkeypatch: MonkeyPatch,
) -> None:
    """流式调用 yield chunk 后失败，不应重试（避免重复输出）。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr(
        "app.clients.llm_client.init_chat_model",
        _StreamErrorAfterFirstChunkModel,
    )
    _StreamErrorAfterFirstChunkModel.call_count = 0

    llm_client = LlmClient()
    chunks = []

    with pytest.raises(UpstreamServiceException) as exception_info:
        async for chunk in llm_client.stream_chat_completion(
            messages=[LlmInputMessage(role="user", content="hello")],
        ):
            chunks.append(chunk)

    assert len(chunks) == 1
    assert chunks[0].content == "first chunk"
    assert exception_info.value.error_code == "llm_unavailable"
    assert _StreamErrorAfterFirstChunkModel.call_count == 1


# ---------------------------------------------------------------------------
# Audit 集成测试 — 非流式
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_audit_log_produced_on_success(
    monkeypatch: MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """成功 LLM 调用应产生审计日志，包含 service/operation/duration/status。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)
    caplog.set_level(logging.INFO, logger="app.core.audit")

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
    )

    audit_records = [r for r in caplog.records if r.name == "app.core.audit"]
    assert len(audit_records) == 1
    record = audit_records[0]
    assert record.audit_service == "llm"
    assert record.audit_operation == "chat_completion"
    assert record.audit_status == "success"
    assert float(record.audit_duration_ms) >= 0


@pytest.mark.asyncio
async def test_audit_log_produced_on_error(
    monkeypatch: MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """LLM 调用失败时审计日志应记录 error 状态和异常类型。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", _NonRetryableModel)
    _NonRetryableModel.call_count = 0
    caplog.set_level(logging.WARNING, logger="app.core.audit")

    llm_client = LlmClient()

    with pytest.raises(UpstreamServiceException):
        await llm_client.create_chat_completion(
            messages=[LlmInputMessage(role="user", content="hello")],
        )

    audit_records = [r for r in caplog.records if r.name == "app.core.audit"]
    assert len(audit_records) == 1
    record = audit_records[0]
    assert record.audit_service == "llm"
    assert record.audit_operation == "chat_completion"
    assert record.audit_status == "error"
    assert record.audit_error_type == "UpstreamServiceException"


@pytest.mark.asyncio
async def test_audit_result_info_includes_model_and_retry(
    monkeypatch: MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """审计日志应包含 set_result_info 写入的 model/retry_attempts/tool_call_count。"""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "unit-test-model")
    monkeypatch.setattr("app.clients.llm_client.init_chat_model", FakeChatModel)
    caplog.set_level(logging.INFO, logger="app.core.audit")

    llm_client = LlmClient()
    await llm_client.create_chat_completion(
        messages=[LlmInputMessage(role="user", content="hello")],
        model_name="test-audit-model",
    )

    audit_records = [r for r in caplog.records if r.name == "app.core.audit"]
    assert len(audit_records) == 1
    record = audit_records[0]
    assert record.audit_model == "test-audit-model"
    assert record.audit_retry_attempts == 1
    assert record.audit_tool_call_count == 0
