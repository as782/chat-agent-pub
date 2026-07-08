"""路况结果构建 facade。

保留稳定导入入口，内部职责拆分为：

- `traffic.payload_builder`：结构化结果、事件提取、摘要聚合。
- `traffic.context_renderer`：紧凑文本上下文渲染。
- `traffic.context_formatter`：状态归一化与格式化基础函数。
"""

from __future__ import annotations

from json import dumps

from app.agent.prompts.common import TRAFFIC_CONTEXT_PROMPT_PREFIX
from app.agent.traffic.context_formatter import (
    build_location_description,
    deduplicate_strings,
    format_direction,
    format_milestone,
    format_number,
    format_time_range,
    is_abnormal_station_status,
    is_busy_service_area,
    normalize_station_name,
    normalize_status_code,
    resolve_control_event_label,
    resolve_direction_label,
    resolve_service_status_label,
    resolve_station_status_label,
    string_or_placeholder,
)
from app.agent.traffic.context_renderer import (
    build_compact_traffic_context,
    build_compact_traffic_context_blocks,
    build_compact_traffic_road_block,
    build_focus_query_block,
    find_matching_control_items,
    find_matching_exit_items,
    prioritize_exit_items,
    prioritize_traffic_control_items,
)
from app.agent.traffic.payload_builder import (
    build_event_items,
    build_normalized_result,
    build_road_summaries,
    build_route_summaries,
)
from app.agent.traffic.payload_validator import (
    extract_congestion_items,
    extract_exit_items,
    extract_service_area_items,
    extract_traffic_control_items,
)


def build_success_summary(
    *,
    response_payload: list[dict[str, object]],
    per_road_results: list[dict[str, object]],
) -> str:
    """生成路况查询成功摘要。"""

    if len(per_road_results) > 1:
        return (
            f"多道路路况查询成功，查询 {len(per_road_results)} 条道路，"
            f"命中 {len(response_payload)} 条道路结果。"
        )
    return f"路况查询成功，命中 {len(response_payload)} 条道路结果。"


def build_traffic_context(
    *,
    query_arguments: dict[str, object],
    response_payload: list[dict[str, object]],
    per_road_results: list[dict[str, object]],
) -> str:
    """把结构化参数和接口返回转为路况类 system 上下文。"""

    return "\n".join(
        [
            TRAFFIC_CONTEXT_PROMPT_PREFIX,
            dumps(
                {
                    "query_arguments": dict(query_arguments),
                    "api_result": response_payload,
                    "per_road_results": per_road_results,
                },
                ensure_ascii=False,
                indent=2,
            ),
        ]
    )


__all__ = [
    "build_compact_traffic_context",
    "build_compact_traffic_context_blocks",
    "build_compact_traffic_road_block",
    "build_event_items",
    "build_focus_query_block",
    "build_location_description",
    "build_normalized_result",
    "build_road_summaries",
    "build_route_summaries",
    "build_success_summary",
    "build_traffic_context",
    "deduplicate_strings",
    "extract_congestion_items",
    "extract_exit_items",
    "extract_service_area_items",
    "extract_traffic_control_items",
    "find_matching_control_items",
    "find_matching_exit_items",
    "format_direction",
    "format_milestone",
    "format_number",
    "format_time_range",
    "is_abnormal_station_status",
    "is_busy_service_area",
    "normalize_station_name",
    "normalize_status_code",
    "prioritize_exit_items",
    "prioritize_traffic_control_items",
    "resolve_control_event_label",
    "resolve_direction_label",
    "resolve_service_status_label",
    "resolve_station_status_label",
    "string_or_placeholder",
]
