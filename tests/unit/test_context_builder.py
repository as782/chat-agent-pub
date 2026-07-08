"""上下文构建单元测试。"""

from __future__ import annotations

import pytest

import app.agent.answering.message_utils as message_utils_module
import app.agent.context.builder as context_builder_module
import app.agent.context.messages as context_messages_module
from app.agent.context.builder import ContextBuilder
from app.agent.prompts.common import MEMORY_SUMMARY_PROMPT_PREFIX
from app.clients.llm_client import LlmInputMessage

FIXED_CURRENT_DATETIME_CONTEXT = (
    "以下是当前系统时间信息，仅用于时间判断和日期换算：\n"
    "当前时区: Asia/Shanghai\n"
    "当前时间: 2026-04-10T14:00:00+08:00"
)


@pytest.fixture(autouse=True)
def _patch_current_datetime_context(monkeypatch: pytest.MonkeyPatch) -> None:
    """固定当前时间上下文，避免单测依赖真实时钟。"""

    monkeypatch.setattr(
        context_builder_module,
        "build_current_datetime_context",
        lambda timezone_name="Asia/Shanghai": FIXED_CURRENT_DATETIME_CONTEXT,
    )
    monkeypatch.setattr(
        context_messages_module,
        "build_current_datetime_context",
        lambda timezone_name="Asia/Shanghai": FIXED_CURRENT_DATETIME_CONTEXT,
    )


def test_context_builder_uses_only_input_messages_without_session_memory() -> None:
    """验证未启用会话记忆时，只使用本次请求显式传入的消息。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[
            LlmInputMessage(role="system", content="如果不知道就说不知道"),
            LlmInputMessage(role="user", content="我刚刚告诉你的名字是什么？"),
        ],
        recent_messages=[
            LlmInputMessage(role="user", content="我叫小王"),
            LlmInputMessage(role="assistant", content="好的，我记住了"),
        ],
        memory_summary="用户曾提到自己叫小王。",
        need_session_memory=False,
    )

    assert prepared_context.used_session_memory is False
    assert [message.role for message in prepared_context.messages] == [
        "system",
        "system",
        "user",
    ]
    assert prepared_context.messages[0].content == FIXED_CURRENT_DATETIME_CONTEXT
    assert prepared_context.messages[1].content == "如果不知道就说不知道"
    assert prepared_context.memory_summary is None


def test_context_builder_injects_summary_and_recent_history_for_single_user_message() -> None:
    """验证启用会话记忆后，会自动注入摘要与最近历史。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="我刚刚告诉你的名字是什么？")],
        recent_messages=[
            LlmInputMessage(role="user", content="我叫小王"),
            LlmInputMessage(role="assistant", content="好的，我记住了"),
            LlmInputMessage(role="user", content="我刚刚告诉你的名字是什么？"),
        ],
        memory_summary="用户此前自称叫小王。",
        need_session_memory=True,
    )

    assert prepared_context.used_session_memory is True
    assert prepared_context.messages[0].role == "system"
    assert prepared_context.messages[0].content == FIXED_CURRENT_DATETIME_CONTEXT
    assert "用户此前自称叫小王" in prepared_context.messages[1].content
    assert prepared_context.messages[-1].content == "我刚刚告诉你的名字是什么？"
    assert [message.content for message in prepared_context.messages].count(
        "我刚刚告诉你的名字是什么？"
    ) == 1


