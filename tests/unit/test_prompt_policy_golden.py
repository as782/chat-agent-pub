"""Golden tests for RAG prompt 拼接与回答模板选择规则。

覆盖 `answering/prompt_policy.py` 中查询识别（`looks_like_*_query`）、
模板选择（`should_use_*_prompt`）、收费护栏的关键分支。
"""

from __future__ import annotations

import pytest

from app.agent.answering.prompt_policy import (
    looks_like_policy_query,
    looks_like_report_query,
    looks_like_route_query,
    looks_like_service_query,
    should_apply_route_policy_fee_guardrail,
    should_use_composite_prompt,
    should_use_route_summary_prompt,
)


class TestLooksLikeServiceQuery:
    """服务区查询识别覆盖。"""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("服务区有没有充电桩", True),
            ("充电桩在哪", True),
            ("哪里可以充电", True),
            ("附近加油站在哪", True),
            ("休息区有快餐吗", True),
            ("服务区配套怎么样", True),
            ("有没有快充", True),
            ("G25长深高速堵不堵", False),
            ("杭州到北京怎么走", False),
            ("收费标准是什么", False),
        ],
    )
    def test_looks_like_service_query(self, message: str, expected: bool) -> None:
        """服务区关键词检测应正确识别。"""
        assert looks_like_service_query(message) == expected


class TestLooksLikePolicyQuery:
    """政策查询识别覆盖。"""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("绿通免费政策", True),
            ("收费标准是什么", True),
            ("免费通行规则", True),
            ("节假日免费规定", True),
            ("杭州到北京怎么走", False),
            ("G25长深高速堵不堵", False),
            ("服务区有没有充电桩", False),
        ],
    )
    def test_looks_like_policy_query(self, message: str, expected: bool) -> None:
        """政策关键词检测应正确识别。"""
        assert looks_like_policy_query(message) == expected


class TestLooksLikeReportQuery:
    """路网报表查询识别覆盖。"""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("全省路况报表", True),
            ("全网路况汇总", True),
            ("路网总体情况", True),
            ("高速路况对比", True),
            ("杭州路况怎么样", False),
            ("G25长深高速堵不堵", False),
        ],
    )
    def test_looks_like_report_query(self, message: str, expected: bool) -> None:
        """报表关键词检测应正确识别。"""
        assert looks_like_report_query(message) == expected


class TestLooksLikeRouteQuery:
    """路线查询识别覆盖。"""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("杭州到北京怎么走", True),
            ("如何走到北京", True),
            ("推荐路线", True),
            ("导航去杭州", True),
            ("出行方案", True),
            ("哪条高速最快", True),
            ("走哪条路", True),
            ("怎么开去杭州", True),
            ("G25长深高速堵不堵", False),
            ("收费标准是什么", False),
        ],
    )
    def test_looks_like_route_query(self, message: str, expected: bool) -> None:
        """路线关键词检测应正确识别。"""
        assert looks_like_route_query(message) == expected


class TestShouldUseRouteSummaryPrompt:
    """路线 summary 模板选择覆盖。"""

    def test_returns_false_when_no_route_results(self) -> None:
        """无 route 执行结果时应返回 False。"""
        state: dict = {"step_results": {}}
        assert should_use_route_summary_prompt(state) is False

    def test_returns_false_when_step_results_not_dict(self) -> None:
        """step_results 非 dict 时应返回 False。"""
        state: dict = {"step_results": "invalid"}
        assert should_use_route_summary_prompt(state) is False

    def test_returns_true_when_route_executor_present(self) -> None:
        """有 route executor 结果时应返回 True。"""
        from app.agent.state import ExecutorResult

        state: dict = {
            "step_results": {
                "step_1": ExecutorResult(
                    step_id="step_1",
                    executor="route",
                    is_success=True,
                ),
            }
        }
        assert should_use_route_summary_prompt(state) is True


class TestShouldUseCompositePrompt:
    """复合 prompt 选择覆盖。"""

    def test_returns_false_when_single_executor(self) -> None:
        """仅 1 个 executor 时应返回 False。"""
        state: dict = {
            "step_results": {},
            "execution_plan": None,
        }
        assert should_use_composite_prompt(state) is False

    def test_returns_true_when_multi_executor_planned(self) -> None:
        """plan 中有 ≥2 个 executor 时应返回 True。"""
        from app.agent.state import ExecutionStep

        plan = type(
            "FakePlan",
            (),
            {
                "steps": [
                    ExecutionStep(
                        step_id="s1",
                        executor="route",
                        goal="路线规划",
                    ),
                    ExecutionStep(
                        step_id="s2",
                        executor="traffic",
                        goal="路况查询",
                    ),
                ]
            },
        )
        state: dict = {
            "step_results": {},
            "execution_plan": plan(),
        }
        assert should_use_composite_prompt(state) is True


class TestShouldApplyRoutePolicyFeeGuardrail:
    """路线+政策收费防误导护栏覆盖。"""

    def _make_state(
        self,
        message: str = "",
        execution_plan: object | None = None,
    ) -> dict:
        return {
            "latest_user_message": message,
            "step_results": {},
            "execution_plan": execution_plan,
        }

    def test_returns_false_when_no_route_and_rag_planned(self) -> None:
        """无 route/rag 时应返回 False。"""
        state = self._make_state("从杭州到北京过路费多少")
        assert (
            should_apply_route_policy_fee_guardrail(
                state,
                focus="收费判断",
                executed_executors=[],
            )
            is False
        )

    def test_returns_true_when_route_rag_planned_and_toll_message(self) -> None:
        """同时有 route/rag + 收费关键词 + focus 匹配时应返回 True。"""
        from app.agent.state import ExecutionStep

        plan = type(
            "FakePlan",
            (),
            {
                "steps": [
                    ExecutionStep(step_id="s1", executor="route", goal="路线"),
                    ExecutionStep(step_id="s2", executor="rag", goal="政策"),
                ]
            },
        )
        state = self._make_state(
            "从杭州到北京过路费多少", execution_plan=plan()
        )
        assert (
            should_apply_route_policy_fee_guardrail(
                state,
                focus="收费判断",
                executed_executors=["route", "rag"],
            )
            is True
        )

    def test_returns_false_when_toll_keyword_but_no_policy_focus(self) -> None:
        """有关键词但 focus 不匹配政策时应返回 False。"""
        from app.agent.state import ExecutionStep

        plan = type(
            "FakePlan",
            (),
            {
                "steps": [
                    ExecutionStep(step_id="s1", executor="route", goal="路线"),
                    ExecutionStep(step_id="s2", executor="rag", goal="政策"),
                ]
            },
        )
        state = self._make_state(
            "从杭州到北京过路费多少", execution_plan=plan()
        )
        assert (
            should_apply_route_policy_fee_guardrail(
                state,
                focus="路线推荐",
                executed_executors=["route", "rag"],
            )
            is False
        )
