"""Planner 核心路由行为基线。

该文件用矩阵形式固定当前兜底规则的关键行为。后续拆分 `planner.py`
时，应先保证这些核心映射不漂移，再逐步迁移内部策略。
"""

import pytest

from app.agent.core.planner import PlannerService
from app.agent.core.state import AgentState


class _FailingPlannerLlmClient:
    """让 Planner 稳定进入本地兜底规则，避免测试依赖真实 LLM。"""

    async def create_chat_completion(self, **_: object) -> object:
        """模拟 LLM 不可用。"""

        raise RuntimeError("planner llm disabled in characterization test")


@pytest.mark.parametrize(
    ("message", "primary_category", "recommended_route", "executors"),
    [
        ("你好", "general", "answer", ["answer"]),
        ("绿通政策是什么", "policy", "ragflow", ["rag", "answer"]),
        ("G25今天堵不堵", "traffic_status", "traffic", ["traffic", "answer"]),
        ("杭州到金华怎么走", "route_planning", "route", ["route", "answer"]),
        ("杭州东服务区充电桩情况怎么样？", "service_area", "service", ["service", "answer"]),
        ("浙江全省今天路况对比报表", "network_report", "report", ["report", "answer"]),
    ],
)
async def test_planner_fallback_core_route_matrix(
    message: str,
    primary_category: str,
    recommended_route: str,
    executors: list[str],
) -> None:
    """固定核心问题类型到 Agent 路由的当前映射。"""

    planner = PlannerService(llm_client=_FailingPlannerLlmClient())

    plan = await planner.build_plan_async(AgentState(latest_user_message=message))

    assert plan.primary_category == primary_category
    assert plan.recommended_route == recommended_route
    assert [step.executor for step in plan.steps] == executors
