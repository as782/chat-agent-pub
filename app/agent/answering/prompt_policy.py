"""AnswerNode 提示词选择与回答焦点策略。"""

from __future__ import annotations

from app.agent.answer_prompts import (
    COMPOSITE_ANSWER_PROMPT,
    GENERAL_ANSWER_PROMPT,
    NETWORK_REPORT_SUMMARY_PROMPT,
    POLICY_SUMMARY_PROMPT,
    ROUTE_SUMMARY_PROMPT,
    SERVICE_SUMMARY_PROMPT,
    TRAFFIC_SUMMARY_PROMPT,
)
from app.agent.brief_answer_prompts import (
    BRIEF_COMPOSITE_ANSWER_PROMPT,
    BRIEF_GENERAL_ANSWER_PROMPT,
    BRIEF_POLICY_SUMMARY_PROMPT,
    BRIEF_ROUTE_SUMMARY_PROMPT,
    BRIEF_SERVICE_SUMMARY_PROMPT,
    BRIEF_TRAFFIC_SUMMARY_PROMPT,
)
from app.agent.state import (
    AgentState,
    ExecutorResult,
    coerce_executor_result,
    get_execution_step,
)
from app.agent.tool_traffic_intent import looks_like_traffic_query_v1

_PROMPT_NAME_BY_CATEGORY = {
    "composite": "COMPOSITE_ANSWER_PROMPT",
    "policy": "POLICY_SUMMARY_PROMPT",
    "route_planning": "ROUTE_SUMMARY_PROMPT",
    "traffic_status": "TRAFFIC_SUMMARY_PROMPT",
    "service_area": "SERVICE_SUMMARY_PROMPT",
    "network_report": "NETWORK_REPORT_SUMMARY_PROMPT",
    "general": "GENERAL_ANSWER_PROMPT",
}
_BRIEF_PROMPT_NAME_BY_CATEGORY = {
    "composite": "BRIEF_COMPOSITE_ANSWER_PROMPT",
    "policy": "BRIEF_POLICY_SUMMARY_PROMPT",
    "route_planning": "BRIEF_ROUTE_SUMMARY_PROMPT",
    "traffic_status": "BRIEF_TRAFFIC_SUMMARY_PROMPT",
    "service_area": "BRIEF_SERVICE_SUMMARY_PROMPT",
    "general": "BRIEF_GENERAL_ANSWER_PROMPT",
}
_SERVICE_KEYWORDS = (
    "服务区",
    "充电桩",
    "充电",
    "加油",
    "休息区",
    "配套",
    "快充",
    "快充",
)
_POLICY_KEYWORDS = (
    "政策",
    "规则",
    "标准",
    "制度",
    "口径",
    "收费",
    "绿通",
    "免费",
)
_TOLL_KEYWORDS = (
    "过路费",
    "通行费",
    "收费",
    "免收费",
    "高速费",
    "费率",
    "免费时段",
    "节假日",
    "出口时间",
    "入口时间",
)
_ROUTE_KEYWORDS = (
    "怎么走",
    "如何走",
    "路线",
    "路线路",
    "导航",
    "出行方案",
)
_REPORT_KEYWORDS = (
    "报表",
    "汇总",
    "对比",
    "全省",
    "全网",
    "路网",
    "总体情况",
)


def resolve_answer_instruction(state: AgentState) -> str:
    """根据主分类选择最终回答阶段提示词。"""

    brief_answer = should_use_brief_answer_prompt(state)
    if should_use_composite_prompt(state):
        return build_composite_answer_instruction(
            state,
            brief_answer=brief_answer,
        )

    category = resolve_answer_topic(state)
    if category == "network_report":
        return NETWORK_REPORT_SUMMARY_PROMPT
    if brief_answer:
        if category == "policy":
            return BRIEF_POLICY_SUMMARY_PROMPT
        if category == "route_planning" or should_use_route_summary_prompt(state):
            return build_route_answer_instruction(state, brief_answer=True)
        if category == "traffic_status":
            return BRIEF_TRAFFIC_SUMMARY_PROMPT
        if category == "service_area":
            return BRIEF_SERVICE_SUMMARY_PROMPT
        return BRIEF_GENERAL_ANSWER_PROMPT
    if category == "policy":
        return POLICY_SUMMARY_PROMPT
    if category == "route_planning" or should_use_route_summary_prompt(state):
        return build_route_answer_instruction(state)
    if category == "traffic_status":
        return TRAFFIC_SUMMARY_PROMPT
    if category == "service_area":
        return SERVICE_SUMMARY_PROMPT
    return GENERAL_ANSWER_PROMPT


