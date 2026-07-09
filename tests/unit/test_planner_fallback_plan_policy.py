"""Planner fallback plan policy 单元测试。"""

from __future__ import annotations

from app.agent.core.state import AgentState, ExecutionStep
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.fallback_plan_policy import FallbackPlanCallbacks, build_fallback_plan
from app.agent.planning.primary_category_policy import PlannerClassificationContext


def test_build_fallback_plan_uses_classification_and_step_builder() -> None:
    plan = build_fallback_plan(
        state=AgentState(
            latest_user_message="杭州到宁波怎么走",
            requested_tool_names=[],
        ),
        callbacks=FallbackPlanCallbacks(
            resolve_planner_classification=lambda message, tools, raw_category: (
                PlannerClassificationContext(
                    primary_category="route_planning",
                    general_tool_name=None,
                )
            ),
            build_steps=lambda category, has_requested_tools, general_tool_name, message: [
                ExecutionStep(
                    step_id="route_1",
                    executor="route",
                    goal=f"{category}:{message}",
                )
            ],
            finalization_callbacks=ExecutionPlanFinalizationCallbacks(
                resolve_execution_mode=lambda steps: "single_step",
                derive_recommended_route=lambda steps, category, has_requested_tools: "route",
            ),
        ),
    )

    assert plan.primary_category == "route_planning"
    assert plan.execution_mode == "single_step"
    assert plan.recommended_route == "route"
    assert [step.executor for step in plan.steps] == ["route"]


def test_build_fallback_plan_marks_requested_tool_flow_as_tool_route() -> None:
    plan = build_fallback_plan(
        state=AgentState(
            latest_user_message="帮我算 1+1",
            requested_tool_names=["calculator"],
        ),
        callbacks=FallbackPlanCallbacks(
            resolve_planner_classification=lambda message, tools, raw_category: (
                PlannerClassificationContext(
                    primary_category="general",
                    general_tool_name=None,
                )
            ),
            build_steps=lambda category, has_requested_tools, general_tool_name, message: [
                ExecutionStep(
                    step_id="tool_1",
                    executor="tool",
                    goal="执行工具",
                )
            ],
            finalization_callbacks=ExecutionPlanFinalizationCallbacks(
                resolve_execution_mode=lambda steps: "single_step",
                derive_recommended_route=lambda steps, category, has_requested_tools: "tool",
            ),
        ),
    )

    assert plan.primary_category == "general"
    assert plan.recommended_route == "tool"
