"""Planner 的 OD 解析与 route helper 规则。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from re import Pattern, search
from typing import Any


@dataclass(frozen=True, slots=True)
class RouteHelperPolicyConfig:
    """OD 解析和 route helper 所需静态配置。"""

    od_route_patterns: tuple[Pattern[str], ...]
    explicit_route_query_keywords: tuple[str, ...]
    direct_traffic_alias_pattern: Pattern[str]


@dataclass(frozen=True, slots=True)
class RouteHelperPolicyCallbacks:
    """OD 解析和 route helper 依赖的外部判断。"""

    looks_like_knowledge_support_query: Callable[[str], bool]
    normalize_traffic_target: Callable[[str], str]
    extract_explicit_road_targets: Callable[[str], list[str]]
    infer_traffic_context: Callable[[str, str, list[str]], Any]
    looks_like_soft_traffic_status_query: Callable[[str], bool]
    looks_like_od_query: Callable[[str], bool]
    normalize_traffic_road_candidate: Callable[[str], str | None]
    looks_like_generic_highway_report_query: Callable[[str], bool]


def extract_od_pair(
    message: str,
    *,
    callbacks: RouteHelperPolicyCallbacks,
    config: RouteHelperPolicyConfig,
) -> dict[str, str] | None:
    """Extract origin/destination with a fallback regex for colloquial OD questions."""

    normalized_message = message.strip()
    if callbacks.looks_like_knowledge_support_query(normalized_message):
        return None
    explicit_from_match = search(
        r"从(?P<origin>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20}?)"
        r"(?P<connector>到|至|前往|去往)"
        r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20}?)"
        r"(?=要|需|会|能|最多|有什么|收费|过路费|通行费|免费|政策|规定|要求|标准|怎么|如何|，|,|。|？|\?|$)",
        normalized_message,
    )
    fallback_match = search(
        r"(?:^|[，,\s])(?:我从|从)?(?P<origin>[\u4e00-\u9fffA-Za-z0-9路\-]{2,20})"
        r"(?P<connector>到|至|前往|去往|往|去|回)"
        r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9路\-]{2,20})",
        normalized_message,
    )
    candidate_matches = [explicit_from_match] if explicit_from_match is not None else []
    if fallback_match is not None:
        candidate_matches.append(fallback_match)
    for pattern in config.od_route_patterns:
        pattern_match = pattern.search(normalized_message)
        if pattern_match is not None:
            candidate_matches.append(pattern_match)

    for match in candidate_matches:
        origin = clean_route_place(match.group("origin"))
        destination = clean_route_place(match.group("destination"))
        if not origin or not destination:
            continue
        if contains_non_route_context(origin) or contains_non_route_context(destination):
            continue
        if origin == destination:
            continue
        return {"origin": origin, "destination": destination}
    return None


def looks_like_od_query(
    message: str,
    *,
    callbacks: RouteHelperPolicyCallbacks,
    config: RouteHelperPolicyConfig,
) -> bool:
    """判断是否像 OD 问题。"""

    return (
        extract_od_pair(
            message,
            callbacks=callbacks,
            config=config,
        )
        is not None
    )


def clean_route_place(value: str) -> str:
    """清理 OD 地名中的口语前后缀。"""

    cleaned_value = value.strip()
    for prefix in (
        "我从",
        "从",
        "我想从",
        "想从",
        "准备从",
        "打算从",
        "计划从",
        "我想",
        "想",
    ):
        if cleaned_value.startswith(prefix) and len(cleaned_value) > len(prefix):
            cleaned_value = cleaned_value[len(prefix) :].strip()
            break

    if cleaned_value.startswith("回") and len(cleaned_value) > 1:
        cleaned_value = cleaned_value[1:].strip()

    for suffix in (
        "收费标准是多少",
        "收费标准",
        "收费多少",
        "收费吗",
        "收费不收费",
        "过路费多少",
        "过路费",
        "通行费多少",
        "通行费",
        "费用多少",
        "多少费用",
        "多少钱",
        "花费多少",
        "免费通行有什么规定",
        "免费通行有什么要求",
        "免费通行",
        "有什么规定",
        "有什么要求",
        "有什么标准",
        "有什么政策",
        "怎么走不堵",
        "怎么走最快",
        "怎么走",
        "怎么去",
        "如何走",
        "如何去",
        "怎么开",
        "如何开",
        "走哪条路最快",
        "哪条路最快",
        "那条高速不堵",
        "哪条高速不堵",
        "那条高速",
        "哪条高速",
        "推荐一下路线",
        "推荐路线",
        "路线",
        "路况",
        "堵车吗",
        "堵不堵",
        "不堵",
        "堵吗",
        "拥堵吗",
        "会不会堵",
        "正常通行吗",
        "正常吗",
        "可以上吗",
        "是正常的吗",
        "能看一下吗",
        "看一下吗",
        "怎么样",
        "咋样",
        "最快",
        "好吗",
        "吗",
        "？",
        "?",
    ):
        if cleaned_value.endswith(suffix):
            cleaned_value = cleaned_value[: -len(suffix)].strip()
    return cleaned_value


def contains_non_route_context(value: str) -> bool:
    """判断是否是明显非路线地名上下文。"""

    normalized_value = value.strip()
    return normalized_value in {
        "",
        "怎么",
        "如何",
        "哪里",
        "现在",
        "当前",
        "目前",
        "今天",
        "明天",
        "昨天",
        "几点",
        "收费",
        "免费",
    }


def looks_like_direct_traffic_query(
    latest_user_message: str,
    *,
    callbacks: RouteHelperPolicyCallbacks,
    config: RouteHelperPolicyConfig,
) -> bool:
    """判断是否更像单路/单点直达路况查询。"""

    normalized_target = callbacks.normalize_traffic_target(latest_user_message)
    explicit_roads = callbacks.extract_explicit_road_targets(latest_user_message)
    inferred_context = callbacks.infer_traffic_context(
        latest_user_message,
        normalized_target,
        explicit_roads,
    )
    has_specific_road = bool(explicit_roads) or (
        normalized_target
        and config.direct_traffic_alias_pattern.search(normalized_target) is not None
    )
    if "方向" in latest_user_message and callbacks.looks_like_soft_traffic_status_query(
        latest_user_message
    ):
        return True
    has_facility_without_od = (
        callbacks.looks_like_soft_traffic_status_query(latest_user_message)
        and callbacks.looks_like_od_query(latest_user_message) is False
        and (
            getattr(inferred_context, "toll_station", None) is not None
            or any(
                keyword in latest_user_message
                for keyword in ("进口", "出口", "枢纽", "互通", "那边")
            )
        )
    )
    return bool(has_specific_road or has_facility_without_od)


def looks_like_toll_station_attribution_query(message: str) -> bool:
    """判断是否是收费站/互通归属哪条高速的问题。"""

    if not any(
        keyword in message for keyword in ("收费站", "收费口", "入口", "出口", "枢纽", "互通")
    ):
        return False
    return any(
        keyword in message
        for keyword in (
            "在哪条高速",
            "在哪条路",
            "属于哪条高速",
            "属于哪条路",
            "哪个高速",
            "哪条高速上",
            "是哪个高速上的",
            "是在哪条高速上",
            "是哪个路上的",
        )
    )


def looks_like_explicit_route_query(
    latest_user_message: str,
    *,
    looks_like_od_query: Callable[[str], bool],
    config: RouteHelperPolicyConfig,
) -> bool:
    """判断是否是显式路线推荐/导航问题。"""

    explicit_route_keywords = config.explicit_route_query_keywords + (
        "那条高速",
        "那条路",
    )
    return looks_like_od_query(latest_user_message) and any(
        keyword in latest_user_message for keyword in explicit_route_keywords
    )
