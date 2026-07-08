"""AnswerNode 的上下文准备运行时外观。"""

from __future__ import annotations

from app.agent.answering.context_assembler import AnswerContextAssembler
from app.agent.core.state import AgentState, ChatExecutionRequest, PreparedContext


class AnswerContextRuntimeFacade:
    """封装 AnswerNode 对上下文准备边界的运行时调用。"""

    def __init__(
        self,
        *,
        context_assembler: AnswerContextAssembler,
        resolve_answer_instruction,
        resolve_answer_prompt_name,
    ) -> None:
        self._context_assembler = context_assembler
        self._resolve_answer_instruction = resolve_answer_instruction
        self._resolve_answer_prompt_name = resolve_answer_prompt_name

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
        """根据执行请求和节点状态准备上下文。"""

        return await self._context_assembler.prepare_context(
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

    async def prepare_context_state(
        self,
        state: AgentState,
        *,
        prepare_context,
    ) -> dict[str, PreparedContext]:
        """根据状态准备 AnswerNode 需要的 PreparedContext。"""

        prepared_context_state = await self._context_assembler.prepare_context_state(
            state,
            prepare_context=prepare_context,
            resolve_answer_instruction=self._resolve_answer_instruction,
            resolve_answer_prompt_name=self._resolve_answer_prompt_name,
        )
        return {"prepared_context": prepared_context_state.prepared_context}

    async def load_recent_messages(self, session_id: str):
        """读取最近消息。"""

        return await self._context_assembler.load_recent_messages(session_id)
