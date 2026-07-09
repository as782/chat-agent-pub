from __future__ import annotations

from app.agent.core.state import ResolvedArguments
from app.agent.route.result_builder import (
    build_normalized_result,
    build_route_summaries,
    build_success_summary,
)
from app.agent.route.route_formatter import (
    build_compact_route_block,
    build_compact_route_context,
)


def test_build_route_summaries_filters_live_and_opposite_direction_events() -> None:
    route_summaries = build_route_summaries(
        [
            {
                "distance": 180000,
                "duration": 120,
                "toll": 85,
                "sections": [
                    {
                        "roadName": "G60沪昆高速",
                        "trafficControls": [
                            {
                                "id": "vehicle-fault-control",
                                "eventType": "97",
                                "des": "车辆故障",
                                "directionType": "1",
                            },
                            {
                                "id": "keep-jx",
                                "eventType": "05",
                                "des": "G60沪昆高速-江西方向，过后宅枢纽0.9公里事故占道",
                                "directionType": "1",
                            },
                            {
                                "id": "drop-hz",
                                "eventType": "05",
                                "des": "G60沪昆高速-杭州方向，过直埠枢纽5.4公里抛锚占道",
                                "directionType": "2",
                            },
                            {
                                "id": "keep-bidirectional",
                                "eventType": "05",
                                "des": "G60沪昆高速-双向，次坞收费站到直埠枢纽之间施工",
                                "directionType": "00",
                            },
                        ],
                        "trafficCongestions": [
                            {
                                "id": "vehicle-fault-congestion",
                                "eventType": "97",
                                "des": "车辆故障",
                                "directionType": "1",
                            },
                            {
                                "id": "keep-jx-cg",
                                "eventType": "105",
                                "des": "G60沪昆高速-江西方向，过后宅枢纽1.9公里缓行",
                                "directionType": "1",
                            },
                            {
                                "id": "drop-hz-cg",
                                "eventType": "105",
                                "des": "G60沪昆高速-杭州方向，过直埠枢纽5.4公里缓行",
                                "directionType": "2",
                            },
                            {
                                "id": "keep-bidirectional-cg",
                                "eventType": "105",
                                "des": "G60沪昆高速-双向，张家畈枢纽附近养护占道",
                                "directionType": "00",
                            },
                        ],
                    }
                ],
            }
        ],
        origin="杭州",
        destination="义乌",
    )

    first_route = route_summaries[0]
    assert first_route["traffic_control_count"] == 2
    assert first_route["congestion_count"] == 2
    assert [item["control_id"] for item in first_route["traffic_controls"]] == [
        "keep-jx",
        "keep-bidirectional",
    ]
    assert [item["congestion_id"] for item in first_route["congestion_items"]] == [
        "keep-jx-cg",
        "keep-bidirectional-cg",
    ]


