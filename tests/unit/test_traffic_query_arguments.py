from __future__ import annotations

from app.agent.state import ExecutionPlan, ExecutionStep, ExecutorResult, ResolvedArguments
from app.agent.traffic_query_arguments import build_tool_arguments, resolve_queried_roads


def test_build_tool_arguments_prefers_route_dependency_outputs() -> None:
    state = {
        "current_step_id": "traffic_1",
        "execution_plan": ExecutionPlan(
            primary_category="traffic_status",
            execution_mode="multi_step",
            recommended_route="route",
            steps=[
                ExecutionStep(step_id="route_1", executor="route", goal="查询路线"),
                ExecutionStep(
                    step_id="traffic_1",
                    executor="traffic",
                    goal="查询路况",
                    depends_on=["route_1"],
                ),
            ],
        ),
        "step_results": {
            "route_1": ExecutorResult(
                step_id="route_1",
                executor="route",
                is_success=True,
                normalized_result={
                    "origin": "宁波",
                    "destination": "杭州",
                    "route_summaries": [
                        {"route_index": 1, "road_names": ["杭甬高速", "沪昆高速"]}
                    ],
                },
            )
        },
    }
    resolved_arguments = ResolvedArguments(
        category="traffic_status",
        arguments={
            "target": "错误道路",
            "road_code": "G60",
            "road_name": "沪昆高速",
            "query": "宁波到杭州路况",
        },
    )

    query_arguments = build_tool_arguments(
        state=state,
        step_id="traffic_1",
        resolved_arguments=resolved_arguments,
    )

    assert query_arguments["road"] == "杭甬高速"
    assert query_arguments["queried_roads"] == ["杭甬高速", "沪昆高速"]
    assert query_arguments["origin"] == "宁波"
    assert query_arguments["destination"] == "杭州"
    assert query_arguments["route_summaries"] == [
        {"route_index": 1, "road_names": ["杭甬高速", "沪昆高速"]}
    ]


def test_resolve_queried_roads_prefers_single_structured_road_over_surface_list() -> None:
    resolved_arguments = ResolvedArguments(
        category="traffic_status",
        arguments={
            "roads": ["沪杭高速"],
            "road_code": "G60",
            "road_name": "沪昆高速",
            "road": "G60",
        },
    )

    queried_roads = resolve_queried_roads(
        state={},
        step_id="traffic_1",
        resolved_arguments=resolved_arguments,
    )

    assert queried_roads == ["G60"]


def test_build_tool_arguments_keeps_route_based_query_without_roads_empty() -> None:
    resolved_arguments = ResolvedArguments(
        category="traffic_status",
        arguments={
            "query": "宁波到杭州路况如何？",
            "target": "宁波至杭州全程",
            "query_intent": "route_based_traffic",
        },
    )

    query_arguments = build_tool_arguments(
        state={
            "execution_plan": ExecutionPlan(
                primary_category="traffic_status",
                execution_mode="multi_step",
                recommended_route="route",
            )
        },
        step_id="traffic_1",
        resolved_arguments=resolved_arguments,
    )

    assert query_arguments["road"] == ""
    assert query_arguments["queried_roads"] == []
    assert query_arguments["target"] == "宁波至杭州全程"
