"""Planner 步骤 metadata inference policy 单元测试。"""

from __future__ import annotations

from app.agent.planning.step_metadata_inference_policy import (
    StepMetadataInferenceCallbacks,
    infer_step_metadata,
)


def _build_callbacks(**overrides):
    defaults = {
        "extract_od_pair": lambda message: (
            {"origin": "杭州", "destination": "宁波"} if "到" in message else None
        ),
        "infer_travel_mode": lambda message: "driving" if "怎么走" in message else None,
        "normalize_traffic_target": lambda message: message,
        "extract_explicit_road_targets": lambda message: ["G25"] if "G25" in message else [],
        "infer_time_range": lambda message: "today" if "今天" in message else None,
        "infer_traffic_focus": lambda message: "congestion" if "堵" in message else None,
        "infer_service_keyword": lambda message: "杭州东服务区" if "服务区" in message else None,
        "infer_service_facility_type": lambda message: "charging" if "充电桩" in message else None,
        "strip_query_prefix": lambda message: message.replace("知识库:", "").strip(),
        "infer_policy_query_type": lambda message: "policy_interpretation",
        "infer_policy_keywords": lambda message: ["高速过路费", "收费规则"],
        "infer_policy_subject": lambda message: None,
        "infer_od_policy_subject": lambda message: "鲜花" if "鲜花" in message else None,
        "infer_policy_focus": lambda message: "业务办理与处置流程",
        "infer_report_scope": lambda message: "network" if "全省" in message else None,
        "infer_report_compare_mode": lambda message: "compare" if "对比" in message else None,
        "resolve_general_tool_name": lambda message: "calculator" if "1+1" in message else None,
        "infer_answer_focus": lambda message, category: f"{category}:总结",
        "looks_like_od_query": lambda message: "到" in message,
    }
    defaults.update(overrides)
    return StepMetadataInferenceCallbacks(**defaults)


def test_infer_step_metadata_builds_route_metadata() -> None:
    metadata = infer_step_metadata(
        executor="route",
        latest_user_message="杭州到宁波怎么走",
        primary_category="route_planning",
        callbacks=_build_callbacks(),
    )

    assert metadata["query"] == "杭州到宁波怎么走"
    assert metadata["query_intent"] == "route_planning"
    assert metadata["origin"] == "杭州"
    assert metadata["destination"] == "宁波"
    assert metadata["travel_mode"] == "driving"


def test_infer_step_metadata_builds_rag_metadata_with_od_subject_fallback() -> None:
    metadata = infer_step_metadata(
        executor="rag",
        latest_user_message="知识库: 鲜花可以走绿通吗",
        primary_category="policy",
        callbacks=_build_callbacks(),
    )

    assert metadata["query"] == "鲜花可以走绿通吗"
    assert metadata["query_type"] == "policy_interpretation"
    assert metadata["subject"] == "鲜花"
    assert metadata["focus"] == "业务办理与处置流程"


def test_infer_step_metadata_builds_report_metadata() -> None:
    metadata = infer_step_metadata(
        executor="report",
        latest_user_message="浙江全省今天路况对比报表",
        primary_category="network_report",
        callbacks=_build_callbacks(),
    )

    assert metadata["query"] == "浙江全省今天路况对比报表"
    assert metadata["scope"] == "network"
    assert metadata["compare_mode"] == "compare"


def test_infer_step_metadata_builds_tool_metadata() -> None:
    metadata = infer_step_metadata(
        executor="tool",
        latest_user_message="请帮我计算 1+1",
        primary_category="general",
        callbacks=_build_callbacks(),
    )

    assert metadata == {"preferred_tool": "calculator"}


def test_infer_step_metadata_builds_answer_metadata() -> None:
    metadata = infer_step_metadata(
        executor="answer",
        latest_user_message="杭州到宁波怎么走",
        primary_category="route_planning",
        callbacks=_build_callbacks(),
    )

    assert metadata == {"focus": "route_planning:总结"}
