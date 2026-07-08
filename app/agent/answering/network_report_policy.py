"""AnswerNode 的 network report 渲染与补全策略。"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from app.agent.answering.message_utils import (
    estimate_messages_tokens,
    extract_message_text,
    normalize_network_report_summary_text,
    strip_network_report_summary_prefix,
    truncate_text_to_token_budget,
)
from app.agent.core.state import (
    AgentState,
    ChatExecutionRequest,
    PreparedContext,
    coerce_executor_result,
)
from app.agent.report.network_renderer import (
    RenderedNetworkReport,
    build_network_report_render_result,
)
from app.clients.llm_client import LlmClient, LlmInputMessage
from app.core.logger import get_logger

LOGGER = get_logger(__name__)

NETWORK_REPORT_BROADCAST_PROMPT = """你是高速路网播报总结助手。

你会收到完整的 report_content 上下文，它已经包含查询时间、拥堵汇总、
主线管制和收费站管制的结构化文本。

你的任务只有一个：基于整个上下文,对整体情况做出总结。

输出要求：
- 只输出播报正文，不要输出 Markdown 表格，不要重复字段名。
- 不要输出“AI播报总结：”“总结如下”等前缀。
- 优先概括全网整体态势，再点出最需要关注的异常类型或重点路段。
- 不要编造上下文里没有的信息，不要输出内部字段名或分析过程。
- 字数控制在 100-200 字。
- 禁止出现具体时间信息。
- 禁止输出道路事故明细。
- 优先概括整体交通管制、收费站管控、拥堵/缓行情况。

"""


class NetworkReportPolicy:
    """network report 渲染、摘要生成与补全结果组装。"""

    def __init__(
        self,
        *,
        llm_client: LlmClient,
        settings: object,
    ) -> None:
        self._llm_client = llm_client
        self._settings = settings

    @staticmethod
    def build_render_result(
        state: AgentState,
        *,
        resolve_answer_topic,
    ) -> RenderedNetworkReport | None:
        """基于当前 state 构造 network report 渲染结果。"""

        answer_topic = resolve_answer_topic(state)
        if answer_topic != "network_report":
            LOGGER.info(
                "Network report renderer skipped: answer_topic=%s scheduled_route=%s "
                "current_step_id=%s",
                answer_topic,
                state.get("scheduled_route"),
                state.get("current_step_id"),
            )
            return None

        step_results = state.get("step_results", {})
        if not isinstance(step_results, dict):
            LOGGER.warning(
                "Network report renderer skipped: step_results is not a dict, actual_type=%s",
                type(step_results).__name__,
            )
            return None

        typed_step_results = {}
        for step_id, result in step_results.items():
            if not isinstance(step_id, str):
                continue
            normalized_result = coerce_executor_result(step_id, result)
            if normalized_result is not None:
                typed_step_results[step_id] = normalized_result
        if not typed_step_results:
            LOGGER.warning(
                "Network report renderer skipped: no usable executor results, step_result_keys=%s",
                ",".join(sorted(str(step_id) for step_id in step_results)),
            )
            return None

        render_result = build_network_report_render_result(typed_step_results)
        if render_result is None:
            LOGGER.warning(
                "Network report renderer returned None after coercion, step_result_keys=%s",
                ",".join(sorted(str(step_id) for step_id in typed_step_results)),
            )
            return None
        LOGGER.info(
            "Network report renderer ready: rows=%s summary_chars=%s step_result_keys=%s",
            len(render_result.rows),
            len(render_result.summary),
            ",".join(sorted(str(step_id) for step_id in typed_step_results)),
        )
        return render_result

    async def build_completion_result(
        self,
        *,
        state: AgentState,
        prepared_context: PreparedContext,
        render_result: RenderedNetworkReport,
        include_table: bool,
        resolve_report_context_token_budget,
        build_execution_request_from_state,
    ) -> AIMessage:
        """为 network report 路径构造最终 AIMessage。"""

        summary_message = await self.generate_broadcast_summary(
            state=state,
            prepared_context=prepared_context,
            resolve_report_context_token_budget=resolve_report_context_token_budget,
            build_execution_request_from_state=build_execution_request_from_state,
        )
        if summary_message is None:
            return self._build_renderer_only_completion(
                render_result=render_result,
                include_table=include_table,
            )

        summary_text = (
            normalize_network_report_summary_text(extract_message_text(summary_message))
            or render_result.summary
        )
        summary_text = strip_network_report_summary_prefix(summary_text)
        response_metadata = {
            **(summary_message.response_metadata or {}),
            "finish_reason": str(
                (summary_message.response_metadata or {}).get("finish_reason") or "stop"
            ),
        }
        additional_kwargs = getattr(summary_message, "additional_kwargs", None) or {}
        if not include_table:
            return AIMessage(
                content=summary_text,
                response_metadata=response_metadata,
                usage_metadata=summary_message.usage_metadata,
                additional_kwargs=additional_kwargs,
            )
        return AIMessage(
            content=f"{summary_text}\n\n{render_result.table_markdown}",
            response_metadata=response_metadata,
            usage_metadata=summary_message.usage_metadata,
            additional_kwargs=additional_kwargs,
        )

    async def generate_broadcast_summary(
        self,
        *,
        state: AgentState,
        prepared_context: PreparedContext,
        resolve_report_context_token_budget,
        build_execution_request_from_state,
    ) -> AIMessage | None:
        """生成 network report 的 1-2 句播报总结。"""

        report_context = prepared_context.report_context or state.get("report_context")
        if not isinstance(report_context, str) or not report_context.strip():
            return None
        report_context_max_tokens = resolve_report_context_token_budget(state)
        report_context = (
            truncate_text_to_token_budget(
                report_context,
                max_tokens=report_context_max_tokens,
                label="report_content",
            )
            or ""
        )

        execution_request: ChatExecutionRequest = build_execution_request_from_state(state)
        summary_messages = [
            LlmInputMessage(role="system", content=NETWORK_REPORT_BROADCAST_PROMPT),
            LlmInputMessage(role="system", content=report_context),
            LlmInputMessage(role="user", content="请基于完整报表上下文输出1-2句路网播报总结。"),
        ]
        estimated_prompt_tokens = estimate_messages_tokens(
            summary_messages,
            model_name=execution_request.model_name,
        )
        LOGGER.info(
            "Network report summary prompt estimate: model=%s estimated_prompt_tokens=%s "
            "message_count=%s",
            execution_request.model_name or self._settings.openai_model,
            estimated_prompt_tokens,
            len(summary_messages),
        )
        return await self._llm_client.create_chat_completion(
            messages=summary_messages,
            model_name=execution_request.model_name,
            api_key=self._settings.resolved_openai_api_key_value,
            base_url=self._settings.resolved_openai_base_url,
            timeout_seconds=self._settings.openai_timeout_seconds,
            enable_thinking=execution_request.enable_thinking,
        )

    @staticmethod
    def should_include_table(state: AgentState) -> bool:
        del state
        return True

    @staticmethod
    def _build_renderer_only_completion(
        *,
        render_result: RenderedNetworkReport,
        include_table: bool,
    ) -> AIMessage:
        if include_table:
            return AIMessage(
                content=render_result.to_markdown(),
                response_metadata={
                    "finish_reason": "stop",
                    "model_name": "network-report-renderer",
                },
                usage_metadata={
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_tokens": 0,
                },
            )
        return AIMessage(
            content=render_result.summary,
            response_metadata={
                "finish_reason": "stop",
                "model_name": "network-report-renderer",
            },
            usage_metadata={
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
            },
        )
