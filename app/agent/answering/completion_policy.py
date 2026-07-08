"""AnswerNode 流式 completion 执行策略。"""

from __future__ import annotations

from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.runnables import RunnableConfig

from app.agent.core.state import ChatExecutionRequest, PreparedContext
from app.clients.llm_client import LlmClient
from app.core.exceptions import AppException
from app.core.logger import get_logger

LOGGER = get_logger(__name__)


class StreamingAnswerCompletionPolicy:
    """负责普通回答路径的流式 completion 执行与响应校验。"""

    def __init__(
        self,
        *,
        llm_client: LlmClient,
        settings: object,
    ) -> None:
        self._llm_client = llm_client
        self._settings = settings

    async def generate_completion(
        self,
        *,
        prepared_context: PreparedContext,
        execution_request: ChatExecutionRequest,
        config: RunnableConfig | None,
    ) -> AIMessage:
        """通过流式 runnable 生成最终 completion。"""

        llm_messages = self._llm_client._build_langchain_messages(
            prepared_context.messages,
            model_name=execution_request.model_name,
        )
        runnable = self._llm_client.create_runnable(
            messages=prepared_context.messages,
            model_name=execution_request.model_name,
            api_key=self._settings.resolved_openai_api_key_value,
            base_url=self._settings.resolved_openai_base_url,
            timeout_seconds=self._settings.openai_timeout_seconds,
            enable_thinking=execution_request.enable_thinking,
            is_stream=True,
        )

        completion_result: AIMessageChunk | None = None
        received_any_chunk = False
        accumulated_content = ""
        accumulated_reasoning = ""
        has_reasoning_field = False

        async for chunk in runnable.astream(llm_messages, config=config):
            received_any_chunk = True
            if completion_result is None:
                completion_result = chunk
            else:
                completion_result = completion_result + chunk

            if hasattr(chunk, "content") and chunk.content:
                accumulated_content += chunk.content
            if hasattr(chunk, "additional_kwargs") and chunk.additional_kwargs:
                if "reasoning_content" in chunk.additional_kwargs:
                    has_reasoning_field = True
                    reasoning = chunk.additional_kwargs["reasoning_content"]
                    if reasoning:
                        accumulated_reasoning += reasoning

        self._ensure_completion_result_exists(
            completion_result=completion_result,
            received_any_chunk=received_any_chunk,
        )
        self._ensure_completion_has_content_or_reasoning(
            completion_result=completion_result,
            accumulated_content=accumulated_content,
            accumulated_reasoning=accumulated_reasoning,
            has_reasoning_field=has_reasoning_field,
        )
        return completion_result

    @staticmethod
    def _ensure_completion_result_exists(
        *,
        completion_result: AIMessageChunk | None,
        received_any_chunk: bool,
    ) -> None:
        if completion_result is not None:
            return
        if received_any_chunk:
            LOGGER.warning(
                "大模型返回了 chunks 但无法构建 completion_result。"
                "这可能是因为启用了 thinking 模式且模型只返回了思考内容。"
            )
            raise AppException(
                "大模型返回了响应但无法处理（可能是纯思考内容）。",
                error_code="invalid_llm_response",
            )
        raise AppException(
            "大模型未返回任何响应内容。",
            error_code="invalid_llm_response",
        )

    @staticmethod
    def _ensure_completion_has_content_or_reasoning(
        *,
        completion_result: AIMessageChunk,
        accumulated_content: str,
        accumulated_reasoning: str,
        has_reasoning_field: bool,
    ) -> None:
        has_content_or_reasoning = bool(
            accumulated_content or accumulated_reasoning or has_reasoning_field
        )
        if not has_content_or_reasoning and (
            hasattr(completion_result, "additional_kwargs")
            and completion_result.additional_kwargs
            and "reasoning_content" in completion_result.additional_kwargs
            and completion_result.additional_kwargs["reasoning_content"]
        ):
            has_content_or_reasoning = True

        if has_content_or_reasoning:
            return

        LOGGER.warning(
            "大模型返回的响应不包含有效内容"
            "（content 或 reasoning_content 都为空，且没有 reasoning_content 字段）。"
            "累积内容: content='%s', reasoning='%s', has_reasoning_field=%s",
            accumulated_content[:100],
            accumulated_reasoning[:100],
            has_reasoning_field,
        )
        raise AppException(
            "大模型返回的响应不包含有效内容。",
            error_code="invalid_llm_response",
        )
