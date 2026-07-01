"""构建路况节点结构化结果的纯函数模块。"""

from __future__ import annotations

from app.agent.event_filter import should_filter_live_event
from app.agent.traffic_context_formatter import (
    build_location_description,
    deduplicate_strings,
    resolve_control_event_label,
    resolve_direction_label,
    resolve_service_status_label,
    resolve_station_status_label,
)


def build_normalized_result(
    *,
    query_arguments: dict[str, object],
    response_payload: list[dict[str, object]],
    per_road_results: list[dict[str, object]],
) -> dict[str, object]:
    """提取路况查询结果中的完整业务字段。"""

    first_road = response_payload[0] if response_payload else {}
    matched_road_names = deduplicate_strings(
        str(item.get("roadName") or "").strip() for item in response_payload
    )
    congestion_items = extract_congestion_items(response_payload)
    traffic_control_items = extract_traffic_control_items(response_payload)
    service_area_items = extract_service_area_items(response_payload)
    exit_items = extract_exit_items(response_payload)
    event_items = build_event_items(
        congestion_items=congestion_items,
        traffic_control_items=traffic_control_items,
        service_area_items=service_area_items,
        exit_items=exit_items,
    )
    queried_roads = query_arguments.get("queried_roads")
    road_summaries = build_road_summaries(per_road_results)
    route_summaries = build_route_summaries(
        query_arguments=query_arguments,
        per_road_results=per_road_results,
    )
    return {
        "road": query_arguments.get("road"),
        "road_name": query_arguments.get("road_name") or first_road.get("roadName"),
        "road_code": query_arguments.get("road_code"),
        "origin": query_arguments.get("origin"),
        "destination": query_arguments.get("destination"),
        "target": query_arguments.get("target"),
        "direction": query_arguments.get("direction"),
        "toll_station": query_arguments.get("toll_station"),
        "queried_roads": queried_roads if isinstance(queried_roads, list) else [],
        "requested_road_count": len(queried_roads) if isinstance(queried_roads, list) else 0,
        "matched_road_names": matched_road_names,
        "matched_road_count": len(matched_road_names),
        "result_count": len(response_payload),
        "has_congestion": bool(congestion_items),
        "congestion_count": len(congestion_items),
        "congestion_items": congestion_items,
        "has_control": bool(traffic_control_items),
        "traffic_control_count": len(traffic_control_items),
        "traffic_control_items": traffic_control_items,
        "service_area_count": len(service_area_items),
        "service_area_items": service_area_items,
        "exit_count": len(exit_items),
        "exit_items": exit_items,
        "event_count": len(event_items),
        "event_items": event_items,
        "road_summaries": road_summaries,
        "route_summaries": route_summaries,
        "route_count": len(route_summaries),
    }


def build_road_summaries(per_road_results: list[dict[str, object]]) -> list[dict[str, object]]:
    """按查询道路构建结构化路况摘要。"""

    road_summaries: list[dict[str, object]] = []
    for road_result in per_road_results:
        query_road = str(road_result.get("query_road") or "").strip()
        api_result = road_result.get("api_result")
        payload = (
            [item for item in api_result if isinstance(item, dict)]
            if isinstance(api_result, list)
            else []
        )
        matched_road_names = deduplicate_strings(
            str(item.get("roadName") or "").strip() for item in payload
        )
        congestion_items = extract_congestion_items(payload)
        traffic_control_items = extract_traffic_control_items(payload)
        service_area_items = extract_service_area_items(payload)
        exit_items = extract_exit_items(payload)
        event_items = build_event_items(
            congestion_items=congestion_items,
            traffic_control_items=traffic_control_items,
            service_area_items=service_area_items,
            exit_items=exit_items,
        )
        road_summaries.append(
            {
                "query_road": query_road,
                "matched_road_names": matched_road_names,
                "matched_road_count": len(matched_road_names),
                "result_count": len(payload),
                "congestion_count": len(congestion_items),
                "traffic_control_count": len(traffic_control_items),
                "service_area_count": len(service_area_items),
                "exit_count": len(exit_items),
                "event_count": len(event_items),
                "congestion_items": congestion_items,
                "traffic_control_items": traffic_control_items,
                "service_area_items": service_area_items,
                "exit_items": exit_items,
                "event_items": event_items,
            }
        )
    return road_summaries


