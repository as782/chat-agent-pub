"""上下文 token 预算常量。

定义各上下文区域的 token 上限，避免单一区域挤占整体 prompt 空间。
"""

# 当前本地 qwen3535ba3b 的 SGLang 服务虽然配置了 262144 上下文窗口，
# 但业务侧保守控制在 80k 内，给输出、工具轮次、估算误差和并发显存留余量。
MAX_PROMPT_TOKENS = 80_000

# 路线规划上下文包含路线、服务区、管制、收费站和拥堵明细，高峰期容易膨胀。
MAX_ROUTE_CONTEXT_TOKENS = 25_000

# 路况上下文可能按多条道路展开，每条道路又包含拥堵、管制、收费站等事件。
MAX_TRAFFIC_CONTEXT_TOKENS = 25_000

# 普通意图被分类/兜底进入 report 时，先使用较保守的 report_content 预算。
MAX_REPORT_CONTEXT_TOKENS = 30_000

# 明确 scheduled_route=report 时，用户通常需要全网/全省报表，允许更完整的上下文。
MAX_SCHEDULED_REPORT_CONTEXT_TOKENS = 80_000

# 执行节点结果只保留组织最终回答所需的 compact 信息，避免和专用上下文重复。
MAX_EXECUTOR_RESULTS_TOKENS = 8_000

# MCP、知识库、服务区、会话记忆属于辅助上下文，避免挤占 route/traffic/report 预算。
MAX_MCP_CONTEXT_TOKENS = 10_000
MAX_KNOWLEDGE_CONTEXT_TOKENS = 10_000
MAX_SERVICE_CONTEXT_TOKENS = 10_000
MAX_MEMORY_SUMMARY_TOKENS = 8_000

# 整体 prompt 兜底压缩时，每条被截断的非 user 消息至少保留这部分上下文。
MIN_TRUNCATED_MESSAGE_TOKENS = 512

_TRUNCATION_NOTICE_TEMPLATE = (
    "\n\n[系统提示：{label} 数据量较大，后续明细已省略；"
    "请基于已保留的统计、重点异常和代表性明细回答，不要编造被省略的数据。]"
)
