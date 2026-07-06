"""结构治理保护网。

这些测试不验证业务答案，而是保护重构前的结构基线：

- 防止继续往已知超大文件中无边界追加逻辑。
- 防止新增未登记的超大 Python 模块。
- 固化 Agent 节点 facade 的最小调用契约，便于后续将业务逻辑下沉。
"""

from __future__ import annotations

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

OVERSIZED_MODULE_LIMIT = 500

HOTSPOT_FILE_LINE_BUDGETS = {
    "app/agent/core/planner.py": 520,
    "app/agent/planning/planner_keyword_config.py": 400,
    "app/agent/nodes/traffic_node.py": 240,
    "app/agent/nodes/answer_node.py": 550,
    "app/clients/llm_client.py": 710,
    "app/agent/argument_resolver.py": 210,
    "app/agent/facility_catalog.py": 700,
    "app/agent/catalog/facility.py": 310,
    "app/domain/facility.py": 400,
    "app/agent/nodes/route_node.py": 240,
    "app/agent/network_report_renderer.py": 778,
    "app/services/chat_service.py": 220,
    "app/mcp/manager.py": 470,
    "app/agent/nodes/tool_node.py": 500,
    "app/agent/nodes/report_node.py": 150,
    "app/agent/context_builder.py": 530,
    "app/agent/nodes/service_node.py": 240,
    "app/services/openai_compat_service.py": 523,
}

KNOWN_OVERSIZED_MODULES = set(HOTSPOT_FILE_LINE_BUDGETS)

AGENT_NODE_CONTRACTS = {
    "app/agent/nodes/planner_node.py": "PlannerNode",
    "app/agent/nodes/argument_node.py": "ArgumentNode",
    "app/agent/nodes/scheduler_node.py": "SchedulerNode",
    "app/agent/nodes/router_node.py": "RouterNode",
    "app/agent/nodes/route_node.py": "RouteNode",
    "app/agent/nodes/traffic_node.py": "TrafficNode",
    "app/agent/nodes/service_node.py": "ServiceNode",
    "app/agent/nodes/report_node.py": "ReportNode",
    "app/agent/nodes/ragflow_node.py": "RagflowNode",
    "app/agent/nodes/tool_node.py": "ToolNode",
    "app/agent/nodes/mcp_node.py": "McpNode",
    "app/agent/nodes/answer_node.py": "AnswerNode",
    "app/agent/nodes/memory_node.py": "MemoryNode",
}

KNOWN_DUPLICATE_METHOD_BUDGETS = {
}


def _line_count(relative_path: str) -> int:
    """统计文本文件行数。"""

    source_path = PROJECT_ROOT / relative_path
    return len(source_path.read_text(encoding="utf-8").splitlines())


def _to_repo_path(path: Path) -> str:
    """转换为稳定的仓库相对路径。"""

    return path.relative_to(PROJECT_ROOT).as_posix()


def _parse_module(relative_path: str) -> ast.Module:
    """解析 Python 模块，供结构契约测试使用。"""

    source_path = PROJECT_ROOT / relative_path
    return ast.parse(source_path.read_text(encoding="utf-8-sig"), filename=relative_path)


def _find_class(module: ast.Module, class_name: str) -> ast.ClassDef | None:
    """查找模块中的指定类定义。"""

    for node in module.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return node
    return None


def _find_method(
    class_node: ast.ClassDef,
    method_name: str,
) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    """查找类中的指定方法定义。"""

    for node in class_node.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name:
            return node
    return None


def test_hotspot_files_do_not_grow_without_extraction() -> None:
    """已知热点大文件不应继续增长；新增能力应优先外提。"""

    violations = []
    for relative_path, max_allowed_lines in HOTSPOT_FILE_LINE_BUDGETS.items():
        actual_lines = _line_count(relative_path)
        if actual_lines > max_allowed_lines:
            violations.append(f"{relative_path}: {actual_lines} > {max_allowed_lines}")

    assert not violations, (
        "热点大文件超过结构治理预算；请优先提取 policy、domain service、adapter "
        f"或 facade，而不是继续追加逻辑：{violations}"
    )


