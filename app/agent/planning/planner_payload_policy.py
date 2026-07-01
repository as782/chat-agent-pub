"""Planner JSON payload 提取策略。"""

from __future__ import annotations

from json import JSONDecodeError, loads
from re import DOTALL, search
from typing import Any


def extract_json_payload(raw_content: str) -> dict[str, Any]:
    """从 LLM 文本结果中提取 JSON 对象。"""

    stripped_content = raw_content.strip()
    fenced_match = search(r"```(?:json)?\s*(\{.*\})\s*```", stripped_content, DOTALL)
    if fenced_match:
        candidate_text = fenced_match.group(1)
    else:
        start_index = stripped_content.find("{")
        end_index = stripped_content.rfind("}")
        if start_index == -1 or end_index == -1 or end_index <= start_index:
            raise ValueError("LLM planner 未返回合法 JSON 对象。")
        candidate_text = stripped_content[start_index : end_index + 1]

    try:
        payload = loads(candidate_text)
    except JSONDecodeError as exception:
        raise ValueError("LLM planner 返回的 JSON 无法解析。") from exception

    if not isinstance(payload, dict):
        raise ValueError("LLM planner 返回结果必须是 JSON 对象。")
    return payload
