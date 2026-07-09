"""Answer state policy 单元测试。"""

from __future__ import annotations

from app.agent.answering.state_policy import (
    build_answer_context_state_inputs,
    build_execution_request_from_state,
    extract_executed_tool_calls,
    prepare_network_report_context_state,
    resolve_report_context_token_budget,
    should_generate_summary,
)
from app.agent.context.constants import (
    MAX_REPORT_CONTEXT_TOKENS,
    MAX_SCHEDULED_REPORT_CONTEXT_TOKENS,
)
from app.agent.core.state import ExecutionPlan, ExecutionStep, ExecutorResult, PreparedContext
from app.clients.llm_client import LlmInputMessage
from app.tools.registry import ExecutedToolCall


def test_build_execution_request_from_state_uses_fallback_model_name() -> None:
    request = build_execution_request_from_state(
        {
            "session_id": "session-001",
            "latest_user_message": "你好",
            "input_messages": [LlmInputMessage(role="user", content="你好")],
        },
        fallback_model_name="default-model",
    )

    assert request.session_id == "session-001"
    assert request.model_name == "default-model"
    assert request.brief_answer is True


def test_resolve_report_context_token_budget_prefers_scheduled_report_route() -> None:
    assert (
        resolve_report_context_token_budget({"scheduled_route": "report"})
        == MAX_SCHEDULED_REPORT_CONTEXT_TOKENS
    )
    assert resolve_report_context_token_budget({}) == MAX_REPORT_CONTEXT_TOKENS


def test_prepare_network_report_context_state_reuses_prepared_context() -> None:
    prepared_context = PreparedContext(
        messages=[], used_session_memory=False, report_context="existing"
    )

    result = prepare_network_report_context_state(
        {"prepared_context": prepared_context},
        truncate_report_context=lambda text, max_tokens, label: f"{label}:{max_tokens}:{text}",
    )

    assert result == {"prepared_context": prepared_context}


def test_prepare_network_report_context_state_truncates_report_context() -> None:
    result = prepare_network_report_context_state(
        {"report_context": "full report"},
        truncate_report_context=lambda text, max_tokens, label: f"{label}:{max_tokens}:{text}",
    )

    assert (
        result["prepared_context"].report_context
        == f"report_content:{MAX_REPORT_CONTEXT_TOKENS}:full report"
    )


def test_build_answer_context_state_inputs_collects_context_fields() -> None:
    inputs = build_answer_context_state_inputs(
        {
            "primary_category": "traffic_status",
            "current_step_id": "answer_1",
            "latest_user_message": "G25堵不堵",
            "knowledge_context": "knowledge",
            "traffic_context": "traffic",
            "step_results": {
                "traffic_1": ExecutorResult(
                    step_id="traffic_1",
                    executor="traffic",
                    is_success=True,
                )
            },
        },
        fallback_model_name="default-model",
        build_executor_results_context=lambda step_results: ",".join(sorted(step_results.keys())),
    )

    assert inputs.primary_category == "traffic_status"
    assert inputs.current_step_id == "answer_1"
    assert inputs.execution_request.model_name == "default-model"
    assert inputs.executor_results_context == "traffic_1"
    assert inputs.knowledge_context == "knowledge"
    assert inputs.traffic_context == "traffic"


def test_extract_executed_tool_calls_filters_invalid_items() -> None:
    tool_call = ExecutedToolCall(
        tool_call_id="call-1",
        tool_name="calculator",
        arguments={"expression": "1+1"},
        output="2",
    )

    result = extract_executed_tool_calls({"executed_tool_calls": [tool_call, {"bad": True}]})

    assert result == [tool_call]


def test_should_generate_summary_requires_multi_step_context() -> None:
    state = {
        "current_step_id": "answer_1",
        "execution_plan": ExecutionPlan(
            primary_category="route_planning",
            execution_mode="multi_step",
            recommended_route="route",
            steps=[
                ExecutionStep(step_id="route_1", executor="route", goal="route"),
                ExecutionStep(
                    step_id="answer_1",
                    executor="answer",
                    goal="answer",
                    depends_on=["route_1"],
                ),
            ],
        ),
        "step_results": {
            "route_1": ExecutorResult(
                step_id="route_1",
                executor="route",
                is_success=True,
            ),
            "rag_1": ExecutorResult(
                step_id="rag_1",
                executor="rag",
                is_success=True,
            ),
        },
    }

    assert should_generate_summary(state) is True
    assert should_generate_summary({"current_step_id": None}) is False
