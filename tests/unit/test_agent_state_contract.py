"""AgentState contract 单元测试。"""

from __future__ import annotations

import pytest

from app.agent.core.scheduler import ScheduledExecution
from app.agent.core.state import (
    ExecutionPlan,
    ExecutionStep,
    PreparedContext,
    build_planner_state_update,
    build_scheduled_execution_state_update,
    get_current_step_id,
    get_execution_plan,
    get_prepared_context,
    get_scheduled_route,
    get_step_results_mapping,
)
from app.agent.nodes.planner_node import PlannerNode
from app.agent.nodes.scheduler_node import SchedulerNode


def _build_execution_plan() -> ExecutionPlan:
    """构造稳定的 execution plan。"""

    return ExecutionPlan(
        primary_category="traffic_status",
        execution_mode="single_step",
        recommended_route="traffic",
        need_clarification=False,
        clarification_question=None,
        steps=[
            ExecutionStep(
                step_id="traffic_1",
                executor="traffic",
                goal="查询实时路况",
            ),
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="总结路况结果",
                depends_on=["traffic_1"],
            ),
        ],
    )


def test_build_planner_state_update_keeps_declared_contract_fields() -> None:
    """planner 节点状态回写应只包含声明过的 contract 字段。"""

    state_update = build_planner_state_update(_build_execution_plan())

    assert set(state_update) == {
        "primary_category",
        "execution_plan",
        "need_clarification",
        "clarification_question",
    }


def test_build_scheduled_execution_state_update_copies_mutable_lists() -> None:
    """scheduler 回写应复制列表，避免外部后续突变污染 state payload。"""

    runnable_step_ids = ["traffic_1"]
    completed_step_ids = ["route_1"]
    pending_step_ids = ["traffic_1", "answer_1"]

    state_update = build_scheduled_execution_state_update(
        scheduled_route="traffic",
        current_step_id="traffic_1",
        runnable_step_ids=runnable_step_ids,
        completed_step_ids=completed_step_ids,
        pending_step_ids=pending_step_ids,
    )

    runnable_step_ids.append("mutated")
    completed_step_ids.append("mutated")
    pending_step_ids.append("mutated")

    assert state_update["scheduled_route"] == "traffic"
    assert state_update["current_step_id"] == "traffic_1"
    assert state_update["runnable_step_ids"] == ["traffic_1"]
    assert state_update["completed_step_ids"] == ["route_1"]
    assert state_update["pending_step_ids"] == ["traffic_1", "answer_1"]


def test_agent_state_getters_filter_invalid_values() -> None:
    """高耦合字段 getter 应屏蔽错误类型，返回稳定兜底值。"""

    prepared_context = PreparedContext(messages=[], used_session_memory=False)
    state = {
        "execution_plan": _build_execution_plan(),
        "scheduled_route": "traffic",
        "current_step_id": "traffic_1",
        "step_results": {"traffic_1": {"raw": "value"}},
        "prepared_context": prepared_context,
    }

    assert get_execution_plan(state) is state["execution_plan"]
    assert get_scheduled_route(state) == "traffic"
    assert get_current_step_id(state) == "traffic_1"
    assert get_step_results_mapping(state) == {"traffic_1": {"raw": "value"}}
    assert get_prepared_context(state) is prepared_context

    invalid_state = {
        "execution_plan": "bad",
        "scheduled_route": 123,
        "current_step_id": 456,
        "step_results": "bad",
        "prepared_context": "bad",
    }
    assert get_execution_plan(invalid_state) is None
    assert get_scheduled_route(invalid_state) is None
    assert get_current_step_id(invalid_state) is None
    assert get_step_results_mapping(invalid_state) == {}
    assert get_prepared_context(invalid_state) is None


@pytest.mark.asyncio
async def test_planner_node_uses_standard_state_update_contract() -> None:
    """PlannerNode.run 应回写统一 planner state contract，而不是临时字段。"""

    execution_plan = _build_execution_plan()

    class _FakePlannerService:
        async def build_plan_async(self, state):
            del state
            return execution_plan

    planner_node = PlannerNode(planner_service=_FakePlannerService())  # type: ignore[arg-type]

    result = await planner_node.run({"latest_user_message": "G25今天堵不堵"})

    assert result == build_planner_state_update(execution_plan)
    assert "steps" not in result


@pytest.mark.asyncio
async def test_scheduler_node_uses_standard_state_update_contract() -> None:
    """SchedulerNode.run 应回写统一 scheduler state contract。"""

    scheduled_execution = ScheduledExecution(
        route="traffic",
        current_step_id="traffic_1",
        runnable_step_ids=["traffic_1"],
        completed_step_ids=[],
        pending_step_ids=["traffic_1", "answer_1"],
    )

    class _FakeSchedulerService:
        def schedule(self, state):
            del state
            return scheduled_execution

    scheduler_node = SchedulerNode(scheduler_service=_FakeSchedulerService())  # type: ignore[arg-type]

    result = await scheduler_node.run({"latest_user_message": "G25今天堵不堵"})

    assert result == build_scheduled_execution_state_update(
        scheduled_route="traffic",
        current_step_id="traffic_1",
        runnable_step_ids=["traffic_1"],
        completed_step_ids=[],
        pending_step_ids=["traffic_1", "answer_1"],
    )
