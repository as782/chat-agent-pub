"""施工计划意图和规划策略测试。"""

from langchain_core.messages import AIMessage

from app.agent.construction_intent import (
    build_construction_steps,
    has_explicit_construction_intent,
    is_direct_road_construction_query,
    is_road_direction_construction_query,
)
from app.agent.graph import ConversationGraph
from app.agent.planner import PlannerService
from app.agent.scheduler import SchedulerService
from app.agent.state import ExecutionPlan, ExecutionStep


class _PlannerClient:
    async def create_chat_completion(self, **_: object) -> AIMessage:
        return AIMessage(
            content=(
                '{"primary_category":"traffic_status","need_clarification":false,'
                '"steps":[{"step_id":"traffic_1","executor":"traffic",'
                '"goal":"查询道路事件","metadata":{"road":"G60"}},'
                '{"step_id":"answer_1","executor":"answer","goal":"回答"}]}'
            )
        )


def test_plain_traffic_question_does_not_trigger_construction() -> None:
    assert has_explicit_construction_intent("G60现在堵不堵") is False


def test_construction_policy_question_does_not_trigger_plan_query() -> None:
    assert has_explicit_construction_intent("施工车辆上高速有什么规定") is False


def test_construction_and_traffic_builds_both_steps() -> None:
    steps = build_construction_steps("G60今天施工和路况怎么样", has_od=False)

    assert steps is not None
    assert [step.executor for step in steps] == ["construction", "traffic", "answer"]


def test_road_direction_construction_query_does_not_need_route_step() -> None:
    for message in (
        "G60往杭州方向前天有哪些施工计划",
        "G60到杭州方向前天有哪些施工计划",
        "G60杭州方向前天有哪些施工计划",
        "前天G60杭州方向有哪些施工计划",
        "G60杭向前天有哪些施工计划",
        "G60前天有哪些施工计划",
    ):
        assert is_direct_road_construction_query(message) is True
        assert is_road_direction_construction_query(message) is True

    steps = build_construction_steps("G60往杭州方向前天有哪些施工计划", has_od=True)

    assert steps is not None
    assert [step.executor for step in steps] == ["construction", "answer"]


def test_od_construction_query_without_explicit_road_still_uses_route_step() -> None:
    steps = build_construction_steps("杭州到金华前天有哪些施工计划", has_od=True)

    assert steps is not None
    assert [step.executor for step in steps] == ["route", "construction", "answer"]


async def test_planner_fallback_uses_construction_executor() -> None:
    """LLM不可用时，明确施工问题仍应进入施工节点。"""

    plan = await PlannerService().build_plan_async(
        {"latest_user_message": "G60明天有施工吗"}
    )

    assert [step.executor for step in plan.steps] == ["construction", "answer"]
    assert plan.recommended_route == "construction"


async def test_llm_plan_is_corrected_to_construction_executor() -> None:
    """LLM沿用旧路况规划时，明确施工问题应被纠偏。"""

    plan = await PlannerService(llm_client=_PlannerClient()).build_plan_async(
        {"latest_user_message": "G60明天有施工吗"}
    )

    assert [step.executor for step in plan.steps] == ["construction", "answer"]
    assert plan.steps[0].metadata["road_code"] == "G60"


def test_scheduler_and_graph_route_construction_step() -> None:
    """施工执行步骤应被调度并路由到独立节点。"""

    scheduled_execution = SchedulerService().schedule(
        {
            "execution_plan": ExecutionPlan(
                primary_category="traffic_status",
                execution_mode="single_step",
                recommended_route="construction",
                steps=[
                    ExecutionStep("construction_1", "construction", "查询施工计划"),
                    ExecutionStep(
                        "answer_1",
                        "answer",
                        "回答施工计划",
                        depends_on=["construction_1"],
                    ),
                ],
            )
        }
    )

    assert scheduled_execution.route == "construction"
    assert ConversationGraph._resolve_next_node({"route": "construction"}) == (
        "construction_node"
    )
