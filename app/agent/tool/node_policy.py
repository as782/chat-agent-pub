"""ToolNode 状态解析与结果组装策略。"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from app.agent.core.state import (
    AgentState,
    ExecutorResult,
    get_execution_step,
    merge_step_result,
)
from app.mcp.models import McpRuntimeTool
from app.tools.registry import ExecutedToolCall


def resolve_current_step_id(state: AgentState) -> str | None:
    """提取当前步骤 ID。"""

    current_step_id = state.get("current_step_id")
    return str(current_step_id) if current_step_id is not None else None


def extract_runtime_mcp_tools(state: AgentState) -> list[McpRuntimeTool]:
    """从状态中提取当前轮次的 MCP 运行时工具。"""

    raw_runtime_mcp_tools = state.get("mcp_tools", [])
    if not isinstance(raw_runtime_mcp_tools, list):
        return []

    runtime_mcp_tools: list[McpRuntimeTool] = []
    for runtime_tool in raw_runtime_mcp_tools:
        if isinstance(runtime_tool, McpRuntimeTool):
            runtime_mcp_tools.append(runtime_tool)
            continue
        if not isinstance(runtime_tool, dict):
            continue
        try:
            runtime_mcp_tools.append(McpRuntimeTool(**runtime_tool))
        except Exception:
            continue
    return runtime_mcp_tools


def resolve_builtin_tool_names(
    *,
    state: AgentState,
    route: str,
    requested_tool_names: list[str] | None,
) -> list[str] | None:
    """解析当前轮次允许模型使用的内置工具集合。"""

    if route in {"mcp", "route"}:
        return []
    if requested_tool_names is not None:
        return requested_tool_names
    if route != "tool":
        return []

    current_step = get_execution_step(
        state,
        step_id=resolve_current_step_id(state),
    )
    if current_step is None:
        return ["calculator", "current_datetime"]

    preferred_tool = current_step.metadata.get("preferred_tool")
    if isinstance(preferred_tool, str) and preferred_tool:
        return [preferred_tool]
    if isinstance(preferred_tool, list):
        return [tool_name for tool_name in preferred_tool if isinstance(tool_name, str)]
    return ["calculator", "current_datetime"]


def build_tool_step_result_update(
    *,
    state: AgentState,
    completion_result: AIMessage,
    executed_tool_calls: list[ExecutedToolCall],
) -> dict[str, object]:
    """把当前轮次的工具执行结果合并进统一 step_results。"""

    current_step = get_execution_step(
        state,
        step_id=resolve_current_step_id(state),
    )
    if current_step is None:
        return {}

    finish_reason = (completion_result.response_metadata or {}).get("finish_reason")
    executor_result = ExecutorResult(
        step_id=current_step.step_id,
        executor=current_step.executor,
        is_success=True,
        raw_result={
            "tool_calls": [
                {
                    "tool_call_id": tool_call.tool_call_id,
                    "tool_name": tool_call.tool_name,
                    "arguments": tool_call.arguments,
                    "output": tool_call.output,
                }
                for tool_call in executed_tool_calls
            ],
            "finish_reason": finish_reason,
        },
        normalized_result={
            "executed_tool_count": len(executed_tool_calls),
            "tool_names": [tool_call.tool_name for tool_call in executed_tool_calls],
            "finish_reason": finish_reason,
        },
        summary=(
            f"已完成 {len(executed_tool_calls)} 次工具调用并获得最终结果。"
            if executed_tool_calls
            else "当前步骤未触发工具调用，已直接得到结果。"
        ),
        sources=[tool_call.tool_name for tool_call in executed_tool_calls],
    )
    return merge_step_result(state, result=executor_result)
