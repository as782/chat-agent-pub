"""OpenTelemetry 可观测性集成。

为 LLM / RAG / MCP / Tool 等上游调用提供统一的 tracing 和 metrics 基础设施。
当前阶段为可选集成——未安装 opentelemetry 包时优雅降级为空操作。

启用方式：
    设置环境变量 OTEL_ENABLED=true 并安装：
    pip install opentelemetry-api opentelemetry-sdk \\
                opentelemetry-instrumentation-fastapi
"""

from __future__ import annotations

import time
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from app.core.config import get_settings
from app.core.logger import get_logger

LOGGER = get_logger(__name__)

# ---------------------------------------------------------------------------
# 延迟导入：OpenTelemetry 为可选依赖
# ---------------------------------------------------------------------------

_tracer_provider: Any = None
_tracer: Any = None
_meter_provider: Any = None
_meter: Any = None
_otel_available = False
_otel_enabled = False


def _try_init_otel() -> None:
    """尝试初始化 OpenTelemetry，导入失败时静默降级。"""

    global _otel_available, _otel_enabled
    global _tracer_provider, _tracer, _meter_provider, _meter

    if _otel_available:
        return

    try:
        from opentelemetry.sdk.metrics import MeterProvider  # noqa: PLC0415
        from opentelemetry.sdk.resources import Resource  # noqa: PLC0415
        from opentelemetry.sdk.trace import TracerProvider  # noqa: PLC0415
        from opentelemetry.sdk.trace.export import (  # noqa: PLC0415
            BatchSpanProcessor,
            ConsoleSpanExporter,
        )

        _otel_available = True
    except ImportError:
        LOGGER.debug("OpenTelemetry 未安装，可观测性功能已降级。")
        return

    settings = get_settings()
    service_name = getattr(settings, "app_name", "chat-agent-pub")
    # 通过环境变量 OTEL_ENABLED 控制是否启用
    import os

    _otel_enabled = os.environ.get("OTEL_ENABLED", "").lower() in ("true", "1", "yes")

    if not _otel_enabled:
        LOGGER.info("OpenTelemetry 已安装但未启用（设置 OTEL_ENABLED=true 以启用）。")
        return

    resource = Resource.create({"service.name": service_name})
    _tracer_provider = TracerProvider(resource=resource)
    _tracer_provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    _tracer = _tracer_provider.get_tracer(service_name)

    _meter_provider = MeterProvider(resource=resource)
    _meter = _meter_provider.get_meter(service_name)

    LOGGER.info("OpenTelemetry 已启用，服务名: %s。", service_name)


def get_tracer() -> Any:
    """获取当前 OpenTelemetry Tracer 实例。

    未启用时返回空操作 tracer。
    """

    _try_init_otel()
    if _tracer is not None:
        return _tracer

    # 返回空操作兼容对象
    class _NoOpSpan:
        def set_attribute(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
            pass

        def set_status(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
            pass

        def end(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
            pass

        def __enter__(self) -> Any:
            return self

        def __exit__(self, *args: Any) -> None:
            pass

    class _NoOpTracer:
        def start_as_current_span(
            self,
            name: str,
            **kwargs: Any,  # noqa: ARG002
        ) -> _NoOpSpan:
            return _NoOpSpan()

    return _NoOpTracer()


def get_meter() -> Any:
    """获取当前 OpenTelemetry Meter 实例。

    未启用时返回空操作 meter。
    """

    _try_init_otel()
    if _meter is not None:
        return _meter

    class _NoOpHistogram:
        def record(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
            pass

    class _NoOpCounter:
        def add(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
            pass

    class _NoOpMeter:
        def create_histogram(self, *args: Any, **kwargs: Any) -> _NoOpHistogram:  # noqa: ARG002
            return _NoOpHistogram()

        def create_counter(self, *args: Any, **kwargs: Any) -> _NoOpCounter:  # noqa: ARG002
            return _NoOpCounter()

    return _NoOpMeter()


# ---------------------------------------------------------------------------
# 便捷度量工具
# ---------------------------------------------------------------------------


@contextmanager
def trace_upstream_call(
    *,
    service: str,
    operation: str,
    attributes: dict[str, Any] | None = None,
) -> Generator[dict[str, Any], None, None]:
    """为上游调用创建 tracing span 并自动计时。

    用法:
        with trace_upstream_call(service="llm", operation="chat") as span:
            span["model"] = "gpt-4.1-mini"
            result = do_call()
            span["tokens"] = 150
    """

    tracer = get_tracer()
    span_name = f"{service}.{operation}"
    started_at = time.perf_counter()
    extra_attrs: dict[str, Any] = {}

    with tracer.start_as_current_span(span_name) as span:
        try:
            yield extra_attrs
        except Exception as exc:
            span.set_attribute("error", True)
            span.set_attribute("error.type", type(exc).__name__)
            raise
        finally:
            duration_ms = (time.perf_counter() - started_at) * 1000
            span.set_attribute("duration_ms", duration_ms)
            span.set_attribute("service", service)
            span.set_attribute("operation", operation)
            if attributes:
                for key, value in attributes.items():
                    span.set_attribute(key, value)
            for key, value in extra_attrs.items():
                span.set_attribute(key, value)
