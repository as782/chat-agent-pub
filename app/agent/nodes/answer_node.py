"""回答节点模块。

负责构建模型上下文、执行普通回答补全，并持久化本轮输出。
当前阶段不负责工具循环编排，这部分能力由独立的 tool_node 承担。
"""

from uuid import uuid4

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.answering.completion_policy import StreamingAnswerCompletionPolicy
from app.agent.answering.context_assembler import AnswerContextAssembler
from app.agent.answering.context_runtime_facade import AnswerContextRuntimeFacade
from app.agent.answering.fallback_policy import (
    build_empty_executor_fallback_message,
    build_empty_traffic_fallback_message,
)
from app.agent.answering.message_utils import (
    extract_message_text,
    extract_reasoning_text,
    normalize_network_report_summary_text,
    serialize_tool_calls,
    strip_network_report_summary_prefix,
    truncate_text_to_token_budget,
)
from app.agent.answering.network_report_orchestrator import (
    log_network_report_probe,
    prepare_network_report_answer_artifacts,
)
from app.agent.answering.network_report_policy import NetworkReportPolicy
from app.agent.answering.persistence_policy import AnswerPersistencePolicy
from app.agent.answering.prompt_policy import (
    build_composite_answer_instruction,
    build_route_answer_instruction,
    collect_executed_executors,
    resolve_answer_instruction,
    resolve_answer_prompt_name,
    resolve_answer_topic,
    should_use_brief_answer_prompt,
    should_use_composite_prompt,
)
from app.agent.answering.runtime_facade import AnswerRuntimeFacade
from app.agent.answering.state_policy import (
    extract_executed_tool_calls,
    prepare_network_report_context_state,
    resolve_report_context_token_budget,
    should_generate_summary,
)
from app.agent.context.builder import ContextBuilder
from app.agent.core.state import (
    AgentState,
    ChatExecutionRequest,
    ChatTurnResult,
    ExecutorResult,
    PreparedContext,
)
from app.agent.report.network_renderer import RenderedNetworkReport
from app.clients.llm_client import LlmClient
from app.core.config import get_settings
from app.core.logger import get_logger
from app.memory.manager import MemoryManager
from app.persistence.message_repo import MessageRepository
from app.tools.registry import ExecutedToolCall, ToolRegistry

LOGGER = get_logger(__name__)


