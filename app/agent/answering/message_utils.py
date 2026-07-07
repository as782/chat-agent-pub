"""AnswerNode 消息归一化工具。"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from json import dumps

import tiktoken
from langchain_core.messages import AIMessage, ToolMessage

from app.clients.llm_client import LlmInputMessage

MAX_TOOL_OUTPUT_TOKENS = 20_000

_TEXT_TOKEN_PATTERN = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+|[^\s]")
_TRUNCATION_NOTICE_TEMPLATE = (
    "\n\n[系统提示：{label} 数据量较大，后续明细已省略；"
    "请基于已保留的统计、重点异常和代表性明细回答，不要编造被省略的数据。]"
)


def extract_message_text(message: AIMessage) -> str:
    """将 AIMessage 的内容稳定归一化为纯文本。"""

    if isinstance(message.content, str):
        return message.content
    if isinstance(message.content, list):
        text_parts: list[str] = []
        for part in message.content:
            if isinstance(part, dict) and part.get("type") == "text":
                text_parts.append(str(part.get("text", "")))
            else:
                text_parts.append(str(part))
        return "".join(text_parts)
    return str(message.content)


def normalize_network_report_summary_text(text: str) -> str:
    """剔除播报总结前缀与表格内容，只保留纯摘要文本。"""

    normalized_text = text.strip()
    for prefix in (
        "AI播报总结：",
        "AI播报总结:",
        "播报总结：",
        "播报总结:",
        "总结：",
        "总结:",
    ):
        if normalized_text.startswith(prefix):
            normalized_text = normalized_text[len(prefix) :].strip()

    normalized_lines: list[str] = []
    for line in normalized_text.splitlines():
        stripped_line = line.strip()
        if not stripped_line:
            if normalized_lines:
                break
            continue
        if stripped_line.startswith("|") or stripped_line.startswith("```"):
            break
        normalized_lines.append(stripped_line)
    return " ".join(normalized_lines).strip()


def strip_network_report_summary_prefix(text: str) -> str:
    """只移除播报总结前缀，不处理正文结构。"""

    normalized_text = text.strip()
    for prefix in (
        "AI播报总结：",
        "AI播报总结:",
        "播报总结：",
        "播报总结:",
        "总结：",
        "总结:",
    ):
        if normalized_text.startswith(prefix):
            normalized_text = normalized_text[len(prefix) :].strip()
    return normalized_text


def extract_reasoning_text(message: AIMessage) -> str | None:
    """提取 provider-specific reasoning text。"""

    additional_kwargs = getattr(message, "additional_kwargs", None) or {}
    reasoning_content = additional_kwargs.get("reasoning_content")
    if isinstance(reasoning_content, str):
        return reasoning_content or None
    return None


def serialize_tool_calls(message: AIMessage) -> list[dict[str, object]]:
    """将 LangChain tool_calls 归一化为内部消息元数据格式。"""

    return [
        {
            "tool_call_id": str(tool_call.get("id", "")),
            "tool_name": str(tool_call.get("name", "")),
            "arguments": (
                dict(tool_call.get("args", {})) if isinstance(tool_call.get("args"), dict) else {}
            ),
        }
        for tool_call in (message.tool_calls or [])
    ]


def normalize_tool_message_content(message: ToolMessage) -> str:
    """将 ToolMessage 内容稳定归一化为纯文本。"""

    if isinstance(message.content, str):
        return message.content
    if isinstance(message.content, list):
        text_parts: list[str] = []
        for part in message.content:
            if isinstance(part, dict):
                if part.get("type") == "text":
                    text_parts.append(str(part.get("text", "")))
                else:
                    text_parts.append(str(part))
            else:
                text_parts.append(str(part))
        return "".join(text_parts)
    return str(message.content)


def _get_token_encoding(model_name: str) -> tiktoken.Encoding:
    """Resolve a tokenizer for the requested model name, with safe fallbacks."""

    try:
        return tiktoken.encoding_for_model(model_name)
    except Exception:
        raise


def _estimate_text_tokens_locally(text: str) -> int:
    """Estimate tokens without relying on tokenizer downloads or network access."""

    normalized_text = text.strip()
    if not normalized_text:
        return 0

    token_count = 0
    for piece in _TEXT_TOKEN_PATTERN.findall(normalized_text):
        if piece.isascii() and (piece.isalnum() or "_" in piece):
            token_count += max(1, math.ceil(len(piece) / 4))
        else:
            token_count += 1
    return token_count


def _build_truncation_notice(label: str) -> str:
    return _TRUNCATION_NOTICE_TEMPLATE.format(label=label)


def truncate_text_to_token_budget(
    text: str | None,
    *,
    max_tokens: int,
    label: str,
) -> str | None:
    """按近似 token 预算截断大块上下文文本。"""

    if text is None:
        return None

    normalized_text = text.strip()
    if not normalized_text:
        return normalized_text

    if _estimate_text_tokens_locally(normalized_text) <= max_tokens:
        return normalized_text

    notice = _build_truncation_notice(label)
    notice_tokens = _estimate_text_tokens_locally(notice)
    content_budget = max(0, max_tokens - notice_tokens)
    if content_budget <= 0:
        return notice.strip()

    low = 0
    high = len(normalized_text)
    best = ""
    while low <= high:
        mid = (low + high) // 2
        candidate = normalized_text[:mid].rstrip()
        if _estimate_text_tokens_locally(candidate) <= content_budget:
            best = candidate
            low = mid + 1
        else:
            high = mid - 1

    return f"{best}{notice}"


def truncate_tool_output_for_context(output: str) -> str:
    """在工具或 MCP 输出进入下一轮模型前做截断保护。"""

    return (
        truncate_text_to_token_budget(
            output,
            max_tokens=MAX_TOOL_OUTPUT_TOKENS,
            label="工具返回结果",
        )
        or ""
    )


def _estimate_messages_tokens_locally(messages: Sequence[LlmInputMessage]) -> int:
    """Fallback estimator used when tokenizer resolution is unavailable."""

    total_tokens = 3
    for message in messages:
        total_tokens += 3
        total_tokens += _estimate_text_tokens_locally(message.role)
        total_tokens += _estimate_text_tokens_locally(message.content)
        if message.name:
            total_tokens += 1 + _estimate_text_tokens_locally(message.name)
        if message.tool_call_id:
            total_tokens += 1 + _estimate_text_tokens_locally(message.tool_call_id)
        if message.tool_calls:
            tool_calls_payload = [
                {
                    "tool_call_id": tool_call.tool_call_id,
                    "tool_name": tool_call.tool_name,
                    "arguments": tool_call.arguments,
                }
                for tool_call in message.tool_calls
            ]
            total_tokens += _estimate_text_tokens_locally(
                dumps(tool_calls_payload, ensure_ascii=False, separators=(",", ":"))
            )
    return total_tokens


def estimate_messages_tokens(
    messages: Sequence[LlmInputMessage],
    *,
    model_name: str | None = None,
) -> int:
    """Estimate the token count for a list of input messages.

    This is intentionally approximate and safe for custom model names.
    """

    normalized_model_name = (model_name or "gpt-4o-mini").strip() or "gpt-4o-mini"
    try:
        encoding = _get_token_encoding(normalized_model_name)
    except Exception:
        return _estimate_messages_tokens_locally(messages)

    # Approximate ChatML-style overhead: a few tokens per message plus the
    # encoded content. We prefer stability over exact parity with a provider.
    total_tokens = 3
    try:
        for message in messages:
            total_tokens += 3
            total_tokens += len(encoding.encode(message.role))
            total_tokens += len(encoding.encode(message.content.strip()))
            if message.name:
                total_tokens += 1 + len(encoding.encode(message.name))
            if message.tool_call_id:
                total_tokens += 1 + len(encoding.encode(message.tool_call_id))
            if message.tool_calls:
                tool_calls_payload = [
                    {
                        "tool_call_id": tool_call.tool_call_id,
                        "tool_name": tool_call.tool_name,
                        "arguments": tool_call.arguments,
                    }
                    for tool_call in message.tool_calls
                ]
                total_tokens += len(
                    encoding.encode(
                        dumps(tool_calls_payload, ensure_ascii=False, separators=(",", ":"))
                    )
                )
        return total_tokens
    except Exception:
        return _estimate_messages_tokens_locally(messages)
