"""Planner 路线 helper 规则基线。"""

import pytest

from app.agent.core.planner import PlannerService
from app.agent.planning.route_helper_policy import (
    clean_route_place,
    extract_od_pair,
    looks_like_direct_traffic_query,
    looks_like_explicit_route_query,
    looks_like_od_query,
)

_ROUTE_HELPER_BUNDLE = PlannerService._build_static_policy_bundle()
_ROUTE_HELPER_CALLBACKS = _ROUTE_HELPER_BUNDLE.route_helper_callbacks
_ROUTE_HELPER_CONFIG = _ROUTE_HELPER_BUNDLE.route_helper_config


@pytest.mark.parametrize(
    ("raw_place", "expected_place"),
    [
        ("从杭州", "杭州"),
        ("回宁波", "宁波"),
        ("宁波收费标准是多少", "宁波"),
        ("舟山怎么走不堵", "舟山"),
        ("金华免费通行有什么规定", "金华"),
        ("绍兴走哪条路最快", "绍兴"),
        ("嘉兴不堵", "嘉兴"),
    ],
)
def test_clean_route_place_current_behavior(
    raw_place: str,
    expected_place: str,
) -> None:
    """固定当前 OD 地名清洗规则，便于删除被覆盖旧定义。"""

    assert clean_route_place(raw_place) == expected_place


@pytest.mark.parametrize(
    ("message", "expected_od_pair"),
    [
        ("从杭州到宁波怎么走", {"origin": "杭州", "destination": "宁波"}),
        ("杭州到宁波收费标准是多少", {"origin": "杭州", "destination": "宁波"}),
        ("我从杭州去宁波", {"origin": "杭州", "destination": "宁波"}),
        (
            "从杭州到宁波鲜活农产品免费吗",
            {"origin": "杭州", "destination": "宁波鲜活农产品"},
        ),
        ("杭州收费站到金华正常通行吗？", {"origin": "杭州收费站", "destination": "金华"}),
        ("杭州东服务区到宁波怎么走", {"origin": "杭州东服务区", "destination": "宁波"}),
        ("杭州到杭州怎么走", None),
    ],
)
def test_extract_od_pair_current_behavior(
    message: str,
    expected_od_pair: dict[str, str] | None,
) -> None:
    """固定当前 OD 提取规则，便于删除被覆盖旧定义。"""

    assert (
        extract_od_pair(
            message,
            callbacks=_ROUTE_HELPER_CALLBACKS,
            config=_ROUTE_HELPER_CONFIG,
        )
        == expected_od_pair
    )
    assert looks_like_od_query(
        message,
        callbacks=_ROUTE_HELPER_CALLBACKS,
        config=_ROUTE_HELPER_CONFIG,
    ) is (expected_od_pair is not None)


@pytest.mark.parametrize(
    ("message", "expected_result"),
    [
        ("从杭州到宁波走哪条高速", True),
        ("从杭州到宁波那条高速最快", True),
        ("从杭州到宁波那条路最快", True),
        ("那条高速最快", False),
        ("杭州到杭州那条路最快", True),
    ],
)
def test_looks_like_explicit_route_query_current_behavior(
    message: str,
    expected_result: bool,
) -> None:
    """固定当前显式路线问题判断规则。"""

    assert (
        looks_like_explicit_route_query(
            message,
            looks_like_od_query=_ROUTE_HELPER_CALLBACKS.looks_like_od_query,
            config=_ROUTE_HELPER_CONFIG,
        )
        is expected_result
    )


@pytest.mark.parametrize(
    ("message", "expected_result"),
    [
        ("G25今天堵不堵", True),
        ("G25杭州方向堵不堵", True),
        ("杭州方向堵不堵", False),
        ("杭州方向天气怎么样", True),
        ("南庄兜收费站进口正常吗", True),
        ("从杭州到宁波堵不堵", False),
        ("杭州到宁波方向正常吗", True),
    ],
)
def test_looks_like_direct_traffic_query_current_behavior(
    message: str,
    expected_result: bool,
) -> None:
    """固定当前直达路况判断规则。"""

    assert (
        looks_like_direct_traffic_query(
            message,
            callbacks=_ROUTE_HELPER_CALLBACKS,
            config=_ROUTE_HELPER_CONFIG,
        )
        is expected_result
    )
