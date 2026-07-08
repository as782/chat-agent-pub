"""Planner steps 规整与重建判定策略。"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.core.state import ExecutionStep, ExecutorType, ProblemCategory

_VALID_EXECUTORS: set[ExecutorType] = {
    "answer",
    "rag",
    "mcp",
    "tool",
    "route",
    "traffic",
    "service",
    "report",
}


def coerce_steps(
    value: object,
    *,
    latest_user_message: str,
    primary_category: ProblemCategory,
    enrich_step_metadata: Callable[[ExecutorType, dict[str, object]], dict[str, object]],
) -> list[ExecutionStep]:
    """把 LLM 输出的 steps 规整为统一步骤对象。"""

    if not isinstance(value, list):
        return []

    steps: list[ExecutionStep] = []
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            continue

        executor = coerce_executor(item.get("executor"))
        if executor is None:
            continue

        step_id = item.get("step_id")
        goal = item.get("goal")
        if not isinstance(step_id, str) or not step_id:
            step_id = f"{executor}_{index}"
        if not isinstance(goal, str) or not goal.strip():
            goal = f"执行 {executor} 步骤"

        depends_on = item.get("depends_on")
        normalized_depends_on = (
            [dependency for dependency in depends_on if isinstance(dependency, str)]
            if isinstance(depends_on, list)
            else []
        )
        metadata = item.get("metadata")
        normalized_metadata = metadata if isinstance(metadata, dict) else {}
        normalized_metadata = enrich_step_metadata(executor, normalized_metadata)

        steps.append(
            ExecutionStep(
                step_id=step_id,
                executor=executor,
                goal=goal,
                depends_on=normalized_depends_on,
                can_run_in_parallel=coerce_bool(item.get("can_run_in_parallel")),
                metadata=normalized_metadata,
            )
        )

    if not steps:
        return []

    if all(step.executor != "answer" for step in steps):
        answer_dependencies = [step.step_id for step in steps]
        steps.append(
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="根据已有执行结果生成最终回答",
                depends_on=answer_dependencies,
            )
        )
        return steps

    upstream_step_ids = [step.step_id for step in steps if step.executor != "answer"]
    normalized_steps: list[ExecutionStep] = []
    for step in steps:
        if step.executor != "answer":
            normalized_steps.append(step)
            continue
        normalized_dependencies = list(step.depends_on)
        for dependency in upstream_step_ids:
            if dependency not in normalized_dependencies:
                normalized_dependencies.append(dependency)
        normalized_steps.append(
            ExecutionStep(
                step_id=step.step_id,
                executor=step.executor,
                goal=step.goal,
                depends_on=normalized_dependencies,
                can_run_in_parallel=step.can_run_in_parallel,
                metadata=dict(step.metadata),
            )
        )
    return normalized_steps


def extract_step_metadata(
    steps: list[ExecutionStep],
    *,
    executor: ExecutorType,
) -> dict[str, object] | None:
    """提取某个 executor 的原始 metadata，便于重建时继承。"""

    for step in steps:
        if step.executor == executor and step.metadata:
            return dict(step.metadata)
    return None


def coerce_executor(value: object) -> ExecutorType | None:
    """校验并规范化执行器类型。"""

    if isinstance(value, str) and value in _VALID_EXECUTORS:
        return value
    return None


def coerce_bool(value: object) -> bool:
    """把常见布尔表达规整为 bool。"""

    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return False


def should_rebuild_steps_for_primary_category(
    *,
    steps: list[ExecutionStep],
    primary_category: ProblemCategory,
    latest_user_message: str,
    looks_like_od_policy_query: Callable[[str], bool],
) -> bool:
    """当 LLM steps 与纠偏后的主分类明显冲突时，回退到稳定规则计划。"""

    if not steps:
        return False

    planned_executors = {step.executor for step in steps if step.executor != "answer"}
    if primary_category == "policy":
        return "rag" not in planned_executors
    if primary_category == "route_planning":
        if looks_like_od_policy_query(latest_user_message):
            return planned_executors != {"route", "rag"}
        return planned_executors != {"route"}
    if not planned_executors:
        return False
    if primary_category == "traffic_status":
        return "report" in planned_executors or "traffic" not in planned_executors
    if primary_category == "service_area":
        return "service" not in planned_executors
    if primary_category == "network_report":
        return planned_executors != {"report"}
    if primary_category == "general":
        return any(
            executor in planned_executors
            for executor in {"rag", "route", "traffic", "service", "report"}
        )
    return False
