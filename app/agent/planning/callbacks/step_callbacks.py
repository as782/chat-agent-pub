"""步骤元数据推断、步骤构建与步骤强制转换的回调装配。

将 step metadata inference、step building、planner step orchestration
和 coerce-steps 的工厂函数从原 planner_callback_factory.py 中提取
到独立模块。参数超过 5 个的公开函数改为接收 DTO 入参。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.agent.core.state import ExecutionStep, ProblemCategory
from app.agent.planning.callbacks._inputs import PlannerStepsInput, StepMetadataCallbacksInput
from app.agent.planning.callbacks._protocols import PlannerServiceProtocol
from app.agent.planning.step_building_policy import StepBuildingCallbacks, build_steps
from app.agent.planning.step_contract_policy import coerce_steps
from app.agent.planning.step_metadata_inference_policy import StepMetadataInferenceCallbacks


def build_step_metadata_inference_callbacks(
    dto: StepMetadataCallbacksInput,
) -> StepMetadataInferenceCallbacks:
    """构建步骤元数据推断回调集合。

    将 StepMetadataCallbacksInput DTO 中的元数据推断函数装配为
    StepMetadataInferenceCallbacks，供 PlannerService 在执行步骤中推断
    用户消息的元数据。

    Args:
        dto: 包含全部推断函数的输入 DTO，字段包括 extract_od_pair、
            infer_travel_mode、normalize_traffic_target 等 19 个 callable。

    Returns:
        StepMetadataInferenceCallbacks: 装配完成的回调集合。

    Side Effects:
        无。本函数为纯装配，不执行 I/O 或状态变更。
    """
    return StepMetadataInferenceCallbacks(
        extract_od_pair=dto.extract_od_pair,
        infer_travel_mode=dto.infer_travel_mode,
        normalize_traffic_target=dto.normalize_traffic_target,
        extract_explicit_road_targets=dto.extract_explicit_road_targets,
        infer_time_range=dto.infer_time_range,
        infer_traffic_focus=dto.infer_traffic_focus,
        infer_service_keyword=dto.infer_service_keyword,
        infer_service_facility_type=dto.infer_service_facility_type,
        strip_query_prefix=dto.strip_query_prefix,
        infer_policy_query_type=dto.infer_policy_query_type,
        infer_policy_keywords=dto.infer_policy_keywords,
        infer_policy_subject=dto.infer_policy_subject,
        infer_od_policy_subject=dto.infer_od_policy_subject,
        infer_policy_focus=dto.infer_policy_focus,
        infer_report_scope=dto.infer_report_scope,
        infer_report_compare_mode=dto.infer_report_compare_mode,
        resolve_general_tool_name=dto.resolve_general_tool_name,
        infer_answer_focus=dto.infer_answer_focus,
        looks_like_od_query=dto.looks_like_od_query,
    )


def build_planner_step_metadata_inference_callbacks(
    *,
    service_cls: PlannerServiceProtocol,
) -> StepMetadataInferenceCallbacks:
    """从 PlannerService 实例构建步骤元数据推断回调。

    读取 service_cls 上的 _extract_od_pair、_infer_travel_mode 等
    私有方法，组装 StepMetadataCallbacksInput DTO 后委托
    build_step_metadata_inference_callbacks 装配。

    Args:
        service_cls: PlannerService 实例，需实现 PlannerServiceProtocol。

    Returns:
        StepMetadataInferenceCallbacks: 装配完成的回调集合。
    """
    dto = StepMetadataCallbacksInput(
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
    return build_step_metadata_inference_callbacks(dto)


def build_step_building_callbacks(
    *,
    enrich_step_metadata: Callable[..., Any],
    latest_user_message: str,
    primary_category: ProblemCategory,
    looks_like_od_query: Callable[[str], bool],
    looks_like_od_policy_query: Callable[[str], bool],
    looks_like_od_toll_query: Callable[[str], bool],
) -> StepBuildingCallbacks:
    """构建步骤构建回调集合。

    将步骤元数据富化函数和 OD 判定函数装配为 StepBuildingCallbacks。

    Args:
        enrich_step_metadata: 步骤元数据富化函数，签名为
            (executor, metadata, latest_user_message, primary_category) -> None。
        latest_user_message: 最新用户消息文本。
        primary_category: 问题主分类。
        looks_like_od_query: 判断是否为 OD 查询。
        looks_like_od_policy_query: 判断是否为 OD 政策查询。
        looks_like_od_toll_query: 判断是否为 OD 收费查询。

    Returns:
        StepBuildingCallbacks: 装配完成的回调集合。
    """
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
    enrich_step_metadata: Callable[..., Any],
    latest_user_message: str,
    primary_category: ProblemCategory,
    service_cls: PlannerServiceProtocol,
) -> StepBuildingCallbacks:
    """从 PlannerService 实例构建步骤构建回调。

    Args:
        enrich_step_metadata: 步骤元数据富化函数。
        latest_user_message: 最新用户消息文本。
        primary_category: 问题主分类。
        service_cls: PlannerService 实例。

    Returns:
        StepBuildingCallbacks: 装配完成的回调集合。
    """
    return build_step_building_callbacks(
        enrich_step_metadata=enrich_step_metadata,
        latest_user_message=latest_user_message,
        primary_category=primary_category,
        looks_like_od_query=service_cls._looks_like_od_query,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
        looks_like_od_toll_query=service_cls._looks_like_od_toll_query,
    )


def build_planner_steps(
    dto: PlannerStepsInput,
) -> list[ExecutionStep]:
    """构建 planner 执行步骤列表。

    将 PlannerStepsInput DTO 中的问题分类和回调函数传递给
    step_building_policy.build_steps，生成完整的执行步骤。

    Args:
        dto: 包含 primary_category、has_requested_tools、
            general_tool_name、latest_user_message、answer_metadata、
            enrich_step_metadata、service_cls 的输入 DTO。

    Returns:
        list[ExecutionStep]: 生成的执行步骤列表。
    """
    return build_steps(
        primary_category=dto.primary_category,
        has_requested_tools=dto.has_requested_tools,
        general_tool_name=dto.general_tool_name,
        latest_user_message=dto.latest_user_message,
        answer_metadata=dto.answer_metadata,
        callbacks=build_planner_step_building_callbacks(
            enrich_step_metadata=dto.enrich_step_metadata,
            latest_user_message=dto.latest_user_message,
            primary_category=dto.primary_category,
            service_cls=dto.service_cls,
        ),
    )


def build_planner_coerce_steps(
    *,
    enrich_step_metadata: Callable[..., Any],
) -> Callable[..., list[ExecutionStep]]:
    """构建步骤强制转换函数。

    返回一个闭包，将任意值转换为 ExecutionStep 列表。
    闭包接受 (value, *, latest_user_message, primary_category) 关键字参数。

    Args:
        enrich_step_metadata: 步骤元数据富化函数。

    Returns:
        Callable: 步骤强制转换闭包。
    """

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
