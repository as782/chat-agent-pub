"""Planner 分类策略单元测试。"""

from __future__ import annotations

from app.agent.planning.primary_category_policy import (
    PlannerClassificationContext,
    PrimaryCategoryPolicyCallbacks,
    PrimaryCategoryPolicyConfig,
    infer_primary_category,
    normalize_primary_category,
    resolve_planner_classification,
)


def _build_callbacks(**overrides) -> PrimaryCategoryPolicyCallbacks:
    defaults = {
        "extract_explicit_road_targets": lambda message: ["G25"] if "G25" in message else [],
        "looks_like_od_query": lambda message: "到" in message,
        "has_direct_traffic_target": lambda message: "G25" in message or "收费站" in message,
        "looks_like_traffic_status_query": lambda message: "堵" in message or "路况" in message,
        "infer_policy_subject": lambda message: "鲜花" if "鲜花" in message else None,
        "looks_like_green_channel_free_query": lambda message, subject: (
            "免费吗" in message and bool(subject)
        ),
        "looks_like_knowledge_support_query": lambda message: "发票" in message,
        "looks_like_explicit_route_query": lambda message: "怎么走" in message,
        "looks_like_od_toll_query": lambda message: "收费" in message and "到" in message,
        "looks_like_od_policy_query": lambda message: "免费吗" in message and "到" in message,
        "should_force_multi_road_traffic": lambda message: "和" in message and "堵" in message,
        "resolve_general_tool_name": lambda message: "calculator" if "1+1" in message else None,
    }
    defaults.update(overrides)
    return PrimaryCategoryPolicyCallbacks(**defaults)


def _build_config() -> PrimaryCategoryPolicyConfig:
    return PrimaryCategoryPolicyConfig(
        network_scope_keywords=("全省", "全路网", "路网"),
        network_traffic_keywords=("路况", "拥堵", "堵"),
        direct_traffic_target_keywords=("收费站", "入口", "出口"),
    )


def test_infer_primary_category_prefers_policy_when_knowledge_support_matches() -> None:
    category = infer_primary_category(
        latest_user_message="高速发票怎么开",
        has_requested_tools=False,
        callbacks=_build_callbacks(),
        config=_build_config(),
    )

    assert category == "policy"


def test_normalize_primary_category_converts_od_traffic_to_route() -> None:
    category = normalize_primary_category(
        latest_user_message="杭州到宁波堵不堵",
        primary_category="traffic_status",
        callbacks=_build_callbacks(),
        config=_build_config(),
    )

    assert category == "route_planning"


def test_resolve_planner_classification_keeps_tool_requests_general() -> None:
    context = resolve_planner_classification(
        latest_user_message="绿通政策是什么",
        requested_tool_names=["calculator"],
        raw_primary_category=None,
        callbacks=_build_callbacks(),
        config=_build_config(),
    )

    assert context == PlannerClassificationContext(
        primary_category="policy",
        general_tool_name=None,
    )


def test_resolve_planner_classification_resolves_general_tool_name() -> None:
    context = resolve_planner_classification(
        latest_user_message="1+1",
        requested_tool_names=[],
        raw_primary_category="general",
        callbacks=_build_callbacks(
            looks_like_od_query=lambda message: False,
            looks_like_traffic_status_query=lambda message: False,
            looks_like_knowledge_support_query=lambda message: False,
        ),
        config=_build_config(),
    )

    assert context == PlannerClassificationContext(
        primary_category="general",
        general_tool_name="calculator",
    )
