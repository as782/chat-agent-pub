"""Network report node.

This node normalizes the live-agent `topN` response into a prompt-friendly
`report_context` string and a compact executor result payload.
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
from app.agent.prompts.common import UPSTREAM_SERVICE_ERROR_REPLY
from app.agent.report.result_builder import (
    build_report_context,
    build_report_normalized_result,
)
from app.core.exceptions import UpstreamServiceException
from app.tools.registry import ToolRegistry


class ReportNode:
    """LangGraph network report node."""

    def __init__(self, *, tool_registry: ToolRegistry | None = None) -> None:
        self._tool_registry = tool_registry or ToolRegistry()

    async def run(self, state: AgentState) -> dict[str, object]:
        """Execute the network overview tool and build report context."""

        step_id = resolve_active_execution_step_id(
            state,
            executor="report",
            default_step_id="report_1",
        )
        resolved_arguments = resolve_step_arguments(state, step_id=step_id, executor="report")
        if not isinstance(resolved_arguments, ResolvedArguments):
            return {"report_context": None}

        query_arguments = self._build_tool_arguments(resolved_arguments)
        try:
            tool_output = await self._tool_registry.execute_named_tool(
                tool_name="live_network_overview_query",
                arguments=query_arguments,
            )
            parsed_payload = self._parse_tool_output(tool_output)
            response_payload = self._unwrap_network_overview_payload(parsed_payload)
            executor_result = ExecutorResult(
                step_id=step_id,
                executor="report",
                is_success=True,
                raw_result={
                    "query_arguments": dict(query_arguments),
                    "api_result": parsed_payload,
                },
                normalized_result=build_report_normalized_result(response_payload),
                summary="整体路网查询成功。",
            )
            return {
                "report_context": build_report_context(response_payload),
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
        """The live network overview endpoint currently takes no arguments."""

        del resolved_arguments
        return {}

    @staticmethod
    def _parse_tool_output(tool_output: str) -> dict[str, object] | list[dict[str, object]]:
        """Parse the tool JSON output."""

        response_payload = loads(tool_output)
        if isinstance(response_payload, dict):
            return response_payload
        if isinstance(response_payload, list):
            return [item for item in response_payload if isinstance(item, dict)]
        return {}

    @staticmethod
    def _unwrap_network_overview_payload(
        response_payload: dict[str, object] | list[dict[str, object]],
    ) -> dict[str, object] | list[dict[str, object]]:
        """Unwrap the standard `{code, data, message}` envelope when needed."""

        if not isinstance(response_payload, dict):
            return response_payload

        data = response_payload.get("data")
        if isinstance(data, dict):
            topn_keys = {"queryTime", "congestionTopN", "majorTopN", "controlTopN", "exitTopN"}
            if any(key in data for key in topn_keys):
                return data
        return response_payload
