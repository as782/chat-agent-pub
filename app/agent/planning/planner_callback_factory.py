"""Planner callback / config factory。"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.planning.clarification_policy import should_ignore_llm_clarification
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.llm_plan_assembly_policy import LlmPlanAssemblyCallbacks
from app.agent.planning.policy_query_policy import (
    PolicyQueryPolicyCallbacks,
    PolicyQueryPolicyConfig,
)
from app.agent.planning.primary_category_policy import (
    PrimaryCategoryPolicyCallbacks,
    PrimaryCategoryPolicyConfig,
)
from app.agent.planning.query_intent_policy import (
    QueryIntentPolicyCallbacks,
    QueryIntentPolicyConfig,
)
from app.agent.planning.route_helper_policy import (
    RouteHelperPolicyCallbacks,
    RouteHelperPolicyConfig,
)
from app.agent.planning.step_building_policy import StepBuildingCallbacks, build_steps
from app.agent.planning.step_contract_policy import (
    coerce_steps,
    should_rebuild_steps_for_primary_category,
)
from app.agent.planning.step_metadata_inference_policy import StepMetadataInferenceCallbacks
from app.agent.state import AgentRoute, ExecutionMode, ExecutionStep, ProblemCategory


def build_primary_category_policy_callbacks(
    *,
    extract_explicit_road_targets: Callable[[str], list[str]],
    looks_like_od_query: Callable[[str], bool],
    has_direct_traffic_target: Callable[[str], bool],
    looks_like_traffic_status_query: Callable[[str], bool],
    infer_policy_subject: Callable[[str], str | None],
    looks_like_green_channel_free_query: Callable[[str, str], bool],
    looks_like_knowledge_support_query: Callable[[str], bool],
    looks_like_explicit_route_query: Callable[[str], bool],
    looks_like_od_toll_query: Callable[[str], bool],
    looks_like_od_policy_query: Callable[[str], bool],
    should_force_multi_road_traffic: Callable[[str], bool],
    resolve_general_tool_name: Callable[[str], str | None],
) -> PrimaryCategoryPolicyCallbacks:
    return PrimaryCategoryPolicyCallbacks(
        extract_explicit_road_targets=extract_explicit_road_targets,
        looks_like_od_query=looks_like_od_query,
        has_direct_traffic_target=has_direct_traffic_target,
        looks_like_traffic_status_query=looks_like_traffic_status_query,
        infer_policy_subject=infer_policy_subject,
        looks_like_green_channel_free_query=(
            lambda message, subject: looks_like_green_channel_free_query(
                message,
                subject=subject,
            )
        ),
        looks_like_knowledge_support_query=looks_like_knowledge_support_query,
        looks_like_explicit_route_query=looks_like_explicit_route_query,
        looks_like_od_toll_query=looks_like_od_toll_query,
        looks_like_od_policy_query=looks_like_od_policy_query,
        should_force_multi_road_traffic=should_force_multi_road_traffic,
        resolve_general_tool_name=resolve_general_tool_name,
    )


def build_primary_category_policy_config(
    *,
    network_scope_keywords: tuple[str, ...],
    network_traffic_keywords: tuple[str, ...],
    direct_traffic_target_keywords: tuple[str, ...],
) -> PrimaryCategoryPolicyConfig:
    return PrimaryCategoryPolicyConfig(
        network_scope_keywords=network_scope_keywords,
        network_traffic_keywords=network_traffic_keywords,
        direct_traffic_target_keywords=direct_traffic_target_keywords,
    )


def build_policy_query_policy_callbacks(
    *,
    match_knowledge_support_query: Callable[[str], object],
    looks_like_od_policy_query: Callable[[str], bool],
    looks_like_od_fee_or_free_query: Callable[[str], bool],
    deduplicate_strings: Callable[[list[str]], list[str]],
) -> PolicyQueryPolicyCallbacks:
    return PolicyQueryPolicyCallbacks(
        match_knowledge_support_query=match_knowledge_support_query,
        looks_like_od_policy_query=looks_like_od_policy_query,
        looks_like_od_fee_or_free_query=looks_like_od_fee_or_free_query,
        deduplicate_strings=deduplicate_strings,
    )


def build_policy_query_policy_config(
    *,
    od_route_patterns: tuple[object, ...],
    od_policy_subject_prefixes: tuple[str, ...],
    od_policy_generic_subjects: tuple[str, ...],
) -> PolicyQueryPolicyConfig:
    return PolicyQueryPolicyConfig(
        od_route_patterns=od_route_patterns,
        od_policy_subject_prefixes=od_policy_subject_prefixes,
        od_policy_generic_subjects=od_policy_generic_subjects,
    )


def build_route_helper_policy_callbacks(
    *,
    looks_like_knowledge_support_query: Callable[[str], bool],
    normalize_traffic_target: Callable[[str], str],
    extract_explicit_road_targets: Callable[[str], list[str]],
    infer_traffic_context: Callable[[str, str, list[str]], object],
    looks_like_soft_traffic_status_query: Callable[[str], bool],
    looks_like_od_query: Callable[[str], bool],
    normalize_traffic_road_candidate: Callable[[str], str | None],
    looks_like_generic_highway_report_query: Callable[[str], bool],
) -> RouteHelperPolicyCallbacks:
    return RouteHelperPolicyCallbacks(
        looks_like_knowledge_support_query=looks_like_knowledge_support_query,
        normalize_traffic_target=normalize_traffic_target,
        extract_explicit_road_targets=extract_explicit_road_targets,
        infer_traffic_context=(
            lambda message, normalized_target, explicit_roads: infer_traffic_context(
                message=message,
                normalized_target=normalized_target,
                explicit_roads=explicit_roads,
            )
        ),
        looks_like_soft_traffic_status_query=looks_like_soft_traffic_status_query,
        looks_like_od_query=looks_like_od_query,
        normalize_traffic_road_candidate=normalize_traffic_road_candidate,
        looks_like_generic_highway_report_query=looks_like_generic_highway_report_query,
    )


def build_route_helper_policy_config(
    *,
    od_route_patterns: tuple[object, ...],
    explicit_route_query_keywords: tuple[str, ...],
    direct_traffic_alias_pattern: object,
) -> RouteHelperPolicyConfig:
    return RouteHelperPolicyConfig(
        od_route_patterns=od_route_patterns,
        explicit_route_query_keywords=explicit_route_query_keywords,
        direct_traffic_alias_pattern=direct_traffic_alias_pattern,
    )


def build_query_intent_policy_callbacks(
    *,
    extract_explicit_road_targets: Callable[[str], list[str]],
    normalize_traffic_target: Callable[[str], str],
    infer_traffic_context: Callable[[str, str, list[str]], object],
    looks_like_soft_traffic_status_query: Callable[[str], bool],
    looks_like_od_query: Callable[[str], bool],
    normalize_traffic_road_candidate: Callable[[str], str | None],
    looks_like_generic_highway_report_query: Callable[[str], bool],
    looks_like_explicit_route_query: Callable[[str], bool],
    looks_like_toll_station_attribution_query: Callable[[str], bool],
    match_knowledge_support_query: Callable[[str], object],
    infer_od_policy_subject: Callable[[str], str | None],
    looks_like_traffic_query_v1: Callable[[str], bool],
) -> QueryIntentPolicyCallbacks:
    return QueryIntentPolicyCallbacks(
        extract_explicit_road_targets=extract_explicit_road_targets,
        normalize_traffic_target=normalize_traffic_target,
        infer_traffic_context=(
            lambda message, normalized_target, explicit_roads: infer_traffic_context(
                message=message,
                normalized_target=normalized_target,
                explicit_roads=explicit_roads,
            )
        ),
        looks_like_soft_traffic_status_query=looks_like_soft_traffic_status_query,
        looks_like_od_query=looks_like_od_query,
        normalize_traffic_road_candidate=normalize_traffic_road_candidate,
        looks_like_generic_highway_report_query=looks_like_generic_highway_report_query,
        looks_like_explicit_route_query=looks_like_explicit_route_query,
        looks_like_toll_station_attribution_query=looks_like_toll_station_attribution_query,
        match_knowledge_support_query=match_knowledge_support_query,
        infer_od_policy_subject=infer_od_policy_subject,
        looks_like_traffic_query_v1=looks_like_traffic_query_v1,
    )


def build_query_intent_policy_config(
    *,
    time_query_keywords: tuple[str, ...],
    calculation_keywords: tuple[str, ...],
    traffic_status_hard_keywords: tuple[str, ...],
    od_toll_query_keywords: tuple[str, ...],
    od_policy_intent_keywords: tuple[str, ...],
    od_policy_subject_keywords: tuple[str, ...],
    direct_traffic_target_keywords: tuple[str, ...],
    direct_traffic_alias_pattern: object,
    side_location_pattern: object,
) -> QueryIntentPolicyConfig:
    return QueryIntentPolicyConfig(
        time_query_keywords=time_query_keywords,
        calculation_keywords=calculation_keywords,
        traffic_status_hard_keywords=traffic_status_hard_keywords,
        od_toll_query_keywords=od_toll_query_keywords,
        od_policy_intent_keywords=od_policy_intent_keywords,
        od_policy_subject_keywords=od_policy_subject_keywords,
        direct_traffic_target_keywords=direct_traffic_target_keywords,
        direct_traffic_alias_pattern=direct_traffic_alias_pattern,
        side_location_pattern=side_location_pattern,
    )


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


def build_step_metadata_inference_callbacks(
    *,
    extract_od_pair,
    infer_travel_mode,
    normalize_traffic_target,
    extract_explicit_road_targets,
    infer_time_range,
    infer_traffic_focus,
    infer_service_keyword,
    infer_service_facility_type,
    strip_query_prefix,
    infer_policy_query_type,
    infer_policy_keywords,
    infer_policy_subject,
    infer_od_policy_subject,
    infer_policy_focus,
    infer_report_scope,
    infer_report_compare_mode,
    resolve_general_tool_name,
    infer_answer_focus,
    looks_like_od_query,
) -> StepMetadataInferenceCallbacks:
    return StepMetadataInferenceCallbacks(
        extract_od_pair=extract_od_pair,
        infer_travel_mode=infer_travel_mode,
        normalize_traffic_target=normalize_traffic_target,
        extract_explicit_road_targets=extract_explicit_road_targets,
        infer_time_range=infer_time_range,
        infer_traffic_focus=infer_traffic_focus,
        infer_service_keyword=infer_service_keyword,
        infer_service_facility_type=infer_service_facility_type,
        strip_query_prefix=strip_query_prefix,
        infer_policy_query_type=infer_policy_query_type,
        infer_policy_keywords=infer_policy_keywords,
        infer_policy_subject=infer_policy_subject,
        infer_od_policy_subject=infer_od_policy_subject,
        infer_policy_focus=infer_policy_focus,
        infer_report_scope=infer_report_scope,
        infer_report_compare_mode=infer_report_compare_mode,
        resolve_general_tool_name=resolve_general_tool_name,
        infer_answer_focus=infer_answer_focus,
        looks_like_od_query=looks_like_od_query,
    )


def build_planner_step_metadata_inference_callbacks(
    *,
    service_cls,
) -> StepMetadataInferenceCallbacks:
    return build_step_metadata_inference_callbacks(
        extract_od_pair=service_cls._extract_od_pair,
        infer_travel_mode=service_cls._infer_travel_mode,
        normalize_traffic_target=service_cls._normalize_traffic_target,
        extract_explicit_road_targets=service_cls._extract_explicit_road_targets,
        infer_time_range=service_cls._infer_time_range,
        infer_traffic_focus=service_cls._infer_traffic_focus,
        infer_service_keyword=service_cls._infer_service_keyword,
        infer_service_facility_type=service_cls._infer_service_facility_type,
        strip_query_prefix=service_cls._strip_query_prefix,
        infer_policy_query_type=service_cls._infer_policy_query_type,
        infer_policy_keywords=service_cls._infer_policy_keywords,
        infer_policy_subject=service_cls._infer_policy_subject,
        infer_od_policy_subject=service_cls._infer_od_policy_subject,
        infer_policy_focus=service_cls._infer_policy_focus,
        infer_report_scope=service_cls._infer_report_scope,
        infer_report_compare_mode=service_cls._infer_report_compare_mode,
        resolve_general_tool_name=service_cls._resolve_general_tool_name,
        infer_answer_focus=service_cls._infer_answer_focus,
        looks_like_od_query=service_cls._looks_like_od_query,
    )


def build_step_building_callbacks(
    *,
    enrich_step_metadata,
    latest_user_message: str,
    primary_category: ProblemCategory,
    looks_like_od_query,
    looks_like_od_policy_query,
    looks_like_od_toll_query,
) -> StepBuildingCallbacks:
    return StepBuildingCallbacks(
        enrich_step_metadata=lambda executor, metadata: enrich_step_metadata(
            executor=executor,
            metadata=metadata,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
        ),
        looks_like_od_query=looks_like_od_query,
        looks_like_od_policy_query=looks_like_od_policy_query,
        looks_like_od_toll_query=looks_like_od_toll_query,
    )


def build_planner_step_building_callbacks(
    *,
    enrich_step_metadata,
    latest_user_message: str,
    primary_category: ProblemCategory,
    service_cls,
) -> StepBuildingCallbacks:
    return build_step_building_callbacks(
        enrich_step_metadata=enrich_step_metadata,
        latest_user_message=latest_user_message,
        primary_category=primary_category,
        looks_like_od_query=service_cls._looks_like_od_query,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
        looks_like_od_toll_query=service_cls._looks_like_od_toll_query,
    )


def build_planner_steps(
    *,
    primary_category: ProblemCategory,
    has_requested_tools: bool,
    general_tool_name: str | None = None,
    latest_user_message: str = "",
    answer_metadata: dict[str, object] | None = None,
    enrich_step_metadata,
    service_cls,
) -> list[ExecutionStep]:
    return build_steps(
        primary_category=primary_category,
        has_requested_tools=has_requested_tools,
        general_tool_name=general_tool_name,
        latest_user_message=latest_user_message,
        answer_metadata=answer_metadata,
        callbacks=build_planner_step_building_callbacks(
            enrich_step_metadata=enrich_step_metadata,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
            service_cls=service_cls,
        ),
    )


def build_planner_coerce_steps(*, enrich_step_metadata):
    def _coerce(
        value: object,
        *,
        latest_user_message: str = "",
        primary_category: ProblemCategory = "general",
    ) -> list[ExecutionStep]:
        return coerce_steps(
            value,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
            enrich_step_metadata=lambda executor, metadata: enrich_step_metadata(
                executor=executor,
                metadata=metadata,
                latest_user_message=latest_user_message,
                primary_category=primary_category,
            ),
        )
    return _coerce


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
