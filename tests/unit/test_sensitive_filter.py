"""sensitive_filter 模块单元测试与集成验证。"""

from __future__ import annotations

import logging

from app.core.logger import configure_logging
from app.core.sensitive_filter import (
    SensitiveLogFilter,
    mask_extra_fields,
    mask_sensitive_data,
)


class TestMaskSensitiveData:
    """mask_sensitive_data 函数单元测试。"""

    def test_masks_sk_api_keys(self) -> None:
        """验证 sk- 开头的 API Key 被掩码。"""
        result = mask_sensitive_data("api_key=sk-abc123def456ghi789jkl")
        assert "sk-abc123def456ghi789jkl" not in result
        assert "sk-abc123***" in result or "***MASKED***" in result

    def test_masks_jwt_tokens(self) -> None:
        """验证 JWT 格式 token 被替换为 ***JWT***。"""
        result = mask_sensitive_data(
            "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIn0."
            "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        )
        assert "***JWT***" in result

    def test_masks_password_fields(self) -> None:
        """验证 password/passwd/pwd 字段值被掩码。"""
        result = mask_sensitive_data("password=my-secret-pwd-123")
        assert "my-secret-pwd-123" not in result
        assert "***MASKED***" in result

    def test_preserves_non_sensitive_text(self) -> None:
        """验证非敏感文本不被修改。"""
        original = "模型返回了正常结果：北京今天天气晴。"
        result = mask_sensitive_data(original)
        assert result == original

    def test_masks_api_key_with_colon(self) -> None:
        """验证 api_key: value 格式也被掩码。"""
        result = mask_sensitive_data('api_key: "sk-proj-1234567890abcdef"')
        assert "sk-proj-1234567890abcdef" not in result


class TestMaskExtraFields:
    """mask_extra_fields 函数单元测试。"""

    def test_returns_none_for_none_input(self) -> None:
        """验证 None 输入返回 None。"""
        assert mask_extra_fields(None) is None

    def test_masks_sensitive_extra_keys(self) -> None:
        """验证 extra 字典中的敏感字段值被掩码。"""
        extra = {
            "api_key": "sk-secret-123",
            "user_id": "user-001",
            "password": "admin123",
        }
        result = mask_extra_fields(extra)
        assert result is not None
        assert result["api_key"] == "***MASKED***"
        assert result["password"] == "***MASKED***"
        assert result["user_id"] == "user-001"  # 非敏感字段保留

    def test_masks_access_token_in_extra(self) -> None:
        """验证 extra 中的 access_token 被掩码。"""
        extra = {"access_token": "bearer-abc123"}
        result = mask_extra_fields(extra)
        assert result is not None
        assert result["access_token"] == "***MASKED***"


class TestSensitiveLogFilter:
    """SensitiveLogFilter 单元测试。"""

    def test_filter_masks_sensitive_message(self) -> None:
        """验证 filter 对 LogRecord 的 msg 进行脱敏。"""
        log_filter = SensitiveLogFilter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="api_key=sk-abc123def456ghi789jkl",
            args=(),
            exc_info=None,
        )
        log_filter.filter(record)
        assert "sk-abc123def456ghi789jkl" not in record.msg
        assert "sk-abc123***" in record.msg or "***MASKED***" in record.msg

    def test_filter_preserves_non_sensitive_message(self) -> None:
        """验证 filter 不修改非敏感消息。"""
        log_filter = SensitiveLogFilter()
        original_msg = "用户查询：北京到上海的路线"
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg=original_msg,
            args=(),
            exc_info=None,
        )
        log_filter.filter(record)
        assert record.msg == original_msg

    def test_filter_always_returns_true(self) -> None:
        """验证 filter 始终返回 True，不丢弃日志记录。"""
        log_filter = SensitiveLogFilter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="test message",
            args=(),
            exc_info=None,
        )
        assert log_filter.filter(record) is True

    def test_filter_masks_sensitive_string_args(self) -> None:
        """验证 filter 对 LogRecord 的字符串 args 进行脱敏。"""
        log_filter = SensitiveLogFilter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="key=%s",
            args=("sk-abc123def456ghi789jkl",),
            exc_info=None,
        )
        log_filter.filter(record)
        assert isinstance(record.args, tuple)
        assert "sk-abc123def456ghi789jkl" not in str(record.args[0])


class TestConfigureLoggingIntegration:
    """configure_logging 集成测试：验证 SensitiveLogFilter 已注册。"""

    def test_root_logger_has_sensitive_filter_after_configure(self) -> None:
        """验证 configure_logging 后在根 logger 上注册了 SensitiveLogFilter。"""
        from app.core.config import get_settings

        settings = get_settings()
        configure_logging(settings)

        root_logger = logging.getLogger()
        has_sensitive_filter = any(
            isinstance(f, SensitiveLogFilter) for f in root_logger.filters
        )
        assert has_sensitive_filter, (
            "根 logger 上应注册 SensitiveLogFilter"
        )

    def test_sensitive_filter_exists_on_root_logger(self) -> None:
        """验证 configure_logging 后在根 logger 上注册了 SensitiveLogFilter。"""
        from app.core.config import get_settings

        settings = get_settings()
        configure_logging(settings)

        root_logger = logging.getLogger()
        filter_types = [type(f).__name__ for f in root_logger.filters]
        assert "SensitiveLogFilter" in filter_types, (
            "根 logger 上应存在 SensitiveLogFilter"
        )
