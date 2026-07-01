"""执行计划终裁与 LLM 计划装配的回调工厂。

将 execution-plan finalization、LLM plan assembly 以及
clarification/rebuild 适配器的工厂函数从原 planner_callback_factory.py
中提取到独立模块。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.agent.planning.callbacks._inputs import LlmAssemblyInput, PlannerLlmAssemblyInput
from app.agent.planning.callbacks._protocols import PlannerServiceProtocol
from app.agent.planning.clarification_policy import should_ignore_llm_clarification
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.llm_plan_assembly_policy import LlmPlanAssemblyCallbacks
from app.agent.planning.step_contract_policy import should_rebuild_steps_for_primary_category
from app.agent.state import AgentRoute, ExecutionMode, ExecutionStep, ProblemCategory


def build_execution_plan_finalization_callbacks(
    *,
    resolve_execution_mode: Callable[[list[ExecutionStep]], ExecutionMode],
    derive_recommended_route: Callable[[list[ExecutionStep], ProblemCategory, bool], AgentRoute],
) -> ExecutionPlanFinalizationCallbacks:
    """构建执行计划终裁回调集合。

    Args:
        resolve_execution_mode: 根据步骤列表决定执行模式（parallel / sequential）。
        derive_recommended_route: 根据步骤列表和主分类决定推荐路由。

    Returns:
        ExecutionPlanFinalizationCallbacks: 装配完成的回调集合。
    """
    return ExecutionPlanFinalizationCallbacks(
        resolve_execution_mode=resolve_execution_mode,
        derive_recommended_route=derive_recommended_route,
    )


def build_planner_execution_plan_finalization_callbacks(
    *,
    resolve_execution_mode: Callable[[list[ExecutionStep]], ExecutionMode],
    derive_recommended_route: Callable[..., Any],
) -> ExecutionPlanFinalizationCallbacks:
    """从 PlannerService 风格构建执行计划终裁回调。

    将 derive_recommended_route 的 planner 调用签名（接收
    steps、primary_category、has_requested_tools 三个位置参数）
    适配为 ExecutionPlanFinalizationCallbacks 要求的签名。

    Args:
        resolve_execution_mode: 执行模式解析函数。
        derive_recommended_route: 推荐路由推导函数，planner 风格签名。

    Returns:
        ExecutionPlanFinalizationCallbacks: 装配完成的回调集合。
    """
    return build_execution_plan_finalization_callbacks(
        resolve_execution_mode=resolve_execution_mode,
        derive_recommended_route=lambda steps, primary_category, has_requested_tools: (
            derive_recommended_route(
                steps=steps,
                primary_category=primary_category,
                has_requested_tools=has_requested_tools,
            )
        ),
    )


def build_planner_should_ignore_llm_clarification(
    *,
    service_cls: PlannerServiceProtocol,
    policy_scope_keywords: tuple[str, ...],
) -> Callable[..., bool]:
    """构建"是否跳过 LLM 澄清"判定闭包。

    返回一个闭包，接收 (latest_user_message, primary_category)
    关键字参数，判断当前查询是否应跳过 LLM 澄清步骤。

    Args:
        service_cls: PlannerService 实例。
        policy_scope_keywords: 政策范围关键词元组。

    Returns:
        Callable: 判定闭包，
        签名 (*, latest_user_message, primary_category) -> bool。
    """
    return lambda *, latest_user_message, primary_category: should_ignore_llm_clarification(
        latest_user_message=latest_user_message,
        primary_category=primary_category,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
        infer_policy_subject=service_cls._infer_policy_subject,
        looks_like_green_channel_free_query=lambda message, subject: (
            service_cls._looks_like_green_channel_free_query(message, subject=subject)
        ),
        looks_like_od_query=service_cls._looks_like_od_query,
        policy_scope_keywords=policy_scope_keywords,
    )


def build_planner_should_rebuild_steps_for_primary_category(
    *,
    service_cls: PlannerServiceProtocol,
) -> Callable[..., bool]:
    """构建"是否应为主分类重建步骤"判定闭包。

    返回一个闭包，接收 (steps, primary_category, latest_user_message)
    关键字参数，判断是否需要根据主分类重建执行步骤。

    Args:
        service_cls: PlannerService 实例。

    Returns:
        Callable: 判定闭包，
        签名 (*, steps, primary_category, latest_user_message) -> bool。
    """
    return lambda *, steps, primary_category, latest_user_message="": should_rebuild_steps_for_primary_category(  # noqa: E501
        steps=steps,
        primary_category=primary_category,
        latest_user_message=latest_user_message,
        looks_like_od_policy_query=service_cls._looks_like_od_policy_query,
    )


def build_planner_llm_plan_assembly_callbacks(
    *,
    extract_step_metadata: Callable[..., Any],
    should_rebuild_steps_for_primary_category: Callable[..., Any],
    build_steps: Callable[..., Any],
    enrich_step_metadata: Callable[..., Any],
    should_ignore_llm_clarification: Callable[..., Any],
    coerce_bool: Callable[[object], bool],
    finalization_callbacks: ExecutionPlanFinalizationCallbacks,
) -> LlmPlanAssemblyCallbacks:
    """构建 planner 风格的 LLM 计划装配回调。

    将 planner 中分散的回调函数适配为 LlmPlanAssemblyCallbacks
    要求的签名，是 build_llm_plan_assembly_callbacks 的 planner 适配器。

    Args:
        extract_step_metadata: 步骤元数据提取函数。
        should_rebuild_steps_for_primary_category: 是否重建步骤判定。
        build_steps: 步骤构建函数。
        enrich_step_metadata: 元数据富化函数。
        should_ignore_llm_clarification: 是否跳过澄清判定。
        coerce_bool: 布尔强制转换函数。
        finalization_callbacks: 执行计划终裁回调。

    Returns:
        LlmPlanAssemblyCallbacks: 装配完成的回调集合。
    """
    dto = PlannerLlmAssemblyInput(
        extract_step_metadata=extract_step_metadata,
        should_rebuild_steps_for_primary_category=should_rebuild_steps_for_primary_category,
        build_steps=build_steps,
        enrich_step_metadata=enrich_step_metadata,
        should_ignore_llm_clarification=should_ignore_llm_clarification,
        coerce_bool=coerce_bool,
        finalization_callbacks=finalization_callbacks,
    )
    return _build_planner_llm_assembly_from_dto(dto)


def build_llm_plan_assembly_callbacks(
    *,
    extract_answer_metadata: Callable[[list[ExecutionStep]], dict[str, object] | None],
    should_rebuild_steps: Callable[[list[ExecutionStep], ProblemCategory, str], bool],
    build_steps: Callable[
        [ProblemCategory, bool, str | None, str, dict[str, object] | None],
        list[ExecutionStep],
    ],
    enrich_answer_metadata: Callable[
        [dict[str, object], str, ProblemCategory], dict[str, object],
    ],
    should_ignore_llm_clarification: Callable[[str, ProblemCategory], bool],
    coerce_bool: Callable[[object], bool],
    finalization_callbacks: ExecutionPlanFinalizationCallbacks,
) -> LlmPlanAssemblyCallbacks:
    """构建通用 LLM 计划装配回调集合。

    直接组装 LlmPlanAssemblyCallbacks，不经过 planner 适配。
    适用于需要显式传入所有回调函数的场景。

    Args:
        extract_answer_metadata: 从步骤中提取回答元数据。
        should_rebuild_steps: 判断是否需要重建步骤。
        build_steps: 步骤构建函数。
        enrich_answer_metadata: 回答元数据富化函数。
        should_ignore_llm_clarification: 是否跳过 LLM 澄清判定。
        coerce_bool: 布尔强制转换函数。
        finalization_callbacks: 执行计划终裁回调。

    Returns:
        LlmPlanAssemblyCallbacks: 装配完成的回调集合。
    """
    dto = LlmAssemblyInput(
        extract_answer_metadata=extract_answer_metadata,
        should_rebuild_steps=should_rebuild_steps,
        build_steps=build_steps,
        enrich_answer_metadata=enrich_answer_metadata,
        should_ignore_llm_clarification=should_ignore_llm_clarification,
        coerce_bool=coerce_bool,
        finalization_callbacks=finalization_callbacks,
    )
    return _build_llm_assembly_from_dto(dto)


# ═══════════════════════════════════════════════════════════════════════════════
# 私有：DTO → 策略对象 的实现函数
# ═══════════════════════════════════════════════════════════════════════════════


def _build_planner_llm_assembly_from_dto(
    dto: PlannerLlmAssemblyInput,
) -> LlmPlanAssemblyCallbacks:
    """从 DTO 构建 planner 风格的 LlmPlanAssemblyCallbacks。"""
    return build_llm_plan_assembly_callbacks(
        extract_answer_metadata=lambda steps: dto.extract_step_metadata(
            steps=steps,
            executor="answer",
        ),
        should_rebuild_steps=lambda steps, primary_category, latest_user_message: (
            dto.should_rebuild_steps_for_primary_category(
                steps=steps,
                primary_category=primary_category,
                latest_user_message=latest_user_message,
            )
        ),
        build_steps=lambda primary_category, has_requested_tools, general_tool_name, latest_user_message, answer_metadata: dto.build_steps(  # noqa: E501
                primary_category=primary_category,
                has_requested_tools=has_requested_tools,
                general_tool_name=general_tool_name,
                latest_user_message=latest_user_message,
                answer_metadata=answer_metadata,
        ),
        enrich_answer_metadata=lambda metadata, latest_user_message, primary_category: dto.enrich_step_metadata(  # noqa: E501
            executor="answer",
            metadata=metadata,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
        ),
        should_ignore_llm_clarification=lambda latest_user_message, primary_category: (
            dto.should_ignore_llm_clarification(
                latest_user_message=latest_user_message,
                primary_category=primary_category,
            )
        ),
        coerce_bool=dto.coerce_bool,
        finalization_callbacks=dto.finalization_callbacks,
    )


def _build_llm_assembly_from_dto(
    dto: LlmAssemblyInput,
) -> LlmPlanAssemblyCallbacks:
    """从 DTO 构建通用 LlmPlanAssemblyCallbacks。"""
    return LlmPlanAssemblyCallbacks(
        extract_answer_metadata=dto.extract_answer_metadata,
        should_rebuild_steps=dto.should_rebuild_steps,
        build_steps=dto.build_steps,
        enrich_answer_metadata=dto.enrich_answer_metadata,
        should_ignore_llm_clarification=dto.should_ignore_llm_clarification,
        coerce_bool=dto.coerce_bool,
        finalization_callbacks=dto.finalization_callbacks,
    )
