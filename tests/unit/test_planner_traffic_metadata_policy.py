"""Planner traffic metadata policy 单元测试。"""

from __future__ import annotations

from app.agent.planning.traffic_metadata_policy import (
    normalize_traffic_metadata,
    normalize_traffic_road_fields,
    parse_traffic_road_segment,
    select_query_road_identifier,
)


def test_normalize_traffic_road_fields_coerces_multi_road_string() -> None:
    """多道路字符串应被规整为 roads 列表。"""

    metadata = normalize_traffic_road_fields(
        {
            "query": "G60和S26哪条更堵？",
            "roads": "G60, S26",
            "query_intent": "traffic_status",
        }
    )

    assert metadata["roads"] == ["G60", "S26"]
    assert "road" not in metadata
    assert "road_name" not in metadata
    assert "road_code" not in metadata


def test_parse_traffic_road_segment_keeps_name_code_pair() -> None:
    """道路编号和名称并列时应保留成单条配对记录。"""

    records = parse_traffic_road_segment("G60沪昆高速")

    assert records == [{"road": "沪昆高速", "road_name": "沪昆高速", "road_code": "G60"}]


def test_select_query_road_identifier_prefers_road_code() -> None:
    """下游查询标识应优先使用 road_code。"""

    assert (
        select_query_road_identifier(
            {
                "road": "沪昆高速",
                "road_name": "沪昆高速",
                "road_code": "G60",
            }
        )
        == "G60"
    )


def test_normalize_traffic_metadata_prefers_toll_catalog_mapping() -> None:
    """收费站归属问法应优先回归收费站目录映射，而不是保留错误 LLM 道路提示。"""

    metadata = normalize_traffic_metadata(
        metadata={
            "toll_station": "佛堂收费站",
            "query": "佛堂收费站所属高速公路",
            "query_intent": "traffic_status",
            "target": "佛堂收费站",
            "focus": "road_attribution",
            "road": "G60",
            "road_name": "沪昆高速",
            "road_code": "G60",
        },
        latest_user_message="佛堂收费站在哪条高速",
        normalize_traffic_target=lambda message: message,
    )

    assert metadata["road"] == "G1512"
    assert metadata["road_code"] == "G1512"
    assert metadata["road_name"] == "甬金高速"
