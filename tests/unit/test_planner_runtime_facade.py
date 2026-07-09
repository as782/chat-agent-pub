from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage

from app.agent.core.state import AgentState, ExecutionStep
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.llm_plan_assembly_policy import LlmPlanAssemblyCallbacks
from app.agent.planning.primary_category_policy import (
    PlannerClassificationContext,
    PrimaryCategoryPolicyCallbacks,
    PrimaryCategoryPolicyConfig,
)
from app.agent.planning.runtime_facade import (
    PlannerRuntimeFacade,
    build_planner_runtime_facade,
)


class _FakePlannerLlmClient:
    def __init__(self, content: str) -> None:
        self._content = content
        self.last_kwargs: dict[str, object] | None = None

    async def create_chat_completion(self, **kwargs: object) -> AIMessage:
        self.last_kwargs = kwargs
        return AIMessage(content=self._content)


class _FakeSettings:
    resolved_planner_model = "planner-model"
    resolved_planner_base_url = "https://planner.example.com/v1"
    resolved_planner_api_key_value = "planner-key"
    openai_timeout_seconds = 60.0
    planner_timeout_seconds = 15.0
    planner_enable_thinking = True


def _build_runtime_facade(
    *,
    llm_client: _FakePlannerLlmClient | None = None,
    extract_json_payload=None,
    resolve_planner_classification=None,
    build_llm_plan_assembly_callbacks=None,
    coerce_steps=None,
    build_steps=None,
) -> PlannerRuntimeFacade:
    return PlannerRuntimeFacade(
        llm_client=llm_client,
        settings=_FakeSettings(),
        build_planner_messages=lambda state: [],
        extract_json_payload=extract_json_payload
        or (
            lambda raw_content: {
                "primary_category": "general",
                "need_clarification": False,
                "clarification_question": None,
                "steps": [],
            }
        ),
        coerce_primary_category=lambda value: value if isinstance(value, str) else None,
        resolve_planner_classification=resolve_planner_classification
        or (
            lambda **kwargs: PlannerClassificationContext(
                primary_category=kwargs["raw_primary_category"] or "general",
                general_tool_name=None,
            )
        ),
        build_llm_plan_assembly_callbacks=build_llm_plan_assembly_callbacks
        or (
            lambda: LlmPlanAssemblyCallbacks(
                extract_answer_metadata=lambda steps: None,
                should_rebuild_steps=lambda steps, primary_category, latest_user_message: False,
                build_steps=lambda *args: [],
                enrich_answer_metadata=(
                    lambda metadata, latest_user_message, primary_category: metadata
                ),
                should_ignore_llm_clarification=lambda latest_user_message, primary_category: False,
                coerce_bool=bool,
                finalization_callbacks=ExecutionPlanFinalizationCallbacks(
                    resolve_execution_mode=lambda steps: "single_step",
                    derive_recommended_route=lambda steps, primary_category, has_requested_tools: (
                        "answer"
                    ),
                ),
            )
        ),
        coerce_steps=coerce_steps
        or (
            lambda value, **kwargs: [
                ExecutionStep(
                    step_id="answer_1",
                    executor="answer",
                    goal="直接回答",
                    metadata={},
                )
            ]
        ),
        build_steps=build_steps
        or (
            lambda **kwargs: [
                ExecutionStep(
                    step_id="answer_1",
                    executor="answer",
                    goal="直接回答",
                    metadata={},
                )
            ]
        ),
        build_execution_plan_finalization_callbacks=lambda: ExecutionPlanFinalizationCallbacks(
            resolve_execution_mode=lambda steps: "single_step",
            derive_recommended_route=lambda steps, primary_category, has_requested_tools: "answer",
        ),
    )


