"""Answer prompt policy 单元测试。"""

from __future__ import annotations

from app.agent.answering.prompt_policy import (
    build_composite_answer_instruction,
    build_route_answer_instruction,
    resolve_answer_instruction,
    resolve_answer_prompt_name,
    resolve_answer_topic,
    should_use_composite_prompt,
)
from app.agent.core.state import ExecutionPlan, ExecutionStep, ExecutorResult
from app.agent.prompts.answer import NETWORK_REPORT_SUMMARY_PROMPT


def test_resolve_answer_prompt_name_prefers_composite_when_multiple_executors_present() -> None:
    state = {
        "primary_category": "route_planning",
        "brief_answer": False,
        "latest_user_message": "杭州到金华堵不堵",
        "step_results": {
            "route_1": ExecutorResult(
                step_id="route_1",
                executor="route",
                is_success=True,
            ),
            "traffic_1": ExecutorResult(
                step_id="traffic_1",
                executor="traffic",
                is_success=True,
            ),
        },
    }

    assert should_use_composite_prompt(state) is True
    assert resolve_answer_prompt_name(state) == "COMPOSITE_ANSWER_PROMPT"


def test_resolve_answer_instruction_keeps_network_report_prompt_constant() -> None:
    state = {
        "primary_category": "network_report",
        "brief_answer": True,
        "latest_user_message": "请提供省内整体实时路况总结。",
        "step_results": {
            "report_1": ExecutorResult(
                step_id="report_1",
                executor="report",
                is_success=True,
            ),
        },
    }

    assert resolve_answer_instruction(state) == NETWORK_REPORT_SUMMARY_PROMPT


def test_resolve_answer_topic_prefers_policy_when_rag_already_executed() -> None:
    topic = resolve_answer_topic(
        {
            "latest_user_message": "农机从绍兴到宁波免费通行有什么规定",
            "step_results": {
                "rag_1": ExecutorResult(
                    step_id="rag_1",
                    executor="rag",
                    is_success=True,
                    normalized_result={},
                )
            },
        }
    )

    assert topic == "policy"


def test_build_composite_answer_instruction_appends_route_policy_fee_guardrail() -> None:
    instruction = build_composite_answer_instruction(
        {
            "latest_user_message": "收割机从杭州到宁波要交多少费用",
            "step_results": {
                "route_1": ExecutorResult(
                    step_id="route_1",
                    executor="route",
                    is_success=True,
                ),
                "rag_1": ExecutorResult(
                    step_id="rag_1",
                    executor="rag",
                    is_success=True,
                ),
            },
            "execution_plan": ExecutionPlan(
                primary_category="route_planning",
                execution_mode="multi_step",
                recommended_route="route",
                steps=[
                    ExecutionStep(step_id="route_1", executor="route", goal="route"),
                    ExecutionStep(step_id="rag_1", executor="rag", goal="rag"),
                    ExecutionStep(
                        step_id="answer_1",
                        executor="answer",
                        goal="answer",
                        depends_on=["route_1", "rag_1"],
                        metadata={"focus": "政策资格判断与路线收费说明"},
                    ),
                ],
            ),
        }
    )

    assert "路线工具返回的费用默认只代表普通路径收费参考" in instruction


def test_build_route_answer_instruction_formats_focus_from_toll_query() -> None:
    instruction = build_route_answer_instruction(
        {
            "latest_user_message": "杭州到宁波过路费怎么算",
            "step_results": {
                "route_1": ExecutorResult(
                    step_id="route_1",
                    executor="route",
                    is_success=True,
                )
            },
        },
        brief_answer=True,
    )

    assert "收费判断" in instruction
    assert "{focus}" not in instruction


def test_should_use_composite_prompt_considers_planned_executors() -> None:
    state = {
        "execution_plan": ExecutionPlan(
            primary_category="route_planning",
            execution_mode="multi_step",
            recommended_route="route",
            steps=[
                ExecutionStep(step_id="route_1", executor="route", goal="route"),
                ExecutionStep(step_id="traffic_1", executor="traffic", goal="traffic"),
                ExecutionStep(step_id="answer_1", executor="answer", goal="answer"),
            ],
        )
    }

    assert should_use_composite_prompt(state) is True
