from __future__ import annotations

from json import dumps

import pytest

from app.agent.traffic_query_executor import (
    TrafficQueryExecutor,
    parse_tool_output,
    should_keep_original_toll_station_result,
    should_retry_by_requested_road_name,
)


class _RetryingToolRegistry:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def execute_named_tool(self, *, tool_name: str, arguments: dict[str, object]) -> str:
        self.calls.append({"tool_name": tool_name, "arguments": dict(arguments)})
        road = arguments.get("road")
        if road == "S32":
            return dumps(
                [
                    {
                        "roadName": "Qianhuang Expressway",
                        "roadGbCode": "S32",
                        "congestionInfoList": [],
                        "trafficControlList": [],
                        "serviceAreaList": [],
                        "exitInfoList": [],
                    }
                ],
                ensure_ascii=False,
            )
        return dumps(
            [
                {
                    "roadName": "Shenjiahu Expressway",
                    "roadGbCode": "S12",
                    "congestionInfoList": [],
                    "trafficControlList": [],
                    "serviceAreaList": [],
                    "exitInfoList": [],
                }
            ],
            ensure_ascii=False,
        )


def test_should_retry_by_requested_road_name_when_code_query_mismatches_name() -> None:
    assert (
        should_retry_by_requested_road_name(
            query_road="S32",
            requested_road_name="Shenjiahu Expressway",
            requested_road_code="S32",
            api_result=[{"roadName": "Qianhuang Expressway"}],
        )
        is True
    )


def test_should_keep_original_toll_station_result_when_retry_loses_station() -> None:
    assert (
        should_keep_original_toll_station_result(
            query_arguments={"toll_station": "周王庙收费站"},
            original_api_result=[
                {
                    "roadName": "S9苏台高速（钱江通道）",
                    "exitInfoList": [{"tollName": "周王庙收费站"}],
                }
            ],
            retry_api_result=[
                {
                    "roadName": "苏绍高速",
                    "exitInfoList": [{"tollName": "前进收费站"}],
                }
            ],
        )
        is True
    )


def test_parse_tool_output_filters_non_dict_items() -> None:
    assert parse_tool_output('[{"roadName":"G60"}, 1, "x", null]') == [{"roadName": "G60"}]


@pytest.mark.asyncio
async def test_traffic_query_executor_retries_with_requested_road_name() -> None:
    tool_registry = _RetryingToolRegistry()
    executor = TrafficQueryExecutor(tool_registry=tool_registry)

    result = await executor.execute(
        {
            "queried_roads": ["S32"],
            "road_name": "Shenjiahu Expressway",
            "road_code": "S32",
            "origin": None,
            "destination": None,
            "direction": None,
        }
    )

    assert tool_registry.calls == [
        {"tool_name": "live_road_event_query", "arguments": {"road": "S32"}},
        {
            "tool_name": "live_road_event_query",
            "arguments": {"road": "Shenjiahu Expressway"},
        },
    ]
    assert result == [
        {
            "query_road": "Shenjiahu Expressway",
            "api_result": [
                {
                    "roadName": "Shenjiahu Expressway",
                    "roadGbCode": "S12",
                    "congestionInfoList": [],
                    "trafficControlList": [],
                    "serviceAreaList": [],
                    "exitInfoList": [],
                }
            ],
        }
    ]
