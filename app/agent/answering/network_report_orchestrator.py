"""AnswerNode 的 network report 分支编排。"""

from __future__ import annotations

from dataclasses import dataclass
from logging import Logger

from langchain_core.messages import AIMessage

from app.agent.core.state import AgentState, PreparedContext
from app.agent.report.network_renderer import RenderedNetworkReport
from app.tools.registry import ExecutedToolCall


@dataclass(slots=True)
class NetworkReportAnswerArtifacts:
    """network report 分支执行后产出的中间结果。"""

    prepared_context_state: dict[str, PreparedContext]
    prepared_context: PreparedContext
    completion_result: AIMessage
    executed_tool_calls: list[ExecutedToolCall]


def log_network_report_probe(
    *,
    state: AgentState,
    network_report_render: RenderedNetworkReport | None,
    resolve_answer_topic,
    resolve_report_context_token_budget,
    logger: Logger,
) -> None:
    """记录 network report 分支探针日志。"""

    if resolve_answer_topic(state) != "network_report":
        return

    step_results = state.get("step_results")
    if isinstance(step_results, dict):
        step_result_keys = ",".join(sorted(str(step_id) for step_id in step_results))
    else:
        step_result_keys = type(step_results).__name__

    logger.info(
        (
            "Network report probe: requested_scheduled_route=%s scheduled_route=%s "
            "route=%s current_step_id=%s step_result_keys=%s "
            "prepared_context_present=%s render_ready=%s report_context_budget=%s"
        ),
        state.get("requested_scheduled_route"),
        state.get("scheduled_route"),
        state.get("route"),
        state.get("current_step_id"),
        step_result_keys,
        isinstance(state.get("prepared_context"), PreparedContext),
        network_report_render is not None,
        resolve_report_context_token_budget(state),
    )
    if network_report_render is None:
        logger.warning(
            "Network report renderer returned None; falling back to generic answer path."
        )


async def prepare_network_report_answer_artifacts(
    *,
    state: AgentState,
    network_report_render: RenderedNetworkReport,
    prepare_network_report_context_state,
    extract_executed_tool_calls,
    should_include_network_report_table,
    build_network_report_completion_result,
) -> NetworkReportAnswerArtifacts:
    """准备 network report 分支所需的上下文、工具调用和最终补全结果。"""

    prepared_context_state = prepare_network_report_context_state(state)
    prepared_context = prepared_context_state["prepared_context"]
    executed_tool_calls = extract_executed_tool_calls(state)
    include_table = should_include_network_report_table(state)
    completion_result = await build_network_report_completion_result(
        state=state,
        prepared_context=prepared_context,
        render_result=network_report_render,
        include_table=include_table,
    )
    return NetworkReportAnswerArtifacts(
        prepared_context_state=prepared_context_state,
        prepared_context=prepared_context,
        completion_result=completion_result,
        executed_tool_calls=executed_tool_calls,
    )
