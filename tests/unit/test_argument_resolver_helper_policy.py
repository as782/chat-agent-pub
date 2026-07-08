"""ArgumentResolver helper 行为基线。"""

import pytest

from app.agent.argument_resolution.resolver import ArgumentResolver
from app.agent.argument_resolution.route_rules import resolve_route_arguments
from app.agent.argument_resolution.service_rules import (
    extract_named_service_area_candidate,
    infer_service_keyword,
)
from app.agent.argument_resolution.support_rules import (
    extract_reference_answer,
    strip_prefix,
)
from app.clients.llm_client import LlmInputMessage


@pytest.mark.parametrize(
    ("raw_place", "expected_place"),
    [
        ("从杭州", "杭州"),
        ("回宁波", "宁波"),
        ("宁波怎么走最快", "宁波"),
        ("嘉兴不堵", "嘉兴"),
        ("绍兴那条高速", "绍兴"),
        ("金华推荐一下路线", "金华"),
        ("杭州正常通行吗", "杭州"),
        ("衢州怎么样", "衢州"),
        ("台州最快", "台州"),
    ],
)
def test_argument_resolver_clean_route_place_current_behavior(
    raw_place: str,
    expected_place: str,
) -> None:
    """固定当前路线地名清洗规则，便于删除被覆盖旧定义。"""

    assert ArgumentResolver._clean_route_place(raw_place) == expected_place


@pytest.mark.parametrize(
    ("message", "expected_od_pair"),
    [
        ("从杭州到宁波怎么走", {"origin": "杭州", "destination": "宁波"}),
        ("我从杭州去宁波", {"origin": "杭州", "destination": "宁波"}),
        ("杭州到杭州怎么走", None),
        ("杭州收费站到金华正常通行吗？", {"origin": "杭州收费站", "destination": "金华"}),
        ("杭州到宁波那条高速最快", {"origin": "杭州", "destination": "宁波那条高速"}),
        ("从杭州到宁波堵不堵", {"origin": "杭州", "destination": "宁波"}),
    ],
)
def test_argument_resolver_extract_od_pair_current_behavior(
    message: str,
    expected_od_pair: dict[str, str] | None,
) -> None:
    """固定当前 OD 提取规则，便于删除被覆盖旧定义。"""

    assert ArgumentResolver._extract_od_pair(message) == expected_od_pair


def test_route_rule_resolve_route_arguments_current_behavior() -> None:
    result = resolve_route_arguments(
        "从杭州到宁波怎么走",
        category="route_planning",
    )

    assert result.category == "route_planning"
    assert result.arguments["query"] == "从杭州到宁波怎么走"
    assert result.arguments["origin"] == "杭州"
    assert result.arguments["destination"] == "宁波"
    assert result.arguments["travel_mode"] == "auto"


@pytest.mark.parametrize(
    ("message", "expected_target"),
    [
        ("G25今天堵不堵", "G25"),
        ("沪杭高速沪向车道是否畅通", "沪杭高速沪向车道是否畅通"),
        ("雷甸口子大客车限行", "雷甸口子"),
        ("吕塘角枢纽入口情况如何", "吕塘角枢纽入口情况如何"),
        ("杭州到宁波堵不堵", "杭州到宁波"),
        ("杭州方向天气怎么样", "杭州方向天气"),
        ("杭州那边堵不堵", "杭州"),
        ("杭州正常通行吗", "杭州"),
        ("杭州能看一下吗", "杭州"),
        ("杭州哪条路更堵", "杭州哪条路更堵"),
        ("杭州车流量比较大", "杭州车流量比较大"),
        ("杭州畅通吗", "杭州"),
    ],
)
def test_argument_resolver_normalize_traffic_target_current_behavior(
    message: str,
    expected_target: str,
) -> None:
    """固定当前路况目标归一规则，便于删除被覆盖旧定义。"""

    assert ArgumentResolver._normalize_traffic_target(message) == expected_target


