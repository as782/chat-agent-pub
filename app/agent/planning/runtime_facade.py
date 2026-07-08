"""Planner 运行时 facade。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage

from app.agent.core.state import AgentState, ExecutionPlan, ExecutionStep, ProblemCategory
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.fallback_plan_policy import (
    FallbackPlanCallbacks,
    build_fallback_plan,
)
from app.agent.planning.llm_plan_assembly_policy import (
    LlmPlanAssemblyCallbacks,
    build_execution_plan,
    normalize_clarification,
    resolve_steps_from_llm_plan,
)
from app.agent.planning.planner_callback_factory import (
    build_planner_coerce_steps,
    build_planner_llm_plan_assembly_callbacks,
    build_planner_should_ignore_llm_clarification,
    build_planner_should_rebuild_steps_for_primary_category,
    build_planner_steps,
)
from app.agent.planning.planner_payload_policy import extract_json_payload
from app.agent.planning.primary_category_policy import (
    PlannerClassificationContext,
    coerce_primary_category,
    resolve_planner_classification,
)
from app.agent.planning.step_contract_policy import coerce_bool, extract_step_metadata
from app.clients.llm_client import LlmClient, LlmInputMessage
from app.core.config import Settings


class PlannerRuntimeFacade:
    """封装 Planner 的 LLM 调用、LLM 结果解析与 fallback 计划构造。"""

    def __init__(
        self,
        *,
        llm_client: LlmClient | None,
        settings: Settings,
        build_planner_messages: Callable[[AgentState], list[LlmInputMessage]],
        extract_json_payload: Callable[[str], dict[str, Any]],
        coerce_primary_category: Callable[[object], ProblemCategory | None],
        resolve_planner_classification: Callable[..., PlannerClassificationContext],
        build_llm_plan_assembly_callbacks: Callable[[], LlmPlanAssemblyCallbacks],
        coerce_steps: Callable[..., list[ExecutionStep]],
        build_steps: Callable[..., list[ExecutionStep]],
        build_execution_plan_finalization_callbacks: Callable[
            [],
            ExecutionPlanFinalizationCallbacks,
        ],
    ) -> None:
        self._llm_client = llm_client
        self._settings = settings
        self._build_planner_messages = build_planner_messages
        self._extract_json_payload = extract_json_payload
        self._coerce_primary_category = coerce_primary_category
        self._resolve_planner_classification = resolve_planner_classification
        self._build_llm_plan_assembly_callbacks = build_llm_plan_assembly_callbacks
        self._coerce_steps = coerce_steps
        self._build_steps = build_steps
        self._build_execution_plan_finalization_callbacks = (
            build_execution_plan_finalization_callbacks
        )

    async def build_plan_with_llm(self, state: AgentState) -> ExecutionPlan:
        """调用 LLM 并解析 planner 结果。"""

        if self._llm_client is None:
            raise RuntimeError("LLM planner 未注入 llm_client。")

        planner_timeout_seconds = self._settings.planner_timeout_seconds
        completion_result = await self._llm_client.create_chat_completion(
            messages=self._build_planner_messages(state),
            model_name=self._settings.resolved_planner_model,
            base_url=self._settings.resolved_planner_base_url,
            api_key=self._settings.resolved_planner_api_key_value,
            timeout_seconds=(
                planner_timeout_seconds
                if planner_timeout_seconds is not None
                else self._settings.openai_timeout_seconds
            ),
            enable_thinking=(
                self._settings.planner_enable_thinking
                if self._settings.planner_enable_thinking is not None
                else False
            ),
            log_format="curl",
        )
        return self.parse_llm_plan(state, completion_result)

    def parse_llm_plan(
        self,
        state: AgentState,
        completion_result: AIMessage,
    ) -> ExecutionPlan:
        """解析 LLM planner 的结构化结果。"""

        payload = self._extract_json_payload(completion_result.content)
        requested_tool_names = state.get("requested_tool_names") or []
        latest_user_message = str(state.get("latest_user_message", ""))

        raw_primary_category = self._coerce_primary_category(payload.get("primary_category"))
        classification = self._resolve_planner_classification(
            latest_user_message=latest_user_message,
            requested_tool_names=requested_tool_names,
            raw_primary_category=raw_primary_category,
        )
        primary_category = classification.primary_category
        general_tool_name = classification.general_tool_name
        assembly_callbacks = self._build_llm_plan_assembly_callbacks()
        llm_steps = self._coerce_steps(
            payload.get("steps"),
            latest_user_message=latest_user_message,
            primary_category=primary_category,
        )
        steps = resolve_steps_from_llm_plan(
            llm_steps=llm_steps,
            primary_category=primary_category,
            has_requested_tools=bool(requested_tool_names),
            general_tool_name=general_tool_name,
            latest_user_message=latest_user_message,
            callbacks=assembly_callbacks,
        )
        need_clarification, clarification_question = normalize_clarification(
            need_clarification_value=payload.get("need_clarification"),
            clarification_question_value=payload.get("clarification_question"),
            latest_user_message=latest_user_message,
            primary_category=primary_category,
            callbacks=assembly_callbacks,
        )

        return build_execution_plan(
            primary_category=primary_category,
            steps=steps,
            has_requested_tools=bool(requested_tool_names),
            need_clarification=need_clarification,
            clarification_question=clarification_question,
            callbacks=assembly_callbacks,
        )

    def build_fallback_plan(self, state: AgentState) -> ExecutionPlan:
        """在 LLM planner 不可用时，使用规则生成保底计划。"""

        return build_fallback_plan(
            state=state,
            callbacks=FallbackPlanCallbacks(
                resolve_planner_classification=self._resolve_planner_classification_for_fallback,
                build_steps=self._build_steps_for_fallback,
                finalization_callbacks=self._build_execution_plan_finalization_callbacks(),
            ),
        )

    def _resolve_planner_classification_for_fallback(
        self,
        latest_user_message: str,
        requested_tool_names: list[str],
        raw_primary_category: ProblemCategory | None,
    ) -> PlannerClassificationContext:
        return self._resolve_planner_classification(
            latest_user_message=latest_user_message,
            requested_tool_names=requested_tool_names,
            raw_primary_category=raw_primary_category,
        )

    def _build_steps_for_fallback(
        self,
        primary_category: ProblemCategory,
        has_requested_tools: bool,
        general_tool_name: str | None,
        latest_user_message: str,
    ) -> list[ExecutionStep]:
        return self._build_steps(
            primary_category=primary_category,
            has_requested_tools=has_requested_tools,
            general_tool_name=general_tool_name,
            latest_user_message=latest_user_message,
        )


def build_planner_runtime_facade(
    *,
    service,
    llm_client: LlmClient | None,
    settings: Settings,
    clarification_policy_scope_keywords: tuple[str, ...],
) -> PlannerRuntimeFacade:
    """基于 PlannerService 风格 façade 方法构建 runtime facade。"""

    def _build_steps(**kwargs) -> list[ExecutionStep]:
        return build_planner_steps(
            enrich_step_metadata=service._step_metadata_facade.enrich_step_metadata,
            service_cls=type(service),
            **kwargs,
        )

    def _resolve_planner_classification(**kwargs) -> PlannerClassificationContext:
        static_policy_bundle = type(service)._build_static_policy_bundle()
        return resolve_planner_classification(
            latest_user_message=kwargs["latest_user_message"],
            requested_tool_names=kwargs["requested_tool_names"],
            raw_primary_category=kwargs["raw_primary_category"],
            callbacks=static_policy_bundle.primary_category_callbacks,
            config=static_policy_bundle.primary_category_config,
        )

    return PlannerRuntimeFacade(
        llm_client=llm_client,
        settings=settings,
        build_planner_messages=service._build_planner_messages,
        extract_json_payload=extract_json_payload,
        coerce_primary_category=coerce_primary_category,
        resolve_planner_classification=_resolve_planner_classification,
        build_llm_plan_assembly_callbacks=lambda: build_planner_llm_plan_assembly_callbacks(
            extract_step_metadata=extract_step_metadata,
            should_rebuild_steps_for_primary_category=(
                build_planner_should_rebuild_steps_for_primary_category(
                    service_cls=type(service),
                )
            ),
            build_steps=_build_steps,
            enrich_step_metadata=service._step_metadata_facade.enrich_step_metadata,
            should_ignore_llm_clarification=build_planner_should_ignore_llm_clarification(
                service_cls=type(service),
                policy_scope_keywords=clarification_policy_scope_keywords,
            ),
            coerce_bool=coerce_bool,
            finalization_callbacks=service._build_execution_plan_finalization_callbacks(),
        ),
        coerce_steps=build_planner_coerce_steps(
            enrich_step_metadata=service._step_metadata_facade.enrich_step_metadata
        ),
        build_steps=_build_steps,
        build_execution_plan_finalization_callbacks=(
            service._build_execution_plan_finalization_callbacks
        ),
    )