def resolve_answer_prompt_name(state: AgentState) -> str:
    """返回当前状态对应的 prompt 常量名。"""

    brief_answer = should_use_brief_answer_prompt(state)
    if should_use_composite_prompt(state):
        return "BRIEF_COMPOSITE_ANSWER_PROMPT" if brief_answer else "COMPOSITE_ANSWER_PROMPT"

    category = resolve_answer_topic(state)
    if category == "network_report":
        return "NETWORK_REPORT_SUMMARY_PROMPT"
    if brief_answer:
        if category == "route_planning" or should_use_route_summary_prompt(state):
            return "BRIEF_ROUTE_SUMMARY_PROMPT"
        return _BRIEF_PROMPT_NAME_BY_CATEGORY.get(category, "BRIEF_GENERAL_ANSWER_PROMPT")
    if category == "route_planning" or should_use_route_summary_prompt(state):
        return "ROUTE_SUMMARY_PROMPT"
    return _PROMPT_NAME_BY_CATEGORY.get(category, "GENERAL_ANSWER_PROMPT")


def should_use_brief_answer_prompt(state: AgentState) -> bool:
    return bool(state.get("brief_answer", True))


def resolve_answer_topic(state: AgentState) -> str:
    """结合原始问题和已完成执行结果，选择最合适的回答模板。"""

    normalized_message = str(state.get("latest_user_message", "")).strip()
    executed_executors = collect_executed_executors(state, include_answer=True)

    if "report" in executed_executors or looks_like_report_query(normalized_message):
        return "network_report"
    if "rag" in executed_executors:
        return "policy"
    if "traffic" in executed_executors or looks_like_traffic_query(normalized_message):
        return "traffic_status"
    if "service" in executed_executors or looks_like_service_query(normalized_message):
        return "service_area"
    if looks_like_policy_query(normalized_message):
        return "policy"
    if "route" in executed_executors or looks_like_route_query(normalized_message):
        return "route_planning"

    category = str(state.get("primary_category", "general"))
    if category in _PROMPT_NAME_BY_CATEGORY:
        return category
    return "general"


def should_use_composite_prompt(state: AgentState) -> bool:
    """复合查询优先走综合模板，而不是回落到单一分类模板。"""

    executed_executors = collect_executed_executors(state)
    if len(executed_executors) >= 2:
        return True

    execution_plan = state.get("execution_plan")
    if isinstance(execution_plan, object) and hasattr(execution_plan, "steps"):
        planned_executors = {
            step.executor
            for step in execution_plan.steps
            if step.executor != "answer"
        }
        if len(planned_executors) >= 2:
            return True

    return False


def collect_executed_executors(
    state: AgentState,
    *,
    include_answer: bool = False,
) -> set[str]:
    """收集当前状态中已执行的 executor。"""

    step_results = state.get("step_results", {})
    executed_executors: set[str] = set()
    if isinstance(step_results, dict):
        for step_id, result in step_results.items():
            if not isinstance(step_id, str):
                continue
            normalized_result = coerce_executor_result(step_id, result)
            if normalized_result is None:
                continue
            if not include_answer and normalized_result.executor == "answer":
                continue
            executed_executors.add(normalized_result.executor)
    return executed_executors


