"""路况报告上下文装配器 —— 将结构化数据渲染为 LLM prompt 文本。"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.event_filter import should_filter_report_event
from app.agent.report.result_builder import (
    _extract_congestion_total_mile,
    _extract_payload_items,
    _filter_report_items,
    _format_direction,
    _format_entrance_label,
    _format_event_category,
    _format_milestone,
    _format_number,
    _should_filter_major_event,
    _string_or_placeholder,
)


def _build_identity(road_code: object | None, road_name: object | None) -> str:
    code_text = _string_or_placeholder(road_code)
    name_text = _string_or_placeholder(road_name)
    if code_text == "未知" and name_text == "未知":
        return "未知"
    if code_text == "未知":
        return name_text
    if name_text == "未知":
        return code_text
    return f"{code_text} / {name_text}"


def _build_item_section(
    title: str,
    items: list[dict[str, object]],
    formatter: Callable[[dict[str, object]], str],
) -> str:
    lines = [f"{title}（{len(items)}条）："]
    if not items:
        lines.append("- 暂无")
        return "\n".join(lines)
    for item in items:
        lines.append(formatter(item))
    return "\n".join(lines)


def _build_congestion_line(item: dict[str, object]) -> str:
    road_identity = _build_identity(
        item.get("roadGBCode") or item.get("roadGbCode") or item.get("roadCode"),
        item.get("roadName"),
    )
    direction = _format_direction(
        item.get("directionName"),
        item.get("directionType"),
        item.get("direction"),
    )
    location = (
        f"K{_format_milestone(item.get('beginMilestoneStr') or item.get('beginMilestone'))}"
        f"-K{_format_milestone(item.get('endMilestoneStr') or item.get('endMilestone'))}"
    )
    expected_end_time = _string_or_placeholder(
        item.get("expectedTime")
        or item.get("expectedEndTime")
        or item.get("endTime")
    )
    event_category = _format_event_category(
        item.get("eventClass"),
        item.get("eventType"),
        item.get("subEventTypeId"),
    )
    parts = [
        f"- {road_identity}",
        f"方向 {direction}",
        f"区间 {location}",
        f"缓行里程 {_format_number(item.get('roadAmbleMile'))} 公里",
        f"开始 {_string_or_placeholder(item.get('beginTime'))}",
        f"预计结束 {expected_end_time}",
        f"事件分类 {event_category}",
        f"管制措施 {_string_or_placeholder(item.get('controlMeasures'))}",
        f"现场情况 {_string_or_placeholder(item.get('situationRemark'))}",
        f"占道情况 {_string_or_placeholder(item.get('jeeves'))}",
        f"描述 {_string_or_placeholder(item.get('des'))}",
    ]
    return " | ".join(parts)


def _build_control_line(item: dict[str, object]) -> str:
    road_identity = _build_identity(
        item.get("roadGBCode") or item.get("roadGbCode") or item.get("roadCode"),
        item.get("roadName"),
    )
    direction = _format_direction(
        item.get("directionName"),
        item.get("directionType"),
        item.get("direction"),
    )
    station_name = _string_or_placeholder(
        item.get("tollName") or item.get("entranceName") or item.get("controlName")
    )
    entrance_label = _format_entrance_label(item.get("entrance"))
    control_type = _string_or_placeholder(
        item.get("controlTypeName") or item.get("controlType")
    )
    limit_measure = _string_or_placeholder(
        item.get("limitMeasureTypeName") or item.get("controlMeasures")
    )
    end_time = _string_or_placeholder(
        item.get("endTime") or item.get("expectedTime") or item.get("expectedEndTime")
    )
    description = _string_or_placeholder(item.get("des") or item.get("description"))
    parts = [
        f"- {road_identity}",
        f"方向 {direction}",
        f"收费站 {station_name}",
        f"出入口 {entrance_label}",
        f"管制类型 {control_type}",
        f"措施 {limit_measure}",
        f"开始 {_string_or_placeholder(item.get('startTime') or item.get('beginTime'))}",
        f"结束 {end_time}",
        f"描述 {description}",
    ]
    return " | ".join(parts)


def _build_exit_line(item: dict[str, object]) -> str:
    road_identity = _build_identity(
        item.get("roadGBCode") or item.get("roadGbCode") or item.get("roadCode"),
        item.get("roadName"),
    )
    direction = _format_direction(
        item.get("directionName"),
        item.get("directionType"),
        item.get("direction"),
    )
    station_name = _string_or_placeholder(
        item.get("tollName") or item.get("exitName") or item.get("entranceName")
    )
    entrance_label = _format_entrance_label(item.get("entrance"))
    control_type = _string_or_placeholder(
        item.get("controlTypeName") or item.get("controlType")
    )
    limit_measure = _string_or_placeholder(
        item.get("limitMeasureTypeName") or item.get("controlMeasures")
    )
    end_time = _string_or_placeholder(
        item.get("endTime") or item.get("expectedTime") or item.get("expectedEndTime")
    )
    description = _string_or_placeholder(item.get("des") or item.get("description"))
    parts = [
        f"- {road_identity}",
        f"方向 {direction}",
        f"收费站 {station_name}",
        f"出入口 {entrance_label}",
        f"管制状态 {control_type}",
        f"措施 {limit_measure}",
        f"开始 {_string_or_placeholder(item.get('startTime') or item.get('beginTime'))}",
        f"结束 {end_time}",
        f"描述 {description}",
    ]
    return " | ".join(parts)


def build_compact_report_context(
    response_payload: dict[str, object] | list[dict[str, object]],
) -> str:
    """构建报告上下文的紧凑文本格式，供 answer 节点 prompt 注入。"""

    if not isinstance(response_payload, dict):
        lines = [
            "查询时间：未知",
            "拥堵汇总（0条）：",
            "- 暂无",
            "",
            "重大事件（0条）：",
            "- 暂无",
            "",
            "主线管制（0条）：",
            "- 暂无",
            "",
            "收费站管制（0条）：",
            "- 暂无",
        ]
        return "\n".join(lines)

    query_time = _string_or_placeholder(response_payload.get("queryTime"))
    congestion_total_mile = _extract_congestion_total_mile(response_payload)
    congestion_items = _extract_payload_items(response_payload, "congestionTopN")
    major_items = _extract_payload_items(response_payload, "majorTopN")
    control_items = _extract_payload_items(response_payload, "controlTopN")
    exit_items = _extract_payload_items(response_payload, "exitTopN")

    filtered_congestion_items = _filter_report_items(
        congestion_items,
        should_filter_report_event,
    )
    filtered_major_items = _filter_report_items(
        major_items,
        _should_filter_major_event,
    )
    filtered_control_items = _filter_report_items(
        control_items,
        should_filter_report_event,
    )

    congestion_section = _build_item_section(
        "拥堵汇总",
        filtered_congestion_items,
        _build_congestion_line,
    )
    major_section = _build_item_section(
        "重大事件",
        filtered_major_items,
        _build_congestion_line,
    )
    control_section = _build_item_section(
        "主线管制",
        filtered_control_items,
        _build_control_line,
    )
    exit_section = _build_item_section(
        "收费站管制",
        exit_items,
        _build_exit_line,
    )

    lines = [f"查询时间：{query_time}"]
    if congestion_total_mile is not None:
        lines.append(f"拥堵总里程：{_format_number(congestion_total_mile)} 公里")
    lines.append(congestion_section)
    lines.append("")
    lines.append(major_section)
    lines.append("")
    lines.append(control_section)
    lines.append("")
    lines.append(exit_section)
    return "\n".join(lines)
