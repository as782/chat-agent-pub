"""执行路况道路查询与重试策略。"""

from __future__ import annotations

from json import loads

from app.agent.direction.filter import filter_road_payload_events_for_travel_direction
from app.agent.traffic.context_formatter import deduplicate_strings, normalize_station_name
from app.agent.traffic.payload_validator import extract_exit_items
from app.tools.registry import ToolRegistry


class TrafficQueryExecutor:
    """封装路况工具调用、方向过滤和按道路名称重试策略。"""

    def __init__(self, *, tool_registry: ToolRegistry) -> None:
        self._tool_registry = tool_registry

    async def execute(self, query_arguments: dict[str, object]) -> list[dict[str, object]]:
        """按道路列表执行路况查询，并在必要时退回到道路名称重试。"""

        queried_roads = query_arguments.get("queried_roads")
        normalized_roads = (
            deduplicate_strings(queried_roads) if isinstance(queried_roads, list) else []
        )

        road_results: list[dict[str, object]] = []
        origin = query_arguments.get("origin")
        destination = query_arguments.get("destination")
        explicit_direction = query_arguments.get("direction")
        requested_road_name = str(query_arguments.get("road_name") or "").strip()
        requested_road_code = str(query_arguments.get("road_code") or "").strip().upper()
        for road in normalized_roads:
            api_result = await self.query_single_road(
                road=road,
                origin=origin,
                destination=destination,
                explicit_direction=explicit_direction,
            )
            api_result, road = await self._retry_by_requested_road_name_if_needed(
                query_arguments=query_arguments,
                query_road=road,
                requested_road_name=requested_road_name,
                requested_road_code=requested_road_code,
                api_result=api_result,
                origin=origin,
                destination=destination,
                explicit_direction=explicit_direction,
            )
            road_results.append(
                {
                    "query_road": road,
                    "api_result": api_result,
                }
            )
        return road_results

    async def _retry_by_requested_road_name_if_needed(
        self,
        *,
        query_arguments: dict[str, object],
        query_road: str,
        requested_road_name: str,
        requested_road_code: str,
        api_result: list[dict[str, object]],
        origin: object,
        destination: object,
        explicit_direction: object,
    ) -> tuple[list[dict[str, object]], str]:
        if not should_retry_by_requested_road_name(
            query_road=query_road,
            requested_road_name=requested_road_name,
            requested_road_code=requested_road_code,
            api_result=api_result,
        ):
            return api_result, query_road

        retry_api_result = await self.query_single_road(
            road=requested_road_name,
            origin=origin,
            destination=destination,
            explicit_direction=explicit_direction,
        )
        if should_keep_original_toll_station_result(
            query_arguments=query_arguments,
            original_api_result=api_result,
            retry_api_result=retry_api_result,
        ):
            return api_result, query_road
        if retry_api_result:
            return retry_api_result, requested_road_name
        return api_result, query_road

    async def query_single_road(
        self,
        *,
        road: str,
        origin: object,
        destination: object,
        explicit_direction: object,
    ) -> list[dict[str, object]]:
        """查询单条道路，并按出行方向过滤返回项。"""

        tool_output = await self._tool_registry.execute_named_tool(
            tool_name="live_road_event_query",
            arguments={"road": road},
        )
        return [
            filter_road_payload_events_for_travel_direction(
                road_payload=item,
                origin=origin,
                destination=destination,
                explicit_direction=explicit_direction,
            )
            for item in parse_tool_output(tool_output)
        ]


def should_keep_original_toll_station_result(
    *,
    query_arguments: dict[str, object],
    original_api_result: list[dict[str, object]],
    retry_api_result: list[dict[str, object]],
) -> bool:
    toll_station = resolve_requested_toll_station(query_arguments)
    if not toll_station:
        return False
    if not contains_toll_station(
        response_payload=original_api_result,
        toll_station=toll_station,
    ):
        return False
    return not contains_toll_station(
        response_payload=retry_api_result,
        toll_station=toll_station,
    )


def resolve_requested_toll_station(query_arguments: dict[str, object]) -> str:
    toll_station = str(query_arguments.get("toll_station") or "").strip()
    if toll_station:
        return toll_station
    target = str(query_arguments.get("target") or "").strip()
    return target if "收费站" in target else ""


def contains_toll_station(
    *,
    response_payload: list[dict[str, object]],
    toll_station: str,
) -> bool:
    normalized_station = normalize_station_name(toll_station)
    if not normalized_station:
        return False
    return any(
        normalize_station_name(str(item.get("toll_name") or "").strip()) == normalized_station
        for item in extract_exit_items(response_payload)
    )


def should_retry_by_requested_road_name(
    *,
    query_road: str,
    requested_road_name: str,
    requested_road_code: str,
    api_result: list[dict[str, object]],
) -> bool:
    if not requested_road_name or not requested_road_code:
        return False
    if query_road.strip().upper() != requested_road_code:
        return False
    if not api_result:
        return True
    return not any(
        road_name_matches(
            requested_road_name,
            str(item.get("roadName") or "").strip(),
        )
        for item in api_result
        if isinstance(item, dict)
    )


def road_name_matches(requested_road_name: str, returned_road_name: str) -> bool:
    requested = normalize_road_name_for_match(requested_road_name)
    returned = normalize_road_name_for_match(returned_road_name)
    if not requested or not returned:
        return False
    return requested in returned or returned in requested


def normalize_road_name_for_match(value: object) -> str:
    normalized = str(value or "").strip().lower()
    for token in ("高速公路", "高速", "公路", "（", "）", "(", ")", " ", "\t", "\n"):
        normalized = normalized.replace(token, "")
    return normalized


def parse_tool_output(tool_output: str) -> list[dict[str, object]]:
    """解析路况工具返回的 JSON 字符串。"""

    response_payload = loads(tool_output)
    if isinstance(response_payload, list):
        return [item for item in response_payload if isinstance(item, dict)]
    return []
