"""Planner 静态 policy callback / config bundle。"""

from __future__ import annotations

from dataclasses import dataclass

from app.agent.planning.planner_callback_factory import (
    build_policy_query_policy_callbacks,
    build_policy_query_policy_config,
    build_primary_category_policy_callbacks,
    build_primary_category_policy_config,
    build_query_intent_policy_callbacks,
    build_query_intent_policy_config,
    build_route_helper_policy_callbacks,
    build_route_helper_policy_config,
)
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
    looks_like_explicit_route_query,
    looks_like_toll_station_attribution_query,
)


@dataclass(frozen=True, slots=True)
class PlannerStaticPolicyBundle:
    """Planner 纯规则层的静态 callback/config 组合。"""

    primary_category_callbacks: PrimaryCategoryPolicyCallbacks
    primary_category_config: PrimaryCategoryPolicyConfig
    policy_query_callbacks: PolicyQueryPolicyCallbacks
    policy_query_config: PolicyQueryPolicyConfig
    route_helper_callbacks: RouteHelperPolicyCallbacks
    route_helper_config: RouteHelperPolicyConfig
    query_intent_callbacks: QueryIntentPolicyCallbacks
    query_intent_config: QueryIntentPolicyConfig


@dataclass(frozen=True, slots=True)
class PlannerStaticPolicyKeywordConfig:
    """Planner 静态 policy bundle 依赖的常量配置。"""

    network_scope_keywords: tuple[str, ...]
    network_traffic_keywords: tuple[str, ...]
    direct_traffic_target_keywords: tuple[str, ...]
    od_route_patterns: tuple[object, ...]
    od_policy_subject_prefixes: tuple[str, ...]
    od_policy_generic_subjects: tuple[str, ...]
    explicit_route_query_keywords: tuple[str, ...]
    direct_traffic_alias_pattern: object
    time_query_keywords: tuple[str, ...]
    calculation_keywords: tuple[str, ...]
    traffic_status_hard_keywords: tuple[str, ...]
    od_toll_query_keywords: tuple[str, ...]
    od_policy_intent_keywords: tuple[str, ...]
    od_policy_subject_keywords: tuple[str, ...]
    side_location_pattern: object


def build_planner_static_policy_bundle(
    *,
    extract_explicit_road_targets,
    looks_like_od_query,
    has_direct_traffic_target,
    looks_like_traffic_status_query,
    infer_policy_subject,
    looks_like_green_channel_free_query,
    looks_like_knowledge_support_query,
    looks_like_explicit_route_query,
    looks_like_od_toll_query,
    looks_like_od_policy_query,
    should_force_multi_road_traffic,
    resolve_general_tool_name,
    match_knowledge_support_query,
    looks_like_od_fee_or_free_query,
    deduplicate_strings,
    normalize_traffic_target,
    infer_traffic_context,
    looks_like_soft_traffic_status_query,
    normalize_traffic_road_candidate,
    looks_like_generic_highway_report_query,
    looks_like_toll_station_attribution_query,
    infer_od_policy_subject,
    looks_like_traffic_query_v1,
    network_scope_keywords: tuple[str, ...],
    network_traffic_keywords: tuple[str, ...],
    direct_traffic_target_keywords: tuple[str, ...],
    od_route_patterns: tuple[object, ...],
    od_policy_subject_prefixes: tuple[str, ...],
    od_policy_generic_subjects: tuple[str, ...],
    explicit_route_query_keywords: tuple[str, ...],
    direct_traffic_alias_pattern: object,
    time_query_keywords: tuple[str, ...],
    calculation_keywords: tuple[str, ...],
    traffic_status_hard_keywords: tuple[str, ...],
    od_toll_query_keywords: tuple[str, ...],
    od_policy_intent_keywords: tuple[str, ...],
    od_policy_subject_keywords: tuple[str, ...],
    side_location_pattern: object,
    ) -> PlannerStaticPolicyBundle:
    return PlannerStaticPolicyBundle(
        primary_category_callbacks=build_primary_category_policy_callbacks(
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
        ),
        primary_category_config=build_primary_category_policy_config(
            network_scope_keywords=network_scope_keywords,
            network_traffic_keywords=network_traffic_keywords,
            direct_traffic_target_keywords=direct_traffic_target_keywords,
        ),
        policy_query_callbacks=build_policy_query_policy_callbacks(
            match_knowledge_support_query=match_knowledge_support_query,
            looks_like_od_policy_query=looks_like_od_policy_query,
            looks_like_od_fee_or_free_query=looks_like_od_fee_or_free_query,
            deduplicate_strings=deduplicate_strings,
        ),
        policy_query_config=build_policy_query_policy_config(
            od_route_patterns=od_route_patterns,
            od_policy_subject_prefixes=od_policy_subject_prefixes,
            od_policy_generic_subjects=od_policy_generic_subjects,
        ),
        route_helper_callbacks=build_route_helper_policy_callbacks(
            looks_like_knowledge_support_query=looks_like_knowledge_support_query,
            normalize_traffic_target=normalize_traffic_target,
            extract_explicit_road_targets=extract_explicit_road_targets,
            infer_traffic_context=infer_traffic_context,
            looks_like_soft_traffic_status_query=looks_like_soft_traffic_status_query,
            looks_like_od_query=looks_like_od_query,
            normalize_traffic_road_candidate=normalize_traffic_road_candidate,
            looks_like_generic_highway_report_query=looks_like_generic_highway_report_query,
        ),
        route_helper_config=build_route_helper_policy_config(
            od_route_patterns=od_route_patterns,
            explicit_route_query_keywords=explicit_route_query_keywords,
            direct_traffic_alias_pattern=direct_traffic_alias_pattern,
        ),
        query_intent_callbacks=build_query_intent_policy_callbacks(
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
        ),
        query_intent_config=build_query_intent_policy_config(
            time_query_keywords=time_query_keywords,
            calculation_keywords=calculation_keywords,
            traffic_status_hard_keywords=traffic_status_hard_keywords,
            od_toll_query_keywords=od_toll_query_keywords,
            od_policy_intent_keywords=od_policy_intent_keywords,
            od_policy_subject_keywords=od_policy_subject_keywords,
            direct_traffic_target_keywords=direct_traffic_target_keywords,
            direct_traffic_alias_pattern=direct_traffic_alias_pattern,
            side_location_pattern=side_location_pattern,
        ),
    )


