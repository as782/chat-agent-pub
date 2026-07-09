"""Answer context assembler 单元测试。"""

from __future__ import annotations

import pytest

from app.agent.answering.context_assembler import AnswerContextAssembler
from app.agent.core.history import MAX_CONTEXT_MESSAGES
from app.agent.core.state import ExecutorResult, PreparedContext
from app.clients.llm_client import LlmInputMessage
from app.persistence.models import MessageEntity


class FakeContextBuilder:
    """最小上下文构建器测试桩。"""

    def __init__(self) -> None:
        self.captured: dict[str, object] = {}

    def build_context(self, **kwargs: object) -> PreparedContext:
        self.captured = dict(kwargs)
        input_messages = list(kwargs["input_messages"])
        recent_messages = list(kwargs["recent_messages"])
        return PreparedContext(
            messages=input_messages + recent_messages,
            used_session_memory=bool(kwargs["need_session_memory"]),
            estimated_prompt_tokens=42,
            answer_instruction=kwargs["answer_instruction"],
            executor_results_context=kwargs["executor_results_context"],
            knowledge_context=kwargs["knowledge_context"],
            traffic_context=kwargs["traffic_context"],
            report_context=kwargs["report_context"],
        )


class FakeMessageRepository:
    """最小消息仓储测试桩。"""

    def __init__(self, entities: list[MessageEntity]) -> None:
        self._entities = entities
        self.calls: list[tuple[str, int]] = []

    async def list_by_session(
        self,
        session_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MessageEntity]:
        del offset
        self.calls.append((session_id, limit))
        return self._entities


@pytest.mark.asyncio
async def test_answer_context_assembler_prepare_context_state_loads_recent_history() -> None:
    context_builder = FakeContextBuilder()
    message_repository = FakeMessageRepository(
        [
            MessageEntity(
                message_id="message-001",
                session_id="session-001",
                role="assistant",
                content="上一轮回答",
                message_metadata={},
            )
        ]
    )
    assembler = AnswerContextAssembler(
        context_builder=context_builder,
        message_repository=message_repository,
        fallback_model_name="fallback-model",
        default_model_name="default-model",
    )

    result = await assembler.prepare_context_state(
        {
            "session_id": "session-001",
            "need_session_memory": True,
            "latest_user_message": "G25 现在堵不堵",
            "input_messages": [LlmInputMessage(role="user", content="G25 现在堵不堵")],
            "primary_category": "traffic_status",
            "current_step_id": "answer_1",
            "knowledge_context": "knowledge",
            "traffic_context": "traffic",
            "step_results": {
                "traffic_1": ExecutorResult(
                    step_id="traffic_1",
                    executor="traffic",
                    is_success=True,
                    normalized_result={"event_count": 2, "road_name": "G25"},
                )
            },
        },
        prepare_context=assembler.prepare_context,
        resolve_answer_instruction=lambda state: f"instruction:{state['latest_user_message']}",
        resolve_answer_prompt_name=lambda state: f"prompt:{state['primary_category']}",
    )

    assert result.execution_request.model_name == "fallback-model"
    assert result.prompt_name == "prompt:traffic_status"
    assert result.current_step_id == "answer_1"
    assert message_repository.calls == [("session-001", MAX_CONTEXT_MESSAGES)]
    assert context_builder.captured["answer_instruction"] == "instruction:G25 现在堵不堵"
    assert context_builder.captured["traffic_context"] == "traffic"
    assert context_builder.captured["executor_results_context"] is not None
    assert result.prepared_context.used_session_memory is True
    assert result.prepared_context.messages[-1].content == "上一轮回答"


def test_answer_context_assembler_build_executor_results_context_matches_current_compaction() -> (
    None
):
    context = AnswerContextAssembler.build_executor_results_context(
        {
            "traffic_1": ExecutorResult(
                step_id="traffic_1",
                executor="traffic",
                is_success=True,
                normalized_result={
                    "road_name": "沪昆高速",
                    "matched_road_count": 1,
                    "event_count": 5,
                    "event_items": [{"event_category": "congestion"}],
                },
                summary="路况查询成功",
            ),
            "report_1": ExecutorResult(
                step_id="report_1",
                executor="report",
                is_success=True,
                normalized_result={"congestion_total_mile": 12.5},
                summary="已整理路网报告任务参数",
            ),
        }
    )

    assert context is not None
    assert "matched_road_count" in context
    assert "road_name" in context
    assert "event_count" in context
    assert "event_items" not in context
    assert "congestion_total_mile" in context
    assert "- no_compact_fields: true" not in context
