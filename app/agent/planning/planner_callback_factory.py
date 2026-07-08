"""Planner callback / config 统一入口（facade）。

本模块是 planner callback 工厂的兼容层 facade，职责如下：
- 对参数 ≤ 5 的函数直接重导出 callbacks 子模块的实现。
- 对参数 > 5 的函数以 keyword-only 签名提供兼容层，
  内部组装 DTO 后委托到 callbacks 子模块。
- 保持原有 4 个调用方零修改。

真实实现已下沉到 callbacks/ 子模块，子模块的公开函数接收 DTO 入参。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.agent.core.state import ExecutionStep, ProblemCategory
from app.agent.planning.callbacks import assembly_callbacks as _assembly
from app.agent.planning.callbacks import static_policy_callbacks as _static
from app.agent.planning.callbacks import step_callbacks as _step
from app.agent.planning.callbacks._inputs import (
    LlmAssemblyInput,
    PlannerLlmAssemblyInput,
    PlannerStepsInput,
    PrimaryCategoryCallbacksInput,
    QueryIntentCallbacksInput,
    QueryIntentConfigInput,
    RouteHelperCallbacksInput,
    StepMetadataCallbacksInput,
)
from app.agent.planning.callbacks._protocols import PlannerServiceProtocol
from app.agent.planning.callbacks.assembly_callbacks import (  # noqa: F401
    build_execution_plan_finalization_callbacks,
    build_planner_execution_plan_finalization_callbacks,
    build_planner_should_ignore_llm_clarification,
    build_planner_should_rebuild_steps_for_primary_category,
)
from app.agent.planning.callbacks.static_policy_callbacks import (  # noqa: F401
    build_policy_query_policy_callbacks,
    build_policy_query_policy_config,
    build_primary_category_policy_config,
    build_route_helper_policy_config,
)
from app.agent.planning.callbacks.step_callbacks import (  # noqa: F401
    build_planner_coerce_steps,
    build_planner_step_building_callbacks,
    build_planner_step_metadata_inference_callbacks,
    build_step_building_callbacks,
)
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.llm_plan_assembly_policy import LlmPlanAssemblyCallbacks
from app.agent.planning.primary_category_policy import PrimaryCategoryPolicyCallbacks
from app.agent.planning.query_intent_policy import (
    QueryIntentPolicyCallbacks,
    QueryIntentPolicyConfig,
)
from app.agent.planning.route_helper_policy import RouteHelperPolicyCallbacks
from app.agent.planning.step_metadata_inference_policy import (
    StepMetadataInferenceCallbacks,
)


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
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    static_policy_callbacks.build_primary_category_policy_callbacks(dto)。
    """
    dto = PrimaryCategoryCallbacksInput(
        extract_explicit_road_targets=extract_explicit_road_targets,
        looks_like_od_query=looks_like_od_query,
        has_direct_traffic_target=has_direct_traffic_target,
        looks_like_traffic_status_query=looks_like_traffic_status_query,
        infer_policy_subject=infer_policy_subject,
        looks_like_green_channel_free_query=looks_like_green_channel_free_query,
        looks_like_knowledge_support_query=looks_like_knowledge_support_query,
        looks_like_explicit_route_query=looks_like_explicit_route_query,
        looks_like_od_toll_query=looks_like_od_toll_query,
        looks_like_od_policy_query=looks_like_od_policy_query,
        should_force_multi_road_traffic=should_force_multi_road_traffic,
        resolve_general_tool_name=resolve_general_tool_name,
    )
    return _static.build_primary_category_policy_callbacks(dto)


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
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    static_policy_callbacks.build_route_helper_policy_callbacks(dto)。
    """
    dto = RouteHelperCallbacksInput(
        looks_like_knowledge_support_query=looks_like_knowledge_support_query,
        normalize_traffic_target=normalize_traffic_target,
        extract_explicit_road_targets=extract_explicit_road_targets,
        infer_traffic_context=infer_traffic_context,
        looks_like_soft_traffic_status_query=looks_like_soft_traffic_status_query,
        looks_like_od_query=looks_like_od_query,
        normalize_traffic_road_candidate=normalize_traffic_road_candidate,
        looks_like_generic_highway_report_query=looks_like_generic_highway_report_query,
    )
    return _static.build_route_helper_policy_callbacks(dto)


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
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    static_policy_callbacks.build_query_intent_policy_callbacks(dto)。
    """
    dto = QueryIntentCallbacksInput(
        extract_explicit_road_targets=extract_explicit_road_targets,
        normalize_traffic_target=normalize_traffic_target,
        infer_traffic_context=infer_traffic_context,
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
    return _static.build_query_intent_policy_callbacks(dto)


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
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    static_policy_callbacks.build_query_intent_policy_config(dto)。
    """
    dto = QueryIntentConfigInput(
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
    return _static.build_query_intent_policy_config(dto)


def build_step_metadata_inference_callbacks(
    *,
    extract_od_pair: Callable[[str], dict[str, str] | None],
    infer_travel_mode: Callable[[str], str | None],
    normalize_traffic_target: Callable[[str], str],
    extract_explicit_road_targets: Callable[[str], list[str]],
    infer_time_range: Callable[[str], str | None],
    infer_traffic_focus: Callable[[str], str | None],
    infer_service_keyword: Callable[[str], str | None],
    infer_service_facility_type: Callable[[str], str | None],
    strip_query_prefix: Callable[[str], str],
    infer_policy_query_type: Callable[[str], str],
    infer_policy_keywords: Callable[[str], list[str]],
    infer_policy_subject: Callable[[str], str | None],
    infer_od_policy_subject: Callable[[str], str | None],
    infer_policy_focus: Callable[[str], str | None],
    infer_report_scope: Callable[[str], str | None],
    infer_report_compare_mode: Callable[[str], str | None],
    resolve_general_tool_name: Callable[[str], str | None],
    infer_answer_focus: Callable[[str, ProblemCategory], str | None],
    looks_like_od_query: Callable[[str], bool],
) -> StepMetadataInferenceCallbacks:
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    step_callbacks.build_step_metadata_inference_callbacks(dto)。
    """
    dto = StepMetadataCallbacksInput(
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
    return _step.build_step_metadata_inference_callbacks(dto)


def build_planner_steps(
    *,
    primary_category: ProblemCategory,
    has_requested_tools: bool,
    general_tool_name: str | None = None,
    latest_user_message: str = "",
    answer_metadata: dict[str, object] | None = None,
    enrich_step_metadata: Callable[..., Any],
    service_cls: PlannerServiceProtocol,
) -> list[ExecutionStep]:
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    step_callbacks.build_planner_steps(dto)。
    """
    dto = PlannerStepsInput(
        primary_category=primary_category,
        has_requested_tools=has_requested_tools,
        general_tool_name=general_tool_name,
        latest_user_message=latest_user_message,
        answer_metadata=answer_metadata,
        enrich_step_metadata=enrich_step_metadata,
        service_cls=service_cls,
    )
    return _step.build_planner_steps(dto)


def build_planner_llm_plan_assembly_callbacks(
    *,
    extract_step_metadata: Callable[..., Any],
    should_rebuild_steps_for_primary_category: Callable[..., Any],
    build_steps: Callable[..., Any],
    enrich_step_metadata: Callable[..., Any],
    should_ignore_llm_clarification: Callable[..., Any],
    coerce_bool: Callable[[object], bool],
    finalization_callbacks: ExecutionPlanFinalizationCallbacks,
) -> LlmPlanAssemblyCallbacks:
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    assembly_callbacks.build_planner_llm_plan_assembly_callbacks(dto)。
    """
    dto = PlannerLlmAssemblyInput(
        extract_step_metadata=extract_step_metadata,
        should_rebuild_steps_for_primary_category=should_rebuild_steps_for_primary_category,
        build_steps=build_steps,
        enrich_step_metadata=enrich_step_metadata,
        should_ignore_llm_clarification=should_ignore_llm_clarification,
        coerce_bool=coerce_bool,
        finalization_callbacks=finalization_callbacks,
    )
    return _assembly.build_planner_llm_plan_assembly_callbacks(dto)


def build_llm_plan_assembly_callbacks(
    *,
    extract_answer_metadata: Callable[[list[ExecutionStep]], dict[str, object] | None],
    should_rebuild_steps: Callable[[list[ExecutionStep], ProblemCategory, str], bool],
    build_steps: Callable[
        [ProblemCategory, bool, str | None, str, dict[str, object] | None],
        list[ExecutionStep],
    ],
    enrich_answer_metadata: Callable[
        [dict[str, object], str, ProblemCategory],
        dict[str, object],
    ],
    should_ignore_llm_clarification: Callable[[str, ProblemCategory], bool],
    coerce_bool: Callable[[object], bool],
    finalization_callbacks: ExecutionPlanFinalizationCallbacks,
) -> LlmPlanAssemblyCallbacks:
    """兼容层 facade：将 keyword-only 参数组装为 DTO，委托到 callbacks 子模块。

    本函数仅用于保持调用方兼容。实际实现见
    assembly_callbacks.build_llm_plan_assembly_callbacks(dto)。
    """
    dto = LlmAssemblyInput(
        extract_answer_metadata=extract_answer_metadata,
        should_rebuild_steps=should_rebuild_steps,
        build_steps=build_steps,
        enrich_answer_metadata=enrich_answer_metadata,
        should_ignore_llm_clarification=should_ignore_llm_clarification,
        coerce_bool=coerce_bool,
        finalization_callbacks=finalization_callbacks,
    )
    return _assembly.build_llm_plan_assembly_callbacks(dto)