@pytest.mark.asyncio
async def test_planner_runtime_facade_build_plan_with_llm_uses_planner_specific_settings() -> None:
    llm_client = _FakePlannerLlmClient("{}")
    facade = _build_runtime_facade(llm_client=llm_client)

    plan = await facade.build_plan_with_llm(AgentState(latest_user_message="hello"))

    assert llm_client.last_kwargs is not None
    assert llm_client.last_kwargs["model_name"] == "planner-model"
    assert llm_client.last_kwargs["base_url"] == "https://planner.example.com/v1"
    assert llm_client.last_kwargs["api_key"] == "planner-key"
    assert llm_client.last_kwargs["timeout_seconds"] == 15.0
    assert llm_client.last_kwargs["enable_thinking"] is True
    assert llm_client.last_kwargs["log_format"] == "curl"
    assert plan.primary_category == "general"
    assert [step.executor for step in plan.steps] == ["answer"]


def test_planner_runtime_facade_parse_llm_plan_rebuilds_steps_and_ignores_clarification() -> None:
    captured_build_steps: list[dict[str, object]] = []
    facade = _build_runtime_facade(
        extract_json_payload=lambda raw_content: {
            "primary_category": "route_planning",
            "need_clarification": True,
            "clarification_question": "需要 уточнение",
            "steps": [],
        },
        build_llm_plan_assembly_callbacks=lambda: LlmPlanAssemblyCallbacks(
            extract_answer_metadata=lambda steps: {"focus": "summary"},
            should_rebuild_steps=lambda steps, primary_category, latest_user_message: True,
            build_steps=lambda *args: (
                captured_build_steps.append(
                    {
                        "primary_category": args[0],
                        "has_requested_tools": args[1],
                        "general_tool_name": args[2],
                        "latest_user_message": args[3],
                        "answer_metadata": args[4],
                    }
                )
                or [
                    ExecutionStep(
                        step_id="route_1",
                        executor="route",
                        goal="查询路线",
                        metadata={},
                    )
                ]
            ),
            enrich_answer_metadata=lambda metadata, latest_user_message, primary_category: metadata,
            should_ignore_llm_clarification=lambda latest_user_message, primary_category: True,
            coerce_bool=bool,
            finalization_callbacks=ExecutionPlanFinalizationCallbacks(
                resolve_execution_mode=lambda steps: "single_step",
                derive_recommended_route=(
                    lambda steps, primary_category, has_requested_tools: "route"
                ),
            ),
        ),
        coerce_steps=lambda value, **kwargs: [
            ExecutionStep(
                step_id="answer_1",
                executor="answer",
                goal="回答",
                metadata={"focus": "summary"},
            )
        ],
    )

    plan = facade.parse_llm_plan(
        AgentState(latest_user_message="杭州到金华堵不堵"),
        AIMessage(content="{}"),
    )

    assert captured_build_steps == [
        {
            "primary_category": "route_planning",
            "has_requested_tools": False,
            "general_tool_name": None,
            "latest_user_message": "杭州到金华堵不堵",
            "answer_metadata": {"focus": "summary"},
        }
    ]
    assert plan.primary_category == "route_planning"
    assert plan.need_clarification is False
    assert plan.clarification_question is None
    assert [step.executor for step in plan.steps] == ["route"]


def test_planner_runtime_facade_build_fallback_plan_uses_classification_and_step_builder() -> None:
    captured_classification_calls: list[dict[str, object]] = []
    captured_build_steps_calls: list[dict[str, object]] = []
    facade = _build_runtime_facade(
        resolve_planner_classification=lambda **kwargs: (
            captured_classification_calls.append(kwargs)
            or PlannerClassificationContext(
                primary_category="traffic_status",
                general_tool_name=None,
            )
        ),
        build_steps=lambda **kwargs: (
            captured_build_steps_calls.append(kwargs)
            or [
                ExecutionStep(
                    step_id="traffic_1",
                    executor="traffic",
                    goal="查询路况",
                    metadata={},
                )
            ]
        ),
    )

    plan = facade.build_fallback_plan(
        AgentState(latest_user_message="G60现在堵吗", requested_tool_names=[])
    )

    assert captured_classification_calls == [
        {
            "latest_user_message": "G60现在堵吗",
            "requested_tool_names": [],
            "raw_primary_category": None,
        }
    ]
    assert captured_build_steps_calls == [
        {
            "primary_category": "traffic_status",
            "has_requested_tools": False,
            "general_tool_name": None,
            "latest_user_message": "G60现在堵吗",
        }
    ]
    assert plan.primary_category == "traffic_status"
    assert [step.executor for step in plan.steps] == ["traffic"]


