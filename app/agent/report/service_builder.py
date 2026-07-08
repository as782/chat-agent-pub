"""服务区结果构建器 —— 规范化 API 响应、装配服务区 prompt 上下文。"""

from __future__ import annotations

from app.agent.prompts.common import SERVICE_CONTEXT_PROMPT_PREFIX
from app.agent.report.service_extractor import (
    build_charge_summary_lines,
    build_commercial_summary_lines,
    build_service_remark_lines,
    build_tag_line,
    extract_commercial_items,
    extract_tags,
    format_service_direction,
    string_or_placeholder,
)


def build_service_normalized_result(
    *,
    query_arguments: dict[str, object],
    response_payload: list[dict[str, object]],
) -> dict[str, object]:
    """从 API 响应中提取服务区关键字段。"""

    first_result = response_payload[0] if response_payload else {}
    charge_items = _extract_charge_items(first_result)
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
    """构建紧凑文本上下文，代替原始 JSON 注入 prompt。"""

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
    """目录匹配失败时的回退上下文。"""

    return "\n".join(
        [
            SERVICE_CONTEXT_PROMPT_PREFIX.rstrip(),
            f"目录匹配结果：未查询到与“{service_name}”语义一致的集团服务区。",
            "请直接回答：查询不到相关服务区，可能该服务区不在集团管辖范围内。",
            "不要推荐附近服务区，不要做地理位置上的替代推断。",
        ]
    )


def build_service_context_blocks(response_payload: list[dict[str, object]]) -> list[str]:
    """将完整服务区响应渲染为可读上下文块。"""

    service_items = [item for item in response_payload if isinstance(item, dict)]
    if not service_items:
        return []

    blocks = [f"服务区摘要：共 {len(service_items)} 条"]
    for index, service in enumerate(service_items, start=1):
        blocks.append(build_service_block(service, index=index))

    return blocks


def build_service_block(service: dict[str, object], *, index: int) -> str:
    """渲染单条服务区记录。"""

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
        (
            f"- 基本信息：{service_name}（{road_display}，{direction_text}，"
            f"{milestone}，{status_tag}）"
        ),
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


def _extract_charge_items(first_result: dict[str, object]) -> list[dict[str, object]]:
    """从第一个服务区结果提取充电相关项。"""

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
