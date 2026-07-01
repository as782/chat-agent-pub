"""Traffic 参数提取纯规则。"""

from __future__ import annotations

import re
from collections.abc import Callable

from app.agent.road_inference import infer_traffic_context
from app.agent.state import ProblemCategory, ResolvedArguments

ROAD_SEGMENT_SPLIT_PATTERN = re.compile(r"(?:/|、|，|,|；|;|以及|及|和|与|跟|还是)")
ROAD_TOKEN_PATTERN = re.compile(
    r"(?:"
    r"[GS]\d{1,4}"
    r"|[\u4e00-\u9fff]{2,16}(?:高速公路|高速|绕城高速|绕城|环线高速|环线|快速路|国道|省道|大道|大桥|隧道|路段)"
    r")"
)


def infer_time_range(message: str) -> str | None:
    """推断路况查询的时间范围。"""

    if any(keyword in message for keyword in ("当前", "现在", "实时", "此刻")):
        return "current"
    if "今天" in message:
        return "today"
    if "明天" in message:
        return "tomorrow"
    if "昨天" in message:
        return "yesterday"
    return None


def normalize_traffic_target(message: str) -> str:
    """清理路况查询目标，保留更接近道路或路线的文本。"""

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
        "路况怎么样",
        "路况如何",
        "正常通行吗",
        "是正常的吗",
        "正常吗",
        "能看一下吗",
        "看一下吗",
        "怎么样",
        "咋样",
        "堵车吗",
        "堵不堵",
        "堵吗",
        "拥堵吗",
        "会不会堵",
        "畅通吗",
        "可以上吗",
        "能走吗",
        "好走吗",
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
    target = target.replace("那边", " ")
    return " ".join(target.split()).strip()


def normalize_traffic_road_candidate(value: str) -> str | None:
    """剔除请求性前缀和泛化高速词，避免把用户指令当成道路名。"""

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

    if candidate in {"高速", "高速路", "高速公路", "路况", "实时路况"}:
        return None
    return candidate


def deduplicate_strings(values: list[str]) -> list[str]:
    """保持顺序去重。"""

    seen: set[str] = set()
    ordered_values: list[str] = []
    for value in values:
        normalized_value = value.strip()
        if not normalized_value or normalized_value in seen:
            continue
        seen.add(normalized_value)
        ordered_values.append(normalized_value)
    return ordered_values


def extract_traffic_roads(message: str) -> list[str]:
    """提取并列出现的多个道路/高速名称。"""

    normalized_target = normalize_traffic_target(message)
    if not normalized_target:
        return []

    road_targets: list[str] = []
    for segment in ROAD_SEGMENT_SPLIT_PATTERN.split(normalized_target):
        segment = segment.strip()
        if not segment:
            continue
        matches = [
            road_target
            for road_target in (
                normalize_traffic_road_candidate(match.group(0))
                for match in ROAD_TOKEN_PATTERN.finditer(segment)
            )
            if road_target is not None
        ]
        if matches:
            road_targets.append(max(matches, key=len))

    if len(road_targets) >= 2:
        return deduplicate_strings(road_targets)

    matches = [
        road_target
        for road_target in (
            normalize_traffic_road_candidate(match.group(0))
            for match in ROAD_TOKEN_PATTERN.finditer(normalized_target)
        )
        if road_target is not None
    ]
    return deduplicate_strings(matches)


def resolve_traffic_arguments(
    normalized_query: str,
    *,
    category: ProblemCategory,
    extract_od_pair: Callable[[str], dict[str, str] | None],
) -> ResolvedArguments:
    """构建路况类结构化参数。"""

    normalized_target = normalize_traffic_target(normalized_query)
    roads = extract_traffic_roads(normalized_query)
    inferred_context = infer_traffic_context(
        message=normalized_query,
        normalized_target=normalized_target,
        explicit_roads=roads,
    )
    query_intent = (
        "route_based_traffic"
        if extract_od_pair(normalized_query) is not None
        else "traffic_status"
    )
    arguments: dict[str, object] = {
        "query": normalized_query,
        "road": inferred_context.road or normalized_target,
        "target": inferred_context.target or normalized_target,
        "query_intent": query_intent,
    }
    if inferred_context.roads:
        arguments["roads"] = list(inferred_context.roads)
    if inferred_context.direction is not None:
        arguments["direction"] = inferred_context.direction
    if inferred_context.toll_station is not None:
        arguments["toll_station"] = inferred_context.toll_station
    time_range = infer_time_range(normalized_query)
    if time_range is not None:
        arguments["time_range"] = time_range
    return ResolvedArguments(category=category, arguments=arguments)
