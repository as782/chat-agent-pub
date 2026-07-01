"""Network report payload normalization and context rendering."""

from __future__ import annotations

from collections.abc import Callable

from app.agent.event_catalog import resolve_event_type_name, resolve_sub_event_type
from app.agent.event_filter import should_filter_report_event
from app.agent.prompts import REPORT_CONTEXT_PROMPT_PREFIX


def build_report_normalized_result(
    response_payload: dict[str, object] | list[dict[str, object]],
) -> dict[str, object]:
    """Build the compact executor result for the network report node."""

    if isinstance(response_payload, list):
        return {
            "record_count": len(response_payload),
            "query_time": None,
            "congestion_total_mile": None,
            "congestion_top_count": 0,
            "major_top_count": 0,
            "accident_top_count": 0,
            "control_top_count": 0,
            "exit_top_count": 0,
            "congestion_top_items": [],
            "major_top_items": [],
            "accident_top_items": [],
            "control_top_items": [],
            "exit_top_items": [],
        }

    query_time = _string_or_placeholder(response_payload.get("queryTime"))
    congestion_total_mile = _extract_congestion_total_mile(response_payload)
    congestion_top_items = _extract_payload_items(response_payload, "congestionTopN")
    major_top_items = _extract_payload_items(response_payload, "majorTopN")
    accident_top_items = _extract_payload_items(response_payload, "accidentTopN")
    control_top_items = _extract_payload_items(response_payload, "controlTopN")
    exit_top_items = _extract_payload_items(response_payload, "exitTopN")

    filtered_congestion_items = _filter_report_items(
        congestion_top_items,
        should_filter_report_event,
    )
    filtered_major_items = _filter_report_items(
        major_top_items,
        _should_filter_major_event,
    )
    filtered_control_items = _filter_report_items(
        control_top_items,
        should_filter_report_event,
    )
    filtered_accident_items = _filter_report_items(
        accident_top_items,
        should_filter_report_event,
    )

    return {
        "record_count": 1,
        "query_time": query_time,
        "congestion_total_mile": congestion_total_mile,
        "congestion_top_count": len(filtered_congestion_items),
        "major_top_count": len(filtered_major_items),
        "accident_top_count": len(filtered_accident_items),
        "control_top_count": len(filtered_control_items),
        "exit_top_count": len(exit_top_items),
        "congestion_top_items": filtered_congestion_items,
        "major_top_items": filtered_major_items,
        "accident_top_items": filtered_accident_items,
        "control_top_items": filtered_control_items,
        "exit_top_items": exit_top_items,
    }


def build_report_context(
    response_payload: dict[str, object] | list[dict[str, object]],
) -> str:
    """Build the prompt snippet used by answer generation."""

    return "\n".join(
        [
            REPORT_CONTEXT_PROMPT_PREFIX,
            _build_compact_report_context(response_payload),
        ]
    )


def _string_or_placeholder(value: object | None) -> str:
    if value is None:
        return "未知"
    text = str(value).strip()
    return text if text else "未知"


def _format_number(value: object | None) -> str:
    if value is None:
        return "未知"
    if isinstance(value, str):
        text = value.strip()
        return text if text else "未知"
    return str(value)


def _format_direction(*candidates: object | None) -> str:
    mapping = {
        "0": "双向",
        "00": "双向",
        "双向": "双向",
        "1": "上行",
        "01": "上行",
        "100700": "上行",
        "上行": "上行",
        "2": "下行",
        "02": "下行",
        "100701": "下行",
        "下行": "下行",
    }
    for candidate in candidates:
        if candidate is None:
            continue
        text = str(candidate).strip()
        if not text:
            continue
        if text in mapping:
            return mapping[text]
        if any("\u4e00" <= char <= "\u9fff" for char in text):
            return text
    for candidate in candidates:
        if candidate is None:
            continue
        text = str(candidate).strip()
        if text:
            return text
    return "未知"


def _format_milestone(value: object | None) -> str:
    if value is None:
        return "未知"
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("K"):
            text = text[1:]
        return text if text else "未知"
    return str(value)


def _format_entrance_label(value: object | None) -> str:
    mapping = {
        "0": "出口",
        "1": "入口",
        "出口": "出口",
        "入口": "入口",
    }
    if value is None:
        return "未知"
    text = str(value).strip()
    if not text:
        return "未知"
    return mapping.get(text, text)


def _format_event_category(
    event_class: object | None,
    event_type: object | None,
    sub_event_type_id: object | None = None,
) -> str:
    class_label = _string_or_placeholder(event_class)
    type_label = _string_or_placeholder(event_type)

    resolved_class_label = resolve_event_type_name(class_label) or class_label
    resolved_type_label = resolve_event_type_name(type_label) or type_label
    if resolved_type_label == "未知" or resolved_type_label == resolved_class_label:
        category = resolved_class_label
    else:
        category = f"{resolved_class_label}（{resolved_type_label}）"

    sub_event = resolve_sub_event_type(sub_event_type_id)
    if sub_event is None or sub_event["name"] == "无":
        return category
    return f"{category} / 小类 {sub_event['name']}"


def _extract_payload_items(
    response_payload: dict[str, object] | list[dict[str, object]],
    key: str,
) -> list[dict[str, object]]:
    if not isinstance(response_payload, dict):
        return []
    items = response_payload.get(key, [])
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _extract_congestion_total_mile(response_payload: dict[str, object]) -> object | None:
    congestion_payload = response_payload.get("congestion")
    if isinstance(congestion_payload, dict):
        total_mile = congestion_payload.get("totalMile")
        if total_mile is not None:
            return total_mile
    if "congestionTotalMile" in response_payload:
        return response_payload.get("congestionTotalMile")
    return None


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


def _should_filter_major_event(item: dict[str, object]) -> bool:
    event_type = _string_or_placeholder(item.get("eventType"))
    control_type = _string_or_placeholder(item.get("controlType"))
    return event_type in {"01", "97"} or control_type == "10110"


def _filter_report_items(
    items: list[dict[str, object]],
    predicate: Callable[[dict[str, object]], bool],
) -> list[dict[str, object]]:
    return [item for item in items if not predicate(item)]


def _build_compact_report_context(
    response_payload: dict[str, object] | list[dict[str, object]],
) -> str:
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
