"""Golden tests for 交通方向过滤与路况文本规整规则。

覆盖 `planning/traffic_query_policy.py` 中 `normalize_traffic_target`、
`normalize_traffic_road_candidate`、`has_explicit_report_intent` 的关键路径。
"""

from __future__ import annotations

import pytest

from app.agent.planning.traffic_query_policy import (
    has_explicit_report_intent,
    normalize_traffic_road_candidate,
    normalize_traffic_target,
)


# 简化的道路编号判断：仅公路编号（G/S+数字）返回 True
def _fake_looks_like_road_code(value: str) -> bool:
    """简化道路编号判断：仅 G/S+数字 返回 True。"""
    stripped_value = value.strip()
    return any(
        stripped_value.startswith(prefix) and stripped_value[1:].isdigit()
        for prefix in ("G", "S")
    )


_FAKE_LOOKS_LIKE_ROAD_CODE = _fake_looks_like_road_code

_REPORT_INTENT_KEYWORDS = (
    "报表",
    "汇总",
    "对比",
    "全省",
    "全网",
    "路网",
    "总体情况",
)


class TestNormalizeTrafficTarget:
    """路况查询目标文本规整覆盖。"""

    @pytest.mark.parametrize(
        ("raw_message", "expected"),
        [
            # ── 时间词剥离 ──
            ("今天G25长深高速", "G25长深高速"),
            ("明天京沪高速", "京沪高速"),
            ("当前G25长深高速", "G25长深高速"),
            ("现在长深高速", "长深高速"),
            ("实时京沪高速", "京沪高速"),
            # ── 车型词截断 ──
            ("G25长深高速大客车", "G25长深高速"),
            ("京沪高速货车", "京沪高速"),
            ("长深高速小客车", "长深高速"),
            ("长深高速摩托车", "长深高速"),
            # ── 后缀剥离 ──
            ("G25长深高速路况怎么样", "G25长深高速"),
            ("京沪高速路况如何", "京沪高速"),
            ("长深高速堵不堵", "长深高速"),
            ("长深高速堵吗", "长深高速"),
            ("长深高速拥堵吗", "长深高速拥"),
            ("长深高速通畅吗", "长深高速"),
            ("长深高速是否拥堵", "长深高速"),
            ("长深高速会不会堵", "长深高速"),
            ("长深高速限行吗", "长深高速"),
            ("长深高速管制", "长深高速"),
            ("长深高速封闭", "长深高速"),
            # ── 内嵌词替换 ──
            ("长深高速哪条路", "长深高速"),
            ("长深高速哪个路段", "长深高速"),
            ("长深高速车流量", "长深高速"),
            ("长深高速那边", "长深高速"),
            # ── 全量规整 ──
            (
                "今天G25长深高速大客车路况怎么样",
                "G25长深高速",
            ),
        ],
    )
    def test_normalize_traffic_target(self, raw_message: str, expected: str) -> None:
        """路况查询目标应正确剥离时间词、车型词、后缀和内嵌词。"""
        assert normalize_traffic_target(raw_message) == expected


class TestNormalizeTrafficRoadCandidate:
    """道路候选词规整覆盖。"""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            # ── 正常道路名 ──
            ("G25长深高速", "G25长深高速"),
            ("京沪高速", "京沪高速"),
            ("长深高速", "长深高速"),
            ("绕城高速", "绕城高速"),
            ("环线高速", "环线高速"),
            # ── 请求前缀剥离 ──
            ("请帮我查G25长深高速", "G25长深高速"),
            ("帮我看京沪高速", "京沪高速"),
            ("查一下长深高速", "长深高速"),
            ("看一下长深高速", "长深高速"),
            # ── 泛化占位词过滤 ──
            ("高速", None),
            ("高速路", None),
            ("高速公路", None),
            ("所在高速", "所在高速"),  # 不在过滤列表
            ("哪条高速", None),
            ("哪条路", None),
            ("路况", None),
            ("实时路况", None),
            # ── 收费站名不含道路编号则过滤 ──
            ("杭州收费站", None),
        ],
    )
    def test_normalize_traffic_road_candidate(self, value: str, expected: str | None) -> None:
        """道路候选词应正确规整或过滤。"""
        result = normalize_traffic_road_candidate(
            value,
            looks_like_road_code=_FAKE_LOOKS_LIKE_ROAD_CODE,
        )
        assert result == expected


class TestHasExplicitReportIntent:
    """路网报表意图识别覆盖。"""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("全省路况报表", True),
            ("全网路况汇总", True),
            ("路网总体情况", True),
            ("高速路况对比", True),
            ("杭州路况怎么样", False),
            ("G25长深高速堵不堵", False),
            ("今天天气如何", False),
        ],
    )
    def test_has_explicit_report_intent(self, message: str, expected: bool) -> None:
        """报表关键词检测应正确识别路网报表意图。"""
        assert (
            has_explicit_report_intent(
                message,
                report_intent_keywords=_REPORT_INTENT_KEYWORDS,
            )
            == expected
        )
