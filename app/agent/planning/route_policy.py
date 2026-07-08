"""Planner 推荐路由策略。"""

from __future__ import annotations

from app.agent.core.state import AgentRoute, ExecutionStep, ProblemCategory


def build_recommended_route(
    *,
    primary_category: ProblemCategory,
    has_requested_tools: bool,
) -> AgentRoute:
    """根据主分类给出默认技术路由。"""

    if has_requested_tools:
        return "tool"
    if primary_category == "policy":
        return "ragflow"
    if primary_category == "route_planning":
        return "route"
    if primary_category == "traffic_status":
        return "traffic"
    if primary_category == "service_area":
        return "service"
    if primary_category == "network_report":
        return "report"
    return "answer"


def derive_recommended_route(
    *,
    steps: list[ExecutionStep],
    primary_category: ProblemCategory,
    has_requested_tools: bool,
) -> AgentRoute:
    """根据执行步骤优先推导推荐路由，缺少步骤时回退到主分类映射。"""

    if has_requested_tools:
        return "tool"

    for step in steps:
        if step.executor == "answer":
            continue
        if step.executor == "rag":
            return "ragflow"
        if step.executor in {"route", "traffic", "service", "report", "tool", "mcp"}:
            return step.executor

    return build_recommended_route(
        primary_category=primary_category,
        has_requested_tools=has_requested_tools,
    )
