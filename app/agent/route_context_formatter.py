"""路线上下文格式化模块（兼容 facade）。

实际逻辑已迁移至 app.agent.route 子目录。
本文件保留为 thin re-export 以兼容现有导入路径。
"""

from app.agent.route.context_formatter import (  # noqa: F401 - facade re-export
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
