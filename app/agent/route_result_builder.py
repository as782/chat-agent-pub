"""路线节点结构化结果与紧凑上下文构建。"""

from __future__ import annotations

from app.agent.direction_filter import filter_section_events_for_travel_direction
from app.agent.event_filter import should_filter_live_event
from app.agent.prompts import ROUTE_CONTEXT_PROMPT_PREFIX
from app.agent.route_context_formatter import (
    deduplicate_strings,
    format_distance_km,
    format_duration_hm,
    format_milestone,
    format_toll,
    normalize_route_direction,
    resolve_station_status_label,
    string_or_placeholder,
)
from app.agent.state import ResolvedArguments


def build_normalized_result(
    *,
    resolved_arguments: ResolvedArguments,
    response_payload: dict[str, object],
) -> dict[str, object]:
    """提取路线查询结果中的完整业务字段。"""

    routes = response_payload.get("routes", [])
    normalized_routes = (
        [route for route in routes if isinstance(route, dict)]
        if isinstance(routes, list)
        else []
    )
    first_route = normalized_routes[0] if normalized_routes else {}
    route_summaries = build_route_summaries(
        normalized_routes,
        origin=resolved_arguments.arguments.get("origin"),
        destination=resolved_arguments.arguments.get("destination"),
    )
    traffic_controls = [
        item
        for route_summary in route_summaries
        for item in route_summary.get("traffic_controls", [])
        if isinstance(item, dict)
    ]
    service_areas = [
        item
        for route_summary in route_summaries
        for item in route_summary.get("service_areas", [])
        if isinstance(item, dict)
    ]
    exit_items = [
        item
        for route_summary in route_summaries
        for item in route_summary.get("exit_items", [])
        if isinstance(item, dict)
    ]
    congestion_items = [
        item
        for route_summary in route_summaries
        for item in route_summary.get("congestion_items", [])
        if isinstance(item, dict)
    ]
    road_names = deduplicate_strings(
        road_name
        for route_summary in route_summaries
        for road_name in route_summary.get("road_names", [])
    )
    service_area_names = [
        item["service_name"] for item in service_areas if item.get("service_name")
    ]
    return {
        "origin": resolved_arguments.arguments.get("origin"),
        "destination": resolved_arguments.arguments.get("destination"),
        "travel_mode": resolved_arguments.arguments.get("travel_mode"),
        "routes_count": response_payload.get("routesCount")
        if response_payload.get("routesCount") is not None
        else len(normalized_routes),
        "first_route_distance": first_route.get("distance"),
        "first_route_duration": first_route.get("duration"),
        "first_route_toll": first_route.get("toll"),
        "road_names": road_names,
        "route_summaries": route_summaries,
        "service_area_names": deduplicate_strings(service_area_names),
        "traffic_controls": traffic_controls,
        "service_areas": service_areas,
        "exit_items": exit_items,
        "congestion_items": congestion_items,
        "traffic_control_count": len(traffic_controls),
        "service_area_count": len(service_areas),
        "exit_count": len(exit_items),
        "congestion_count": len(congestion_items),
    }


def build_route_summaries(
    routes: list[dict[str, object]],
    *,
    origin: object,
    destination: object,
) -> list[dict[str, object]]:
    route_summaries: list[dict[str, object]] = []
    for route_index, route in enumerate(routes, start=1):
        sections = extract_sections(route)
        directional_sections = [
            filter_section_events_for_travel_direction(
                section=section,
                origin=origin,
                destination=destination,
            )
            for section in sections
        ]
        traffic_controls = extract_traffic_controls(directional_sections)
        service_areas = extract_service_areas(sections)
        exit_items = extract_exit_items(sections)
        congestion_items = extract_congestion_items(directional_sections)
        road_names = extract_road_names(sections)
        route_summaries.append(
            {
                "route_index": route_index,
                "distance": route.get("distance"),
                "duration": route.get("duration"),
                "toll": route.get("toll"),
                "section_count": len(sections),
                "road_names": road_names,
                "traffic_controls": traffic_controls,
                "service_areas": service_areas,
                "exit_items": exit_items,
                "congestion_items": congestion_items,
                "traffic_control_count": len(traffic_controls),
                "service_area_count": len(service_areas),
                "exit_count": len(exit_items),
                "congestion_count": len(congestion_items),
            }
        )
    return route_summaries


def extract_sections(route: dict[str, object]) -> list[dict[str, object]]:
    sections = route.get("sections", [])
    if not isinstance(sections, list):
        return []
    return [section for section in sections if isinstance(section, dict)]


def extract_road_names(sections: list[dict[str, object]]) -> list[str]:
    return deduplicate_strings(str(section.get("roadName") or "").strip() for section in sections)


