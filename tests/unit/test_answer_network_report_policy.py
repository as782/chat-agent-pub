"""Answer network report policy 单元测试。"""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.agent.answering.network_report_policy import NetworkReportPolicy
from app.agent.core.state import (
    ChatExecutionRequest,
    ExecutionPlan,
    ExecutorResult,
    PreparedContext,
)
from app.agent.report.network_renderer import RenderedNetworkReport


class _FakeLlmClient:
    def __init__(self, response: AIMessage | None) -> None:
        self._response = response
        self.calls: list[dict[str, object]] = []

    async def create_chat_completion(self, **kwargs: object) -> AIMessage:
        self.calls.append(dict(kwargs))
        assert self._response is not None
        return self._response


class _FakeSettings:
    openai_model = "default-model"
    resolved_openai_api_key_value = "test-key"
    resolved_openai_base_url = "https://example.invalid"
    openai_timeout_seconds = 30


def _build_execution_request_from_state(state: dict[str, object]) -> ChatExecutionRequest:
    del state
    return ChatExecutionRequest(
        session_id="session-001",
        need_session_memory=False,
        latest_user_message="请提供省内整体实时路况总结。",
        input_messages=[],
        model_name="test-model",
        requested_tool_names=None,
        tool_choice=None,
    )


def test_network_report_policy_build_render_result_skips_non_report_topic() -> None:
    result = NetworkReportPolicy.build_render_result(
        {
            "primary_category": "traffic_status",
            "step_results": {},
        },
        resolve_answer_topic=lambda state: str(state["primary_category"]),
    )

    assert result is None


@pytest.mark.asyncio
async def test_network_report_policy_build_completion_result_uses_renderer_when_summary_missing() -> (
    None
):
    policy = NetworkReportPolicy(llm_client=_FakeLlmClient(response=None), settings=_FakeSettings())
    render_result = RenderedNetworkReport(
        summary="当前路网整体平稳。",
        table_markdown="| 道路编号 | 高速名称 |\n| --- | --- |\n| G25 | 长深高速 |",
        rows=[],
    )

    result = await policy.build_completion_result(
        state={},
        prepared_context=PreparedContext(messages=[], used_session_memory=False),
        render_result=render_result,
        include_table=True,
        resolve_report_context_token_budget=lambda state: 1000,
        build_execution_request_from_state=_build_execution_request_from_state,
    )

    assert result.content == render_result.to_markdown()
    assert result.response_metadata["model_name"] == "network-report-renderer"


@pytest.mark.asyncio
async def test_network_report_policy_build_completion_result_merges_summary_and_table() -> None:
    llm_client = _FakeLlmClient(
        response=AIMessage(
            content="AI播报总结：当前路网整体平稳。\n\n| 不应保留 |",
            response_metadata={"finish_reason": "stop", "model_name": "test-model"},
            usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        )
    )
    policy = NetworkReportPolicy(llm_client=llm_client, settings=_FakeSettings())
    render_result = RenderedNetworkReport(
        summary="fallback-summary",
        table_markdown="| 道路编号 | 高速名称 |\n| --- | --- |\n| G25 | 长深高速 |",
        rows=[],
    )

    result = await policy.build_completion_result(
        state={
            "report_context": "完整 report_content",
            "execution_plan": ExecutionPlan(
                primary_category="network_report",
                execution_mode="single_step",
                recommended_route="report",
            ),
            "step_results": {
                "report_1": ExecutorResult(
                    step_id="report_1",
                    executor="report",
                    is_success=True,
                )
            },
        },
        prepared_context=PreparedContext(
            messages=[],
            used_session_memory=False,
            report_context="完整 report_content",
        ),
        render_result=render_result,
        include_table=True,
        resolve_report_context_token_budget=lambda state: 1000,
        build_execution_request_from_state=_build_execution_request_from_state,
    )

    assert (
        result.content
        == "当前路网整体平稳。\n\n| 道路编号 | 高速名称 |\n| --- | --- |\n| G25 | 长深高速 |"
    )
    assert result.response_metadata["model_name"] == "test-model"
    assert len(llm_client.calls) == 1
