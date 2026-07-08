"""Agent 参数提取模块。

负责根据 planner 给出的业务分类，对当前问题做最小结构化参数提取。
当前阶段先使用规则方式输出稳定骨架，后续可替换为 LLM argument resolver。
"""

from __future__ import annotations

from app.agent.argument_resolution.route_rules import (
    clean_route_place,
    contains_non_place_context,
    extract_od_pair,
    resolve_route_arguments,
)
from app.agent.argument_resolution.service_rules import (
    extract_named_service_area_candidate,
    infer_service_keyword,
    resolve_service_arguments,
)
from app.agent.argument_resolution.support_rules import (
    extract_reference_answer,
    resolve_policy_arguments,
    resolve_report_arguments,
    strip_prefix,
)
from app.agent.argument_resolution.traffic_rules import (
    extract_traffic_roads,
    infer_time_range,
    normalize_traffic_road_candidate,
    normalize_traffic_target,
    resolve_traffic_arguments,
)
from app.agent.core.state import AgentState, ExecutorType, ProblemCategory, ResolvedArguments
from app.clients.llm_client import LlmInputMessage


class ArgumentResolver:
    """规则式参数提取器。"""

    def resolve(self, state: AgentState) -> ResolvedArguments:
        """根据当前主分类提取结构化参数。"""

        category = state.get("primary_category", "general")
        latest_user_message = str(state.get("latest_user_message", ""))

        if category == "route_planning":
            normalized_query = self._strip_prefix(latest_user_message, prefixes=("mcp:",))
            return resolve_route_arguments(normalized_query, category=category)
        if category == "traffic_status":
            return self._resolve_traffic_arguments(latest_user_message, category=category)
        if category == "service_area":
            return self._resolve_service_arguments(latest_user_message, category=category)
        if category == "network_report":
            return self._resolve_report_arguments(latest_user_message, category=category)
        if category == "policy":
            return self._resolve_policy_arguments(latest_user_message, category=category)
        return ResolvedArguments(category=category, arguments={"query": latest_user_message})

    def resolve_for_executor(
        self,
        state: AgentState,
        *,
        executor: ExecutorType,
    ) -> ResolvedArguments:
        """根据执行器类型提取对应的结构化参数。"""

        latest_user_message = str(state.get("latest_user_message", ""))
        input_messages = state.get("input_messages", [])

        if executor == "rag":
            return self._resolve_policy_arguments(latest_user_message, category="policy")
        if executor in {"mcp", "route"}:
            normalized_query = self._strip_prefix(latest_user_message, prefixes=("mcp:",))
            return resolve_route_arguments(normalized_query, category="route_planning")
        if executor == "traffic":
            return self._resolve_traffic_arguments(
                latest_user_message,
                category="traffic_status",
            )
        if executor == "service":
            return self._resolve_service_arguments(
                latest_user_message,
                category="service_area",
            )
        if executor == "report":
            return self._resolve_report_arguments(
                latest_user_message,
                category="network_report",
                input_messages=input_messages if isinstance(input_messages, list) else [],
            )
        return ResolvedArguments(category="general", arguments={"query": latest_user_message})

    def _resolve_service_arguments(
        self,
        latest_user_message: str,
        *,
        category: ProblemCategory,
    ) -> ResolvedArguments:
        normalized_query = self._strip_prefix(latest_user_message, prefixes=("service:",))
        return resolve_service_arguments(
            normalized_query,
            category=category,
            has_od_pair=self._extract_od_pair(normalized_query) is not None,
        )

    @classmethod
    def _extract_named_service_area_candidate(cls, message: str) -> str | None:
        return extract_named_service_area_candidate(
            message,
            has_od_pair=cls._extract_od_pair(message) is not None,
        )

    def _resolve_report_arguments(
        self,
        latest_user_message: str,
        *,
        category: ProblemCategory,
        input_messages: list[LlmInputMessage] | None = None,
    ) -> ResolvedArguments:
        return resolve_report_arguments(
            latest_user_message,
            category=category,
            input_messages=input_messages,
        )

    def _resolve_policy_arguments(
        self,
        latest_user_message: str,
        *,
        category: ProblemCategory,
    ) -> ResolvedArguments:
        return resolve_policy_arguments(
            latest_user_message,
            category=category,
        )

    @staticmethod
    def _strip_prefix(message: str, *, prefixes: tuple[str, ...]) -> str:
        return strip_prefix(message, prefixes=prefixes)

    @staticmethod
    def _infer_time_range(message: str) -> str | None:
        return infer_time_range(message)

    @staticmethod
    def _extract_traffic_roads(message: str) -> list[str]:
        return extract_traffic_roads(message)

    @staticmethod
    def _normalize_traffic_road_candidate(value: str) -> str | None:
        return normalize_traffic_road_candidate(value)

    @staticmethod
    def _infer_service_keyword(message: str) -> str | None:
        return infer_service_keyword(message)

    @staticmethod
    def _extract_reference_answer(input_messages: list[LlmInputMessage]) -> str | None:
        return extract_reference_answer(input_messages)

    @staticmethod
    def _deduplicate_strings(values: list[str]) -> list[str]:
        from app.agent.argument_resolution.traffic_rules import deduplicate_strings

        return deduplicate_strings(values)

    def _resolve_traffic_arguments(
        self,
        latest_user_message: str,
        *,
        category: ProblemCategory,
    ) -> ResolvedArguments:
        normalized_query = self._strip_prefix(latest_user_message, prefixes=("traffic:",))
        return resolve_traffic_arguments(
            normalized_query,
            category=category,
            extract_od_pair=self._extract_od_pair,
        )

    @staticmethod
    def _normalize_traffic_target(message: str) -> str:
        return normalize_traffic_target(message)

    @classmethod
    def _extract_od_pair(cls, message: str) -> dict[str, str] | None:
        return extract_od_pair(message)

    @staticmethod
    def _clean_route_place(value: str) -> str:
        return clean_route_place(value)

    @staticmethod
    def _contains_non_place_context(value: str) -> bool:
        return contains_non_place_context(value)
