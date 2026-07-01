"""Service area context rendering and normalized result building."""

from __future__ import annotations

from collections.abc import Iterable

from app.agent.prompts import SERVICE_CONTEXT_PROMPT_PREFIX


def build_service_normalized_result(
    *,
    query_arguments: dict[str, object],
    response_payload: list[dict[str, object]],
) -> dict[str, object]:
    """Extract the useful service fields from the API payload."""

    first_result = response_payload[0] if response_payload else {}
    charge_items = extract_charge_items(first_result)
    commercial_items = extract_commercial_items(first_result)
    tags = extract_tags(first_result)
    return {
        "keyword": query_arguments.get("keyword"),
        "result_count": len(response_payload),
        "service_name": first_result.get("serviceName"),
        "road_name": first_result.get("roadName"),
        "direction": first_result.get("direction") or first_result.get("directionType"),
        "direction_name": first_result.get("directionName"),
        "milestone": first_result.get("milestone"),
        "status_tag": first_result.get("statusTag"),
        "has_charging": bool(charge_items),
        "charge_summary_count": len(charge_items),
        "charge_brand_count": len(charge_items),
        "charge_items": charge_items,
        "commercial_count": len(commercial_items),
        "commercial_items": commercial_items,
        "tag_count": len(tags),
        "tags": tags,
    }


def build_service_context(*, response_payload: list[dict[str, object]]) -> str:
    """Build a compact text context instead of dumping raw JSON."""

    service_blocks = build_service_context_blocks(response_payload)
    if not service_blocks:
        return "\n".join(
            [
                SERVICE_CONTEXT_PROMPT_PREFIX.rstrip(),
                "暂无可用服务区信息。",
            ]
        )

    return "\n\n".join([SERVICE_CONTEXT_PROMPT_PREFIX.rstrip(), *service_blocks])


def build_service_scope_miss_context(*, service_name: str) -> str:
    """Build the fallback context when catalog matching fails."""

    return "\n".join(
        [
            SERVICE_CONTEXT_PROMPT_PREFIX.rstrip(),
            f"目录匹配结果：未查询到与“{service_name}”语义一致的集团服务区。",
            "请直接回答：查询不到相关服务区，可能该服务区不在集团管辖范围内。",
            "不要推荐附近服务区，不要做地理位置上的替代推断。",
        ]
    )


def build_service_context_blocks(response_payload: list[dict[str, object]]) -> list[str]:
    """Render the full service area payload into readable context blocks."""

    service_items = [item for item in response_payload if isinstance(item, dict)]
    if not service_items:
        return []

    blocks = [f"服务区摘要：共 {len(service_items)} 条"]
    for index, service in enumerate(service_items, start=1):
        blocks.append(build_service_block(service, index=index))

    return blocks


def build_service_block(service: dict[str, object], *, index: int) -> str:
    """Render a single service area record."""

    service_name = string_or_placeholder(service.get("serviceName"), "未知服务区")
    road_name = string_or_placeholder(service.get("roadName"), "未知高速")
    road_code = string_or_placeholder(service.get("roadGbCode"), "")
    road_display = road_name
    if road_code and road_code not in road_display:
        road_display = f"{road_display}（{road_code}）"

    direction_text = format_service_direction(service)
    milestone = string_or_placeholder(service.get("milestone"), "未知")
    status_tag = string_or_placeholder(service.get("statusTag"), "未知")
    charge_lines = build_charge_summary_lines(service)
    tag_line = build_tag_line(service.get("tags"))
    commercial_lines = build_commercial_summary_lines(service)
    remark_lines = build_service_remark_lines(service)

    lines = [
        f"服务区 {index}：",
        f"- 基本信息：{service_name}（{road_display}，{direction_text}，{milestone}，{status_tag}）",
    ]

    if charge_lines:
        lines.append("充电情况：")
        lines.extend(f"  - {line}" for line in charge_lines)

    if tag_line:
        lines.append(f"其他配套：{tag_line}")

    if commercial_lines:
        lines.append("商业配套：")
        lines.extend(f"  - {line}" for line in commercial_lines)

    if remark_lines:
        lines.append("补充提醒：")
        lines.extend(f"  - {line}" for line in remark_lines)

    return "\n".join(lines)


def extract_charge_items(first_result: dict[str, object]) -> list[dict[str, object]]:
    """Extract charging related items from the first service result."""

    charge_list = first_result.get("chargeList", [])
    if not isinstance(charge_list, list):
        return []

    charge_items: list[dict[str, object]] = []
    for index, item in enumerate(charge_list, start=1):
        if not isinstance(item, dict):
            continue
        charge_items.append(
            {
                "index": index,
                "brand": item.get("manufacturerName") or item.get("brand"),
                "pile_count": item.get("pileCount"),
                "power": item.get("power"),
                "status": item.get("status"),
                "total_charging_num": item.get("totalChargingNum"),
                "total_dc_charging_num": item.get("totalDCChargingNum"),
                "total_ac_charging_num": item.get("totalACChargingNum"),
                "total_free_charging_num": item.get("totalFreeChargingNum"),
                "total_free_dc_charging_num": item.get("totalFreeDCChargingNum"),
                "total_free_ac_charging_num": item.get("totalFreeACChargingNum"),
            }
        )
    return charge_items


def build_charge_summary_lines(service: dict[str, object]) -> list[str]:
    """Render charging summary lines for a service area."""

    charge_items = extract_charge_items(service)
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
                f"空闲快充：{total_free_dc_charging_num} 个，空闲慢充：{total_free_ac_charging_num} 个"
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
    """Extract commercial support items from the first service result."""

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
    """Render commercial support summary lines for a service area."""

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
    """Render additional reminder lines for a service area."""

    remark_lines: list[str] = []
    status_tag = string_or_placeholder(service.get("statusTag"), "")
    if status_tag and status_tag != "正常":
        remark_lines.append(f"服务区状态：{status_tag}")
    if not extract_charge_items(service):
        remark_lines.append("未返回充电统计信息。")
    return remark_lines


def build_tag_line(tags: object) -> str | None:
    """Render tag list as a single human-readable line."""

    if not isinstance(tags, list):
        return None
    normalized_tags = deduplicate_strings(tags)
    if not normalized_tags:
        return None
    return "、".join(normalized_tags)


def format_service_direction(service: dict[str, object]) -> str:
    """Normalize service direction fields into a display string."""

    direction_name = string_or_placeholder(service.get("directionName"), "")
    direction = string_or_placeholder(service.get("direction"), "")
    if direction_name and direction and direction_name != direction:
        return f"{direction_name} / {direction}"
    return direction_name or direction or "未知"


def extract_tags(first_result: dict[str, object]) -> list[str]:
    """Extract normalized tag strings from the first result."""

    tags = first_result.get("tags", [])
    if not isinstance(tags, list):
        return []
    return deduplicate_strings(tags)


def deduplicate_strings(values: Iterable[object]) -> list[str]:
    """Deduplicate a sequence while preserving order."""

    seen: set[str] = set()
    ordered_values: list[str] = []
    for raw_value in values:
        value = str(raw_value).strip()
        if not value or value in seen:
            continue
        seen.add(value)
        ordered_values.append(value)
    return ordered_values


def string_or_placeholder(value: object | None, placeholder: str) -> str:
    """Normalize optional value into a readable string."""

    if value is None:
        return placeholder
    text = str(value).strip()
    return text or placeholder
