"""Step metadata, step building, and coerce-steps callback assembly.

Consolidates factory functions for constructing step metadata inference
callbacks, step building callbacks, planner step orchestration, and
step coercion — previously mixed into planner_callback_factory.py.
"""

from __future__ import annotations

from app.agent.planning.step_building_policy import StepBuildingCallbacks, build_steps
from app.agent.planning.step_contract_policy import coerce_steps
from app.agent.planning.step_metadata_inference_policy import StepMetadataInferenceCallbacks
from app.agent.state import ExecutionStep, ProblemCategory


def build_step_metadata_inference_callbacks(
    *,
    extract_od_pair,
    infer_travel_mode,
    normalize_traffic_target,
    extract_explicit_road_targets,
    infer_time_range,
    infer_traffic_focus,
    infer_service_keyword,
    infer_service_facility_type,
    strip_query_prefix,
    infer_policy_query_type,
    infer_policy_keywords,
    infer_policy_subject,
    infer_od_policy_subject,
    infer_policy_focus,
    infer_report_scope,
    infer_report_compare_mode,
    resolve_general_tool_name,
    infer_answer_focus,
    looks_like_od_query,
) -> StepMetadataInferenceCallbacks:
    return StepMetadataInferenceCallbacks(
        extract_od_pair=extract_od_pair,
        infer_travel_mode=infer_travel_mode,
        normalize_traffic_target=normalize_traffic_target,
        extract_explicit_road_targets=extract_explicit_road_targets,
        infer_time_range=infer_time_range,
        infer_traffic_focus=infer_traffic_focus,
        infer_service_keyword=infer_service_keyword,
        infer_service_facility_type=infer_service_facility_type,
        strip_query_prefix=strip_query_prefix,
        infer_policy_query_type=infer_policy_query_type,
        infer_policy_keywords=infer_policy_keywords,
        infer_policy_subject=infer_policy_subject,
        infer_od_policy_subject=infer_od_policy_subject,
        infer_policy_focus=infer_policy_focus,
        infer_report_scope=infer_report_scope,
        infer_report_compare_mode=infer_report_compare_mode,
        resolve_general_tool_name=resolve_general_tool_name,
        infer_answer_focus=infer_answer_focus,
        looks_like_od_query=looks_like_od_query,
    )


def build_planner_step_metadata_inference_callbacks(
    *,
    service_cls,
) -> StepMetadataInferenceCallbacks:
    return build_step_metadata_inference_callbacks(
        extract_od_pair=service_cls._extract_od_pair,
        infer_travel_mode=service_cls._infer_travel_mode,
        normalize_traffic_target=service_cls._normalize_traffic_target,
        extract_explicit_road_targets=service_cls._extract_explicit_road_targets,
        infer_time_range=service_cls._infer_time_range,
        infer_traffic_focus=service_cls._infer_traffic_focus,
        infer_service_keyword=service_cls._infer_service_keyword,
        infer_service_facility_type=service_cls._infer_service_facility_type,
        strip_query_prefix=service_cls._strip_query_prefix,
        infer_policy_query_type=service_cls._infer_policy_query_type,
        infer_policy_keywords=service_cls._infer_policy_keywords,
        infer_policy_subject=service_cls._infer_policy_subject,
        infer_od_policy_subject=service_cls._infer_od_policy_subject,
        infer_policy_focus=service_cls._infer_policy_focus,
        infer_report_scope=service_cls._infer_report_scope,
        infer_report_compare_mode=service_cls._infer_report_compare_mode,
        resolve_general_tool_name=service_cls._resolve_general_tool_name,
        infer_answer_focus=service_cls._infer_answer_focus,
        looks_like_od_query=service_cls._looks_like_od_query,
    )


def build_step_building_callbacks(
    *,
    enrich_step_metadata,
    latest_user_message: str,
    primary_category: ProblemCategory,
    looks_like_od_query,
    looks_like_od_policy_query,
    looks_like_od_toll_query,
) -> StepBuildingCallbacks:
    return StepBuildingCallbacks(
        enrich_step_metadata=lambda executor, metadata: enrich_step_metadata(
            executor=executor,
            metadata=metadata,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
        ),
        looks_like_od_query=looks_like_od_query,
        looks_like_od_policy_query=looks_like_od_policy_query,
        looks_like_od_toll_query=looks_like_od_toll_query,
    )


def build_planner_step_building_callbacks(
    *,
    enrich_step_metadata,
    latest_user_message: str,
    primary_category: ProblemCategory,
    service_cls,
) -> StepBuildingCallbacks:
    return build_step_building_callbacks(
        enrich_step_metadata=enrich_step_metadata,
        latest_user_message=latest_user_message,
        primary_category=primary_category,
        looks_like_od_query=service_cls._looks_like_od_query,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
        looks_like_od_toll_query=service_cls._looks_like_od_toll_query,
    )


def build_planner_steps(
    *,
    primary_category: ProblemCategory,
    has_requested_tools: bool,
    general_tool_name: str | None = None,
    latest_user_message: str = "",
    answer_metadata: dict[str, object] | None = None,
    enrich_step_metadata,
    service_cls,
) -> list[ExecutionStep]:
    return build_steps(
        primary_category=primary_category,
        has_requested_tools=has_requested_tools,
        general_tool_name=general_tool_name,
        latest_user_message=latest_user_message,
        answer_metadata=answer_metadata,
        callbacks=build_planner_step_building_callbacks(
            enrich_step_metadata=enrich_step_metadata,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
            service_cls=service_cls,
        ),
    )


def build_planner_coerce_steps(*, enrich_step_metadata):
    def _coerce(
        value: object,
        *,
        latest_user_message: str = "",
        primary_category: ProblemCategory = "general",
    ) -> list[ExecutionStep]:
        return coerce_steps(
            value,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
            enrich_step_metadata=lambda executor, metadata: enrich_step_metadata(
                executor=executor,
                metadata=metadata,
                latest_user_message=latest_user_message,
                primary_category=primary_category,
            ),
        )
    return _coerce