def build_composite_answer_instruction(
    state: AgentState,
    *,
    brief_answer: bool = False,
) -> str:
    """构造复合能力回答的最终提示词。"""

    focus = resolve_planner_focus(state) or resolve_answer_focus(state)
    executed_executors = sorted(collect_executed_executors(state))

    instruction_parts = [
        BRIEF_COMPOSITE_ANSWER_PROMPT if brief_answer else COMPOSITE_ANSWER_PROMPT
    ]
    if focus:
        instruction_parts.append(f"本轮回答焦点：{focus}")
    if executed_executors:
        instruction_parts.append(
            "本轮已完成能力："
            + "、".join(executed_executors)
            + "。请优先综合这些结果，不要只围绕其中一个模块作答。"
        )
    if should_apply_route_policy_fee_guardrail(
        state,
        focus=focus,
        executed_executors=executed_executors,
    ):
        instruction_parts.append(
            "当路线结果和政策资格问题同时出现时，先判断是否满足政策性免费或优惠条件，再使用路线结果。"
            "路线工具返回的费用默认只代表普通路径收费参考，不能直接当作联合收割机、绿通、集装箱优惠、"
            "抢险救灾等政策对象的最终应缴费用。若当前证据缺少作业证、预约、车型、装载、任务资格或其他"
            "关键条件，要明确说明条件尚未核实，并把路线费用表述为“普通收费参考”；只有在知识结果已经明确"
            "表明适用或不适用相关减免政策时，才能给出确定收费结论。"
        )
    return "\n\n".join(instruction_parts)


def build_route_answer_instruction(
    state: AgentState,
    *,
    brief_answer: bool = False,
) -> str:
    """根据当前问题和 planner focus 生成 route summary 指令。"""

    focus = resolve_route_summary_focus(state) or resolve_planner_focus(state)
    prompt = BRIEF_ROUTE_SUMMARY_PROMPT if brief_answer else ROUTE_SUMMARY_PROMPT
    return prompt.format(focus=focus or "未提供")


def looks_like_service_query(message: str) -> bool:
    return any(keyword in message for keyword in _SERVICE_KEYWORDS)


def looks_like_policy_query(message: str) -> bool:
    return any(keyword in message for keyword in _POLICY_KEYWORDS)


def looks_like_report_query(message: str) -> bool:
    return any(keyword in message for keyword in _REPORT_KEYWORDS)


def resolve_planner_focus(state: AgentState) -> str | None:
    """读取 planner 为当前 answer 步骤写入的 metadata.focus。"""

    current_step_id = state.get("current_step_id")
    if isinstance(current_step_id, str):
        current_step = get_execution_step(state, step_id=current_step_id)
        focus = extract_step_focus(current_step)
        if focus:
            return focus

    answer_step = get_execution_step(state, executor="answer")
    return extract_step_focus(answer_step)


def resolve_route_summary_focus(state: AgentState) -> str | None:
    """优先根据用户当前问题和已执行上下文推断 route summary 的焦点。"""

    message = str(state.get("latest_user_message", "")).strip()
    executed_executors = collect_executed_executors(state)
    execution_plan = state.get("execution_plan")
    planned_executors: set[str] = set()
    if isinstance(execution_plan, object) and hasattr(execution_plan, "steps"):
        planned_executors = {
            step.executor
            for step in execution_plan.steps
            if step.executor != "answer"
        }
    has_route_context = "route" in executed_executors or "route" in planned_executors

    if any(keyword in message for keyword in _TOLL_KEYWORDS):
        return "收费判断。优先回答是否收费、免费时间窗口、按什么时间规则判定，以及还缺哪些条件。"
    if has_route_context:
        if looks_like_route_query(message):
            return "路线推荐与关键路况。优先按“推荐路线 -> 预计时长 -> 关键路况 -> 口述式总结”组织回答。"
        return "路况与管制。优先给整体通行判断，再补充关键路段、收费站、匝道和必要的路线补充。"
    if looks_like_traffic_query(message):
        return "路况与管制。"
    if looks_like_service_query(message):
        return "服务区设施。优先回答是否有充电桩、主要配套和繁忙程度。"
    if looks_like_policy_query(message):
        return "政策规则。优先回答适用范围、判断依据、关键条件和限制。"
    if looks_like_report_query(message):
        return "路网汇总。优先概括整体态势、变化重点和需要关注的路段。"
    if looks_like_route_query(message):
        return "出行方案。优先回答推荐路线、预计时长和关键提醒。"
    return None


def should_use_route_summary_prompt(state: AgentState) -> bool:
    """只要本轮已经有 route 步骤，就优先使用路线回答模板。"""

    step_results = state.get("step_results", {})
    if not isinstance(step_results, dict):
        return False

    for result in step_results.values():
        if isinstance(result, ExecutorResult) and result.executor == "route":
            return True
    return False


