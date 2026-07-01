from __future__ import annotations

from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.planner_callback_factory import (
    build_execution_plan_finalization_callbacks,
    build_llm_plan_assembly_callbacks,
    build_planner_coerce_steps,
    build_planner_execution_plan_finalization_callbacks,
    build_planner_llm_plan_assembly_callbacks,
    build_planner_should_ignore_llm_clarification,
    build_planner_should_rebuild_steps_for_primary_category,
    build_planner_step_building_callbacks,
    build_planner_step_metadata_inference_callbacks,
    build_planner_steps,
    build_primary_category_policy_callbacks,
    build_query_intent_policy_callbacks,
    build_step_building_callbacks,
    build_step_metadata_inference_callbacks,
)
from app.agent.state import ExecutionStep


def test_build_primary_category_policy_callbacks_keeps_subject_keyword_signature() -> None:
    calls: list[tuple[str, str]] = []
    callbacks = build_primary_category_policy_callbacks(
        extract_explicit_road_targets=lambda message: [],
        looks_like_od_query=lambda message: False,
        has_direct_traffic_target=lambda message: False,
        looks_like_traffic_status_query=lambda message: False,
        infer_policy_subject=lambda message: None,
        looks_like_green_channel_free_query=(
            lambda message, subject: calls.append((message, subject)) or True
        ),
        looks_like_knowledge_support_query=lambda message: False,
        looks_like_explicit_route_query=lambda message: False,
        looks_like_od_toll_query=lambda message: False,
        looks_like_od_policy_query=lambda message: False,
        should_force_multi_road_traffic=lambda message: False,
        resolve_general_tool_name=lambda message: None,
    )

    assert callbacks.looks_like_green_channel_free_query("鲜花可以走绿通吗", "鲜花") is True
    assert calls == [("鲜花可以走绿通吗", "鲜花")]


def test_build_query_intent_policy_callbacks_wraps_infer_traffic_context_keyword_args() -> None:
    calls: list[dict[str, object]] = []
    callbacks = build_query_intent_policy_callbacks(
        extract_explicit_road_targets=lambda message: [],
        normalize_traffic_target=lambda message: message,
        infer_traffic_context=lambda **kwargs: calls.append(kwargs) or {"road": "G60"},
        looks_like_soft_traffic_status_query=lambda message: False,
        looks_like_od_query=lambda message: False,
        normalize_traffic_road_candidate=lambda value: value,
        looks_like_generic_highway_report_query=lambda message: False,
        looks_like_explicit_route_query=lambda message: False,
        looks_like_toll_station_attribution_query=lambda message: False,
        match_knowledge_support_query=lambda message: None,
        infer_od_policy_subject=lambda message: None,
        looks_like_traffic_query_v1=lambda message: False,
    )

    result = callbacks.infer_traffic_context("G60堵吗", "G60堵吗", ["G60"])

    assert result == {"road": "G60"}
    assert calls == [
        {
            "message": "G60堵吗",
            "normalized_target": "G60堵吗",
            "explicit_roads": ["G60"],
        }
    ]


def test_build_llm_plan_assembly_callbacks_and_finalization_callbacks_delegate() -> None:
    llm_callbacks = build_llm_plan_assembly_callbacks(
        extract_answer_metadata=lambda steps: {"focus": "summary"},
        should_rebuild_steps=lambda steps, primary_category, latest_user_message: False,
        build_steps=lambda *args: [],
        enrich_answer_metadata=lambda metadata, latest_user_message, primary_category: metadata,
        should_ignore_llm_clarification=lambda latest_user_message, primary_category: False,
        coerce_bool=bool,
        finalization_callbacks=ExecutionPlanFinalizationCallbacks(
            resolve_execution_mode=lambda steps: "single_step",
            derive_recommended_route=lambda steps, primary_category, has_requested_tools: "answer",
        ),
    )
    finalization_callbacks = build_execution_plan_finalization_callbacks(
        resolve_execution_mode=lambda steps: "multi_step" if len(steps) > 1 else "single_step",
        derive_recommended_route=lambda steps, primary_category, has_requested_tools: "route",
    )

    steps = [
        ExecutionStep(step_id="route_1", executor="route", goal="查询路线"),
        ExecutionStep(step_id="answer_1", executor="answer", goal="回答"),
    ]

    assert llm_callbacks.extract_answer_metadata([]) == {"focus": "summary"}
    assert finalization_callbacks.resolve_execution_mode(steps) == "multi_step"
    assert (
        finalization_callbacks.derive_recommended_route(steps, "route_planning", False)
        == "route"
    )


