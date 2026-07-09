from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.agent.answering.network_report_orchestrator import (
    log_network_report_probe,
    prepare_network_report_answer_artifacts,
)
from app.agent.core.state import PreparedContext
from app.agent.report.network_renderer import RenderedNetworkReport


@pytest.mark.asyncio
async def test_prepare_network_report_answer_artifacts_builds_completion_with_table_flag() -> None:
    captured: dict[str, object] = {}
    render_result = RenderedNetworkReport(
        summary="整体平稳",
        table_markdown="| col |\n| --- |\n| value |",
        rows=[],
    )

    async def fake_build_completion_result(**kwargs: object) -> AIMessage:
        captured.update(kwargs)
        return AIMessage(content="当前路网整体平稳。")

    artifacts = await prepare_network_report_answer_artifacts(
        state={"session_id": "session-1"},
        network_report_render=render_result,
        prepare_network_report_context_state=lambda state: {
            "prepared_context": PreparedContext(messages=[], used_session_memory=False)
        },
        extract_executed_tool_calls=lambda state: [{"tool_name": "report"}],
        should_include_network_report_table=lambda state: True,
        build_network_report_completion_result=fake_build_completion_result,
    )

    assert artifacts.prepared_context_state["prepared_context"].used_session_memory is False
    assert artifacts.executed_tool_calls == [{"tool_name": "report"}]
    assert artifacts.completion_result.content == "当前路网整体平稳。"
    assert captured["render_result"] == render_result
    assert captured["include_table"] is True


def test_log_network_report_probe_skips_non_report_topics(caplog: pytest.LogCaptureFixture) -> None:
    log_network_report_probe(
        state={"primary_category": "traffic_status"},
        network_report_render=None,
        resolve_answer_topic=lambda state: "traffic_status",
        resolve_report_context_token_budget=lambda state: 2048,
        logger=__import__("logging").getLogger("test.network_report_orchestrator"),
    )

    assert caplog.text == ""
