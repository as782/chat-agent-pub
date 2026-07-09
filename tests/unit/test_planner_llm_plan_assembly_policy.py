"""Planner LLM 计划组装策略单元测试。"""

from __future__ import annotations

from app.agent.core.state import ExecutionStep
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.llm_plan_assembly_policy import (
    LlmPlanAssemblyCallbacks,
    build_execution_plan,
    normalize_clarification,
    resolve_steps_from_llm_plan,
)


def _build_callbacks() -> LlmPlanAssemblyCallbacks:
    return LlmPlanAssemblyCallbacks(
        extract_answer_metadata=lambda steps: next(
            (dict(step.metadata) for step in steps if step.executor == "answer" and step.metadata),
            None,
        ),
        should_rebuild_steps=lambda steps, primary_category, latest_user_message: (
            primary_category == "route_planning"
            and [step.executor for step in steps if step.executor != "answer"] != ["route"]
        ),
        build_steps=lambda primary_category, has_requested_tools, general_tool_name, latest_user_message, answer_metadata: [
            ExecutionStep(step_id="route_1", executor="route", goal="查询路线"),
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="总结结果",
                depends_on=["route_1"],
                metadata=dict(answer_metadata or {}),
            ),
        ],
        enrich_answer_metadata=lambda metadata, latest_user_message, primary_category: {
            **metadata,
            "enriched": True,
        },
        should_ignore_llm_clarification=lambda latest_user_message, primary_category: (
            "到" in latest_user_message
        ),
        coerce_bool=lambda value: value is True,
        finalization_callbacks=ExecutionPlanFinalizationCallbacks(
            resolve_execution_mode=lambda steps: "single_step",
            derive_recommended_route=lambda steps, primary_category, has_requested_tools: "route",
        ),
    )


def test_resolve_steps_from_llm_plan_preserves_rebuilt_answer_metadata() -> None:
    steps = resolve_steps_from_llm_plan(
        llm_steps=[
            ExecutionStep(step_id="traffic_1", executor="traffic", goal="查路况"),
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="总结",
                metadata={"focus": "拥堵状态"},
            ),
        ],
        primary_category="route_planning",
        has_requested_tools=False,
        general_tool_name=None,
        latest_user_message="衢州到杭州堵不堵",
        callbacks=_build_callbacks(),
    )

    assert [step.executor for step in steps] == ["route", "answer"]
    assert steps[1].metadata["focus"] == "拥堵状态"
    assert steps[1].metadata["enriched"] is True


def test_normalize_clarification_ignores_od_route_questions() -> None:
    need_clarification, clarification_question = normalize_clarification(
        need_clarification_value=True,
        clarification_question_value="请补充说明",
        latest_user_message="北京到上海堵吗",
        primary_category="route_planning",
        callbacks=_build_callbacks(),
    )

    assert need_clarification is False
    assert clarification_question is None


def test_build_execution_plan_uses_resolved_execution_mode() -> None:
    plan = build_execution_plan(
        primary_category="route_planning",
        steps=[ExecutionStep(step_id="route_1", executor="route", goal="查询路线")],
        has_requested_tools=False,
        need_clarification=False,
        clarification_question=None,
        callbacks=_build_callbacks(),
    )

    assert plan.primary_category == "route_planning"
    assert plan.execution_mode == "single_step"
    assert plan.recommended_route == "route"
