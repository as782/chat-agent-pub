"""服务区数据提取器 —— 充电/商业/标签等原始数据的提取与格式化。"""

from __future__ import annotations

from collections.abc import Iterable


def string_or_placeholder(value: object | None, placeholder: str) -> str:
    """将可选值规范化为可读字符串。"""

    if value is None:
        return placeholder
    text = str(value).strip()
    return text or placeholder


def build_charge_summary_lines(service: dict[str, object]) -> list[str]:
    """为服务区渲染充电摘要行。"""

    charge_items = _coerce_charge_items(service)
    if not charge_items:
        return []

    lines: list[str] = []
    for charge_item in charge_items:
        prefix = ""
        if len(charge_items) > 1:
            prefix = f"第{charge_item.get('index')}组："

        has_count_fields = any(
            charge_item.get(key) is not None
            for key in (
                "total_charging_num",
                "total_dc_charging_num",
                "total_ac_charging_num",
                "total_free_charging_num",
                "total_free_dc_charging_num",
                "total_free_ac_charging_num",
            )
        )
        if has_count_fields:
            total_charging_num = string_or_placeholder(
                charge_item.get("total_charging_num"),
                "未知",
            )
            total_dc_charging_num = string_or_placeholder(
                charge_item.get("total_dc_charging_num"),
                "未知",
            )
            total_ac_charging_num = string_or_placeholder(
                charge_item.get("total_ac_charging_num"),
                "未知",
            )
            total_free_charging_num = string_or_placeholder(
                charge_item.get("total_free_charging_num"),
                "未知",
            )
            total_free_dc_charging_num = string_or_placeholder(
                charge_item.get("total_free_dc_charging_num"),
                "未知",
            )
            total_free_ac_charging_num = string_or_placeholder(
                charge_item.get("total_free_ac_charging_num"),
                "未知",
            )
            lines.append(
                f"{prefix}总充电桩：{total_charging_num} 个，快充：{total_dc_charging_num} 个，"
                f"慢充：{total_ac_charging_num} 个，空闲充电桩：{total_free_charging_num} 个，"
                f"空闲快充：{total_free_dc_charging_num} 个，"
                f"空闲慢充：{total_free_ac_charging_num} 个"
            )
        else:
            brand = string_or_placeholder(charge_item.get("brand"), "未知")
            pile_count = string_or_placeholder(charge_item.get("pile_count"), "未知")
            power = string_or_placeholder(charge_item.get("power"), "未知")
            status = string_or_placeholder(charge_item.get("status"), "未知")
            lines.append(
                f"{prefix}充电品牌：{brand}，桩数：{pile_count}，功率：{power}，状态：{status}"
            )

    if len(charge_items) > 2:
        lines.append(f"其余 {len(charge_items) - 2} 组充电统计已省略")

    lines.append("空闲桩数量仅表示统计口径，不等于实时占用状态。")
    return lines


def extract_commercial_items(first_result: dict[str, object]) -> list[dict[str, object]]:
    """从第一个服务区结果提取商业配套项。"""

    commercial_list = first_result.get("commercialList", [])
    if not isinstance(commercial_list, list):
        return []

    commercial_items: list[dict[str, object]] = []
    for item in commercial_list:
        if not isinstance(item, dict):
            continue
        commercial_items.append(
            {
                "code": item.get("code"),
                "name": item.get("name"),
                "business_start_time": item.get("businessStartTime"),
                "business_end_time": item.get("businessEndTime"),
            }
        )
    return commercial_items


def build_commercial_summary_lines(service: dict[str, object]) -> list[str]:
    """为服务区渲染商业配套摘要行。"""

    commercial_list = service.get("commercialList", [])
    if not isinstance(commercial_list, list):
        return []

    commercial_lines: list[str] = []
    seen_names: set[str] = set()
    for item in commercial_list:
        if not isinstance(item, dict):
            continue
        name = string_or_placeholder(item.get("name"), "")
        if not name or name in seen_names:
            continue
        seen_names.add(name)
        start_time = string_or_placeholder(item.get("businessStartTime"), "未知")
        end_time = string_or_placeholder(item.get("businessEndTime"), "未知")
        commercial_lines.append(f"{name}（{start_time}-{end_time}）")
    return commercial_lines


def build_service_remark_lines(service: dict[str, object]) -> list[str]:
    """为服务区渲染补充提醒行。"""

    remark_lines: list[str] = []
    status_tag = string_or_placeholder(service.get("statusTag"), "")
    if status_tag and status_tag != "正常":
        remark_lines.append(f"服务区状态：{status_tag}")
    charge_items = _coerce_charge_items(service)
    if not charge_items:
        remark_lines.append("未返回充电统计信息。")
    return remark_lines


def build_tag_line(tags: object) -> str | None:
    """将标签列表渲染为单行可读文本。"""

    if not isinstance(tags, list):
        return None
    normalized_tags = deduplicate_strings(tags)
    if not normalized_tags:
        return None
    return "、".join(normalized_tags)


def format_service_direction(service: dict[str, object]) -> str:
    """将服务区方向字段规范化为展示字符串。"""

    direction_name = string_or_placeholder(service.get("directionName"), "")
    direction = string_or_placeholder(service.get("direction"), "")
    if direction_name and direction and direction_name != direction:
        return f"{direction_name} / {direction}"
    return direction_name or direction or "未知"


def extract_tags(first_result: dict[str, object]) -> list[str]:
    """从第一个结果提取规范化标签字符串。"""

    tags = first_result.get("tags", [])
    if not isinstance(tags, list):
        return []
    return deduplicate_strings(tags)


def deduplicate_strings(values: Iterable[object]) -> list[str]:
    """去重一个序列，保持顺序。"""

    seen: set[str] = set()
    ordered_values: list[str] = []
    for raw_value in values:
        value = str(raw_value).strip()
        if not value or value in seen:
            continue
        seen.add(value)
        ordered_values.append(value)
    return ordered_values


def _coerce_charge_items(service: dict[str, object]) -> list[dict[str, object]]:
    """从服务区数据中提取充电列表。"""
    charge_list = service.get("chargeList", [])
    if not isinstance(charge_list, list):
        return []
    return [item for item in charge_list if isinstance(item, dict)]
