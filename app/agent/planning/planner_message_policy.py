"""Planner 输入消息构造策略。"""

from __future__ import annotations

from app.clients.llm_client import LlmInputMessage


def build_planner_messages(
    *,
    latest_user_message: str,
    planner_prompt: str,
    planner_json_output_prompt: str,
) -> list[LlmInputMessage]:
    """构造 planner LLM 的输入消息。"""

    normalized_message = latest_user_message.strip()
    user_prompt_lines = [
        "请根据下面的用户问题生成分类与执行计划。",
        f"latest_user_message: {normalized_message}",
    ]
    return [
        LlmInputMessage(
            role="system",
            content=f"{planner_prompt}\n\n{planner_json_output_prompt}",
        ),
        LlmInputMessage(role="user", content="\n".join(user_prompt_lines)),
    ]
