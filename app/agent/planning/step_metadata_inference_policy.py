"""Planner 步骤 metadata 推导策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.agent.catalog.facility import load_default_facility_catalog
from app.agent.core.state import ExecutorType, ProblemCategory
from app.agent.route.road_inference import infer_traffic_context


@dataclass(frozen=True, slots=True)
class StepMetadataInferenceCallbacks:
    """步骤 metadata 推导依赖的 callback 集。"""

    extract_od_pair: Callable[[str], dict[str, str] | None]
    infer_travel_mode: Callable[[str], str | None]
    normalize_traffic_target: Callable[[str], str]
    extract_explicit_road_targets: Callable[[str], list[str]]
    infer_time_range: Callable[[str], str | None]
    infer_traffic_focus: Callable[[str], str | None]
    infer_service_keyword: Callable[[str], str | None]
    infer_service_facility_type: Callable[[str], str | None]
    strip_query_prefix: Callable[[str], str]
    infer_policy_query_type: Callable[[str], str]
    infer_policy_keywords: Callable[[str], list[str]]
    infer_policy_subject: Callable[[str], str | None]
    infer_od_policy_subject: Callable[[str], str | None]
    infer_policy_focus: Callable[[str], str | None]
    infer_report_scope: Callable[[str], str | None]
    infer_report_compare_mode: Callable[[str], str | None]
    resolve_general_tool_name: Callable[[str], str | None]
    infer_answer_focus: Callable[[str, ProblemCategory], str | None]
    looks_like_od_query: Callable[[str], bool]


def infer_step_metadata(
    *,
    executor: ExecutorType,
    latest_user_message: str,
    primary_category: ProblemCategory,
    callbacks: StepMetadataInferenceCallbacks,
) -> dict[str, object]:
    """根据 executor 和当前问题推导可执行的 metadata。"""

    normalized_message = latest_user_message.strip()

    if executor == "route":
        metadata: dict[str, object] = {
            "query": normalized_message,
            "query_intent": "route_planning",
        }
        od_pair = callbacks.extract_od_pair(normalized_message)
        if od_pair is not None:
            metadata.update(od_pair)
        travel_mode = callbacks.infer_travel_mode(normalized_message)
        if travel_mode is not None:
            metadata["travel_mode"] = travel_mode
        return metadata

    if executor == "traffic":
        target = callbacks.normalize_traffic_target(normalized_message)
        explicit_roads = callbacks.extract_explicit_road_targets(normalized_message)
        inferred_context = infer_traffic_context(
            message=normalized_message,
            normalized_target=target,
            explicit_roads=explicit_roads,
        )
        metadata = {
            "query": normalized_message,
            "query_intent": (
                "route_based_traffic"
                if callbacks.looks_like_od_query(normalized_message)
                else "traffic_status"
            ),
        }
        if inferred_context.roads:
            metadata["roads"] = list(inferred_context.roads)
        if inferred_context.road is not None:
            metadata["road"] = inferred_context.road
        if inferred_context.target is not None:
            metadata["target"] = inferred_context.target
        if inferred_context.direction is not None:
            metadata["direction"] = inferred_context.direction
        if inferred_context.toll_station is not None:
            metadata["toll_station"] = inferred_context.toll_station
        time_range = callbacks.infer_time_range(normalized_message)
        if time_range is not None:
            metadata["time_range"] = time_range
        focus = callbacks.infer_traffic_focus(normalized_message)
        if focus is not None:
            metadata["focus"] = focus
        return metadata

    if executor == "service":
        metadata = {
            "query": normalized_message,
            "query_intent": "service_lookup",
        }
        catalog = load_default_facility_catalog()
        service_keyword = catalog.best_service_keyword(normalized_message, source="planner")
        if service_keyword is not None:
            metadata["keyword"] = service_keyword
            service_terms = catalog.resolve_service_query_terms(normalized_message)
            if service_terms:
                metadata["service_query_terms"] = service_terms
        keyword = callbacks.infer_service_keyword(normalized_message)
        if keyword is not None and not metadata.get("keyword"):
            metadata["keyword"] = keyword
        facility_type = callbacks.infer_service_facility_type(normalized_message)
        if facility_type is not None:
            metadata["facility_type"] = facility_type
        return metadata

    if executor == "rag":
        query = callbacks.strip_query_prefix(normalized_message)
        metadata = {
            "query": query,
            "query_type": callbacks.infer_policy_query_type(normalized_message),
        }
        keywords = callbacks.infer_policy_keywords(normalized_message)
        if keywords:
            metadata["keywords"] = keywords
        subject = callbacks.infer_policy_subject(normalized_message)
        if subject is None:
            subject = callbacks.infer_od_policy_subject(normalized_message)
        if subject is not None:
            metadata["subject"] = subject
        focus = callbacks.infer_policy_focus(normalized_message)
        if focus is not None:
            metadata["focus"] = focus
        return metadata

    if executor == "report":
        metadata = {
            "query": normalized_message,
            "scope": callbacks.infer_report_scope(normalized_message),
        }
        compare_mode = callbacks.infer_report_compare_mode(normalized_message)
        if compare_mode is not None:
            metadata["compare_mode"] = compare_mode
        return metadata

    if executor in {"tool", "mcp"}:
        preferred_tool = callbacks.resolve_general_tool_name(normalized_message)
        if preferred_tool is not None:
            return {"preferred_tool": preferred_tool}
        return {}

    if executor == "answer":
        focus = callbacks.infer_answer_focus(normalized_message, primary_category)
        if focus is not None:
            return {"focus": focus}
        return {}

    return {}
