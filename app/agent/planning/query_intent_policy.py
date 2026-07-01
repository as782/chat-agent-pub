"""Planner 的问法识别、focus 推导与通用工具意图策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from re import Pattern, search

from app.agent.knowledge_support_catalog import KnowledgeSupportMatch
from app.agent.state import ProblemCategory


@dataclass(frozen=True, slots=True)
class QueryIntentPolicyConfig:
    """问法识别与 focus 推导所需静态配置。"""

    time_query_keywords: tuple[str, ...]
    calculation_keywords: tuple[str, ...]
    traffic_status_hard_keywords: tuple[str, ...]
    od_toll_query_keywords: tuple[str, ...]
    od_policy_intent_keywords: tuple[str, ...]
    od_policy_subject_keywords: tuple[str, ...]
    direct_traffic_target_keywords: tuple[str, ...]
    direct_traffic_alias_pattern: Pattern[str]
    side_location_pattern: Pattern[str]


@dataclass(frozen=True, slots=True)
class QueryIntentPolicyCallbacks:
    """问法识别与 focus 推导依赖的外部 callback。"""

    extract_explicit_road_targets: Callable[[str], list[str]]
    normalize_traffic_target: Callable[[str], str]
    infer_traffic_context: Callable[[str, str, list[str]], object]
    looks_like_soft_traffic_status_query: Callable[[str], bool]
    looks_like_od_query: Callable[[str], bool]
    normalize_traffic_road_candidate: Callable[[str], str | None]
    looks_like_generic_highway_report_query: Callable[[str], bool]
    looks_like_explicit_route_query: Callable[[str], bool]
    looks_like_toll_station_attribution_query: Callable[[str], bool]
    match_knowledge_support_query: Callable[[str], KnowledgeSupportMatch | None]
    infer_od_policy_subject: Callable[[str], str | None]
    looks_like_traffic_query_v1: Callable[[str], bool]


def resolve_general_tool_name(
    latest_user_message: str,
    *,
    config: QueryIntentPolicyConfig,
) -> str | None:
    """识别应路由到 general tool 的简单双类问题。"""

    normalized_message = latest_user_message.strip().lower()
    normalized_expression = normalize_expression_text(normalized_message)
    if looks_like_time_query(
        latest_user_message,
        normalized_message,
        config=config,
    ):
        return "current_datetime"
    if looks_like_calculation_query(
        latest_user_message,
        normalized_expression,
        config=config,
    ):
        return "calculator"
    return None


def looks_like_time_query(
    latest_user_message: str,
    normalized_message: str,
    *,
    config: QueryIntentPolicyConfig,
) -> bool:
    return any(keyword in latest_user_message for keyword in config.time_query_keywords) or any(
        keyword in normalized_message for keyword in ("what time", "current time", "date")
    )


def looks_like_calculation_query(
    latest_user_message: str,
    normalized_message: str,
    *,
    config: QueryIntentPolicyConfig,
) -> bool:
    if any(keyword in latest_user_message for keyword in config.calculation_keywords):
        return True
    return search(r"^\s*[\d\.\(\)\+\-\*/%\s]+\s*$", normalized_message) is not None


def normalize_expression_text(message: str) -> str:
    """将常见中文算式符号规整成便于识别的表达式文本。"""

    normalized_message = (
        message.replace("（", "(")
        .replace("）", ")")
        .replace("＋", "+")
        .replace("－", "-")
        .replace("—", "-")
        .replace("–", "-")
        .replace("×", "*")
        .replace("x", "*")
        .replace("÷", "/")
        .replace("／", "/")
        .replace("％", "%")
    )
    while normalized_message and normalized_message[-1] in {"=", "＝", "?", "？", "。", "."}:
        normalized_message = normalized_message[:-1].rstrip()
    return normalized_message


def has_direct_traffic_target(
    latest_user_message: str,
    *,
    callbacks: QueryIntentPolicyCallbacks,
    config: QueryIntentPolicyConfig,
) -> bool:
    """判断是否存在明确的单路/单点路况目标。"""

    if callbacks.extract_explicit_road_targets(latest_user_message):
        return True
    if any(keyword in latest_user_message for keyword in config.direct_traffic_target_keywords):
        return True
    if "那边" in latest_user_message and config.side_location_pattern.search(latest_user_message):
        return True

    normalized_target = callbacks.normalize_traffic_target(latest_user_message)
    if not normalized_target:
        return False
    inferred_context = callbacks.infer_traffic_context(
        latest_user_message,
        normalized_target,
        callbacks.extract_explicit_road_targets(latest_user_message),
    )
    if getattr(inferred_context, "toll_station", None) is not None or getattr(
        inferred_context, "direction", None
    ) is not None:
        return True
    alias_match = config.direct_traffic_alias_pattern.search(normalized_target)
    if alias_match is None:
        return False
    if callbacks.looks_like_generic_highway_report_query(latest_user_message):
        return False
    return callbacks.normalize_traffic_road_candidate(alias_match.group(0)) is not None


def looks_like_traffic_status_query(
    latest_user_message: str,
    *,
    callbacks: QueryIntentPolicyCallbacks,
    config: QueryIntentPolicyConfig,
) -> bool:
    """判断是否更像 traffic_status 问题。"""

    if callbacks.looks_like_traffic_query_v1(latest_user_message):
        return True
    if any(keyword in latest_user_message for keyword in config.traffic_status_hard_keywords):
        return True
    if callbacks.looks_like_od_query(latest_user_message):
        if looks_like_od_toll_query(
            latest_user_message,
            looks_like_od_query=callbacks.looks_like_od_query,
            config=config,
        ):
            return False
        return not callbacks.looks_like_explicit_route_query(latest_user_message)
    return has_direct_traffic_target(
        latest_user_message,
        callbacks=callbacks,
        config=config,
    ) and callbacks.looks_like_soft_traffic_status_query(latest_user_message)


def looks_like_od_toll_query(
    latest_user_message: str,
    *,
    looks_like_od_query: Callable[[str], bool],
    config: QueryIntentPolicyConfig,
) -> bool:
    if not looks_like_od_query(latest_user_message):
        return False
    if any(keyword in latest_user_message for keyword in ("收费站", "收费口")):
        return False
    return any(keyword in latest_user_message for keyword in config.od_toll_query_keywords)


def looks_like_od_fee_or_free_query(
    latest_user_message: str,
    *,
    looks_like_od_query: Callable[[str], bool],
) -> bool:
    if not looks_like_od_query(latest_user_message):
        return False
    if any(keyword in latest_user_message for keyword in ("收费站", "收费口")):
        return False
    return any(
        keyword in latest_user_message
        for keyword in (
            "收费",
            "过路费",
            "通行费",
            "费用",
            "多少钱",
            "花费",
            "免费",
            "免收",
            "免交通行费",
            "要交",
            "交多少",
        )
    )


def looks_like_od_policy_query(
    latest_user_message: str,
    *,
    looks_like_od_query: Callable[[str], bool],
    config: QueryIntentPolicyConfig,
) -> bool:
    if not looks_like_od_query(latest_user_message):
        return False
    has_policy_intent = any(
        keyword in latest_user_message for keyword in config.od_policy_intent_keywords
    )
    if not has_policy_intent:
        return False
    if any(keyword in latest_user_message for keyword in config.od_policy_subject_keywords):
        return True
    return any(keyword in latest_user_message for keyword in ("载", "装", "拉", "运", "通行"))


def infer_traffic_focus(
    message: str,
    *,
    looks_like_toll_station_attribution_query: Callable[[str], bool],
) -> str | None:
    """推断 traffic 问题的回答焦点。"""

    if looks_like_toll_station_attribution_query(message):
        return "road_attribution"
    if any(keyword in message for keyword in ("堵", "拥堵", "缓行", "堵车")):
        return "congestion"
    if any(keyword in message for keyword in ("事故",)):
        return "accident"
    if any(keyword in message for keyword in ("施工", "封闭", "管制", "关闭", "正常通行", "正常吗", "可以上吗")):
        return "control"
    if any(keyword in message for keyword in ("收费站",)):
        return "toll"
    return None


def infer_answer_focus(
    message: str,
    primary_category: ProblemCategory,
    *,
    callbacks: QueryIntentPolicyCallbacks,
    config: QueryIntentPolicyConfig,
) -> str | None:
    """推断 answer 节点最终回答焦点。"""

    if callbacks.looks_like_toll_station_attribution_query(message):
        return "收费站所属高速"
    knowledge_support_match = callbacks.match_knowledge_support_query(message)
    if knowledge_support_match is not None:
        return knowledge_support_match.focus
    if (
        callbacks.infer_od_policy_subject(message) is not None
        and looks_like_od_fee_or_free_query(
            message,
            looks_like_od_query=callbacks.looks_like_od_query,
        )
    ):
        return "政策资格判断与路线收费说明"
    if looks_like_od_policy_query(
        message,
        looks_like_od_query=callbacks.looks_like_od_query,
        config=config,
    ):
        return "路线费用与通行政策规则"
    if callbacks.looks_like_explicit_route_query(message):
        return "路线推荐与关键路况"
    if any(keyword in message for keyword in ("收费", "过路费", "通行费", "免费")):
        return "收费判断"
    if looks_like_traffic_status_query(
        message,
        callbacks=callbacks,
        config=config,
    ):
        return "通行情况"
    if any(keyword in message for keyword in ("服务区", "充电桩", "充电站")):
        return "服务区设施"
    if primary_category == "network_report":
        return "路网汇总"
    if primary_category == "policy":
        return "政策规则"
    return None
