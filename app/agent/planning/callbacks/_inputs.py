"""Callback 工厂函数的输入参数 DTO。

将参数超过 5 个的工厂函数的 keyword-only 参数封装为 dataclass，
满足 AGENTS.md "参数不超过 5 个" 的硬标准。所有 DTO 使用 frozen=True，
仅用于参数传递，不承载业务逻辑。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.agent.core.state import ExecutionStep, ProblemCategory
from app.agent.planning.callbacks._protocols import PlannerServiceProtocol
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)

# ═══════════════════════════════════════════════════════════════════════════════
# static_policy_callbacks 用 DTO
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class PrimaryCategoryCallbacksInput:
    """build_primary_category_policy_callbacks 的输入参数。"""

    extract_explicit_road_targets: Callable[[str], list[str]]
    looks_like_od_query: Callable[[str], bool]
    has_direct_traffic_target: Callable[[str], bool]
    looks_like_traffic_status_query: Callable[[str], bool]
    infer_policy_subject: Callable[[str], str | None]
    looks_like_green_channel_free_query: Callable[[str, str], bool]
    looks_like_knowledge_support_query: Callable[[str], bool]
    looks_like_explicit_route_query: Callable[[str], bool]
    looks_like_od_toll_query: Callable[[str], bool]
    looks_like_od_policy_query: Callable[[str], bool]
    should_force_multi_road_traffic: Callable[[str], bool]
    resolve_general_tool_name: Callable[[str], str | None]


@dataclass(frozen=True)
class RouteHelperCallbacksInput:
    """build_route_helper_policy_callbacks 的输入参数。"""

    looks_like_knowledge_support_query: Callable[[str], bool]
    normalize_traffic_target: Callable[[str], str]
    extract_explicit_road_targets: Callable[[str], list[str]]
    infer_traffic_context: Callable[[str, str, list[str]], object]
    looks_like_soft_traffic_status_query: Callable[[str], bool]
    looks_like_od_query: Callable[[str], bool]
    normalize_traffic_road_candidate: Callable[[str], str | None]
    looks_like_generic_highway_report_query: Callable[[str], bool]


@dataclass(frozen=True)
class QueryIntentCallbacksInput:
    """build_query_intent_policy_callbacks 的输入参数。"""

    extract_explicit_road_targets: Callable[[str], list[str]]
    normalize_traffic_target: Callable[[str], str]
    infer_traffic_context: Callable[[str, str, list[str]], object]
    looks_like_soft_traffic_status_query: Callable[[str], bool]
    looks_like_od_query: Callable[[str], bool]
    normalize_traffic_road_candidate: Callable[[str], str | None]
    looks_like_generic_highway_report_query: Callable[[str], bool]
    looks_like_explicit_route_query: Callable[[str], bool]
    looks_like_toll_station_attribution_query: Callable[[str], bool]
    match_knowledge_support_query: Callable[[str], object]
    infer_od_policy_subject: Callable[[str], str | None]
    looks_like_traffic_query_v1: Callable[[str], bool]


@dataclass(frozen=True)
class QueryIntentConfigInput:
    """build_query_intent_policy_config 的输入参数。"""

    time_query_keywords: tuple[str, ...]
    calculation_keywords: tuple[str, ...]
    traffic_status_hard_keywords: tuple[str, ...]
    od_toll_query_keywords: tuple[str, ...]
    od_policy_intent_keywords: tuple[str, ...]
    od_policy_subject_keywords: tuple[str, ...]
    direct_traffic_target_keywords: tuple[str, ...]
    direct_traffic_alias_pattern: object
    side_location_pattern: object


# ═══════════════════════════════════════════════════════════════════════════════
# step_callbacks 用 DTO
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class StepMetadataCallbacksInput:
    """build_step_metadata_inference_callbacks 的输入参数。"""

    extract_od_pair: Callable[[str], dict[str, str] | None]
    infer_travel_mode: Callable[[str], str | None]
    normalize_traffic_target: Callable[[str], str]
    extract_explicit_road_targets: Callable[[str], list[str]]
    infer_time_range: Callable[[str], str | None]
    infer_traffic_focus: Callable[[str], str | None]
    infer_service_keyword: Callable[[str], str | None]
    infer_service_facility_type: Callable[[str], str | None]
    strip_query_prefix: Callable[[str], str]
    infer_policy_query_type: Callable[[str], str]
    infer_policy_keywords: Callable[[str], list[str]]
    infer_policy_subject: Callable[[str], str | None]
    infer_od_policy_subject: Callable[[str], str | None]
    infer_policy_focus: Callable[[str], str | None]
    infer_report_scope: Callable[[str], str | None]
    infer_report_compare_mode: Callable[[str], str | None]
    resolve_general_tool_name: Callable[[str], str | None]
    infer_answer_focus: Callable[[str, ProblemCategory], str | None]
    looks_like_od_query: Callable[[str], bool]


@dataclass(frozen=True)
class PlannerStepsInput:
    """build_planner_steps 的输入参数。"""

    primary_category: ProblemCategory
    has_requested_tools: bool
    general_tool_name: str | None
    latest_user_message: str
    answer_metadata: dict[str, object] | None
    enrich_step_metadata: Callable[..., Any]
    service_cls: PlannerServiceProtocol


# ═══════════════════════════════════════════════════════════════════════════════
# assembly_callbacks 用 DTO
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class PlannerLlmAssemblyInput:
    """build_planner_llm_plan_assembly_callbacks 的输入参数。"""

    extract_step_metadata: Callable[..., Any]
    should_rebuild_steps_for_primary_category: Callable[..., Any]
    build_steps: Callable[..., Any]
    enrich_step_metadata: Callable[..., Any]
    should_ignore_llm_clarification: Callable[..., Any]
    coerce_bool: Callable[[object], bool]
    finalization_callbacks: ExecutionPlanFinalizationCallbacks


@dataclass(frozen=True)
class LlmAssemblyInput:
    """build_llm_plan_assembly_callbacks 的输入参数。"""

    extract_answer_metadata: Callable[[list[ExecutionStep]], dict[str, object] | None]
    should_rebuild_steps: Callable[[list[ExecutionStep], ProblemCategory, str], bool]
    build_steps: Callable[
        [ProblemCategory, bool, str | None, str, dict[str, object] | None],
        list[ExecutionStep],
    ]
    enrich_answer_metadata: Callable[
        [dict[str, object], str, ProblemCategory],
        dict[str, object],
    ]
    should_ignore_llm_clarification: Callable[[str, ProblemCategory], bool]
    coerce_bool: Callable[[object], bool]
    finalization_callbacks: ExecutionPlanFinalizationCallbacks
