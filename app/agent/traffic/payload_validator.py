"""路况 API 响应提取函数 —— 从原始响应中提取拥堵、管制、服务区、收费站等各类事件。"""

from __future__ import annotations

from app.agent.catalog.event_filter import should_filter_live_event
from app.agent.traffic.context_formatter import (
    build_location_description,
    resolve_direction_label,
    resolve_service_status_label,
    resolve_station_status_label,
)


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