def test_build_planner_llm_plan_assembly_callbacks_wraps_keyword_only_methods() -> None:
    calls: list[dict[str, object]] = []
    callbacks = build_planner_llm_plan_assembly_callbacks(
        extract_step_metadata=lambda **kwargs: {"focus": kwargs["executor"]},
        should_rebuild_steps_for_primary_category=lambda **kwargs: calls.append(
            {"kind": "rebuild", **kwargs}
        )
        or False,
        build_steps=lambda **kwargs: calls.append({"kind": "build_steps", **kwargs}) or [],
        enrich_step_metadata=lambda **kwargs: calls.append({"kind": "enrich", **kwargs})
        or kwargs["metadata"],
        should_ignore_llm_clarification=lambda **kwargs: calls.append(
            {"kind": "clarification", **kwargs}
        )
        or False,
        coerce_bool=bool,
        finalization_callbacks=ExecutionPlanFinalizationCallbacks(
            resolve_execution_mode=lambda steps: "single_step",
            derive_recommended_route=lambda steps, primary_category, has_requested_tools: "answer",
        ),
    )

    assert callbacks.extract_answer_metadata([]) == {"focus": "answer"}
    assert callbacks.should_rebuild_steps([], "route_planning", "杭州到宁波") is False
    assert callbacks.build_steps("route_planning", False, None, "杭州到宁波", None) == []
    assert (
        callbacks.enrich_answer_metadata({"focus": "summary"}, "杭州到宁波", "route_planning")
        == {"focus": "summary"}
    )
    assert callbacks.should_ignore_llm_clarification("杭州到宁波", "route_planning") is False
    assert calls == [
        {
            "kind": "rebuild",
            "steps": [],
            "primary_category": "route_planning",
            "latest_user_message": "杭州到宁波",
        },
        {
            "kind": "build_steps",
            "primary_category": "route_planning",
            "has_requested_tools": False,
            "general_tool_name": None,
            "latest_user_message": "杭州到宁波",
            "answer_metadata": None,
        },
        {
            "kind": "enrich",
            "executor": "answer",
            "metadata": {"focus": "summary"},
            "latest_user_message": "杭州到宁波",
            "primary_category": "route_planning",
        },
        {
            "kind": "clarification",
            "latest_user_message": "杭州到宁波",
            "primary_category": "route_planning",
        },
    ]


def test_build_planner_execution_plan_finalization_callbacks_wraps_keyword_only_method() -> None:
    calls: list[dict[str, object]] = []
    callbacks = build_planner_execution_plan_finalization_callbacks(
        resolve_execution_mode=lambda steps: "multi_step" if len(steps) > 1 else "single_step",
        derive_recommended_route=lambda **kwargs: calls.append(kwargs) or "route",
    )

    steps = [
        ExecutionStep(step_id="route_1", executor="route", goal="查询路线"),
        ExecutionStep(step_id="answer_1", executor="answer", goal="回答"),
    ]

    assert callbacks.resolve_execution_mode(steps) == "multi_step"
    assert callbacks.derive_recommended_route(steps, "route_planning", False) == "route"
    assert calls == [
        {
            "steps": steps,
            "primary_category": "route_planning",
            "has_requested_tools": False,
        }
    ]


