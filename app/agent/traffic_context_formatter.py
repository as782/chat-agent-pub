"""路况上下文构建通用格式化函数。"""

from __future__ import annotations

from collections.abc import Iterable


def build_location_description(
    *,
    begin_milestone: object,
    end_milestone: object,
    direction_type: object,
) -> str | None:
    """根据方向和桩号构建位置描述。"""

    parts: list[str] = []
    direction_label = resolve_direction_label(direction_type)
    if direction_label:
        parts.append(f"方向:{direction_label}")
    elif direction_type not in (None, ""):
        parts.append(f"方向:{direction_type}")
    if begin_milestone not in (None, "") or end_milestone not in (None, ""):
        parts.append(
            "桩号:" f"{format_milestone(begin_milestone)}-{format_milestone(end_milestone)}"
        )
    return " ".join(parts) or None


def resolve_control_event_label(event_type: object) -> str:
    normalized_event_type = str(event_type or "").strip().lower()
    if normalized_event_type == "construction":
        return "施工"
    if normalized_event_type in {"control", "traffic_control"}:
        return "管制"
    return "交通事件"


def resolve_direction_label(direction_type: object) -> str | None:
    normalized_direction = str(direction_type or "").strip()
    if not normalized_direction:
        return None
    if normalized_direction in {"00", "0", "双向"}:
        return "双向"
    stripped_direction = normalized_direction.lstrip("0")
    if stripped_direction == "1":
        return "上行"
    if stripped_direction == "2":
        return "下行"
    if normalized_direction in {"上行", "下行"}:
        return normalized_direction
    return normalized_direction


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


def resolve_service_status_label(status_tag: object) -> str | None:
    normalized_status_tag = str(status_tag or "").strip()
    return normalized_status_tag or None


def normalize_status_code(status_code: object) -> str | None:
    """把 int / float / numeric string 统一成同一种状态码表示。"""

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


def normalize_station_name(value: object) -> str:
    normalized = str(value or "").strip()
    if not normalized:
        return ""
    return (
        normalized.replace("收费主站", "收费站")
        .replace("收费副站", "收费站")
        .replace("收费口", "收费站")
        .replace("站口", "收费站")
        .replace("出口", "")
        .replace("入口", "")
        .replace(" ", "")
    )


def format_direction(item: dict[str, object]) -> str:
    direction_label = str(item.get("direction_label") or "").strip()
    if direction_label:
        return direction_label
    direction_type = str(item.get("direction_type") or "").strip()
    return direction_type or "未知"


def format_milestone(value: object) -> str:
    text = string_or_placeholder(value, "未知")
    return text[1:] if text.startswith("K") else text


def format_number(value: object) -> str:
    if isinstance(value, (int, float)):
        text = f"{value:g}"
        return text or "0"
    return string_or_placeholder(value, "0")


def format_time_range(start_time: object, end_time: object) -> str:
    start_text = string_or_placeholder(start_time, "未知")
    end_text = string_or_placeholder(end_time, "未知")
    return f"{start_text}-{end_text}"


def is_abnormal_station_status(status_value: object) -> bool:
    status_label = str(resolve_station_status_label(status_value) or "").strip()
    return bool(status_label) and status_label != "开启"


def is_busy_service_area(status_value: object) -> bool:
    status_label = str(resolve_service_status_label(status_value) or "").strip()
    if not status_label:
        return False
    normalized_label = status_label.replace(" ", "")
    return normalized_label not in {"正常", "通畅", "畅通", "空闲", "不拥挤", "不繁忙", "无异常"}


def string_or_placeholder(value: object, placeholder: str) -> str:
    if value is None:
        return placeholder
    text = str(value).strip()
    return text or placeholder


def deduplicate_strings(values: Iterable[object]) -> list[str]:
    seen: set[str] = set()
    ordered_values: list[str] = []
    for raw_value in values:
        value = str(raw_value).strip()
        if not value or value in seen:
            continue
        seen.add(value)
        ordered_values.append(value)
    return ordered_values
