"""OpenAI 兼容工具调用格式转换。

负责内部 LlmToolCall 与 OpenAI ToolCall 格式之间的双向转换。
"""

from __future__ import annotations

from json import dumps, loads
from typing import Any

from app.clients.llm_client import LlmToolCall
from app.core.exceptions import AppException
from app.schemas.openai_compat import (
    OpenAIChatCompletionToolCall,
    OpenAIChatCompletionToolCallFunction,
    OpenAIChatMessage,
)


def parse_input_tool_calls(message: OpenAIChatMessage) -> list[LlmToolCall]:
    """解析输入 assistant 消息中的工具调用。"""

    parsed_tool_calls: list[LlmToolCall] = []
    for tool_call in message.tool_calls or []:
        try:
            arguments = loads(tool_call.function.arguments or "{}")
        except ValueError as exception:
            raise AppException(
                "工具调用参数不是合法 JSON。",
                error_code="invalid_request",
                details={"tool_call_id": tool_call.id},
            ) from exception

        if not isinstance(arguments, dict):
            raise AppException(
                "工具调用参数必须是 JSON 对象。",
                error_code="invalid_request",
                details={"tool_call_id": tool_call.id},
            )

        parsed_tool_calls.append(
            LlmToolCall(
                tool_call_id=tool_call.id,
                tool_name=tool_call.function.name,
                arguments=arguments,
            )
        )

    return parsed_tool_calls


def build_openai_tool_calls(
    tool_calls: list[LlmToolCall],
) -> list[OpenAIChatCompletionToolCall]:
    """将统一工具调用转换为 OpenAI 兼容输出。"""

    return [
        OpenAIChatCompletionToolCall(
            id=tool_call.tool_call_id,
            function=OpenAIChatCompletionToolCallFunction(
                name=tool_call.tool_name,
                arguments=dumps(tool_call.arguments, ensure_ascii=False),
            ),
        )
        for tool_call in tool_calls
    ]


def extract_reasoning_content(completion_result: Any) -> str | None:
    """从标准化结果或 LangChain 消息中提取 reasoning/thinking 文本。"""

    direct_reasoning = getattr(completion_result, "reasoning_content", None)
    if isinstance(direct_reasoning, str):
        return direct_reasoning or None

    additional_kwargs = getattr(completion_result, "additional_kwargs", None) or {}
    reasoning_content = additional_kwargs.get("reasoning_content")
    if isinstance(reasoning_content, str):
        return reasoning_content or None

    return None


def render_content_with_reasoning(content: str, reasoning_content: str | None) -> str:
    """使用 think 标签将推理文本渲染到 assistant content 中。"""

    normalized_content = content or ""
    if not reasoning_content:
        return normalized_content
    return f"<think>{reasoning_content}</think>{normalized_content}"
