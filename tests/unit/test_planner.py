"""Planner 服务单元测试。"""

import logging

from langchain_core.messages import AIMessage

from app.agent.planner import PlannerService
from app.agent.state import AgentState
from app.core.config import Settings


class _FakePlannerLlmClient:
    """最小 LLM planner 测试桩。"""

    def __init__(self, content: str) -> None:
        self._content = content
        self.last_kwargs: dict[str, object] | None = None

    async def create_chat_completion(self, **_: object) -> AIMessage:
        self.last_kwargs = _
        if self._content == "error":
            raise RuntimeError("LLM Error")
        return AIMessage(
            content=self._content,
            response_metadata={"finish_reason": "stop"},
            usage_metadata={"input_tokens": 10, "output_tokens": 20, "total_tokens": 30},
        )


class _RoutePlannerLlmClient:
    """模拟 LLM 把施工日期区间误判成路线规划。"""

    async def create_chat_completion(self, **_: object) -> AIMessage:
        return AIMessage(
            content=(
                '{"primary_category":"route_planning","need_clarification":false,'
                '"steps":[{"step_id":"route_1","executor":"route",'
                '"goal":"规划路线","metadata":{"origin":"6月2号",'
                '"destination":"6月4号杭州方向有哪些施工计划"}},'
                '{"step_id":"construction_1","executor":"construction",'
                '"goal":"查询施工计划","depends_on":["route_1"],"metadata":{"road":"G60"}},'
                '{"step_id":"answer_1","executor":"answer","goal":"回答"}]}'
            )
        )


class _RoadDirectionConstructionRoutePlannerLlmClient:
    """模拟 LLM 把道路方向施工查询误判成路线规划。"""

    async def create_chat_completion(self, **_: object) -> AIMessage:
        return AIMessage(
            content=(
                '{"primary_category":"route_planning","need_clarification":false,'
                '"steps":[{"step_id":"route_1","executor":"route",'
                '"goal":"规划路线","metadata":{"origin":"G60",'
                '"destination":"杭州方向前天有哪些施工计划"}},'
                '{"step_id":"construction_1","executor":"construction",'
                '"goal":"查询施工计划","depends_on":["route_1"],"metadata":{"road":"G60"}},'
                '{"step_id":"answer_1","executor":"answer","goal":"回答"}]}'
            )
        )


async def test_planner_can_use_llm_output() -> None:
    """验证 LLM planner 能够正确解析 LLM 返回的 JSON。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "route_planning",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "rag_1",
                  "executor": "rag",
                  "goal": "检索政策要求",
                  "depends_on": [],
                  "can_run_in_parallel": true,
                  "metadata": {}
                },
                {
                  "step_id": "route_1",
                  "executor": "route",
                  "goal": "查询路线规划",
                  "depends_on": [],
                  "can_run_in_parallel": true,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "汇总回答",
                  "depends_on": ["rag_1", "route_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="杭州到金华怎么走，并说明是否符合高速清障标准？")
    )

    assert plan.primary_category == "policy"
    assert plan.execution_mode == "multi_step"
    assert plan.recommended_route == "ragflow"
    assert [step.executor for step in plan.steps] == ["rag", "route", "answer"]


async def test_planner_falls_back_when_llm_raises_error() -> None:
    """LLM 客户端抛出异常时，应使用兜底规则。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(AgentState(latest_user_message="发生错误"))

    assert plan.primary_category == "general"
    assert plan.recommended_route == "answer"
    assert [step.executor for step in plan.steps] == ["answer"]