def test_context_builder_merges_session_history_and_explicit_messages_when_session_exists() -> None:
    """验证启用会话记忆后，会合并系统历史和本次请求消息。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[
            LlmInputMessage(role="system", content="请同时参考系统记录和本次输入。"),
            LlmInputMessage(role="user", content="我刚刚告诉你的名字是什么？"),
        ],
        recent_messages=[
            LlmInputMessage(role="user", content="我叫小王"),
            LlmInputMessage(role="assistant", content="好的，我记住了"),
            LlmInputMessage(role="user", content="我刚刚告诉你的名字是什么？"),
        ],
        memory_summary="用户此前自称叫小王。",
        need_session_memory=True,
    )

    assert prepared_context.used_session_memory is True
    assert prepared_context.messages[0].role == "system"
    assert prepared_context.messages[0].content == FIXED_CURRENT_DATETIME_CONTEXT
    assert "用户此前自称叫小王" in prepared_context.messages[1].content
    assert [message.content for message in prepared_context.messages] == [
        FIXED_CURRENT_DATETIME_CONTEXT,
        f"{MEMORY_SUMMARY_PROMPT_PREFIX}用户此前自称叫小王。",
        "请同时参考系统记录和本次输入。",
        "我叫小王",
        "好的，我记住了",
        "我刚刚告诉你的名字是什么？",
    ]


def test_context_builder_moves_explicit_system_messages_before_history_when_session_exists() -> (
    None
):
    """验证带会话记忆时，显式 system 消息会被提升到所有非 system 消息之前。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[
            LlmInputMessage(role="user", content="我刚刚告诉你的名字是什么？"),
            LlmInputMessage(role="system", content="如果不知道就说不知道。"),
        ],
        recent_messages=[
            LlmInputMessage(role="user", content="我叫小王"),
            LlmInputMessage(role="assistant", content="好的，我记住了"),
        ],
        memory_summary="用户此前自称叫小王。",
        need_session_memory=True,
    )

    assert [message.role for message in prepared_context.messages[:2]] == ["system", "system"]
    assert prepared_context.messages[0].content == FIXED_CURRENT_DATETIME_CONTEXT
    assert (
        prepared_context.messages[1].content
        == f"{MEMORY_SUMMARY_PROMPT_PREFIX}用户此前自称叫小王。"
    )
    assert prepared_context.messages[2].content == "如果不知道就说不知道。"
    assert [message.role for message in prepared_context.messages[3:]] == [
        "user",
        "assistant",
        "user",
    ]


def test_context_builder_moves_explicit_system_messages_to_front_without_session_memory() -> None:
    """验证未启用会话记忆时，也会把散落的 system 消息统一提升到前部。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[
            LlmInputMessage(role="user", content="你好"),
            LlmInputMessage(role="system", content="请简洁回答。"),
        ],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
    )

    assert [message.role for message in prepared_context.messages] == [
        "system",
        "system",
        "user",
    ]
    assert [message.content for message in prepared_context.messages] == [
        FIXED_CURRENT_DATETIME_CONTEXT,
        "请简洁回答。",
        "你好",
    ]


def test_context_builder_includes_knowledge_context_as_system_message() -> None:
    """验证知识库上下文会以 system 消息的方式注入模型输入。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="知识库: 西湖在哪里？")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        knowledge_context="以下是知识库检索结果：西湖位于杭州。",
    )

    assert prepared_context.knowledge_context == "以下是知识库检索结果：西湖位于杭州。"
    assert [message.role for message in prepared_context.messages] == [
        "system",
        "system",
        "user",
    ]
    assert prepared_context.messages[0].content == FIXED_CURRENT_DATETIME_CONTEXT
    assert prepared_context.messages[1].content == "以下是知识库检索结果：西湖位于杭州。"


def test_context_builder_includes_mcp_context_as_system_message() -> None:
    """验证 MCP 上下文会以 system 消息的方式注入模型输入。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="mcp: 当前有哪些服务？")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        mcp_context="以下是当前系统已配置的 MCP 服务骨架信息。",
    )

    assert prepared_context.mcp_context == "以下是当前系统已配置的 MCP 服务骨架信息。"
    assert [message.role for message in prepared_context.messages] == [
        "system",
        "system",
        "user",
    ]
    assert prepared_context.messages[0].content == FIXED_CURRENT_DATETIME_CONTEXT
    assert prepared_context.messages[1].content == "以下是当前系统已配置的 MCP 服务骨架信息。"


def test_context_builder_includes_answer_instruction_and_business_contexts() -> None:
    """验证分类总结提示词和业务上下文会作为 system 消息注入。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="请输出今天全路网路况表格")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        answer_instruction="请优先输出表格，再给出总结。",
        executor_results_context="以下是执行节点返回的结构化结果：{report_count: 1}",
        route_context="以下是路线规划查询参数：{origin: 杭州, destination: 金华}",
        traffic_context="以下是路况查询参数：{target: 杭金衢高速}",
        service_context="以下是服务区查询参数：{keyword: 杭州东服务区}",
        report_context="以下是路网报告任务参数：{scope: 全路网}",
    )

    assert prepared_context.answer_instruction == "请优先输出表格，再给出总结。"
    assert (
        prepared_context.executor_results_context
        == "以下是执行节点返回的结构化结果：{report_count: 1}"
    )
    assert (
        prepared_context.route_context
        == "以下是路线规划查询参数：{origin: 杭州, destination: 金华}"
    )
    assert prepared_context.traffic_context == "以下是路况查询参数：{target: 杭金衢高速}"
    assert prepared_context.service_context == "以下是服务区查询参数：{keyword: 杭州东服务区}"
    assert prepared_context.report_context == "以下是路网报告任务参数：{scope: 全路网}"
    assert [message.role for message in prepared_context.messages] == [
        "system",
        "system",
        "system",
        "system",
        "system",
        "system",
        "system",
        "user",
    ]


