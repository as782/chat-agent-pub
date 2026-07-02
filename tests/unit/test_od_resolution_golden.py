"""Golden tests for OD 解析与路线地名清洗规则。

覆盖 `argument_resolution/route_rules.py` 中 `clean_route_place` 与
`contains_non_place_context` 的关键路径。
"""

from __future__ import annotations

import pytest

from app.agent.argument_resolution.route_rules import (
    clean_route_place,
    contains_non_place_context,
    extract_od_pair,
    infer_travel_mode,
)


class TestCleanRoutePlace:
    """地名清洗规则覆盖 —— 前缀剥离、后缀剥离、回字前缀处理。"""

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            # ── 前缀剥离 ──
            ("从杭州", "杭州"),
            ("我从杭州", "杭州"),
            ("我想从杭州", "杭州"),
            ("想从杭州", "杭州"),
            ("准备从杭州", "杭州"),
            ("打算从杭州", "杭州"),
            ("计划从杭州", "杭州"),
            ("我想杭州", "杭州"),
            ("想杭州", "杭州"),
            # ── 回字前缀 ──
            ("回家", "家"),
            ("回杭州", "杭州"),
            # ── 后缀剥离 ──
            ("杭州怎么走", "杭州"),
            ("杭州怎么去", "杭州"),
            ("杭州如何走", "杭州"),
            ("杭州怎么走不堵", "杭州"),
            ("杭州怎么走最快", "杭州"),
            ("杭州路线", "杭州"),
            ("杭州路况", "杭州"),
            ("杭州堵不堵", "杭州"),
            ("杭州堵吗", "杭州"),
            ("杭州堵车吗", "杭州"),
            ("杭州会不会堵", "杭州"),
            ("杭州推荐路线", "杭州"),
            ("杭州哪条高速不堵", "杭州"),
            ("杭州吗", "杭州"),
            ("杭州？", "杭州"),
            ("杭州?", "杭州"),
            ("杭州怎么样", "杭州"),
            ("杭州咋样", "杭州"),
            ("杭州最快", "杭州"),
            ("杭州正常吗", "杭州"),
            ("杭州正常通行吗", "杭州"),
            # ── 复合前后缀 ──
            ("从杭州怎么走", "杭州"),
            ("我从杭州怎么去", "杭州"),
            ("想从杭州如何走", "杭州"),
            # ── 无需清洗 ──
            ("杭州东站", "杭州东站"),
            ("G25长深高速", "G25长深高速"),
            ("北京", "北京"),
        ],
    )
    def test_clean_route_place(self, raw_value: str, expected: str) -> None:
        """地名清洗应正确剥离口语前后缀。"""
        assert clean_route_place(raw_value) == expected


class TestContainsNonPlaceContext:
    """非地名过滤规则覆盖。"""

    @pytest.mark.parametrize(
        "value",
        [
            "",
            "怎么",
            "如何",
            "哪里",
            "现在",
            "当前",
            "目前",
            "今天",
            "明天",
            "昨天",
            "几点",
            "收费",
            "免费",
        ],
    )
    def test_contains_non_place_context_returns_true_for_non_place_values(
        self, value: str
    ) -> None:
        """泛化占位词应被识别为非地名。"""
        assert contains_non_place_context(value) is True

    @pytest.mark.parametrize(
        "value",
        [
            "杭州",
            "北京",
            "G25长深高速",
            "京沪高速",
            "浙江省杭州市",
        ],
    )
    def test_contains_non_place_context_returns_false_for_place_names(
        self, value: str
    ) -> None:
        """真实地名不应被误判为非地名。"""
        assert contains_non_place_context(value) is False


class TestExtractODPair:
    """起点-终点对提取覆盖。"""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            # ── 标准 OD 格式 ──
            ("从杭州到北京", {"origin": "杭州", "destination": "北京"}),
            ("杭州到北京", {"origin": "杭州", "destination": "北京"}),
            ("杭州至北京", {"origin": "杭州", "destination": "北京"}),
            ("杭州回北京", {"origin": "杭州", "destination": "北京"}),
            ("杭州去北京", {"origin": "杭州", "destination": "北京"}),
            # ── 带前后缀 ──
            ("从杭州到北京怎么走", {"origin": "杭州", "destination": "北京"}),
            ("我想从杭州去北京", {"origin": "杭州", "destination": "北京"}),
            # ── 非 OD 文本 ──
            ("今天天气怎么样", None),
            ("现在路况如何", None),
            # ── 相同起终点 ──
            ("从杭州到杭州", None),
        ],
    )
    def test_extract_od_pair(self, message: str, expected: dict[str, str] | None) -> None:
        """OD 对提取应正确识别或返回 None。"""
        result = extract_od_pair(message)
        assert result == expected


class TestInferTravelMode:
    """出行方式推断覆盖。"""

    @pytest.mark.parametrize(
        ("message", "expected_mode"),
        [
            ("坐公交去杭州", "public_transit"),
            ("坐地铁怎么走", "public_transit"),
            ("轻轨到北京", "public_transit"),
            ("步行去杭州", "walking"),
            ("骑行去杭州", "cycling"),
            ("骑车怎么走", "cycling"),
            ("自行车去杭州", "cycling"),
            ("开车去杭州", "driving"),
            ("驾车怎么走", "driving"),
            ("自驾去杭州", "driving"),
            ("汽车去杭州", "driving"),
            # ── 默认 auto ──
            ("去杭州", "auto"),
            ("杭州到北京怎么走", "auto"),
        ],
    )
    def test_infer_travel_mode(self, message: str, expected_mode: str) -> None:
        """出行方式推断应匹配正确的模式关键词。"""
        assert infer_travel_mode(message) == expected_mode
