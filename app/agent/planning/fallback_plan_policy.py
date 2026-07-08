"""Planner fallback plan 组合策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.agent.core.state import AgentState, ExecutionPlan, ExecutionStep
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
    finalize_execution_plan,
)
from app.agent.planning.primary_category_policy import PlannerClassificationContext


@dataclass(frozen=True, slots=True)
class FallbackPlanCallbacks:
    """fallback plan 组合依赖的 callback 集。"""

    resolve_planner_classification: Callable[
        [str, list[str] | None, str | None],
        PlannerClassificationContext,
    ]
    build_steps: Callable[[str, bool, str | None, str], list[ExecutionStep]]
    finalization_callbacks: ExecutionPlanFinalizationCallbacks


def build_fallback_plan(
    *,
    state: AgentState,
    callbacks: FallbackPlanCallbacks,
) -> ExecutionPlan:
    """在 LLM planner 不可用时，使用规则生成保底计划。"""

    requested_tool_names = state.get("requested_tool_names") or []
    latest_user_message = str(state.get("latest_user_message", ""))
    classification = callbacks.resolve_planner_classification(
        latest_user_message,
        requested_tool_names,
        None,
    )
    has_requested_tools = bool(requested_tool_names)
    steps = callbacks.build_steps(
        classification.primary_category,
        has_requested_tools,
        classification.general_tool_name,
        latest_user_message,
    )
    return finalize_execution_plan(
        primary_category=classification.primary_category,
        steps=steps,
        has_requested_tools=has_requested_tools,
        callbacks=callbacks.finalization_callbacks,
    )
