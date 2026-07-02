"""MCP 工具执行调度模块。

从 McpManager 中提取远端工具发现、调用分发、名称构建和输出格式化逻辑。
"""

from __future__ import annotations

from json import dumps
from typing import TYPE_CHECKING, Any

from app.core.exceptions import ConfigurationException
from app.mcp.manager import MCP_TOOL_NAME_SANITIZE_PATTERN

if TYPE_CHECKING:
    from app.mcp.http_client import McpHttpClient
    from app.mcp.manager import McpServerDefinition
    from app.mcp.models import McpClientToolCallResult, McpClientToolDefinition
    from app.mcp.sse_client import McpSseClient
    from app.mcp.stdio_client import McpStdioClient


async def list_remote_tools(
    server_definition: McpServerDefinition,
    *,
    http_client: McpHttpClient,
    sse_client: McpSseClient,
    stdio_client: McpStdioClient,
) -> list[McpClientToolDefinition]:
    """按服务配置列出远端工具。

    根据传输方式（HTTP/SSE/stdio）分发到对应的客户端实现，
    并对缺少必要配置的服务抛出明确的 ConfigurationException。

    Args:
        server_definition: MCP 服务定义。
        http_client: HTTP 传输客户端。
        sse_client: SSE 传输客户端。
        stdio_client: stdio 传输客户端。

    Returns:
        远端工具定义列表。

    Raises:
        ConfigurationException: 服务定义缺少必要的 endpoint 或 command 配置时抛出。
    """

    if server_definition.transport in {"http", "streamable_http"}:
        if not server_definition.endpoint:
            raise ConfigurationException(
                "HTTP MCP 服务缺少 endpoint 配置。",
                details={"server_name": server_definition.name},
            )
        return await http_client.list_tools(
            endpoint=server_definition.endpoint,
            headers=server_definition.headers or None,
        )
    if server_definition.transport == "sse":
        if not server_definition.endpoint:
            raise ConfigurationException(
                "SSE MCP 服务缺少 endpoint 配置。",
                details={"server_name": server_definition.name},
            )
        return await sse_client.list_tools(
            endpoint=server_definition.endpoint,
            headers=server_definition.headers or None,
        )

    if not server_definition.command:
        raise ConfigurationException(
            "stdio MCP 服务缺少 command 配置。",
            details={"server_name": server_definition.name},
        )
    return await stdio_client.list_tools(
        command=server_definition.command,
        args=server_definition.args,
        cwd=server_definition.cwd,
        env=server_definition.env or None,
    )


async def call_remote_tool(
    server_definition: McpServerDefinition,
    *,
    tool_name: str,
    arguments: dict[str, Any],
    http_client: McpHttpClient,
    sse_client: McpSseClient,
    stdio_client: McpStdioClient,
) -> McpClientToolCallResult:
    """按服务配置调用远端工具。

    根据传输方式分发到对应客户端，传入工具名和参数执行实际调用。

    Args:
        server_definition: MCP 服务定义。
        tool_name: 远端工具名。
        arguments: 工具调用参数。
        http_client: HTTP 传输客户端。
        sse_client: SSE 传输客户端。
        stdio_client: stdio 传输客户端。

    Returns:
        工具调用结果（含输出文本、结构化内容和错误标记）。

    Raises:
        ConfigurationException: 服务定义缺少必要的配置时抛出。
    """

    if server_definition.transport in {"http", "streamable_http"}:
        if not server_definition.endpoint:
            raise ConfigurationException(
                "HTTP MCP 服务缺少 endpoint 配置。",
                details={"server_name": server_definition.name},
            )
        return await http_client.call_tool(
            endpoint=server_definition.endpoint,
            tool_name=tool_name,
            arguments=arguments,
            headers=server_definition.headers or None,
        )
    if server_definition.transport == "sse":
        if not server_definition.endpoint:
            raise ConfigurationException(
                "SSE MCP 服务缺少 endpoint 配置。",
                details={"server_name": server_definition.name},
            )
        return await sse_client.call_tool(
            endpoint=server_definition.endpoint,
            tool_name=tool_name,
            arguments=arguments,
            headers=server_definition.headers or None,
        )

    if not server_definition.command:
        raise ConfigurationException(
            "stdio MCP 服务缺少 command 配置。",
            details={"server_name": server_definition.name},
        )
    return await stdio_client.call_tool(
        command=server_definition.command,
        args=server_definition.args,
        tool_name=tool_name,
        arguments=arguments,
        cwd=server_definition.cwd,
        env=server_definition.env or None,
    )


def build_registered_tool_name(*, server_name: str, remote_tool_name: str) -> str:
    """构造可安全绑定给模型的 MCP 工具名。

    对服务名和工具名做归一化（替换非字母数字字符为下划线），
    并拼接为 mcp_{server}__{tool} 格式。

    Args:
        server_name: MCP 服务名。
        remote_tool_name: 远端工具名。

    Returns:
        归一化后的注册工具名。
    """

    normalized_server_name = MCP_TOOL_NAME_SANITIZE_PATTERN.sub("_", server_name).strip("_")
    normalized_remote_tool_name = MCP_TOOL_NAME_SANITIZE_PATTERN.sub(
        "_",
        remote_tool_name,
    ).strip("_")
    normalized_server_name = normalized_server_name or "server"
    normalized_remote_tool_name = normalized_remote_tool_name or "tool"
    return f"mcp_{normalized_server_name}__{normalized_remote_tool_name}"


def build_tool_output_text(call_result: McpClientToolCallResult) -> str:
    """构造适合返回给 API 和模型的工具输出文本。

    处理正常输出和错误输出的差异化格式，并对高德 Key 平台不匹配
    （USERKEY_PLAT_NOMATCH）错误提供中文友好提示。

    Args:
        call_result: MCP 工具调用结果。

    Returns:
        格式化后的输出文本。
    """

    raw_output_text = call_result.output_text.strip()
    if not raw_output_text and call_result.structured_content is not None:
        raw_output_text = dumps(call_result.structured_content, ensure_ascii=False)

    if not call_result.is_error:
        return raw_output_text

    if "USERKEY_PLAT_NOMATCH" in raw_output_text.upper():
        return (
            "MCP 工具调用失败：高德 Key 与当前调用平台不匹配"
            "（USERKEY_PLAT_NOMATCH）。请在高德开放平台检查该 Key 的应用类型，"
            "通常需要使用与 Web 服务或 MCP 远程调用兼容的 Key。"
            f" 原始错误：{raw_output_text}"
        )

    if raw_output_text:
        return f"MCP 工具调用失败：{raw_output_text}"
    return "MCP 工具调用失败，远端服务未返回更多信息。"
