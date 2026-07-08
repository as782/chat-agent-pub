"""AnswerNode 上下文组装边界。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.agent.answering.state_policy import build_answer_context_state_inputs
from app.agent.context.builder import ContextBuilder
from app.agent.context.messages import message_entity_to_input_message
from app.agent.core.history import MAX_CONTEXT_MESSAGES
from app.agent.core.state import AgentState, ChatExecutionRequest, ExecutorResult, PreparedContext
from app.clients.llm_client import LlmInputMessage
from app.core.logger import get_logger
from app.persistence.message_repo import MessageRepository

LOGGER = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PreparedAnswerContextState:
    """AnswerNode 准备完成后的上下文快照。"""

    execution_request: ChatExecutionRequest
    primary_category: str
    current_step_id: str | None
    prompt_name: str
    prepared_context: PreparedContext


class AnswerContextAssembler:
    """负责 recent history 加载与 PreparedContext 组装。"""

    def __init__(
        self,
        *,
        context_builder: ContextBuilder,
        message_repository: MessageRepository,
        fallback_model_name: str | None,
        default_model_name: str,
        recent_context_window_size: int = MAX_CONTEXT_MESSAGES,
    ) -> None:
        self._context_builder = context_builder
        self._message_repository = message_repository
        self._fallback_model_name = fallback_model_name
        self._default_model_name = default_model_name
        self._recent_context_window_size = recent_context_window_size

    async def prepare_context(
        self,
        *,
        execution_request: ChatExecutionRequest,
        answer_instruction: str | None,
        executor_results_context: str | None,
        knowledge_context: str | None,
        route_context: str | None,
        mcp_context: str | None,
        traffic_context: str | None,
        service_context: str | None,
        report_context: str | None,
        report_context_max_tokens: int,
        max_turns: int,
    ) -> PreparedContext:
        """根据执行请求和上下文字段构建 PreparedContext。"""

        recent_messages: list[LlmInputMessage] = []
        if execution_request.need_session_memory and execution_request.session_id is not None:
            recent_messages = await self.load_recent_messages(execution_request.session_id)

        return self._context_builder.build_context(
            input_messages=execution_request.input_messages,
            recent_messages=recent_messages,
            memory_summary=None,
            need_session_memory=execution_request.need_session_memory,
            max_turns=max_turns,
            model_name=execution_request.model_name,
            answer_instruction=answer_instruction,
            executor_results_context=executor_results_context,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
            report_context_max_tokens=report_context_max_tokens,
        )

    async def prepare_context_state(
        self,
        state: AgentState,
        *,
        prepare_context: Callable[..., Awaitable[PreparedContext]],
        resolve_answer_instruction: Callable[[AgentState], str],
        resolve_answer_prompt_name: Callable[[AgentState], str],
    ) -> PreparedAnswerContextState:
        """从 state 组装最终回答所需的 PreparedContext。"""

        context_inputs = build_answer_context_state_inputs(
            state,
            fallback_model_name=self._fallback_model_name,
            build_executor_results_context=self.build_executor_results_context,
        )
        answer_instruction = resolve_answer_instruction(state)
        prompt_name = resolve_answer_prompt_name(state)
        prepared_context = await prepare_context(
            execution_request=context_inputs.execution_request,
            answer_instruction=answer_instruction,
            executor_results_context=context_inputs.executor_results_context,
            knowledge_context=context_inputs.knowledge_context,
            route_context=context_inputs.route_context,
            mcp_context=context_inputs.mcp_context,
            traffic_context=context_inputs.traffic_context,
            service_context=context_inputs.service_context,
            report_context=context_inputs.report_context,
            report_context_max_tokens=context_inputs.report_context_max_tokens,
            max_turns=1,
        )
        LOGGER.info(
            "Answer prompt selected: category=%s prompt=%s current_step_id=%s",
            context_inputs.primary_category,
            prompt_name,
            context_inputs.current_step_id,
        )
        LOGGER.info(
            "Prepared context estimate: model=%s estimated_prompt_tokens=%s "
            "message_count=%s used_session_memory=%s",
            context_inputs.execution_request.model_name or self._default_model_name,
            prepared_context.estimated_prompt_tokens,
            len(prepared_context.messages),
            prepared_context.used_session_memory,
        )
        return PreparedAnswerContextState(
            execution_request=context_inputs.execution_request,
            primary_category=context_inputs.primary_category,
            current_step_id=context_inputs.current_step_id,
            prompt_name=prompt_name,
            prepared_context=prepared_context,
        )

    async def load_recent_messages(self, session_id: str) -> list[LlmInputMessage]:
        """读取并转换最近消息历史。"""

        recent_entities = await self._message_repository.list_by_session(
            session_id,
            limit=self._recent_context_window_size,
        )
        return [message_entity_to_input_message(entity) for entity in recent_entities]

    @staticmethod
    def build_executor_results_context(step_results: dict[str, ExecutorResult]) -> str | None:
        """构建执行器结果上下文。"""

        if not step_results:
            return None

        parts = ["以下是当前执行节点返回的结构化结果，请基于这些结果组织最终回答："]
        for step_id, result in step_results.items():
            compact_result = AnswerContextAssembler.compact_executor_result(result)
            result_summary = "\n".join(f"- {key}: {value}" for key, value in compact_result.items())
            details_block = result_summary if result_summary else "- no_compact_fields: true"
            parts.append(
                f"[{step_id}] executor={result.executor} success={result.is_success} "
                f"sources={result.sources}\n{details_block}\n{result.summary}"
            )

        return "\n\n".join(parts)

    @staticmethod
    def compact_executor_result(result: ExecutorResult) -> dict[str, object]:
        """压缩执行结果，避免和专用上下文重复注入大块明细。"""

        normalized_result = result.normalized_result or {}
        if not isinstance(normalized_result, dict):
            return {}

        keep_keys_by_executor: dict[str, set[str]] = {
            "route": {"routes_count"},
            "traffic": {"matched_road_count", "road_name", "route_count", "event_count"},
            "service": {"result_count"},
            "rag": {"result_count"},
            "report": {"congestion_total_mile"},
            "mcp": set(),
            "tool": set(),
            "answer": set(),
        }
        allowed_keys = keep_keys_by_executor.get(result.executor, set())

        compact_result: dict[str, object] = {}
        for key, value in normalized_result.items():
            if key not in allowed_keys:
                continue
            compact_result[key] = value
        return compact_result
