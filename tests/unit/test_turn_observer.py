"""Chat turn 观测组件单元测试。"""

from __future__ import annotations

import logging

from app.application.chat.turn_observer import ChatTurnObservation, ChatTurnObserver


def test_log_completion_renders_stable_non_stream_fields(caplog) -> None:
    """非流式完成日志应输出稳定字段，并为缺失观测值填充 none。"""

    observer = ChatTurnObserver()

    with caplog.at_level(logging.INFO, logger="app.application.chat.turn_observer"):
        observer.log_completion(
            ChatTurnObservation(
                request_id="req-non-stream-001",
                mode="non_stream",
                session_id="session-001",
                prepare_duration_ms=1.0,
                graph_duration_ms=2.0,
                commit_duration_ms=3.0,
                checkpoint_duration_ms=4.0,
                total_duration_ms=10.0,
                finish_reason="stop",
            )
        )

    assert "mode=non_stream" in caplog.text
    assert "session_id=session-001" in caplog.text
    assert "prepare_ms=1.00" in caplog.text
    assert "finish_reason=stop" in caplog.text
    assert "visited_nodes=none" in caplog.text
    assert "first_payload_ms=none" in caplog.text


def test_log_completion_renders_stream_specific_fields(caplog) -> None:
    """流式完成日志应输出 visited_nodes 和 first_payload_ms。"""

    observer = ChatTurnObserver()

    with caplog.at_level(logging.INFO, logger="app.application.chat.turn_observer"):
        observer.log_completion(
            ChatTurnObservation(
                request_id="req-stream-001",
                mode="stream",
                session_id="session-002",
                prepare_duration_ms=1.25,
                graph_duration_ms=2.5,
                commit_duration_ms=3.75,
                checkpoint_duration_ms=4.5,
                total_duration_ms=12.25,
                finish_reason="tool_calls",
                visited_nodes=("planner_node", "tool_node", "answer_node"),
                first_payload_duration_ms=15.4321,
            )
        )

    assert "mode=stream" in caplog.text
    assert "visited_nodes=planner_node->tool_node->answer_node" in caplog.text
    assert "first_payload_ms=15.43" in caplog.text
    assert "finish_reason=tool_calls" in caplog.text
