"""施工计划业务节点。"""

from __future__ import annotations

import asyncio
from json import loads

from app.agent.construction_filter import filter_construction_plans
from app.agent.construction_road_resolver import ConstructionRoadResolver
from app.agent.construction_time import ConstructionTimeRange
from app.agent.prompts import CONSTRUCTION_CONTEXT_PROMPT_PREFIX, UPSTREAM_SERVICE_ERROR_REPLY
from app.agent.state import (
    AgentState,
    ExecutorResult,
    ResolvedArguments,
    merge_step_result,
    resolve_active_execution_step_id,
    resolve_step_arguments,
)
from app.core.exceptions import UpstreamServiceException
from app.core.logger import get_logger
from app.tools.registry import ToolRegistry

MAX_CONSTRUCTION_ROADS = 10
MAX_CONSTRUCTION_CONCURRENCY = 5
LOGGER = get_logger(__name__)


class ConstructionNode:
    """查询并筛选用户明确要求的道路施工计划。"""

    def __init__(self, *, tool_registry: ToolRegistry | None = None) -> None:
        self._tool_registry = tool_registry or ToolRegistry()
        self._road_resolver = ConstructionRoadResolver(self._tool_registry)

    async def run(self, state: AgentState) -> dict[str, object]:
        """执行施工计划查询并生成仅含命中记录的上下文。"""

        step_id = resolve_active_execution_step_id(
            state,
            executor="construction",
            default_step_id="construction_1",
        )
        resolved_arguments = resolve_step_arguments(
            state,
            step_id=step_id,
            executor="construction",
        )
        if not isinstance(resolved_arguments, ResolvedArguments):
            return {"construction_context": None}

        road_codes = await self._road_resolver.resolve(
            state,
            step_id=step_id,
            arguments=resolved_arguments,
            limit=MAX_CONSTRUCTION_ROADS,
        )
        if not road_codes:
            return self._build_missing_road_result(state, step_id)
        try:
            per_road_results = await self._query_roads(road_codes)
        except UpstreamServiceException as exception:
            raise UpstreamServiceException(
                UPSTREAM_SERVICE_ERROR_REPLY,
                error_code=exception.error_code,
                status_code=exception.status_code,
                details=exception.details,
            ) from exception

        filtered_plans = self._filter_results(per_road_results, resolved_arguments)
        result = ExecutorResult(
            step_id=step_id,
            executor="construction",
            is_success=True,
            raw_result={"road_codes": road_codes, "per_road_results": per_road_results},
            normalized_result={
                "road_codes": road_codes,
                "time_range": self._serialize_time_range(resolved_arguments),
                "plans": filtered_plans,
                "matched_count": len(filtered_plans),
            },
            summary=f"施工计划查询成功，命中 {len(filtered_plans)} 条记录。",
        )
        return {
            "construction_context": self._build_context(resolved_arguments, filtered_plans),
            **merge_step_result(state, result=result),
        }

    async def _query_roads(self, road_codes: list[str]) -> list[dict[str, object]]:
        semaphore = asyncio.Semaphore(MAX_CONSTRUCTION_CONCURRENCY)

        async def query(road_code: str) -> dict[str, object]:
            async with semaphore:
                output = await self._tool_registry.execute_named_tool(
                    tool_name="live_construction_plan_query",
                    arguments={"road_gb_code": road_code},
            )
            payload = loads(output)
            plans = self._extract_plans(payload)
            return {"road_code": road_code, "plans": plans}

        query_results = await asyncio.gather(
            *(query(code) for code in road_codes),
            return_exceptions=True,
        )
        successful_results: list[dict[str, object]] = []
        failures: list[BaseException] = []
        for road_code, query_result in zip(road_codes, query_results, strict=True):
            if isinstance(query_result, BaseException):
                failures.append(query_result)
                LOGGER.warning(
                    "施工计划道路查询失败，已保留其他道路结果: road_code=%s error=%s",
                    road_code,
                    str(query_result),
                )
                continue
            successful_results.append(query_result)
        if not successful_results and failures:
            first_failure = failures[0]
            if isinstance(first_failure, UpstreamServiceException):
                raise first_failure
            raise UpstreamServiceException(
                "Construction plan queries failed.",
                error_code="construction_query_failed",
            ) from first_failure
        return successful_results

    @staticmethod
    def _extract_plans(payload: object) -> list[object]:
        """兼容施工计划接口直接返回列表或标准响应包两种结构。"""

        if isinstance(payload, list):
            return payload
        if not isinstance(payload, dict):
            return []
        data = payload.get("data")
        if isinstance(data, list):
            return data
        LOGGER.warning(
            "施工计划响应结构未包含列表数据: payload_keys=%s",
            sorted(str(key) for key in payload.keys()),
        )
        return []

    def _filter_results(
        self,
        per_road_results: list[dict[str, object]],
        arguments: ResolvedArguments,
    ) -> list[dict[str, object]]:
        time_range = arguments.arguments.get("time_range")
        if not isinstance(time_range, ConstructionTimeRange):
            return []
        filtered_plans: list[dict[str, object]] = []
        for road_result in per_road_results:
            plans = road_result.get("plans")
            if not isinstance(plans, list):
                continue
            filtered_plans.extend(
                filter_construction_plans(
                    [item for item in plans if isinstance(item, dict)],
                    road_code=str(road_result.get("road_code") or ""),
                    time_range=time_range,
                    direction=self._optional_string(arguments, "direction"),
                    location=self._optional_string(arguments, "location"),
                    construction_type=self._optional_string(arguments, "construction_type"),
                    impact=self._optional_string(arguments, "impact"),
                )
            )
        return sorted(filtered_plans, key=lambda item: str(item.get("beginTime") or ""))

    @staticmethod
    def _optional_string(arguments: ResolvedArguments, key: str) -> str | None:
        value = str(arguments.arguments.get(key) or "").strip()
        return value or None

    @staticmethod
    def _serialize_time_range(arguments: ResolvedArguments) -> dict[str, object]:
        time_range = arguments.arguments.get("time_range")
        if not isinstance(time_range, ConstructionTimeRange):
            return {}
        return {
            "start_time": time_range.start_time.isoformat(),
            "end_time": time_range.end_time.isoformat(),
            "source_text": time_range.source_text,
            "used_default": time_range.used_default,
        }

    @staticmethod
    def _build_context(
        arguments: ResolvedArguments,
        plans: list[dict[str, object]],
    ) -> str:
        time_range = ConstructionNode._serialize_time_range(arguments)
        lines = [
            CONSTRUCTION_CONTEXT_PROMPT_PREFIX,
            f"查询时间：{time_range.get('source_text', '今天')}",
            f"是否使用默认时间：{'是' if time_range.get('used_default') else '否'}",
            f"命中记录数：{len(plans)}",
        ]
        for index, plan in enumerate(plans, start=1):
            lines.append(
                f"{index}. {plan.get('roadGBCode', '')} {plan.get('roadName', '')} | "
                f"计划开始：{plan.get('beginTime', '')} | {plan.get('directionName', '')} | "
                f"{plan.get('subEventTypeName', '')} | {plan.get('situation', '')} | "
                f"{plan.get('situationRemark', '')}"
            )
        return "\n".join(lines)

    @staticmethod
    def _build_missing_road_result(state: AgentState, step_id: str) -> dict[str, object]:
        result = ExecutorResult(
            step_id=step_id,
            executor="construction",
            is_success=False,
            normalized_result={"plans": [], "matched_count": 0, "missing_road_code": True},
            summary="未能确定施工计划查询所需的道路编码。",
            error="missing_road_code",
        )
        return {
            "construction_context": (
                f"{CONSTRUCTION_CONTEXT_PROMPT_PREFIX}\n未能确定道路编码，请用户补充高速编号。"
            ),
            **merge_step_result(state, result=result),
        }