@pytest.mark.parametrize(
    ("value", "expected_result"),
    [
        ("", True),
        ("今天", True),
        ("明天", True),
        ("收费", True),
        ("免费", True),
        ("杭州", False),
        ("收费站", False),
        ("服务区", False),
        ("路况", False),
        ("路况今天", False),
    ],
)
def test_argument_resolver_contains_non_place_context_current_behavior(
    value: str,
    expected_result: bool,
) -> None:
    """固定当前非地名过滤规则，便于删除被覆盖旧定义。"""

    assert ArgumentResolver._contains_non_place_context(value) is expected_result


@pytest.mark.parametrize(
    ("message", "expected_arguments"),
    [
        (
            "G25今天堵不堵",
            {
                "query": "G25今天堵不堵",
                "road": "G25",
                "target": "G25",
                "query_intent": "traffic_status",
                "roads": ["G25"],
                "time_range": "today",
            },
        ),
        (
            "从杭州到宁波堵不堵",
            {
                "query": "从杭州到宁波堵不堵",
                "road": "从杭州到宁波",
                "target": "从杭州到宁波",
                "query_intent": "route_based_traffic",
            },
        ),
        (
            "南庄兜收费站进口正常吗",
            {
                "query": "南庄兜收费站进口正常吗",
                "road": "南庄兜收费站进口",
                "target": "南庄兜收费站进口",
                "query_intent": "traffic_status",
                "toll_station": "南庄兜收费站",
            },
        ),
        (
            "雷甸口子大客车限行",
            {
                "query": "雷甸口子大客车限行",
                "road": "雷甸口子",
                "target": "雷甸口子",
                "query_intent": "traffic_status",
            },
        ),
        (
            "traffic: 吕塘角枢纽入口情况如何",
            {
                "query": "吕塘角枢纽入口情况如何",
                "road": "吕塘角枢纽入口情况如何",
                "target": "吕塘角枢纽入口情况如何",
                "query_intent": "traffic_status",
            },
        ),
    ],
)
def test_argument_resolver_resolve_traffic_arguments_current_behavior(
    message: str,
    expected_arguments: dict[str, object],
) -> None:
    """固定当前路况参数提取行为，便于删除被覆盖旧定义。"""

    resolver = ArgumentResolver()

    result = resolver._resolve_traffic_arguments(message, category="traffic_status")

    assert result.category == "traffic_status"
    assert result.arguments == expected_arguments


@pytest.mark.parametrize(
    ("message", "has_od_pair", "expected_candidate"),
    [
        ("衢州服务区状态", False, "衢州服务区"),
        ("龙游服务区充电桩情况", False, "龙游服务区"),
        ("杭州到宁波沿途服务区有充电桩吗", True, None),
    ],
)
def test_service_rule_extract_named_service_area_candidate_current_behavior(
    message: str,
    has_od_pair: bool,
    expected_candidate: str | None,
) -> None:
    """固定当前服务区命名提取规则。"""

    assert (
        extract_named_service_area_candidate(
            message,
            has_od_pair=has_od_pair,
        )
        == expected_candidate
    )


def test_service_rule_infer_service_keyword_current_behavior() -> None:
    """服务区关键词推断应保留核心地名。"""

    assert infer_service_keyword("杭州东服务区充电桩情况怎么样？") == "杭州东 ？"


def test_support_rule_strip_prefix_current_behavior() -> None:
    """前缀剥离规则应保持大小写无关。"""

    assert (
        strip_prefix(
            "knowledge: 高速清障最低标准是什么？",
            prefixes=("知识库:", "knowledge:", "konwledge:"),
        )
        == "高速清障最低标准是什么？"
    )


def test_support_rule_extract_reference_answer_current_behavior() -> None:
    """参考回答提取应返回最近一条 assistant 内容。"""

    messages = [
        LlmInputMessage(role="assistant", content="第一条回答"),
        LlmInputMessage(role="user", content="继续"),
        LlmInputMessage(role="assistant", content="第二条回答"),
    ]

    assert extract_reference_answer(messages) == "第二条回答"
