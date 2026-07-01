"""Deterministic renderer for network report markdown tables."""

from __future__ import annotations

from dataclasses import dataclass
from logging import Logger

from app.agent.network_report_table import _ReportRow, build_network_report_rows
from app.agent.state import ExecutorResult, coerce_executor_result
from app.core.logger import get_logger

_TABLE_HEADER = "| 道路编号 | 高速名称 | 高速路段 | 收费站管控情况 | 路况 |"
_TABLE_SEPARATOR = "| --- | --- | --- | --- | --- |"
LOGGER: Logger = get_logger(__name__)


@dataclass(slots=True)
class RenderedNetworkReport:
    summary: str
    table_markdown: str
    rows: list[_ReportRow]

    def to_markdown(self) -> str:
        return f"{self.summary}\n\n{self.table_markdown}"


def build_network_report_render_result(
    step_results: dict[str, object],
) -> RenderedNetworkReport | None:
    """Build the stable table and deterministic fallback summary."""

    report_result = _find_report_result(step_results)
    if report_result is None:
        return None

    normalized_result = report_result.normalized_result or {}
    if not isinstance(normalized_result, dict):
        return None

    summary, rows = build_network_report_rows(normalized_result)
    table_lines = [_TABLE_HEADER, _TABLE_SEPARATOR]
    if not rows:
        table_lines.append("| 无 | 无 | 无 | 无 | 无 |")
    else:
        for row in rows:
            road_code = _escape_markdown_cell(row.road_code)
            highway_name = _escape_markdown_cell(row.highway_name)
            segment = _escape_markdown_cell(row.segment)
            station_control = _escape_markdown_cell(row.station_control)
            traffic = _escape_markdown_cell(row.traffic)
            table_lines.append(
                f"| {road_code} | {highway_name} | {segment} | {station_control} | {traffic} |"
            )

    rendered_report = RenderedNetworkReport(
        summary=summary,
        table_markdown="\n".join(table_lines),
        rows=rows,
    )
    LOGGER.info(
        "Network report table generated: rows=%s\nsummary=%s\ntable=\n%s",
        len(rendered_report.rows),
        rendered_report.summary,
        rendered_report.table_markdown,
    )
    return rendered_report


def render_network_report_from_step_results(
    step_results: dict[str, object],
) -> str | None:
    """Render a stable markdown report from report step results."""

    render_result = build_network_report_render_result(step_results)
    if render_result is None:
        return None
    return render_result.to_markdown()


def _find_report_result(step_results: dict[str, object]) -> ExecutorResult | None:
    for step_id, result in step_results.items():
        normalized_result = coerce_executor_result(step_id, result)
        if (
            normalized_result is not None
            and normalized_result.executor == "report"
            and normalized_result.is_success
        ):
            return normalized_result
    return None


def _escape_markdown_cell(value: object | None) -> str:
    if value is None:
        return "无"
    return str(value).replace("|", "\\|")
