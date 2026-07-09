from __future__ import annotations

import pytest

from app.agent.answering.context_assembler import PreparedAnswerContextState
from app.agent.answering.context_runtime_facade import AnswerContextRuntimeFacade
from app.agent.core.state import ChatExecutionRequest, PreparedContext


class _FakeAssembler:
    def __init__(self) -> None:
        self.prepare_context_state_calls: list[dict[str, object]] = []
        self.load_recent_messages_calls: list[str] = []

    async def prepare_context(self, **kwargs: object) -> PreparedContext:
        return PreparedContext(messages=[], used_session_memory=False, report_context="report")

    async def prepare_context_state(
        self,
        state: dict[str, object],
        **kwargs: object,
    ) -> PreparedAnswerContextState:
        self.prepare_context_state_calls.append({"state": state, **kwargs})
        return PreparedAnswerContextState(
            execution_request=ChatExecutionRequest(
                session_id="session-1",
                need_session_memory=False,
                latest_user_message="你好",
                input_messages=[],
                model_name="test-model",
                requested_tool_names=None,
                tool_choice=None,
            ),
            primary_category="general",
            current_step_id="answer_1",
            prompt_name="TEST_PROMPT",
            prepared_context=PreparedContext(messages=[], used_session_memory=False),
        )

    async def load_recent_messages(self, session_id: str):
        self.load_recent_messages_calls.append(session_id)
        return ["msg"]


@pytest.mark.asyncio
async def test_answer_context_runtime_facade_prepares_context_state_with_resolvers() -> None:
    assembler = _FakeAssembler()
    facade = AnswerContextRuntimeFacade(
        context_assembler=assembler,
        resolve_answer_instruction=lambda state: "instruction",
        resolve_answer_prompt_name=lambda state: "PROMPT_NAME",
    )

    result = await facade.prepare_context_state(
        {"latest_user_message": "你好"},
        prepare_context=lambda **kwargs: kwargs,
    )

    assert "prepared_context" in result
    assert (
        assembler.prepare_context_state_calls[0]["resolve_answer_instruction"]({"x": 1})
        == "instruction"
    )
    assert (
        assembler.prepare_context_state_calls[0]["resolve_answer_prompt_name"]({"x": 1})
        == "PROMPT_NAME"
    )


@pytest.mark.asyncio
async def test_answer_context_runtime_facade_loads_recent_messages() -> None:
    assembler = _FakeAssembler()
    facade = AnswerContextRuntimeFacade(
        context_assembler=assembler,
        resolve_answer_instruction=lambda state: "instruction",
        resolve_answer_prompt_name=lambda state: "PROMPT_NAME",
    )

    result = await facade.load_recent_messages("session-2")

    assert result == ["msg"]
    assert assembler.load_recent_messages_calls == ["session-2"]
