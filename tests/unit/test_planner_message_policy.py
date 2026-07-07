"""Planner 输入消息构造策略单元测试。"""

from __future__ import annotations

from app.agent.planning.planner_message_policy import build_planner_messages


def test_build_planner_messages_uses_trimmed_latest_user_message() -> None:
    messages = build_planner_messages(
        latest_user_message="  杭州到宁波怎么走  ",
        planner_prompt="system prompt",
        planner_json_output_prompt="json prompt",
    )

    assert len(messages) == 2
    assert messages[0].role == "system"
    assert messages[0].content == "system prompt\n\njson prompt"
    assert messages[1].role == "user"
    assert (
        messages[1].content
        == "请根据下面的用户问题生成分类与执行计划。\nlatest_user_message: 杭州到宁波怎么走"
    )
