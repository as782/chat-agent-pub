"""ExecutionPlan 日志序列化策略。"""

from __future__ import annotations

from json import dumps

from app.agent.core.state import ExecutionPlan


def serialize_execution_plan(plan: ExecutionPlan) -> dict[str, object]:
    """将 ExecutionPlan 转换为适合日志记录的结构。"""

    return {
        "primary_category": plan.primary_category,
        "execution_mode": plan.execution_mode,
        "recommended_route": plan.recommended_route,
        "need_clarification": plan.need_clarification,
        "clarification_question": plan.clarification_question,
        "steps": [
            {
                "step_id": step.step_id,
                "executor": step.executor,
                "goal": step.goal,
                "depends_on": list(step.depends_on),
                "can_run_in_parallel": step.can_run_in_parallel,
                "metadata": dict(step.metadata),
            }
            for step in plan.steps
        ],
    }


def format_execution_plan_log(plan: ExecutionPlan) -> str:
    """构造格式化后的 planner 执行计划日志。"""

    return "Planner execution plan:\n" + dumps(
        serialize_execution_plan(plan),
        ensure_ascii=False,
        indent=2,
    )
