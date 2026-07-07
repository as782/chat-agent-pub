"""上下文构建模块（兼容 facade）。

实际逻辑已迁移至 app.agent.context 子目录。
本文件保留为 thin re-export 以兼容现有导入路径。
"""

from app.agent.answering.message_utils import (
    truncate_text_to_token_budget,  # noqa: F401 - facade re-export
)
from app.agent.context.builder import ContextBuilder  # noqa: F401 - facade re-export
from app.agent.context.constants import (  # noqa: F401 - facade re-export
    MAX_EXECUTOR_RESULTS_TOKENS,
    MAX_KNOWLEDGE_CONTEXT_TOKENS,
    MAX_MCP_CONTEXT_TOKENS,
    MAX_MEMORY_SUMMARY_TOKENS,
    MAX_PROMPT_TOKENS,
    MAX_REPORT_CONTEXT_TOKENS,
    MAX_ROUTE_CONTEXT_TOKENS,
    MAX_SCHEDULED_REPORT_CONTEXT_TOKENS,
    MAX_SERVICE_CONTEXT_TOKENS,
    MAX_TRAFFIC_CONTEXT_TOKENS,
    MIN_TRUNCATED_MESSAGE_TOKENS,
)
