from __future__ import annotations

from app.agent.planning.planner_policy_bundle import (
    PlannerStaticPolicyKeywordConfig,
    build_planner_service_static_policy_bundle,
    build_planner_static_policy_bundle,
)


def test_build_planner_static_policy_bundle_assembles_configs_and_callbacks() -> None:
    calls: list[dict[str, object]] = []
    bundle = build_planner_static_policy_bundle(
        extract_explicit_road_targets=lambda message: ["G60"],
        looks_like_od_query=lambda message: True,
        has_direct_traffic_target=lambda message: True,
        looks_like_traffic_status_query=lambda message: True,
        infer_policy_subject=lambda message: "鲜花",
        looks_like_green_channel_free_query=lambda message, subject: (
            calls.append({"kind": "green", "message": message, "subject": subject}) or True
        ),
        looks_like_knowledge_support_query=lambda message: False,
        looks_like_explicit_route_query=lambda message: True,
        looks_like_od_toll_query=lambda message: False,
        looks_like_od_policy_query=lambda message: False,
        should_force_multi_road_traffic=lambda message: False,
        resolve_general_tool_name=lambda message: "calculator",
        match_knowledge_support_query=lambda message: None,
        looks_like_od_fee_or_free_query=lambda message: False,
        deduplicate_strings=lambda values: list(dict.fromkeys(values)),
        normalize_traffic_target=lambda message: message,
        infer_traffic_context=lambda **kwargs: calls.append({"kind": "traffic", **kwargs})
        or {"road": "G60"},
        looks_like_soft_traffic_status_query=lambda message: False,
        normalize_traffic_road_candidate=lambda value: value,
        looks_like_generic_highway_report_query=lambda message: False,
        looks_like_toll_station_attribution_query=lambda message: False,
        infer_od_policy_subject=lambda message: "鲜花",
        looks_like_traffic_query_v1=lambda message: False,
        network_scope_keywords=("全省",),
        network_traffic_keywords=("路况",),
        direct_traffic_target_keywords=("收费站",),
        od_route_patterns=("pattern",),
        od_policy_subject_prefixes=("请问",),
        od_policy_generic_subjects=("车辆",),
        explicit_route_query_keywords=("怎么走",),
        direct_traffic_alias_pattern="alias",
        time_query_keywords=("几点",),
        calculation_keywords=("计算",),
        traffic_status_hard_keywords=("堵车",),
        od_toll_query_keywords=("收费多少",),
        od_policy_intent_keywords=("绿通",),
        od_policy_subject_keywords=("鲜花",),
        side_location_pattern="side",
    )

    assert bundle.primary_category_config.network_scope_keywords == ("全省",)
    assert bundle.policy_query_config.od_policy_subject_prefixes == ("请问",)
    assert bundle.route_helper_config.explicit_route_query_keywords == ("怎么走",)
    assert bundle.query_intent_config.traffic_status_hard_keywords == ("堵车",)
    assert (
        bundle.primary_category_callbacks.looks_like_green_channel_free_query(
            "鲜花可以走绿通吗",
            "鲜花",
        )
        is True
    )
    assert (
        bundle.query_intent_callbacks.infer_traffic_context(
            "G60堵不堵",
            "G60堵不堵",
            ["G60"],
        )
        == {"road": "G60"}
    )
    assert calls == [
        {
            "kind": "green",
            "message": "鲜花可以走绿通吗",
            "subject": "鲜花",
        },
        {
            "kind": "traffic",
            "message": "G60堵不堵",
            "normalized_target": "G60堵不堵",
            "explicit_roads": ["G60"],
        },
    ]


def test_build_planner_service_static_policy_bundle_reads_service_class_methods() -> None:
    calls: list[dict[str, object]] = []

    class _FakePlannerService:
        _extract_explicit_road_targets = staticmethod(lambda message: ["G60"])
        _looks_like_od_query = staticmethod(lambda message: True)
        _has_direct_traffic_target = staticmethod(lambda message: True)
        _looks_like_traffic_status_query = staticmethod(lambda message: True)
        _infer_policy_subject = staticmethod(lambda message: "鲜花")
        _looks_like_green_channel_free_query = staticmethod(
            lambda message, subject: calls.append(
                {"kind": "green", "message": message, "subject": subject}
            )
            or True
        )
        _looks_like_knowledge_support_query = staticmethod(lambda message: False)
        _looks_like_explicit_route_query = staticmethod(lambda message: True)
        _looks_like_od_toll_query = staticmethod(lambda message: False)
        _looks_like_od_policy_query = staticmethod(lambda message: False)
        _should_force_multi_road_traffic = staticmethod(lambda message: False)
        _resolve_general_tool_name = staticmethod(lambda message: "calculator")
        _match_knowledge_support_query = staticmethod(lambda message: None)
        _looks_like_od_fee_or_free_query = staticmethod(lambda message: False)
        _deduplicate_strings = staticmethod(lambda values: list(dict.fromkeys(values)))
        _normalize_traffic_target = staticmethod(lambda message: message)
        _looks_like_soft_traffic_status_query = staticmethod(lambda message: False)
        _normalize_traffic_road_candidate = staticmethod(lambda value: value)
        _looks_like_generic_highway_report_query = staticmethod(lambda message: False)
        _looks_like_toll_station_attribution_query = staticmethod(lambda message: False)
        _infer_od_policy_subject = staticmethod(lambda message: "鲜花")

    keyword_config = PlannerStaticPolicyKeywordConfig(
        network_scope_keywords=("全省",),
        network_traffic_keywords=("路况",),
        direct_traffic_target_keywords=("收费站",),
        od_route_patterns=("pattern",),
        od_policy_subject_prefixes=("请问",),
        od_policy_generic_subjects=("车辆",),
        explicit_route_query_keywords=("怎么走",),
        direct_traffic_alias_pattern="alias",
        time_query_keywords=("几点",),
        calculation_keywords=("计算",),
        traffic_status_hard_keywords=("堵车",),
        od_toll_query_keywords=("收费多少",),
        od_policy_intent_keywords=("绿通",),
        od_policy_subject_keywords=("鲜花",),
        side_location_pattern="side",
    )

    bundle = build_planner_service_static_policy_bundle(
        service_cls=_FakePlannerService,
        infer_traffic_context=lambda **kwargs: calls.append({"kind": "traffic", **kwargs})
        or {"road": "G60"},
        looks_like_traffic_query_v1=lambda message: False,
        keyword_config=keyword_config,
    )

    assert bundle.primary_category_config.network_scope_keywords == ("全省",)
    assert (
        bundle.primary_category_callbacks.looks_like_green_channel_free_query(
            "鲜花可以走绿通吗",
            "鲜花",
        )
        is True
    )
    assert (
        bundle.query_intent_callbacks.infer_traffic_context(
            "G60堵不堵",
            "G60堵不堵",
            ["G60"],
        )
        == {"road": "G60"}
    )
    assert calls == [
        {
            "kind": "green",
            "message": "鲜花可以走绿通吗",
            "subject": "鲜花",
        },
        {
            "kind": "traffic",
            "message": "G60堵不堵",
            "normalized_target": "G60堵不堵",
            "explicit_roads": ["G60"],
        },
    ]
