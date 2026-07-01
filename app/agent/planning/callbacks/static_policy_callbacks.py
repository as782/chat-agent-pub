"""静态策略域 callback 与 config 装配。

将 primary_category、policy_query、route_helper、query_intent 四个
策略域的 callback 和 config 工厂函数从原 planner_callback_factory.py
中提取到独立模块。参数超过 5 个的函数通过 DTO 委托到私有实现，
满足 AGENTS.md 函数参数限制。
"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.planning.callbacks._inputs import (
    PrimaryCategoryCallbacksInput,
    QueryIntentCallbacksInput,
    QueryIntentConfigInput,
    RouteHelperCallbacksInput,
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
    """构建 primary_category 策略域的回调集合。

    将传入的判定函数和解析函数装配为 PrimaryCategoryPolicyCallbacks，
    用于 PlannerService 中问题主分类的推断。

    Args:
        extract_explicit_road_targets: 从用户消息中提取显式道路目标。
        looks_like_od_query: 判断是否为 OD（起终点）查询。
        has_direct_traffic_target: 判断是否包含直接交通目标。
        looks_like_traffic_status_query: 判断是否为交通状态查询。
        infer_policy_subject: 推断策略主题（如绿通、收费、免费等）。
        looks_like_green_channel_free_query: 判断是否为绿通免费查询。
        looks_like_knowledge_support_query: 判断是否为知识库支持类查询。
        looks_like_explicit_route_query: 判断是否为显式路线查询。
        looks_like_od_toll_query: 判断是否为 OD 收费查询。
        looks_like_od_policy_query: 判断是否为 OD 政策查询。
        should_force_multi_road_traffic: 判断是否应强制多道路路况。
        resolve_general_tool_name: 解析通用工具名称。

    Returns:
        PrimaryCategoryPolicyCallbacks: 装配完成的回调集合。

    Side Effects:
        无。本函数为纯装配，不执行 I/O 或状态变更。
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
    return _build_primary_category_callbacks_from_dto(dto)


