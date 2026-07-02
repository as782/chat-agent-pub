"""Unit tests for the OpenAI compatibility service."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk

from app.agent.state import ChatTurnResult
from app.core.exceptions import AppException
from app.schemas.openai_compat import (
    OpenAIChatMessage,
    OpenAITextContentPart,
)
from app.services.openai_compat_service import OpenAICompatService


def test_build_chat_completion_response_wraps_reasoning_content_in_think_tags() -> None:
    service = OpenAICompatService()

    response = service.build_chat_completion_response(
        ChatTurnResult(
            session_id="session-001",
            content="final answer",
            model_name="qwen-compatible-model",
            prompt_tokens=12,
            completion_tokens=8,
            total_tokens=20,
            finish_reason="stop",
            route="answer",
            reasoning_content="thinking trace",
        )
    )

    assert response.choices[0].message.content == "<think>thinking trace</think>final answer"
    assert not hasattr(response.choices[0].message, "reasoning_content")


def test_stream_chunk_builder_includes_think_wrapper_without_reasoning_delta() -> None:
    service = OpenAICompatService()
    builder = service.create_stream_chunk_builder(default_model_name="test-model")

    payloads = builder.consume_chunk(
        AIMessageChunk(
            content="",
            additional_kwargs={"reasoning_content": "first thought"},
            response_metadata={"model_name": "test-model"},
        )
    )

    assert len(payloads) == 1
    assert '"content": "<think>first thought"' in payloads[0]
    assert '"reasoning_content"' not in payloads[0]


def test_stream_chunk_builder_closes_think_tag_before_answer_content() -> None:
    service = OpenAICompatService()
    builder = service.create_stream_chunk_builder(default_model_name="test-model")

    builder.consume_chunk(
        AIMessageChunk(
            content="",
            additional_kwargs={"reasoning_content": "first thought"},
            response_metadata={"model_name": "test-model"},
        )
    )
    payloads = builder.consume_chunk(
        AIMessageChunk(
            content="final answer",
            response_metadata={"model_name": "test-model"},
        )
    )

    assert len(payloads) == 1
    assert '"content": "</think>final answer"' in payloads[0]
    assert '"reasoning_content"' not in payloads[0]


def test_stream_chunk_builder_closes_think_tag_before_finish_when_reasoning_only() -> None:
    service = OpenAICompatService()
    builder = service.create_stream_chunk_builder(default_model_name="test-model")

    builder.consume_chunk(
        AIMessageChunk(
            content="",
            additional_kwargs={"reasoning_content": "first thought"},
            response_metadata={"model_name": "test-model"},
        )
    )
    payloads = builder.finalize()

    assert '"content": "</think>"' in payloads[0]
    assert '"finish_reason": "stop"' in payloads[1]


def test_build_chat_completion_response_reads_reasoning_content_from_ai_message() -> None:
    service = OpenAICompatService()

    response = service.build_chat_completion_response(
        AIMessage(
            content="final answer",
            additional_kwargs={"reasoning_content": "model thinking"},
            response_metadata={"model_name": "qwen-compatible-model", "finish_reason": "stop"},
            usage_metadata={"input_tokens": 12, "output_tokens": 8, "total_tokens": 20},
        )
    )

    assert response.choices[0].message.content == "<think>model thinking</think>final answer"
    assert not hasattr(response.choices[0].message, "reasoning_content")


# ---------------------------------------------------------------------------
# _normalize_message_content
# ---------------------------------------------------------------------------


def test_normalize_message_content_handles_string() -> None:
    message = OpenAIChatMessage(role="user", content="  hello  ")

    result = OpenAICompatService._normalize_message_content(message)

    assert result == "hello"


def test_normalize_message_content_handles_content_list() -> None:
    message = OpenAIChatMessage(
        role="user",
        content=[
            OpenAITextContentPart(type="text", text=" first "),
            OpenAITextContentPart(type="text", text=" second "),
        ],
    )

    result = OpenAICompatService._normalize_message_content(message)

    assert result == "first\nsecond"


# ---------------------------------------------------------------------------
# _remove_none_values
# ---------------------------------------------------------------------------


def test_remove_none_values_strips_none_from_dict() -> None:
    result = OpenAICompatService._remove_none_values(
        {"a": 1, "b": None, "c": {"d": None, "e": 2}}
    )

    assert result == {"a": 1, "c": {"e": 2}}


def test_remove_none_values_preserves_non_dict_values() -> None:
    assert OpenAICompatService._remove_none_values("hello") == "hello"
    assert OpenAICompatService._remove_none_values(42) == 42


def test_remove_none_values_handles_list() -> None:
    # Note: _remove_none_values does NOT strip None from lists recursively.
    # It only strips None values from dict entries.
    result = OpenAICompatService._remove_none_values([1, None, 3])
    assert result == [1, None, 3]


# ---------------------------------------------------------------------------
# _render_content_with_reasoning
# ---------------------------------------------------------------------------


def test_render_content_with_reasoning_wraps_in_think_tags() -> None:
    result = OpenAICompatService._render_content_with_reasoning("answer", "thinking")

    assert result == "<think>thinking</think>answer"


def test_render_content_with_reasoning_skips_when_reasoning_is_none() -> None:
    result = OpenAICompatService._render_content_with_reasoning("answer", None)

    assert result == "answer"


def test_render_content_with_reasoning_handles_empty_content() -> None:
    result = OpenAICompatService._render_content_with_reasoning("", "thinking")

    assert result == "<think>thinking</think>"


# ---------------------------------------------------------------------------
# _extract_reasoning_content
# ---------------------------------------------------------------------------


def test_extract_reasoning_content_from_chat_turn_result() -> None:
    result = ChatTurnResult(
        session_id="s1",
        content="answer",
        model_name="m",
        prompt_tokens=1,
        completion_tokens=1,
        total_tokens=2,
        finish_reason="stop",
        route="answer",
        reasoning_content="deep thinking",
    )

    extracted = OpenAICompatService._extract_reasoning_content(result)

    assert extracted == "deep thinking"


def test_extract_reasoning_content_returns_none_when_absent() -> None:
    result = ChatTurnResult(
        session_id="s1",
        content="answer",
        model_name="m",
        prompt_tokens=1,
        completion_tokens=1,
        total_tokens=2,
        finish_reason="stop",
        route="answer",
    )

    extracted = OpenAICompatService._extract_reasoning_content(result)

    assert extracted is None


# ---------------------------------------------------------------------------
# build_chat_completion_response — basic
# ---------------------------------------------------------------------------


def test_build_chat_completion_response_without_reasoning() -> None:
    service = OpenAICompatService()

    response = service.build_chat_completion_response(
        ChatTurnResult(
            session_id="s1",
            content="plain answer",
            model_name="test-model",
            prompt_tokens=5,
            completion_tokens=5,
            total_tokens=10,
            finish_reason="stop",
            route="answer",
        )
    )

    assert response.choices[0].message.content == "plain answer"
    assert response.model == "test-model"
    assert response.usage.prompt_tokens == 5


def test_build_chat_completion_response_custom_id_and_created() -> None:
    service = OpenAICompatService()

    response = service.build_chat_completion_response(
        ChatTurnResult(
            session_id="s1",
            content="answer",
            model_name="m",
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            finish_reason="stop",
            route="answer",
        ),
        response_id="custom-id",
        created_at=1234567890,
    )

    assert response.id == "custom-id"
    assert response.created == 1234567890


# ---------------------------------------------------------------------------
# build_stream_error_payload
# ---------------------------------------------------------------------------


def test_build_stream_error_payload_includes_error_fields() -> None:
    service = OpenAICompatService()
    exception = AppException("something broke", error_code="test_error", details={"key": "v"})

    payload = service.build_stream_error_payload(exception)

    assert "data:" in payload
    assert "test_error" in payload
    assert "something broke" in payload


# ---------------------------------------------------------------------------
# extract_latest_user_message
# ---------------------------------------------------------------------------


def test_extract_latest_user_message_returns_last_user_text() -> None:
    service = OpenAICompatService()
    messages = [
        OpenAIChatMessage(role="user", content="first"),
        OpenAIChatMessage(role="assistant", content="reply"),
        OpenAIChatMessage(role="user", content="second"),
    ]

    result = service.extract_latest_user_message(messages)

    assert result == "second"


def test_extract_latest_user_message_raises_when_no_user_message() -> None:
    service = OpenAICompatService()
    messages = [
        OpenAIChatMessage(role="system", content="system prompt"),
    ]

    with pytest.raises(AppException, match="至少需要包含一条非空 user 消息"):
        service.extract_latest_user_message(messages)


# ---------------------------------------------------------------------------
# build_input_messages
# ---------------------------------------------------------------------------


def test_build_input_messages_converts_openai_messages() -> None:
    service = OpenAICompatService()
    messages = [
        OpenAIChatMessage(role="system", content="you are helpful"),
        OpenAIChatMessage(role="user", content="hello"),
    ]

    input_messages = service.build_input_messages(messages)

    assert len(input_messages) == 2
    assert input_messages[0].role == "system"
    assert input_messages[0].content == "you are helpful"
    assert input_messages[1].role == "user"
    assert input_messages[1].content == "hello"


# ---------------------------------------------------------------------------
# _OpenAIStreamChunkBuilder._build_stream_tool_call_payload
# ---------------------------------------------------------------------------


def test_build_stream_tool_call_payload_includes_name_and_args() -> None:
    from app.services.openai_compat_service import _OpenAIStreamChunkBuilder

    payload = _OpenAIStreamChunkBuilder._build_stream_tool_call_payload(
        0,
        {"id": "call_1", "name": "search", "args": '{"q":"test"}', "index": 0},
    )

    assert payload["id"] == "call_1"
    assert payload["function"]["name"] == "search"
    assert payload["function"]["arguments"] == '{"q":"test"}'


# ---------------------------------------------------------------------------
# _build_openai_tool_calls
# ---------------------------------------------------------------------------


def test_build_openai_tool_calls_converts_llm_tool_calls() -> None:
    from app.clients.llm_client import LlmToolCall

    service = OpenAICompatService()
    tool_calls = [
        LlmToolCall(
            tool_call_id="call_1",
            tool_name="search",
            arguments={"query": "hangzhou"},
        ),
    ]

    result = service._build_openai_tool_calls(tool_calls)

    assert len(result) == 1
    assert result[0].id == "call_1"
    assert result[0].function.name == "search"
