"""施工计划时间解析与筛选测试。"""

from datetime import datetime

import pytest

from app.agent.construction_filter import filter_construction_plans
from app.agent.construction_time import SHANGHAI_TIMEZONE, resolve_construction_time_range
from app.agent.context_builder import ContextBuilder
from app.clients.llm_client import LlmInputMessage


def test_construction_time_defaults_to_today() -> None:
    """未指定时间时应默认查询当天。"""

    time_range = resolve_construction_time_range(
        "G60有施工吗",
        now=datetime(2026, 6, 29, 15, tzinfo=SHANGHAI_TIMEZONE),
    )

    assert time_range.used_default is True
    assert time_range.start_time.isoformat() == "2026-06-29T00:00:00+08:00"
    assert time_range.end_time.isoformat() == "2026-06-30T00:00:00+08:00"


def test_construction_time_supports_date_range() -> None:
    """明确日期区间应转换为包含结束日期的半开区间。"""

    time_range = resolve_construction_time_range(
        "查询6月30日至7月2日施工",
        now=datetime(2026, 6, 29, 15, tzinfo=SHANGHAI_TIMEZONE),
    )

    assert time_range.start_time.isoformat() == "2026-06-30T00:00:00+08:00"
    assert time_range.end_time.isoformat() == "2026-07-03T00:00:00+08:00"


@pytest.mark.parametrize(
    ("message", "expected_start", "expected_end", "expected_source"),
    [
        (
            "6月2号G60有哪些施工计划",
            "2026-06-02T00:00:00+08:00",
            "2026-06-03T00:00:00+08:00",
            "6月2号",
        ),
        (
            "六月二号G60有哪些施工计划",
            "2026-06-02T00:00:00+08:00",
            "2026-06-03T00:00:00+08:00",
            "六月二号",
        ),
        (
            "28天前G60有哪些施工计划",
            "2026-06-02T00:00:00+08:00",
            "2026-06-03T00:00:00+08:00",
            "28天前",
        ),
        (
            "四天前G60有哪些施工计划",
            "2026-06-26T00:00:00+08:00",
            "2026-06-27T00:00:00+08:00",
            "四天前",
        ),
        (
            "前天G60有哪些施工计划",
            "2026-06-28T00:00:00+08:00",
            "2026-06-29T00:00:00+08:00",
            "前天",
        ),
        (
            "昨天G60有哪些施工计划",
            "2026-06-29T00:00:00+08:00",
            "2026-06-30T00:00:00+08:00",
            "昨天",
        ),
    ],
)
def test_construction_time_supports_broad_user_date_expressions(
    message: str,
    expected_start: str,
    expected_end: str,
    expected_source: str,
) -> None:
    """用户常见日期说法应解析为明确区间，而不是回退到今天。"""

    time_range = resolve_construction_time_range(
        message,
        now=datetime(2026, 6, 30, 10, tzinfo=SHANGHAI_TIMEZONE),
    )

    assert time_range.used_default is False
    assert time_range.source_text == expected_source
    assert time_range.start_time.isoformat() == expected_start
    assert time_range.end_time.isoformat() == expected_end


def test_construction_time_supports_broad_date_range_expressions() -> None:
    """日期区间应兼容“号”等常见说法。"""

    time_range = resolve_construction_time_range(
        "查询6月2号到6月4号施工",
        now=datetime(2026, 6, 30, 10, tzinfo=SHANGHAI_TIMEZONE),
    )

    assert time_range.source_text == "6月2号到6月4号"
    assert time_range.start_time.isoformat() == "2026-06-02T00:00:00+08:00"
    assert time_range.end_time.isoformat() == "2026-06-05T00:00:00+08:00"


def test_construction_time_supports_same_month_date_range_without_second_month() -> None:
    """同月日期区间允许第二个日期省略月份。"""

    time_range = resolve_construction_time_range(
        "查询6月2日至4日施工",
        now=datetime(2026, 6, 30, 10, tzinfo=SHANGHAI_TIMEZONE),
    )

    assert time_range.source_text == "6月2日至4日"
    assert time_range.start_time.isoformat() == "2026-06-02T00:00:00+08:00"
    assert time_range.end_time.isoformat() == "2026-06-05T00:00:00+08:00"


def test_invalid_explicit_date_falls_back_to_today() -> None:
    """无效日期表达不能中断查询流程。"""

    time_range = resolve_construction_time_range(
        "查询13月40日施工",
        now=datetime(2026, 6, 29, 15, tzinfo=SHANGHAI_TIMEZONE),
    )

    assert time_range.used_default is True
    assert time_range.source_text == "今天"