def test_build_normalized_result_aggregates_counts_and_deduplicates_names() -> None:
    normalized_result = build_normalized_result(
        resolved_arguments=ResolvedArguments(
            category="route_planning",
            arguments={
                "origin": "杭州",
                "destination": "金华",
                "travel_mode": "auto",
            },
        ),
        response_payload={
            "routes": [
                {
                    "distance": 180000,
                    "duration": 120,
                    "toll": 85,
                    "sections": [
                        {
                            "roadName": "杭金衢高速",
                            "serviceAreas": [{"serviceName": "诸暨服务区"}],
                            "exitInfos": [
                                {
                                    "tollName": "诸暨北收费站",
                                    "entranceStatus": 0,
                                    "exportStatus": 10203,
                                }
                            ],
                            "trafficControls": [
                                {
                                    "id": "tc-1",
                                    "eventType": "05",
                                    "des": "施工占道",
                                    "directionType": "1",
                                }
                            ],
                            "trafficCongestions": [
                                {
                                    "id": "cg-1",
                                    "eventType": "105",
                                    "des": "金华方向缓行",
                                    "directionType": "1",
                                }
                            ],
                        }
                    ],
                },
                {
                    "distance": 195000,
                    "duration": 135,
                    "toll": 78,
                    "sections": [
                        {
                            "roadName": "杭金衢高速",
                            "serviceAreas": [
                                {"serviceName": "诸暨服务区"},
                                {"serviceName": "金华服务区"},
                            ],
                            "trafficControls": [],
                            "trafficCongestions": [],
                        }
                    ],
                },
            ]
        },
    )

    assert normalized_result["routes_count"] == 2
    assert normalized_result["first_route_distance"] == 180000
    assert normalized_result["first_route_duration"] == 120
    assert normalized_result["first_route_toll"] == 85
    assert normalized_result["road_names"] == ["杭金衢高速"]
    assert normalized_result["service_area_names"] == ["诸暨服务区", "金华服务区"]
    assert normalized_result["service_area_count"] == 3
    assert normalized_result["traffic_control_count"] == 1
    assert normalized_result["exit_count"] == 1
    assert normalized_result["congestion_count"] == 1


def test_build_compact_route_block_uses_placeholders_and_formatting() -> None:
    route_block = build_compact_route_block(
        route={
            "distance": 180000,
            "duration": 75,
            "tags": ["推荐", "推荐", "高速优先"],
            "sections": [
                {
                    "roadName": "杭金衢高速",
                    "serviceAreas": [{"serviceName": "诸暨服务区", "directionType": "1"}],
                    "trafficControls": [
                        {
                            "beginMilestoneStr": "K120+0",
                            "endMilestoneStr": "K128+0",
                            "directionType": "1",
                            "des": "施工占道",
                            "beginTime": "2026-04-15 08:00:00",
                            "endTime": "2026-04-15 09:00:00",
                            "controlMeasures": None,
                        }
                    ],
                    "exitInfos": [{"tollName": "", "entranceStatus": None, "exportStatus": 10202}],
                    "trafficCongestions": [
                        {
                            "beginMilestoneStr": "K120+0",
                            "endMilestoneStr": "K128+0",
                            "directionType": "1",
                            "des": "",
                            "beginTime": None,
                            "controlMeasures": None,
                        }
                    ],
                }
            ],
        },
        route_index=1,
        origin="杭州",
        destination="金华",
    )

    assert "方案 1 [推荐、高速优先]：路线共180km | 预计耗时1小时15分 | 费用过路费0元" in route_block
    assert "途经路段：杭金衢高速" in route_block
    assert "诸暨服务区（上行）" in route_block
    assert (
        "K120+0-K128+0（上行）：施工占道 | 2026-04-15 08:00:00-2026-04-15 09:00:00 | 管制措施：暂无"
    ) in route_block
    assert "未知收费站（入口未知 / 出口关闭）" in route_block
    assert "K120+0-K128+0（上行）：暂无描述 | 开始时间：未知 | 管制措施：暂无" in route_block


def test_build_compact_route_context_and_success_summary_use_fallback_values() -> None:
    compact_context = build_compact_route_context(
        resolved_arguments=ResolvedArguments(category="route_planning", arguments={}),
        response_payload={
            "routes": [
                {
                    "distance": 1000,
                    "duration": 10,
                    "sections": [{"roadName": "杭金衢高速"}],
                }
            ]
        },
    )

    assert "查询参数：起点：未知，终点：未知，共查询路线方案（共 1 条）：" in compact_context
    assert "方案 1 [未标注]：路线共1km | 预计耗时10分 | 费用过路费0元" in compact_context
    assert (
        build_compact_route_context(
            resolved_arguments=ResolvedArguments(category="route_planning", arguments={}),
            response_payload={"routes": []},
        )
        == ""
    )
    assert build_success_summary({"routes": [{}, {}]}) == "路线查询成功，命中 2 条路线方案。"
