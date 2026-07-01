from __future__ import annotations

import pytest

from app.agent.planning.metadata_hint_policy import (
    deduplicate_strings,
    infer_report_compare_mode,
    infer_report_scope,
    infer_service_facility_type,
    infer_service_keyword,
    infer_time_range,
    infer_travel_mode,
    strip_query_prefix,
)


@pytest.mark.parametrize(
    ("message", "expected_mode"),
    [
        ("公交怎么坐", "public_transit"),
        ("步行多久能到", "walking"),
        ("骑车去要多久", "cycling"),
        ("高速现在堵吗", "driving"),
        ("杭州到金华怎么走", "auto"),
    ],
)
def test_infer_travel_mode_current_behavior(message: str, expected_mode: str) -> None:
    assert infer_travel_mode(message) == expected_mode


@pytest.mark.parametrize(
    ("message", "expected_time_range"),
    [
        ("现在杭金衢高速堵吗", "current"),
        ("今天杭金衢高速路况", "today"),
        ("明天杭金衢高速路况", "tomorrow"),
        ("昨天杭金衢高速路况", "yesterday"),
        ("杭金衢高速路况", None),
    ],
)
def test_infer_time_range_current_behavior(
    message: str,
    expected_time_range: str | None,
) -> None:
    assert infer_time_range(message) == expected_time_range


def test_deduplicate_strings_current_behavior() -> None:
    assert deduplicate_strings([" 杭州 ", "金华", "杭州", "", " 金华 "]) == ["杭州", "金华"]


def test_infer_service_keyword_current_behavior() -> None:
    assert infer_service_keyword("杭州东服务区充电桩情况怎么样？") == "杭州东 ？"


@pytest.mark.parametrize(
    ("message", "expected_facility_type"),
    [
        ("杭州东服务区有充电桩吗", "charging"),
        ("杭州东服务区有加油站吗", "fuel"),
        ("杭州东服务区有便利店吗", "commercial"),
        ("杭州东服务区怎么样", None),
    ],
)
def test_infer_service_facility_type_current_behavior(
    message: str,
    expected_facility_type: str | None,
) -> None:
    assert infer_service_facility_type(message) == expected_facility_type


@pytest.mark.parametrize(
    ("message", "expected_scope"),
    [
        ("全路网通行情况怎么样", "network"),
        ("浙江全省高速汇总", "network"),
        ("杭金衢高速路况怎么样", None),
    ],
)
def test_infer_report_scope_current_behavior(
    message: str,
    expected_scope: str | None,
) -> None:
    assert infer_report_scope(message) == expected_scope


@pytest.mark.parametrize(
    ("message", "expected_mode"),
    [
        ("今天和昨天全路网通行情况对比", "compare"),
        ("全省高速同比变化", "compare"),
        ("全省高速汇总", None),
    ],
)
def test_infer_report_compare_mode_current_behavior(
    message: str,
    expected_mode: str | None,
) -> None:
    assert infer_report_compare_mode(message) == expected_mode


def test_strip_query_prefix_current_behavior() -> None:
    assert strip_query_prefix("knowledge: 高速清障最低标准是什么？") == "高速清障最低标准是什么？"
    assert strip_query_prefix("  KONWLEDGE: 鲜活农产品目录  ") == "鲜活农产品目录"