def test_filter_construction_plans_applies_required_filters_and_deduplicates() -> None:
    """筛选器应限制道路、时间和方向，并移除重复计划。"""

    time_range = resolve_construction_time_range(
        "今天",
        now=datetime(2026, 6, 29, 15, tzinfo=SHANGHAI_TIMEZONE),
    )
    matching_plan = {
        "id": "plan-1",
        "beginTime": "2026-06-29 09:00:00",
        "roadGBCode": "G60",
        "roadName": "沪昆高速",
        "directionName": "杭州方向",
        "subEventTypeName": "养护施工",
        "situation": "占用第一车道",
        "situationRemark": "请减速通行",
    }
    plans = [
        matching_plan,
        dict(matching_plan),
        {**matching_plan, "id": "plan-2", "roadGBCode": "G25"},
        {**matching_plan, "id": "plan-3", "beginTime": "2026-06-30 09:00:00"},
        {**matching_plan, "id": "plan-4", "directionName": "上海方向"},
    ]

    result = filter_construction_plans(
        plans,
        road_code="G60",
        time_range=time_range,
        direction="杭州方向",
    )

    assert result == [matching_plan]


def test_filter_construction_plans_cleans_road_code_from_direction() -> None:
    """方向参数被上游误带道路编号时，筛选器仍应按真实方向匹配。"""

    time_range = resolve_construction_time_range(
        "6月2号",
        now=datetime(2026, 6, 30, 10, tzinfo=SHANGHAI_TIMEZONE),
    )
    matching_plan = {
        "id": "plan-1",
        "beginTime": "2026-06-02 07:00:00",
        "roadGBCode": "G60",
        "directionName": "杭州方向",
    }

    result = filter_construction_plans(
        [matching_plan],
        road_code="G60",
        time_range=time_range,
        direction="G60杭州方向",
    )

    assert result == [matching_plan]


def test_filter_construction_plans_supports_impact_synonyms() -> None:
    """用户询问封道时应能命中现场情况中的封闭表述。"""

    time_range = resolve_construction_time_range(
        "今天",
        now=datetime(2026, 6, 29, 15, tzinfo=SHANGHAI_TIMEZONE),
    )
    result = filter_construction_plans(
        [
            {
                "id": "plan-1",
                "beginTime": "2026-06-29 09:00:00",
                "roadGBCode": "G60",
                "situation": "封闭第一车道",
            }
        ],
        road_code="G60",
        time_range=time_range,
        impact="封道",
    )

    assert [item["id"] for item in result] == ["plan-1"]


def test_filter_construction_plans_matches_occupy_impact_from_real_fields() -> None:
    """占道筛选应兼容接口中常见的“占据车道”和事件类型写法。"""

    time_range = resolve_construction_time_range(
        "今天",
        now=datetime(2026, 6, 30, 10, tzinfo=SHANGHAI_TIMEZONE),
    )
    result = filter_construction_plans(
        [
            {
                "id": "plan-1",
                "beginTime": "2026-06-30 07:00:00",
                "roadGBCode": "G60",
                "subEventTypeName": "日常养护（占道）",
                "situation": "占据硬路肩车道",
                "situationRemark": "该事件为施工导入",
            }
        ],
        road_code="G60",
        time_range=time_range,
        impact="占道",
    )

    assert [item["id"] for item in result] == ["plan-1"]


def test_filter_construction_plans_matches_construction_type_from_real_fields() -> None:
    """施工类型筛选应兼容日常养护、坑洞修补等真实字段表达。"""

    time_range = resolve_construction_time_range(
        "今天",
        now=datetime(2026, 6, 30, 10, tzinfo=SHANGHAI_TIMEZONE),
    )
    plans = [
        {
            "id": "maintenance",
            "beginTime": "2026-06-30 07:00:00",
            "roadGBCode": "G60",
            "subEventTypeName": "日常养护（占道）",
            "situation": "占据硬路肩车道",
        },
        {
            "id": "pavement",
            "beginTime": "2026-06-30 07:00:00",
            "roadGBCode": "G60",
            "subEventTypeName": "其他",
            "situationRemark": "坑洞修补。对交通有一定影响。",
        },
    ]

    maintenance_result = filter_construction_plans(
        plans,
        road_code="G60",
        time_range=time_range,
        construction_type="养护",
    )
    pavement_result = filter_construction_plans(
        plans,
        road_code="G60",
        time_range=time_range,
        construction_type="路面施工",
    )

    assert [item["id"] for item in maintenance_result] == ["maintenance"]
    assert [item["id"] for item in pavement_result] == ["pavement"]


def test_context_builder_injects_filtered_construction_context() -> None:
    """回答上下文应包含施工节点生成的专用上下文。"""

    prepared_context = ContextBuilder().build_context(
        input_messages=[LlmInputMessage(role="user", content="G60今天有施工吗")],
        recent_messages=[],
        memory_summary=None,
        need_session_memory=False,
        construction_context="筛选后的施工计划：plan-1",
    )

    assert any(
        message.content == "筛选后的施工计划：plan-1"
        for message in prepared_context.messages
    )
    assert prepared_context.construction_context == "筛选后的施工计划：plan-1"
