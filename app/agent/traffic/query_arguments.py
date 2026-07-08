"""路况查询参数构建 —— 把结构化参数转换为路况查询工具参数。"""

from __future__ import annotations

from app.agent.core.state import AgentState, ExecutorResult, ResolvedArguments, get_execution_step
from app.agent.traffic.context_formatter import deduplicate_strings
from app.core.logger import get_logger

LOGGER = get_logger(__name__)


def build_tool_arguments(
    *,
    state: AgentState,
    step_id: str,
    resolved_arguments: ResolvedArguments,
) -> dict[str, object]:
    """把结构化参数转换为路况查询工具参数。"""

    route_summaries = resolve_route_summaries(state=state, step_id=step_id)
    origin, destination = resolve_travel_endpoints(
        state=state,
        step_id=step_id,
        resolved_arguments=resolved_arguments,
    )
    queried_roads = resolve_queried_roads(
        state=state,
        step_id=step_id,
        resolved_arguments=resolved_arguments,
    )
    road = queried_roads[0] if queried_roads else ""
    query_arguments: dict[str, object] = {
        "road": road,
        "queried_roads": queried_roads,
        "route_summaries": route_summaries,
        "origin": origin,
        "destination": destination,
    }
    for key in ("target", "direction", "toll_station", "road_name", "road_code", "query"):
        value = resolved_arguments.arguments.get(key)
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        query_arguments[key] = value

    query_intent = str(resolved_arguments.arguments.get("query_intent") or "").strip()
    if query_intent == "route_based_traffic" and not queried_roads:
        LOGGER.warning(
            (
                "Traffic node did not resolve concrete roads for route-based "
                "traffic query: step_id=%s target=%s query=%s"
            ),
            step_id,
            query_arguments.get("target"),
            query_arguments.get("query"),
        )
    return query_arguments


def resolve_travel_endpoints(
    *,
    state: AgentState,
    step_id: str,
    resolved_arguments: ResolvedArguments,
) -> tuple[str | None, str | None]:
    for dependency_result in _iter_route_dependency_results(state=state, step_id=step_id):
        origin = str(dependency_result.normalized_result.get("origin") or "").strip()
        destination = str(dependency_result.normalized_result.get("destination") or "").strip()
        if origin or destination:
            return (origin or None, destination or None)

    origin = str(resolved_arguments.arguments.get("origin") or "").strip()
    destination = str(resolved_arguments.arguments.get("destination") or "").strip()
    return (origin or None, destination or None)


def resolve_route_summaries(
    *,
    state: AgentState,
    step_id: str,
) -> list[dict[str, object]]:
    for dependency_result in _iter_route_dependency_results(state=state, step_id=step_id):
        raw_route_summaries = dependency_result.normalized_result.get("route_summaries")
        if isinstance(raw_route_summaries, list):
            return [item for item in raw_route_summaries if isinstance(item, dict)]
    return []


def resolve_queried_roads(
    *,
    state: AgentState,
    step_id: str,
    resolved_arguments: ResolvedArguments,
) -> list[str]:
    for dependency_result in _iter_route_dependency_results(state=state, step_id=step_id):
        route_summaries = dependency_result.normalized_result.get("route_summaries")
        if isinstance(route_summaries, list):
            normalized_road_names = deduplicate_strings(
                road_name
                for route_summary in route_summaries
                if isinstance(route_summary, dict)
                for road_name in route_summary.get("road_names", [])
            )
            if normalized_road_names:
                return normalized_road_names

        road_names = dependency_result.normalized_result.get("road_names")
        if isinstance(road_names, list):
            normalized_road_names = deduplicate_strings(road_names)
            if normalized_road_names:
                return normalized_road_names

    resolved_roads = resolved_arguments.arguments.get("roads")
    if isinstance(resolved_roads, list):
        normalized_road_names = deduplicate_strings(resolved_roads)
        if normalized_road_names:
            if len(normalized_road_names) == 1:
                fallback_road = resolve_single_road_argument(resolved_arguments)
                if fallback_road:
                    return [fallback_road]
            return normalized_road_names

    fallback_road = resolve_single_road_argument(resolved_arguments)
    return [fallback_road] if fallback_road else []


def resolve_single_road_argument(resolved_arguments: ResolvedArguments) -> str:
    """Prefer structured road codes before falling back to names or raw text."""

    arguments = resolved_arguments.arguments
    query_intent = str(arguments.get("query_intent") or "").strip()
    if query_intent == "route_based_traffic":
        for key in ("road_code", "road_name", "road"):
            value = str(arguments.get(key) or "").strip()
            if value:
                return value
        return ""

    for key in ("road_code", "road_name", "road", "target", "query"):
        value = str(arguments.get(key) or "").strip()
        if value:
            return value
    return ""


def _iter_route_dependency_results(
    *,
    state: AgentState,
    step_id: str,
) -> list[ExecutorResult]:
    current_step = get_execution_step(state, step_id=step_id)
    if current_step is None:
        return []

    step_results = state.get("step_results", {})
    if not isinstance(step_results, dict):
        return []

    dependency_results: list[ExecutorResult] = []
    for dependency in current_step.depends_on:
        dependency_result = step_results.get(dependency)
        if not isinstance(dependency_result, ExecutorResult):
            continue
        if dependency_result.executor != "route":
            continue
        dependency_results.append(dependency_result)
    return dependency_results
