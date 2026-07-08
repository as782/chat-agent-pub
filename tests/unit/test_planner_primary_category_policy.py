"""Planner 主分类规则基线。"""

import pytest

from app.agent.core.planner import PlannerService


@pytest.mark.parametrize(
    ("message", "expected_category"),
    [
        ("知识库: 绿通政策是什么", "policy"),
        ("高速发票怎么开", "policy"),
        ("杭州东服务区有充电桩吗", "service_area"),
        ("从杭州去舟山怎么走不堵？", "route_planning"),
        ("杭州南站到南庄兜站收费多少", "route_planning"),
        ("杭州到宁波绿通车免费吗", "policy"),
        ("浙江全省今天路况对比报表", "network_report"),
        ("请提供高速实时路况", "network_report"),
        ("G25今天堵不堵", "traffic_status"),
        ("佛堂收费站在哪条高速", "traffic_status"),
        ("你好", "general"),
    ],
)
def test_planner_infer_primary_category_current_behavior(
    message: str,
    expected_category: str,
) -> None:
    """固定当前主分类推导规则，便于删除被覆盖的旧定义。"""

    assert (
        PlannerService._infer_primary_category(
            latest_user_message=message,
            has_requested_tools=False,
        )
        == expected_category
    )


def test_planner_infer_primary_category_prefers_requested_tools_as_general() -> None:
    """显式请求工具时，主分类应保持 general。"""

    assert (
        PlannerService._infer_primary_category(
            latest_user_message="绿通政策是什么",
            has_requested_tools=True,
        )
        == "general"
    )