def test_no_new_untracked_oversized_python_modules() -> None:
    """新增 Python 模块不应在没有登记和拆分计划的情况下超过 500 行。"""

    oversized_modules = []
    for source_path in sorted((PROJECT_ROOT / "app").rglob("*.py")):
        relative_path = _to_repo_path(source_path)
        if relative_path in KNOWN_OVERSIZED_MODULES:
            continue

        actual_lines = _line_count(relative_path)
        if actual_lines > OVERSIZED_MODULE_LIMIT:
            oversized_modules.append(f"{relative_path}: {actual_lines}")

    assert not oversized_modules, (
        "发现未登记的超大 Python 模块；请拆分职责或更新结构治理基线："
        f"{oversized_modules}"
    )


def test_agent_nodes_keep_async_run_state_facade_contract() -> None:
    """Agent 节点应保持统一 async run(self, state) 外壳，便于业务逻辑下沉。"""

    contract_errors = []
    for relative_path, class_name in AGENT_NODE_CONTRACTS.items():
        module = _parse_module(relative_path)
        class_node = _find_class(module, class_name)
        if class_node is None:
            contract_errors.append(f"{relative_path}: missing class {class_name}")
            continue

        run_method = _find_method(class_node, "run")
        if run_method is None:
            contract_errors.append(f"{relative_path}: {class_name}.run missing")
            continue
        if not isinstance(run_method, ast.AsyncFunctionDef):
            contract_errors.append(f"{relative_path}: {class_name}.run must be async")
            continue

        positional_args = [argument.arg for argument in run_method.args.args]
        if positional_args[:2] != ["self", "state"]:
            contract_errors.append(
                f"{relative_path}: {class_name}.run args should start with ['self', 'state'], "
                f"got {positional_args}"
            )
        unexpected_extra_args = [
            argument for argument in positional_args[2:] if argument != "config"
        ]
        if unexpected_extra_args:
            contract_errors.append(
                f"{relative_path}: {class_name}.run has unexpected extra args "
                f"{unexpected_extra_args}"
            )

    assert not contract_errors, f"Agent 节点 facade 契约不一致：{contract_errors}"


def test_no_new_duplicate_methods_in_planner_hotspots() -> None:
    """Planner/ArgumentResolver 现有重复方法只允许减少，不允许继续增加。"""

    duplicate_method_counts: dict[str, int] = {}
    for relative_path in {"app/agent/planner.py", "app/agent/argument_resolver.py"}:
        module = _parse_module(relative_path)
        for class_node in [node for node in module.body if isinstance(node, ast.ClassDef)]:
            method_counts: dict[str, int] = {}
            for node in class_node.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    method_counts[node.name] = method_counts.get(node.name, 0) + 1
            for method_name, count in method_counts.items():
                if count > 1:
                    duplicate_method_counts[
                        f"{relative_path}::{class_node.name}.{method_name}"
                    ] = count

    unexpected_duplicates = sorted(
        set(duplicate_method_counts) - set(KNOWN_DUPLICATE_METHOD_BUDGETS)
    )
    over_budget_duplicates = sorted(
        f"{method_key}: {count} > {KNOWN_DUPLICATE_METHOD_BUDGETS[method_key]}"
        for method_key, count in duplicate_method_counts.items()
        if count > KNOWN_DUPLICATE_METHOD_BUDGETS.get(method_key, 0)
    )

    assert not unexpected_duplicates, (
        "发现新的重复方法定义；请提取策略/工具函数，不要继续覆盖同名方法："
        f"{unexpected_duplicates}"
    )
    assert not over_budget_duplicates, (
        "重复方法定义数量增加；当前阶段只允许减少重复定义："
        f"{over_budget_duplicates}"
    )
