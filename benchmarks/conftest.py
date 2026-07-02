"""基准测试共享 fixture 与工具。

提供统一的数据加载、计时和报告输出能力。
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any

import pytest

# 测试数据目录
DATA_DIR = Path(__file__).resolve().parent / "data"


def load_json_fixture(name: str) -> Any:
    """加载基准测试用的 JSON 数据文件。

    Args:
        name: 文件名（不含扩展名），对应 data/{name}.json。

    Returns:
        解析后的 JSON 数据。
    """

    file_path = DATA_DIR / f"{name}.json"
    if not file_path.exists():
        pytest.skip(f"基准测试数据文件 {file_path} 不存在。")
    return json.loads(file_path.read_text(encoding="utf-8"))


class BenchmarkTimer:
    """基于 time.perf_counter 的轻量级计时器。

    用于在测试中精确度量函数执行时间，支持多次重复取中位数。
    """

    def __init__(self, rounds: int = 100, warmup: int = 3) -> None:
        """初始化计时器。

        Args:
            rounds: 每轮正式计时的重复次数。
            warmup: 预热轮次（不计入结果）。
        """

        self._rounds = rounds
        self._warmup = warmup

    def measure(self, func: Any, *args: Any, **kwargs: Any) -> dict[str, float]:
        """多次执行函数并返回统计时间（秒）。

        Args:
            func: 待测函数。
            *args: 位置参数。
            **kwargs: 关键字参数。

        Returns:
            包含 min、max、median、mean 的统计字典（单位：秒）。
        """

        # 预热
        for _ in range(self._warmup):
            func(*args, **kwargs)

        # 正式计时
        timings: list[float] = []
        for _ in range(self._rounds):
            started_at = time.perf_counter()
            func(*args, **kwargs)
            timings.append(time.perf_counter() - started_at)

        return {
            "min": min(timings),
            "max": max(timings),
            "median": statistics.median(timings),
            "mean": statistics.mean(timings),
            "rounds": float(self._rounds),
        }


@pytest.fixture
def benchmark_timer() -> BenchmarkTimer:
    """提供默认配置的基准计时器。"""

    return BenchmarkTimer(rounds=50, warmup=3)
