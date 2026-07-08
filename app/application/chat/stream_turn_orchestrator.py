"""ChatService 流式 turn 编排模块。"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from time import perf_counter

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.core.graph import ConversationGraph
from app.agent.core.state import ChatExecutionRequest
from app.application.chat.agent_runner import AgentRunner
from app.application.chat.result_committer import ChatResultCommitter
from app.application.chat.stream_response_builder import (
    GRAPH_NODE_NAMES,
    ROOT_GRAPH_RUNNABLE_NAME,
    USER_VISIBLE_STREAM_NODES,
    GraphStreamState,
    StreamResponseBuilder,
)
from app.application.chat.turn_observer import ChatTurnObservation, ChatTurnObserver
from app.core.exceptions import AppException
from app.core.logger import get_logger
from app.persistence.session_repo import SessionRepository
from app.services.openai_compat_service import OpenAICompatService

LOGGER = get_logger(__name__)


class StreamTurnOrchestrator:
    """负责把 LangGraph 流式事件编排为 OpenAI-compatible SSE。"""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        session_repository: SessionRepository,
        conversation_graph: ConversationGraph,
        openai_compat_service: OpenAICompatService,
        stream_response_builder: StreamResponseBuilder,
        default_model_name: str,
        save_checkpoint: Callable[[dict[str, object] | None], Awaitable[None]],
        turn_observer: ChatTurnObserver | None = None,
    ) -> None:
        self._db_session = db_session
        self._session_repository = session_repository
        self._conversation_graph = conversation_graph
        self._openai_compat_service = openai_compat_service
        self._stream_response_builder = stream_response_builder
        self._default_model_name = default_model_name
        self._save_checkpoint = save_checkpoint
        self._turn_observer = turn_observer or ChatTurnObserver()

    async def consume_graph_events(
        self,
        *,
        execution_request: ChatExecutionRequest,
        request_id: str,
        request_start_time: float,
        prepare_duration_ms: float,
    ) -> AsyncIterator[str]:
        """通用的 LangGraph 事件消息流转化器。"""

        chunk_builder = self._openai_compat_service.create_stream_chunk_builder(
            default_model_name=execution_request.model_name or self._default_model_name
        )
        stream_state = GraphStreamState()
        graph_start_time = perf_counter()

        try:
            async for event in AgentRunner.stream_events(
                conversation_graph=self._conversation_graph,
                execution_request=execution_request,
            ):
                event_name = event["event"]
                runnable_name = event.get("name")

                if event_name == "on_chain_start" and runnable_name in GRAPH_NODE_NAMES:
                    self._stream_response_builder.enter_graph_node(stream_state, runnable_name)
                elif event_name == "on_chain_end" and runnable_name in GRAPH_NODE_NAMES:
                    chunks_to_emit = (
                        self._stream_response_builder.flush_tool_round_chunks(
                            stream_state,
                            tool_calls_only=False,
                        )
                        if runnable_name == "tool_node"
                        else []
                    )
                    self._stream_response_builder.exit_graph_node(stream_state, runnable_name)
                    async for payload in self._stream_response_builder.emit_stream_payloads(
                        stream_state=stream_state,
                        request_start_time=request_start_time,
                        chunk_builder=chunk_builder,
                        chunks=chunks_to_emit,
                        role=self._stream_response_builder.resolve_stream_chunk_role(runnable_name),
                        track_emitted_content=False,
                        include_finish_reason=True,
                    ):
                        yield payload

                current_node = self._stream_response_builder.get_current_graph_node(stream_state)
                chunks_to_emit = self._stream_response_builder.collect_chunks_from_stream_event(
                    stream_state=stream_state,
                    current_node=current_node,
                    event=event,
                )
                async for payload in self._stream_response_builder.emit_stream_payloads(
                    stream_state=stream_state,
                    request_start_time=request_start_time,
                    chunk_builder=chunk_builder,
                    chunks=chunks_to_emit,
                    role=self._stream_response_builder.resolve_stream_chunk_role(current_node),
                    track_emitted_content=current_node in USER_VISIBLE_STREAM_NODES,
                    include_finish_reason=current_node not in USER_VISIBLE_STREAM_NODES,
                ):
                    yield payload

                if event_name == "on_chain_end" and runnable_name == ROOT_GRAPH_RUNNABLE_NAME:
                    self._stream_response_builder.capture_graph_completion(
                        stream_state,
                        output=event["data"]["output"],
                    )

            async for payload in self._stream_response_builder.emit_final_result_payload_if_needed(
                stream_state=stream_state,
                request_start_time=request_start_time,
                chunk_builder=chunk_builder,
            ):
                yield payload

            for payload in chunk_builder.finalize():
                stream_state.has_emitted_payload = True
                yield payload

            if stream_state.final_result:
                graph_duration_ms = (perf_counter() - graph_start_time) * 1000
                commit_duration_ms = await ChatResultCommitter.commit_session_timestamp(
                    db_session=self._db_session,
                    session_repository=self._session_repository,
                    session_id=str(execution_request.session_id),
                )

                checkpoint_start_time = perf_counter()
                await self._save_checkpoint(stream_state.checkpoint_payload)
                checkpoint_duration_ms = (perf_counter() - checkpoint_start_time) * 1000

                self._turn_observer.log_completion(
                    ChatTurnObservation(
                        request_id=request_id,
                        mode="stream",
                        session_id=str(execution_request.session_id),
                        prepare_duration_ms=prepare_duration_ms,
                        graph_duration_ms=graph_duration_ms,
                        commit_duration_ms=commit_duration_ms,
                        checkpoint_duration_ms=checkpoint_duration_ms,
                        total_duration_ms=(perf_counter() - request_start_time) * 1000,
                        finish_reason=stream_state.final_result.finish_reason,
                        visited_nodes=tuple(stream_state.visited_nodes),
                        first_payload_duration_ms=stream_state.first_payload_duration_ms,
                    )
                )

        except AppException as exception:
            await self._db_session.rollback()
            if not stream_state.has_emitted_payload:
                raise

            yield self._openai_compat_service.build_stream_error_payload(exception)
            yield "data: [DONE]\n\n"
        except Exception as exception:
            await self._db_session.rollback()
            if not stream_state.has_emitted_payload:
                raise

            LOGGER.exception("流式输出过程中发生未处理异常。", exc_info=exception)
            yield self._openai_compat_service.build_stream_error_payload(
                AppException(
                    "流式输出过程中发生内部异常。",
                    error_code="stream_error",
                )
            )
            yield "data: [DONE]\n\n"