def test_build_planner_runtime_facade_wires_service_callables() -> None:
    calls: list[dict[str, object]] = []

    class _FakeService:
        def __init__(self) -> None:
            self._step_metadata_facade = type(
                "_FakeStepMetadataFacade",
                (),
                {"enrich_step_metadata": staticmethod(lambda **kwargs: kwargs["metadata"])},
            )()

        def _build_planner_messages(self, state):
            return []

        def _extract_json_payload(self, raw_content):
            return {}

        def _coerce_primary_category(self, value):
            return value if isinstance(value, str) else None

        def _extract_step_metadata(self, steps, *, executor):
            return None

        def _enrich_step_metadata(
            self,
            *,
            executor,
            metadata,
            latest_user_message,
            primary_category,
        ):
            return metadata

        def _coerce_bool(self, value):
            return bool(value)

        def _build_execution_plan_finalization_callbacks(self):
            return ExecutionPlanFinalizationCallbacks(
                resolve_execution_mode=lambda steps: "single_step",
                derive_recommended_route=(
                    lambda steps, primary_category, has_requested_tools: "traffic"
                ),
            )

        _looks_like_od_policy_query = staticmethod(lambda message: False)
        _infer_policy_subject = staticmethod(lambda message: None)
        _looks_like_green_channel_free_query = staticmethod(lambda message, subject=None: False)
        _looks_like_od_query = staticmethod(lambda message: False)
        _looks_like_od_toll_query = staticmethod(lambda message: False)

        @staticmethod
        def _build_static_policy_bundle():
            return type(
                "_FakeStaticPolicyBundle",
                (),
                {
                    "primary_category_callbacks": PrimaryCategoryPolicyCallbacks(
                        extract_explicit_road_targets=lambda message: [],
                        looks_like_od_query=lambda message: False,
                        has_direct_traffic_target=lambda message: (
                            calls.append({"kind": "classify", "message": message}) or True
                        ),
                        looks_like_traffic_status_query=lambda message: (
                            calls.append({"kind": "status_query", "message": message})
                            or ("堵" in message)
                        ),
                        infer_policy_subject=lambda message: None,
                        looks_like_green_channel_free_query=lambda message, subject: False,
                        looks_like_knowledge_support_query=lambda message: False,
                        looks_like_explicit_route_query=lambda message: False,
                        looks_like_od_toll_query=lambda message: False,
                        looks_like_od_policy_query=lambda message: False,
                        should_force_multi_road_traffic=lambda message: False,
                        resolve_general_tool_name=lambda message: None,
                    ),
                    "primary_category_config": PrimaryCategoryPolicyConfig(
                        network_scope_keywords=("全省",),
                        network_traffic_keywords=("路况", "堵"),
                        direct_traffic_target_keywords=("收费站",),
                    ),
                },
            )()

    facade = build_planner_runtime_facade(
        service=_FakeService(),
        llm_client=None,
        settings=_FakeSettings(),
        clarification_policy_scope_keywords=("绿通", "绿色通道"),
    )

    plan = facade.build_fallback_plan(
        AgentState(latest_user_message="G60现在堵吗", requested_tool_names=[])
    )

    assert plan.primary_category == "traffic_status"
    assert [step.executor for step in plan.steps] == ["traffic", "answer"]
    assert calls
    assert all(call == {"kind": "classify", "message": "G60现在堵吗"} for call in calls)
