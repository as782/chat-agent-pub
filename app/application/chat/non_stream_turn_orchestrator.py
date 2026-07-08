"""ChatService 非流式 turn 编排模块。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from time import perf_counter

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.core.graph import ConversationGraph
from app.application.chat.agent_runner import AgentRunner
from app.application.chat.result_committer import ChatResultCommitter
from app.application.chat.turn_observer import ChatTurnObservation, ChatTurnObserver
from app.application.chat.turn_preparer import PreparedChatExecution
from app.persistence.session_repo import SessionRepository
from app.schemas.openai_compat import OpenAIChatCompletionResponse
from app.services.openai_compat_service import OpenAICompatService


class NonStreamTurnOrchestrator:
    """负责一次非流式聊天 turn 的应用层编排。"""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        session_repository: SessionRepository,
        conversation_graph: ConversationGraph,
        openai_compat_service: OpenAICompatService,
        save_checkpoint: Callable[[dict[str, object] | None], Awaitable[None]],
        turn_observer: ChatTurnObserver | None = None,
    ) -> None:
        self._db_session = db_session
        self._session_repository = session_repository
        self._conversation_graph = conversation_graph
        self._openai_compat_service = openai_compat_service
        self._save_checkpoint = save_checkpoint
        self._turn_observer = turn_observer or ChatTurnObserver()

    async def run(
        self,
        *,
        prepared_execution: PreparedChatExecution,
    ) -> OpenAIChatCompletionResponse:
        """执行非流式 turn，并返回 OpenAI-compatible 响应。"""

        checkpoint_payload: dict[str, object] | None = None

        try:
            graph_start_time = perf_counter()
            turn_result, checkpoint_payload = await AgentRunner.run_turn(
                conversation_graph=self._conversation_graph,
                execution_request=prepared_execution.execution_request,
            )
            graph_duration_ms = (perf_counter() - graph_start_time) * 1000

            commit_duration_ms = await ChatResultCommitter.commit_session_timestamp(
                db_session=self._db_session,
                session_repository=self._session_repository,
                session_id=prepared_execution.resolved_session_id,
            )
        except Exception:
            await self._db_session.rollback()
            raise

        checkpoint_start_time = perf_counter()
        await self._save_checkpoint(checkpoint_payload)
        checkpoint_duration_ms = (perf_counter() - checkpoint_start_time) * 1000

        self._turn_observer.log_completion(
            ChatTurnObservation(
                request_id=prepared_execution.request_id,
                mode="non_stream",
                session_id=prepared_execution.resolved_session_id,
                prepare_duration_ms=prepared_execution.prepare_duration_ms,
                graph_duration_ms=graph_duration_ms,
                commit_duration_ms=commit_duration_ms,
                checkpoint_duration_ms=checkpoint_duration_ms,
                total_duration_ms=(perf_counter() - prepared_execution.request_start_time) * 1000,
                finish_reason=turn_result.finish_reason,
            )
        )
        return self._openai_compat_service.build_chat_completion_response(turn_result)
