"""对话服务模块。
负责内部聊天接口的会话落库、LangGraph 对话编排与 OpenAI 兼容响应构建。
当前阶段负责把非流式和流式链路统一到同一套图状态准备逻辑中，不负责知识库和 MCP 的底层协议实现。
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.core.graph import ConversationGraph
from app.agent.core.state import ChatExecutionRequest
from app.application.chat.agent_runner import AgentRunner
from app.application.chat.non_stream_turn_orchestrator import (
    NonStreamTurnOrchestrator,
)
from app.application.chat.stream_response_builder import (
    StreamResponseBuilder,
)
from app.application.chat.stream_turn_orchestrator import StreamTurnOrchestrator
from app.application.chat.turn_preparer import (
    ChatTurnPreparer,
    PreparedChatExecution,
)
from app.clients.llm_client import LlmClient
from app.core.logger import get_logger
from app.persistence.message_repo import MessageRepository
from app.persistence.session_repo import SessionRepository
from app.schemas.openai_compat import OpenAIChatCompletionRequest, OpenAIChatCompletionResponse
from app.services.openai_compat_service import OpenAICompatService
from app.tools.registry import ToolRegistry

LOGGER = get_logger(__name__)


class ChatService:
    """内部聊天服务。"""

    def __init__(
        self,
        db_session: AsyncSession,
        llm_client: LlmClient | None = None,
        tool_registry: ToolRegistry | None = None,
    ) -> None:
        self._db_session = db_session
        self._session_repository = SessionRepository(db_session)
        self._message_repository = MessageRepository(db_session)
        self._llm_client = llm_client or LlmClient()
        self._tool_registry = tool_registry or ToolRegistry()
        self._conversation_graph = ConversationGraph(
            db_session,
            llm_client=self._llm_client,
            tool_registry=self._tool_registry,
        )
        self._openai_compat_service = OpenAICompatService(
            llm_client=self._llm_client,
            tool_registry=self._tool_registry,
        )
        self._turn_preparer = ChatTurnPreparer(
            db_session=self._db_session,
            session_repository=self._session_repository,
            message_repository=self._message_repository,
            llm_client=self._llm_client,
            tool_registry=self._tool_registry,
            openai_compat_service=self._openai_compat_service,
        )
        self._stream_response_builder = StreamResponseBuilder()

    @staticmethod
    def _generate_identifier() -> str:
        """生成统一长度的业务标识。"""

        return ChatTurnPreparer.generate_identifier()

    async def _prepare_chat_execution(
        self,
        *,
        chat_request: OpenAIChatCompletionRequest,
        session_id: str | None,
        commit_after_prepare: bool,
    ) -> PreparedChatExecution:
        """统一处理请求准备阶段的会话解析与用户消息落库。"""

        return await self._turn_preparer.prepare(
            chat_request=chat_request,
            session_id=session_id,
            commit_after_prepare=commit_after_prepare,
        )

    async def _consume_graph_events(
        self,
        *,
        execution_request: ChatExecutionRequest,
        request_id: str,
        request_start_time: float,
        prepare_duration_ms: float,
    ) -> AsyncIterator[str]:
        """通用的 LangGraph 事件消息流转化器。"""

        orchestrator = StreamTurnOrchestrator(
            db_session=self._db_session,
            session_repository=self._session_repository,
            conversation_graph=self._conversation_graph,
            openai_compat_service=self._openai_compat_service,
            stream_response_builder=self._stream_response_builder,
            default_model_name=self._llm_client.default_model_name,
            save_checkpoint=self._save_checkpoint_safely,
        )
        async for payload in orchestrator.consume_graph_events(
            execution_request=execution_request,
            request_id=request_id,
            request_start_time=request_start_time,
            prepare_duration_ms=prepare_duration_ms,
        ):
            yield payload

    def _build_execution_request(
        self,
        *,
        chat_request: OpenAIChatCompletionRequest,
        session_id: str | None,
    ) -> ChatExecutionRequest:
        """把 OpenAI 兼容请求转换为内部统一执行请求。"""

        return self._turn_preparer.build_execution_request(
            chat_request=chat_request,
            session_id=session_id,
        )

    async def _ensure_session(
        self,
        *,
        session_id: str | None,
        user_message: str,
        user_id: str | None,
    ) -> str:
        """确保当前请求绑定到可用会话。"""

        return await self._turn_preparer.ensure_session(
            session_id=session_id,
            user_message=user_message,
            user_id=user_id,
        )

    async def _persist_user_message(self, execution_request: ChatExecutionRequest) -> None:
        """持久化当前轮次的用户输入。"""

        await self._turn_preparer.persist_user_message(execution_request)

    async def _save_checkpoint_safely(
        self,
        checkpoint_payload: dict[str, object] | None,
    ) -> None:
        """在事务提交后保存 checkpoint，并屏蔽非关键基础设施故障。"""

        if checkpoint_payload is None:
            return

        try:
            await AgentRunner.save_checkpoint(
                conversation_graph=self._conversation_graph,
                checkpoint_payload=checkpoint_payload,
            )
        except Exception as exception:  # pragma: no cover - 仅兜底外部基础设施故障
            LOGGER.warning("保存对话 checkpoint 失败，已忽略该异常。", exc_info=exception)

    async def send_message(
        self,
        chat_request: OpenAIChatCompletionRequest,
        session_id: str | None = None,
    ) -> tuple[str, OpenAIChatCompletionResponse]:
        """处理内部聊天请求，并返回 OpenAI 兼容响应。"""

        prepared_execution = await self._prepare_chat_execution(
            chat_request=chat_request,
            session_id=session_id,
            commit_after_prepare=False,
        )
        orchestrator = NonStreamTurnOrchestrator(
            db_session=self._db_session,
            session_repository=self._session_repository,
            conversation_graph=self._conversation_graph,
            openai_compat_service=self._openai_compat_service,
            save_checkpoint=self._save_checkpoint_safely,
        )
        response = await orchestrator.run(prepared_execution=prepared_execution)
        return prepared_execution.resolved_session_id, response

    async def stream_message(
        self,
        chat_request: OpenAIChatCompletionRequest,
        session_id: str | None = None,
    ) -> tuple[str, AsyncIterator[str]]:
        """处理内部流式聊天请求，并返回 OpenAI 兼容 SSE。"""

        prepared_execution = await self._prepare_chat_execution(
            chat_request=chat_request,
            session_id=session_id,
            commit_after_prepare=True,
        )

        LOGGER.info(
            "聊天流式请求开始：request_id=%s session_id=%s prepare_ms=%.2f scheduled_route=%s",
            prepared_execution.request_id,
            prepared_execution.resolved_session_id,
            prepared_execution.prepare_duration_ms,
            prepared_execution.execution_request.scheduled_route,
        )
        return (
            prepared_execution.resolved_session_id,
            self._consume_graph_events(
                execution_request=prepared_execution.execution_request,
                request_id=prepared_execution.request_id,
                request_start_time=prepared_execution.request_start_time,
                prepare_duration_ms=prepared_execution.prepare_duration_ms,
            ),
        )
