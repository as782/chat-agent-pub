"""聊天 turn 准备阶段编排。

该模块只负责一次聊天请求进入 Agent 图之前的准备工作：

- 生成请求标识。
- 将 OpenAI-compatible 请求转换为内部执行请求。
- 解析或创建会话。
- 持久化用户消息。
- 按调用模式决定是否在图执行前提交事务。

它不执行 Agent 图、不构建 SSE、不处理最终回答落库。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from time import perf_counter
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.core.state import ChatExecutionRequest
from app.clients.llm_client import LlmClient
from app.core.config import get_settings
from app.core.exceptions import AppException, ResourceNotFoundException
from app.persistence.message_repo import MessageRepository
from app.persistence.session_repo import SessionRepository
from app.schemas.openai_compat import OpenAIChatCompletionRequest
from app.services.openai_compat_service import OpenAICompatService
from app.tools.registry import ToolRegistry


@dataclass(slots=True)
class PreparedChatExecution:
    """聊天请求准备阶段的结果。"""

    request_id: str
    request_start_time: float
    execution_request: ChatExecutionRequest
    resolved_session_id: str
    prepare_duration_ms: float


class ChatTurnPreparer:
    """负责聊天 turn 进入 Agent 图之前的准备流程。"""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        session_repository: SessionRepository,
        message_repository: MessageRepository,
        llm_client: LlmClient,
        tool_registry: ToolRegistry,
        openai_compat_service: OpenAICompatService,
    ) -> None:
        self._db_session = db_session
        self._session_repository = session_repository
        self._message_repository = message_repository
        self._llm_client = llm_client
        self._tool_registry = tool_registry
        self._openai_compat_service = openai_compat_service

    async def prepare(
        self,
        *,
        chat_request: OpenAIChatCompletionRequest,
        session_id: str | None,
        commit_after_prepare: bool,
    ) -> PreparedChatExecution:
        """准备一次聊天执行请求，并按需提交用户消息事务。"""

        request_id = self.generate_identifier()[:8]
        request_start_time = perf_counter()
        execution_request = self.build_execution_request(
            chat_request=chat_request,
            session_id=session_id,
        )

        try:
            prepare_start_time = perf_counter()
            resolved_session_id = await self.ensure_session(
                session_id=execution_request.session_id,
                user_message=execution_request.latest_user_message,
                user_id=execution_request.user_id,
            )
            execution_request = replace(execution_request, session_id=resolved_session_id)
            await self.persist_user_message(execution_request)
            if commit_after_prepare:
                await self._db_session.commit()
            prepare_duration_ms = (perf_counter() - prepare_start_time) * 1000
        except Exception:
            await self._db_session.rollback()
            raise

        return PreparedChatExecution(
            request_id=request_id,
            request_start_time=request_start_time,
            execution_request=execution_request,
            resolved_session_id=resolved_session_id,
            prepare_duration_ms=prepare_duration_ms,
        )

    def build_execution_request(
        self,
        *,
        chat_request: OpenAIChatCompletionRequest,
        session_id: str | None,
    ) -> ChatExecutionRequest:
        """把 OpenAI-compatible 请求转换为内部 Agent 执行请求。"""

        requested_tool_names = self._openai_compat_service.extract_requested_tool_names(
            chat_request
        )
        if requested_tool_names is None and chat_request.tool_choice is not None:
            raise AppException(
                "未传入 tools 时不能指定 tool_choice。",
                error_code="invalid_request",
            )

        return ChatExecutionRequest(
            session_id=session_id,
            need_session_memory=session_id is not None,
            latest_user_message=self._openai_compat_service.extract_latest_user_message(
                chat_request.messages
            ),
            input_messages=self._openai_compat_service.build_input_messages(chat_request.messages),
            model_name=(
                self._llm_client.default_model_name
                if get_settings().use_monitor_network_development_upstreams
                else chat_request.model
            ),
            requested_tool_names=requested_tool_names,
            tool_choice=self._tool_registry.normalize_tool_choice(chat_request.tool_choice),
            scheduled_route=chat_request.scheduled_route,
            enable_thinking=chat_request.resolved_enable_thinking,
            brief_answer=chat_request.brief_answer,
            user_id=chat_request.user,
        )

    async def ensure_session(
        self,
        *,
        session_id: str | None,
        user_message: str,
        user_id: str | None,
    ) -> str:
        """确保当前请求绑定到一个存在的会话。"""

        if session_id is None:
            session_entity = await self._session_repository.create(
                session_id=self.generate_identifier(),
                title=str(user_message)[:20],
                user_id=user_id,
            )
            return session_entity.session_id

        session_entity = await self._session_repository.get_by_id(session_id)
        if session_entity is None:
            raise ResourceNotFoundException(
                "会话不存在。",
                details={"session_id": session_id},
            )

        return session_id

    async def persist_user_message(self, execution_request: ChatExecutionRequest) -> None:
        """持久化当前 turn 的用户输入。"""

        await self._message_repository.create(
            message_id=self.generate_identifier(),
            session_id=str(execution_request.session_id),
            role="user",
            content=execution_request.latest_user_message,
            message_metadata=execution_request.message_metadata,
        )

    @staticmethod
    def generate_identifier() -> str:
        """生成统一长度的业务标识。"""

        return uuid4().hex
