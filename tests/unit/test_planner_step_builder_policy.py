"""Planner 步骤构建规则基线。"""

from app.agent.core.planner import PlannerService
from app.agent.core.state import ExecutionStep
from app.agent.planning.planner_callback_factory import build_planner_steps


def _executors(steps: list[ExecutionStep]) -> list[str]:
    """提取步骤 executor 序列。"""

    return [step.executor for step in steps]


def test_build_steps_preserves_route_policy_answer_metadata() -> None:
    """路线+政策问题应生成 route/rag/answer，并保留 answer metadata。"""

    planner = PlannerService()

    steps = build_planner_steps(
        primary_category="route_planning",
        has_requested_tools=False,
        latest_user_message="从杭州到宁波鲜活农产品免费吗",
        answer_metadata={"brief_answer": True},
        enrich_step_metadata=planner._step_metadata_facade.enrich_step_metadata,
        service_cls=PlannerService,
    )

    assert _executors(steps) == ["route", "rag", "answer"]
    assert steps[0].goal == "查询起点到终点的推荐路线与收费信息"
    assert steps[1].goal == "检索相关免费通行、绿通、装载或通行规则"
    assert steps[2].depends_on == ["route_1", "rag_1"]
    assert steps[2].metadata["brief_answer"] is True
    assert steps[2].metadata["focus"] == "路线费用与通行政策规则"


def test_build_steps_route_planning_od_currently_does_not_add_traffic_step() -> None:
    """普通 OD 路线规划当前只生成 route/answer，不自动追加 traffic。"""

    planner = PlannerService()

    steps = build_planner_steps(
        primary_category="route_planning",
        has_requested_tools=False,
        latest_user_message="从杭州去舟山怎么走不堵？",
        enrich_step_metadata=planner._step_metadata_facade.enrich_step_metadata,
        service_cls=PlannerService,
    )

    assert _executors(steps) == ["route", "answer"]
    assert steps[1].depends_on == ["route_1"]


def test_build_steps_traffic_status_od_currently_uses_traffic_only() -> None:
    """OD 路况问题当前由 traffic/answer 处理，不先执行 route。"""

    planner = PlannerService()

    steps = build_planner_steps(
        primary_category="traffic_status",
        has_requested_tools=False,
        latest_user_message="从杭州到宁波堵不堵",
        enrich_step_metadata=planner._step_metadata_facade.enrich_step_metadata,
        service_cls=PlannerService,
    )

    assert _executors(steps) == ["traffic", "answer"]
    assert steps[0].metadata["query_intent"] == "route_based_traffic"
    assert steps[1].depends_on == ["traffic_1"]


def test_build_steps_service_area_od_answer_depends_on_route_and_service() -> None:
    """OD 服务区问题的回答当前依赖 route 和 service 两个步骤。"""

    planner = PlannerService()

    steps = build_planner_steps(
        primary_category="service_area",
        has_requested_tools=False,
        latest_user_message="杭州到宁波沿途服务区有充电桩吗",
        enrich_step_metadata=planner._step_metadata_facade.enrich_step_metadata,
        service_cls=PlannerService,
    )

    assert _executors(steps) == ["route", "service", "answer"]
    assert steps[1].depends_on == ["route_1"]
    assert steps[2].depends_on == ["route_1", "service_1"]


def test_build_steps_network_report_currently_is_not_marked_parallel() -> None:
    """路网报表步骤当前未显式标记并行执行。"""

    planner = PlannerService()

    steps = build_planner_steps(
        primary_category="network_report",
        has_requested_tools=False,
        latest_user_message="浙江全省今天路况对比报表",
        enrich_step_metadata=planner._step_metadata_facade.enrich_step_metadata,
        service_cls=PlannerService,
    )

    assert _executors(steps) == ["report", "answer"]
    assert steps[0].can_run_in_parallel is False
    assert steps[1].depends_on == ["report_1"]
