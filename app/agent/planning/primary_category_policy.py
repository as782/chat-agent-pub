"""Planner 主分类推导与纠偏策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.agent.core.state import ProblemCategory

VALID_PROBLEM_CATEGORIES: set[ProblemCategory] = {
    "general",
    "policy",
    "route_planning",
    "traffic_status",
    "service_area",
    "network_report",
}


@dataclass(frozen=True, slots=True)
class PrimaryCategoryPolicyConfig:
    """主分类策略依赖的静态关键字配置。"""

    network_scope_keywords: tuple[str, ...]
    network_traffic_keywords: tuple[str, ...]
    direct_traffic_target_keywords: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PrimaryCategoryPolicyCallbacks:
    """主分类推导依赖的 callback 集。"""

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


@dataclass(frozen=True, slots=True)
class PlannerClassificationContext:
    """Planner 分类结果与后续计划构建上下文。"""

    primary_category: ProblemCategory
    general_tool_name: str | None


def coerce_primary_category(value: object) -> ProblemCategory | None:
    """校验并规范化 LLM 返回的主分类。"""

    if isinstance(value, str) and value in VALID_PROBLEM_CATEGORIES:
        return value
    return None


def looks_like_generic_highway_report_query(
    *,
    latest_user_message: str,
    callbacks: PrimaryCategoryPolicyCallbacks,
    config: PrimaryCategoryPolicyConfig,
) -> bool:
    """识别没有具体道路对象的高速整体路况问法。"""

    if callbacks.looks_like_od_query(latest_user_message):
        return False
    if callbacks.extract_explicit_road_targets(latest_user_message):
        return False
    if any(keyword in latest_user_message for keyword in config.direct_traffic_target_keywords):
        return False
    if any(keyword in latest_user_message for keyword in ("收费站", "收费口", "进口", "出口")):
        return False
    if "高速" not in latest_user_message or "路况" not in latest_user_message:
        return False
    if any(keyword in latest_user_message for keyword in ("实时", "当前", "现在", "目前", "今天")):
        return True
    return any(keyword in latest_user_message for keyword in ("整体", "汇总", "概况"))


def should_force_network_report(
    *,
    latest_user_message: str,
    callbacks: PrimaryCategoryPolicyCallbacks,
    config: PrimaryCategoryPolicyConfig,
) -> bool:
    """识别更适合走全路网报表分支的问题。"""

    has_network_scope = any(
        keyword in latest_user_message for keyword in config.network_scope_keywords
    )
    has_network_traffic = any(
        keyword in latest_user_message for keyword in config.network_traffic_keywords
    )
    return (has_network_scope and has_network_traffic) or looks_like_generic_highway_report_query(
        latest_user_message=latest_user_message,
        callbacks=callbacks,
        config=config,
    )


def infer_primary_category(
    *,
    latest_user_message: str,
    has_requested_tools: bool,
    callbacks: PrimaryCategoryPolicyCallbacks,
    config: PrimaryCategoryPolicyConfig,
) -> ProblemCategory:
    """按规则推导主分类。"""

    if has_requested_tools:
        return "general"

    normalized_message = latest_user_message.strip().lower()
    inferred_policy_subject = callbacks.infer_policy_subject(latest_user_message)
    if (
        latest_user_message.startswith("知识库:")
        or normalized_message.startswith("knowledge:")
        or normalized_message.startswith("konwledge:")
        or any(
            keyword in latest_user_message for keyword in ("政策", "制度", "标准", "规范", "口径")
        )
        or callbacks.looks_like_knowledge_support_query(latest_user_message)
        or (
            inferred_policy_subject is not None
            and (
                callbacks.looks_like_green_channel_free_query(
                    latest_user_message,
                    inferred_policy_subject,
                )
                or any(
                    keyword in latest_user_message
                    for keyword in (
                        "绿通",
                        "绿色通道",
                        "鲜活农产品",
                        "目录",
                        "范围",
                        "属于",
                        "算不算",
                    )
                )
            )
        )
    ):
        return "policy"
    if any(
        keyword in latest_user_message
        for keyword in ("服务区", "充电桩", "充电站", "休息区", "加油站", "便利店")
    ):
        return "service_area"
    if callbacks.looks_like_explicit_route_query(latest_user_message):
        return "route_planning"
    if callbacks.looks_like_od_toll_query(latest_user_message):
        return "route_planning"
    if callbacks.looks_like_od_policy_query(latest_user_message):
        return "route_planning"
    if callbacks.should_force_multi_road_traffic(latest_user_message):
        return "traffic_status"
    if any(
        keyword in latest_user_message
        for keyword in ("全路网", "路网", "日报", "周报", "月报", "表格", "对比")
    ):
        return "network_report"
    if callbacks.looks_like_od_query(latest_user_message):
        return "route_planning"
    if any(keyword in latest_user_message for keyword in config.network_traffic_keywords):
        if callbacks.has_direct_traffic_target(latest_user_message):
            return "traffic_status"
        return "network_report"
    if callbacks.looks_like_traffic_status_query(latest_user_message):
        if callbacks.has_direct_traffic_target(latest_user_message):
            return "traffic_status"
        return "network_report"
    if "到" in latest_user_message and any(
        keyword in latest_user_message for keyword in ("怎么走", "怎么去", "路线", "导航")
    ):
        return "route_planning"
    return "general"


def normalize_primary_category(
    *,
    latest_user_message: str,
    primary_category: ProblemCategory,
    callbacks: PrimaryCategoryPolicyCallbacks,
    config: PrimaryCategoryPolicyConfig,
) -> ProblemCategory:
    """对主分类进行规则纠偏。"""

    if should_force_network_report(
        latest_user_message=latest_user_message,
        callbacks=callbacks,
        config=config,
    ):
        return "network_report"
    if callbacks.looks_like_knowledge_support_query(latest_user_message):
        return "policy"
    if primary_category == "route_planning" and callbacks.looks_like_od_toll_query(
        latest_user_message
    ):
        return "route_planning"
    if primary_category == "traffic_status" and callbacks.looks_like_od_query(latest_user_message):
        return "route_planning"
    if primary_category == "network_report":
        if callbacks.looks_like_od_query(latest_user_message):
            return "route_planning"
        if callbacks.looks_like_traffic_status_query(latest_user_message):
            if callbacks.has_direct_traffic_target(latest_user_message):
                return "traffic_status"
            return "network_report"
        inferred_primary_category = infer_primary_category(
            latest_user_message=latest_user_message,
            has_requested_tools=False,
            callbacks=callbacks,
            config=config,
        )
        if inferred_primary_category != "general":
            return inferred_primary_category
        return "general"
    if callbacks.should_force_multi_road_traffic(latest_user_message):
        return "traffic_status"
    if should_force_network_report(
        latest_user_message=latest_user_message,
        callbacks=callbacks,
        config=config,
    ):
        return "network_report"
    inferred_primary_category = infer_primary_category(
        latest_user_message=latest_user_message,
        has_requested_tools=False,
        callbacks=callbacks,
        config=config,
    )
    if primary_category in {"general", "route_planning"} and inferred_primary_category != "general":
        return inferred_primary_category
    return primary_category


def resolve_planner_classification(
    *,
    latest_user_message: str,
    requested_tool_names: list[str] | None,
    raw_primary_category: ProblemCategory | None,
    callbacks: PrimaryCategoryPolicyCallbacks,
    config: PrimaryCategoryPolicyConfig,
) -> PlannerClassificationContext:
    """统一解析 planner 的主分类与通用工具上下文。"""

    has_requested_tools = bool(requested_tool_names)
    primary_category = raw_primary_category or infer_primary_category(
        latest_user_message=latest_user_message,
        has_requested_tools=has_requested_tools,
        callbacks=callbacks,
        config=config,
    )
    primary_category = normalize_primary_category(
        latest_user_message=latest_user_message,
        primary_category=primary_category,
        callbacks=callbacks,
        config=config,
    )
    general_tool_name = (
        callbacks.resolve_general_tool_name(latest_user_message)
        if primary_category == "general" and not has_requested_tools
        else None
    )
    return PlannerClassificationContext(
        primary_category=primary_category,
        general_tool_name=general_tool_name,
    )