def build_primary_category_policy_config(
    *,
    network_scope_keywords: tuple[str, ...],
    network_traffic_keywords: tuple[str, ...],
    direct_traffic_target_keywords: tuple[str, ...],
) -> PrimaryCategoryPolicyConfig:
    """构建 primary_category 策略域的配置。

    Args:
        network_scope_keywords: 路网范围查询关键词。
        network_traffic_keywords: 路网交通查询关键词。
        direct_traffic_target_keywords: 直接交通目标关键词。

    Returns:
        PrimaryCategoryPolicyConfig: 装配完成的配置对象。
    """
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
    """构建 policy_query 策略域的回调集合。

    Args:
        match_knowledge_support_query: 匹配知识库支持查询。
        looks_like_od_policy_query: 判断是否为 OD 政策查询。
        looks_like_od_fee_or_free_query: 判断是否为 OD 收费/免费查询。
        deduplicate_strings: 字符串列表去重。

    Returns:
        PolicyQueryPolicyCallbacks: 装配完成的回调集合。
    """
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
    """构建 policy_query 策略域的配置。

    Args:
        od_route_patterns: OD 路线匹配的正则模式组。
        od_policy_subject_prefixes: OD 政策主题前缀。
        od_policy_generic_subjects: OD 政策通用主题。

    Returns:
        PolicyQueryPolicyConfig: 装配完成的配置对象。
    """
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
    """构建 route_helper 策略域的回调集合。

    Args:
        looks_like_knowledge_support_query: 判断是否为知识库支持查询。
        normalize_traffic_target: 标准化交通目标名称。
        extract_explicit_road_targets: 提取显式道路目标。
        infer_traffic_context: 推断交通上下文。
        looks_like_soft_traffic_status_query: 判断是否为软交通状态查询。
        looks_like_od_query: 判断是否为 OD 查询。
        normalize_traffic_road_candidate: 标准化候选道路名。
        looks_like_generic_highway_report_query: 判断是否为通用高速报告查询。

    Returns:
        RouteHelperPolicyCallbacks: 装配完成的回调集合。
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
    return _build_route_helper_callbacks_from_dto(dto)


def build_route_helper_policy_config(
    *,
    od_route_patterns: tuple[object, ...],
    explicit_route_query_keywords: tuple[str, ...],
    direct_traffic_alias_pattern: object,
) -> RouteHelperPolicyConfig:
    """构建 route_helper 策略域的配置。

    Args:
        od_route_patterns: OD 路线匹配的正则模式组。
        explicit_route_query_keywords: 显式路线查询关键词。
        direct_traffic_alias_pattern: 直接交通别名的正则模式。

    Returns:
        RouteHelperPolicyConfig: 装配完成的配置对象。
    """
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
    """构建 query_intent 策略域的回调集合。

    Args:
        extract_explicit_road_targets: 提取显式道路目标。
        normalize_traffic_target: 标准化交通目标名称。
        infer_traffic_context: 推断交通上下文。
        looks_like_soft_traffic_status_query: 判断是否为软交通状态查询。
        looks_like_od_query: 判断是否为 OD 查询。
        normalize_traffic_road_candidate: 标准化候选道路名。
        looks_like_generic_highway_report_query: 判断是否为通用高速报告查询。
        looks_like_explicit_route_query: 判断是否为显式路线查询。
        looks_like_toll_station_attribution_query: 判断是否为收费站归属查询。
        match_knowledge_support_query: 匹配知识库支持查询。
        infer_od_policy_subject: 推断 OD 政策主题。
        looks_like_traffic_query_v1: 判断是否为 v1 交通查询。

    Returns:
        QueryIntentPolicyCallbacks: 装配完成的回调集合。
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
    return _build_query_intent_callbacks_from_dto(dto)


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
    """构建 query_intent 策略域的配置。

    Args:
        time_query_keywords: 时间查询关键词。
        calculation_keywords: 计算类查询关键词。
        traffic_status_hard_keywords: 交通状态硬匹配关键词。
        od_toll_query_keywords: OD 收费查询关键词。
        od_policy_intent_keywords: OD 政策意图关键词。
        od_policy_subject_keywords: OD 政策主题关键词。
        direct_traffic_target_keywords: 直接交通目标关键词。
        direct_traffic_alias_pattern: 直接交通别名正则模式。
        side_location_pattern: 侧向位置正则模式。

    Returns:
        QueryIntentPolicyConfig: 装配完成的配置对象。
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
    return _build_query_intent_config_from_dto(dto)


# ═══════════════════════════════════════════════════════════════════════════════
# 私有：DTO → 策略对象 的实现函数（参数 ≤ 1 个，通过 DTO 承载）
# ═══════════════════════════════════════════════════════════════════════════════


def _build_primary_category_callbacks_from_dto(
    dto: PrimaryCategoryCallbacksInput,
) -> PrimaryCategoryPolicyCallbacks:
    """从 DTO 构建 PrimaryCategoryPolicyCallbacks。"""
    return PrimaryCategoryPolicyCallbacks(
        extract_explicit_road_targets=dto.extract_explicit_road_targets,
        looks_like_od_query=dto.looks_like_od_query,
        has_direct_traffic_target=dto.has_direct_traffic_target,
        looks_like_traffic_status_query=dto.looks_like_traffic_status_query,
        infer_policy_subject=dto.infer_policy_subject,
        looks_like_green_channel_free_query=(
            lambda message, subject: dto.looks_like_green_channel_free_query(
                message,
                subject=subject,
            )
        ),
        looks_like_knowledge_support_query=dto.looks_like_knowledge_support_query,
        looks_like_explicit_route_query=dto.looks_like_explicit_route_query,
        looks_like_od_toll_query=dto.looks_like_od_toll_query,
        looks_like_od_policy_query=dto.looks_like_od_policy_query,
        should_force_multi_road_traffic=dto.should_force_multi_road_traffic,
        resolve_general_tool_name=dto.resolve_general_tool_name,
    )


def _build_route_helper_callbacks_from_dto(
    dto: RouteHelperCallbacksInput,
) -> RouteHelperPolicyCallbacks:
    """从 DTO 构建 RouteHelperPolicyCallbacks。"""
    return RouteHelperPolicyCallbacks(
        looks_like_knowledge_support_query=dto.looks_like_knowledge_support_query,
        normalize_traffic_target=dto.normalize_traffic_target,
        extract_explicit_road_targets=dto.extract_explicit_road_targets,
        infer_traffic_context=(
            lambda message, normalized_target, explicit_roads: (
                dto.infer_traffic_context(
                    message=message,
                    normalized_target=normalized_target,
                    explicit_roads=explicit_roads,
                )
            )
        ),
        looks_like_soft_traffic_status_query=dto.looks_like_soft_traffic_status_query,
        looks_like_od_query=dto.looks_like_od_query,
        normalize_traffic_road_candidate=dto.normalize_traffic_road_candidate,
        looks_like_generic_highway_report_query=(
            dto.looks_like_generic_highway_report_query
        ),
    )


def _build_query_intent_callbacks_from_dto(
    dto: QueryIntentCallbacksInput,
) -> QueryIntentPolicyCallbacks:
    """从 DTO 构建 QueryIntentPolicyCallbacks。"""
    return QueryIntentPolicyCallbacks(
        extract_explicit_road_targets=dto.extract_explicit_road_targets,
        normalize_traffic_target=dto.normalize_traffic_target,
        infer_traffic_context=(
            lambda message, normalized_target, explicit_roads: (
                dto.infer_traffic_context(
                    message=message,
                    normalized_target=normalized_target,
                    explicit_roads=explicit_roads,
                )
            )
        ),
        looks_like_soft_traffic_status_query=dto.looks_like_soft_traffic_status_query,
        looks_like_od_query=dto.looks_like_od_query,
        normalize_traffic_road_candidate=dto.normalize_traffic_road_candidate,
        looks_like_generic_highway_report_query=(
            dto.looks_like_generic_highway_report_query
        ),
        looks_like_explicit_route_query=dto.looks_like_explicit_route_query,
        looks_like_toll_station_attribution_query=(
            dto.looks_like_toll_station_attribution_query
        ),
        match_knowledge_support_query=dto.match_knowledge_support_query,
        infer_od_policy_subject=dto.infer_od_policy_subject,
        looks_like_traffic_query_v1=dto.looks_like_traffic_query_v1,
    )


def _build_query_intent_config_from_dto(
    dto: QueryIntentConfigInput,
) -> QueryIntentPolicyConfig:
    """从 DTO 构建 QueryIntentPolicyConfig。"""
    return QueryIntentPolicyConfig(
        time_query_keywords=dto.time_query_keywords,
        calculation_keywords=dto.calculation_keywords,
        traffic_status_hard_keywords=dto.traffic_status_hard_keywords,
        od_toll_query_keywords=dto.od_toll_query_keywords,
        od_policy_intent_keywords=dto.od_policy_intent_keywords,
        od_policy_subject_keywords=dto.od_policy_subject_keywords,
        direct_traffic_target_keywords=dto.direct_traffic_target_keywords,
        direct_traffic_alias_pattern=dto.direct_traffic_alias_pattern,
        side_location_pattern=dto.side_location_pattern,
    )