def test_build_step_metadata_inference_callbacks_keeps_all_injected_callables() -> None:
    callbacks = build_step_metadata_inference_callbacks(
        extract_od_pair=lambda message: {"origin": "杭州", "destination": "宁波"},
        infer_travel_mode=lambda message: "driving",
        normalize_traffic_target=lambda message: message,
        extract_explicit_road_targets=lambda message: ["G60"],
        infer_time_range=lambda message: "today",
        infer_traffic_focus=lambda message: "congestion",
        infer_service_keyword=lambda message: "杭州东服务区",
        infer_service_facility_type=lambda message: "charging",
        strip_query_prefix=lambda message: message,
        infer_policy_query_type=lambda message: "policy_interpretation",
        infer_policy_keywords=lambda message: ["高速过路费"],
        infer_policy_subject=lambda message: None,
        infer_od_policy_subject=lambda message: "鲜花",
        infer_policy_focus=lambda message: "政策资格判断",
        infer_report_scope=lambda message: "network",
        infer_report_compare_mode=lambda message: "compare",
        resolve_general_tool_name=lambda message: "calculator",
        infer_answer_focus=lambda message, category: "summary",
        looks_like_od_query=lambda message: True,
    )

    assert callbacks.extract_od_pair("杭州到宁波") == {"origin": "杭州", "destination": "宁波"}
    assert callbacks.resolve_general_tool_name("1+1") == "calculator"
    assert callbacks.infer_answer_focus("杭州到宁波", "route_planning") == "summary"


def test_build_step_building_callbacks_captures_message_and_category() -> None:
    calls: list[dict[str, object]] = []
    callbacks = build_step_building_callbacks(
        enrich_step_metadata=lambda **kwargs: calls.append(kwargs) or kwargs["metadata"],
        latest_user_message="杭州到宁波堵不堵",
        primary_category="traffic_status",
        looks_like_od_query=lambda message: True,
        looks_like_od_policy_query=lambda message: False,
        looks_like_od_toll_query=lambda message: False,
    )

    metadata = callbacks.enrich_step_metadata("traffic", {"query": "杭州到宁波堵不堵"})

    assert metadata == {"query": "杭州到宁波堵不堵"}
    assert calls == [
        {
            "executor": "traffic",
            "metadata": {"query": "杭州到宁波堵不堵"},
            "latest_user_message": "杭州到宁波堵不堵",
            "primary_category": "traffic_status",
        }
    ]


def test_build_planner_step_metadata_inference_callbacks_reads_service_class_methods() -> None:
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

    callbacks = build_planner_step_metadata_inference_callbacks(service_cls=_FakePlannerService)

    assert callbacks.extract_od_pair("杭州到宁波") == {"origin": "杭州", "destination": "宁波"}
    assert callbacks.resolve_general_tool_name("1+1") == "calculator"
    assert callbacks.infer_answer_focus("杭州到宁波", "route_planning") == "summary"


def test_build_planner_step_building_callbacks_reads_service_class_methods() -> None:
    calls: list[dict[str, object]] = []

    class _FakePlannerService:
        _looks_like_od_query = staticmethod(lambda message: True)
        _looks_like_od_policy_query = staticmethod(lambda message: False)
        _looks_like_od_toll_query = staticmethod(lambda message: False)

    callbacks = build_planner_step_building_callbacks(
        enrich_step_metadata=lambda **kwargs: calls.append(kwargs) or kwargs["metadata"],
        latest_user_message="杭州到宁波堵不堵",
        primary_category="traffic_status",
        service_cls=_FakePlannerService,
    )

    metadata = callbacks.enrich_step_metadata("traffic", {"query": "杭州到宁波堵不堵"})

    assert metadata == {"query": "杭州到宁波堵不堵"}
    assert calls == [
        {
            "executor": "traffic",
            "metadata": {"query": "杭州到宁波堵不堵"},
            "latest_user_message": "杭州到宁波堵不堵",
            "primary_category": "traffic_status",
        }
    ]
    assert callbacks.looks_like_od_query("杭州到宁波堵不堵") is True