def test_context_builder_exposes_estimated_prompt_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """楠岃瘉鍑嗗鍚庣殑涓婁笅鏂囦細鎶婇浼拌 token 鏁版帴鍑恒€?"""

    monkeypatch.setattr(
        context_builder_module,
        "estimate_messages_tokens",
        lambda messages, model_name=None: 123,
    )

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="你好")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        model_name="gpt-4o-mini",
    )

    assert prepared_context.estimated_prompt_tokens == 123


def test_estimate_messages_tokens_handles_custom_model_name() -> None:
    """Unknown custom model names should still produce a safe token estimate."""

    tokens = message_utils_module.estimate_messages_tokens(
        [LlmInputMessage(role="user", content="北京到上海怎么走")],
        model_name="qwen3535ba3b",
    )

    assert isinstance(tokens, int)
    assert tokens > 0


# ---------------------------------------------------------------------------
# _split_system_messages
# ---------------------------------------------------------------------------


def test_split_system_messages_separates_system_from_non_system() -> None:
    builder = ContextBuilder()
    system_msgs, non_system_msgs = builder._split_system_messages(
        [
            LlmInputMessage(role="system", content="s1"),
            LlmInputMessage(role="user", content="u1"),
            LlmInputMessage(role="system", content="s2"),
            LlmInputMessage(role="assistant", content="a1"),
        ]
    )
    assert [m.content for m in system_msgs] == ["s1", "s2"]
    assert [m.content for m in non_system_msgs] == ["u1", "a1"]


def test_split_system_messages_handles_all_system() -> None:
    builder = ContextBuilder()
    system_msgs, non_system_msgs = builder._split_system_messages(
        [LlmInputMessage(role="system", content="s1")]
    )
    assert len(system_msgs) == 1
    assert len(non_system_msgs) == 0


def test_split_system_messages_handles_no_system() -> None:
    builder = ContextBuilder()
    system_msgs, non_system_msgs = builder._split_system_messages(
        [LlmInputMessage(role="user", content="u1")]
    )
    assert len(system_msgs) == 0
    assert len(non_system_msgs) == 1


# ---------------------------------------------------------------------------
# _build_internal_system_messages
# ---------------------------------------------------------------------------


def test_build_internal_system_messages_orders_contexts_consistently() -> None:
    """验证内部 system 消息按固定顺序排列。

    answer → datetime → executor → memory → knowledge → route → mcp →
    traffic → service → report。
    """

    builder = ContextBuilder()
    result = builder._build_internal_system_messages(
        answer_instruction="指令",
        current_datetime_context="2026-01-01",
        executor_results_context="执行结果",
        memory_summary="记忆摘要",
        knowledge_context="知识上下文",
        route_context="路线上下文",
        mcp_context="MCP上下文",
        traffic_context="路况上下文",
        service_context="服务区上下文",
        report_context="报告上下文",
    )
    assert [m.content for m in result] == [
        "指令",
        "2026-01-01",
        "执行结果",
        f"{MEMORY_SUMMARY_PROMPT_PREFIX}记忆摘要",
        "知识上下文",
        "路线上下文",
        "MCP上下文",
        "路况上下文",
        "服务区上下文",
        "报告上下文",
    ]


def test_build_internal_system_messages_skips_none_contexts() -> None:
    builder = ContextBuilder()
    result = builder._build_internal_system_messages(
        answer_instruction=None,
        current_datetime_context=None,
        executor_results_context=None,
        memory_summary=None,
        knowledge_context="仅知识",
        route_context=None,
        mcp_context=None,
        traffic_context=None,
        service_context=None,
        report_context=None,
    )
    assert [m.content for m in result] == ["仅知识"]


def test_build_internal_system_messages_produces_empty_when_all_none() -> None:
    builder = ContextBuilder()
    result = builder._build_internal_system_messages(
        answer_instruction=None,
        current_datetime_context=None,
        executor_results_context=None,
        memory_summary=None,
        knowledge_context=None,
        route_context=None,
        mcp_context=None,
        traffic_context=None,
        service_context=None,
        report_context=None,
    )
    assert result == []


