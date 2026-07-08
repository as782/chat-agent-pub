"""路况业务节点模块。"""

from __future__ import annotations

from app.agent.core.state import (
    AgentState,
    ExecutorResult,
    ResolvedArguments,
    merge_step_result,
    resolve_active_execution_step_id,
    resolve_step_arguments,
)
from app.agent.prompts.common import UPSTREAM_SERVICE_ERROR_REPLY
from app.agent.traffic.query_arguments import (
    build_tool_arguments,
    resolve_queried_roads,
    resolve_route_summaries,
    resolve_single_road_argument,
    resolve_travel_endpoints,
)
from app.agent.traffic.query_executor import (
    TrafficQueryExecutor,
    contains_toll_station,
    normalize_road_name_for_match,
    parse_tool_output,
    resolve_requested_toll_station,
    road_name_matches,
    should_keep_original_toll_station_result,
    should_retry_by_requested_road_name,
)
from app.agent.traffic.result_builder import (
    build_compact_traffic_context,
    build_compact_traffic_context_blocks,
    build_compact_traffic_road_block,
    build_event_items,
    build_focus_query_block,
    build_location_description,
    build_normalized_result,
    build_road_summaries,
    build_route_summaries,
    build_success_summary,
    build_traffic_context,
    deduplicate_strings,
    extract_congestion_items,
    extract_exit_items,
    extract_service_area_items,
    extract_traffic_control_items,
    find_matching_control_items,
    find_matching_exit_items,
    format_direction,
    format_milestone,
    format_number,
    format_time_range,
    is_abnormal_station_status,
    is_busy_service_area,
    normalize_station_name,
    normalize_status_code,
    prioritize_exit_items,
    prioritize_traffic_control_items,
    resolve_control_event_label,
    resolve_direction_label,
    resolve_service_status_label,
    resolve_station_status_label,
    string_or_placeholder,
)
from app.core.exceptions import UpstreamServiceException
from app.core.logger import get_logger
from app.tools.registry import ToolRegistry

LOGGER = get_logger(__name__)


