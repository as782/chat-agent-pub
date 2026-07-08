"""Route 参数提取纯规则。"""

from __future__ import annotations

import re

from app.agent.core.state import ProblemCategory, ResolvedArguments
from app.agent.od import resolve_od

ROUTE_PAIR_PATTERN = re.compile(
    r"(?:从)?(?P<origin>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
    r"(?P<connector>到|至|前往|去往|往|去)"
    r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
)

_NON_PLACE_CONTEXT_VALUES = {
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


def infer_travel_mode(message: str) -> str:
    """根据问题文本推断出行方式。"""

    if any(keyword in message for keyword in ("公交", "地铁", "轻轨")):
        return "public_transit"
    if "步行" in message:
        return "walking"
    if any(keyword in message for keyword in ("骑行", "骑车", "自行车")):
        return "cycling"
    if any(keyword in message for keyword in ("开车", "驾车", "自驾", "汽车")):
        return "driving"
    return "auto"


def clean_route_place(value: str) -> str:
    """清洗路线候选地名中的前后噪声。"""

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


def contains_non_place_context(value: str) -> bool:
    """过滤明显不是地名的片段。"""

    return value.strip() in _NON_PLACE_CONTEXT_VALUES


def extract_od_pair(message: str) -> dict[str, str] | None:
    """提取起终点对，兼容口语化表达。"""

    normalized_message = message.strip()
    fallback_match = re.search(
        r"(?:^|[，,\s])(?:我从|从)?(?P<origin>[\u4e00-\u9fffA-Za-z0-9路\-]{2,20})"
        r"(?P<connector>到|至|前往|去往|往|去|回)"
        r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9路\-]{2,20})",
        normalized_message,
    )
    match = fallback_match or ROUTE_PAIR_PATTERN.search(normalized_message)
    if match is None:
        return None

    origin = clean_route_place(match.group("origin"))
    destination = clean_route_place(match.group("destination"))
    if not origin or not destination:
        return None
    if contains_non_place_context(origin) or contains_non_place_context(destination):
        return None
    if origin == destination:
        return None
    return {"origin": origin, "destination": destination}


def resolve_route_arguments(
    normalized_query: str,
    *,
    category: ProblemCategory,
) -> ResolvedArguments:
    """构建路线规划类结构化参数。"""

    od_resolution = resolve_od(normalized_query)
    match = (
        {"origin": od_resolution.origin, "destination": od_resolution.destination}
        if od_resolution.is_complete
        else extract_od_pair(normalized_query)
    )

    arguments: dict[str, object] = {
        "query": normalized_query,
        "od_resolution_source": od_resolution.source,
        "od_confidence": od_resolution.confidence,
    }
    missing_fields: list[str] = []

    if match is not None:
        arguments["origin"] = match["origin"]
        arguments["destination"] = match["destination"]
        if od_resolution.is_complete:
            arguments["origin_match_type"] = od_resolution.origin_match_type
            arguments["destination_match_type"] = od_resolution.destination_match_type
            if od_resolution.warnings:
                arguments["od_warnings"] = list(od_resolution.warnings)
    else:
        missing_fields.extend(["origin", "destination"])

    arguments["travel_mode"] = infer_travel_mode(normalized_query)

    return ResolvedArguments(
        category=category,
        arguments=arguments,
        missing_fields=missing_fields,
    )