async def test_planner_prefers_dedicated_base_url(monkeypatch) -> None:
    """Planner should use its dedicated base URL when configured."""

    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("PLANNER_BASE_URL", "https://planner.example.com/v1")
    monkeypatch.setenv("PLANNER_MODEL", "planner-model")
    fake_llm_client = _FakePlannerLlmClient(
        """
        {
          "primary_category": "general",
          "need_clarification": false,
          "clarification_question": null,
          "steps": [
            {
              "step_id": "answer_1",
              "executor": "answer",
              "goal": "Directly answer the user",
              "depends_on": [],
              "can_run_in_parallel": false,
              "metadata": {}
            }
          ]
        }
        """
    )
    planner = PlannerService(llm_client=fake_llm_client)

    await planner.build_plan_async(AgentState(latest_user_message="hello"))

    assert fake_llm_client.last_kwargs is not None
    assert fake_llm_client.last_kwargs["model_name"] == "planner-model"
    assert fake_llm_client.last_kwargs["base_url"] == "https://planner.example.com/v1"
    assert fake_llm_client.last_kwargs["log_format"] == "curl"


async def test_planner_does_not_treat_construction_date_range_as_od_route() -> None:
    """施工日期区间中的“到”不得被误判为 OD 路线规划。"""

    plan = await PlannerService(llm_client=_RoutePlannerLlmClient()).build_plan_async(
        AgentState(latest_user_message="G60 6月2号到6月4号杭州方向有哪些施工计划")
    )

    assert [step.executor for step in plan.steps] == ["construction", "answer"]
    assert plan.recommended_route == "construction"
    assert plan.steps[0].metadata["direction"] == "杭州方向"


async def test_planner_does_not_treat_road_direction_construction_query_as_od_route() -> None:
    """道路 + 往/到 + 方向 + 施工计划应走施工筛选，不应触发 OD 路线规划。"""

    planner = PlannerService(llm_client=_RoadDirectionConstructionRoutePlannerLlmClient())

    for message in (
        "G60往杭州方向前天有哪些施工计划",
        "G60到杭州方向前天有哪些施工计划",
        "G60杭州方向前天有哪些施工计划",
        "前天G60杭州方向有哪些施工计划",
        "G60杭向前天有哪些施工计划",
    ):
        plan = await planner.build_plan_async(AgentState(latest_user_message=message))

        assert [step.executor for step in plan.steps] == ["construction", "answer"]
        assert plan.recommended_route == "construction"
        assert plan.steps[0].metadata["road_code"] == "G60"
        assert plan.steps[0].metadata["direction"] in {"杭州方向", "杭向"}


