"""统一重试配置与执行策略。

为 LLM / RAG / MCP / Tool 等外部系统调用提供一致的超时和重试语义，
避免各模块各自实现不同的重试逻辑。
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.core.logger import get_logger

LOGGER = get_logger(__name__)


class BackoffStrategy(StrEnum):
    """退避策略枚举。"""

    CONSTANT = "constant"
    LINEAR = "linear"
    EXPONENTIAL = "exponential"


@dataclass(slots=True)
class RetryConfig:
    """统一重试配置。

    适用于所有上游服务调用（LLM、RAG、MCP、Tool），
    各服务可按需实例化不同配置。

    Attributes:
        max_attempts: 最大尝试次数（含首次调用），默认 3。
        base_delay_seconds: 基础等待秒数，默认 1.0。
        max_delay_seconds: 单次等待上限秒数，默认 30.0。
        backoff_strategy: 退避策略，默认指数退避。
        jitter: 是否在等待时间上增加随机抖动，避免惊群效应。
        retryable_exceptions: 触发重试的异常类型元组，默认为空表示不自动重试。
    """

    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    backoff_strategy: BackoffStrategy = BackoffStrategy.EXPONENTIAL
    jitter: bool = True
    retryable_exceptions: tuple[type[Exception], ...] = ()

    def compute_delay(self, attempt: int) -> float:
        """根据当前尝试次数计算等待秒数。

        Args:
            attempt: 当前尝试序号（1-based，首次重试为 2）。

        Returns:
            计算后的等待秒数，不超过 max_delay_seconds。
        """

        if self.backoff_strategy == BackoffStrategy.CONSTANT:
            delay = self.base_delay_seconds
        elif self.backoff_strategy == BackoffStrategy.LINEAR:
            delay = self.base_delay_seconds * (attempt - 1)
        else:
            delay = self.base_delay_seconds * (2 ** (attempt - 2))

        delay = min(delay, self.max_delay_seconds)

        if self.jitter:
            delay = delay * (0.5 + random.random())

        return delay


@dataclass(slots=True)
class RetryState:
    """单次重试调用的运行时状态。

    由 execute_with_retry 内部维护，调用方可读取以了解重试详情。

    Attributes:
        total_attempts: 实际执行的尝试次数。
        last_exception: 最后一次导致重试的异常，成功时为 None。
    """

    total_attempts: int = 1
    last_exception: Exception | None = None


async def execute_with_retry(
    operation: Callable[[], Awaitable[Any]],
    *,
    config: RetryConfig,
    operation_name: str = "upstream_call",
    extra_context: dict[str, Any] | None = None,
) -> tuple[Any, RetryState]:
    """按重试配置执行异步操作并返回结果与重试状态。

    首次调用不计为重试，从第二次开始按退避策略等待后重试。
    仅在捕获到 config.retryable_exceptions 中的异常时触发重试，
    其他异常直接向上抛出。

    Args:
        operation: 不带参数的异步可调用对象。
        config: 重试配置。
        operation_name: 操作名称，用于日志标识。
        extra_context: 附加的日志上下文。

    Returns:
        (操作返回值, RetryState) 二元组。

    Raises:
        最后一次重试失败时的异常（若所有重试已用尽）。
    """

    state = RetryState()
    context_info = extra_context or {}

    for attempt in range(1, config.max_attempts + 1):
        state.total_attempts = attempt
        try:
            result = await operation()
            if attempt > 1:
                LOGGER.info(
                    "%s 第 %d 次尝试成功。",
                    operation_name,
                    attempt,
                    extra=context_info,
                )
            return result, state
        except config.retryable_exceptions as exc:
            state.last_exception = exc
            if attempt >= config.max_attempts:
                LOGGER.warning(
                    "%s 已达最大重试次数 %d，不再重试。",
                    operation_name,
                    config.max_attempts,
                    extra=context_info,
                )
                raise

            delay = config.compute_delay(attempt + 1)
            LOGGER.warning(
                "%s 第 %d 次尝试失败，%.1f 秒后重试。错误: %s",
                operation_name,
                attempt,
                delay,
                exc,
                extra=context_info,
            )
            await asyncio.sleep(delay)

    # 理论上不会走到这里，但保留兜底
    if state.last_exception:
        raise state.last_exception
    raise RuntimeError(f"{operation_name} 重试逻辑异常终止。")


# ---------------------------------------------------------------------------
# 预置配置：为各上游服务提供推荐默认值
# ---------------------------------------------------------------------------


def build_llm_retry_config(
    max_attempts: int = 3,
    base_delay_seconds: float = 1.0,
) -> RetryConfig:
    """构建 LLM 调用的推荐重试配置。

    默认指数退避 + 抖动，适合处理限流和临时不可用。
    """

    from app.clients.llm_errors import RETRYABLE_OPENAI_EXCEPTIONS

    return RetryConfig(
        max_attempts=max_attempts,
        base_delay_seconds=base_delay_seconds,
        backoff_strategy=BackoffStrategy.EXPONENTIAL,
        jitter=True,
        retryable_exceptions=RETRYABLE_OPENAI_EXCEPTIONS,
    )


def build_mcp_retry_config(
    max_attempts: int = 2,
    base_delay_seconds: float = 0.5,
) -> RetryConfig:
    """构建 MCP 工具调用的推荐重试配置。

    MCP 通常涉及网络 IO，重试策略偏保守。
    """

    from app.core.exceptions import UpstreamServiceException

    return RetryConfig(
        max_attempts=max_attempts,
        base_delay_seconds=base_delay_seconds,
        backoff_strategy=BackoffStrategy.CONSTANT,
        jitter=True,
        retryable_exceptions=(UpstreamServiceException,),
    )
