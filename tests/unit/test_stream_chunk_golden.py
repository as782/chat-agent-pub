"""Golden tests for SSE 流式响应构建兼容性。

覆盖 `stream_response_builder.py` 中 `sanitize_network_report_content`、`extract_chunk_text`、
`resolve_chunk_finish_reason`、`extract_final_result_suffix_for_stream` 的关键路径。
"""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessageChunk

from app.application.chat.stream_response_builder import (
    StreamResponseBuilder,
)


class TestSanitizeNetworkReportContent:
    """路网播报前缀清理覆盖。"""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            ("AI播报总结：全省高速通行正常", "全省高速通行正常"),
            ("AI播报总结:全省高速通行正常", "全省高速通行正常"),
            ("播报总结：路网整体平稳", "路网整体平稳"),
            ("播报总结:路网整体平稳", "路网整体平稳"),
            ("总结：今天路况良好", "今天路况良好"),
            ("总结:今天路况良好", "今天路况良好"),
            ("全省高速通行正常", "全省高速通行正常"),
            ("  AI播报总结： 内容  ", "内容"),
        ],
    )
    def test_sanitize_network_report_content(self, content: str, expected: str) -> None:
        """播报总结前缀应被正确移除，空白内容应被规整。"""
        assert StreamResponseBuilder.sanitize_network_report_content(content) == expected


class TestExtractChunkText:
    """流式 chunk 文本提取覆盖。"""

    @pytest.mark.parametrize(
        ("chunk_content", "expected"),
        [
            # ── 字符串 content ──
            ("Hello world", "Hello world"),
            ("", ""),
            # ── 列表 content ──
            ([{"type": "text", "text": "Hello"}], "Hello"),
            (
                [{"type": "text", "text": "Hello "}, {"type": "text", "text": "world"}],
                "Hello world",
            ),
            # ── 混合 content ──
            pytest.param(
                [{"type": "text", "text": "Hello"}, {"type": "other", "data": "x"}],
                "Hello{'type': 'other', 'data': 'x'}",
                id="mixed",
            ),
            # ── 空列表 ──
            ([], ""),
        ],
    )
    def test_extract_chunk_text(self, chunk_content: object, expected: str) -> None:
        """流式 chunk 文本提取应正确处理字符串、列表和混合类型。"""
        chunk = AIMessageChunk(content=chunk_content)
        assert StreamResponseBuilder.extract_chunk_text(chunk) == expected


class TestResolveChunkFinishReason:
    """流式 chunk 结束原因解析覆盖。"""

    def test_returns_finish_reason_from_metadata(self) -> None:
        """应从 response_metadata 中读取 finish_reason。"""
        chunk = AIMessageChunk(
            content="",
            response_metadata={"finish_reason": "stop"},
        )
        assert StreamResponseBuilder.resolve_chunk_finish_reason(chunk) == "stop"

    def test_returns_tool_calls_when_tool_calls_present(self) -> None:
        """有 tool_calls 时应返回 tool_calls。"""
        chunk = AIMessageChunk(
            content="",
            tool_calls=[{"name": "test", "args": {}, "id": "call_1"}],
        )
        assert StreamResponseBuilder.resolve_chunk_finish_reason(chunk) == "tool_calls"

    def test_returns_none_when_no_finish_reason(self) -> None:
        """无结束原因时应返回 None。"""
        chunk = AIMessageChunk(content="hello")
        assert StreamResponseBuilder.resolve_chunk_finish_reason(chunk) is None

    def test_ignores_empty_string_finish_reason(self) -> None:
        """空字符串 finish_reason 应被忽略。"""
        chunk = AIMessageChunk(
            content="",
            response_metadata={"finish_reason": ""},
        )
        assert StreamResponseBuilder.resolve_chunk_finish_reason(chunk) is None


class TestExtractFinalResultSuffix:
    """final_result 尾部内容补齐覆盖。"""

    @pytest.mark.parametrize(
        ("final_content", "emitted_content", "expected"),
        [
            # ── 标准前缀 + 流式已输出 ──
            (
                "AI播报总结：\n全省高速通行正常。路况整体平稳。",
                "全省高速通行正常。路况整体平稳。",
                "",
            ),
            # ── 有前缀但流式未完全覆盖 ──
            (
                "播报总结：\n全省高速通行正常。路况整体平稳。",
                "全省高速通行正常。",
                "路况整体平稳。",
            ),
            # ── 无前缀 → 无法补齐 ──
            (
                "全省高速通行正常。路况整体平稳。",
                "全省高速通行正常。",
                None,
            ),
            # ── 非标准前缀不予补齐 ──
            (
                "总结：\n全省高速通行正常。",
                "全省高速通行正常。",
                None,
            ),
        ],
    )
    def test_extract_final_result_suffix(
        self,
        final_content: str,
        emitted_content: str,
        expected: str | None,
    ) -> None:
        """final_result 尾部补齐应正确处理播报前缀场景。"""
        result = StreamResponseBuilder.extract_final_result_suffix_for_stream(
            final_content=final_content,
            emitted_content=emitted_content,
        )
        assert result == expected
