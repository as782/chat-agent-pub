from __future__ import annotations

from app.agent.planning.clarification_policy import should_ignore_llm_clarification


def test_should_ignore_llm_clarification_for_policy_scope_subject_query() -> None:
    assert (
        should_ignore_llm_clarification(
            latest_user_message="鲜花可以走绿通吗",
            primary_category="policy",
            looks_like_od_policy_query=lambda message: False,
            infer_policy_subject=lambda message: "鲜花",
            looks_like_green_channel_free_query=lambda message, subject: True,
            looks_like_od_query=lambda message: False,
            policy_scope_keywords=("绿通", "绿色通道"),
        )
        is True
    )


def test_should_ignore_llm_clarification_for_od_policy_query() -> None:
    assert (
        should_ignore_llm_clarification(
            latest_user_message="收割机从杭州到宁波要交多少费用",
            primary_category="policy",
            looks_like_od_policy_query=lambda message: True,
            infer_policy_subject=lambda message: None,
            looks_like_green_channel_free_query=lambda message, subject: False,
            looks_like_od_query=lambda message: True,
            policy_scope_keywords=("绿通",),
        )
        is True
    )


def test_should_ignore_llm_clarification_for_route_and_traffic_od_queries() -> None:
    assert (
        should_ignore_llm_clarification(
            latest_user_message="杭州到宁波堵不堵",
            primary_category="traffic_status",
            looks_like_od_policy_query=lambda message: False,
            infer_policy_subject=lambda message: None,
            looks_like_green_channel_free_query=lambda message, subject: False,
            looks_like_od_query=lambda message: True,
            policy_scope_keywords=("绿通",),
        )
        is True
    )
    assert (
        should_ignore_llm_clarification(
            latest_user_message="全省高速汇总",
            primary_category="network_report",
            looks_like_od_policy_query=lambda message: False,
            infer_policy_subject=lambda message: None,
            looks_like_green_channel_free_query=lambda message, subject: False,
            looks_like_od_query=lambda message: False,
            policy_scope_keywords=("绿通",),
        )
        is False
    )
