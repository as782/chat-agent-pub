"""ToolNode policy 单元测试。"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from app.agent.core.state import ExecutionPlan, ExecutionStep
from app.agent.tool.node_policy import (
    build_tool_step_result_update,
    extract_runtime_mcp_tools,
    resolve_builtin_tool_names,
)
from app.mcp.models import McpRuntimeTool
from app.tools.registry import ExecutedToolCall


def test_extract_runtime_mcp_tools_accepts_models_and_dicts() -> None:
    """运行时 MCP 工具应兼容对象和 dict 两种状态形态。"""

    runtime_tools = extract_runtime_mcp_tools(
        {
            "mcp_tools": [
                McpRuntimeTool(
                    registered_name="search_docs",
                    server_name="docs",
                    remote_tool_name="search",
                    description="Search docs",
                    input_schema={"type": "object"},
                ),
                {
                    "registered_name": "query_map",
                    "server_name": "map",
                    "remote_tool_name": "query",
                    "description": None,
                    "input_schema": {"type": "object"},
                },
                {"invalid": "ignored"},
                "ignored",
            ]
        }
    )

    assert [tool.registered_name for tool in runtime_tools] == ["search_docs", "query_map"]


def test_resolve_builtin_tool_names_prefers_current_step_metadata() -> None:
    """tool 路由应优先使用当前步骤的 preferred_tool。"""

    tool_names = resolve_builtin_tool_names(
        state={
            "route": "tool",
            "current_step_id": "tool_1",
            "execution_plan": ExecutionPlan(
                primary_category="general",
                execution_mode="single_step",
                recommended_route="tool",
                steps=[
                    ExecutionStep(
                        step_id="tool_1",
                        executor="tool",
                        goal="执行工具",
                        metadata={"preferred_tool": ["calculator", 123, "current_datetime"]},
                    )
                ],
            ),
        },
        route="tool",
        requested_tool_names=None,
    )

    assert tool_names == ["calculator", "current_datetime"]


def test_build_tool_step_result_update_merges_executor_result() -> None:
    """工具执行结果应合并进当前 step_results。"""

    update = build_tool_step_result_update(
        state={
            "current_step_id": "tool_1",
            "execution_plan": ExecutionPlan(
                primary_category="general",
                execution_mode="single_step",
                recommended_route="tool",
                steps=[
                    ExecutionStep(
                        step_id="tool_1",
                        executor="tool",
                        goal="执行工具",
                    )
                ],
            ),
        },
        completion_result=AIMessage(
            content="结果",
            response_metadata={"finish_reason": "stop"},
        ),
        executed_tool_calls=[
            ExecutedToolCall(
                tool_call_id="call_1",
                tool_name="calculator",
                arguments={"expression": "1+1"},
                output="2",
            )
        ],
    )

    result = update["step_results"]["tool_1"]
    assert result.normalized_result["executed_tool_count"] == 1
    assert result.normalized_result["tool_names"] == ["calculator"]
    assert result.raw_result["finish_reason"] == "stop"
