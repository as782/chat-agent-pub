"""MCP 管理器单元测试。"""

from __future__ import annotations

import json

import pytest
from pytest import MonkeyPatch

from app.core.exceptions import AppException, ConfigurationException
from app.mcp.manager import McpManager, McpServerDefinition
from app.mcp.models import McpClientToolCallResult, McpClientToolDefinition


def test_mcp_manager_reads_server_definitions_from_environment(monkeypatch: MonkeyPatch) -> None:
    """验证 MCP 管理器能够从环境变量读取服务配置。"""

    monkeypatch.setenv(
        "MCP_SERVERS_JSON",
        json.dumps(
            [
                {
                    "name": "demo-http",
                    "transport": "streamable_http",
                    "endpoint": "https://mcp.example.com/mcp",
                }
            ],
            ensure_ascii=False,
        ),
    )

    manager = McpManager()
    server_list = manager.list_servers()

    assert server_list[0].name == "demo-http"
    assert server_list[0].transport == "streamable_http"
    assert server_list[0].endpoint == "https://mcp.example.com/mcp"


def test_mcp_manager_reads_amap_style_mapping_from_environment(
    monkeypatch: MonkeyPatch,
) -> None:
    """验证 MCP 管理器兼容高德文档中的 mcpServers 映射格式。"""

    monkeypatch.setenv(
        "MCP_SERVERS_JSON",
        json.dumps(
            {
                "mcpServers": {
                    "amap-maps-streamableHTTP": {
                        "url": "https://mcp.amap.com/mcp?key=test-key",
                    }
                }
            },
            ensure_ascii=False,
        ),
    )

    manager = McpManager()
    server_list = manager.list_servers()

    assert server_list[0].name == "amap-maps-streamableHTTP"
    assert server_list[0].transport == "http"
    assert server_list[0].endpoint == "https://mcp.amap.com/mcp?key=test-key"


def test_mcp_manager_reads_list_wrapped_mcp_servers_mapping(
    monkeypatch: MonkeyPatch,
) -> None:
    """验证 MCP 管理器兼容列表包裹的 mcpServers 映射格式。"""

    monkeypatch.setenv(
        "MCP_SERVERS_JSON",
        json.dumps(
            [
                {
                    "mcpServers": {
                        "amap": {
                            "url": "https://mcp.amap.com/mcp?key=test-key",
                            "headers": {"x-test": "1"},
                        }
                    }
                }
            ],
            ensure_ascii=False,
        ),
    )

    manager = McpManager()
    server_list = manager.list_servers()

    assert server_list[0].name == "amap"
    assert server_list[0].transport == "http"
    assert server_list[0].endpoint == "https://mcp.amap.com/mcp?key=test-key"


def test_mcp_manager_infers_sse_transport_from_url(monkeypatch: MonkeyPatch) -> None:
    """验证 MCP 管理器能从常见 SSE URL 自动推断传输方式。"""

    monkeypatch.setenv(
        "MCP_SERVERS_JSON",
        json.dumps(
            {"mcpServers": {"demo-sse": {"url": "https://mcp.example.com/sse"}}},
            ensure_ascii=False,
        ),
    )

    manager = McpManager()
    server_list = manager.list_servers()

    assert server_list[0].name == "demo-sse"
    assert server_list[0].transport == "sse"
    assert server_list[0].endpoint == "https://mcp.example.com/sse"


@pytest.mark.asyncio
async def test_mcp_manager_probes_http_server(monkeypatch: MonkeyPatch) -> None:
    """验证 MCP 管理器会把 HTTP 服务探测委托给 HTTP 客户端。"""

    async def fake_probe(
        self: object,
        endpoint: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> tuple[bool, str]:
        """返回稳定的 HTTP 探测结果。"""

        del self, headers
        assert endpoint == "https://mcp.example.com/mcp"
        return True, "HTTP MCP 服务可用，共发现 3 个工具"

    monkeypatch.setattr("app.mcp.http_client.McpHttpClient.probe", fake_probe)
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo-http",
                transport="streamable_http",
                endpoint="https://mcp.example.com/mcp",
            )
        ]
    )

    probe_result = await manager.probe_server("demo-http")

    assert probe_result.is_available is True
    assert probe_result.detail == "HTTP MCP 服务可用，共发现 3 个工具"


