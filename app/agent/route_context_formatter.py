"""路线节点结果与上下文的基础格式化函数。"""

from __future__ import annotations

from collections.abc import Iterable


def deduplicate_strings(values: Iterable[object]) -> list[str]:
    """按出现顺序去重非空字符串。"""

    seen: set[str] = set()
    ordered_values: list[str] = []
    for raw_value in values:
        value = str(raw_value).strip()
        if not value or value in seen:
            continue
        seen.add(value)
        ordered_values.append(value)
    return ordered_values


def normalize_route_direction(direction_type: object, direction_name: object) -> str:
    direction_name_text = str(direction_name or "").strip()
    if direction_name_text:
        return direction_name_text
    direction_type_text = str(direction_type or "").strip()
    if direction_type_text in {"00", "0", "双向"}:
        return "双向"
    stripped_direction = direction_type_text.lstrip("0")
    if stripped_direction == "1":
        return "上行"
    if stripped_direction == "2":
        return "下行"
    return direction_type_text or "未知"


def normalize_status_code(status_code: object) -> str | None:
    if status_code is None:
        return None
    if isinstance(status_code, bool):
        return str(int(status_code))
    if isinstance(status_code, int):
        return str(status_code)
    if isinstance(status_code, float) and status_code.is_integer():
        return str(int(status_code))

    normalized = str(status_code).strip()
    if not normalized:
        return None
    if normalized.isdigit():
        return str(int(normalized))
    return normalized


def resolve_station_status_label(status_code: object) -> str | None:
    normalized_status = normalize_status_code(status_code)
    if not normalized_status:
        return None
    if normalized_status == "0":
        return "开启"
    if normalized_status == "10202":
        return "关闭"
    if normalized_status == "10203":
        return "限流"
    if normalized_status == "10204":
        return "分流"
    return normalized_status


def string_or_placeholder(value: object, placeholder: str) -> str:
    if value is None:
        return placeholder
    text = str(value).strip()
    return text or placeholder


def format_distance_km(distance_meters: object) -> str:
    if isinstance(distance_meters, (int, float)):
        return f"{distance_meters / 1000:g}"
    return "0"


def format_duration_hm(duration_minutes: object) -> str:
    if not isinstance(duration_minutes, (int, float)):
        return "0分"
    total_minutes = int(duration_minutes)
    hours, minutes = divmod(total_minutes, 60)
    if hours and minutes:
        return f"{hours}小时{minutes}分"
    if hours:
        return f"{hours}小时"
    return f"{minutes}分"


def format_toll(toll: object) -> str:
    if isinstance(toll, (int, float)):
        return f"{toll:g}"
    return "0"


def format_milestone(value: object) -> str:
    text = string_or_placeholder(value, "未知")
    return text[1:] if text.startswith("K") else text
