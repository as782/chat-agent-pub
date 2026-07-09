"""Planner 稳定步骤构建策略单元测试。"""

from __future__ import annotations

from app.agent.core.state import ExecutionStep
from app.agent.planning.step_building_policy import StepBuildingCallbacks, build_steps


def _executors(steps: list[ExecutionStep]) -> list[str]:
    return [step.executor for step in steps]


def _build_callbacks() -> StepBuildingCallbacks:
    return StepBuildingCallbacks(
        enrich_step_metadata=lambda executor, metadata: {
            **metadata,
            "executor_marker": executor,
        },
        looks_like_od_query=lambda message: "到" in message,
        looks_like_od_policy_query=lambda message: "免费吗" in message,
        looks_like_od_toll_query=lambda message: "收费" in message,
    )


def test_build_steps_builds_requested_tool_flow() -> None:
    steps = build_steps(
        primary_category="general",
        has_requested_tools=True,
        latest_user_message="帮我用工具查一下",
        callbacks=_build_callbacks(),
    )

    assert _executors(steps) == ["tool", "answer"]
    assert steps[0].metadata["executor_marker"] == "tool"
    assert steps[1].depends_on == ["tool_1"]


def test_build_steps_builds_route_policy_flow_and_preserves_answer_metadata() -> None:
    steps = build_steps(
        primary_category="route_planning",
        has_requested_tools=False,
        latest_user_message="从杭州到宁波鲜活农产品免费吗",
        answer_metadata={"brief_answer": True},
        callbacks=_build_callbacks(),
    )

    assert _executors(steps) == ["route", "rag", "answer"]
    assert steps[0].goal == "查询起点到终点的推荐路线与收费信息"
    assert steps[1].goal == "检索相关免费通行、绿通、装载或通行规则"
    assert steps[2].depends_on == ["route_1", "rag_1"]
    assert steps[2].metadata["brief_answer"] is True
    assert steps[2].metadata["executor_marker"] == "answer"


def test_build_steps_builds_service_area_od_flow() -> None:
    steps = build_steps(
        primary_category="service_area",
        has_requested_tools=False,
        latest_user_message="杭州到宁波沿途服务区有充电桩吗",
        callbacks=_build_callbacks(),
    )

    assert _executors(steps) == ["route", "service", "answer"]
    assert steps[1].depends_on == ["route_1"]
    assert steps[2].depends_on == ["route_1", "service_1"]


def test_build_steps_builds_direct_answer_fallback() -> None:
    steps = build_steps(
        primary_category="general",
        has_requested_tools=False,
        latest_user_message="你好",
        callbacks=_build_callbacks(),
    )

    assert _executors(steps) == ["answer"]
    assert steps[0].metadata["executor_marker"] == "answer"