@pytest.mark.asyncio
async def test_mcp_manager_lists_remote_tools(monkeypatch: MonkeyPatch) -> None:
    """验证 MCP 管理器能够读取远端工具并构造对外响应。"""

    async def fake_list_tools(
        self: object,
        *,
        endpoint: str,
        headers: dict[str, str] | None = None,
    ) -> list[McpClientToolDefinition]:
        """返回稳定的工具列表。"""

        del self, headers
        assert endpoint == "https://mcp.example.com/mcp"
        return [
            McpClientToolDefinition(
                name="weather",
                description="查询天气。",
                input_schema={
                    "type": "object",
                    "properties": {"city": {"type": "string"}},
                    "required": ["city"],
                },
            )
        ]

    monkeypatch.setattr("app.mcp.http_client.McpHttpClient.list_tools", fake_list_tools)
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo-http",
                transport="http",
                endpoint="https://mcp.example.com/mcp",
            )
        ]
    )

    tool_list = await manager.list_tools("demo-http")

    assert tool_list[0].name == "weather"
    assert tool_list[0].registered_name == "mcp_demo_http__weather"


@pytest.mark.asyncio
async def test_mcp_manager_calls_remote_tool(monkeypatch: MonkeyPatch) -> None:
    """验证 MCP 管理器能够调用远端工具并返回标准化结果。"""

    async def fake_call_tool(
        self: object,
        *,
        endpoint: str,
        tool_name: str,
        arguments: dict[str, object],
        headers: dict[str, str] | None = None,
    ) -> McpClientToolCallResult:
        """返回稳定的工具调用结果。"""

        del self, headers
        assert endpoint == "https://mcp.example.com/mcp"
        assert tool_name == "weather"
        assert arguments == {"city": "杭州"}
        return McpClientToolCallResult(
            content=[{"type": "text", "text": "杭州晴，26 度"}],
            structured_content={"city": "杭州"},
            is_error=False,
            output_text="杭州晴，26 度",
        )

    monkeypatch.setattr("app.mcp.http_client.McpHttpClient.call_tool", fake_call_tool)
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo-http",
                transport="http",
                endpoint="https://mcp.example.com/mcp",
            )
        ]
    )

    tool_result = await manager.call_tool(
        server_name="demo-http",
        tool_name="weather",
        arguments={"city": "杭州"},
    )

    assert tool_result.tool_name == "weather"
    assert tool_result.output_text == "杭州晴，26 度"


@pytest.mark.asyncio
async def test_mcp_manager_calls_sse_tool_with_friendly_error(monkeypatch: MonkeyPatch) -> None:
    """验证 SSE MCP 工具错误会被转换为更直接的诊断信息。"""

    async def fake_call_tool(
        self: object,
        *,
        endpoint: str,
        tool_name: str,
        arguments: dict[str, object],
        headers: dict[str, str] | None = None,
    ) -> McpClientToolCallResult:
        """返回稳定的高德 Key 错误。"""

        del self, headers
        assert endpoint == "https://mcp.example.com/sse"
        assert tool_name == "maps_direction_transit_integrated"
        assert arguments == {"origin": "金华", "destination": "杭州"}
        return McpClientToolCallResult(
            content=[
                {
                    "type": "text",
                    "text": "USERKEY_PLAT_NOMATCH",
                }
            ],
            structured_content=None,
            is_error=True,
            output_text="USERKEY_PLAT_NOMATCH",
        )

    monkeypatch.setattr("app.mcp.sse_client.McpSseClient.call_tool", fake_call_tool)
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo-sse",
                transport="sse",
                endpoint="https://mcp.example.com/sse",
            )
        ]
    )

    tool_result = await manager.call_tool(
        server_name="demo-sse",
        tool_name="maps_direction_transit_integrated",
        arguments={"origin": "金华", "destination": "杭州"},
    )

    assert tool_result.is_error is True
    assert "USERKEY_PLAT_NOMATCH" in tool_result.output_text
    assert "高德 Key 与当前调用平台不匹配" in tool_result.output_text


@pytest.mark.asyncio
async def test_mcp_manager_builds_runtime_tools(monkeypatch: MonkeyPatch) -> None:
    """验证 MCP 管理器能够生成供 Agent 直接绑定的运行时工具。"""

    async def fake_list_tools(
        self: object,
        *,
        command: str,
        args: list[str],
        cwd: str | None = None,
        env: dict[str, str] | None = None,
    ) -> list[McpClientToolDefinition]:
        """返回稳定的 stdio 工具列表。"""

        del self, args, cwd, env
        assert command == "uvx"
        return [
            McpClientToolDefinition(
                name="maps_weather",
                description="查询天气。",
                input_schema={"type": "object", "properties": {}},
            )
        ]

    monkeypatch.setattr("app.mcp.stdio_client.McpStdioClient.list_tools", fake_list_tools)
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="amap",
                transport="stdio",
                command="uvx",
                args=["amap-mcp-server"],
            )
        ]
    )

    runtime_tools = await manager.build_runtime_tools()

    assert runtime_tools[0].registered_name == "mcp_amap__maps_weather"
    assert runtime_tools[0].remote_tool_name == "maps_weather"