def extract_traffic_controls(sections: list[dict[str, object]]) -> list[dict[str, object]]:
    traffic_controls: list[dict[str, object]] = []
    for section in sections:
        road_name = str(section.get("roadName") or "").strip()
        raw_controls = section.get("trafficControls", [])
        if not isinstance(raw_controls, list):
            continue
        for control in raw_controls:
            if not isinstance(control, dict) or should_filter_live_event(control):
                continue
            traffic_controls.append(
                {
                    "road_name": road_name,
                    "control_id": control.get("id"),
                    "control_name": control.get("name") or control.get("controlName"),
                    "control_type": control.get("eventType") or control.get("type"),
                    "start_time": control.get("beginTime") or control.get("startTime"),
                    "end_time": control.get("expectEndTime") or control.get("endTime"),
                    "description": control.get("des") or control.get("description"),
                    "direction_type": control.get("directionType"),
                    "direction_label": normalize_route_direction(
                        control.get("directionType"),
                        control.get("directionName"),
                    ),
                }
            )
    return traffic_controls


def extract_service_areas(sections: list[dict[str, object]]) -> list[dict[str, object]]:
    service_areas: list[dict[str, object]] = []
    for section in sections:
        road_name = str(section.get("roadName") or "").strip()
        raw_service_areas = section.get("serviceAreas", [])
        if not isinstance(raw_service_areas, list):
            continue
        for service_area in raw_service_areas:
            if not isinstance(service_area, dict):
                continue
            service_areas.append(
                {
                    "road_name": road_name,
                    "service_name": str(service_area.get("serviceName") or "").strip(),
                    "service_id": service_area.get("id"),
                    "direction": service_area.get("direction"),
                    "distance": service_area.get("distance"),
                    "status_tag": service_area.get("statusTag"),
                }
            )
    return service_areas


def extract_exit_items(sections: list[dict[str, object]]) -> list[dict[str, object]]:
    exit_items: list[dict[str, object]] = []
    for section in sections:
        road_name = str(section.get("roadName") or "").strip()
        raw_exit_infos = section.get("exitInfos", [])
        if not isinstance(raw_exit_infos, list):
            continue
        for exit_info in raw_exit_infos:
            if not isinstance(exit_info, dict):
                continue
            exit_items.append(
                {
                    "road_name": road_name,
                    "toll_name": str(exit_info.get("tollName") or "").strip(),
                    "toll_id": exit_info.get("tollId"),
                    "entrance_status": exit_info.get("entranceStatus"),
                    "entrance_status_label": resolve_station_status_label(
                        exit_info.get("entranceStatus")
                    ),
                    "export_status": exit_info.get("exportStatus"),
                    "export_status_label": resolve_station_status_label(
                        exit_info.get("exportStatus")
                    ),
                }
            )
    return exit_items


def extract_congestion_items(sections: list[dict[str, object]]) -> list[dict[str, object]]:
    congestion_items: list[dict[str, object]] = []
    for section in sections:
        road_name = str(section.get("roadName") or "").strip()
        raw_congestions = section.get("trafficCongestions", [])
        if not isinstance(raw_congestions, list):
            continue
        for congestion in raw_congestions:
            if not isinstance(congestion, dict) or should_filter_live_event(congestion):
                continue
            begin_milestone = (
                congestion.get("beginMilestoneStr") or congestion.get("beginMilestone")
            )
            end_milestone = congestion.get("endMilestoneStr") or congestion.get("endMilestone")
            congestion_items.append(
                {
                    "road_name": road_name,
                    "congestion_id": congestion.get("id"),
                    "description": str(
                        congestion.get("des") or congestion.get("description") or ""
                    ).strip(),
                    "begin_time": congestion.get("beginTime"),
                    "control_measures": congestion.get("controlMeasures"),
                    "direction_type": congestion.get("directionType"),
                    "direction_label": normalize_route_direction(
                        congestion.get("directionType"),
                        congestion.get("directionName"),
                    ),
                    "begin_milestone": begin_milestone,
                    "end_milestone": end_milestone,
                    "event_type": congestion.get("eventType"),
                    "sub_event_type": congestion.get("subEventType"),
                    "road_amble_mile": congestion.get("roadAmbleMile"),
                    "road_id": congestion.get("roadId"),
                }
            )
    return congestion_items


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
        [route for route in routes if isinstance(route, dict)]
        if isinstance(routes, list)
        else []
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


def build_success_summary(response_payload: dict[str, object]) -> str:
    """生成路线查询成功摘要。"""

    routes = response_payload.get("routes", [])
    route_count = response_payload.get("routesCount")
    if route_count is None and isinstance(routes, list):
        route_count = len(routes)
    return f"路线查询成功，命中 {route_count or 0} 条路线方案。"
