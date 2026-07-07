"""敏感信息过滤。

提供日志脱敏能力，防止密钥、token、用户隐私等敏感数据泄露到日志中。
遵循 AGENTS.md「禁止在日志中打印完整 prompt、messages、用户隐私、密钥、token」规则。

用法：
    from app.core.sensitive_filter import mask_sensitive_data

    safe = mask_sensitive_data(log_message)
"""

from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------------------
# 敏感字段名模式：匹配后掩码其值
# ---------------------------------------------------------------------------

# API Key / Token 类
_SENSITIVE_KEY_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"(api[_-]?key|apikey|secret[_-]?key)\s*[:=]\s*['\"]?([^'\"\s,}]+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(access[_-]?token|auth[_-]?token|bearer[_-]?token)\s*[:=]\s*['\"]?([^'\"\s,}]+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(password|passwd|pwd)\s*[:=]\s*['\"]?([^'\"\s,}]+)",
        re.IGNORECASE,
    ),
]

# OpenAI / LLM key 格式（sk- 开头）
_SK_KEY_PATTERN = re.compile(r"(sk-[a-zA-Z0-9]{16,})")

# JWT token 格式
_JWT_PATTERN = re.compile(r"(eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,})")

# 完整 prompt / messages 内容（大段 JSON 文本）
_MESSAGES_BLOCK_PATTERN = re.compile(
    r'"messages"\s*:\s*\[[\s\S]{100,}?\]',
    re.IGNORECASE,
)

# 工具调用返回的大段内容
_TOOL_RESULT_PATTERN = re.compile(
    r'"output_text"\s*:\s*"[\s\S]{200,}?"',
    re.IGNORECASE,
)


def mask_sensitive_data(text: str) -> str:
    """对日志文本中的敏感信息进行掩码处理。

    支持识别并掩码以下类型：
    - API Key / Token（sk- 开头、JWT 格式）
    - 密码字段
    - 大段 messages JSON（> 100 字符）
    - 大段工具返回内容（> 200 字符）

    Args:
        text: 原始日志文本。

    Returns:
        掩码后的安全文本。
    """

    result = text

    # 1. 掩码 sk- 开头的 Key
    result = _SK_KEY_PATTERN.sub(_mask_key_match, result)

    # 2. 掩码 JWT token
    result = _JWT_PATTERN.sub("***JWT***", result)

    # 3. 掩码敏感字段值
    for pattern in _SENSITIVE_KEY_PATTERNS:
        result = pattern.sub(r"\1=***MASKED***", result)

    # 4. 截断大段 messages
    result = _MESSAGES_BLOCK_PATTERN.sub('"messages": [***TRUNCATED***]', result)

    # 5. 截断大段工具输出
    result = _TOOL_RESULT_PATTERN.sub('"output_text": "***TRUNCATED***"', result)

    return result


def _mask_key_match(match: re.Match[str]) -> str:
    """保留 Key 前缀并掩码剩余部分。

    如 sk-abc123... → sk-abc***。
    """

    key = match.group(1)
    if len(key) <= 12:
        return "***MASKED***"
    # 保留前 8 个字符，其余掩码
    return key[:8] + "***"


def mask_extra_fields(extra: dict[str, Any] | None) -> dict[str, Any] | None:
    """对日志 extra 字典中的敏感字段值进行掩码。

    用于传递给 LOGGER.info(..., extra=extra) 之前的清理。

    Args:
        extra: 原始日志上下文字典。

    Returns:
        清理后的字典（原地修改）。
    """

    if extra is None:
        return None

    sensitive_keys = {
        "api_key",
        "apikey",
        "secret_key",
        "access_token",
        "auth_token",
        "bearer_token",
        "password",
        "passwd",
        "messages",
        "prompt",
        "tool_output",
    }

    for key in list(extra.keys()):
        key_normalized = key.lower().replace("_", "")
        if any(sensitive.replace("_", "") in key_normalized for sensitive in sensitive_keys):
            extra[key] = "***MASKED***"

    return extra


class SensitiveLogFilter:
    """Python logging Filter，自动对日志记录中的消息和 extra 进行脱敏。

    用法:
        import logging
        from app.core.sensitive_filter import SensitiveLogFilter

        logger = logging.getLogger("app")
        logger.addFilter(SensitiveLogFilter())
    """

    def filter(self, record: Any) -> bool:
        """对日志记录进行脱敏处理，始终返回 True（不丢弃记录）。"""

        # 脱敏消息文本
        if hasattr(record, "msg") and isinstance(record.msg, str):
            record.msg = mask_sensitive_data(record.msg)

        # 脱敏格式化参数
        if hasattr(record, "args") and record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    mask_sensitive_data(str(arg)) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    key: mask_sensitive_data(str(value)) if isinstance(value, str) else value
                    for key, value in record.args.items()
                }

        return True
