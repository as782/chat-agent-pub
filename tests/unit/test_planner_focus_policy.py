"""Planner 回答焦点规则基线。"""

import pytest

from app.agent.core.planner import PlannerService


@pytest.mark.parametrize(
    ("message", "primary_category", "expected_focus"),
    [
        ("佛堂收费站在哪条高速", "traffic_status", "收费站所属高速"),
        ("杭州到宁波绿通车免费吗", "route_planning", "收费判断"),
        ("杭州到宁波高速过路费政策", "route_planning", "收费判断"),
        ("从杭州去舟山怎么走不堵？", "route_planning", "路线推荐与关键路况"),
        ("高速收费多少", "general", "收费判断"),
        ("G25今天堵不堵", "traffic_status", "通行情况"),
        ("杭州东服务区有充电桩吗", "service_area", "服务区设施"),
        ("浙江全省今天路况对比报表", "network_report", "通行情况"),
        ("绿通政策是什么", "policy", "政策规则"),
        ("你好", "general", None),
    ],
)
def test_planner_infer_answer_focus_current_behavior(
    message: str,
    primary_category: str,
    expected_focus: str | None,
) -> None:
    """固定当前 answer focus 推导规则，便于删除被覆盖的旧定义。"""

    assert (
        PlannerService._infer_answer_focus(
            message,
            primary_category,  # type: ignore[arg-type]
        )
        == expected_focus
    )