def build_route_summaries(
    *,
    query_arguments: dict[str, object],
    per_road_results: list[dict[str, object]],
) -> list[dict[str, object]]:
    """按路径聚合道路级路况摘要。"""

    raw_route_summaries = query_arguments.get("route_summaries")
    if not isinstance(raw_route_summaries, list):
        return []

    road_result_map = {
        str(road_result.get("query_road") or "").strip(): road_result
        for road_result in per_road_results
    }
    route_summaries: list[dict[str, object]] = []
    for route_summary in raw_route_summaries:
        if not isinstance(route_summary, dict):
            continue

        road_details: list[dict[str, object]] = []
        route_congestion_items: list[dict[str, object]] = []
        route_control_items: list[dict[str, object]] = []
        route_service_area_items: list[dict[str, object]] = []
        route_exit_items: list[dict[str, object]] = []

        for road_name in route_summary.get("road_names", []):
            normalized_road_name = str(road_name).strip()
            if not normalized_road_name:
                continue
            road_result = road_result_map.get(normalized_road_name, {})
            api_result = road_result.get("api_result")
            payload = (
                [item for item in api_result if isinstance(item, dict)]
                if isinstance(api_result, list)
                else []
            )
            congestion_items = extract_congestion_items(payload)
            traffic_control_items = extract_traffic_control_items(payload)
            service_area_items = extract_service_area_items(payload)
            exit_items = extract_exit_items(payload)
            road_event_items = build_event_items(
                congestion_items=congestion_items,
                traffic_control_items=traffic_control_items,
                service_area_items=service_area_items,
                exit_items=exit_items,
            )
            matched_road_names = deduplicate_strings(
                str(item.get("roadName") or "").strip() for item in payload
            )
            road_details.append(
                {
                    "road_name": normalized_road_name,
                    "matched_road_names": matched_road_names,
                    "result_count": len(payload),
                    "congestion_count": len(congestion_items),
                    "traffic_control_count": len(traffic_control_items),
                    "service_area_count": len(service_area_items),
                    "exit_count": len(exit_items),
                    "congestion_items": congestion_items,
                    "traffic_control_items": traffic_control_items,
                    "service_area_items": service_area_items,
                    "exit_items": exit_items,
                    "event_count": len(road_event_items),
                    "event_items": road_event_items,
                }
            )
            route_congestion_items.extend(congestion_items)
            route_control_items.extend(traffic_control_items)
            route_service_area_items.extend(service_area_items)
            route_exit_items.extend(exit_items)

        route_event_items = build_event_items(
            congestion_items=route_congestion_items,
            traffic_control_items=route_control_items,
            service_area_items=route_service_area_items,
            exit_items=route_exit_items,
        )

        route_summaries.append(
            {
                "route_index": route_summary.get("route_index"),
                "distance": route_summary.get("distance"),
                "duration": route_summary.get("duration"),
                "toll": route_summary.get("toll"),
                "section_count": route_summary.get("section_count"),
                "road_names": list(route_summary.get("road_names", [])),
                "road_details": road_details,
                "has_congestion": bool(route_congestion_items),
                "has_control": bool(route_control_items),
                "congestion_count": len(route_congestion_items),
                "traffic_control_count": len(route_control_items),
                "service_area_count": len(route_service_area_items),
                "exit_count": len(route_exit_items),
                "congestion_items": route_congestion_items,
                "traffic_control_items": route_control_items,
                "service_area_items": route_service_area_items,
                "exit_items": route_exit_items,
                "event_count": len(route_event_items),
                "event_items": route_event_items,
            }
        )
    return route_summaries


