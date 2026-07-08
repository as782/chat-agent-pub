"""路况报告文本格式化工具 —— 道路编号提取、方向格式化、事件分类等纯文本处理。"""

from __future__ import annotations

import re

from app.agent.catalog.event import resolve_event_type_name, resolve_sub_event_type
from app.agent.catalog.event_filter import first_non_empty as _single_first_non_empty

_ROAD_CODE_PATTERN = re.compile(r"([GS]\d{1,4})", re.IGNORECASE)


def first_non_empty(*values: object | None) -> str | None:
    """Return the first non-empty normalized string from a value sequence."""

    for value in values:
        normalized_value = _single_first_non_empty(value)
        if normalized_value:
            return normalized_value
    return None


def build_exit_action(item: dict[str, object], *, entrance_label: str) -> str:
    control_result = (
        first_non_empty(
            item.get("controlTypeName"),
            map_control_type(item.get("controlType")),
        )
        or "无"
    )
    measure = first_non_empty(item.get("limitMeasureTypeName"), item.get("controlMeasures"))
    if measure and measure not in control_result and measure != "无":
        control_result = f"{control_result}（{measure}）"
    return f"{entrance_label}{control_result}"


def normalize_control_reason(description: str | None) -> str | None:
    if description is None:
        return None
    normalized_description = description.strip("。；;，, ")
    if not normalized_description:
        return None
    return normalized_description or None


def normalize_congestion_description(
    description: str | None,
    *,
    road_raw_name: str,
    road_code: str,
    direction: str,
) -> str:
    if description is None:
        return ""
    normalized_description = description.strip().rstrip("。")
    if not normalized_description:
        return ""

    if normalized_description.startswith(road_raw_name):
        normalized_description = normalized_description[len(road_raw_name) :].lstrip("-—– ")
    if road_code != "未知" and normalized_description.startswith(road_code):
        normalized_description = normalized_description[len(road_code) :].lstrip("-—– ")
    if direction != "未知" and normalized_description.startswith(direction):
        normalized_description = normalized_description[len(direction) :].lstrip("，, ")

    normalized_description = normalized_description.strip("，, ")
    if not normalized_description:
        return direction
    return normalized_description


def format_distance(value: object | None) -> str:
    if value is None:
        return ""
    formatted_value = format_numeric_value(value)
    if not formatted_value:
        return ""
    return f"缓行{formatted_value}公里"


def format_numeric_value(value: object | None) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    try:
        numeric_value = float(text)
    except ValueError:
        return text
    if numeric_value.is_integer():
        return str(int(numeric_value))
    return f"{numeric_value:.1f}".rstrip("0").rstrip(".")


def extract_road_code(value: object | None) -> str | None:
    if value is None:
        return None
    match = _ROAD_CODE_PATTERN.search(str(value))
    if match is None:
        return None
    return match.group(1).upper()


def format_direction(*candidates: object | None) -> str:
    direction_map = {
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
        if text in direction_map:
            return direction_map[text]
        if any("\u4e00" <= char <= "\u9fff" for char in text):
            return text
    for candidate in candidates:
        if candidate is None:
            continue
        text = str(candidate).strip()
        if text:
            return text
    return "未知"


def format_entrance_label(entrance: object | None, entrance_name: object | None) -> str:
    resolved_name = first_non_empty(entrance_name)
    if resolved_name:
        return resolved_name

    entrance_text = first_non_empty(entrance)
    if entrance_text in {"0", "出口"}:
        return "出口"
    if entrance_text in {"1", "入口"}:
        return "入口"
    return entrance_text or "未知"


def map_control_type(value: object | None) -> str | None:
    normalized_value = first_non_empty(value) or ""
    if not normalized_value:
        return None

    control_type_map = {
        "10110": "硬路肩开放",
        "10202": "关闭",
        "10203": "限流",
        "10204": "分流",
    }
    if normalized_value in control_type_map:
        return control_type_map[normalized_value]
    return normalized_value


def entrance_order(value: object | None) -> int:
    entrance_text = first_non_empty(value)
    if entrance_text in {"1", "入口"}:
        return 0
    if entrance_text in {"0", "出口"}:
        return 1
    return 2


def escape_markdown_cell(value: object | None) -> str:
    if value is None:
        return "无"
    return str(value).replace("|", "\\|")


def format_event_category(
    event_class: object | None,
    event_type: object | None,
    sub_event_type_id: object | None,
) -> str:
    class_label = first_non_empty(event_class) or "未知"
    type_label = first_non_empty(event_type) or "未知"
    resolved_class_label = resolve_event_type_name(class_label) or class_label
    resolved_type_label = resolve_event_type_name(type_label) or type_label
    if resolved_type_label == "未知" or resolved_type_label == resolved_class_label:
        category = resolved_class_label
    else:
        category = f"{resolved_class_label}（{resolved_type_label}）"

    sub_event = resolve_sub_event_type(sub_event_type_id)
    if sub_event is None or sub_event["name"] == "无":
        return category
    return f"{category} / 小类{sub_event['name']}"
