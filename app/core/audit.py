"""统一审计日志接口。

为 LLM / RAG / MCP / Tool 等外部调用提供一致的审计记录方式，
便于后续接入 OpenTelemetry 等可观测性体系。

使用模式：
    from app.core.audit import AuditContext

    async with AuditContext(service="llm", operation="chat_completion") as ctx:
        result = await do_something()
        ctx.set_result_info(model="gpt-4.1-mini", tokens=150)
    # 上下文退出时自动记录审计日志
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any, Self

from app.core.logger import get_logger

LOGGER = get_logger(__name__)


@dataclass(slots=True)
class AuditRecord:
    """单次上游调用的审计记录。

    Attributes:
        service: 服务标识（llm、rag、mcp、tool）。
        operation: 操作名称（如 chat_completion、retrieve、call_tool）。
        started_at: 调用开始时间戳（perf_counter）。
        duration_ms: 调用耗时（毫秒）。
        status: 调用结果（success、error、timeout）。
        error_type: 异常类型名，成功时为空字符串。
        error_message: 异常消息摘要，成功时为空字符串。
        result_info: 调用方自定义的结果描述信息。
    """

    service: str
    operation: str
    started_at: float = field(default_factory=time.perf_counter)
    duration_ms: float = 0.0
    status: str = "success"
    error_type: str = ""
    error_message: str = ""
    result_info: dict[str, Any] = field(default_factory=dict)

    def finish(self, *, status: str = "success") -> None:
        """标记调用完成并计算耗时。

        Args:
            status: 调用结果状态（success、error、timeout）。
        """

        self.duration_ms = (time.perf_counter() - self.started_at) * 1000
        self.status = status

    def record_error(self, exception: BaseException) -> None:
        """记录异常信息到审计记录中。

        Args:
            exception: 捕获到的异常对象。
        """

        self.error_type = type(exception).__name__
        self.error_message = str(exception)[:200]


class AuditContext:
    """上游调用审计上下文管理器。

    通过 async with 块自动计时，退出时记录结构化审计日志。
    支持在上下文中通过 set_result_info 附加业务信息。

    用法:
        async with AuditContext(service="mcp", operation="call_tool") as ctx:
            result = await mcp_client.call_tool(...)
            ctx.set_result_info(tool="amap_poi_search")
    """

    def __init__(
        self,
        *,
        service: str,
        operation: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """初始化审计上下文。

        Args:
            service: 服务标识。
            operation: 操作名称。
            extra: 附加日志上下文（如 session_id、turn_id）。
        """

        self._record = AuditRecord(service=service, operation=operation)
        self._extra = extra or {}

    async def __aenter__(self) -> Self:
        self._record.started_at = time.perf_counter()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        """退出上下文时完成计时并记录审计日志。

        不抑制异常，始终保持向上传播。
        """

        if exc_type is not None and exc_value is not None:
            self._record.finish(status="error")
            self._record.record_error(exc_value)
        else:
            self._record.finish(status="success")

        self._emit()
        return False  # 不抑制异常

    def set_result_info(self, **kwargs: Any) -> None:
        """附加自定义结果信息，会出现在审计日志中。

        注意：不要放入密钥、完整 prompt 等敏感信息。
        """

        self._record.result_info.update(kwargs)

    def _emit(self) -> None:
        """输出结构化审计日志。"""

        record = self._record
        log_payload: dict[str, Any] = {
            "audit_service": record.service,
            "audit_operation": record.operation,
            "audit_duration_ms": f"{record.duration_ms:.2f}",
            "audit_status": record.status,
        }
        if record.error_type:
            log_payload["audit_error_type"] = record.error_type
            log_payload["audit_error_message"] = record.error_message
        if record.result_info:
            log_payload.update(
                {f"audit_{key}": value for key, value in record.result_info.items()}
            )
        log_payload.update(self._extra)

        if record.status == "error":
            LOGGER.warning(
                "上游调用审计：%s/%s 失败。",
                record.service,
                record.operation,
                extra=log_payload,
            )
        else:
            LOGGER.info(
                "上游调用审计：%s/%s 完成。",
                record.service,
                record.operation,
                extra=log_payload,
            )
