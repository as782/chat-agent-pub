"""MCP 服务发现与配置加载模块。

从 McpManager 中提取 MCP 服务器配置加载、展开和传输方式解析逻辑。
"""

from __future__ import annotations

from json import loads
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import ConfigurationException
from app.core.logger import get_logger
from app.mcp.manager import McpServerDefinition
from app.mcp.models import McpTransport

LOGGER = get_logger(__name__)


def load_server_definitions(settings: Any = None) -> list[McpServerDefinition]:
    """从环境变量加载 MCP 服务配置。

    解析 MCP_SERVERS_JSON 环境变量，兼容数组、对象和 mcpServers 嵌套格式，
    并对每个服务定义校验名称、传输方式和必要字段。

    Args:
        settings: 应用配置对象，为 None 时自动获取。

    Returns:
        MCP 服务定义列表，配置为空时返回空列表。

    Raises:
        ConfigurationException: JSON 格式不合法或顶层结构不兼容时抛出。
    """

    if settings is None:
        settings = get_settings()

    raw_mcp_servers_json = settings.mcp_servers_json
    if raw_mcp_servers_json is None or not raw_mcp_servers_json.strip():
        return []

    try:
        parsed_payload = loads(raw_mcp_servers_json)
    except ValueError as exception:
        raise ConfigurationException(
            "MCP_SERVERS_JSON 不是合法 JSON。"
            "请在 .env 中使用单行 JSON，或使用带引号的完整 JSON 字符串。",
            details={
                "config_key": "MCP_SERVERS_JSON",
                "example": (
                    '{"mcpServers":{"amap-maps-streamableHTTP":'
                    '{"url":"https://mcp.amap.com/mcp?key=replace-me"}}}'
                ),
            },
        ) from exception

    flat_server_payloads = _flatten_server_payloads(parsed_payload)

    server_definitions: list[McpServerDefinition] = []
    for server_payload in flat_server_payloads:
        if not isinstance(server_payload, dict):
            LOGGER.warning("检测到非法 MCP 配置项，已忽略。", extra={"payload": server_payload})
            continue

        raw_endpoint = server_payload.get("endpoint")
        if raw_endpoint is None:
            raw_endpoint = server_payload.get("url")

        transport = _resolve_transport(server_payload, raw_endpoint)
        if transport is None:
            LOGGER.warning(
                "检测到未知 MCP 传输方式，已忽略。", extra={"payload": server_payload}
            )
            continue

        server_name = str(server_payload.get("name", "")).strip()
        if not server_name:
            LOGGER.warning(
                "检测到缺少名称的 MCP 配置项，已忽略。", extra={"payload": server_payload}
            )
            continue

        args_payload = server_payload.get("args", [])
        env_payload = server_payload.get("env", {})
        headers_payload = server_payload.get("headers", {})
        server_definitions.append(
            McpServerDefinition(
                name=server_name,
                transport=transport,
                endpoint=str(raw_endpoint) if raw_endpoint is not None else None,
                command=(
                    str(server_payload["command"])
                    if server_payload.get("command") is not None
                    else None
                ),
                args=[str(argument) for argument in args_payload]
                if isinstance(args_payload, list)
                else [],
                cwd=str(server_payload["cwd"])
                if server_payload.get("cwd") is not None
                else None,
                env=(
                    {str(key): str(value) for key, value in env_payload.items()}
                    if isinstance(env_payload, dict)
                    else {}
                ),
                headers=(
                    {str(key): str(value) for key, value in headers_payload.items()}
                    if isinstance(headers_payload, dict)
                    else {}
                ),
                is_enabled=bool(server_payload.get("enabled", True)),
            )
        )
    return server_definitions


def _flatten_server_payloads(parsed_payload: object) -> list[dict[str, object]]:
    """兼容多种 MCP 配置 JSON 结构并展开为统一的扁平列表。"""

    if isinstance(parsed_payload, list):
        flat_payloads: list[dict[str, object]] = []
        for item in parsed_payload:
            if isinstance(item, dict) and "mcpServers" in item:
                flat_payloads.extend(_expand_mcp_servers_mapping(item["mcpServers"]))
                continue

            if isinstance(item, dict):
                flat_payloads.append(item)
                continue

            LOGGER.warning("检测到非法 MCP 配置项，已忽略。", extra={"payload": item})
        return flat_payloads

    if isinstance(parsed_payload, dict) and "mcpServers" in parsed_payload:
        return _expand_mcp_servers_mapping(parsed_payload["mcpServers"])

    raise ConfigurationException(
        "MCP_SERVERS_JSON 必须是 JSON 数组，或包含 mcpServers 的 JSON 对象。",
        details={"config_key": "MCP_SERVERS_JSON"},
    )


def _expand_mcp_servers_mapping(mcp_servers_payload: object) -> list[dict[str, object]]:
    """展开高德文档常见的 mcpServers 映射格式。"""

    if not isinstance(mcp_servers_payload, dict):
        raise ConfigurationException(
            "mcpServers 必须是 JSON 对象。",
            details={"config_key": "MCP_SERVERS_JSON", "field": "mcpServers"},
        )

    flat_payloads: list[dict[str, object]] = []
    for server_name, server_config in mcp_servers_payload.items():
        if not isinstance(server_config, dict):
            LOGGER.warning(
                "检测到非法 MCP 服务定义，已忽略。",
                extra={"server_name": str(server_name), "payload": server_config},
            )
            continue

        flat_payloads.append(
            {
                "name": str(server_name),
                "transport": server_config.get("transport"),
                "endpoint": server_config.get("endpoint"),
                "url": server_config.get("url"),
                "command": server_config.get("command"),
                "args": server_config.get("args", []),
                "cwd": server_config.get("cwd"),
                "env": server_config.get("env", {}),
                "headers": server_config.get("headers", {}),
                "enabled": server_config.get("enabled", True),
            }
        )

    return flat_payloads


def _resolve_transport(
    server_payload: dict[str, object],
    raw_endpoint: object,
) -> McpTransport | None:
    """根据配置内容推断 MCP 传输方式。"""

    normalized_transport = _normalize_transport(
        str(server_payload.get("transport", "")).strip().lower()
    )
    if normalized_transport is not None:
        return normalized_transport

    if server_payload.get("command") is not None:
        return "stdio"
    if raw_endpoint is not None:
        server_name = str(server_payload.get("name", "")).lower()
        endpoint_text = str(raw_endpoint).lower()
        if "sse" in server_name or "/sse" in endpoint_text:
            return "sse"
        return "http"
    return None


def _normalize_transport(raw_transport: str) -> McpTransport | None:
    """统一解析传输方式别名。"""

    if raw_transport == "http":
        return "http"
    if raw_transport in {"streamable_http", "streamable-http", "streamablehttp"}:
        return "streamable_http"
    if raw_transport == "sse":
        return "sse"
    if raw_transport == "stdio":
        return "stdio"
    return None
