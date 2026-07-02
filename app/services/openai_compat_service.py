"""OpenAI 兼容适配服务（Facade）。
本文件仅为编排入口，真实逻辑委托至 `openai_compat/` 子目录：
- 流式 SSE 构建 → `openai_compat.stream_builder`
- 工具调用格式转换 → `openai_compat.tool_call_converter`
"""

from __future__ import annotations

import time
from typing import Any
from uuid import uuid4

from app.clients.llm_client import LlmClient, LlmInputMessage, LlmToolCall
from app.core.exceptions import AppException
from app.schemas.openai_compat import (
    OpenAIChatCompletionAssistantMessage,
    OpenAIChatCompletionChoice,
    OpenAIChatCompletionRequest,
    OpenAIChatCompletionResponse,
    OpenAIChatCompletionToolCall,
    OpenAIChatCompletionUsage,
    OpenAIChatMessage,
)
from app.services.openai_compat.stream_builder import (  # noqa: F401
    _OpenAIStreamChunkBuilder,
    _remove_none_values,
    build_stream_error_payload,
)
from app.services.openai_compat.tool_call_converter import (
    build_openai_tool_calls,
    extract_reasoning_content,
    parse_input_tool_calls,
    render_content_with_reasoning,
)
from app.tools.registry import ToolRegistry


class OpenAICompatService:
    """OpenAI 兼容接口适配服务。"""

    def __init__(
        self,
        llm_client: LlmClient | None = None,
        tool_registry: ToolRegistry | None = None,
    ) -> None:
        self._llm_client = llm_client or LlmClient()
        self._tool_registry = tool_registry or ToolRegistry()

    def build_chat_completion_response(
        self,
        completion_result: Any,
        response_id: str | None = None,
        created_at: int | None = None,
    ) -> OpenAIChatCompletionResponse:
        """将补全结果转换为 OpenAI 兼容响应。"""

        response_id = response_id or f"chatcmpl-{uuid4()}"
        created_at = created_at or int(time.time())

        content = getattr(completion_result, "content", "")
        tool_calls = getattr(completion_result, "tool_calls", [])
        reasoning_content = self._extract_reasoning_content(completion_result)
        rendered_content = self._render_content_with_reasoning(
            content=str(content) or "",
            reasoning_content=reasoning_content,
        )

        response_metadata = getattr(completion_result, "response_metadata", {})
        usage_metadata = getattr(completion_result, "usage_metadata", {})

        resolved_model_name = str(
            getattr(completion_result, "model_name", None)
            or response_metadata.get("model_name")
            or response_metadata.get("model")
            or self._llm_client.default_model_name
        )
        finish_reason = str(
            getattr(completion_result, "finish_reason", None)
            or response_metadata.get("finish_reason")
            or ("tool_calls" if tool_calls else "stop")
        )

        prompt_tokens = int(
            usage_metadata.get("input_tokens")
            or getattr(completion_result, "prompt_tokens", 0)
        )
        completion_tokens = int(
            usage_metadata.get("output_tokens")
            or getattr(completion_result, "completion_tokens", 0)
        )
        total_tokens = int(
            usage_metadata.get("total_tokens")
            or getattr(completion_result, "total_tokens", 0)
        )

        return OpenAIChatCompletionResponse(
            id=response_id,
            created=created_at,
            model=resolved_model_name,
            choices=[
                OpenAIChatCompletionChoice(
                    index=0,
                    message=OpenAIChatCompletionAssistantMessage(
                        content=rendered_content or None,
                        tool_calls=(
                            self._build_openai_tool_calls(
                                LlmClient.extract_llm_tool_calls(completion_result)
                            )
                            or None
                        ),
                    ),
                    finish_reason=finish_reason,
                )
            ],
            usage=OpenAIChatCompletionUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            ),
        )

    def create_stream_chunk_builder(self, *, default_model_name: str) -> _OpenAIStreamChunkBuilder:
        """创建流式 SSE 事件构造器。"""

        return _OpenAIStreamChunkBuilder(default_model_name=default_model_name)

    def build_stream_error_payload(self, exception: AppException) -> str:
        """构造流式错误事件，避免客户端因连接中断直接报 aborted。"""

        return build_stream_error_payload(
            message=exception.message,
            error_code=exception.error_code,
            details=exception.details or None,
        )

    def build_input_messages(self, messages: list[OpenAIChatMessage]) -> list[LlmInputMessage]:
        """将 OpenAI 消息转换为统一输入消息。"""

        input_messages: list[LlmInputMessage] = []
        for message in messages:
            normalized_content = self._normalize_message_content(message)
            input_messages.append(
                LlmInputMessage(
                    role=message.role,
                    content=normalized_content,
                    name=message.name,
                    tool_call_id=message.tool_call_id,
                    tool_calls=self._parse_input_tool_calls(message),
                )
            )

        return input_messages

    def extract_requested_tool_names(
        self,
        request: OpenAIChatCompletionRequest,
    ) -> list[str] | None:
        """提取请求中允许使用的工具名称。"""

        if request.tools is None:
            return None

        requested_tool_names = [tool_definition.function.name for tool_definition in request.tools]
        self._tool_registry.ensure_supported(requested_tool_names)
        return requested_tool_names

    def extract_latest_user_message(self, messages: list[OpenAIChatMessage]) -> str:
        """提取最后一条非空 user 消息文本。"""

        for message in reversed(messages):
            if message.role == "user":
                normalized_content = self._normalize_message_content(message)
                if normalized_content:
                    return normalized_content

        raise AppException(
            "OpenAI 兼容请求至少需要包含一条非空 user 消息。",
            error_code="invalid_request",
        )

    def _parse_input_tool_calls(self, message: OpenAIChatMessage) -> list[LlmToolCall]:
        """解析输入 assistant 消息中的工具调用（委托至 tool_call_converter）。"""

        return parse_input_tool_calls(message)

    def _build_openai_tool_calls(
        self,
        tool_calls: list[LlmToolCall],
    ) -> list[OpenAIChatCompletionToolCall]:
        """将统一工具调用转换为 OpenAI 兼容输出（委托至 tool_call_converter）。"""

        return build_openai_tool_calls(tool_calls)

    @staticmethod
    def _normalize_message_content(message: OpenAIChatMessage) -> str:
        """将消息内容统一转换为纯文本。"""

        content = message.content
        if isinstance(content, str):
            return content.strip()

        if isinstance(content, list):
            text_parts = [
                content_part.text.strip() for content_part in content if content_part.text.strip()
            ]
            return "\n".join(text_parts).strip()

        return ""

    @staticmethod
    def _remove_none_values(payload: object) -> object:
        """递归移除负载中的空值字段（委托至 stream_builder）。"""

        return _remove_none_values(payload)

    @staticmethod
    def _render_content_with_reasoning(content: str, reasoning_content: str | None) -> str:
        """使用 think 标签渲染推理文本（委托至 tool_call_converter）。"""

        return render_content_with_reasoning(content, reasoning_content)

    @staticmethod
    def _extract_reasoning_content(completion_result: Any) -> str | None:
        """提取 reasoning/thinking 文本（委托至 tool_call_converter）。"""

        return extract_reasoning_content(completion_result)
