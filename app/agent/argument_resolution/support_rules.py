"""Policy / report 参数提取纯规则。"""

from __future__ import annotations

from app.agent.core.state import ProblemCategory, ResolvedArguments
from app.clients.llm_client import LlmInputMessage


def strip_prefix(message: str, *, prefixes: tuple[str, ...]) -> str:
    """去掉显式前缀，保留真正业务查询文本。"""

    stripped_message = message.strip()
    lowered_message = stripped_message.lower()
    for prefix in prefixes:
        if lowered_message.startswith(prefix):
            return stripped_message[len(prefix) :].strip()
    return stripped_message


def extract_reference_answer(input_messages: list[LlmInputMessage]) -> str | None:
    """从显式输入消息中提取最近一条 assistant 内容作为参考答案。"""

    for message in reversed(input_messages):
        if message.role != "assistant":
            continue
        content = message.content.strip()
        if content:
            return content
    return None


def resolve_report_arguments(
    latest_user_message: str,
    *,
    category: ProblemCategory,
    input_messages: list[LlmInputMessage] | None = None,
) -> ResolvedArguments:
    """构建路网报告类结构化参数。"""

    normalized_query = latest_user_message.strip()
    arguments: dict[str, object] = {"query": normalized_query}

    reference_answer = extract_reference_answer(input_messages or [])
    if reference_answer is not None:
        arguments["reference_answer"] = reference_answer

    return ResolvedArguments(category=category, arguments=arguments)


def resolve_policy_arguments(
    latest_user_message: str,
    *,
    category: ProblemCategory,
) -> ResolvedArguments:
    """构建政策问答类结构化参数。"""

    normalized_query = strip_prefix(
        latest_user_message,
        prefixes=("知识库:", "knowledge:", "konwledge:"),
    )
    return ResolvedArguments(category=category, arguments={"query": normalized_query})
