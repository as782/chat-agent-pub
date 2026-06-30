"""施工计划结果的确定性筛选。"""

from __future__ import annotations

import re
from datetime import datetime

from app.agent.construction_time import SHANGHAI_TIMEZONE, ConstructionTimeRange
from app.core.logger import get_logger

LOGGER = get_logger(__name__)
_TIME_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S")
_ROAD_CODE_PATTERN = re.compile(r"[GS]\d{1,4}", re.IGNORECASE)
_CONSTRUCTION_TYPE_TERMS = {
    "养护": ("养护", "日常养护"),
    "拓宽": ("拓宽", "扩宽", "拼宽"),
    "改扩建": ("改扩建", "改建", "扩建"),
    "路面施工": ("路面", "坑洞", "修补", "铣刨", "摊铺", "沥青", "裂缝"),
    "桥梁施工": ("桥梁", "桥面", "桥", "伸缩缝"),
    "隧道施工": ("隧道",),
}
_IMPACT_TERMS = {
    "封道": ("封道", "封闭", "关闭", "禁行", "禁止通行"),
    "封闭": ("封道", "封闭", "关闭", "禁行", "禁止通行"),
    "占道": ("占道", "占用", "占据", "占道施工", "占用车道", "车道占用"),
    "限速": ("限速", "限制速度", "限行速度"),
    "借道": ("借道", "借道通行"),
    "中断通行": ("中断通行", "禁止通行", "封闭", "关闭", "禁行"),
}
_FILTER_TEXT_FIELDS = ("subEventTypeName", "situation", "situationRemark")


def filter_construction_plans(
    plans: list[dict[str, object]],
    *,
    road_code: str,
    time_range: ConstructionTimeRange,
    direction: str | None = None,
    location: str | None = None,
    construction_type: str | None = None,
    impact: str | None = None,
) -> list[dict[str, object]]:
    """按道路、时间及用户明确限定条件筛选施工计划。"""

    LOGGER.info(
        "施工计划筛选开始: road_code=%s start_time=%s end_time=%s source_text=%s "
        "used_default_time=%s direction=%s location=%s construction_type=%s impact=%s "
        "input_count=%s",
        road_code,
        time_range.start_time.isoformat(),
        time_range.end_time.isoformat(),
        time_range.source_text,
        time_range.used_default,
        direction,
        location,
        construction_type,
        impact,
        len(plans),
    )
    matched_plans: list[tuple[datetime, dict[str, object]]] = []
    seen_keys: set[tuple[object, ...]] = set()
    for plan in plans:
        begin_time = _parse_begin_time(plan.get("beginTime"))
        if begin_time is None:
            LOGGER.warning("施工计划时间无法解析，已跳过: id=%s", plan.get("id"))
            continue
        if not _matches_road(plan, road_code):
            continue
        if not time_range.start_time <= begin_time < time_range.end_time:
            continue
        if not _matches_optional_filters(plan, direction, location, construction_type, impact):
            continue
        deduplication_key = _build_deduplication_key(plan)
        if deduplication_key in seen_keys:
            continue
        seen_keys.add(deduplication_key)
        normalized_plan = dict(plan)
        normalized_plan["beginTime"] = begin_time.strftime("%Y-%m-%d %H:%M:%S")
        matched_plans.append((begin_time, normalized_plan))
    matched_plans.sort(key=lambda item: item[0])
    filtered_plans = [plan for _, plan in matched_plans]
    LOGGER.info(
        "施工计划筛选完成: road_code=%s start_time=%s end_time=%s matched_count=%s",
        road_code,
        time_range.start_time.isoformat(),
        time_range.end_time.isoformat(),
        len(filtered_plans),
    )
    return filtered_plans


def _parse_begin_time(value: object) -> datetime | None:
    normalized_value = str(value or "").strip()
    for time_format in _TIME_FORMATS:
        try:
            return datetime.strptime(normalized_value, time_format).replace(
                tzinfo=SHANGHAI_TIMEZONE
            )
        except ValueError:
            continue
    return None


def _matches_road(plan: dict[str, object], road_code: str) -> bool:
    returned_code = str(plan.get("roadGBCode") or "").strip().upper()
    return returned_code == road_code.strip().upper()


def _matches_optional_filters(
    plan: dict[str, object],
    direction: str | None,
    location: str | None,
    construction_type: str | None,
    impact: str | None,
) -> bool:
    direction_searchable_text = " ".join(
        str(plan.get(field_name) or "")
        for field_name in ("directionName", "situation", "situationRemark")
    )
    if direction and _normalize_text(direction) not in _normalize_text(plan.get("directionName")):
        return False
    if location and _normalize_text(location) not in _normalize_text(direction_searchable_text):
        return False
    searchable_text = _build_filter_searchable_text(plan)
    if construction_type and not _matches_term_group(
        construction_type,
        searchable_text,
        _CONSTRUCTION_TYPE_TERMS,
    ):
        return False
    return not impact or _matches_term_group(impact, searchable_text, _IMPACT_TERMS)


def _build_filter_searchable_text(plan: dict[str, object]) -> str:
    return " ".join(str(plan.get(field_name) or "") for field_name in _FILTER_TEXT_FIELDS)


def _matches_term_group(
    query_term: str,
    searchable_text: str,
    term_groups: dict[str, tuple[str, ...]],
) -> bool:
    normalized_query_term = _normalize_text(query_term)
    normalized_text = _normalize_text(searchable_text)
    for group_name, terms in term_groups.items():
        normalized_terms = {_normalize_text(value) for value in (group_name, *terms)}
        if normalized_query_term not in normalized_terms:
            continue
        return any(term in normalized_text for term in normalized_terms)
    return normalized_query_term in normalized_text


def _normalize_text(value: object) -> str:
    normalized_value = _ROAD_CODE_PATTERN.sub("", str(value or ""))
    return normalized_value.replace("方向", "").replace(" ", "").strip().lower()


def _build_deduplication_key(plan: dict[str, object]) -> tuple[object, ...]:
    plan_id = str(plan.get("id") or "").strip()
    if plan_id:
        return ("id", plan_id)
    return tuple(
        plan.get(field_name)
        for field_name in (
            "roadGBCode",
            "beginTime",
            "directionName",
            "subEventTypeName",
            "situation",
            "situationRemark",
        )
    )