class AnswerNode:
    """LangGraph 回答节点。"""

    def __init__(
        self,
        db_session: AsyncSession,
        *,
        llm_client: LlmClient | None = None,
        tool_registry: ToolRegistry | None = None,
        context_builder: ContextBuilder | None = None,
        memory_manager: MemoryManager | None = None,
    ) -> None:
        self._llm_client = llm_client or LlmClient()
        self._tool_registry = tool_registry or ToolRegistry()
        self._context_builder = context_builder or ContextBuilder()
        self._memory_manager = memory_manager or MemoryManager(db_session)
        self._message_repository = MessageRepository(db_session)
        self._settings = get_settings()
        self._context_assembler = AnswerContextAssembler(
            context_builder=self._context_builder,
            message_repository=self._message_repository,
            fallback_model_name=self._settings.resolved_openai_model,
            default_model_name=self._settings.openai_model,
        )
        self._network_report_policy = NetworkReportPolicy(
            llm_client=self._llm_client,
            settings=self._settings,
        )
        self._completion_policy = StreamingAnswerCompletionPolicy(
            llm_client=self._llm_client,
            settings=self._settings,
        )
        self._persistence_policy = AnswerPersistencePolicy(
            message_repository=self._message_repository,
            generate_identifier=self._generate_identifier,
        )
        self._runtime_facade = AnswerRuntimeFacade(
            persistence_policy=self._persistence_policy,
            fallback_model_name=self._settings.resolved_openai_model,
            extract_message_text=self._extract_message_text,
            extract_reasoning_text=self._extract_reasoning_text,
            serialize_tool_calls=self._serialize_tool_calls,
        )
        self._context_runtime_facade = AnswerContextRuntimeFacade(
            context_assembler=self._context_assembler,
            resolve_answer_instruction=self._resolve_answer_instruction,
            resolve_answer_prompt_name=self._resolve_answer_prompt_name,
        )

    async def run(
        self,
        state: AgentState,
        config: RunnableConfig | None = None,
    ) -> dict[str, object]:
        """执行普通回答节点主逻辑。"""

        network_report_render = self._build_network_report_render_result(state)
        self._log_network_report_probe(state, network_report_render)
        if network_report_render is not None:
            (
                prepared_context_state,
                prepared_context,
                completion_result,
                executed_tool_calls,
            ) = await self._prepare_network_report_turn(
                state=state,
                network_report_render=network_report_render,
            )
        else:
            (
                prepared_context_state,
                prepared_context,
                completion_result,
                executed_tool_calls,
            ) = await self._prepare_standard_turn(state=state, config=config)

        final_result = await self.persist_completion_result(
            session_id=str(state["session_id"]),
            completion_result=completion_result,  # type: ignore
            executed_tool_calls=executed_tool_calls,
            used_session_memory=prepared_context.used_session_memory,
        )
        return {
            **prepared_context_state,
            "final_result": final_result,
        }

    async def _prepare_network_report_turn(
        self,
        *,
        state: AgentState,
        network_report_render: RenderedNetworkReport,
    ) -> tuple[dict[str, PreparedContext], PreparedContext, AIMessage, list[ExecutedToolCall]]:
        """准备网络路况播报场景所需的上下文与补全结果。"""

        report_artifacts = await self._prepare_network_report_answer_artifacts(
            state=state,
            network_report_render=network_report_render,
        )
        return (
            report_artifacts.prepared_context_state,
            report_artifacts.prepared_context,
            report_artifacts.completion_result,
            report_artifacts.executed_tool_calls,
        )

    async def _prepare_standard_turn(
        self,
        *,
        state: AgentState,
        config: RunnableConfig | None,
    ) -> tuple[dict[str, PreparedContext], PreparedContext, AIMessage, list[ExecutedToolCall]]:
        """准备普通回答场景所需的上下文与补全结果。"""

        prepared_context = state.get("prepared_context")
        if isinstance(prepared_context, PreparedContext):
            prepared_context_state = {"prepared_context": prepared_context}
        else:
            prepared_context_state = await self.prepare_context_state(state)
            prepared_context = prepared_context_state["prepared_context"]

        completion_result = self._build_empty_executor_fallback_message(state)
        if completion_result is None:
            completion_result = state.get("tool_completion_result")
        executed_tool_calls = self._extract_executed_tool_calls(state)
        existing_tool_completion_result = completion_result
        should_reuse_existing_completion = isinstance(
            completion_result,
            AIMessage,
        ) and not should_generate_summary(state)

        if not should_reuse_existing_completion:
            execution_request = self.build_execution_request_from_state(state)
            completion_result = await self._completion_policy.generate_completion(
                prepared_context=prepared_context,
                execution_request=execution_request,
                config=config,
            )
        else:
            # 当复用现有完成结果时，仍然需要处理已执行的工具调用
            completion_result = existing_tool_completion_result

        return (
            prepared_context_state,
            prepared_context,
            completion_result,
            executed_tool_calls,
        )

    def _log_network_report_probe(
        self,
        state: AgentState,
        network_report_render: RenderedNetworkReport | None,
    ) -> None:
        log_network_report_probe(
            state=state,
            network_report_render=network_report_render,
            resolve_answer_topic=self._resolve_answer_topic,
            resolve_report_context_token_budget=self._resolve_report_context_token_budget,
            logger=LOGGER,
        )

    async def _prepare_network_report_answer_artifacts(
        self,
        *,
        state: AgentState,
        network_report_render: RenderedNetworkReport,
    ):
        return await prepare_network_report_answer_artifacts(
            state=state,
            network_report_render=network_report_render,
            prepare_network_report_context_state=self._prepare_network_report_context_state,
            extract_executed_tool_calls=self._extract_executed_tool_calls,
            should_include_network_report_table=self._should_include_network_report_table,
            build_network_report_completion_result=self._build_network_report_completion_result,
        )

    @staticmethod
    def _resolve_report_context_token_budget(state: AgentState) -> int:
        """根据是否显式调度 report 决定 report_content 预算。"""

        return resolve_report_context_token_budget(state)

    @staticmethod
    def _prepare_network_report_context_state(state: AgentState) -> dict[str, PreparedContext]:
        return prepare_network_report_context_state(
            state,
            truncate_report_context=truncate_text_to_token_budget,
        )

    async def _prepare_context(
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
        return await self._context_runtime_facade.prepare_context(
            execution_request=execution_request,
            answer_instruction=answer_instruction,
            executor_results_context=executor_results_context,
            knowledge_context=knowledge_context,
            route_context=route_context,
            mcp_context=mcp_context,
            traffic_context=traffic_context,
            service_context=service_context,
            report_context=report_context,
            report_context_max_tokens=report_context_max_tokens,
            max_turns=max_turns,
        )

    async def prepare_context_state(self, state: AgentState) -> dict[str, PreparedContext]:
        return await self._context_runtime_facade.prepare_context_state(
            state,
            prepare_context=self._prepare_context,
        )

    async def persist_completion_result(
        self,
        *,
        session_id: str,
        completion_result: AIMessage,
        executed_tool_calls: list[ExecutedToolCall],
        used_session_memory: bool,
    ) -> ChatTurnResult:
        """持久化本轮完整补全结果。"""

        return await self._runtime_facade.persist_completion_result(
            session_id=session_id,
            completion_result=completion_result,
            executed_tool_calls=executed_tool_calls,
            used_session_memory=used_session_memory,
        )

    async def persist_assistant_tool_calls(
        self,
        *,
        session_id: str,
        completion_result: AIMessage,
    ) -> None:
        """持久化助手的工具调用消息。"""

        await self._runtime_facade.persist_assistant_tool_calls(
            session_id=session_id,
            completion_result=completion_result,
        )

    def build_execution_request_from_state(self, state: AgentState) -> ChatExecutionRequest:
        """从状态构建执行请求。"""

        return self._runtime_facade.build_execution_request_from_state(state)

    def _generate_identifier(self) -> str:
        """生成唯一标识符。"""

        return uuid4().hex

    @staticmethod
    def _build_executor_results_context(step_results: dict[str, ExecutorResult]) -> str | None:
        """构建执行器结果上下文。"""

        return AnswerContextAssembler.build_executor_results_context(step_results)

    def _extract_executed_tool_calls(self, state: AgentState) -> list[ExecutedToolCall]:
        """从状态中提取已执行的工具调用。"""

        return extract_executed_tool_calls(state)

    @staticmethod
    def _build_network_report_render_result(state: AgentState) -> RenderedNetworkReport | None:
        return NetworkReportPolicy.build_render_result(
            state,
            resolve_answer_topic=AnswerNode._resolve_answer_topic,
        )

    async def _build_network_report_completion_result(
        self,
        *,
        state: AgentState,
        prepared_context: PreparedContext,
        render_result: RenderedNetworkReport,
        include_table: bool,
    ) -> AIMessage:
        return await self._network_report_policy.build_completion_result(
            state=state,
            prepared_context=prepared_context,
            render_result=render_result,
            include_table=include_table,
            resolve_report_context_token_budget=self._resolve_report_context_token_budget,
            build_execution_request_from_state=self.build_execution_request_from_state,
        )

    async def _generate_network_report_broadcast_summary(
        self,
        *,
        state: AgentState,
        prepared_context: PreparedContext,
    ) -> AIMessage | None:
        return await self._network_report_policy.generate_broadcast_summary(
            state=state,
            prepared_context=prepared_context,
            resolve_report_context_token_budget=self._resolve_report_context_token_budget,
            build_execution_request_from_state=self.build_execution_request_from_state,
        )

    @staticmethod
    def _should_include_network_report_table(state: AgentState) -> bool:
        return NetworkReportPolicy.should_include_table(state)

    @staticmethod
    def _extract_message_text(message: AIMessage) -> str:
        """将 AIMessage 的内容稳定归一化为纯文本。"""

        return extract_message_text(message)

    @staticmethod
    def _normalize_network_report_summary_text(text: str) -> str:
        return normalize_network_report_summary_text(text)

    @staticmethod
    def _strip_network_report_summary_prefix(text: str) -> str:
        return strip_network_report_summary_prefix(text)

    @staticmethod
    def _extract_reasoning_text(message: AIMessage) -> str | None:
        """Extract provider-specific reasoning text from additional kwargs when present."""

        return extract_reasoning_text(message)

    @staticmethod
    def _serialize_tool_calls(message: AIMessage) -> list[dict[str, object]]:
        """将 LangChain tool_calls 归一化为内部消息元数据格式。"""

        return serialize_tool_calls(message)

    @staticmethod
    def _resolve_answer_instruction(state: AgentState) -> str:
        """根据主分类选择最终回答阶段的提示词。"""

        return resolve_answer_instruction(state)

    @staticmethod
    def _resolve_answer_prompt_name(state: AgentState) -> str:
        return resolve_answer_prompt_name(state)

    @staticmethod
    def _should_use_brief_answer_prompt(state: AgentState) -> bool:
        return should_use_brief_answer_prompt(state)

    @staticmethod
    def _resolve_answer_topic(state: AgentState) -> str:
        """结合原始问题和已完成执行结果，选择最合适的回答模板。"""

        return resolve_answer_topic(state)

    @staticmethod
    def _should_use_composite_prompt(state: AgentState) -> bool:
        """复合查询优先走综合模板，而不是回落到单一分类模板。"""

        return should_use_composite_prompt(state)

    @staticmethod
    def _collect_executed_executors(state: AgentState) -> set[str]:
        return collect_executed_executors(state)

    @staticmethod
    def _build_composite_answer_instruction(
        state: AgentState,
        *,
        brief_answer: bool = False,
    ) -> str:
        return build_composite_answer_instruction(state, brief_answer=brief_answer)

    @staticmethod
    def _build_route_answer_instruction(
        state: AgentState,
        *,
        brief_answer: bool = False,
    ) -> str:
        """优先根据用户问题正则判断焦点，metadata.focus 作为兜底。"""

        return build_route_answer_instruction(state, brief_answer=brief_answer)

    @staticmethod
    def _build_empty_executor_fallback_message(state: AgentState) -> AIMessage | None:
        return build_empty_executor_fallback_message(state)

    @staticmethod
    def _build_empty_traffic_fallback_message(state: AgentState) -> AIMessage | None:
        return build_empty_traffic_fallback_message(state)
