from __future__ import annotations

from app.agent.planning.step_metadata_facade import (
    PlannerStepMetadataFacade,
    build_planner_service_step_metadata_facade,
    build_planner_step_metadata_facade,
)


def test_planner_step_metadata_facade_merges_missing_fields_only() -> None:
    facade = PlannerStepMetadataFacade(
        infer_step_metadata=lambda **kwargs: {
            "origin": "杭州",
            "destination": "宁波",
            "query": "杭州到宁波怎么走",
        },
        normalize_traffic_metadata=lambda **kwargs: kwargs["metadata"],
    )

    metadata = facade.enrich_step_metadata(
        executor="route",
        metadata={"origin": "绍兴", "destination": "", "query": None},
        latest_user_message="杭州到宁波怎么走",
        primary_category="route_planning",
    )

    assert metadata == {
        "origin": "绍兴",
        "destination": "宁波",
        "query": "杭州到宁波怎么走",
    }


def test_planner_step_metadata_facade_keeps_policy_scope_check_semantics() -> None:
    facade = PlannerStepMetadataFacade(
        infer_step_metadata=lambda **kwargs: {
            "query_type": "policy_scope_check",
            "keywords": ["鲜花", "鲜花 绿通"],
            "subject": "鲜花",
            "focus": "政策资格判断",
        },
        normalize_traffic_metadata=lambda **kwargs: kwargs["metadata"],
    )

    metadata = facade.enrich_step_metadata(
        executor="rag",
        metadata={"query_type": "policy_interpretation", "keywords": ["绿通"], "focus": ""},
        latest_user_message="鲜花可以走绿通吗",
        primary_category="policy",
    )

    assert metadata["query_type"] == "policy_scope_check"
    assert metadata["subject"] == "鲜花"
    assert metadata["keywords"] == ["鲜花", "鲜花 绿通"]
    assert metadata["focus"] == "政策资格判断"


def test_planner_step_metadata_facade_normalizes_traffic_metadata_after_merge() -> None:
    captured_calls: list[dict[str, object]] = []
    facade = PlannerStepMetadataFacade(
        infer_step_metadata=lambda **kwargs: {
            "road": "沪昆高速",
            "target": "杭州方向",
        },
        normalize_traffic_metadata=lambda **kwargs: (
            captured_calls.append(kwargs)
            or {
                **kwargs["metadata"],
                "road": "G60",
                "road_code": "G60",
            }
        ),
    )

    metadata = facade.enrich_step_metadata(
        executor="traffic",
        metadata={"query": "沪杭高速沪向车道全部畅通吗？"},
        latest_user_message="沪杭高速沪向车道全部畅通吗？",
        primary_category="traffic_status",
    )

    assert captured_calls == [
        {
            "metadata": {
                "query": "沪杭高速沪向车道全部畅通吗？",
                "road": "沪昆高速",
                "target": "杭州方向",
            },
            "latest_user_message": "沪杭高速沪向车道全部畅通吗？",
        }
    ]
    assert metadata["road"] == "G60"
    assert metadata["road_code"] == "G60"


def test_build_planner_step_metadata_facade_wires_injected_callables() -> None:
    calls: list[dict[str, object]] = []
    facade = build_planner_step_metadata_facade(
        infer_step_metadata=lambda **kwargs: (
            calls.append({"kind": "infer", **kwargs}) or {"query": kwargs["latest_user_message"]}
        ),
        normalize_traffic_metadata=lambda **kwargs: (
            calls.append({"kind": "normalize", **kwargs}) or kwargs["metadata"]
        ),
    )

    metadata = facade.enrich_step_metadata(
        executor="traffic",
        metadata={},
        latest_user_message="G60堵不堵",
        primary_category="traffic_status",
    )

    assert metadata == {"query": "G60堵不堵"}
    assert calls == [
        {
            "kind": "infer",
            "executor": "traffic",
            "latest_user_message": "G60堵不堵",
            "primary_category": "traffic_status",
        },
        {
            "kind": "normalize",
            "metadata": {"query": "G60堵不堵"},
            "latest_user_message": "G60堵不堵",
        },
    ]


def test_build_planner_service_step_metadata_facade_reads_service_class_methods() -> None:
    class _FakePlannerService:
        _extract_od_pair = staticmethod(lambda message: {"origin": "杭州", "destination": "宁波"})
        _infer_travel_mode = staticmethod(lambda message: "driving")
        _normalize_traffic_target = staticmethod(lambda message: message)
        _extract_explicit_road_targets = staticmethod(lambda message: ["G60"])
        _infer_time_range = staticmethod(lambda message: "today")
        _infer_traffic_focus = staticmethod(lambda message: "congestion")
        _infer_service_keyword = staticmethod(lambda message: "杭州东服务区")
        _infer_service_facility_type = staticmethod(lambda message: "charging")
        _strip_query_prefix = staticmethod(lambda message: message)
        _infer_policy_query_type = staticmethod(lambda message: "policy_interpretation")
        _infer_policy_keywords = staticmethod(lambda message: ["高速过路费"])
        _infer_policy_subject = staticmethod(lambda message: None)
        _infer_od_policy_subject = staticmethod(lambda message: "鲜花")
        _infer_policy_focus = staticmethod(lambda message: "政策资格判断")
        _infer_report_scope = staticmethod(lambda message: "network")
        _infer_report_compare_mode = staticmethod(lambda message: "compare")
        _resolve_general_tool_name = staticmethod(lambda message: "calculator")
        _infer_answer_focus = staticmethod(lambda message, category: "summary")
        _looks_like_od_query = staticmethod(lambda message: True)

    facade = build_planner_service_step_metadata_facade(
        service_cls=_FakePlannerService,
        normalize_traffic_metadata=lambda **kwargs: kwargs["metadata"],
    )

    metadata = facade.infer_step_metadata(
        executor="route",
        latest_user_message="杭州到宁波怎么走",
        primary_category="route_planning",
    )

    assert metadata["origin"] == "杭州"
    assert metadata["destination"] == "宁波"
    assert metadata["travel_mode"] == "driving"
