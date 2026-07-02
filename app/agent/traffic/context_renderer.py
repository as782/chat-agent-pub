"""路况上下文紧凑渲染 —— 把路况查询结果整理成适合直接喂给模型的模板化文本。"""

from __future__ import annotations

from app.agent.prompts import TRAFFIC_CONTEXT_PROMPT_PREFIX
from app.agent.traffic.context_formatter import (
    deduplicate_strings,
    format_direction,
    format_milestone,
    format_number,
    format_time_range,
    is_abnormal_station_status,
    is_busy_service_area,
    normalize_station_name,
    string_or_placeholder,
)
from app.agent.traffic.payload_validator import (
    extract_congestion_items,
    extract_exit_items,
    extract_service_area_items,
    extract_traffic_control_items,
)


def build_compact_traffic_context(
    *,
    query_arguments: dict[str, object],
    response_payload: list[dict[str, object]],
    per_road_results: list[dict[str, object]],
) -> str:
    """把路况查询结果整理成适合直接喂给模型的模板化文本。"""

    context_blocks = build_compact_traffic_context_blocks(
        query_arguments=query_arguments,
        response_payload=response_payload,
        per_road_results=per_road_results,
    )
    if not context_blocks:
        return ""

    return "\n\n".join([TRAFFIC_CONTEXT_PROMPT_PREFIX.rstrip(), *context_blocks])


def build_compact_traffic_context_blocks(
    *,
    query_arguments: dict[str, object],
    response_payload: list[dict[str, object]],
    per_road_results: list[dict[str, object]],
) -> list[str]:
    """按道路拆分输出摘要块，尽量避免把原始 JSON 直接塞进上下文。"""

    source_results = per_road_results if per_road_results else [{"api_result": response_payload}]
    road_blocks: list[str] = []
    focus_block = build_focus_query_block(
        query_arguments=query_arguments,
        response_payload=response_payload,
    )
    if focus_block:
        road_blocks.append(focus_block)
    seen_roads: set[tuple[str, str]] = set()

    for road_result in source_results:
        api_result = road_result.get("api_result")
        if not isinstance(api_result, list):
            continue
        for road in api_result:
            if not isinstance(road, dict):
                continue
            road_name = str(road.get("roadName") or "").strip()
            road_code = str(road.get("roadGbCode") or "").strip()
            road_key = (road_name, road_code)
            if road_key in seen_roads:
                continue
            seen_roads.add(road_key)
            block = build_compact_traffic_road_block(
                road,
                query_arguments=query_arguments,
            )
            if block:
                road_blocks.append(block)

    return road_blocks


def build_compact_traffic_road_block(
    road: dict[str, object],
    *,
    query_arguments: dict[str, object],
) -> str:
    """单条道路的路况摘要模板。"""

    road_name = string_or_placeholder(road.get("roadName"), "未知道路")
    road_code = string_or_placeholder(road.get("roadGbCode"), "未知")

    congestion_items = extract_congestion_items([road])
    traffic_control_items = extract_traffic_control_items([road])
    service_area_items = extract_service_area_items([road])
    exit_items = extract_exit_items([road])

    abnormal_toll_count = sum(
        1
        for item in exit_items
        if is_abnormal_station_status(item.get("entrance_status"))
        or is_abnormal_station_status(item.get("export_status"))
    )
    busy_service_count = sum(
        1 for item in service_area_items if is_busy_service_area(item.get("status_tag"))
    )

    lines: list[str] = [
        f"道路名称：{road_name} 编号：{road_code}，路况如下：",
        (
            "整体统计："
            f"拥堵/缓行事件：{len(congestion_items)}条 "
            f",交通管制事件：{len(traffic_control_items)}条 , 异常收费站：{abnormal_toll_count}个 "
            f",状态异常服务区 ：{busy_service_count}个"
        ),
    ]

    if congestion_items:
        lines.append("拥堵/缓行列表：")
        for item in congestion_items:
            lines.append(
                "  - "
                f"K{format_milestone(item.get('begin_milestone'))}"
                f"-K{format_milestone(item.get('end_milestone'))}"
                f"（{format_direction(item)}）："
                f"{string_or_placeholder(item.get('description'), '暂无描述')} | "
                f"缓行{format_number(item.get('road_amble_mile'))}公里 | "
                f"{format_time_range(item.get('start_time'), item.get('end_time'))}"
            )

    if traffic_control_items:
        lines.append("交通管制列表：")
        prioritized_control_items = prioritize_traffic_control_items(
            traffic_control_items,
            query_arguments=query_arguments,
        )
        for item in prioritized_control_items:
            lines.append(
                "  - "
                f"K{format_milestone(item.get('begin_milestone'))}"
                f"-K{format_milestone(item.get('end_milestone'))}"
                f"（{format_direction(item)}）："
                f"{string_or_placeholder(item.get('description'), '暂无描述')} | "
                f"{format_time_range(item.get('start_time'), item.get('end_time'))} | "
                f"管制措施：{string_or_placeholder(item.get('control_measures'), '暂无')}"
            )

    if exit_items:
        lines.append("收费站列表：")
        for item in prioritize_exit_items(
            exit_items,
            query_arguments=query_arguments,
        ):
            lines.append(
                "  - "
                f"{string_or_placeholder(item.get('toll_name'), '未知收费站')}："
                f"入口{string_or_placeholder(item.get('entrance_status_label'), '未知')} / "
                f"出口{string_or_placeholder(item.get('export_status_label'), '未知')}"
            )

    if service_area_items:
        lines.append("服务区列表：")
        for item in service_area_items:
            lines.append(
                "  - "
                f"{string_or_placeholder(item.get('service_name'), '未知服务区')}"
                f"（{format_direction(item)}）："
                f"{string_or_placeholder(item.get('status_label'), '未知')}"
            )

    return "\n".join(lines)


