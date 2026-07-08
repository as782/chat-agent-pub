"""ExecutionPlan 最终组装策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.agent.core.state import (
    AgentRoute,
    ExecutionMode,
    ExecutionPlan,
    ExecutionStep,
    ProblemCategory,
)


@dataclass(frozen=True, slots=True)
class ExecutionPlanFinalizationCallbacks:
    """ExecutionPlan 组装依赖的 callback 集。"""

    resolve_execution_mode: Callable[[list[ExecutionStep]], ExecutionMode]
    derive_recommended_route: Callable[[list[ExecutionStep], ProblemCategory, bool], AgentRoute]


def finalize_execution_plan(
    *,
    primary_category: ProblemCategory,
    steps: list[ExecutionStep],
    has_requested_tools: bool,
    need_clarification: bool = False,
    clarification_question: str | None = None,
    callbacks: ExecutionPlanFinalizationCallbacks,
) -> ExecutionPlan:
    """根据 steps 与分类上下文产出最终 ExecutionPlan。"""

    return ExecutionPlan(
        primary_category=primary_category,
        execution_mode=callbacks.resolve_execution_mode(steps),
        recommended_route=callbacks.derive_recommended_route(
            steps,
            primary_category,
            has_requested_tools,
        ),
        need_clarification=need_clarification,
        clarification_question=clarification_question,
        steps=steps,
    )
