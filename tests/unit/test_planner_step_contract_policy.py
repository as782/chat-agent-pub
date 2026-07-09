"""Planner steps contract policy 单元测试。"""

from __future__ import annotations

from app.agent.core.state import ExecutionStep
from app.agent.planning.step_contract_policy import (
    coerce_steps,
    extract_step_metadata,
    should_rebuild_steps_for_primary_category,
)


def test_coerce_steps_appends_answer_when_missing() -> None:
    """LLM 未输出 answer 步骤时应自动补齐 answer。"""

    steps = coerce_steps(
        [
            {
                "step_id": "route_1",
                "executor": "route",
                "goal": "查询路线",
                "depends_on": [],
                "can_run_in_parallel": False,
                "metadata": {},
            }
        ],
        latest_user_message="杭州到宁波怎么走",
        primary_category="route_planning",
        enrich_step_metadata=lambda executor, metadata: {
            **metadata,
            "executor_marker": executor,
        },
    )

    assert [step.executor for step in steps] == ["route", "answer"]
    assert steps[1].depends_on == ["route_1"]
    assert steps[0].metadata["executor_marker"] == "route"


def test_coerce_steps_merges_upstream_dependencies_into_answer() -> None:
    """LLM answer 步骤缺依赖时应补齐所有上游非 answer 步骤。"""

    steps = coerce_steps(
        [
            {
                "step_id": "rag_1",
                "executor": "rag",
                "goal": "检索政策",
                "depends_on": [],
                "can_run_in_parallel": True,
                "metadata": {},
            },
            {
                "step_id": "route_1",
                "executor": "route",
                "goal": "查询路线",
                "depends_on": [],
                "can_run_in_parallel": True,
                "metadata": {},
            },
            {
                "step_id": "answer_1",
                "executor": "answer",
                "goal": "总结答案",
                "depends_on": ["rag_1"],
                "can_run_in_parallel": False,
                "metadata": {"focus": "收费"},
            },
        ],
        latest_user_message="杭州到宁波鲜活农产品免费吗",
        primary_category="route_planning",
        enrich_step_metadata=lambda executor, metadata: metadata,
    )

    assert [step.executor for step in steps] == ["rag", "route", "answer"]
    assert steps[2].depends_on == ["rag_1", "route_1"]
    assert steps[2].metadata["focus"] == "收费"


def test_extract_step_metadata_returns_first_non_empty_metadata() -> None:
    """重建步骤时应提取同 executor 的首个非空 metadata。"""

    metadata = extract_step_metadata(
        [
            ExecutionStep(step_id="route_1", executor="route", goal="查询路线"),
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="总结",
                metadata={"focus": "拥堵状态"},
            ),
        ],
        executor="answer",
    )

    assert metadata == {"focus": "拥堵状态"}


def test_should_rebuild_steps_for_route_policy_queries() -> None:
    """OD+政策问题缺少 rag 时应触发计划重建。"""

    should_rebuild = should_rebuild_steps_for_primary_category(
        steps=[
            ExecutionStep(step_id="route_1", executor="route", goal="查询路线"),
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="总结",
                depends_on=["route_1"],
            ),
        ],
        primary_category="route_planning",
        latest_user_message="从杭州到宁波鲜活农产品免费吗",
        looks_like_od_policy_query=lambda message: "免费吗" in message,
    )

    assert should_rebuild is True


def test_should_not_rebuild_valid_network_report_steps() -> None:
    """合法 report 步骤集不应被误判为需要重建。"""

    should_rebuild = should_rebuild_steps_for_primary_category(
        steps=[
            ExecutionStep(step_id="report_1", executor="report", goal="汇总报表"),
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="总结",
                depends_on=["report_1"],
            ),
        ],
        primary_category="network_report",
        latest_user_message="浙江全省今天路况对比报表",
        looks_like_od_policy_query=lambda message: "免费吗" in message,
    )

    assert should_rebuild is False
