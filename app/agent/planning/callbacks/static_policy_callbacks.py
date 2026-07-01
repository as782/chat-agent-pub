"""Static policy callbacks and config assembly.

Consolidates factory functions for primary_category, policy_query,
route_helper, and query_intent policy domains — previously mixed into
the monolithic planner_callback_factory.py.
"""

from __future__ import annotations

from collections.abc import Callable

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
