"""路线节点结构化结果构建。

负责提取路线查询响应中的完整业务字段并构建标准化的结果字典。
"""

from __future__ import annotations

from app.agent.direction.filter import filter_section_events_for_travel_direction
from app.agent.event_filter import should_filter_live_event
from app.agent.route.context_formatter import (
    deduplicate_strings,
    normalize_route_direction,
    resolve_station_status_label,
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


def build_success_summary(response_payload: dict[str, object]) -> str:
    """生成路线查询成功摘要。"""
    routes = response_payload.get("routes", [])
    route_count = response_payload.get("routesCount")
    if route_count is None and isinstance(routes, list):
        route_count = len(routes)
    return f"路线查询成功，命中 {route_count or 0} 条路线方案。"
