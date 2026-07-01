"""Planner JSON payload 提取策略单元测试。"""

from __future__ import annotations

import pytest

from app.agent.planning.planner_payload_policy import extract_json_payload


def test_extract_json_payload_supports_fenced_json() -> None:
    payload = extract_json_payload(
        """
        ```json
        {"primary_category": "general"}
        ```
        """
    )

    assert payload == {"primary_category": "general"}


def test_extract_json_payload_supports_embedded_json_object() -> None:
    payload = extract_json_payload("before {\"primary_category\": \"policy\"} after")

    assert payload == {"primary_category": "policy"}


def test_extract_json_payload_rejects_invalid_json() -> None:
    with pytest.raises(ValueError, match="LLM planner 返回的 JSON 无法解析。"):
        extract_json_payload("{invalid-json}")


def test_extract_json_payload_rejects_non_object_json() -> None:
    with pytest.raises(ValueError, match="LLM planner 未返回合法 JSON 对象。"):
        extract_json_payload("[1,2,3]")
