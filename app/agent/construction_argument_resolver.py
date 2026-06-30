"""施工计划查询参数解析。"""

from __future__ import annotations

import re

from app.agent.argument_resolver import ArgumentResolver
from app.agent.construction_time import resolve_construction_time_range
from app.agent.state import AgentState, ResolvedArguments

_ROAD_CODE_PATTERN = re.compile(r"[GS]\d{1,4}", re.IGNORECASE)
_DIRECTION_PATTERN = re.compile(
    r"(?P<direction>[\u4e00-\u9fffA-Za-z0-9]{1,8}方向|[东南西北沪杭甬宁温苏嘉湖绍金台衢丽]{1,3}向|上行|下行)"
)
_IMPACT_KEYWORDS = ("封道", "封闭", "占道", "限速", "借道", "中断通行")
_TYPE_KEYWORDS = ("养护", "拓宽", "改扩建", "路面施工", "桥梁施工", "隧道施工")
_LOCATION_PATTERN = re.compile(
    r"([\u4e00-\u9fffA-Za-z0-9]{2,20}(?:收费站|枢纽|互通|隧道|路段))"
)
_DIRECTION_LEADING_NOISE_CHARS = frozenset("往到至朝向去前开驶赴")


class ConstructionArgumentResolver:
    """解析施工计划执行步骤所需的道路和筛选参数。"""

    def __init__(self, traffic_resolver: ArgumentResolver | None = None) -> None:
        self._traffic_resolver = traffic_resolver or ArgumentResolver()

    def resolve(self, state: AgentState) -> ResolvedArguments:
        """复用路况推断能力并补充施工专用参数。"""

        message = str(state.get("latest_user_message", ""))
        traffic_arguments = self._traffic_resolver.resolve_for_executor(
            state,
            executor="traffic",
        )
        arguments = dict(traffic_arguments.arguments)
        road_codes = self._extract_road_codes(arguments, message)
        if road_codes:
            arguments["road_codes"] = road_codes
            arguments["road_code"] = road_codes[0]
            arguments["road"] = road_codes[0]

        time_range = resolve_construction_time_range(message)
        arguments["time_range"] = time_range
        arguments["time_expression"] = time_range.source_text
        arguments["query"] = message
        arguments.update(self._extract_optional_filters(message, arguments))
        return ResolvedArguments(
            category="traffic_status",
            arguments=arguments,
            missing_fields=(
                []
                if road_codes or arguments.get("road") or arguments.get("road_name")
                else ["road_code"]
            ),
            extraction_mode="rule_based_construction",
        )

    @staticmethod
    def _extract_road_codes(arguments: dict[str, object], message: str) -> list[str]:
        candidates: list[object] = [
            arguments.get("road_code"),
            arguments.get("road"),
            *list(arguments.get("roads") or []),
            message,
        ]
        road_codes: list[str] = []
        for candidate in candidates:
            for match in _ROAD_CODE_PATTERN.findall(str(candidate or "")):
                road_code = match.upper()
                if road_code not in road_codes:
                    road_codes.append(road_code)
        return road_codes[:10]

    @staticmethod
    def _extract_optional_filters(
        message: str,
        arguments: dict[str, object],
    ) -> dict[str, object]:
        filters: dict[str, object] = {}
        direction = ConstructionArgumentResolver._extract_direction(message, arguments)
        if direction:
            filters["direction"] = direction
        toll_station = str(arguments.get("toll_station") or "").strip()
        location_match = _LOCATION_PATTERN.search(message)
        if toll_station:
            filters["location"] = toll_station
        elif location_match:
            filters["location"] = location_match.group(1)
        for keyword in _TYPE_KEYWORDS:
            if keyword in message:
                filters["construction_type"] = keyword
                break
        for keyword in _IMPACT_KEYWORDS:
            if keyword in message:
                filters["impact"] = keyword
                break
        return filters

    @staticmethod
    def _extract_direction(message: str, arguments: dict[str, object]) -> str | None:
        cleaned_message = _ROAD_CODE_PATTERN.sub(" ", message)
        time_expression = str(arguments.get("time_expression") or "").strip()
        if time_expression:
            cleaned_message = cleaned_message.replace(time_expression, " ")
        message_match = _DIRECTION_PATTERN.search(cleaned_message)
        if message_match is not None:
            return ConstructionArgumentResolver._normalize_direction(message_match["direction"])

        direction = str(arguments.get("direction") or "").strip()
        return ConstructionArgumentResolver._normalize_direction(direction)

    @staticmethod
    def _normalize_direction(direction: str) -> str | None:
        normalized_direction = _ROAD_CODE_PATTERN.sub("", direction).strip()
        normalized_direction = ConstructionArgumentResolver._strip_direction_leading_noise(
            normalized_direction
        )
        return normalized_direction or None

    @staticmethod
    def _strip_direction_leading_noise(direction: str) -> str:
        """剥离方向词前的动作/介词噪声，避免按连接词枚举扩正则。"""

        normalized_direction = direction.strip()
        while normalized_direction.endswith("方向"):
            direction_name = normalized_direction[: -len("方向")]
            if len(direction_name) <= 2:
                break
            if direction_name[0] not in _DIRECTION_LEADING_NOISE_CHARS:
                break
            normalized_direction = direction_name[1:] + "方向"
        return normalized_direction
