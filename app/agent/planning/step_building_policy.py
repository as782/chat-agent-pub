"""Planner 稳定步骤构建策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.agent.core.state import ExecutionStep, ExecutorType, ProblemCategory


@dataclass(frozen=True, slots=True)
class StepBuildingCallbacks:
    """步骤构建依赖的 callback 集。"""

    enrich_step_metadata: Callable[[ExecutorType, dict[str, object]], dict[str, object]]
    looks_like_od_query: Callable[[str], bool]
    looks_like_od_policy_query: Callable[[str], bool]
    looks_like_od_toll_query: Callable[[str], bool]


def _build_executor_step(
    *,
    step_id: str,
    executor: ExecutorType,
    goal: str,
    callbacks: StepBuildingCallbacks,
    metadata: dict[str, object] | None = None,
    depends_on: list[str] | None = None,
) -> ExecutionStep:
    """构建带 metadata 补齐的执行步骤。"""

    return ExecutionStep(
        step_id=step_id,
        executor=executor,
        goal=goal,
        depends_on=depends_on or [],
        metadata=callbacks.enrich_step_metadata(executor, metadata or {}),
    )


def _build_answer_step(
    *,
    goal: str,
    depends_on: list[str] | None = None,
    metadata: dict[str, object] | None = None,
) -> ExecutionStep:
    """构建 answer 步骤。"""

    return ExecutionStep(
        step_id="answer_1",
        executor="answer",
        goal=goal,
        depends_on=depends_on or [],
        metadata=dict(metadata or {}),
    )


def build_steps(
    *,
    primary_category: ProblemCategory,
    has_requested_tools: bool,
    general_tool_name: str | None = None,
    latest_user_message: str = "",
    answer_metadata: dict[str, object] | None = None,
    callbacks: StepBuildingCallbacks,
) -> list[ExecutionStep]:
    """根据稳定规则生成执行步骤。"""

    if has_requested_tools:
        return [
            _build_executor_step(
                step_id="tool_1",
                executor="tool",
                goal="执行用户显式开放的工具",
                callbacks=callbacks,
            ),
            _build_answer_step(
                goal="根据工具结果生成最终回答",
                depends_on=["tool_1"],
            ),
        ]

    if primary_category == "general" and general_tool_name is not None:
        return [
            _build_executor_step(
                step_id="tool_1",
                executor="tool",
                goal=f"调用内置工具 {general_tool_name} 获取结果",
                callbacks=callbacks,
                metadata={"preferred_tool": general_tool_name},
            ),
            _build_answer_step(
                goal="根据工具结果生成最终回答",
                depends_on=["tool_1"],
            ),
        ]

    if primary_category == "policy":
        if callbacks.looks_like_od_query(latest_user_message):
            return [
                _build_executor_step(
                    step_id="route_1",
                    executor="route",
                    goal="查询起点到终点的推荐路线",
                    callbacks=callbacks,
                ),
                _build_executor_step(
                    step_id="rag_1",
                    executor="rag",
                    goal="检索相关政策、收费或通行规则",
                    callbacks=callbacks,
                ),
                _build_answer_step(
                    goal="综合路线和政策结果回答用户",
                    depends_on=["route_1", "rag_1"],
                ),
            ]
        return [
            _build_executor_step(
                step_id="rag_1",
                executor="rag",
                goal="检索知识库中的相关问题知识",
                callbacks=callbacks,
            ),
            _build_answer_step(
                goal="总结知识库的检索结果并回答用户",
                depends_on=["rag_1"],
            ),
        ]

    if primary_category == "route_planning":
        if callbacks.looks_like_od_query(latest_user_message):
            if callbacks.looks_like_od_policy_query(latest_user_message):
                resolved_answer_metadata = callbacks.enrich_step_metadata(
                    "answer",
                    answer_metadata or {},
                )
                return [
                    _build_executor_step(
                        step_id="route_1",
                        executor="route",
                        goal="查询起点到终点的推荐路线与收费信息",
                        callbacks=callbacks,
                    ),
                    _build_executor_step(
                        step_id="rag_1",
                        executor="rag",
                        goal="检索相关免费通行、绿通、装载或通行规则",
                        callbacks=callbacks,
                    ),
                    _build_answer_step(
                        goal="综合路线费用和政策规则回答用户",
                        depends_on=["route_1", "rag_1"],
                        metadata=resolved_answer_metadata,
                    ),
                ]
            route_goal = (
                "查询起点到终点的推荐路线与收费信息"
                if callbacks.looks_like_od_toll_query(latest_user_message)
                else "查询起点到终点的推荐路线"
            )
            answer_goal = (
                "总结路线与收费结果并回答用户"
                if callbacks.looks_like_od_toll_query(latest_user_message)
                else "总结路线结果并回答用户"
            )
        else:
            route_goal = "查询路线规划相关数据"
            answer_goal = "总结路线结果并回答用户"
        return [
            _build_executor_step(
                step_id="route_1",
                executor="route",
                goal=route_goal,
                callbacks=callbacks,
            ),
            _build_answer_step(
                goal=answer_goal,
                depends_on=["route_1"],
            ),
        ]

    if primary_category == "traffic_status":
        return [
            _build_executor_step(
                step_id="traffic_1",
                executor="traffic",
                goal="查询路况或实时交通数据",
                callbacks=callbacks,
            ),
            _build_answer_step(
                goal="总结路况结果并回答用户",
                depends_on=["traffic_1"],
            ),
        ]

    if primary_category == "service_area":
        if callbacks.looks_like_od_query(latest_user_message):
            return [
                _build_executor_step(
                    step_id="route_1",
                    executor="route",
                    goal="规划起点到终点的路线并提取沿途服务区",
                    callbacks=callbacks,
                ),
                _build_executor_step(
                    step_id="service_1",
                    executor="service",
                    goal="查询路线沿线服务区和配套设施",
                    callbacks=callbacks,
                    depends_on=["route_1"],
                ),
                _build_answer_step(
                    goal="总结服务区结果并回答用户",
                    depends_on=["route_1", "service_1"],
                ),
            ]
        return [
            _build_executor_step(
                step_id="service_1",
                executor="service",
                goal="查询服务区、充电桩和商业配套信息",
                callbacks=callbacks,
            ),
            _build_answer_step(
                goal="总结服务区结果并回答用户",
                depends_on=["service_1"],
            ),
        ]

    if primary_category == "network_report":
        return [
            _build_executor_step(
                step_id="report_1",
                executor="report",
                goal="汇总路网报表和整体路况",
                callbacks=callbacks,
            ),
            _build_answer_step(
                goal="总结路网结果并回答用户",
                depends_on=["report_1"],
            ),
        ]

    return [
        _build_answer_step(
            goal="直接回答用户问题",
            metadata=callbacks.enrich_step_metadata("answer", {}),
        )
    ]