def test_mcp_manager_builds_agent_context() -> None:
    """验证 MCP 管理器会生成注入模型的服务说明。"""

    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo-http",
                transport="http",
                endpoint="https://mcp.example.com/mcp",
            ),
            McpServerDefinition(
                name="demo-stdio",
                transport="stdio",
                command="python",
                args=["server.py"],
            ),
        ]
    )

    mcp_context = manager.build_agent_context()

    assert mcp_context is not None
    assert "demo-http" in mcp_context
    assert "demo-stdio" in mcp_context


# ---------------------------------------------------------------------------
# _build_registered_tool_name
# ---------------------------------------------------------------------------


def test_build_registered_tool_name_sanitizes_special_characters() -> None:
    result = McpManager._build_registered_tool_name(
        server_name="amap-maps",
        remote_tool_name="maps_direction/transit",
    )

    assert result == "mcp_amap_maps__maps_direction_transit"


def test_build_registered_tool_name_handles_whitespace_in_names() -> None:
    result = McpManager._build_registered_tool_name(
        server_name=" demo ",
        remote_tool_name=" weather query ",
    )

    assert result == "mcp_demo__weather_query"


def test_build_registered_tool_name_falls_back_to_defaults() -> None:
    result = McpManager._build_registered_tool_name(
        server_name="---",
        remote_tool_name="!!!",
    )

    assert result == "mcp_server__tool"


# ---------------------------------------------------------------------------
# _normalize_transport
# ---------------------------------------------------------------------------


def test_normalize_transport_resolves_all_aliases() -> None:
    assert McpManager._normalize_transport("http") == "http"
    assert McpManager._normalize_transport("streamable_http") == "streamable_http"
    assert McpManager._normalize_transport("streamable-http") == "streamable_http"
    assert McpManager._normalize_transport("streamablehttp") == "streamable_http"
    assert McpManager._normalize_transport("sse") == "sse"
    assert McpManager._normalize_transport("stdio") == "stdio"


def test_normalize_transport_returns_none_for_unknown() -> None:
    assert McpManager._normalize_transport("unknown") is None
    assert McpManager._normalize_transport("") is None


# ---------------------------------------------------------------------------
# _build_tool_output_text
# ---------------------------------------------------------------------------


def test_build_tool_output_text_returns_plain_text_for_success() -> None:
    call_result = McpClientToolCallResult(
        content=[],
        structured_content=None,
        is_error=False,
        output_text="杭州晴，26 度",
    )

    assert McpManager._build_tool_output_text(call_result) == "杭州晴，26 度"


def test_build_tool_output_text_uses_structured_content_when_text_is_empty() -> None:
    call_result = McpClientToolCallResult(
        content=[],
        structured_content={"city": "杭州"},
        is_error=False,
        output_text="",
    )

    result = McpManager._build_tool_output_text(call_result)
    assert "杭州" in result


def test_build_tool_output_text_formats_generic_error() -> None:
    call_result = McpClientToolCallResult(
        content=[],
        structured_content=None,
        is_error=True,
        output_text="something went wrong",
    )

    result = McpManager._build_tool_output_text(call_result)
    assert result == "MCP 工具调用失败：something went wrong"


def test_build_tool_output_text_handles_empty_error() -> None:
    call_result = McpClientToolCallResult(
        content=[],
        structured_content=None,
        is_error=True,
        output_text="",
    )

    result = McpManager._build_tool_output_text(call_result)
    assert "远端服务未返回更多信息" in result


# ---------------------------------------------------------------------------
# call_server_method
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_call_server_method_tools_list(monkeypatch: MonkeyPatch) -> None:
    async def fake_list_tools(
        self: object,
        *,
        endpoint: str,
        headers: dict[str, str] | None = None,
    ) -> list[McpClientToolDefinition]:
        del self, endpoint, headers
        return [
            McpClientToolDefinition(
                name="weather",
                description="查询天气。",
                input_schema={"type": "object", "properties": {}},
            )
        ]

    monkeypatch.setattr("app.mcp.http_client.McpHttpClient.list_tools", fake_list_tools)
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo",
                transport="http",
                endpoint="https://example.com/mcp",
            )
        ]
    )

    result = await manager.call_server_method(
        server_name="demo",
        method="tools/list",
        params={},
    )

    assert isinstance(result, dict)
    assert "tools" in result


