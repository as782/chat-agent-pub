"""路况报告表格编排 —— 聚合各类事件行、构建路况摘要。"""

from __future__ import annotations

from app.agent.catalog.event_filter import (
    should_filter_major_report_event,
    should_filter_report_event,
)
from app.agent.report.network_text import format_numeric_value
from app.agent.report.table_row_builder import (
    _build_congestion_rows,
    _build_control_rows,
    _build_exit_rows,
    _build_major_rows,
    _build_road_key,
    _parse_road_profile,
    _ReportRow,
    _RoadProfile,
)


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
