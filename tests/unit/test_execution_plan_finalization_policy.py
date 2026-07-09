"""ExecutionPlan 最终组装策略单元测试。"""

from __future__ import annotations

from app.agent.core.state import ExecutionStep
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
    finalize_execution_plan,
)


def test_finalize_execution_plan_assembles_route_and_execution_mode() -> None:
    plan = finalize_execution_plan(
        primary_category="route_planning",
        steps=[ExecutionStep(step_id="route_1", executor="route", goal="查询路线")],
        has_requested_tools=False,
        callbacks=ExecutionPlanFinalizationCallbacks(
            resolve_execution_mode=lambda steps: "single_step",
            derive_recommended_route=lambda steps, primary_category, has_requested_tools: "route",
        ),
    )

    assert plan.primary_category == "route_planning"
    assert plan.execution_mode == "single_step"
    assert plan.recommended_route == "route"


def test_finalize_execution_plan_preserves_clarification_fields() -> None:
    plan = finalize_execution_plan(
        primary_category="general",
        steps=[ExecutionStep(step_id="answer_1", executor="answer", goal="直接回答")],
        has_requested_tools=False,
        need_clarification=True,
        clarification_question="请补充上下文",
        callbacks=ExecutionPlanFinalizationCallbacks(
            resolve_execution_mode=lambda steps: "direct",
            derive_recommended_route=lambda steps, primary_category, has_requested_tools: "answer",
        ),
    )

    assert plan.need_clarification is True
    assert plan.clarification_question == "请补充上下文"