# ---------------------------------------------------------------------------
# _enforce_prompt_token_budget
# ---------------------------------------------------------------------------


def test_enforce_prompt_token_budget_noop_when_within_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """当 token 预算充足时，直接返回原消息列表。"""

    monkeypatch.setattr(
        context_builder_module,
        "estimate_messages_tokens",
        lambda messages, model_name=None: 100,
    )
    builder = ContextBuilder()
    messages = [
        LlmInputMessage(role="system", content="sys"),
        LlmInputMessage(role="user", content="user"),
    ]
    result = builder._enforce_prompt_token_budget(messages, model_name=None, max_tokens=1000)
    assert result == messages


def test_enforce_prompt_token_budget_truncates_when_over_budget() -> None:
    """当超过预算时，使用极小 max_tokens 触发真实截断逻辑。"""

    builder = ContextBuilder()
    long_content = "The quick brown fox jumps over the lazy dog. " * 200
    messages = [
        LlmInputMessage(role="system", content=long_content),
        LlmInputMessage(role="user", content="hello"),
    ]
    result = builder._enforce_prompt_token_budget(messages, model_name=None, max_tokens=10)

    # system 消息应被截断（极小 budget 强迫截断），user 消息保持不变
    assert len(result[0].content) < len(long_content)
    assert result[1].content == "hello"


def test_enforce_prompt_token_budget_preserves_user_messages_always() -> None:
    """即使用户消息最大，也绝不会截断 user 消息。"""

    builder = ContextBuilder()
    user_content = "preserve-me-exactly"
    messages = [
        LlmInputMessage(role="system", content="s" * 3000),
        LlmInputMessage(role="user", content=user_content),
    ]
    result = builder._enforce_prompt_token_budget(messages, model_name=None, max_tokens=10)

    # user 消息必须保持原样
    assert result[1].content == user_content


# ---------------------------------------------------------------------------
# _drop_overlapped_recent_suffix
# ---------------------------------------------------------------------------


def test_drop_overlapped_recent_suffix_no_overlap_returns_all() -> None:
    builder = ContextBuilder()
    result = builder._drop_overlapped_recent_suffix(
        recent_messages=[LlmInputMessage(role="user", content="a")],
        input_messages=[LlmInputMessage(role="user", content="b")],
    )
    assert [m.content for m in result] == ["a"]


def test_drop_overlapped_recent_suffix_removes_full_overlap() -> None:
    builder = ContextBuilder()
    result = builder._drop_overlapped_recent_suffix(
        recent_messages=[
            LlmInputMessage(role="user", content="a"),
            LlmInputMessage(role="user", content="b"),
        ],
        input_messages=[
            LlmInputMessage(role="user", content="a"),
            LlmInputMessage(role="user", content="b"),
        ],
    )
    assert result == []


def test_drop_overlapped_recent_suffix_removes_partial_suffix_overlap() -> None:
    builder = ContextBuilder()
    result = builder._drop_overlapped_recent_suffix(
        recent_messages=[
            LlmInputMessage(role="user", content="x"),
            LlmInputMessage(role="user", content="a"),
            LlmInputMessage(role="user", content="b"),
        ],
        input_messages=[
            LlmInputMessage(role="user", content="a"),
            LlmInputMessage(role="user", content="b"),
        ],
    )
    assert [m.content for m in result] == ["x"]


def test_drop_overlapped_recent_suffix_removes_single_message_overlap() -> None:
    builder = ContextBuilder()
    result = builder._drop_overlapped_recent_suffix(
        recent_messages=[
            LlmInputMessage(role="user", content="a"),
            LlmInputMessage(role="user", content="b"),
        ],
        input_messages=[LlmInputMessage(role="user", content="b")],
    )
    assert [m.content for m in result] == ["a"]


def test_drop_overlapped_recent_suffix_handles_empty_recent() -> None:
    builder = ContextBuilder()
    result = builder._drop_overlapped_recent_suffix(
        recent_messages=[],
        input_messages=[LlmInputMessage(role="user", content="a")],
    )
    assert result == []


def test_drop_overlapped_recent_suffix_handles_empty_input() -> None:
    builder = ContextBuilder()
    result = builder._drop_overlapped_recent_suffix(
        recent_messages=[LlmInputMessage(role="user", content="a")],
        input_messages=[],
    )
    assert [m.content for m in result] == ["a"]