async def test_planner_prefers_dedicated_api_key(monkeypatch) -> None:
    """Planner should use its dedicated API key when configured."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("PLANNER_API_KEY", "planner-test-key")
    fake_llm_client = _FakePlannerLlmClient(
        """
        {
          "primary_category": "general",
          "need_clarification": false,
          "clarification_question": null,
          "steps": [
            {
              "step_id": "answer_1",
              "executor": "answer",
              "goal": "Directly answer the user",
              "depends_on": [],
              "can_run_in_parallel": false,
              "metadata": {}
            }
          ]
        }
        """
    )
    planner = PlannerService(llm_client=fake_llm_client)

    await planner.build_plan_async(AgentState(latest_user_message="hello"))

    assert fake_llm_client.last_kwargs is not None
    assert fake_llm_client.last_kwargs["api_key"] == "planner-test-key"


async def test_planner_prefers_dedicated_timeout(monkeypatch) -> None:
    """Planner should use its dedicated timeout when configured."""

    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("PLANNER_TIMEOUT_SECONDS", "15")
    fake_llm_client = _FakePlannerLlmClient(
        """
        {
          "primary_category": "general",
          "need_clarification": false,
          "clarification_question": null,
          "steps": [
            {
              "step_id": "answer_1",
              "executor": "answer",
              "goal": "Directly answer the user",
              "depends_on": [],
              "can_run_in_parallel": false,
              "metadata": {}
            }
          ]
        }
        """
    )
    planner = PlannerService(llm_client=fake_llm_client)

    await planner.build_plan_async(AgentState(latest_user_message="hello"))

    assert fake_llm_client.last_kwargs is not None
    assert fake_llm_client.last_kwargs["timeout_seconds"] == 15.0


async def test_planner_uses_configured_thinking_flag(monkeypatch) -> None:
    """Planner should respect its dedicated thinking toggle when configured."""

    monkeypatch.setenv("PLANNER_ENABLE_THINKING", "true")
    fake_llm_client = _FakePlannerLlmClient(
        """
        {
          "primary_category": "general",
          "need_clarification": false,
          "clarification_question": null,
          "steps": [
            {
              "step_id": "answer_1",
              "executor": "answer",
              "goal": "Directly answer the user",
              "depends_on": [],
              "can_run_in_parallel": false,
              "metadata": {}
            }
          ]
        }
        """
    )
    planner = PlannerService(llm_client=fake_llm_client)

    await planner.build_plan_async(AgentState(latest_user_message="hello"))

    assert fake_llm_client.last_kwargs is not None
    assert fake_llm_client.last_kwargs["enable_thinking"] is True


async def test_planner_falls_back_to_main_api_key_when_dedicated_key_blank(monkeypatch) -> None:
    """Planner should fall back to main API key when dedicated key is blank."""

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-key")
    monkeypatch.setenv("PLANNER_API_KEY", "   ")
    fake_llm_client = _FakePlannerLlmClient(
        """
        {
          "primary_category": "general",
          "need_clarification": false,
          "clarification_question": null,
          "steps": [
            {
              "step_id": "answer_1",
              "executor": "answer",
              "goal": "Directly answer the user",
              "depends_on": [],
              "can_run_in_parallel": false,
              "metadata": {}
            }
          ]
        }
        """
    )
    planner = PlannerService(llm_client=fake_llm_client)

    await planner.build_plan_async(AgentState(latest_user_message="hello"))

    assert fake_llm_client.last_kwargs is not None
    assert fake_llm_client.last_kwargs["api_key"] is None


async def test_planner_falls_back_to_main_timeout_when_dedicated_timeout_missing(monkeypatch) -> None:
    """Planner should fall back to main timeout when dedicated timeout is missing."""

    fake_llm_client = _FakePlannerLlmClient(
        """
        {
          "primary_category": "general",
          "need_clarification": false,
          "clarification_question": null,
          "steps": [
            {
              "step_id": "answer_1",
              "executor": "answer",
              "goal": "Directly answer the user",
              "depends_on": [],
              "can_run_in_parallel": false,
              "metadata": {}
            }
          ]
        }
        """
    )
    planner = PlannerService(
        llm_client=fake_llm_client,
        settings=Settings.model_construct(
            openai_timeout_seconds=60.0,
            openai_enable_thinking=None,
            planner_timeout_seconds=None,
            planner_api_key=None,
            planner_base_url=None,
            planner_model=None,
            planner_enable_thinking=None,
        ),
    )

    await planner.build_plan_async(AgentState(latest_user_message="hello"))

    assert fake_llm_client.last_kwargs is not None
    assert fake_llm_client.last_kwargs["timeout_seconds"] == 60.0


async def test_planner_fallback_handles_explicit_tools() -> None:
    """当发生兜底且用户显式请求工具时，应生成包含 tool 的保底计划。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("not-json"))

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="使用计算器", requested_tool_names=["calculator"])
    )

    assert plan.primary_category == "general"
    assert plan.recommended_route == "tool"
    assert [step.executor for step in plan.steps] == ["tool", "answer"]


async def test_planner_fallback_can_classify_service_area() -> None:
    """当 LLM planner 失败时，应能识别服务区查询问题。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="杭州东服务区充电桩情况怎么样？")
    )

    assert plan.primary_category == "service_area"
    assert plan.recommended_route == "service"
    assert [step.executor for step in plan.steps] == ["service", "answer"]


async def test_planner_normalizes_province_wide_traffic_to_network_report() -> None:
    """全省整体路况类问题应纠偏到 network_report。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "traffic_status",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "traffic_1",
                  "executor": "traffic",
                  "goal": "查询路况",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "输出结果",
                  "depends_on": ["traffic_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="请提供浙江省内高速实时路况")
    )

    assert plan.primary_category == "network_report"
    assert plan.recommended_route == "report"
    assert [step.executor for step in plan.steps] == ["report", "answer"]