def build_event_items(
    *,
    congestion_items: list[dict[str, object]],
    traffic_control_items: list[dict[str, object]],
    service_area_items: list[dict[str, object]],
    exit_items: list[dict[str, object]],
) -> list[dict[str, object]]:
    """统一构建道路事件列表。"""

    event_items: list[dict[str, object]] = []
    for item in congestion_items:
        direction_label = resolve_direction_label(item.get("direction_type"))
        event_items.append(
            {
                "event_category": "congestion",
                "event_label": "拥堵",
                "road_name": item.get("road_name"),
                "road_code": item.get("road_code"),
                "title": item.get("description") or item.get("status") or "拥堵事件",
                "description": item.get("description"),
                "status": item.get("status"),
                "direction_type": item.get("direction_type"),
                "direction_label": direction_label,
                "location_description": item.get("location_description"),
                "start_time": item.get("start_time"),
                "end_time": item.get("end_time"),
                "control_measures": item.get("control_measures"),
                "event_type": item.get("event_type"),
                "sub_event_type": item.get("sub_event_type"),
            }
        )
    for item in traffic_control_items:
        event_label = resolve_control_event_label(item.get("event_type"))
        event_items.append(
            {
                "event_category": "traffic_control",
                "event_label": event_label,
                "road_name": item.get("road_name"),
                "road_code": item.get("road_code"),
                "title": item.get("description") or item.get("control_name") or event_label,
                "description": item.get("description"),
                "control_name": item.get("control_name"),
                "control_type": item.get("control_type"),
                "direction_type": item.get("direction_type"),
                "direction_label": resolve_direction_label(item.get("direction_type")),
                "location_description": item.get("location_description"),
                "start_time": item.get("start_time"),
                "end_time": item.get("end_time"),
                "control_measures": item.get("control_measures"),
                "event_type": item.get("event_type"),
                "sub_event_type": item.get("sub_event_type"),
            }
        )
    for item in service_area_items:
        event_items.append(
            {
                "event_category": "service_area",
                "event_label": "服务区",
                "road_name": item.get("road_name"),
                "road_code": item.get("road_code"),
                "title": item.get("service_name") or "服务区信息",
                "description": item.get("description"),
                "direction_type": item.get("direction_type"),
                "status_tag": item.get("status_tag"),
                "direction_label": resolve_direction_label(item.get("direction_type")),
                "status_label": resolve_service_status_label(item.get("status_tag")),
            }
        )
    for item in exit_items:
        event_items.append(
            {
                "event_category": "toll_station",
                "event_label": "收费站",
                "road_name": item.get("road_name"),
                "road_code": item.get("road_code"),
                "title": item.get("toll_name") or item.get("exit_name") or "收费站信息",
                "description": item.get("description"),
                "entrance_status": item.get("entrance_status"),
                "entrance_status_label": item.get("entrance_status_label"),
                "export_status": item.get("export_status"),
                "export_status_label": item.get("export_status_label"),
            }
        )
    return event_items


def extract_congestion_items(response_payload: list[dict[str, object]]) -> list[dict[str, object]]:
    """提取拥堵事件。"""

    congestion_items: list[dict[str, object]] = []
    for road in response_payload:
        road_name = str(road.get("roadName") or "").strip()
        road_code = str(road.get("roadGbCode") or "").strip() or None
        congestion_list = road.get("congestionInfoList", [])
        if not isinstance(congestion_list, list):
            continue
        for item in congestion_list:
            if not isinstance(item, dict) or should_filter_live_event(item):
                continue
            begin_milestone = item.get("beginMilestoneStr") or item.get("beginMilestone")
            end_milestone = item.get("endMilestoneStr") or item.get("endMilestone")
            congestion_items.append(
                {
                    "road_name": road_name,
                    "road_code": road_code,
                    "congestion_id": item.get("id"),
                    "description": (
                        item.get("description") or item.get("content") or item.get("des")
                    ),
                    "status": item.get("status"),
                    "start_time": item.get("startTime") or item.get("beginTime"),
                    "end_time": item.get("endTime") or item.get("expectedEndTime"),
                    "begin_milestone": begin_milestone,
                    "end_milestone": end_milestone,
                    "direction_type": item.get("directionType"),
                    "direction_label": resolve_direction_label(item.get("directionType")),
                    "event_type": item.get("eventType"),
                    "sub_event_type": item.get("subEventType"),
                    "control_measures": item.get("controlMeasures"),
                    "road_amble_mile": item.get("roadAmbleMile"),
                    "road_id": item.get("roadId"),
                    "location_description": build_location_description(
                        begin_milestone=begin_milestone,
                        end_milestone=end_milestone,
                        direction_type=item.get("directionType"),
                    ),
                }
            )
    return congestion_items


