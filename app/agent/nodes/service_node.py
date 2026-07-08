"""Service area business node."""

from __future__ import annotations

from json import loads

from app.agent.catalog.facility import load_default_facility_catalog
from app.agent.core.state import (
    AgentState,
    ExecutorResult,
    ResolvedArguments,
    get_execution_step,
    merge_step_result,
    resolve_active_execution_step_id,
    resolve_step_arguments,
)
from app.agent.prompts.common import UPSTREAM_SERVICE_ERROR_REPLY
from app.agent.report.service_builder import (
    build_service_context,
    build_service_normalized_result,
    build_service_scope_miss_context,
)
from app.agent.report.service_extractor import deduplicate_strings
from app.core.config import get_settings
from app.core.exceptions import UpstreamServiceException
from app.tools.registry import ToolRegistry


class ServiceNode:
    """LangGraph service area node."""

    def __init__(self, *, tool_registry: ToolRegistry | None = None) -> None:
        self._settings = get_settings()
        self._tool_registry = tool_registry or ToolRegistry()

    async def run(self, state: AgentState) -> dict[str, object]:
        """Execute the service query tool and build service context."""

        step_id = resolve_active_execution_step_id(
            state,
            executor="service",
            default_step_id="service_1",
        )
        resolved_arguments = resolve_step_arguments(state, step_id=step_id, executor="service")
        if not isinstance(resolved_arguments, ResolvedArguments):
            return {"service_context": None}

        query_arguments = self._build_tool_arguments(
            state=state,
            step_id=step_id,
            resolved_arguments=resolved_arguments,
        )
        skipped_result = None
        if not self._settings.use_monitor_network_development_upstreams:
            skipped_result = self._build_skipped_lookup_result(
                state=state,
                step_id=step_id,
                resolved_arguments=resolved_arguments,
                query_arguments=query_arguments,
            )
        if skipped_result is not None:
            return skipped_result

        try:
            tool_output = await self._tool_registry.execute_named_tool(
                tool_name="live_service_query",
                arguments={"keyword": str(query_arguments.get("keyword") or "")},
            )
            response_payload = self._parse_tool_output(tool_output)
            executor_result = ExecutorResult(
                step_id=step_id,
                executor="service",
                is_success=True,
                raw_result={
                    "query_arguments": dict(query_arguments),
                    "api_result": response_payload,
                },
                normalized_result=build_service_normalized_result(
                    query_arguments=query_arguments,
                    response_payload=response_payload,
                ),
                summary=f"服务区查询成功，命中 {len(response_payload)} 条结果。",
            )
            return {
                "service_context": build_service_context(response_payload=response_payload),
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
        """Convert structured arguments into service tool arguments."""

        service_area_names = self._resolve_service_area_names(
            state=state,
            step_id=step_id,
        )
        keyword = (
            service_area_names[0]
            if service_area_names
            else self._resolve_service_keyword(resolved_arguments)
        )
        return {
            "keyword": keyword,
            "service_area_names": service_area_names,
        }

    def _build_skipped_lookup_result(
        self,
        *,
        state: AgentState,
        step_id: str,
        resolved_arguments: ResolvedArguments,
        query_arguments: dict[str, object],
    ) -> dict[str, object] | None:
        """对明确点名但目录未命中的服务区，直接短路，避免误查附近站点。"""

        arguments = resolved_arguments.arguments
        service_name = str(arguments.get("service_name") or "").strip()
        catalog_service_match = arguments.get("catalog_service_match")
        if not service_name or catalog_service_match is not False:
            return None

        catalog = load_default_facility_catalog()
        if catalog.best_service_keyword(service_name, source="service_node") is not None:
            return None

        executor_result = ExecutorResult(
            step_id=step_id,
            executor="service",
            is_success=True,
            raw_result={
                "query_arguments": dict(query_arguments),
                "api_result": [],
                "lookup_skipped": True,
            },
            normalized_result={
                "keyword": query_arguments.get("keyword"),
                "query_service_name": service_name,
                "result_count": 0,
                "service_name": None,
                "has_charging": False,
                "charge_summary_count": 0,
                "charge_brand_count": 0,
                "charge_items": [],
                "commercial_count": 0,
                "commercial_items": [],
                "tag_count": 0,
                "tags": [],
                "catalog_service_match": False,
                "group_scope_miss": True,
            },
            summary="未命中集团服务区目录，已跳过服务区接口查询。",
        )
        return {
            "service_context": build_service_scope_miss_context(service_name=service_name),
            **merge_step_result(state, result=executor_result),
        }

    @staticmethod
    def _resolve_service_keyword(resolved_arguments: ResolvedArguments) -> str:
        """Prefer structured service fields before falling back to raw query text."""

        arguments = resolved_arguments.arguments
        service_name = str(arguments.get("service_name") or "").strip()
        if service_name:
            return service_name

        if get_settings().use_monitor_network_development_upstreams:
            for key in ("keyword", "road_name", "facility_type", "query"):
                value = str(arguments.get(key) or "").strip()
                if value:
                    return value
        raw_query_terms = arguments.get("service_query_terms")
        if isinstance(raw_query_terms, list):
            for raw_term in raw_query_terms:
                value = str(raw_term).strip()
                if value:
                    return value
        for key in ("service_name", "keyword", "road_name", "facility_type", "query"):
            value = str(arguments.get(key) or "").strip()
            if value:
                return value
        return ""

    def _resolve_service_area_names(
        self,
        *,
        state: AgentState,
        step_id: str,
    ) -> list[str]:
        """Read route-derived service area names for the current step."""

        current_step = get_execution_step(state, step_id=step_id)
        if current_step is None:
            return []

        step_results = state.get("step_results", {})
        if not isinstance(step_results, dict):
            return []

        for dependency in current_step.depends_on:
            dependency_result = step_results.get(dependency)
            if not isinstance(dependency_result, ExecutorResult):
                continue
            if dependency_result.executor != "route":
                continue
            service_area_names = dependency_result.normalized_result.get("service_area_names")
            if isinstance(service_area_names, list):
                normalized_service_area_names = deduplicate_strings(service_area_names)
                if normalized_service_area_names:
                    return normalized_service_area_names
        return []

    @staticmethod
    def _parse_tool_output(tool_output: str) -> list[dict[str, object]]:
        """Parse the JSON output from the service tool."""

        response_payload = loads(tool_output)
        if isinstance(response_payload, list):
            return [item for item in response_payload if isinstance(item, dict)]
        return []
