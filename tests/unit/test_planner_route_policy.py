"""Planner 推荐路由策略测试。"""

import pytest

from app.agent.core.state import ExecutionStep
from app.agent.planning.route_policy import build_recommended_route, derive_recommended_route


@pytest.mark.parametrize(
    ("primary_category", "expected_route"),
    [
        ("policy", "ragflow"),
        ("route_planning", "route"),
        ("traffic_status", "traffic"),
        ("service_area", "service"),
        ("network_report", "report"),
        ("general", "answer"),
    ],
)
def test_build_recommended_route_maps_primary_category_to_route(
    primary_category: str,
    expected_route: str,
) -> None:
    """主分类应稳定映射到默认技术路由。"""

    assert (
        build_recommended_route(
            primary_category=primary_category,  # type: ignore[arg-type]
            has_requested_tools=False,
        )
        == expected_route
    )


def test_build_recommended_route_prefers_requested_tools() -> None:
    """显式请求工具时，推荐路由应优先为 tool。"""

    assert build_recommended_route(primary_category="policy", has_requested_tools=True) == "tool"


def test_derive_recommended_route_prefers_first_non_answer_step() -> None:
    """执行步骤中的首个非 answer executor 应优先决定推荐路由。"""

    assert (
        derive_recommended_route(
            steps=[
                ExecutionStep(step_id="answer_0", executor="answer", goal="预处理"),
                ExecutionStep(step_id="rag_1", executor="rag", goal="检索"),
                ExecutionStep(step_id="route_1", executor="route", goal="路线"),
            ],
            primary_category="route_planning",
            has_requested_tools=False,
        )
        == "ragflow"
    )


def test_derive_recommended_route_falls_back_to_primary_category() -> None:
    """没有非 answer 步骤时，应回退到主分类映射。"""

    assert (
        derive_recommended_route(
            steps=[ExecutionStep(step_id="answer_1", executor="answer", goal="回答")],
            primary_category="network_report",
            has_requested_tools=False,
        )
        == "report"
    )
