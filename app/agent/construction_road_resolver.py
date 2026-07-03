"""施工计划查询道路编码解析。"""

from __future__ import annotations

import re
from json import loads

from app.agent.state import AgentState, ExecutorResult, ResolvedArguments, get_execution_step
from app.tools.registry import ToolRegistry

_ROAD_CODE_PATTERN = re.compile(r"^[GS]\d{1,4}$", re.IGNORECASE)
_EMBEDDED_ROAD_CODE_PATTERN = re.compile(r"[GS]\d{1,4}", re.IGNORECASE)


class ConstructionRoadResolver:
    """从步骤参数和路线结果中解析施工接口要求的道路编码。"""

    def __init__(self, tool_registry: ToolRegistry) -> None:
        self._tool_registry = tool_registry

    async def resolve(
        self,
        state: AgentState,
        *,
        step_id: str,
        arguments: ResolvedArguments,
        limit: int,
    ) -> list[str]:
        """优先使用结构化编码，必要时通过路况接口解析道路名称。"""

        candidates = self._collect_candidates(state, step_id, arguments)
        road_codes = self._extract_road_codes(candidates)
        unresolved_names = [
            value
            for value in candidates
            if not _ROAD_CODE_PATTERN.fullmatch(value)
            and _EMBEDDED_ROAD_CODE_PATTERN.search(value) is None
        ]
        for road_name in unresolved_names:
            road_codes.extend(await self._query_road_codes(road_name))
            if len(set(road_codes)) >= limit:
                break
        return list(dict.fromkeys(road_codes))[:limit]

    @staticmethod
    def _extract_road_codes(candidates: list[str]) -> list[str]:
        """从候选值中提取道路编码，兼容整句里夹带的小写高速编号。"""

        road_codes: list[str] = []
        for value in candidates:
            for match in _EMBEDDED_ROAD_CODE_PATTERN.findall(value):
                road_code = match.upper()
                if road_code not in road_codes:
                    road_codes.append(road_code)
        return road_codes

    @staticmethod
    def _collect_candidates(
        state: AgentState,
        step_id: str,
        arguments: ResolvedArguments,
    ) -> list[str]:
        values: list[object] = []
        for field_name in ("road_codes", "roads"):
            field_value = arguments.arguments.get(field_name)
            if isinstance(field_value, list):
                values.extend(field_value)
        values.extend(
            arguments.arguments.get(field_name)
            for field_name in ("road_code", "road_name", "road", "target", "query")
        )
        current_step = get_execution_step(state, step_id=step_id)
        step_results = state.get("step_results", {})
        if current_step and isinstance(step_results, dict):
            for dependency in current_step.depends_on:
                result = step_results.get(dependency)
                if isinstance(result, ExecutorResult) and result.executor == "route":
                    values.extend(
                        ConstructionRoadResolver._find_road_values(result.normalized_result)
                    )
        normalized_values = (
            str(value).strip() for value in values if str(value or "").strip()
        )
        return list(dict.fromkeys(normalized_values))

    async def _query_road_codes(self, road_name: str) -> list[str]:
        output = await self._tool_registry.execute_named_tool(
            tool_name="live_road_event_query",
            arguments={"road": road_name},
        )
        payload = loads(output)
        if not isinstance(payload, list):
            return []
        return list(
            dict.fromkeys(
                str(item.get("roadGBCode") or "").strip().upper()
                for item in payload
                if isinstance(item, dict)
                and _ROAD_CODE_PATTERN.fullmatch(str(item.get("roadGBCode") or "").strip())
            )
        )

    @staticmethod
    def _find_road_values(value: object) -> list[str]:
        values: list[str] = []
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {"roadGBCode", "road_code", "road_names"}:
                    values.extend(ConstructionRoadResolver._flatten_strings(item))
                else:
                    values.extend(ConstructionRoadResolver._find_road_values(item))
        elif isinstance(value, list):
            for item in value:
                values.extend(ConstructionRoadResolver._find_road_values(item))
        return values

    @staticmethod
    def _flatten_strings(value: object) -> list[str]:
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        normalized_value = str(value or "").strip()
        return [normalized_value] if normalized_value else []