def build_focus_query_block(
    *,
    query_arguments: dict[str, object],
    response_payload: list[dict[str, object]],
) -> str | None:
    """构建收费站焦点查询补充块。"""

    toll_station = str(query_arguments.get("toll_station") or "").strip()
    if not toll_station:
        return None

    direction = str(query_arguments.get("direction") or "").strip()
    matched_exit_items = find_matching_exit_items(
        response_payload=response_payload,
        toll_station=toll_station,
    )
    matched_control_items = find_matching_control_items(
        response_payload=response_payload,
        toll_station=toll_station,
    )
    if not matched_exit_items and not matched_control_items:
        return None

    lines = ["本次查询命中对象：", f"- 收费站：{toll_station}"]
    if direction:
        lines.append(f"- 用户关注方向/部位：{direction}")

    matched_roads = deduplicate_strings(
        item.get("road_name") or item.get("road_code") for item in matched_exit_items
    )
    if matched_roads:
        lines.append(f"- 命中所属道路：{'；'.join(matched_roads)}")

    if matched_exit_items:
        lines.append("- 命中收费站状态：")
        for item in matched_exit_items:
            lines.append(
                "  - "
                f"{string_or_placeholder(item.get('toll_name'), toll_station)}"
                f"（{string_or_placeholder(item.get('road_name'), '未知道路')}）："
                f"入口{string_or_placeholder(item.get('entrance_status_label'), '未知')} / "
                f"出口{string_or_placeholder(item.get('export_status_label'), '未知')}"
            )

    if matched_control_items:
        lines.append("- 与该收费站直接相关的管制/事件：")
        for item in matched_control_items:
            lines.append(
                "  - " f"{string_or_placeholder(item.get('description'), '暂无描述')}"
            )

    return "\n".join(lines)


def find_matching_exit_items(
    *,
    response_payload: list[dict[str, object]],
    toll_station: str,
) -> list[dict[str, object]]:
    """按收费站名称匹配收费站状态项。"""

    normalized_station = normalize_station_name(toll_station)
    matched_items: list[dict[str, object]] = []
    for item in extract_exit_items(response_payload):
        toll_name = str(item.get("toll_name") or "").strip()
        normalized_toll_name = normalize_station_name(toll_name)
        if normalized_toll_name and normalized_station == normalized_toll_name:
            matched_items.append(item)
    return matched_items


def find_matching_control_items(
    *,
    response_payload: list[dict[str, object]],
    toll_station: str,
) -> list[dict[str, object]]:
    """按收费站名称匹配关联交通管制项。"""

    normalized_station = normalize_station_name(toll_station)
    matched_items: list[dict[str, object]] = []
    for item in extract_traffic_control_items(response_payload):
        description = str(item.get("description") or "").strip()
        normalized_description = normalize_station_name(description)
        if normalized_station and normalized_station in normalized_description:
            matched_items.append(item)
    return matched_items


def prioritize_exit_items(
    exit_items: list[dict[str, object]],
    *,
    query_arguments: dict[str, object],
) -> list[dict[str, object]]:
    """把目标收费站和异常收费站排到前面。"""

    toll_station = str(query_arguments.get("toll_station") or "").strip()
    if not toll_station:
        return exit_items

    normalized_station = normalize_station_name(toll_station)
    return sorted(
        exit_items,
        key=lambda item: (
            (
                0
                if normalize_station_name(str(item.get("toll_name") or "").strip())
                == normalized_station
                else 1
            ),
            0
            if (
                is_abnormal_station_status(item.get("entrance_status"))
                or is_abnormal_station_status(item.get("export_status"))
            )
            else 1,
        ),
    )


def prioritize_traffic_control_items(
    traffic_control_items: list[dict[str, object]],
    *,
    query_arguments: dict[str, object],
) -> list[dict[str, object]]:
    """把目标收费站直接相关的交通管制排到前面。"""

    toll_station = str(query_arguments.get("toll_station") or "").strip()
    if not toll_station:
        return traffic_control_items

    normalized_station = normalize_station_name(toll_station)
    return sorted(
        traffic_control_items,
        key=lambda item: (
            0
            if normalized_station
            and normalized_station
            in normalize_station_name(str(item.get("description") or "").strip())
            else 1
        ),
    )
