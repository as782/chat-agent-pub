"""知识上下文装配。

负责将各类上下文（路线、路况、服务区、知识库、MCP 等）组装为 system 消息。
"""

from __future__ import annotations

from app.agent.prompts import MEMORY_SUMMARY_PROMPT_PREFIX
from app.clients.llm_client import LlmInputMessage


def build_internal_system_messages(
    *,
    answer_instruction: str | None,
    current_datetime_context: str | None,
    executor_results_context: str | None,
    memory_summary: str | None,
    knowledge_context: str | None,
    route_context: str | None,
    mcp_context: str | None,
    traffic_context: str | None,
    service_context: str | None,
    report_context: str | None,
) -> list[LlmInputMessage]:
    """构造内部注入的 system 消息。"""
    system_messages: list[LlmInputMessage] = []
    if answer_instruction:
        system_messages.append(LlmInputMessage(role="system", content=answer_instruction))
    if current_datetime_context:
        system_messages.append(LlmInputMessage(role="system", content=current_datetime_context))
    if executor_results_context:
        system_messages.append(
            LlmInputMessage(role="system", content=executor_results_context)
        )
    if memory_summary:
        system_messages.append(
            LlmInputMessage(
                role="system",
                content=f"{MEMORY_SUMMARY_PROMPT_PREFIX}{memory_summary}",
            )
        )
    if knowledge_context:
        system_messages.append(LlmInputMessage(role="system", content=knowledge_context))
    if route_context:
        system_messages.append(LlmInputMessage(role="system", content=route_context))
    if mcp_context:
        system_messages.append(LlmInputMessage(role="system", content=mcp_context))
    if traffic_context:
        system_messages.append(LlmInputMessage(role="system", content=traffic_context))
    if service_context:
        system_messages.append(LlmInputMessage(role="system", content=service_context))
    if report_context:
        system_messages.append(LlmInputMessage(role="system", content=report_context))
    return system_messages
