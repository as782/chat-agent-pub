"""AnswerNode 空结果回退策略。"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from app.agent.answering.prompt_policy import resolve_answer_topic
from app.agent.state import AgentState, ExecutorResult


def build_empty_executor_fallback_message(state: AgentState) -> AIMessage | None:
    """根据已执行结果判断是否需要构建空结果回退回答。"""

    traffic_fallback = build_empty_traffic_fallback_message(state)
    if traffic_fallback is not None:
        return traffic_fallback
    return None


def build_empty_traffic_fallback_message(state: AgentState) -> AIMessage | None:
    """当 traffic 步骤没有命中任何有效结果时，生成稳定的兜底回答。"""

    if resolve_answer_topic(state) != "traffic_status":
        return None

    step_results = state.get("step_results", {})
    if not isinstance(step_results, dict):
        return None

    traffic_result: ExecutorResult | None = None
    for result in step_results.values():
        if isinstance(result, ExecutorResult) and result.executor == "traffic":
            traffic_result = result

    if traffic_result is None:
        return None

    normalized_result = (
        traffic_result.normalized_result
        if isinstance(traffic_result.normalized_result, dict)
        else {}
    )
    if int(normalized_result.get("result_count") or 0) > 0:
        return None
    if int(normalized_result.get("matched_road_count") or 0) > 0:
        return None

    latest_user_message = str(state.get("latest_user_message") or "").strip()
    if not latest_user_message:
        return None

    if looks_like_road_identity_query(latest_user_message):
        content = (
            "暂未查询到该道路的编号或归属信息，无法直接确认。"
            "请提供更标准的道路名称、收费站名称或明确的道路编号后再查询。"
        )
    else:
        content = (
            "暂未查询到相关路况信息。"
            "请提供更标准的道路名称、收费站名称、方向或位置后再查询。"
        )
    return AIMessage(
        content=content,
        response_metadata={"finish_reason": "stop"},
        usage_metadata={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
    )


def looks_like_road_identity_query(message: str) -> bool:
    """判断用户是否在追问道路编号或归属，而不是实时路况。"""

    return any(
        keyword in message
        for keyword in (
            "编号",
            "路号",
            "哪条高速",
            "哪条路",
            "属于哪条高速",
            "在哪条高速",
            "哪条高速上",
            "是哪个高速上的",
            "是在哪条高速上",
        )
    )
