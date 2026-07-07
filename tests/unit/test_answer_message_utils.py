"""Answer message utils 单元测试。"""

from __future__ import annotations

from langchain_core.messages import AIMessage, ToolMessage

from app.agent.answering.message_utils import (
    extract_message_text,
    extract_reasoning_text,
    normalize_network_report_summary_text,
    normalize_tool_message_content,
    serialize_tool_calls,
    strip_network_report_summary_prefix,
)


def test_extract_message_text_supports_text_parts() -> None:
    message = AIMessage(
        content=[
            {"type": "text", "text": "第一段"},
            {"type": "other", "payload": 1},
            "第二段",
        ]
    )

    assert extract_message_text(message) == "第一段{'type': 'other', 'payload': 1}第二段"


def test_normalize_network_report_summary_text_stops_before_table() -> None:
    text = "AI播报总结：当前路网整体平稳。\n\n| 道路编号 | 高速名称 |\n| --- | --- |"

    assert normalize_network_report_summary_text(text) == "当前路网整体平稳。"
    assert (
        strip_network_report_summary_prefix("播报总结：当前路网整体平稳。") == "当前路网整体平稳。"
    )


def test_extract_reasoning_text_and_serialize_tool_calls() -> None:
    message = AIMessage(
        content="done",
        additional_kwargs={"reasoning_content": "先分析再回答"},
        tool_calls=[
            {
                "id": "call-1",
                "name": "calculator",
                "args": {"expression": "1+1"},
            }
        ],
    )

    assert extract_reasoning_text(message) == "先分析再回答"
    assert serialize_tool_calls(message) == [
        {
            "tool_call_id": "call-1",
            "tool_name": "calculator",
            "arguments": {"expression": "1+1"},
        }
    ]


def test_normalize_tool_message_content_supports_list_payloads() -> None:
    message = ToolMessage(
        content=[
            {"type": "text", "text": "执行结果："},
            {"type": "metadata", "value": 1},
            "完成",
        ],
        tool_call_id="call-1",
        name="calculator",
    )

    assert (
        normalize_tool_message_content(message) == "执行结果：{'type': 'metadata', 'value': 1}完成"
    )