def extract_step_focus(step: object) -> str | None:
    if step is None:
        return None

    metadata = getattr(step, "metadata", None)
    if not isinstance(metadata, dict):
        return None

    focus = metadata.get("focus")
    if isinstance(focus, str):
        stripped_focus = focus.strip()
        if stripped_focus:
            return stripped_focus
    return None


def should_apply_route_policy_fee_guardrail(
    state: AgentState,
    *,
    focus: str | None,
    executed_executors: list[str],
) -> bool:
    """判断是否需要追加路线+政策收费防误导护栏。"""

    if not {"route", "rag"}.issubset(set(executed_executors)):
        execution_plan = state.get("execution_plan")
        if not (isinstance(execution_plan, object) and hasattr(execution_plan, "steps")):
            return False
        planned_executors = {
            step.executor
            for step in execution_plan.steps
            if step.executor != "answer"
        }
        if not {"route", "rag"}.issubset(planned_executors):
            return False

    message = str(state.get("latest_user_message", "")).strip()
    if not any(
        keyword in message
        for keyword in ("收费", "过路费", "通行费", "免费", "多少钱", "多少费用", "费用")
    ):
        return False

    normalized_focus = (focus or "").strip()
    if any(keyword in normalized_focus for keyword in ("政策", "资格", "免费", "收费")):
        return True

    return any(keyword in message for keyword in ("政策", "规定", "要求", "绿通", "免费通行"))


def has_route_and_traffic_context(state: AgentState) -> bool:
    """判断当前执行上下文是否同时包含 route 与 traffic。"""

    executors = collect_executed_executors(state)
    if {"route", "traffic"}.issubset(executors):
        return True

    execution_plan = state.get("execution_plan")
    if isinstance(execution_plan, object) and hasattr(execution_plan, "steps"):
        planned_executors = {
            step.executor
            for step in execution_plan.steps
            if step.executor != "answer"
        }
        return {"route", "traffic"}.issubset(planned_executors)
    return False


def resolve_answer_focus(state: AgentState) -> str:
    """推断当前回答应优先聚焦的业务维度。"""

    message = str(state.get("latest_user_message", "")).strip()
    executed_executors = collect_executed_executors(state)
    execution_plan = state.get("execution_plan")
    planned_executors: set[str] = set()
    if isinstance(execution_plan, object) and hasattr(execution_plan, "steps"):
        planned_executors = {
            step.executor
            for step in execution_plan.steps
            if step.executor != "answer"
        }
    has_route_context = "route" in executed_executors or "route" in planned_executors

    if any(keyword in message for keyword in _TOLL_KEYWORDS):
        return "收费判断。优先回答是否收费、免费时间窗口、按什么时间规则判定，以及还缺哪些条件。"
    if has_route_context:
        if looks_like_route_query(message):
            return "路线推荐与关键路况。优先按“推荐路线 -> 预计时长 -> 关键路况 -> 口述式总结”组织回答。"
        return "路况与管制。优先给整体通行判断，再补充关键路段、收费站、匝道和必要的路线补充。"
    if looks_like_route_query(message):
        return "出行方案。优先回答推荐路线、预计时长和关键提醒。"
    if looks_like_traffic_query(message):
        return "路况与管制。"
    if looks_like_service_query(message):
        return "服务区设施。优先回答是否有充电桩、主要配套和繁忙程度。"
    if looks_like_policy_query(message):
        return "政策规则。优先回答适用范围、判断依据、关键条件和限制。"
    if looks_like_report_query(message):
        return "路网汇总。优先概括整体态势、变化重点和需要关注的路段。"
    if looks_like_route_query(message):
        return "出行方案。优先回答推荐路线、预计时长和关键提醒。"
    return "综合结论。优先直接回答用户问题，再补充最关键的支撑信息。"


def looks_like_traffic_query(message: str) -> bool:
    return looks_like_traffic_query_v1(message)


def looks_like_route_query(message: str) -> bool:
    route_keywords = _ROUTE_KEYWORDS + (
        "最快",
        "推荐",
        "走哪条",
        "哪条高速",
        "怎么开",
    )
    return any(keyword in message for keyword in route_keywords)