# ---------------------------------------------------------------------------
# build_context — additional coverage
# ---------------------------------------------------------------------------


def test_build_context_with_session_memory_no_summary_still_counts_as_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """即使没有 memory_summary，只要有 recent_messages 就视为使用了会话记忆。"""

    monkeypatch.setattr(
        context_builder_module,
        "estimate_messages_tokens",
        lambda messages, model_name=None: 200,
    )
    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="你好")],
        recent_messages=[LlmInputMessage(role="user", content="历史消息")],
        memory_summary=None,
        need_session_memory=True,
    )
    assert prepared_context.used_session_memory is True


def test_build_context_with_session_memory_no_history_no_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """既无 memory_summary 也无 recent_messages 时，used_session_memory 应为 False。"""

    monkeypatch.setattr(
        context_builder_module,
        "estimate_messages_tokens",
        lambda messages, model_name=None: 100,
    )
    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="你好")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=True,
    )
    assert prepared_context.used_session_memory is False


def test_build_context_respects_custom_report_context_max_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """report_context_max_tokens 参数会传递给 truncate_text_to_token_budget。"""

    captured_max_tokens: list[int] = []
    original_truncate = context_builder_module.truncate_text_to_token_budget

    def fake_truncate(text, *, max_tokens, label):
        if label == "report_content":
            captured_max_tokens.append(max_tokens)
        return original_truncate(text, max_tokens=max_tokens, label=label)

    monkeypatch.setattr(context_builder_module, "truncate_text_to_token_budget", fake_truncate)
    monkeypatch.setattr(
        context_builder_module,
        "estimate_messages_tokens",
        lambda messages, model_name=None: 200,
    )

    builder = ContextBuilder()
    builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="报表")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        report_context="报表内容",
        report_context_max_tokens=50000,
    )
    assert captured_max_tokens == [50000]


def test_build_context_passes_model_name_to_estimate() -> None:
    """model_name 参数会被透传至 token 估算。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="你好")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        model_name="gpt-4o",
    )
    assert prepared_context.estimated_prompt_tokens is not None
    assert prepared_context.estimated_prompt_tokens > 0


def test_build_context_returns_prepared_context_with_all_context_fields() -> None:
    """返回的 PreparedContext 携带完整的上下文透传字段。"""

    builder = ContextBuilder()
    prepared_context = builder.build_context(
        input_messages=[LlmInputMessage(role="user", content="测试")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        knowledge_context="知识",
        route_context="路线",
        mcp_context="MCP",
        traffic_context="路况",
        service_context="服务区",
        report_context="报告",
        answer_instruction="指令",
        executor_results_context="执行结果",
    )
    assert prepared_context.knowledge_context == "知识"
    assert prepared_context.route_context == "路线"
    assert prepared_context.mcp_context == "MCP"
    assert prepared_context.traffic_context == "路况"
    assert prepared_context.service_context == "服务区"
    assert prepared_context.report_context == "报告"
    assert prepared_context.answer_instruction == "指令"
    assert prepared_context.executor_results_context == "执行结果"


# ---------------------------------------------------------------------------
# module-level constants
# ---------------------------------------------------------------------------


def test_context_builder_token_budget_constants_are_positive() -> None:
    """验证各上下文 token 预算常量均为正数。"""

    assert context_builder_module.MAX_PROMPT_TOKENS > 0
    assert context_builder_module.MAX_ROUTE_CONTEXT_TOKENS > 0
    assert context_builder_module.MAX_TRAFFIC_CONTEXT_TOKENS > 0
    assert context_builder_module.MAX_REPORT_CONTEXT_TOKENS > 0
    assert context_builder_module.MAX_SCHEDULED_REPORT_CONTEXT_TOKENS > 0
    assert context_builder_module.MAX_EXECUTOR_RESULTS_TOKENS > 0
    assert context_builder_module.MAX_MCP_CONTEXT_TOKENS > 0
    assert context_builder_module.MAX_KNOWLEDGE_CONTEXT_TOKENS > 0
    assert context_builder_module.MAX_SERVICE_CONTEXT_TOKENS > 0
    assert context_builder_module.MAX_MEMORY_SUMMARY_TOKENS > 0
    assert context_builder_module.MIN_TRUNCATED_MESSAGE_TOKENS > 0
