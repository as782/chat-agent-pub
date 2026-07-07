"""Planner 路况问题文本规整策略。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from re import compile as re_compile

_ROAD_SEGMENT_SPLIT_PATTERN = re_compile(r"(?:/|、|，|,|；|;|以及|及|和|与|跟|还是)")
_ROAD_TOKEN_PATTERN = re_compile(
    r"(?:"
    r"[GS]\d{1,4}"
    r"|[\u4e00-\u9fff]{2,16}(?:高速公路|高速|绕城高速|绕城|环线高速|环线|快速路|国道|省道|大道|大桥|隧道|路段|连接线|联络线)"
    r")"
)


def normalize_traffic_target(message: str) -> str:
    """清理路况查询目标，保留更接近道路/路线的文本。"""

    target = message.strip()
    for token in ("今天", "明天", "昨天", "当前", "现在", "实时", "目前", "此刻"):
        target = target.replace(token, " ")
    for token in (
        "大客车",
        "中客车",
        "小客车",
        "货车",
        "客车",
        "轿车",
        "新能源车",
        "摩托车",
        "非机动车",
    ):
        index = target.find(token)
        if index > 0:
            target = target[:index].strip()
            break
    for suffix in (
        "在哪条高速",
        "在哪条路",
        "属于哪条高速",
        "属于哪条路",
        "哪个高速上的",
        "哪条高速上的",
        "是哪个高速上的",
        "是在哪条高速上",
        "是哪个路上的",
        "路况怎么样",
        "路况如何",
        "怎么样",
        "如何",
        "堵不堵",
        "堵吗",
        "拥堵吗",
        "通畅吗",
        "通不通畅",
        "是否拥堵",
        "会不会堵",
        "限行了吗",
        "限行么",
        "限行吗",
        "限行没",
        "限行",
        "禁行",
        "管制",
        "封闭",
    ):
        if target.endswith(suffix):
            target = target[: -len(suffix)].strip()
    for token in (
        "哪条路",
        "哪条",
        "哪个路段",
        "哪个",
        "那条路",
        "那条",
        "车流量",
        "流量",
        "更大",
        "比较大",
        "更堵",
        "更挤",
        "更严重",
        "对比",
        "比较",
    ):
        target = target.replace(token, " ")
    target = target.replace("那边", " ")
    return " ".join(target.split()).strip()


def extract_explicit_road_targets(
    message: str,
    *,
    looks_like_road_code: Callable[[str], bool],
) -> list[str]:
    """提取用户显式提到的多个道路/高速名称。"""

    normalized_target = normalize_traffic_target(message)
    if not normalized_target:
        return []

    road_targets: list[str] = []
    for segment in _ROAD_SEGMENT_SPLIT_PATTERN.split(normalized_target):
        segment = segment.strip()
        if not segment:
            continue
        matches = [
            road_target
            for road_target in (
                normalize_traffic_road_candidate(
                    match.group(0),
                    looks_like_road_code=looks_like_road_code,
                )
                for match in _ROAD_TOKEN_PATTERN.finditer(segment)
            )
            if road_target is not None
        ]
        if matches:
            road_targets.append(max(matches, key=len))

    if len(road_targets) >= 2:
        return _deduplicate_strings(road_targets)

    matches = [
        road_target
        for road_target in (
            normalize_traffic_road_candidate(
                match.group(0),
                looks_like_road_code=looks_like_road_code,
            )
            for match in _ROAD_TOKEN_PATTERN.finditer(normalized_target)
        )
        if road_target is not None
    ]
    return _deduplicate_strings(matches)


def normalize_traffic_road_candidate(
    value: str,
    *,
    looks_like_road_code: Callable[[str], bool],
) -> str | None:
    """规整道路候选词，并过滤泛化占位词。"""

    candidate = value.strip()
    if not candidate:
        return None

    for prefix in (
        "请提供",
        "请帮我看",
        "请帮我查",
        "帮我看",
        "帮我查",
        "帮忙看",
        "帮忙查",
        "麻烦看",
        "麻烦查",
        "请看",
        "请查",
        "查一下",
        "查下",
        "看一下",
        "看看",
        "给我看",
        "给我查",
    ):
        if candidate.startswith(prefix) and len(candidate) > len(prefix):
            candidate = candidate[len(prefix) :].strip()
            break

    if candidate in {
        "高速",
        "高速路",
        "高速公路",
        "所属高速",
        "所属高速公路",
        "哪条高速",
        "哪条高速上",
        "哪个高速",
        "哪个高速上",
        "哪条路",
        "哪条路上",
        "路况",
        "实时路况",
    }:
        return None
    if (
        any(
            keyword in candidate for keyword in ("收费站", "收费口", "入口", "出口", "枢纽", "互通")
        )
        and looks_like_road_code(candidate) is False
    ):
        return None
    if any(
        keyword in candidate for keyword in ("所属高速", "所属高速公路", "哪条高速", "哪个高速")
    ):
        return None
    return candidate


def has_explicit_report_intent(
    message: str,
    *,
    report_intent_keywords: Sequence[str],
) -> bool:
    """识别用户是否明确要求路网/报表类输出。"""

    return any(keyword in message for keyword in report_intent_keywords)


def should_force_multi_road_traffic(
    latest_user_message: str,
    *,
    extract_explicit_road_targets: Callable[[str], list[str]],
    has_explicit_report_intent: Callable[[str], bool],
    network_traffic_keywords: Sequence[str],
    multi_road_compare_keywords: Sequence[str],
) -> bool:
    """多个指定道路的路况/车流比较优先走 traffic，而不是路网报表。"""

    explicit_roads = extract_explicit_road_targets(latest_user_message)
    if len(explicit_roads) < 2:
        return False
    if has_explicit_report_intent(latest_user_message):
        return False

    traffic_or_compare_keywords = tuple(network_traffic_keywords) + tuple(
        multi_road_compare_keywords
    )
    return any(keyword in latest_user_message for keyword in traffic_or_compare_keywords)


def _deduplicate_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered_values: list[str] = []
    for value in values:
        normalized_value = value.strip()
        if not normalized_value or normalized_value in seen:
            continue
        seen.add(normalized_value)
        ordered_values.append(normalized_value)
    return ordered_values
