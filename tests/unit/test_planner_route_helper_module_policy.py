"""Planner route helper policy 单元测试。"""

from __future__ import annotations

from re import compile as re_compile

from app.agent.planning.route_helper_policy import (
    RouteHelperPolicyCallbacks,
    RouteHelperPolicyConfig,
    clean_route_place,
    contains_non_route_context,
    extract_od_pair,
    looks_like_direct_traffic_query,
    looks_like_explicit_route_query,
    looks_like_toll_station_attribution_query,
)


class _FakeTrafficContext:
    def __init__(self, *, toll_station: str | None = None, direction: str | None = None) -> None:
        self.toll_station = toll_station
        self.direction = direction


def _build_callbacks(**overrides) -> RouteHelperPolicyCallbacks:
    defaults = {
        "looks_like_knowledge_support_query": lambda message: "发票" in message,
        "normalize_traffic_target": lambda message: (
            message.replace("今天", "").replace("堵不堵", "").strip()
        ),
        "extract_explicit_road_targets": lambda message: (
            ["G25"] if "G25" in message else (["G25", "G60"] if "G60" in message else [])
        ),
        "infer_traffic_context": lambda message, normalized_target, explicit_roads: (
            _FakeTrafficContext(toll_station="南庄兜收费站")
            if "收费站" in message
            else _FakeTrafficContext(direction="杭州方向" if "方向" in message else None)
        ),
        "looks_like_soft_traffic_status_query": lambda message: any(
            keyword in message for keyword in ("怎么样", "正常吗", "堵不堵", "天气")
        ),
        "looks_like_od_query": lambda message: (
            "到" in message or "去" in message or "回" in message
        ),
        "normalize_traffic_road_candidate": lambda value: value if value else None,
        "looks_like_generic_highway_report_query": lambda message: message == "请提供高速实时路况",
    }
    defaults.update(overrides)
    return RouteHelperPolicyCallbacks(**defaults)


def _build_config() -> RouteHelperPolicyConfig:
    return RouteHelperPolicyConfig(
        od_route_patterns=(
            re_compile(
                r"(?:从)?(?P<origin>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
                r"(?P<connector>到|至|前往|去往|往|去|回)"
                r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
            ),
        ),
        explicit_route_query_keywords=("怎么走", "哪条路最快", "推荐路线"),
        direct_traffic_alias_pattern=re_compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,8}高(?:速)?"),
    )


def test_route_helper_policy_cleans_route_place_and_filters_non_route_context() -> None:
    assert clean_route_place("从杭州") == "杭州"
    assert clean_route_place("舟山怎么走不堵") == "舟山"
    assert contains_non_route_context("今天") is True
    assert contains_non_route_context("杭州") is False


def test_route_helper_policy_extracts_od_pair_and_skips_knowledge_support_query() -> None:
    callbacks = _build_callbacks()
    config = _build_config()

    assert extract_od_pair("从杭州到宁波怎么走", callbacks=callbacks, config=config) == {
        "origin": "杭州",
        "destination": "宁波",
    }
    assert extract_od_pair("高速发票怎么开", callbacks=callbacks, config=config) is None


def test_route_helper_policy_detects_direct_traffic_and_explicit_route_queries() -> None:
    callbacks = _build_callbacks()
    config = _build_config()

    assert (
        looks_like_direct_traffic_query("G25今天堵不堵", callbacks=callbacks, config=config) is True
    )
    assert (
        looks_like_direct_traffic_query(
            "南庄兜收费站进口正常吗", callbacks=callbacks, config=config
        )
        is True
    )
    assert (
        looks_like_explicit_route_query(
            "从杭州到宁波怎么走",
            looks_like_od_query=callbacks.looks_like_od_query,
            config=config,
        )
        is True
    )


def test_route_helper_policy_detects_toll_station_attribution_query() -> None:
    assert looks_like_toll_station_attribution_query("佛堂收费站在哪条高速") is True
    assert looks_like_toll_station_attribution_query("佛堂收费站堵不堵") is False