class TrafficNode:
    """LangGraph 路况业务节点。"""

    def __init__(self, *, tool_registry: ToolRegistry | None = None) -> None:
        self._tool_registry = tool_registry or ToolRegistry()
        self._query_executor = TrafficQueryExecutor(tool_registry=self._tool_registry)

    async def run(self, state: AgentState) -> dict[str, object]:
        """执行路况查询工具并生成路况业务上下文。"""

        step_id = resolve_active_execution_step_id(
            state,
            executor="traffic",
            default_step_id="traffic_1",
        )
        resolved_arguments = resolve_step_arguments(state, step_id=step_id, executor="traffic")
        if not isinstance(resolved_arguments, ResolvedArguments):
            return {"traffic_context": None}
        query_arguments = self._build_tool_arguments(
            state=state,
            step_id=step_id,
            resolved_arguments=resolved_arguments,
        )
        try:
            per_road_results = await self._query_roads(query_arguments)
            response_payload = self._merge_road_payloads(per_road_results)
            executor_result = ExecutorResult(
                step_id=step_id,
                executor="traffic",
                is_success=True,
                raw_result={
                    "query_arguments": dict(query_arguments),
                    "api_result": response_payload,
                    "per_road_results": per_road_results,
                },
                normalized_result=self._build_normalized_result(
                    query_arguments=query_arguments,
                    response_payload=response_payload,
                    per_road_results=per_road_results,
                ),
                summary=self._build_success_summary(
                    response_payload=response_payload,
                    per_road_results=per_road_results,
                ),
            )
            return {
                "traffic_context": self._build_compact_traffic_context(
                    query_arguments=query_arguments,
                    response_payload=response_payload,
                    per_road_results=per_road_results,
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

    def _build_tool_arguments(
        self,
        *,
        state: AgentState,
        step_id: str,
        resolved_arguments: ResolvedArguments,
    ) -> dict[str, object]:
        return build_tool_arguments(
            state=state,
            step_id=step_id,
            resolved_arguments=resolved_arguments,
        )

    async def _query_roads(
        self,
        query_arguments: dict[str, object],
    ) -> list[dict[str, object]]:
        return await self._query_executor.execute(query_arguments)

    @staticmethod
    def _merge_road_payloads(per_road_results: list[dict[str, object]]) -> list[dict[str, object]]:
        merged_payloads: list[dict[str, object]] = []
        for road_result in per_road_results:
            api_result = road_result.get("api_result")
            if not isinstance(api_result, list):
                continue
            merged_payloads.extend(item for item in api_result if isinstance(item, dict))
        return merged_payloads

    @staticmethod
    def _parse_tool_output(tool_output: str) -> list[dict[str, object]]:
        """解析路况工具返回的 JSON 字符串。"""

        return parse_tool_output(tool_output)

    _build_normalized_result = staticmethod(build_normalized_result)
    _build_success_summary = staticmethod(build_success_summary)
    _build_traffic_context = staticmethod(build_traffic_context)
    _build_road_summaries = staticmethod(build_road_summaries)
    _build_route_summaries = staticmethod(build_route_summaries)
    _build_event_items = staticmethod(build_event_items)
    _extract_congestion_items = staticmethod(extract_congestion_items)
    _extract_traffic_control_items = staticmethod(extract_traffic_control_items)
    _extract_service_area_items = staticmethod(extract_service_area_items)
    _extract_exit_items = staticmethod(extract_exit_items)
    _build_location_description = staticmethod(build_location_description)
    _resolve_control_event_label = staticmethod(resolve_control_event_label)
    _resolve_direction_label = staticmethod(resolve_direction_label)
    _resolve_station_status_label = staticmethod(resolve_station_status_label)
    _resolve_service_status_label = staticmethod(resolve_service_status_label)
    _normalize_status_code = staticmethod(normalize_status_code)
    _build_compact_traffic_context = staticmethod(build_compact_traffic_context)
    _build_compact_traffic_context_blocks = staticmethod(build_compact_traffic_context_blocks)
    _build_compact_traffic_road_block = staticmethod(build_compact_traffic_road_block)
    _build_focus_query_block = staticmethod(build_focus_query_block)
    _find_matching_exit_items = staticmethod(find_matching_exit_items)
    _find_matching_control_items = staticmethod(find_matching_control_items)
    _prioritize_exit_items = staticmethod(prioritize_exit_items)
    _prioritize_traffic_control_items = staticmethod(prioritize_traffic_control_items)
    _normalize_station_name = staticmethod(normalize_station_name)
    _format_direction = staticmethod(format_direction)
    _format_milestone = staticmethod(format_milestone)
    _format_number = staticmethod(format_number)
    _format_time_range = staticmethod(format_time_range)
    _is_abnormal_station_status = staticmethod(is_abnormal_station_status)
    _is_busy_service_area = staticmethod(is_busy_service_area)
    _string_or_placeholder = staticmethod(string_or_placeholder)
    _deduplicate_strings = staticmethod(deduplicate_strings)
    _contains_toll_station = staticmethod(contains_toll_station)
    _normalize_road_name_for_match = staticmethod(normalize_road_name_for_match)
    _parse_tool_output = staticmethod(parse_tool_output)
    _query_single_road = TrafficQueryExecutor.query_single_road
    _resolve_requested_toll_station = staticmethod(resolve_requested_toll_station)
    _road_name_matches = staticmethod(road_name_matches)
    _should_keep_original_toll_station_result = staticmethod(
        should_keep_original_toll_station_result
    )
    _should_retry_by_requested_road_name = staticmethod(should_retry_by_requested_road_name)
    _build_tool_arguments = staticmethod(build_tool_arguments)
    _resolve_queried_roads = staticmethod(resolve_queried_roads)
    _resolve_route_summaries = staticmethod(resolve_route_summaries)
    _resolve_single_road_argument = staticmethod(resolve_single_road_argument)
    _resolve_travel_endpoints = staticmethod(resolve_travel_endpoints)
