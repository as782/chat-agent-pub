"""Planner query intent policy 单元测试。"""

from __future__ import annotations

from re import compile as re_compile

from app.agent.knowledge_support_catalog import KnowledgeSupportMatch
from app.agent.planning.query_intent_policy import (
    QueryIntentPolicyCallbacks,
    QueryIntentPolicyConfig,
    has_direct_traffic_target,
    infer_answer_focus,
    infer_traffic_focus,
    looks_like_od_fee_or_free_query,
    looks_like_od_policy_query,
    looks_like_od_toll_query,
    looks_like_traffic_status_query,
    normalize_expression_text,
    resolve_general_tool_name,
)


class _FakeTrafficContext:
    def __init__(self, *, toll_station: str | None = None, direction: str | None = None) -> None:
        self.toll_station = toll_station
        self.direction = direction


def _build_config() -> QueryIntentPolicyConfig:
    return QueryIntentPolicyConfig(
        time_query_keywords=("当前时间", "现在几点", "时间"),
        calculation_keywords=("计算", "算一下"),
        traffic_status_hard_keywords=("路况", "堵不堵", "拥堵", "管制"),
        od_toll_query_keywords=("收费多少", "通行费", "过路费"),
        od_policy_intent_keywords=("免费", "收费", "政策", "规定", "绿通"),
        od_policy_subject_keywords=("农机", "收割机", "鲜花", "鲜活农产品"),
        direct_traffic_target_keywords=(
            "收费站",
            "收费口",
            "进口",
            "出口",
            "枢纽",
            "互通",
            "服务区",
            "隧道",
            "路段",
        ),
        direct_traffic_alias_pattern=re_compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,8}高(?:速)?"),
        side_location_pattern=re_compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,12}[东西南北]"),
    )


def _build_callbacks(**overrides) -> QueryIntentPolicyCallbacks:
    defaults = {
        "extract_explicit_road_targets": lambda message: ["G25"] if "G25" in message else [],
        "normalize_traffic_target": lambda message: (
            message.replace("今天", "").replace("堵不堵", "").strip()
        ),
        "infer_traffic_context": lambda message, normalized_target, explicit_roads: (
            _FakeTrafficContext(toll_station="南庄兜收费站")
            if "收费站" in message
            else _FakeTrafficContext(direction="杭州方向" if "方向" in message else None)
        ),
        "looks_like_soft_traffic_status_query": lambda message: any(
            keyword in message for keyword in ("怎么样", "正常吗", "天气")
        ),
        "looks_like_od_query": lambda message: (
            "到" in message or "去" in message or "回" in message
        ),
        "normalize_traffic_road_candidate": lambda value: value if value else None,
        "looks_like_generic_highway_report_query": lambda message: message == "请提供高速实时路况",
        "looks_like_explicit_route_query": lambda message: (
            "怎么走" in message or "哪条路最快" in message
        ),
        "looks_like_toll_station_attribution_query": lambda message: "在哪条高速" in message,
        "match_knowledge_support_query": lambda message: (
            KnowledgeSupportMatch(
                name="etc_invoice",
                query_type="service_process",
                focus="业务办理与处置流程",
                keywords=("高速发票", "电子发票"),
            )
            if "发票" in message
            else None
        ),
        "infer_od_policy_subject": lambda message: "收割机" if "收割机" in message else None,
        "looks_like_traffic_query_v1": lambda message: message == "G25今天堵不堵",
    }
    defaults.update(overrides)
    return QueryIntentPolicyCallbacks(**defaults)


def test_query_intent_policy_resolves_general_tool_name() -> None:
    config = _build_config()

    assert resolve_general_tool_name("现在几点", config=config) == "current_datetime"
    assert resolve_general_tool_name("1＋2=", config=config) == "calculator"


def test_query_intent_policy_detects_direct_traffic_target_and_status_query() -> None:
    callbacks = _build_callbacks()
    config = _build_config()

    assert (
        has_direct_traffic_target("南庄兜收费站进口正常吗", callbacks=callbacks, config=config)
        is True
    )
    assert (
        looks_like_traffic_status_query("G25今天堵不堵", callbacks=callbacks, config=config) is True
    )


def test_query_intent_policy_detects_od_toll_and_policy_queries() -> None:
    callbacks = _build_callbacks()
    config = _build_config()

    assert (
        looks_like_od_toll_query(
            "杭州到宁波收费多少",
            looks_like_od_query=callbacks.looks_like_od_query,
            config=config,
        )
        is True
    )
    assert (
        looks_like_od_fee_or_free_query(
            "收割机从杭州到宁波免费吗",
            looks_like_od_query=callbacks.looks_like_od_query,
        )
        is True
    )
    assert (
        looks_like_od_policy_query(
            "收割机从杭州到宁波免费吗",
            looks_like_od_query=callbacks.looks_like_od_query,
            config=config,
        )
        is True
    )


def test_query_intent_policy_infers_focuses() -> None:
    callbacks = _build_callbacks()
    config = _build_config()

    assert (
        infer_traffic_focus(
            "佛堂收费站在哪条高速",
            looks_like_toll_station_attribution_query=callbacks.looks_like_toll_station_attribution_query,
        )
        == "road_attribution"
    )
    assert (
        infer_answer_focus(
            "高速发票怎么开",
            "policy",
            callbacks=callbacks,
            config=config,
        )
        == "业务办理与处置流程"
    )
    assert (
        infer_answer_focus(
            "收割机从杭州到宁波免费吗",
            "route_planning",
            callbacks=callbacks,
            config=config,
        )
        == "政策资格判断与路线收费说明"
    )


def test_query_intent_policy_normalizes_expression_text() -> None:
    assert normalize_expression_text("（1＋2）×3？") == "(1+2)*3"