def test_build_planner_should_ignore_llm_clarification_reads_service_class_methods() -> None:
    calls: list[dict[str, object]] = []

    class _FakePlannerService:
        _looks_like_od_policy_query = staticmethod(lambda message: False)
        _infer_policy_subject = staticmethod(lambda message: "鲜花")
        _looks_like_green_channel_free_query = staticmethod(
            lambda message, subject: calls.append(
                {"message": message, "subject": subject}
            )
            or True
        )
        _looks_like_od_query = staticmethod(lambda message: False)

    should_ignore = build_planner_should_ignore_llm_clarification(
        service_cls=_FakePlannerService,
        policy_scope_keywords=("绿通", "绿色通道"),
    )

    assert should_ignore(
        latest_user_message="鲜花可以走绿通吗",
        primary_category="policy",
    ) is True
    assert calls == [{"message": "鲜花可以走绿通吗", "subject": "鲜花"}]


def test_planner_should_rebuild_steps_reads_service_class_methods() -> None:
    calls: list[str] = []

    class _FakePlannerService:
        _looks_like_od_policy_query = staticmethod(
            lambda message: calls.append(message) or False
        )

    should_rebuild = build_planner_should_rebuild_steps_for_primary_category(
        service_cls=_FakePlannerService,
    )

    assert (
        should_rebuild(
            steps=[ExecutionStep(step_id="answer_1", executor="answer", goal="直接回答")],
            primary_category="route_planning",
            latest_user_message="杭州到宁波怎么走",
        )
        is True
    )
    assert calls == ["杭州到宁波怎么走"]


def test_build_planner_steps_uses_service_class_step_callbacks() -> None:
    calls: list[dict[str, object]] = []

    class _FakePlannerService:
        _looks_like_od_query = staticmethod(lambda message: True)
        _looks_like_od_policy_query = staticmethod(lambda message: False)
        _looks_like_od_toll_query = staticmethod(lambda message: True)

    steps = build_planner_steps(
        primary_category="route_planning",
        has_requested_tools=False,
        general_tool_name=None,
        latest_user_message="杭州到宁波收费多少",
        answer_metadata=None,
        enrich_step_metadata=lambda **kwargs: calls.append(kwargs) or kwargs["metadata"],
        service_cls=_FakePlannerService,
    )

    assert [step.executor for step in steps] == ["route", "answer"]
    assert steps[0].goal == "查询起点到终点的推荐路线与收费信息"
    assert steps[1].goal == "总结路线与收费结果并回答用户"
    assert calls == [
        {
            "executor": "route",
            "metadata": {},
            "latest_user_message": "杭州到宁波收费多少",
            "primary_category": "route_planning",
        }
    ]


def test_build_planner_coerce_steps_wraps_enrich_step_metadata() -> None:
    calls: list[dict[str, object]] = []
    coerce = build_planner_coerce_steps(
        enrich_step_metadata=lambda **kwargs: calls.append(kwargs)
        or {"normalized": True, **kwargs["metadata"]},
    )

    steps = coerce(
        [
            {
                "step_id": "route_1",
                "executor": "route",
                "goal": "查询路线",
                "depends_on": [],
                "can_run_in_parallel": False,
                "metadata": {"query": "杭州到宁波"},
            }
        ],
        latest_user_message="杭州到宁波堵不堵",
        primary_category="route_planning",
    )

    assert [step.executor for step in steps] == ["route", "answer"]
    assert steps[0].metadata == {"normalized": True, "query": "杭州到宁波"}
    assert calls == [
        {
            "executor": "route",
            "metadata": {"query": "杭州到宁波"},
            "latest_user_message": "杭州到宁波堵不堵",
            "primary_category": "route_planning",
        }
    ]
