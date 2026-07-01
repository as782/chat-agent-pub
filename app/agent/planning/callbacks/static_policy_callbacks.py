"""静态策略域 callback 与 config 装配。

将 primary_category、policy_query、route_helper、query_intent 四个
策略域的 callback 和 config 工厂函数从原 planner_callback_factory.py
中提取到独立模块。参数超过 5 个的公开函数改为接收 DTO 入参，
具体 keyword-only 兼容签名由 planner_callback_factory.py facade 提供。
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
    dto: PrimaryCategoryCallbacksInput,
) -> PrimaryCategoryPolicyCallbacks:
    """构建 primary_category 策略域的回调集合。

    将 PrimaryCategoryCallbacksInput DTO 中的判定函数和解析函数装配为
    PrimaryCategoryPolicyCallbacks，供 PlannerService 中问题主分类的推断。

    Args:
        dto: 包含全部回调函数和判定函数的输入 DTO，
            字段包括 extract_explicit_road_targets、looks_like_od_query、
            has_direct_traffic_target 等 12 个 callable。

    Returns:
        PrimaryCategoryPolicyCallbacks: 装配完成的回调集合。

    Side Effects:
        无。本函数为纯装配，不执行 I/O 或状态变更。
    """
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
    dto: RouteHelperCallbacksInput,
) -> RouteHelperPolicyCallbacks:
    """构建 route_helper 策略域的回调集合。

    将 RouteHelperCallbacksInput DTO 中的判定函数和推断函数装配为
    RouteHelperPolicyCallbacks。

    Args:
        dto: 包含全部回调函数的输入 DTO，
            字段包括 looks_like_knowledge_support_query、
            normalize_traffic_target、extract_explicit_road_targets 等 8 个 callable。

    Returns:
        RouteHelperPolicyCallbacks: 装配完成的回调集合。
    """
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
    dto: QueryIntentCallbacksInput,
) -> QueryIntentPolicyCallbacks:
    """构建 query_intent 策略域的回调集合。

    将 QueryIntentCallbacksInput DTO 中的判定函数和推断函数装配为
    QueryIntentPolicyCallbacks。

    Args:
        dto: 包含全部回调函数的输入 DTO，
            字段包括 extract_explicit_road_targets、
            normalize_traffic_target、infer_traffic_context 等 12 个 callable。

    Returns:
        QueryIntentPolicyCallbacks: 装配完成的回调集合。
    """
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


def build_query_intent_policy_config(
    dto: QueryIntentConfigInput,
) -> QueryIntentPolicyConfig:
    """构建 query_intent 策略域的配置。

    将 QueryIntentConfigInput DTO 中的配置字段装配为
    QueryIntentPolicyConfig。

    Args:
        dto: 包含全部配置字段的输入 DTO，
            字段包括 time_query_keywords、calculation_keywords、
            traffic_status_hard_keywords 等 9 个参数。

    Returns:
        QueryIntentPolicyConfig: 装配完成的配置对象。
    """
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

