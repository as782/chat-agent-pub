"""AnswerNode 状态读取与转换策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.agent.context.constants import (
    MAX_REPORT_CONTEXT_TOKENS,
    MAX_SCHEDULED_REPORT_CONTEXT_TOKENS,
)
from app.agent.core.state import (
    AgentState,
    ChatExecutionRequest,
    ExecutorResult,
    PreparedContext,
    get_execution_step,
)
from app.tools.registry import ExecutedToolCall


@dataclass(frozen=True, slots=True)
class AnswerContextStateInputs:
    """AnswerNode 准备上下文前的状态快照。"""

    execution_request: ChatExecutionRequest
    primary_category: str
    current_step_id: str | None
    executor_results_context: str | None
    knowledge_context: str | None
    route_context: str | None
    mcp_context: str | None
    traffic_context: str | None
    service_context: str | None
    report_context: str | None
    report_context_max_tokens: int


def resolve_report_context_token_budget(state: AgentState) -> int:
    """根据是否显式调度 report 决定 report_content 预算。"""

    return (
        MAX_SCHEDULED_REPORT_CONTEXT_TOKENS
        if (
            state.get("requested_scheduled_route") == "report"
            or state.get("forced_route") == "report"
            or state.get("scheduled_route") == "report"
        )
        else MAX_REPORT_CONTEXT_TOKENS
    )


def prepare_network_report_context_state(
    state: AgentState,
    *,
    truncate_report_context: Callable[..., str | None],
) -> dict[str, PreparedContext]:
    """为 network report 分支准备最小上下文状态。"""

    prepared_context = state.get("prepared_context")
    if isinstance(prepared_context, PreparedContext):
        return {"prepared_context": prepared_context}

    report_context = state.get("report_context")
    report_context_max_tokens = resolve_report_context_token_budget(state)
    truncated_report_context = (
        truncate_report_context(
            report_context,
            max_tokens=report_context_max_tokens,
            label="report_content",
        )
        if isinstance(report_context, str)
        else None
    )
    return {
        "prepared_context": PreparedContext(
            messages=[],
            used_session_memory=False,
            report_context=truncated_report_context,
        )
    }


def build_execution_request_from_state(
    state: AgentState,
    *,
    fallback_model_name: str | None,
) -> ChatExecutionRequest:
    """从状态构建执行请求。"""

    model_name = state.get("model_name") or fallback_model_name
    return ChatExecutionRequest(
        session_id=state.get("session_id"),
        need_session_memory=state.get("need_session_memory", False),
        user_id=state.get("user_id"),
        latest_user_message=state.get("latest_user_message", ""),
        input_messages=state.get("input_messages", []),
        model_name=model_name,
        requested_tool_names=state.get("requested_tool_names"),
        tool_choice=state.get("tool_choice"),
        scheduled_route=state.get("scheduled_route"),
        enable_thinking=state.get("enable_thinking"),
        brief_answer=bool(state.get("brief_answer", True)),
    )


def build_answer_context_state_inputs(
    state: AgentState,
    *,
    fallback_model_name: str | None,
    build_executor_results_context: Callable[[dict[str, ExecutorResult]], str | None],
) -> AnswerContextStateInputs:
    """把 AnswerNode 需要的 state 字段收敛为稳定输入结构。"""

    raw_step_results = state.get("step_results", {})
    step_results = raw_step_results if isinstance(raw_step_results, dict) else {}
    report_context_max_tokens = resolve_report_context_token_budget(state)
    return AnswerContextStateInputs(
        execution_request=build_execution_request_from_state(
            state,
            fallback_model_name=fallback_model_name,
        ),
        primary_category=str(state.get("primary_category", "general")),
        current_step_id=str(state.get("current_step_id"))
        if state.get("current_step_id") is not None
        else None,
        executor_results_context=build_executor_results_context(step_results),
        knowledge_context=state.get("knowledge_context"),
        route_context=state.get("route_context"),
        mcp_context=state.get("mcp_context"),
        traffic_context=state.get("traffic_context"),
        service_context=state.get("service_context"),
        report_context=state.get("report_context"),
        report_context_max_tokens=report_context_max_tokens,
    )


def extract_executed_tool_calls(state: AgentState) -> list[ExecutedToolCall]:
    """从状态中提取已执行的工具调用。"""

    raw_executed_tool_calls = state.get("executed_tool_calls")
    if not raw_executed_tool_calls:
        return []
    if isinstance(raw_executed_tool_calls, list):
        return [
            tool_call
            for tool_call in raw_executed_tool_calls
            if isinstance(tool_call, ExecutedToolCall)
        ]
    return []


def should_generate_summary(state: AgentState) -> bool:
    """判断当前 answer 步是否需要重新生成摘要。"""

    current_step_id = state.get("current_step_id")
    if current_step_id is None:
        return False

    step_results = state.get("step_results", {})
    if not isinstance(step_results, dict):
        return False

    current_step = get_execution_step(state, step_id=str(current_step_id))
    if current_step is None:
        return False

    return len(step_results) > 1
