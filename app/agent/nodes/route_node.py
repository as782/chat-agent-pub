"""路线规划业务节点模块。
负责把当前路线规划问题的结构化参数整理为可注入回答节点的业务上下文。
当前阶段只做任务规范化，不直接访问外部路线接口，后续可在此节点内部切换为 HTTP 或 MCP 执行。
"""

from __future__ import annotations

from json import loads

from app.agent.core.state import (
    AgentState,
    ExecutorResult,
    ResolvedArguments,
    merge_step_result,
    resolve_active_execution_step_id,
    resolve_step_arguments,
)
from app.agent.od import resolve_od, validate_route_arguments
from app.agent.prompts.common import UPSTREAM_SERVICE_ERROR_REPLY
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
from app.agent.route.route_formatter import (
    build_compact_route_block,
    build_compact_route_context,
    extract_route_control_items,
    extract_route_service_items,
)
from app.core.exceptions import UpstreamServiceException
from app.tools.registry import ToolRegistry


class RouteNode:
    """LangGraph 路线规划业务节点。"""

    def __init__(self, *, tool_registry: ToolRegistry | None = None) -> None:
        self._tool_registry = tool_registry or ToolRegistry()

    async def run(self, state: AgentState) -> dict[str, object]:
        """执行路线查询工具并生成路线规划上下文。"""

        step_id = resolve_active_execution_step_id(
            state,
            executor="route",
            default_step_id="route_1",
        )
        resolved_arguments = resolve_step_arguments(state, step_id=step_id, executor="route")
        if not isinstance(resolved_arguments, ResolvedArguments):
            return {"route_context": None}
        resolved_arguments = self._repair_route_arguments(
            state=state,
            step_id=step_id,
            resolved_arguments=resolved_arguments,
        )
        query_arguments = self._build_tool_arguments(resolved_arguments)
        is_valid_query, validation_warnings = validate_route_arguments(
            query_arguments.get("start"),
            query_arguments.get("end"),
        )
        if not is_valid_query:
            executor_result = ExecutorResult(
                step_id=step_id,
                executor="route",
                is_success=False,
                raw_result={
                    "query_arguments": dict(query_arguments),
                    "validation_warnings": validation_warnings,
                },
                normalized_result={
                    "origin": resolved_arguments.arguments.get("origin"),
                    "destination": resolved_arguments.arguments.get("destination"),
                },
                error="路线起终点参数不完整或包含口语噪声，已阻止调用路线接口。",
            )
            return {"route_context": None, **merge_step_result(state, result=executor_result)}
        try:
            tool_output = await self._tool_registry.execute_named_tool(
                tool_name="live_driving_query",
                arguments=query_arguments,
            )
            response_payload = self._parse_tool_output(tool_output)
            executor_result = ExecutorResult(
                step_id=step_id,
                executor="route",
                is_success=True,
                raw_result={
                    "query_arguments": dict(query_arguments),
                    "api_result": response_payload,
                },
                normalized_result=self._build_normalized_result(
                    resolved_arguments=resolved_arguments,
                    response_payload=response_payload,
                ),
                summary=self._build_success_summary(response_payload),
            )
            return {
                "route_context": self._build_compact_route_context(
                    resolved_arguments=resolved_arguments,
                    response_payload=response_payload,
                ),
                **merge_step_result(state, result=executor_result),
            }
        except UpstreamServiceException as exception:
            raise UpstreamServiceException(
                UPSTREAM_SERVICE_ERROR_REPLY,
                error_code=exception.error_code,
                status_code=exception.status_code,
                details=exception.details,
            ) from exception

    @staticmethod
    def _build_tool_arguments(resolved_arguments: ResolvedArguments) -> dict[str, object]:
        """把结构化参数转换为路线查询工具参数。"""

        return {
            "start": str(resolved_arguments.arguments.get("origin") or ""),
            "end": str(resolved_arguments.arguments.get("destination") or ""),
        }

    @staticmethod
    def _repair_route_arguments(
        *,
        state: AgentState,
        step_id: str,
        resolved_arguments: ResolvedArguments,
    ) -> ResolvedArguments:
        """Repair dirty route endpoints from the original user message before tool calls."""

        is_valid, _ = validate_route_arguments(
            resolved_arguments.arguments.get("origin"),
            resolved_arguments.arguments.get("destination"),
        )
        if is_valid:
            return resolved_arguments

        od_resolution = resolve_od(str(state.get("latest_user_message") or ""))
        if not od_resolution.is_complete:
            return resolved_arguments

        repaired_arguments = dict(resolved_arguments.arguments)
        repaired_arguments["origin"] = od_resolution.origin
        repaired_arguments["destination"] = od_resolution.destination
        repaired_arguments["od_resolution_source"] = od_resolution.source
        repaired_arguments["od_confidence"] = od_resolution.confidence
        repaired_arguments["origin_match_type"] = od_resolution.origin_match_type
        repaired_arguments["destination_match_type"] = od_resolution.destination_match_type
        return ResolvedArguments(
            category=resolved_arguments.category,
            arguments=repaired_arguments,
            missing_fields=[],
            extraction_mode=f"{resolved_arguments.extraction_mode}+route_guard_repair:{step_id}",
        )

    @staticmethod
    def _parse_tool_output(tool_output: str) -> dict[str, object]:
        """解析路线工具返回的 JSON 字符串。"""

        response_payload = loads(tool_output)
        return response_payload if isinstance(response_payload, dict) else {}

    _build_normalized_result = staticmethod(build_normalized_result)
    _build_route_summaries = staticmethod(build_route_summaries)
    _extract_sections = staticmethod(extract_sections)
    _extract_road_names = staticmethod(extract_road_names)
    _extract_traffic_controls = staticmethod(extract_traffic_controls)
    _extract_service_areas = staticmethod(extract_service_areas)
    _extract_exit_items = staticmethod(extract_exit_items)
    _extract_congestion_items = staticmethod(extract_congestion_items)
    _deduplicate_strings = staticmethod(deduplicate_strings)
    _normalize_route_direction = staticmethod(normalize_route_direction)
    _normalize_status_code = staticmethod(normalize_status_code)
    _resolve_station_status_label = staticmethod(resolve_station_status_label)
    _string_or_placeholder = staticmethod(string_or_placeholder)
    _format_distance_km = staticmethod(format_distance_km)
    _format_duration_hm = staticmethod(format_duration_hm)
    _format_toll = staticmethod(format_toll)
    _format_milestone = staticmethod(format_milestone)
    _extract_route_service_items = staticmethod(extract_route_service_items)
    _extract_route_control_items = staticmethod(extract_route_control_items)
    _build_compact_route_block = staticmethod(build_compact_route_block)
    _build_compact_route_context = staticmethod(build_compact_route_context)
    _build_success_summary = staticmethod(build_success_summary)
