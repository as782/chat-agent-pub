"""AnswerNode 的请求构建与持久化运行时外观。"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from app.agent.answering.persistence_policy import AnswerPersistencePolicy
from app.agent.answering.state_policy import build_execution_request_from_state
from app.agent.core.state import AgentState, ChatTurnResult
from app.tools.registry import ExecutedToolCall


class AnswerRuntimeFacade:
    """封装 AnswerNode 对执行请求构建和持久化策略的运行时调用。"""

    def __init__(
        self,
        *,
        persistence_policy: AnswerPersistencePolicy,
        fallback_model_name: str,
        extract_message_text,
        extract_reasoning_text,
        serialize_tool_calls,
    ) -> None:
        self._persistence_policy = persistence_policy
        self._fallback_model_name = fallback_model_name
        self._extract_message_text = extract_message_text
        self._extract_reasoning_text = extract_reasoning_text
        self._serialize_tool_calls = serialize_tool_calls

    def build_execution_request_from_state(self, state: AgentState):
        """从状态构建执行请求。"""

        return build_execution_request_from_state(
            state,
            fallback_model_name=self._fallback_model_name,
        )

    async def persist_completion_result(
        self,
        *,
        session_id: str,
        completion_result: AIMessage,
        executed_tool_calls: list[ExecutedToolCall],
        used_session_memory: bool,
    ) -> ChatTurnResult:
        """持久化最终回答并保留已执行工具调用。"""

        return await self._persistence_policy.persist_completion_result(
            session_id=session_id,
            completion_result=completion_result,
            executed_tool_calls=executed_tool_calls,
            used_session_memory=used_session_memory,
            extract_message_text=self._extract_message_text,
            extract_reasoning_text=self._extract_reasoning_text,
            serialize_tool_calls=self._serialize_tool_calls,
        )

    async def persist_stream_result(
        self,
        *,
        session_id: str,
        completion_result: AIMessage,
        used_session_memory: bool,
    ) -> ChatTurnResult:
        """持久化流式路径最终输出。"""

        return await self.persist_completion_result(
            session_id=session_id,
            completion_result=completion_result,
            executed_tool_calls=[],
            used_session_memory=used_session_memory,
        )

    async def persist_assistant_tool_calls(
        self,
        *,
        session_id: str,
        completion_result: AIMessage,
    ) -> None:
        """持久化助手工具调用消息。"""

        await self._persistence_policy.persist_assistant_tool_calls(
            session_id=session_id,
            completion_result=completion_result,
            extract_message_text=self._extract_message_text,
            serialize_tool_calls=self._serialize_tool_calls,
        )
