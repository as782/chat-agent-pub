"""路线文本格式化。

负责将路线结构化数据渲染为紧凑的人类可读文本块。
"""

from __future__ import annotations

from app.agent.catalog.event_filter import should_filter_live_event
from app.agent.core.state import ResolvedArguments
from app.agent.direction.filter import filter_section_events_for_travel_direction
from app.agent.prompts.common import ROUTE_CONTEXT_PROMPT_PREFIX
from app.agent.route.context_formatter import (
    deduplicate_strings,
    format_distance_km,
    format_duration_hm,
    format_milestone,
    format_toll,
    normalize_route_direction,
    string_or_placeholder,
)
from app.agent.route.result_builder import (
    extract_congestion_items,
    extract_exit_items,
    extract_road_names,
    extract_sections,
)


def extract_route_service_items(sections: list[dict[str, object]]) -> list[dict[str, str]]:
    service_items: list[dict[str, str]] = []
    for section in sections:
        raw_service_areas = section.get("serviceAreas", [])
        if not isinstance(raw_service_areas, list):
            continue
        for service_area in raw_service_areas:
            if not isinstance(service_area, dict):
                continue
            service_name = str(service_area.get("serviceName") or "").strip()
            if not service_name:
                continue
            service_items.append(
                {
                    "service_name": service_name,
                    "direction": normalize_route_direction(
                        service_area.get("directionType"),
                        service_area.get("directionName"),
                    ),
                }
            )
    return service_items


def extract_route_control_items(sections: list[dict[str, object]]) -> list[dict[str, str]]:
    control_items: list[dict[str, str]] = []
    for section in sections:
        raw_controls = section.get("trafficControls", [])
        if not isinstance(raw_controls, list):
            continue
        for control in raw_controls:
            if not isinstance(control, dict) or should_filter_live_event(control):
                continue
            control_items.append(
                {
                    "begin_milestone": string_or_placeholder(
                        control.get("beginMilestoneStr") or control.get("beginMilestone"),
                        "未知",
                    ),
                    "end_milestone": string_or_placeholder(
                        control.get("endMilestoneStr") or control.get("endMilestone"),
                        "未知",
                    ),
                    "direction": normalize_route_direction(
                        control.get("directionType"),
                        control.get("directionName"),
                    ),
                    "description": string_or_placeholder(
                        control.get("des") or control.get("description"),
                        "暂无描述",
                    ),
                    "begin_time": string_or_placeholder(control.get("beginTime"), "未知"),
                    "expected_end_time": string_or_placeholder(
                        control.get("expectedEndTime") or control.get("endTime"),
                        "未知",
                    ),
                    "control_measures": string_or_placeholder(
                        control.get("controlMeasures"),
                        "暂无",
                    ),
                }
            )
    return control_items


def build_compact_route_block(
    *,
    route: dict[str, object],
    route_index: int,
    origin: object,
    destination: object,
) -> str:
    tags = deduplicate_strings(route.get("tags", []))
    tag_text = "、".join(tags) if tags else "未标注"
    distance_km = format_distance_km(route.get("distance"))
    duration_hm = format_duration_hm(route.get("duration"))
    toll_text = format_toll(route.get("toll"))

    sections = extract_sections(route)
    directional_sections = [
        filter_section_events_for_travel_direction(
            section=section,
            origin=origin,
            destination=destination,
        )
        for section in sections
    ]
    road_names = extract_road_names(sections)
    service_items = extract_route_service_items(sections)
    control_items = extract_route_control_items(directional_sections)
    exit_items = extract_exit_items(sections)
    congestion_items = extract_congestion_items(directional_sections)

    lines = [
        (
            f"方案 {route_index} [{tag_text}]：路线共{distance_km}km | "
            f"预计耗时{duration_hm} | 费用过路费{toll_text}元"
        ),
        "途经路段：" + (" → ".join(road_names) if road_names else "暂无"),
        "途经服务区：",
    ]

    if service_items:
        lines.append(
            "、".join(f"{item['service_name']}（{item['direction']}）" for item in service_items)
            + "、"
        )
    else:
        lines.append("暂无")

    lines.append("沿途交通管制：")
    if control_items:
        for item in control_items:
            lines.append(
                "  - "
                f"K{format_milestone(item['begin_milestone'])}"
                f"-K{format_milestone(item['end_milestone'])}"
                f"（{item['direction']}）：{item['description']} | "
                f"{item['begin_time']}-{item['expected_end_time']} | "
                f"管制措施：{item['control_measures']}"
            )
    else:
        lines.append("  - 暂无")

    lines.append("沿途收费站/出口：")
    if exit_items:
        for item in exit_items:
            lines.append(
                "  - "
                f"{item['toll_name'] or '未知收费站'}"
                f"（入口{item['entrance_status_label'] or '未知'} / "
                f"出口{item['export_status_label'] or '未知'}）"
            )
    else:
        lines.append("  - 暂无")

    lines.append("沿途拥堵信息：")
    if congestion_items:
        for item in congestion_items:
            lines.append(
                "  - "
                f"K{format_milestone(item['begin_milestone'])}"
                f"-K{format_milestone(item['end_milestone'])}"
                f"（{item['direction_label']}）：{item['description'] or '暂无描述'} | "
                f"开始时间：{string_or_placeholder(item['begin_time'], '未知')} | "
                f"管制措施：{string_or_placeholder(item['control_measures'], '暂无')}"
            )
    else:
        lines.append("  - 暂无")

    return "\n".join(lines)


def build_compact_route_context(
    *,
    resolved_arguments: ResolvedArguments,
    response_payload: dict[str, object],
) -> str:
    routes = response_payload.get("routes", [])
    normalized_routes = (
        [route for route in routes if isinstance(route, dict)] if isinstance(routes, list) else []
    )
    if not normalized_routes:
        return ""

    route_count = response_payload.get("routesCount")
    if route_count is None:
        route_count = len(normalized_routes)

    origin_text = string_or_placeholder(
        resolved_arguments.arguments.get("origin"),
        "未知",
    )
    destination_text = string_or_placeholder(
        resolved_arguments.arguments.get("destination"),
        "未知",
    )

    lines = [
        ROUTE_CONTEXT_PROMPT_PREFIX.rstrip(),
        (
            "查询参数："
            f"起点：{origin_text}，"
            f"终点：{destination_text}，"
            f"共查询路线方案（共 {route_count} 条）："
        ),
    ]

    for route_index, route in enumerate(normalized_routes, start=1):
        lines.append(
            build_compact_route_block(
                route=route,
                route_index=route_index,
                origin=resolved_arguments.arguments.get("origin"),
                destination=resolved_arguments.arguments.get("destination"),
            )
        )

    return "\n".join(lines)
