"""参数提取节点模块。

负责在 planner 输出主分类之后，生成当前问题的结构化参数结果。
当前阶段先提供规则式实现，为后续切换到 LLM argument resolver 预留统一接口。
"""

from __future__ import annotations

from app.agent.argument_resolution.resolver import ArgumentResolver
from app.agent.argument_resolution.step_builder import ArgumentStepBuilder
from app.agent.core.state import AgentState


class ArgumentNode:
    """LangGraph 参数提取节点。"""

    def __init__(self, *, argument_resolver: ArgumentResolver | None = None) -> None:
        self._argument_resolver = argument_resolver or ArgumentResolver()
        self._step_builder = ArgumentStepBuilder(argument_resolver=self._argument_resolver)

    async def run(self, state: AgentState) -> dict[str, object]:
        """提取当前问题对应的结构化参数。"""

        resolved_arguments = self._argument_resolver.resolve(state)
        step_arguments = self._step_builder.build_step_arguments(state)
        missing_fields = self._step_builder.merge_missing_fields(
            resolved_arguments=resolved_arguments,
            step_arguments=step_arguments,
        )
        need_clarification = bool(missing_fields) or bool(state.get("need_clarification", False))
        clarification_question = state.get("clarification_question")
        if need_clarification and clarification_question is None and missing_fields:
            clarification_question = self._step_builder.build_clarification_question(missing_fields)

        return {
            "resolved_arguments": resolved_arguments,
            "step_arguments": step_arguments,
            "need_clarification": need_clarification,
            "clarification_question": clarification_question,
        }
