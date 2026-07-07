"""路线子模块。

包含路线上下文格式化、结果构建、道路推断等功能。
"""

from app.agent.route.context_formatter import (
    deduplicate_strings,
    format_distance_km,
    format_duration_hm,
    format_milestone,
    format_toll,
    normalize_route_direction,
    normalize_status_code,
    resolve_station_status_label,
    string_or_placeholder,
)
from app.agent.route.result_builder import (
    build_normalized_result,
    build_route_summaries,
    build_success_summary,
    extract_congestion_items,
    extract_exit_items,
    extract_road_names,
    extract_sections,
    extract_service_areas,
    extract_traffic_controls,
)
from app.agent.route.road_inference import (
    InferredRoadContext,
    extract_direction,
    extract_toll_station,
    infer_traffic_context,
)
from app.agent.route.route_formatter import (
    build_compact_route_block,
    build_compact_route_context,
    extract_route_control_items,
    extract_route_service_items,
)

__all__ = [
    "build_compact_route_block",
    "build_compact_route_context",
    "build_normalized_result",
    "build_route_summaries",
    "build_success_summary",
    "deduplicate_strings",
    "extract_congestion_items",
    "extract_direction",
    "extract_exit_items",
    "extract_road_names",
    "extract_route_control_items",
    "extract_route_service_items",
    "extract_sections",
    "extract_service_areas",
    "extract_toll_station",
    "extract_traffic_controls",
    "format_distance_km",
    "format_duration_hm",
    "format_milestone",
    "format_toll",
    "infer_traffic_context",
    "InferredRoadContext",
    "normalize_route_direction",
    "normalize_status_code",
    "resolve_station_status_label",
    "string_or_placeholder",
]
