"""Planner LLM 计划组装策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.agent.core.state import ExecutionPlan, ExecutionStep, ProblemCategory
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
    finalize_execution_plan,
)


@dataclass(frozen=True, slots=True)
class LlmPlanAssemblyCallbacks:
    """LLM 计划组装依赖的 callback 集。"""

    extract_answer_metadata: Callable[[list[ExecutionStep]], dict[str, object] | None]
    should_rebuild_steps: Callable[[list[ExecutionStep], ProblemCategory, str], bool]
    build_steps: Callable[
        [ProblemCategory, bool, str | None, str, dict[str, object] | None],
        list[ExecutionStep],
    ]
    enrich_answer_metadata: Callable[[dict[str, object], str, ProblemCategory], dict[str, object]]
    should_ignore_llm_clarification: Callable[[str, ProblemCategory], bool]
    coerce_bool: Callable[[object], bool]
    finalization_callbacks: ExecutionPlanFinalizationCallbacks


def resolve_steps_from_llm_plan(
    *,
    llm_steps: list[ExecutionStep],
    primary_category: ProblemCategory,
    has_requested_tools: bool,
    general_tool_name: str | None,
    latest_user_message: str,
    callbacks: LlmPlanAssemblyCallbacks,
) -> list[ExecutionStep]:
    """根据 LLM 输出和稳定规则决定最终 steps。"""

    answer_metadata = callbacks.extract_answer_metadata(llm_steps)
    should_rebuild_steps = callbacks.should_rebuild_steps(
        llm_steps,
        primary_category,
        latest_user_message,
    )
    steps = [] if should_rebuild_steps else list(llm_steps)
    if not steps:
        steps = callbacks.build_steps(
            primary_category,
            has_requested_tools,
            general_tool_name,
            latest_user_message,
            answer_metadata,
        )
        if should_rebuild_steps and answer_metadata is not None:
            answer_step_metadata = callbacks.enrich_answer_metadata(
                dict(answer_metadata),
                latest_user_message,
                primary_category,
            )
            for step in steps:
                if step.executor == "answer":
                    step.metadata = answer_step_metadata
                    break
    return steps


def normalize_clarification(
    *,
    need_clarification_value: object,
    clarification_question_value: object,
    latest_user_message: str,
    primary_category: ProblemCategory,
    callbacks: LlmPlanAssemblyCallbacks,
) -> tuple[bool, str | None]:
    """规整 clarification 字段，并处理应忽略的场景。"""

    need_clarification = callbacks.coerce_bool(need_clarification_value)
    clarification_question = (
        clarification_question_value if isinstance(clarification_question_value, str) else None
    )
    if callbacks.should_ignore_llm_clarification(latest_user_message, primary_category):
        return False, None
    return need_clarification, clarification_question


def build_execution_plan(
    *,
    primary_category: ProblemCategory,
    steps: list[ExecutionStep],
    has_requested_tools: bool,
    need_clarification: bool,
    clarification_question: str | None,
    callbacks: LlmPlanAssemblyCallbacks,
) -> ExecutionPlan:
    """根据已决策的 plan 组成部分构造 ExecutionPlan。"""

    return finalize_execution_plan(
        primary_category=primary_category,
        steps=steps,
        has_requested_tools=has_requested_tools,
        need_clarification=need_clarification,
        clarification_question=clarification_question,
        callbacks=callbacks.finalization_callbacks,
    )
