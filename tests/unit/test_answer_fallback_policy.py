from __future__ import annotations

from app.agent.answering.fallback_policy import (
    build_empty_executor_fallback_message,
    looks_like_road_identity_query,
)
from app.agent.core.state import ExecutorResult


def test_answer_fallback_policy_uses_identity_copy_for_road_identity_query() -> None:
    fallback = build_empty_executor_fallback_message(
        {
            "primary_category": "traffic_status",
            "latest_user_message": "江宜高速的编号是多少？",
            "step_results": {
                "traffic_1": ExecutorResult(
                    step_id="traffic_1",
                    executor="traffic",
                    is_success=True,
                    normalized_result={"result_count": 0, "matched_road_count": 0},
                )
            },
        }
    )

    assert fallback is not None
    assert "编号或归属信息" in str(fallback.content)


def test_answer_fallback_policy_returns_none_when_traffic_has_matches() -> None:
    fallback = build_empty_executor_fallback_message(
        {
            "primary_category": "traffic_status",
            "latest_user_message": "江宜高速现在堵不堵",
            "step_results": {
                "traffic_1": ExecutorResult(
                    step_id="traffic_1",
                    executor="traffic",
                    is_success=True,
                    normalized_result={"result_count": 1, "matched_road_count": 1},
                )
            },
        }
    )

    assert fallback is None


def test_answer_fallback_policy_detects_road_identity_queries() -> None:
    assert looks_like_road_identity_query("江宜高速属于哪条高速")
    assert not looks_like_road_identity_query("江宜高速现在堵不堵")