def extract_traffic_control_items(
    response_payload: list[dict[str, object]],
) -> list[dict[str, object]]:
    """提取交通管制事件。"""

    traffic_control_items: list[dict[str, object]] = []
    for road in response_payload:
        road_name = str(road.get("roadName") or "").strip()
        road_code = str(road.get("roadGbCode") or "").strip() or None
        control_list = road.get("trafficControlList", [])
        if not isinstance(control_list, list):
            continue
        for item in control_list:
            if not isinstance(item, dict) or should_filter_live_event(item):
                continue
            begin_milestone = item.get("beginMilestoneStr") or item.get("beginMilestone")
            end_milestone = item.get("endMilestoneStr") or item.get("endMilestone")
            traffic_control_items.append(
                {
                    "road_name": road_name,
                    "road_code": road_code,
                    "control_id": item.get("id"),
                    "control_name": item.get("name") or item.get("controlName"),
                    "control_type": item.get("type") or item.get("controlType"),
                    "description": (
                        item.get("description") or item.get("content") or item.get("des")
                    ),
                    "start_time": item.get("startTime") or item.get("beginTime"),
                    "end_time": item.get("endTime") or item.get("expectedEndTime"),
                    "begin_milestone": begin_milestone,
                    "end_milestone": end_milestone,
                    "direction_type": item.get("directionType"),
                    "direction_label": resolve_direction_label(item.get("directionType")),
                    "event_type": item.get("eventType"),
                    "sub_event_type": item.get("subEventType"),
                    "control_measures": item.get("controlMeasures"),
                    "road_amble_mile": item.get("roadAmbleMile"),
                    "road_id": item.get("roadId"),
                    "location_description": build_location_description(
                        begin_milestone=begin_milestone,
                        end_milestone=end_milestone,
                        direction_type=item.get("directionType"),
                    ),
                }
            )
    return traffic_control_items


def extract_service_area_items(
    response_payload: list[dict[str, object]],
) -> list[dict[str, object]]:
    """提取服务区状态。"""

    service_area_items: list[dict[str, object]] = []
    for road in response_payload:
        road_name = str(road.get("roadName") or "").strip()
        road_code = str(road.get("roadGbCode") or "").strip() or None
        service_area_list = road.get("serviceAreaList", [])
        if not isinstance(service_area_list, list):
            continue
        for item in service_area_list:
            if not isinstance(item, dict):
                continue
            service_area_items.append(
                {
                    "road_name": road_name,
                    "road_code": road_code,
                    "service_name": item.get("serviceName"),
                    "service_id": item.get("serviceId"),
                    "direction_type": item.get("directionType"),
                    "direction_label": resolve_direction_label(item.get("directionType")),
                    "status_tag": item.get("statusTag"),
                    "status_label": resolve_service_status_label(item.get("statusTag")),
                    "description": item.get("description") or item.get("content"),
                }
            )
    return service_area_items


def extract_exit_items(response_payload: list[dict[str, object]]) -> list[dict[str, object]]:
    """提取收费站状态。"""

    exit_items: list[dict[str, object]] = []
    for road in response_payload:
        road_name = str(road.get("roadName") or "").strip()
        road_code = str(road.get("roadGbCode") or "").strip() or None
        exit_info_list = road.get("exitInfoList", [])
        if not isinstance(exit_info_list, list):
            continue
        for item in exit_info_list:
            if not isinstance(item, dict):
                continue
            exit_items.append(
                {
                    "road_name": road_name,
                    "road_code": road_code,
                    "toll_name": item.get("tollName"),
                    "toll_id": item.get("tollId"),
                    "exit_name": item.get("exitName"),
                    "entrance_status": item.get("entranceStatus"),
                    "entrance_status_label": resolve_station_status_label(
                        item.get("entranceStatus")
                    ),
                    "export_status": item.get("exportStatus"),
                    "export_status_label": resolve_station_status_label(item.get("exportStatus")),
                    "description": item.get("description") or item.get("content"),
                }
            )
    return exit_items
