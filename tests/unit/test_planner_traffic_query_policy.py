"""Planner 路况 query helper 策略单元测试。"""

from __future__ import annotations

from app.agent.planning.traffic_query_policy import (
    extract_explicit_road_targets,
    has_explicit_report_intent,
    normalize_traffic_road_candidate,
    normalize_traffic_target,
    should_force_multi_road_traffic,
)


def _looks_like_road_code(value: str) -> bool:
    return value.startswith(("G", "S"))


def test_normalize_traffic_target_keeps_core_road_phrase() -> None:
    assert normalize_traffic_target("G25今天堵不堵") == "G25"
    assert normalize_traffic_target("杭州到宁波堵不堵") == "杭州到宁波"
    assert normalize_traffic_target("雷甸口子大客车限行") == "雷甸口子"


def test_extract_explicit_road_targets_keeps_multiple_roads_and_filters_station_phrase() -> None:
    assert extract_explicit_road_targets(
        "G25和G60哪个更堵",
        looks_like_road_code=_looks_like_road_code,
    ) == ["G25", "G60"]
    assert (
        extract_explicit_road_targets(
            "佛堂收费站在哪条高速",
            looks_like_road_code=_looks_like_road_code,
        )
        == []
    )


def test_normalize_traffic_road_candidate_rejects_generic_highway_placeholders() -> None:
    assert (
        normalize_traffic_road_candidate(
            "实时路况",
            looks_like_road_code=_looks_like_road_code,
        )
        is None
    )
    assert (
        normalize_traffic_road_candidate(
            "佛堂收费站",
            looks_like_road_code=_looks_like_road_code,
        )
        is None
    )
    assert (
        normalize_traffic_road_candidate(
            "G25",
            looks_like_road_code=_looks_like_road_code,
        )
        == "G25"
    )


def test_should_force_multi_road_traffic_respects_report_intent() -> None:
    report_intent_keywords = ("报表", "表格", "全网")

    assert (
        has_explicit_report_intent(
            "浙江全网路况报表",
            report_intent_keywords=report_intent_keywords,
        )
        is True
    )
    assert (
        should_force_multi_road_traffic(
            "G25和G60哪个更堵",
            extract_explicit_road_targets=lambda message: extract_explicit_road_targets(
                message,
                looks_like_road_code=_looks_like_road_code,
            ),
            has_explicit_report_intent=lambda message: has_explicit_report_intent(
                message,
                report_intent_keywords=report_intent_keywords,
            ),
            network_traffic_keywords=("路况", "拥堵", "堵"),
            multi_road_compare_keywords=("对比", "比较", "哪个", "更堵"),
        )
        is True
    )
    assert (
        should_force_multi_road_traffic(
            "G25和G60路况对比报表",
            extract_explicit_road_targets=lambda message: extract_explicit_road_targets(
                message,
                looks_like_road_code=_looks_like_road_code,
            ),
            has_explicit_report_intent=lambda message: has_explicit_report_intent(
                message,
                report_intent_keywords=report_intent_keywords,
            ),
            network_traffic_keywords=("路况", "拥堵", "堵"),
            multi_road_compare_keywords=("对比", "比较", "哪个", "更堵"),
        )
        is False
    )
