"""Network report row construction helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.agent.event_filter import should_filter_major_report_event, should_filter_report_event
from app.agent.network_report_text import (
    build_exit_action,
    entrance_order,
    extract_road_code,
    format_direction,
    format_distance,
    format_entrance_label,
    format_event_category,
    format_numeric_value,
    map_control_type,
    normalize_congestion_description,
    normalize_control_reason,
)
from app.agent.network_report_text import first_non_empty as _first_non_empty

_ROAD_CODE_PATTERN = re.compile(r"([GS]\d{1,4})", re.IGNORECASE)
_ROAD_NAME_PREFIX_PATTERN = re.compile(r"^[GS]\d{1,4}", re.IGNORECASE)
_PAREN_SEGMENT_PATTERN = re.compile(r"[（(](.*?)[）)]")
_SUFFIX_SEGMENT_PATTERN = re.compile(r"^(.*?)([\u4e00-\u9fffA-Za-z0-9\[\]]{1,12}段?)$")


@dataclass(slots=True)
class _RoadProfile:
    code: str
    highway_name: str
    segment: str
    raw_name: str
    score: int


@dataclass(slots=True)
class _ReportRow:
    road_code: str
    highway_name: str
    segment: str
    station_control: str
    traffic: str


def build_network_report_rows(
    normalized_result: dict[str, object],
) -> tuple[str, list[_ReportRow]]:
    """Build report rows and the stable summary string from a normalized result."""

    congestion_items = _coerce_items(normalized_result.get("congestion_top_items"))
    major_items = _coerce_items(normalized_result.get("major_top_items"))
    control_items = _coerce_items(normalized_result.get("control_top_items"))
    exit_items = _coerce_items(normalized_result.get("exit_top_items"))

    filtered_congestion_items = [
        item for item in congestion_items if not should_filter_report_event(item)
    ]
    filtered_major_items = [
        item for item in major_items if not should_filter_major_report_event(item)
    ]
    filtered_control_items = [
        item for item in control_items if not should_filter_report_event(item)
    ]
    filtered_exit_items = exit_items

    road_profiles = _build_road_profiles(
        congestion_items=filtered_congestion_items,
        major_items=filtered_major_items,
        control_items=filtered_control_items,
        exit_items=filtered_exit_items,
    )

    exit_rows = _build_exit_rows(exit_items=filtered_exit_items, road_profiles=road_profiles)
    control_rows = _build_control_rows(
        control_items=filtered_control_items,
        road_profiles=road_profiles,
    )
    major_rows = _build_major_rows(
        major_items=filtered_major_items,
        road_profiles=road_profiles,
    )
    congestion_rows = _build_congestion_rows(
        congestion_items=filtered_congestion_items,
        road_profiles=road_profiles,
    )
    rows = [*exit_rows, *control_rows, *major_rows, *congestion_rows]

    summary = _build_summary(
        exit_row_count=len(exit_rows),
        control_row_count=len(control_rows),
        major_row_count=len(major_rows),
        congestion_row_count=len(congestion_rows),
        congestion_total_mile=normalized_result.get("congestion_total_mile"),
    )
    return summary, rows


def _coerce_items(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _build_road_profiles(
    *,
    congestion_items: list[dict[str, object]],
    major_items: list[dict[str, object]],
    control_items: list[dict[str, object]],
    exit_items: list[dict[str, object]],
) -> dict[str, _RoadProfile]:
    profiles: dict[str, _RoadProfile] = {}
    for item in [*exit_items, *control_items, *major_items, *congestion_items]:
        road_key = _build_road_key(item)
        profile = _parse_road_profile(item)
        existing_profile = profiles.get(road_key)
        if existing_profile is None or profile.score > existing_profile.score:
            profiles[road_key] = profile
    return profiles


def _build_exit_rows(
    *,
    exit_items: list[dict[str, object]],
    road_profiles: dict[str, _RoadProfile],
) -> list[_ReportRow]:
    grouped_rows: dict[tuple[str, str, str, str, str], dict[str, object]] = {}

    for item in exit_items:
        road_profile = _resolve_road_profile(item, road_profiles)
        station_name = _first_non_empty(
            item.get("tollName"),
            item.get("exitName"),
            item.get("entranceName"),
        ) or "未知收费站"
        direction = format_direction(
            item.get("directionName"),
            item.get("directionType"),
            item.get("direction"),
        )
        group_key = (
            road_profile.code,
            road_profile.highway_name,
            road_profile.segment,
            station_name,
            direction,
        )
        row_group = grouped_rows.get(group_key)
        if row_group is None:
            row_group = {
                "profile": road_profile,
                "station_name": station_name,
                "direction": direction,
                "actions": [],
                "action_keys": set(),
            }
            grouped_rows[group_key] = row_group

        entrance_label = format_entrance_label(
            item.get("entrance"),
            item.get("entranceName"),
        )
        action_text = build_exit_action(item, entrance_label=entrance_label)
        action_key = (entrance_order(item.get("entrance")), action_text)
        if action_key in row_group["action_keys"]:
            continue
        row_group["action_keys"].add(action_key)
        row_group["actions"].append(action_key)

    rows: list[_ReportRow] = []
    for row_group in grouped_rows.values():
        ordered_actions = [
            action_text
            for _, action_text in sorted(
                row_group["actions"],
                key=lambda action: (action[0], action[1]),
            )
        ]
        direction_text = str(row_group["direction"])
        action_suffix = "、".join(ordered_actions) if ordered_actions else "无"
        station_control = f"{row_group['station_name']}，{direction_text}{action_suffix}"
        profile = row_group["profile"]
        rows.append(
            _ReportRow(
                road_code=profile.code,
                highway_name=profile.highway_name,
                segment=profile.segment,
                station_control=station_control,
                traffic="无",
            )
        )
    return rows


def _build_control_rows(
    *,
    control_items: list[dict[str, object]],
    road_profiles: dict[str, _RoadProfile],
) -> list[_ReportRow]:
    rows: list[_ReportRow] = []
    for item in control_items:
        road_profile = _resolve_road_profile(item, road_profiles)
        direction = format_direction(
            item.get("directionName"),
            item.get("directionType"),
            item.get("direction"),
        )
        control_type = _first_non_empty(
            item.get("controlTypeName"),
            map_control_type(item.get("controlType")),
        ) or "管制"
        description = normalize_control_reason(
            _first_non_empty(
                item.get("des"),
                item.get("limitMeasureTypeName"),
                item.get("controlMeasures"),
            )
        )
        traffic_parts = [direction, control_type]
        if description:
            traffic_parts.append(description)
        rows.append(
            _ReportRow(
                road_code=road_profile.code,
                highway_name=road_profile.highway_name,
                segment=road_profile.segment,
                station_control="无",
                traffic="，".join(part for part in traffic_parts if part and part != "未知"),
            )
        )
    return rows


def _build_major_rows(
    *,
    major_items: list[dict[str, object]],
    road_profiles: dict[str, _RoadProfile],
) -> list[_ReportRow]:
    rows: list[_ReportRow] = []
    for item in major_items:
        road_profile = _resolve_road_profile(item, road_profiles)
        direction = format_direction(
            item.get("directionName"),
            item.get("directionType"),
            item.get("direction"),
        )
        description = normalize_congestion_description(
            _first_non_empty(item.get("des")),
            road_raw_name=road_profile.raw_name,
            road_code=road_profile.code,
            direction=direction,
        )
        event_category = format_event_category(
            item.get("eventClass"),
            item.get("eventType"),
            item.get("subEventTypeId"),
        )
        traffic_parts = ["重大事件"]
        if direction and direction != "未知":
            traffic_parts.append(direction)
        if event_category and event_category != "未知":
            traffic_parts.append(event_category)
        if description:
            traffic_parts.append(description)
        rows.append(
            _ReportRow(
                road_code=road_profile.code,
                highway_name=road_profile.highway_name,
                segment=road_profile.segment,
                station_control="无",
                traffic="，".join(traffic_parts) or "重大事件",
            )
        )
    return rows


def _build_congestion_rows(
    *,
    congestion_items: list[dict[str, object]],
    road_profiles: dict[str, _RoadProfile],
) -> list[_ReportRow]:
    rows: list[_ReportRow] = []
    for item in congestion_items:
        road_profile = _resolve_road_profile(item, road_profiles)
        direction = format_direction(
            item.get("directionName"),
            item.get("directionType"),
            item.get("direction"),
        )
        description = normalize_congestion_description(
            _first_non_empty(item.get("des")),
            road_raw_name=road_profile.raw_name,
            road_code=road_profile.code,
            direction=direction,
        )
        if not description:
            distance = format_distance(item.get("roadAmbleMile"))
            parts: list[str] = []
            if direction and direction != "未知":
                if "方向" in direction:
                    parts.append(direction)
                else:
                    parts.append(f"{direction}方向")
            if distance and distance != "未知":
                parts.append(distance)
            description = "，".join(parts)
        rows.append(
            _ReportRow(
                road_code=road_profile.code,
                highway_name=road_profile.highway_name,
                segment=road_profile.segment,
                station_control="无",
                traffic=description or "无",
            )
        )
    return rows


def _build_summary(
    *,
    exit_row_count: int,
    control_row_count: int,
    major_row_count: int,
    congestion_row_count: int,
    congestion_total_mile: object | None,
) -> str:
    has_no_rows = (
        exit_row_count == 0
        and control_row_count == 0
        and major_row_count == 0
        and congestion_row_count == 0
    )
    if has_no_rows:
        return "当前全路网整体运行平稳，暂未监测到收费站管控、主线管制、重大事件或缓行事件。"

    summary_parts: list[str] = []
    if exit_row_count:
        summary_parts.append(f"{exit_row_count}处收费站管控")
    if control_row_count:
        summary_parts.append(f"{control_row_count}处主线管制")
    if major_row_count:
        summary_parts.append(f"{major_row_count}处重大事件")
    if congestion_row_count:
        summary_parts.append(f"{congestion_row_count}处缓行事件")
    if congestion_total_mile is not None:
        summary_parts.append(f"拥堵总里程约{format_numeric_value(congestion_total_mile)}公里")

    return "当前全路网监测到" + "、".join(summary_parts) + "，整体以局部异常为主。"


def _resolve_road_profile(
    item: dict[str, object],
    road_profiles: dict[str, _RoadProfile],
) -> _RoadProfile:
    return road_profiles.get(_build_road_key(item)) or _parse_road_profile(item)


def _parse_road_profile(item: dict[str, object]) -> _RoadProfile:
    raw_name = _first_non_empty(item.get("roadName")) or "未知"
    explicit_code = _first_non_empty(
        item.get("roadGBCode"),
        item.get("roadGbCode"),
        item.get("roadCode"),
    )
    road_code = explicit_code or extract_road_code(raw_name) or "未知"

    name_without_code = _ROAD_NAME_PREFIX_PATTERN.sub("", raw_name).strip() or raw_name
    paren_match = _PAREN_SEGMENT_PATTERN.search(name_without_code)
    segment = paren_match.group(1).strip() if paren_match else None
    base_name = _PAREN_SEGMENT_PATTERN.sub("", name_without_code).strip(" -") or name_without_code

    if segment is None:
        suffix_match = _SUFFIX_SEGMENT_PATTERN.match(base_name)
        if suffix_match:
            candidate_name = suffix_match.group(1).strip()
            candidate_segment = suffix_match.group(2).strip()
            if candidate_name:
                base_name = candidate_name
                segment = candidate_segment

    highway_name = base_name.strip() or "未知"
    if (
        highway_name != "未知"
        and "高速" not in highway_name
        and "通道" not in highway_name
        and "环线" not in highway_name
        and "绕城" not in highway_name
    ):
        highway_name = f"{highway_name}高速"

    normalized_segment = segment.strip() if isinstance(segment, str) and segment.strip() else "无"
    score = 0
    if extract_road_code(raw_name):
        score += 2
    if "高速" in raw_name or "通道" in raw_name:
        score += 2
    if normalized_segment != "无":
        score += 2
    if "（" in raw_name or "(" in raw_name:
        score += 1

    return _RoadProfile(
        code=road_code,
        highway_name=highway_name,
        segment=normalized_segment,
        raw_name=raw_name,
        score=score,
    )


def _build_road_key(item: dict[str, object]) -> str:
    explicit_code = _first_non_empty(
        item.get("roadGBCode"),
        item.get("roadGbCode"),
        item.get("roadCode"),
    )
    if explicit_code:
        return explicit_code

    raw_name = _first_non_empty(item.get("roadName"))
    extracted_code = extract_road_code(raw_name)
    if extracted_code:
        return extracted_code

    road_id = _first_non_empty(item.get("roadId"), item.get("road"))
    if road_id:
        return road_id
    return raw_name or "unknown-road"
