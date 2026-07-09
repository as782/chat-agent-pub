"""ExecutionPlan 日志序列化策略单元测试。"""

from __future__ import annotations

from app.agent.core.state import ExecutionPlan, ExecutionStep
from app.agent.planning.execution_plan_logging_policy import (
    format_execution_plan_log,
    serialize_execution_plan,
)


def _build_plan() -> ExecutionPlan:
    return ExecutionPlan(
        primary_category="general",
        execution_mode="direct",
        recommended_route="answer",
        steps=[ExecutionStep(step_id="answer_1", executor="answer", goal="直接回答")],
    )


def test_serialize_execution_plan_returns_log_friendly_payload() -> None:
    payload = serialize_execution_plan(_build_plan())

    assert payload["primary_category"] == "general"
    assert payload["recommended_route"] == "answer"
    assert payload["steps"][0]["step_id"] == "answer_1"


def test_format_execution_plan_log_includes_prefix() -> None:
    log_text = format_execution_plan_log(_build_plan())

    assert log_text.startswith("Planner execution plan:\n")
    assert '"primary_category": "general"' in log_text