@pytest.mark.asyncio
async def test_call_server_method_unsupported_method_raises() -> None:
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo",
                transport="http",
                endpoint="https://example.com/mcp",
            )
        ]
    )

    with pytest.raises(AppException, match="仅支持 tools/list 和 tools/call"):
        await manager.call_server_method(
            server_name="demo",
            method="unsupported",
            params={},
        )


@pytest.mark.asyncio
async def test_call_server_method_tools_call_missing_name_raises() -> None:
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(
                name="demo",
                transport="http",
                endpoint="https://example.com/mcp",
            )
        ]
    )

    with pytest.raises(AppException, match="必须传入 name"):
        await manager.call_server_method(
            server_name="demo",
            method="tools/call",
            params={"name": ""},
        )


# ---------------------------------------------------------------------------
# find_runtime_tool
# ---------------------------------------------------------------------------


def test_find_runtime_tool_returns_matching_tool() -> None:
    manager = McpManager(server_definitions=[])
    from app.mcp.models import McpRuntimeTool

    tools = [
        McpRuntimeTool(
            registered_name="mcp_demo__weather",
            server_name="demo",
            remote_tool_name="weather",
            description="查询天气",
            input_schema={"type": "object", "properties": {}},
        ),
    ]

    found = manager.find_runtime_tool(
        runtime_tools=tools,
        registered_name="mcp_demo__weather",
    )

    assert found is not None
    assert found.registered_name == "mcp_demo__weather"


def test_find_runtime_tool_returns_none_when_not_found() -> None:
    manager = McpManager(server_definitions=[])
    from app.mcp.models import McpRuntimeTool

    tools = [
        McpRuntimeTool(
            registered_name="mcp_demo__weather",
            server_name="demo",
            remote_tool_name="weather",
            description="查询天气",
            input_schema={"type": "object", "properties": {}},
        ),
    ]

    found = manager.find_runtime_tool(
        runtime_tools=tools,
        registered_name="nonexistent",
    )

    assert found is None


# ---------------------------------------------------------------------------
# _get_server_definition / _select_server_definitions
# ---------------------------------------------------------------------------


def test_get_server_definition_raises_for_unknown_server() -> None:
    manager = McpManager(server_definitions=[])

    with pytest.raises(AppException, match="指定的 MCP 服务不存在"):
        manager._get_server_definition("nonexistent")


def test_select_server_definitions_with_explicit_names() -> None:
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(name="a", transport="http", endpoint="https://a.com"),
            McpServerDefinition(name="b", transport="http", endpoint="https://b.com"),
            McpServerDefinition(
                name="c", transport="http", endpoint="https://c.com", is_enabled=False
            ),
        ]
    )

    selected = manager._select_server_definitions(["a", "c"])

    assert len(selected) == 2
    assert selected[0].name == "a"
    assert selected[1].name == "c"


def test_select_server_definitions_returns_enabled_by_default() -> None:
    manager = McpManager(
        server_definitions=[
            McpServerDefinition(name="a", transport="http", endpoint="https://a.com"),
            McpServerDefinition(
                name="b", transport="http", endpoint="https://b.com", is_enabled=False
            ),
        ]
    )

    selected = manager._select_server_definitions(None)

    assert len(selected) == 1
    assert selected[0].name == "a"


# ---------------------------------------------------------------------------
# McpServerDefinition
# ---------------------------------------------------------------------------


def test_mcp_server_definition_defaults() -> None:
    definition = McpServerDefinition(name="test", transport="http")

    assert definition.name == "test"
    assert definition.transport == "http"
    assert definition.endpoint is None
    assert definition.command is None
    assert definition.args == []
    assert definition.is_enabled is True


# ---------------------------------------------------------------------------
# _load_server_definitions — error paths
# ---------------------------------------------------------------------------


def test_load_server_definitions_raises_for_invalid_json(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_SERVERS_JSON", "not valid json")

    with pytest.raises(ConfigurationException, match="不是合法 JSON"):
        McpManager()


def test_load_server_definitions_raises_for_unsupported_root_type(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("MCP_SERVERS_JSON", '"just a string"')

    with pytest.raises(ConfigurationException, match="必须是 JSON 数组"):
        McpManager()
