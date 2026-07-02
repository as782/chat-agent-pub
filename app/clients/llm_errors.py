"""LLM 异常映射模块。

将 OpenAI 客户端异常统一转换为业务异常，
从 LlmClient._convert_openai_exception 提取为独立函数。
"""

from __future__ import annotations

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

from app.core.exceptions import UpstreamServiceException

# 触发重试的 OpenAI 异常类型，供 app.core.retry 统一引用。
RETRYABLE_OPENAI_EXCEPTIONS: tuple[type[Exception], ...] = (
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
)


def convert_openai_exception(exception: Exception) -> UpstreamServiceException:
    """将 OpenAI 客户端异常映射为统一业务异常。

    按异常类型分级处理：认证失败 → 权限/配额 → 资源不存在 → 限流 →
    参数错误 → 服务不可用 → 兜底未知错误。

    Args:
        exception: OpenAI 客户端抛出的原始异常。

    Returns:
        包含统一错误码和用户可读消息的 UpstreamServiceException。
    """

    provider_body = getattr(exception, "body", None)
    provider_error = provider_body.get("error", {}) if isinstance(provider_body, dict) else {}
    provider_status_code = getattr(getattr(exception, "response", None), "status_code", None)
    provider_error_code = provider_error.get("code")
    provider_message = str(provider_error.get("message") or str(exception))

    details = {
        "provider": "openai_compatible",
        "provider_status_code": provider_status_code,
        "provider_error_code": provider_error_code,
        "provider_message": provider_message,
    }

    if isinstance(exception, AuthenticationError):
        return UpstreamServiceException(
            "LLM 提供方鉴权失败，请检查 API Key 或网关配置。",
            error_code="llm_authentication_failed",
            status_code=503,
            details=details,
        )

    if isinstance(exception, PermissionDeniedError):
        error_code = "llm_permission_denied"
        message = "LLM 提供方拒绝了当前请求。"
        if provider_error_code == "insufficient_user_quota":
            error_code = "llm_quota_exceeded"
            message = "LLM 提供方额度不足，请更换可用 Key 或充值后重试。"
        return UpstreamServiceException(
            message,
            error_code=error_code,
            status_code=503,
            details=details,
        )

    if isinstance(exception, NotFoundError):
        error_code = "llm_resource_not_found"
        message = "LLM 提供方未找到请求的资源。"
        if provider_error_code == "model_not_found":
            error_code = "llm_model_not_found"
            message = "指定的模型不存在，或当前账号/网关无权访问该模型。"
        return UpstreamServiceException(
            message,
            error_code=error_code,
            status_code=404,
            details=details,
        )

    if isinstance(exception, RateLimitError):
        return UpstreamServiceException(
            "LLM 提供方触发限流，请稍后重试。",
            error_code="llm_rate_limited",
            status_code=429,
            details=details,
            retryable=True,
        )

    if isinstance(exception, (BadRequestError, UnprocessableEntityError)):
        return UpstreamServiceException(
            "发送到 LLM 提供方的请求参数不合法。",
            error_code="llm_bad_request",
            status_code=400,
            details=details,
        )

    if isinstance(exception, (APIConnectionError, APITimeoutError, InternalServerError)):
        return UpstreamServiceException(
            "LLM 提供方暂时不可用，请稍后重试。",
            error_code="llm_unavailable",
            status_code=503,
            details=details,
            retryable=True,
        )

    return UpstreamServiceException(
        "调用 LLM 提供方时发生未知错误。",
        details=details,
    )
