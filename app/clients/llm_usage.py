"""LLM 请求日志与监控模块。

从 LlmClient 中提取请求日志格式化与输出逻辑，
将静态格式化方法与日志输出统一为独立函数。
"""

from __future__ import annotations

from collections.abc import Sequence
from json import dumps
from typing import TYPE_CHECKING, Any

from app.core.logger import get_logger

if TYPE_CHECKING:
    from app.clients.llm_client import LlmBindableTool, LlmInputMessage

LOGGER = get_logger(__name__)


def log_chat_request(
    *,
    messages: Sequence[LlmInputMessage],
    model_name: str | None,
    base_url: str | None,
    timeout_seconds: float,
    tools: Sequence[LlmBindableTool] | None,
    tool_choice: str | dict[str, Any] | None,
    is_stream: bool,
    enable_thinking: bool | None,
    log_format: str,
    resolved_model_name: str,
    provider_extra_body: dict[str, Any],
) -> None:
    """记录发往大模型的完整输入，便于后续调试上下文构造。

    支持 default 和 curl 两种日志格式：default 输出 JSON 结构，
    curl 输出可直接复制执行的 curl 命令。

    注意：日志中会包含完整的 messages 内容，仅在调试场景开启。

    Args:
        messages: 输入消息序列。
        model_name: 请求时指定的模型名（可为 None）。
        base_url: API 端点地址（可为 None）。
        timeout_seconds: 连接超时秒数。
        tools: 可绑定工具列表。
        tool_choice: 工具选择策略。
        is_stream: 是否为流式请求。
        enable_thinking: 是否显式开启思考模式。
        log_format: 日志格式，"default" 或 "curl"。
        resolved_model_name: 解析后的最终模型名。
        provider_extra_body: 提供方额外请求体参数。
    """

    # 构造完整 endpoint 路径：如果 base_url 已经包含 /v1，则只追加 /chat/completions
    endpoint_path = "/chat/completions"
    if base_url:
        normalized_base_url = base_url.rstrip("/")
        if normalized_base_url.endswith("/v1"):
            full_url = normalized_base_url + endpoint_path
        else:
            full_url = normalized_base_url + "/v1" + endpoint_path
    else:
        full_url = "(default base_url)/v1" + endpoint_path

    serialized_tool_names = []
    for tool in tools or []:
        if isinstance(tool, dict):
            function_payload = tool.get("function", {})
            tool_name = (
                function_payload.get("name") if isinstance(function_payload, dict) else None
            )
            serialized_tool_names.append(str(tool_name or "anonymous_tool"))
        else:
            serialized_tool_names.append(str(getattr(tool, "name", tool.__class__.__name__)))

    if log_format == "curl":
        LOGGER.info(
            _format_chat_request_log_as_curl(
                full_url=full_url,
                mode="stream" if is_stream else "non_stream",
                model_name=resolved_model_name,
                base_url=base_url or "default",
                timeout_seconds=timeout_seconds,
                tool_choice=tool_choice,
                enable_thinking=enable_thinking,
                extra_body=provider_extra_body or None,
                tools=serialized_tool_names,
                messages=messages,
            )
        )
        return

    serialized_messages = [
        {
            "index": index,
            "role": message.role,
            "name": message.name,
            "content": message.content,
            "tool_call_id": message.tool_call_id,
            "tool_calls": [
                {
                    "id": tool_call.tool_call_id,
                    "name": tool_call.tool_name,
                    "arguments": tool_call.arguments,
                }
                for tool_call in message.tool_calls
            ],
        }
        for index, message in enumerate(messages)
    ]
    LOGGER.info(
        "向 LLM 发起请求：\n完整URL: %s\n参数: %s",
        full_url,
        dumps(
            {
                "mode": "stream" if is_stream else "non_stream",
                "model": resolved_model_name,
                "base_url": base_url or "default",
                "connect_timeout_seconds": timeout_seconds,
                "tool_choice": tool_choice,
                "enable_thinking": enable_thinking,
                "extra_body": provider_extra_body or None,
                "tools": serialized_tool_names,
                "messages": serialized_messages,
            },
            ensure_ascii=False,
        ),
    )


def _format_chat_request_log_as_curl(
    *,
    full_url: str,
    mode: str,
    model_name: str,
    base_url: str,
    timeout_seconds: float,
    tool_choice: str | dict[str, Any] | None,
    enable_thinking: bool | None,
    extra_body: dict[str, Any] | None,
    tools: Sequence[str],
    messages: Sequence[LlmInputMessage],
) -> str:
    """构造可直接复制执行的 curl 风格 LLM 请求日志。"""

    request_payload = _build_log_request_payload(
        mode=mode,
        model_name=model_name,
        tool_choice=tool_choice,
        enable_thinking=enable_thinking,
        extra_body=extra_body,
        tools=tools,
        messages=messages,
    )
    pretty_payload = dumps(request_payload, ensure_ascii=False, indent=2)
    curl_command = _build_curl_command(
        full_url=full_url,
        pretty_payload=pretty_payload,
    )
    return "\n".join(
        [
            "向 LLM 发起请求：",
            f"模式: {mode}",
            f"模型: {model_name}",
            f"base_url: {base_url}",
            f"connect_timeout_seconds: {timeout_seconds}",
            "curl 复现命令:",
            curl_command,
        ]
    )


def _build_log_request_payload(
    *,
    mode: str,
    model_name: str,
    tool_choice: str | dict[str, Any] | None,
    enable_thinking: bool | None,
    extra_body: dict[str, Any] | None,
    tools: Sequence[str],
    messages: Sequence[LlmInputMessage],
) -> dict[str, Any]:
    """构造贴近真实上游请求体的日志 payload。"""

    payload: dict[str, Any] = {
        "model": model_name,
        "messages": [
            _serialize_message_for_log(message)
            for message in messages
        ],
        "stream": mode == "stream",
    }
    if enable_thinking is not None:
        payload["enable_thinking"] = enable_thinking
    if extra_body:
        payload.update(extra_body)
    if tools:
        payload["tools"] = list(tools)
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice
    return payload


def _serialize_message_for_log(message: LlmInputMessage) -> dict[str, Any]:
    """把内部消息模型转换为更贴近 OpenAI 接口的日志格式。"""

    serialized_message: dict[str, Any] = {
        "role": message.role,
        "content": message.content,
    }
    if message.name:
        serialized_message["name"] = message.name
    if message.tool_call_id:
        serialized_message["tool_call_id"] = message.tool_call_id
    if message.tool_calls:
        serialized_message["tool_calls"] = [
            {
                "id": tool_call.tool_call_id,
                "type": "function",
                "function": {
                    "name": tool_call.tool_name,
                    "arguments": dumps(tool_call.arguments, ensure_ascii=False),
                },
            }
            for tool_call in message.tool_calls
        ]
    return serialized_message


def _build_curl_command(*, full_url: str, pretty_payload: str) -> str:
    """构造 bash 兼容的 curl 命令，便于复制复现。"""

    return "\n".join(
        [
            f"curl --location --request POST {_shell_single_quote(full_url)} \\",
            "  --header 'Content-Type: application/json' \\",
            f"  --data-raw {_shell_single_quote(pretty_payload)}",
        ]
    )


def _format_log_value(value: object) -> str:
    """稳定格式化复杂值，避免日志里出现难读的 Python 表示。"""

    if isinstance(value, str):
        return value
    return dumps(value, ensure_ascii=False, sort_keys=True)


def _shell_single_quote(text: str) -> str:
    """用单引号安全包裹 shell 文本，允许内容中包含单引号。"""

    return "'" + text.replace("'", "'\"'\"'") + "'"
