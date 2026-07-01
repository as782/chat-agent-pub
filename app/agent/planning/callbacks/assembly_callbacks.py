"""Execution plan finalization and LLM plan assembly callback factories.

Consolidates factory functions for execution-plan finalization,
LLM plan assembly, and clarification/rebuild adapters — previously
mixed into planner_callback_factory.py.
"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.planning.clarification_policy import should_ignore_llm_clarification
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.llm_plan_assembly_policy import LlmPlanAssemblyCallbacks
from app.agent.planning.step_contract_policy import should_rebuild_steps_for_primary_category
from app.agent.state import AgentRoute, ExecutionMode, ExecutionStep, ProblemCategory


def build_execution_plan_finalization_callbacks(
    *,
    resolve_execution_mode: Callable[[list[ExecutionStep]], ExecutionMode],
    derive_recommended_route: Callable[[list[ExecutionStep], ProblemCategory, bool], AgentRoute],
) -> ExecutionPlanFinalizationCallbacks:
    return ExecutionPlanFinalizationCallbacks(
        resolve_execution_mode=resolve_execution_mode,
        derive_recommended_route=derive_recommended_route,
    )


def build_planner_execution_plan_finalization_callbacks(
    *,
    resolve_execution_mode: Callable[[list[ExecutionStep]], ExecutionMode],
    derive_recommended_route,
) -> ExecutionPlanFinalizationCallbacks:
    return build_execution_plan_finalization_callbacks(
        resolve_execution_mode=resolve_execution_mode,
        derive_recommended_route=lambda steps, primary_category, has_requested_tools: (
            derive_recommended_route(
                steps=steps,
                primary_category=primary_category,
                has_requested_tools=has_requested_tools,
            )
        ),
    )


def build_planner_should_ignore_llm_clarification(
    *,
    service_cls,
    policy_scope_keywords: tuple[str, ...],
):
    return lambda *, latest_user_message, primary_category: should_ignore_llm_clarification(
        latest_user_message=latest_user_message,
        primary_category=primary_category,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
        infer_policy_subject=service_cls._infer_policy_subject,
        looks_like_green_channel_free_query=lambda message, subject: (
            service_cls._looks_like_green_channel_free_query(message, subject=subject)
        ),
        looks_like_od_query=service_cls._looks_like_od_query,
        policy_scope_keywords=policy_scope_keywords,
    )


def build_planner_should_rebuild_steps_for_primary_category(*, service_cls):
    return lambda *, steps, primary_category, latest_user_message="": should_rebuild_steps_for_primary_category(  # noqa: E501
        steps=steps,
        primary_category=primary_category,
        latest_user_message=latest_user_message,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
    )


def build_planner_llm_plan_assembly_callbacks(
    *,
    extract_step_metadata,
    should_rebuild_steps_for_primary_category,
    build_steps,
    enrich_step_metadata,
    should_ignore_llm_clarification,
    coerce_bool: Callable[[object], bool],
    finalization_callbacks: ExecutionPlanFinalizationCallbacks,
) -> LlmPlanAssemblyCallbacks:
    return build_llm_plan_assembly_callbacks(
        extract_answer_metadata=lambda steps: extract_step_metadata(
            steps=steps,
            executor="answer",
        ),
        should_rebuild_steps=lambda steps, primary_category, latest_user_message: (
            should_rebuild_steps_for_primary_category(
                steps=steps,
                primary_category=primary_category,
                latest_user_message=latest_user_message,
            )
        ),
        build_steps=lambda primary_category, has_requested_tools, general_tool_name, latest_user_message, answer_metadata: build_steps(  # noqa: E501
                primary_category=primary_category,
                has_requested_tools=has_requested_tools,
                general_tool_name=general_tool_name,
                latest_user_message=latest_user_message,
                answer_metadata=answer_metadata,
        ),
        enrich_answer_metadata=lambda metadata, latest_user_message, primary_category: enrich_step_metadata(  # noqa: E501
            executor="answer",
            metadata=metadata,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
        ),
        should_ignore_llm_clarification=lambda latest_user_message, primary_category: (
            should_ignore_llm_clarification(
                latest_user_message=latest_user_message,
                primary_category=primary_category,
            )
        ),
        coerce_bool=coerce_bool,
        finalization_callbacks=finalization_callbacks,
    )


def build_llm_plan_assembly_callbacks(
    *,
    extract_answer_metadata: Callable[[list[ExecutionStep]], dict[str, object] | None],
    should_rebuild_steps: Callable[[list[ExecutionStep], ProblemCategory, str], bool],
    build_steps: Callable[
        [ProblemCategory, bool, str | None, str, dict[str, object] | None],
        list[ExecutionStep],
    ],
    enrich_answer_metadata: Callable[[dict[str, object], str, ProblemCategory], dict[str, object]],
    should_ignore_llm_clarification: Callable[[str, ProblemCategory], bool],
    coerce_bool: Callable[[object], bool],
    finalization_callbacks: ExecutionPlanFinalizationCallbacks,
) -> LlmPlanAssemblyCallbacks:
    return LlmPlanAssemblyCallbacks(
        extract_answer_metadata=extract_answer_metadata,
        should_rebuild_steps=should_rebuild_steps,
        build_steps=build_steps,
        enrich_answer_metadata=enrich_answer_metadata,
        should_ignore_llm_clarification=should_ignore_llm_clarification,
        coerce_bool=coerce_bool,
        finalization_callbacks=finalization_callbacks,
    )
