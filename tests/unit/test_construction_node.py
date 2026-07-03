"""施工计划节点测试。"""

from json import dumps

import pytest

from app.agent.construction_time import resolve_construction_time_range
from app.agent.nodes.construction_node import ConstructionNode
from app.agent.state import ExecutionPlan, ExecutionStep, ResolvedArguments


class _ConstructionToolRegistry:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def execute_named_tool(
        self,
        *,
        tool_name: str,
        arguments: dict[str, object],
    ) -> str:
        self.calls.append({"tool_name": tool_name, "arguments": arguments})
        return dumps(
            [
                {
                    "id": "plan-1",
                    "beginTime": "2026-06-29 09:00:00",
                    "roadGBCode": "G60",
                    "roadName": "沪昆高速",
                    "directionName": "杭州方向",
                    "subEventTypeName": "养护施工",
                    "situation": "占用第一车道",
                    "situationRemark": "请减速通行",
                },
                {
                    "id": "plan-2",
                    "beginTime": "2026-06-30 09:00:00",
                    "roadGBCode": "G60",
                },
            ],
            ensure_ascii=False,
        )


class _RoadNameConstructionToolRegistry(_ConstructionToolRegistry):
    async def execute_named_tool(
        self,
        *,
        tool_name: str,
        arguments: dict[str, object],
    ) -> str:
        if tool_name == "live_road_event_query":
            self.calls.append({"tool_name": tool_name, "arguments": arguments})
            return dumps([{"roadGBCode": "G60", "roadName": "沪昆高速"}])
        return await super().execute_named_tool(
            tool_name=tool_name,
            arguments=arguments,
        )


class _EnvelopeConstructionToolRegistry(_ConstructionToolRegistry):
    async def execute_named_tool(
        self,
        *,
        tool_name: str,
        arguments: dict[str, object],
    ) -> str:
        self.calls.append({"tool_name": tool_name, "arguments": arguments})
        return dumps(
            {
                "code": 200,
                "message": "操作成功",
                "data": [
                    {
                        "id": "plan-1",
                        "beginTime": "2026-06-02 07:00:00",
                        "roadGBCode": "G60",
                        "roadName": "G60沪昆高速（杭金衢）",
                        "directionName": "杭州方向",
                        "subEventTypeName": "日常养护（占道）",
                        "situation": "占据硬路肩车道",
                    },
                    {
                        "id": "plan-2",
                        "beginTime": "2026-06-02 07:00:00",
                        "roadGBCode": "G60",
                        "roadName": "G60沪昆高速（杭金衢）",
                        "directionName": "江西方向",
                        "subEventTypeName": "日常养护（占道）",
                        "situation": "占据硬路肩车道",
                    },
                ],
            },
            ensure_ascii=False,
        )


@pytest.mark.asyncio
async def test_construction_node_only_exposes_filtered_plans() -> None:
    """节点上下文不得包含查询时间范围之外的施工计划。"""

    registry = _ConstructionToolRegistry()
    node = ConstructionNode(tool_registry=registry)
    result = await node.run(
        {
            "current_step_id": "construction_1",
            "execution_plan": ExecutionPlan(
                primary_category="traffic_status",
                execution_mode="single_step",
                recommended_route="construction",
                steps=[
                    ExecutionStep("construction_1", "construction", "查询施工计划"),
                    ExecutionStep(
                        "answer_1",
                        "answer",
                        "回答施工计划",
                        depends_on=["construction_1"],
                    ),
                ],
            ),
            "step_arguments": {
                "construction_1": ResolvedArguments(
                    category="traffic_status",
                    arguments={
                        "road_codes": ["G60"],
                        "time_range": resolve_construction_time_range("2026年6月29日今天"),
                    },
                )
            },
        }
    )

    normalized_result = result["step_results"]["construction_1"].normalized_result
    assert normalized_result["matched_count"] <= 1
    assert registry.calls == [
        {
            "tool_name": "live_construction_plan_query",
            "arguments": {"road_gb_code": "G60"},
        }
    ]


@pytest.mark.asyncio
async def test_construction_node_resolves_road_name_before_plan_query() -> None:
    """只有道路名称时应先解析国标编码，再查询施工计划。"""

    registry = _RoadNameConstructionToolRegistry()
    node = ConstructionNode(tool_registry=registry)
    await node.run(
        {
            "current_step_id": "construction_1",
            "execution_plan": ExecutionPlan(
                primary_category="traffic_status",
                execution_mode="single_step",
                recommended_route="construction",
                steps=[ExecutionStep("construction_1", "construction", "查询施工计划")],
            ),
            "step_arguments": {
                "construction_1": ResolvedArguments(
                    category="traffic_status",
                    arguments={
                        "road_name": "沪昆高速",
                        "time_range": resolve_construction_time_range("今天"),
                    },
                )
            },
        }
    )

    assert registry.calls[0] == {
        "tool_name": "live_road_event_query",
        "arguments": {"road": "沪昆高速"},
    }
    assert registry.calls[1]["arguments"] == {"road_gb_code": "G60"}


@pytest.mark.asyncio
async def test_construction_node_extracts_lowercase_embedded_road_code_without_event_lookup() -> None:
    """小写道路编号夹在整句里时，也应直接查询施工计划接口。"""

    registry = _ConstructionToolRegistry()
    node = ConstructionNode(tool_registry=registry)
    await node.run(
        {
            "current_step_id": "construction_1",
            "execution_plan": ExecutionPlan(
                primary_category="traffic_status",
                execution_mode="single_step",
                recommended_route="construction",
                steps=[ExecutionStep("construction_1", "construction", "查询施工计划")],
            ),
            "step_arguments": {
                "construction_1": ResolvedArguments(
                    category="traffic_status",
                    arguments={
                        "target": "g60大前天有哪些施工计划",
                        "query": "g60大前天有哪些施工计划",
                        "time_range": resolve_construction_time_range("大前天"),
                    },
                )
            },
        }
    )

    assert registry.calls == [
        {
            "tool_name": "live_construction_plan_query",
            "arguments": {"road_gb_code": "G60"},
        }
    ]


@pytest.mark.asyncio
async def test_construction_node_supports_envelope_payload_and_dirty_direction() -> None:
    """标准响应包和误带道路编号的方向参数都不应导致命中为空。"""

    registry = _EnvelopeConstructionToolRegistry()
    node = ConstructionNode(tool_registry=registry)
    result = await node.run(
        {
            "current_step_id": "construction_1",
            "execution_plan": ExecutionPlan(
                primary_category="traffic_status",
                execution_mode="single_step",
                recommended_route="construction",
                steps=[ExecutionStep("construction_1", "construction", "查询施工计划")],
            ),
            "step_arguments": {
                "construction_1": ResolvedArguments(
                    category="traffic_status",
                    arguments={
                        "road_codes": ["G60"],
                        "direction": "G60杭州方向",
                        "time_range": resolve_construction_time_range("6月2号"),
                    },
                )
            },
        }
    )

    normalized_result = result["step_results"]["construction_1"].normalized_result
    assert normalized_result["matched_count"] == 1
    assert normalized_result["plans"][0]["id"] == "plan-1"