async def test_planner_fallback_normalizes_province_wide_traffic_to_network_report() -> None:
    """兜底规则下也应把全省整体路况问题归入 network_report。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="请对比给出浙江省内整体高速路况")
    )

    assert plan.primary_category == "network_report"
    assert plan.recommended_route == "report"
    assert [step.executor for step in plan.steps] == ["report", "answer"]


async def test_planner_rejects_report_classification_for_single_province_name() -> None:
    """单独省名不应被 LLM 误判成 network_report。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "network_report",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "report_1",
                  "executor": "report",
                  "goal": "汇总路网",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "输出结果",
                  "depends_on": ["report_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="浙江"))

    assert plan.primary_category == "general"
    assert plan.recommended_route == "answer"
    assert [step.executor for step in plan.steps] == ["answer"]


async def test_planner_rewrites_od_traffic_misclassified_as_report_to_route() -> None:
    """OD 路况问题即使被 LLM 误判成 report，也要纠正回 route。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "network_report",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "report_1",
                  "executor": "report",
                  "goal": "汇总路网",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "输出结果",
                  "depends_on": ["report_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="贵州到浙江堵不堵"))

    assert plan.primary_category == "route_planning"
    assert plan.recommended_route == "route"
    assert [step.executor for step in plan.steps] == ["route", "answer"]


async def test_planner_routes_current_time_to_builtin_tool() -> None:
    """当前时间类问题应保持 general 分类，但走 tool -> answer。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "general",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "直接回答用户",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="当前时间"))

    assert plan.primary_category == "general"
    assert plan.recommended_route == "answer"
    assert [step.executor for step in plan.steps] == ["answer"]


async def test_planner_routes_calculation_to_builtin_tool() -> None:
    """简单计算问题应保持 general 分类，但走 tool -> answer。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "general",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "直接回答用户",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="1+2"))

    assert plan.primary_category == "general"
    assert plan.recommended_route == "answer"
    assert [step.executor for step in plan.steps] == ["answer"]


async def test_planner_routes_expression_with_chinese_symbols_to_builtin_tool() -> None:
    """带中文破折号和问号的纯算式也应走计算工具。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "general",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "直接回答用户",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="120—4+44*73*12=？")
    )

    assert plan.primary_category == "general"
    assert plan.recommended_route == "answer"
    assert [step.executor for step in plan.steps] == ["answer"]


async def test_planner_logs_formatted_execution_plan_once(caplog) -> None:
    """Planner 应只输出一条格式化后的执行计划日志。"""

    caplog.set_level(logging.INFO, logger="app.agent.planner")
    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "general",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "Directly answer the user",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    await planner.build_plan_async(AgentState(latest_user_message="hello"))

    planner_log_messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == "app.agent.planner"
    ]
    assert len(planner_log_messages) == 1
    assert planner_log_messages[0].startswith("Planner execution plan:\n")
    assert '"primary_category": "general"' in caplog.text


async def test_planner_logs_final_execution_plan(caplog) -> None:
    """Planner should log the normalized execution plan used for actual routing."""

    caplog.set_level(logging.INFO, logger="app.agent.planner")
    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    await planner.build_plan_async(AgentState(latest_user_message="杭州到金华堵不堵"))

    assert "Planner execution plan:" in caplog.text
    assert '"primary_category": "route_planning"' in caplog.text
    assert '"executor": "route"' in caplog.text
    assert '"executor": "traffic"' not in caplog.text


