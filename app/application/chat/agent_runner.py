"""Agent 图执行边界。"""

from __future__ import annotations

from collections.abc import AsyncIterator

from app.agent.core.graph import ConversationGraph
from app.agent.core.state import ChatExecutionRequest, ChatTurnResult


class AgentRunner:
    """封装应用层对 Agent 图的调用协议。"""

    @staticmethod
    async def run_turn(
        *,
        conversation_graph: ConversationGraph,
        execution_request: ChatExecutionRequest,
    ) -> tuple[ChatTurnResult, dict[str, object] | None]:
        """执行一次非流式 Agent turn。"""

        return await conversation_graph.run_turn(execution_request)

    @staticmethod
    def stream_events(
        *,
        conversation_graph: ConversationGraph,
        execution_request: ChatExecutionRequest,
    ) -> AsyncIterator[dict[str, object]]:
        """执行一次流式 Agent turn，并返回 LangGraph 事件流。"""

        return conversation_graph.stream_events(execution_request)

    @staticmethod
    async def save_checkpoint(
        *,
        conversation_graph: ConversationGraph,
        checkpoint_payload: dict[str, object],
    ) -> None:
        """保存 Agent checkpoint。"""

        await conversation_graph.save_checkpoint(checkpoint_payload)
