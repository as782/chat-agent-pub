"""工具循环流式补全结果校验。

从 `app/agent/nodes/tool_node.py` 中提取的静态校验逻辑，
负责验证 LangChain 流式 chunk 聚合后的 completion_result 是否有效。
"""

from __future__ import annotations

from langchain_core.messages import AIMessageChunk

from app.core.exceptions import AppException
from app.core.logger import get_logger

LOGGER = get_logger(__name__)


def validate_completion_result(
    *,
    completion_result: AIMessageChunk | None,
    received_any_chunk: bool,
    accumulated_content: str,
    accumulated_reasoning: str,
    has_reasoning_field: bool,
    tool_round: int,
) -> AIMessageChunk:
    """校验流式补全结果，统一处理空响应和纯 reasoning 场景。

    校验规则：
    - completion_result 为 None 且无 chunk → 抛异常
    - completion_result 为 None 但有 chunk → 可能是思考模式纯思考，抛异常
    - 有 content/reasoning → 通过
    - 有 reasoning_content 字段 → 通过（即使值为空字符串）
    - 其他 → 无有效内容，抛异常

    Args:
        completion_result: 流式 chunk 聚合后的完成结果，可能为 None。
        received_any_chunk: 是否至少接收到了一个 stream chunk。
        accumulated_content: 累积的文本内容。
        accumulated_reasoning: 累积的 reasoning 内容。
        has_reasoning_field: additional_kwargs 中是否存在 reasoning_content 字段。
        tool_round: 当前工具循环轮次（从 0 开始），仅用于日志和异常消息。

    Returns:
        校验通过的 completion_result。

    Raises:
        AppException: completion_result 无效时抛出。
    """

    has_content_or_reasoning = bool(
        accumulated_content or accumulated_reasoning or has_reasoning_field
    )
    if completion_result is None:
        if received_any_chunk:
            LOGGER.warning(
                "tool_node 工具循环 %d：大模型返回了 chunks 但无法构建 completion_result。"
                "这可能是因为启用了 thinking 模式且模型只返回了思考内容。",
                tool_round + 1,
            )
            raise AppException(
                f"工具循环 {tool_round + 1}：大模型返回了响应但无法处理（可能是纯思考内容）。",
                error_code="invalid_llm_response",
            )

        raise AppException(
            f"工具循环 {tool_round + 1}：大模型未返回任何响应内容。",
            error_code="invalid_llm_response",
        )

    if has_content_or_reasoning:
        return completion_result

    if (
        hasattr(completion_result, "additional_kwargs")
        and completion_result.additional_kwargs
        and completion_result.additional_kwargs.get("reasoning_content")
    ):
        return completion_result

    invalid_completion_message = (
        f"tool_node 工具循环 {tool_round + 1}：大模型返回的响应不包含有效内容（"
        "content 或 reasoning_content 都为空，且没有 reasoning_content 字段）。"
    )
    LOGGER.warning(
        "%s 累积内容: content='%s', reasoning='%s', has_reasoning_field=%s",
        invalid_completion_message,
        accumulated_content[:100],
        accumulated_reasoning[:100],
        has_reasoning_field,
    )
    raise AppException(
        invalid_completion_message,
        error_code="invalid_llm_response",
    )