async def test_planner_fallback_routes_direct_traffic_question_to_traffic() -> None:
    """单条道路路况问题应直接走 traffic -> answer。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(AgentState(latest_user_message="G25今天堵不堵"))

    assert plan.primary_category == "traffic_status"
    assert plan.recommended_route == "traffic"
    assert [step.executor for step in plan.steps] == ["traffic", "answer"]


async def test_planner_fallback_recognizes_toll_station_road_attribution_query() -> None:
    """收费站属于哪条高速这类问法应走 traffic，并补齐标准道路字段。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(AgentState(latest_user_message="佛堂收费站在哪条高速"))

    assert plan.primary_category == "traffic_status"
    assert plan.recommended_route == "traffic"
    assert [step.executor for step in plan.steps] == ["traffic", "answer"]
    traffic_step = plan.steps[0]
    assert traffic_step.metadata["toll_station"] == "佛堂收费站"
    assert traffic_step.metadata["road"] == "G1512"
    assert traffic_step.metadata["road_code"] == "G1512"
    assert traffic_step.metadata["road_name"] == "甬金高速"
    assert traffic_step.metadata["target"] == "佛堂收费站"
    assert traffic_step.metadata["focus"] == "road_attribution"


async def test_planner_fallback_keeps_toll_station_status_query_on_traffic_status() -> None:
    """收费站堵吗仍应保持 traffic 查询，且焦点应是通行状态而不是归属。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(AgentState(latest_user_message="佛堂收费站堵吗"))

    assert plan.primary_category == "traffic_status"
    assert plan.recommended_route == "traffic"
    traffic_step = plan.steps[0]
    assert traffic_step.metadata["toll_station"] == "佛堂收费站"
    assert traffic_step.metadata["road"] == "G1512"
    assert traffic_step.metadata["road_code"] == "G1512"
    assert traffic_step.metadata["road_name"] == "甬金高速"
    assert traffic_step.metadata["focus"] == "congestion"


def test_planner_does_not_treat_toll_station_attribution_phrase_as_explicit_road() -> None:
    """收费站归属问法里的关系短语不应被识别成真实道路。"""

    assert PlannerService._extract_explicit_road_targets("佛堂收费站在哪条高速") == []
    assert PlannerService._extract_explicit_road_targets("佛堂收费站所属高速公路") == []
    assert PlannerService._extract_explicit_road_targets("佛堂收费站 位置 所属高速") == []


def test_planner_normalizes_wrong_llm_road_hint_for_toll_station_attribution() -> None:
    """当 LLM 给出错误道路提示时，收费站归属问法仍应优先回归收费站目录映射。"""

    normalized = PlannerService._normalize_traffic_metadata(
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
    )

    assert normalized["road"] == "G1512"
    assert normalized["road_code"] == "G1512"
    assert normalized["road_name"] == "甬金高速"


async def test_planner_fallback_routes_policy_question_to_rag() -> None:
    """政策问题应直接走 rag -> answer。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(AgentState(latest_user_message="绿通政策是什么"))

    assert plan.primary_category == "policy"
    assert plan.recommended_route == "ragflow"
    assert [step.executor for step in plan.steps] == ["rag", "answer"]


