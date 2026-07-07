"""路线结果构建模块（兼容 facade）。

实际逻辑已迁移至 app.agent.route 子目录。
本文件保留为 thin re-export 以兼容现有导入路径。
"""

from app.agent.route.result_builder import (  # noqa: F401 - facade re-export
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
from app.agent.route.route_formatter import (  # noqa: F401 - facade re-export
    build_compact_route_block,
    build_compact_route_context,
    extract_route_control_items,
    extract_route_service_items,
)
