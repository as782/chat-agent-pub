"""路况/服务报告子包 —— 文本格式化、表格构建、上下文渲染、服务区查询等功能。"""

from app.agent.report.context_assembler import (  # noqa: F401
    build_compact_report_context,
)
from app.agent.report.network_renderer import (  # noqa: F401
    RenderedNetworkReport,
    build_network_report_render_result,
    render_network_report_from_step_results,
)
from app.agent.report.network_table import (  # noqa: F401
    _ReportRow,
    build_network_report_rows,
)
from app.agent.report.network_text import (  # noqa: F401
    build_exit_action,
    entrance_order,
    escape_markdown_cell,
    extract_road_code,
    first_non_empty,
    format_direction,
    format_distance,
    format_entrance_label,
    format_event_category,
    format_numeric_value,
    map_control_type,
    normalize_congestion_description,
    normalize_control_reason,
)
from app.agent.report.result_builder import (  # noqa: F401
    build_report_context,
    build_report_normalized_result,
)
from app.agent.report.service_builder import (  # noqa: F401
    build_service_block,
    build_service_context,
    build_service_context_blocks,
    build_service_normalized_result,
    build_service_scope_miss_context,
)
from app.agent.report.service_extractor import (  # noqa: F401
    build_charge_summary_lines,
    build_commercial_summary_lines,
    build_service_remark_lines,
    build_tag_line,
    deduplicate_strings,
    extract_commercial_items,
    extract_tags,
    format_service_direction,
    string_or_placeholder,
)
