"""Planner policy query 策略单元测试。"""

from __future__ import annotations

from re import compile as re_compile

from app.agent.knowledge_support_catalog import KnowledgeSupportMatch
from app.agent.planning.policy_query_policy import (
    PolicyQueryPolicyCallbacks,
    PolicyQueryPolicyConfig,
    infer_od_policy_subject,
    infer_policy_focus,
    infer_policy_keywords,
    infer_policy_query_type,
    infer_policy_subject,
    looks_like_green_channel_free_query,
)


def _build_callbacks(**overrides) -> PolicyQueryPolicyCallbacks:
    defaults = {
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
        "looks_like_od_policy_query": lambda message: "到" in message and "免费" in message,
        "looks_like_od_fee_or_free_query": lambda message: "免费" in message or "收费" in message,
        "deduplicate_strings": lambda values: list(dict.fromkeys(values)),
    }
    defaults.update(overrides)
    return PolicyQueryPolicyCallbacks(**defaults)


def _build_config() -> PolicyQueryPolicyConfig:
    return PolicyQueryPolicyConfig(
        od_route_patterns=(
            re_compile(
                r"(?:从)?(?P<origin>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
                r"(?P<connector>到|至|前往|去往|往|去|回)"
                r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
            ),
        ),
        od_policy_subject_prefixes=(
            "请问",
            "咨询",
            "我想问",
            "我用",
            "用",
            "我开",
            "开",
        ),
        od_policy_generic_subjects=("我", "车", "车辆", "高速"),
    )


def test_infer_policy_subject_and_query_type_for_scope_question() -> None:
    callbacks = _build_callbacks()

    assert infer_policy_subject("鲜花可以走绿通吗") == "鲜花"
    assert infer_policy_query_type("鲜花可以走绿通吗", callbacks=callbacks) == "policy_scope_check"


def test_infer_policy_keywords_prefers_subject_expansion() -> None:
    keywords = infer_policy_keywords(
        "鲜玉米可以走绿通吗",
        callbacks=_build_callbacks(),
        config=_build_config(),
    )

    assert keywords == [
        "鲜玉米",
        "鲜玉米 绿通",
        "鲜玉米 鲜活农产品",
        "鲜玉米 鲜活农产品目录",
    ]


def test_infer_policy_focus_prefers_knowledge_support_catalog() -> None:
    focus = infer_policy_focus(
        "高速发票怎么开",
        callbacks=_build_callbacks(),
        config=_build_config(),
    )

    assert focus == "业务办理与处置流程"


def test_infer_od_policy_subject_extracts_vehicle_before_od_pair() -> None:
    subject = infer_od_policy_subject(
        "收割机从杭州到宁波免费吗",
        callbacks=_build_callbacks(),
        config=_build_config(),
    )

    assert subject == "收割机"


def test_looks_like_green_channel_free_query_rejects_non_scope_case() -> None:
    assert looks_like_green_channel_free_query("甲鱼能免费吗", subject="甲鱼") is True
    assert looks_like_green_channel_free_query("高速拖车免费吗", subject="高速拖车") is False
