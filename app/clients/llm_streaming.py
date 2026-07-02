"""LLM 流式输出处理模块。

从 LlmClient 中提取流式聊天补全相关逻辑，
保持与原 LlmClient.stream_chat_completion 完全兼容的行为。
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from time import perf_counter
from typing import TYPE_CHECKING, Any

from langchain_core.messages import AIMessageChunk, BaseMessage
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)

from app.clients.llm_errors import convert_openai_exception
from app.core.exceptions import AppException
from app.core.logger import get_logger

if TYPE_CHECKING:
    from app.clients.llm_client import LlmBindableTool, LlmClient, LlmInputMessage

LOGGER = get_logger(__name__)


class LLMStreamHandler:
    """流式聊天补全处理器。

    从 LlmClient 中提取流式输出相关逻辑（_iterate_stream_chunks +
    stream_chat_completion），LlmClient 保留兼容委托入口。

    负责组装流式调用参数、遍历 LangChain 流式块、统一异常映射和性能日志。
    """

    def __init__(self, client: LlmClient) -> None:
        self._client = client

    def stream_chat_completion(
        self,
        messages: Sequence[LlmInputMessage],
        model_name: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        tools: Sequence[LlmBindableTool] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        enable_thinking: bool | None = None,
        log_format: str = "default",
    ) -> AsyncIterator[AIMessageChunk]:
        """以真实流式方式输出聊天补全增量。

        委托 LlmClient 完成参数解析、消息归一化和 Runnable 创建，
        然后遍历 LangChain 流式块并统一异常处理。

        Args:
            messages: 输入消息序列。
            model_name: 指定模型名，为 None 时使用默认模型。
            api_key: API 密钥，为 None 时按回退规则解析。
            base_url: API 端点地址，为 None 时使用默认地址。
            timeout_seconds: 超时秒数，为 None 时使用默认值。
            tools: 可绑定的工具列表。
            tool_choice: 工具选择策略（字符串或字典）。
            enable_thinking: 是否显式开启思考模式。
            log_format: 日志格式，支持 "default" 和 "curl"。

        Yields:
            AIMessageChunk 流式增量块。

        Raises:
            UpstreamServiceException: 上游 LLM 服务异常时抛出。
        """

        resolved_base_url = self._client._resolve_base_url(base_url)
        resolved_timeout_seconds = self._client._resolve_timeout_seconds(timeout_seconds)
        normalized_messages = self._client._normalize_outbound_messages(
            messages,
            model_name=model_name or self._client._settings.resolved_openai_model,
        )
        runnable = self._client.create_runnable(
            messages=normalized_messages,
            model_name=model_name,
            api_key=api_key,
            base_url=base_url,
            timeout_seconds=resolved_timeout_seconds,
            tools=tools,
            tool_choice=tool_choice,
            is_stream=True,
            enable_thinking=enable_thinking,
            log_format=log_format,
        )
        llm_messages = self._client._build_langchain_messages(
            normalized_messages,
            model_name=model_name or self._client._settings.resolved_openai_model,
        )
        return self._iterate_stream_chunks(
            runnable=runnable,
            llm_messages=llm_messages,
            requested_model_name=model_name,
            requested_base_url=resolved_base_url,
            timeout_seconds=resolved_timeout_seconds,
        )

    async def _iterate_stream_chunks(
        self,
        *,
        runnable: Any,
        llm_messages: list[BaseMessage],
        requested_model_name: str | None,
        requested_base_url: str | None,
        timeout_seconds: float,
    ) -> AsyncIterator[AIMessageChunk]:
        """遍历 LangChain 流式输出并转换为统一增量结构。

        记录首块延迟、总耗时、chunk 数量等性能指标，
        并统一将 OpenAI 异常映射为 UpstreamServiceException。

        Args:
            runnable: LangChain Runnable 对象。
            llm_messages: 已转换为 LangChain 格式的消息列表。
            requested_model_name: 请求时指定的模型名。
            requested_base_url: 请求的 API 端点地址。
            timeout_seconds: 连接超时秒数（仅用于日志）。

        Yields:
            AIMessageChunk 增量块。

        Side Effects:
            记录流式请求完成/失败的 INFO/WARNING 日志。
        """

        request_start_time = perf_counter()
        first_chunk_duration_ms: float | None = None
        chunk_count = 0
        final_finish_reason: str | None = None
        final_prompt_tokens = 0
        final_completion_tokens = 0
        final_total_tokens = 0
        resolved_model_name = (
            requested_model_name or self._client._settings.resolved_openai_model
        )

        try:
            async for llm_chunk in runnable.astream(llm_messages):
                if not isinstance(llm_chunk, AIMessageChunk):
                    continue
                chunk_count += 1
                if first_chunk_duration_ms is None:
                    first_chunk_duration_ms = (perf_counter() - request_start_time) * 1000
                yield llm_chunk
            LOGGER.info(
                (
                    "LLM 请求完成：mode=stream model=%s first_chunk_ms=%s "
                    "total_ms=%.2f finish_reason=%s chunks=%s prompt_tokens=%s "
                    "completion_tokens=%s total_tokens=%s base_url=%s "
                    "connect_timeout_seconds=%.2f"
                ),
                resolved_model_name,
                (
                    f"{first_chunk_duration_ms:.2f}"
                    if first_chunk_duration_ms is not None
                    else "none"
                ),
                (perf_counter() - request_start_time) * 1000,
                final_finish_reason,
                chunk_count,
                final_prompt_tokens,
                final_completion_tokens,
                final_total_tokens,
                requested_base_url or "default",
                timeout_seconds,
            )
        except AppException:
            raise
        except (
            APIConnectionError,
            APITimeoutError,
            AuthenticationError,
            BadRequestError,
            InternalServerError,
            NotFoundError,
            PermissionDeniedError,
            RateLimitError,
            UnprocessableEntityError,
        ) as exception:
            LOGGER.warning(
                (
                    "LLM 请求失败：mode=stream model=%s duration_ms=%.2f "
                    "base_url=%s connect_timeout_seconds=%.2f error_type=%s"
                ),
                resolved_model_name,
                (perf_counter() - request_start_time) * 1000,
                requested_base_url or "default",
                timeout_seconds,
                type(exception).__name__,
            )
            raise convert_openai_exception(exception) from exception