async def test_planner_routes_etc_support_question_to_rag() -> None:
    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "general",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "step_1",
                  "executor": "tool",
                  "goal": "调用ETC挂失或补办相关的工具服务",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {
                    "service_type": "etc_loss",
                    "action": "loss_report"
                  }
                },
                {
                  "step_id": "step_2",
                  "executor": "answer",
                  "goal": "告知用户ETC卡挂失或补办的流程和结果",
                  "depends_on": ["step_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="我的etc卡找不到了"))

    assert plan.primary_category == "policy"
    assert plan.recommended_route == "ragflow"
    assert [step.executor for step in plan.steps] == ["rag", "answer"]
    rag_step = plan.steps[0]
    assert rag_step.metadata["query"] == "我的etc卡找不到了"
    assert rag_step.metadata["query_type"] == "service_process"
    assert rag_step.metadata["focus"] == "业务办理与处置流程"

    invoice_plan = await planner.build_plan_async(AgentState(latest_user_message="高速发票怎么开"))
    assert invoice_plan.primary_category == "policy"
    assert invoice_plan.recommended_route == "ragflow"
    assert [step.executor for step in invoice_plan.steps] == ["rag", "answer"]
    assert invoice_plan.steps[0].metadata["query_type"] == "service_process"

    record_plan = await planner.build_plan_async(
        AgentState(latest_user_message="通行记录查不到怎么办")
    )
    assert record_plan.primary_category == "policy"
    assert record_plan.recommended_route == "ragflow"
    assert [step.executor for step in record_plan.steps] == ["rag", "answer"]


async def test_planner_fallback_routes_network_report_question_to_report() -> None:
    """全省路况对比报表问题应直接走 report -> answer。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(AgentState(latest_user_message="浙江全省今天路况对比报表"))

    assert plan.primary_category == "network_report"
    assert plan.recommended_route == "report"
    assert [step.executor for step in plan.steps] == ["report", "answer"]


def test_planner_keeps_generic_highway_realtime_traffic_on_report_route() -> None:
    """没有具体道路对象的高速实时路况，应保留为网络汇总而不是单路况查询。"""

    message = "请提供高速实时路况"

    assert PlannerService._extract_explicit_road_targets(message) == []
    assert PlannerService._has_direct_traffic_target(message) is False
    assert (
        PlannerService._infer_primary_category(
            latest_user_message=message,
            has_requested_tools=False,
        )
        == "network_report"
    )
    assert (
        PlannerService._normalize_primary_category(
            latest_user_message=message,
            primary_category="network_report",
        )
        == "network_report"
    )


async def test_planner_fallback_routes_od_congestion_to_route_only() -> None:
    """OD + 拥堵问题应走 route -> answer。"""

    planner = PlannerService(llm_client=_FakePlannerLlmClient("error"))

    plan = await planner.build_plan_async(AgentState(latest_user_message="杭州到金华堵不堵"))

    assert plan.primary_category == "route_planning"
    assert plan.execution_mode == "single_step"
    assert plan.recommended_route == "route"
    assert [step.executor for step in plan.steps] == ["route", "answer"]


async def test_planner_ignores_od_clarification_and_keeps_route_only_plan() -> None:
    """OD 问句里的 route/traffic 澄清不应打断可执行计划。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "route_planning",
              "need_clarification": true,
              "clarification_question": "请问您是想查询北京到上海的行车路线，还是想询问两地路况是否拥堵？",
              "steps": []
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="北京到上海堵吗"))

    assert plan.primary_category == "route_planning"
    assert plan.need_clarification is False
    assert plan.clarification_question is None
    assert plan.execution_mode == "single_step"
    assert plan.recommended_route == "route"
    assert [step.executor for step in plan.steps] == ["route", "answer"]


