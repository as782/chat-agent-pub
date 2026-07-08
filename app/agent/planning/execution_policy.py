"""Planner 执行模式策略。"""

from __future__ import annotations

from app.agent.core.state import ExecutionMode, ExecutionStep


def resolve_execution_mode(steps: list[ExecutionStep]) -> ExecutionMode:
    """根据执行步骤数量推导执行模式。"""

    if len(steps) <= 1:
        return "direct"
    if len(steps) == 2:
        return "single_step"
    return "multi_step"