def build_planner_service_static_policy_bundle(
    *,
    service_cls,
    infer_traffic_context,
    looks_like_traffic_query_v1,
    keyword_config: PlannerStaticPolicyKeywordConfig,
) -> PlannerStaticPolicyBundle:
    """基于 PlannerService 风格的静态 façade 方法与常量构建 bundle。"""

    route_helper_config = build_route_helper_policy_config(
        od_route_patterns=keyword_config.od_route_patterns,
        explicit_route_query_keywords=keyword_config.explicit_route_query_keywords,
        direct_traffic_alias_pattern=keyword_config.direct_traffic_alias_pattern,
    )

    return build_planner_static_policy_bundle(
        extract_explicit_road_targets=service_cls._extract_explicit_road_targets,
        looks_like_od_query=service_cls._looks_like_od_query,
        has_direct_traffic_target=service_cls._has_direct_traffic_target,
        looks_like_traffic_status_query=service_cls._looks_like_traffic_status_query,
        infer_policy_subject=service_cls._infer_policy_subject,
        looks_like_green_channel_free_query=service_cls._looks_like_green_channel_free_query,
        looks_like_knowledge_support_query=service_cls._looks_like_knowledge_support_query,
        looks_like_explicit_route_query=(
            lambda message: looks_like_explicit_route_query(
                message,
                looks_like_od_query=service_cls._looks_like_od_query,
                config=route_helper_config,
            )
        ),
        looks_like_od_toll_query=service_cls._looks_like_od_toll_query,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
        should_force_multi_road_traffic=service_cls._should_force_multi_road_traffic,
        resolve_general_tool_name=service_cls._resolve_general_tool_name,
        match_knowledge_support_query=service_cls._match_knowledge_support_query,
        looks_like_od_fee_or_free_query=service_cls._looks_like_od_fee_or_free_query,
        deduplicate_strings=service_cls._deduplicate_strings,
        normalize_traffic_target=service_cls._normalize_traffic_target,
        infer_traffic_context=infer_traffic_context,
        looks_like_soft_traffic_status_query=service_cls._looks_like_soft_traffic_status_query,
        normalize_traffic_road_candidate=service_cls._normalize_traffic_road_candidate,
        looks_like_generic_highway_report_query=service_cls._looks_like_generic_highway_report_query,
        looks_like_toll_station_attribution_query=looks_like_toll_station_attribution_query,
        infer_od_policy_subject=service_cls._infer_od_policy_subject,
        looks_like_traffic_query_v1=looks_like_traffic_query_v1,
        network_scope_keywords=keyword_config.network_scope_keywords,
        network_traffic_keywords=keyword_config.network_traffic_keywords,
        direct_traffic_target_keywords=keyword_config.direct_traffic_target_keywords,
        od_route_patterns=keyword_config.od_route_patterns,
        od_policy_subject_prefixes=keyword_config.od_policy_subject_prefixes,
        od_policy_generic_subjects=keyword_config.od_policy_generic_subjects,
        explicit_route_query_keywords=keyword_config.explicit_route_query_keywords,
        direct_traffic_alias_pattern=keyword_config.direct_traffic_alias_pattern,
        time_query_keywords=keyword_config.time_query_keywords,
        calculation_keywords=keyword_config.calculation_keywords,
        traffic_status_hard_keywords=keyword_config.traffic_status_hard_keywords,
        od_toll_query_keywords=keyword_config.od_toll_query_keywords,
        od_policy_intent_keywords=keyword_config.od_policy_intent_keywords,
        od_policy_subject_keywords=keyword_config.od_policy_subject_keywords,
        side_location_pattern=keyword_config.side_location_pattern,
    )