async def test_planner_preserves_answer_metadata_when_rebuilding_route_plan() -> None:
    """当 route_planning 计划被规则重建时，answer 元数据仍应保留。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "traffic_status",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "traffic_1",
                  "executor": "traffic",
                  "goal": "查询衢州至杭州路段的实时路况及拥堵情况",
                  "depends_on": [],
                  "can_run_in_parallel": true,
                  "metadata": {
                    "road_name": "沪昆高速",
                    "road_code": "G60",
                    "road": "G60",
                    "target": "衢州至杭州路段",
                    "direction": "衢州至杭州方向"
                  }
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "根据路况查询结果回答用户关于衢州到杭州是否拥堵的问题",
                  "depends_on": ["traffic_1"],
                  "can_run_in_parallel": false,
                  "metadata": {
                    "response_type": "natural_language",
                    "focus": "拥堵状态"
                  }
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="衢州到杭州堵不堵"))

    assert plan.primary_category == "route_planning"
    assert [step.executor for step in plan.steps] == ["route", "answer"]
    answer_step = plan.steps[1]
    assert answer_step.metadata["response_type"] == "natural_language"
    assert answer_step.metadata["focus"] == "拥堵状态"


async def test_planner_keeps_llm_route_plan_when_it_is_valid() -> None:
    """当 LLM 已经给出有效步骤时，应保留其原始计划，只做合法性补齐。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "route_planning",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "route_1",
                  "executor": "route",
                  "goal": "查询路线",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "总结结果",
                  "depends_on": ["route_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="杭州到金华堵不堵"))

    assert plan.primary_category == "route_planning"
    assert plan.recommended_route == "route"
    assert [step.executor for step in plan.steps] == ["route", "answer"]


async def test_planner_enriches_od_step_metadata_from_user_message() -> None:
    """LLM 已经给出 route 步骤时，planner 仍应补齐 OD 元数据但不引入 traffic。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "route_planning",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "route_1",
                  "executor": "route",
                  "goal": "查询宁波到杭州的推荐路线",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "总结路线结果并回答用户",
                  "depends_on": ["route_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(AgentState(latest_user_message="宁波到杭州怎么走？"))

    assert plan.execution_mode == "single_step"
    route_step = plan.steps[0]
    answer_step = plan.steps[1]
    assert route_step.metadata["origin"] == "宁波"
    assert route_step.metadata["destination"] == "杭州"
    assert route_step.metadata["query"] == "宁波到杭州怎么走？"
    assert route_step.metadata["query_intent"] == "route_planning"
    assert answer_step.depends_on == ["route_1"]


async def test_planner_prefers_llm_route_metadata_for_od_toll_query() -> None:
    """收费型 OD 查询应保留 LLM 给出的 route metadata，不要被纠偏成 traffic。"""

    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "route_planning",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "step_1_route",
                  "executor": "route",
                  "goal": "获取从杭州南站到南庄兜站的路线规划信息，包括收费情况",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {
                    "origin": "杭州南站",
                    "destination": "南庄兜站",
                    "travel_mode": "driving",
                    "query": "杭州南站到南庄兜站收费多少",
                    "query_intent": "route_planning"
                  }
                },
                {
                  "step_id": "step_2_answer",
                  "executor": "answer",
                  "goal": "根据路线规划信息，返回从杭州南站到南庄兜站的收费标准和费用",
                  "depends_on": ["step_1_route"],
                  "can_run_in_parallel": false,
                  "metadata": {
                    "response_type": "cost",
                    "focus": "toll_fee"
                  }
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="杭州南站到南庄兜站收费多少？")
    )

    assert plan.primary_category == "route_planning"
    assert plan.recommended_route == "route"
    assert [step.executor for step in plan.steps] == ["route", "answer"]
    route_step = plan.steps[0]
    assert route_step.metadata["origin"] == "杭州南站"
    assert route_step.metadata["destination"] == "南庄兜站"
    assert route_step.metadata["query"] == "杭州南站到南庄兜站收费多少"
    assert route_step.metadata["query_intent"] == "route_planning"


async def test_planner_routes_od_policy_questions_to_route_and_rag() -> None:
    planner = PlannerService(llm_client=None)

    cargo_plan = await planner.build_plan_async(
        AgentState(latest_user_message="我用货车拉哈密瓜从杭州到宁波，最多能装多少，有什么要求？")
    )

    assert cargo_plan.primary_category == "route_planning"
    assert cargo_plan.execution_mode == "multi_step"
    assert cargo_plan.recommended_route == "route"
    assert [step.executor for step in cargo_plan.steps] == ["route", "rag", "answer"]
    route_step = cargo_plan.steps[0]
    rag_step = cargo_plan.steps[1]
    answer_step = cargo_plan.steps[2]
    assert route_step.metadata["origin"] == "杭州"
    assert route_step.metadata["destination"] == "宁波"
    assert rag_step.metadata["query_type"] == "policy_interpretation"
    assert rag_step.metadata["focus"] == "路线费用与通行政策规则"
    assert answer_step.depends_on == ["route_1", "rag_1"]

    vehicle_plan = await planner.build_plan_async(
        AgentState(latest_user_message="收割机从杭州到宁波要交多少费用")
    )
    assert [step.executor for step in vehicle_plan.steps] == ["route", "rag", "answer"]
    assert vehicle_plan.steps[0].metadata["origin"] == "杭州"
    assert vehicle_plan.steps[0].metadata["destination"] == "宁波"
    assert vehicle_plan.steps[1].metadata["subject"] == "收割机"
    assert vehicle_plan.steps[1].metadata["focus"] == "政策资格判断与路线收费说明"
    assert "联合收割机 跨区作业 免费通行" in vehicle_plan.steps[1].metadata["keywords"]
    assert vehicle_plan.steps[2].metadata["focus"] == "政策资格判断与路线收费说明"

    ordinary_route_plan = await planner.build_plan_async(
        AgentState(latest_user_message="我开车从杭州到宁波收费多少")
    )
    assert [step.executor for step in ordinary_route_plan.steps] == ["route", "answer"]


async def test_planner_rebuilds_llm_route_only_plan_for_od_policy_questions() -> None:
    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "route_planning",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "route_1",
                  "executor": "route",
                  "goal": "查询路线",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "总结结果",
                  "depends_on": ["route_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="农机从绍兴到宁波免费通行有什么规定？")
    )

    assert [step.executor for step in plan.steps] == ["route", "rag", "answer"]
    assert plan.steps[0].metadata["origin"] == "绍兴"
    assert plan.steps[0].metadata["destination"] == "宁波"
    assert plan.steps[2].depends_on == ["route_1", "rag_1"]


async def test_planner_rebuilds_general_plan_for_subject_free_policy_questions() -> None:
    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "general",
              "need_clarification": true,
              "clarification_question": "请补充具体免费场景",
              "steps": [
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "直接回复用户",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="甲鱼能免费吗")
    )

    assert plan.primary_category == "policy"
    assert plan.need_clarification is False
    assert [step.executor for step in plan.steps] == ["rag", "answer"]
    assert plan.steps[0].metadata["subject"] == "甲鱼"
    assert plan.steps[0].metadata["query_type"] == "policy_scope_check"


async def test_planner_routes_motorcycle_highway_access_to_policy_with_zhejiang_keywords() -> None:
    planner = PlannerService(llm_client=None)

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="摩托车能上吗")
    )

    assert plan.primary_category == "policy"
    assert [step.executor for step in plan.steps] == ["rag", "answer"]
    assert plan.steps[0].metadata["query_type"] == "policy_interpretation"
    assert plan.steps[0].metadata["focus"] == "浙江省高速公路摩托车通行规定"
    assert "浙江省 摩托车 高速公路 禁止进入" in plan.steps[0].metadata["keywords"]


async def test_planner_rebuilds_llm_traffic_plan_for_motorcycle_highway_access() -> None:
    planner = PlannerService(
        llm_client=_FakePlannerLlmClient(
            """
            {
              "primary_category": "traffic_status",
              "need_clarification": false,
              "clarification_question": null,
              "steps": [
                {
                  "step_id": "traffic_1",
                  "executor": "traffic",
                  "goal": "查询实时路况",
                  "depends_on": [],
                  "can_run_in_parallel": false,
                  "metadata": {}
                },
                {
                  "step_id": "answer_1",
                  "executor": "answer",
                  "goal": "总结路况",
                  "depends_on": ["traffic_1"],
                  "can_run_in_parallel": false,
                  "metadata": {}
                }
              ]
            }
            """
        )
    )

    plan = await planner.build_plan_async(
        AgentState(latest_user_message="摩托车能上高速吗")
    )

    assert plan.primary_category == "policy"
    assert [step.executor for step in plan.steps] == ["rag", "answer"]
    assert "浙江省高速公路运行管理办法 摩托车" in plan.steps[0].metadata["keywords"]
