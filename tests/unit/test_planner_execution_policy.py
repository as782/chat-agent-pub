"""Planner 执行模式策略测试。"""

import pytest

from app.agent.core.state import ExecutionStep
from app.agent.planning.execution_policy import resolve_execution_mode


@pytest.mark.parametrize(
    ("steps", "expected_mode"),
    [
        ([], "direct"),
        ([ExecutionStep(step_id="answer_1", executor="answer", goal="回答")], "direct"),
        (
            [
                ExecutionStep(step_id="route_1", executor="route", goal="路线"),
                ExecutionStep(step_id="answer_1", executor="answer", goal="回答"),
            ],
            "single_step",
        ),
        (
            [
                ExecutionStep(step_id="route_1", executor="route", goal="路线"),
                ExecutionStep(step_id="rag_1", executor="rag", goal="检索"),
                ExecutionStep(step_id="answer_1", executor="answer", goal="回答"),
            ],
            "multi_step",
        ),
    ],
)
def test_resolve_execution_mode_by_step_count(
    steps: list[ExecutionStep],
    expected_mode: str,
) -> None:
    """执行模式应只由当前步骤数量决定。"""

    assert resolve_execution_mode(steps) == expected_mode
