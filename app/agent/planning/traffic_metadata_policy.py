"""Planner 的 traffic metadata 归一化策略。"""

from __future__ import annotations

from collections.abc import Callable
from re import compile as re_compile

from app.agent.catalog.facility import load_default_facility_catalog
from app.agent.route.road_inference import infer_traffic_context

_ROAD_SEGMENT_SPLIT_PATTERN = re_compile(r"(?:/|、|，|,|；|;|以及|及|和|与|跟|还是)")
_ROAD_CODE_ONLY_PATTERN = re_compile(r"^[GS]\d{1,4}$")
_ROAD_TOKEN_PATTERN = re_compile(
    r"(?:"
    r"[GS]\d{1,4}"
    r"|[\u4e00-\u9fff]{2,16}(?:高速公路|高速|绕城高速|绕城|环线高速|环线|快速路|国道|省道|大道|大桥|隧道|路段|连接线|联络线)"
    r")"
)


def normalize_traffic_metadata(
    *,
    metadata: dict[str, object],
    latest_user_message: str,
    normalize_traffic_target: Callable[[str], str],
) -> dict[str, object]:
    """Normalize traffic metadata to canonical road names/codes when possible."""

    normalized_metadata = normalize_traffic_road_fields(dict(metadata))
    message = str(metadata.get("query") or latest_user_message or "").strip()
    target = str(
        normalized_metadata.get("target") or normalize_traffic_target(message) or ""
    ).strip()
    raw_roads = normalized_metadata.get("roads")
    explicit_roads = (
        [str(item).strip() for item in raw_roads if str(item).strip()]
        if isinstance(raw_roads, list)
        else []
    )

    inferred_context = infer_traffic_context(
        message=message,
        normalized_target=target,
        explicit_roads=explicit_roads,
    )

    if inferred_context.road is not None and not any(
        normalized_metadata.get(key) for key in ("road", "roads", "road_name", "road_code")
    ):
        normalized_metadata["road"] = inferred_context.road
    if inferred_context.roads and not normalized_metadata.get("roads"):
        normalized_metadata["roads"] = list(inferred_context.roads)
    if inferred_context.target is not None and not normalized_metadata.get("target"):
        normalized_metadata["target"] = inferred_context.target
    if inferred_context.direction is not None and not normalized_metadata.get("direction"):
        normalized_metadata["direction"] = inferred_context.direction
    toll_station = str(
        normalized_metadata.get("toll_station") or inferred_context.toll_station or ""
    ).strip()
    if toll_station:
        normalized_metadata["toll_station"] = toll_station
        catalog = load_default_facility_catalog()
        toll_match = catalog.best_toll_station(
            f"{toll_station} {message}",
            source="planner",
        )
        if toll_match is not None:
            normalized_metadata["toll_station"] = toll_match.canonical_name
            if toll_match.road_code:
                normalized_metadata["road_code"] = toll_match.road_code
                normalized_metadata["road"] = toll_match.road_code
            elif toll_match.road_name_core and not normalized_metadata.get("road"):
                normalized_metadata["road"] = toll_match.road_name_core
            if toll_match.road_name_core:
                normalized_metadata["road_name"] = toll_match.road_name_core

    return normalize_traffic_road_fields(normalized_metadata)


def normalize_traffic_road_fields(metadata: dict[str, object]) -> dict[str, object]:
    """Coerce traffic road fields into stable single-value or list shapes."""

    normalized_metadata = dict(metadata)
    for field_name in ("road", "roads", "road_name", "road_code"):
        normalized_metadata.pop(field_name, None)

    primary_record: dict[str, str] = {}
    additional_records: list[dict[str, str]] = []

    for field_name in ("road_name", "road_code"):
        parsed_records, has_multiple = parse_traffic_road_field(metadata.get(field_name))
        if not parsed_records:
            continue
        if len(parsed_records) == 1 and not has_multiple:
            merge_primary_traffic_road_record(
                primary_record,
                parsed_records[0],
                trust_pair=True,
            )
            continue
        for record in parsed_records:
            append_traffic_road_record(additional_records, record)

    for field_name in ("road", "roads"):
        parsed_records, has_multiple = parse_traffic_road_field(metadata.get(field_name))
        if not parsed_records:
            continue
        if len(parsed_records) == 1 and not has_multiple:
            merged = merge_primary_traffic_road_record(
                primary_record,
                parsed_records[0],
                trust_pair=False,
            )
            if merged:
                continue
            if primary_record:
                continue
        for record in parsed_records:
            append_traffic_road_record(additional_records, record)

    normalized_records: list[dict[str, str]] = []
    if primary_record:
        append_traffic_road_record(normalized_records, primary_record)
    for record in additional_records:
        append_traffic_road_record(normalized_records, record)

    if len(normalized_records) > 1:
        normalized_metadata["roads"] = [
            select_query_road_identifier(record) for record in normalized_records
        ]
        return normalized_metadata

    if normalized_records:
        record = normalized_records[0]
        normalized_metadata["road"] = select_query_road_identifier(record)
        road_name = record.get("road_name")
        road_code = record.get("road_code")
        if road_name:
            normalized_metadata["road_name"] = road_name
        if road_code:
            normalized_metadata["road_code"] = road_code

    return normalized_metadata


def parse_traffic_road_field(value: object) -> tuple[list[dict[str, str]], bool]:
    """Parse road-related metadata fields into stable single-road records."""

    raw_segments: list[str] = []
    if isinstance(value, list):
        for item in value:
            item_segments = split_traffic_road_segments(item)
            raw_segments.extend(item_segments)
    elif value is not None:
        raw_segments.extend(split_traffic_road_segments(value))

    if not raw_segments:
        return [], False

    parsed_records: list[dict[str, str]] = []
    has_multiple = len(raw_segments) > 1
    for segment in raw_segments:
        segment_records = parse_traffic_road_segment(segment)
        if len(segment_records) > 1:
            has_multiple = True
        for record in segment_records:
            append_traffic_road_record(parsed_records, record)
    return parsed_records, has_multiple


def split_traffic_road_segments(value: object) -> list[str]:
    """Split serialized road identifiers into segments."""

    if value is None:
        return []

    normalized_value = str(value).strip()
    if not normalized_value:
        return []

    segments = [
        segment.strip()
        for segment in _ROAD_SEGMENT_SPLIT_PATTERN.split(normalized_value)
        if segment.strip()
    ]
    return segments or [normalized_value]


def parse_traffic_road_segment(segment: str) -> list[dict[str, str]]:
    """Parse one road segment into canonical road records."""

    tokens = deduplicate_strings(
        [match.group(0).strip() for match in _ROAD_TOKEN_PATTERN.finditer(segment)]
    )
    if not tokens:
        return []

    road_codes = [token.upper() for token in tokens if looks_like_road_code(token)]
    road_names = [token for token in tokens if not looks_like_road_code(token)]

    if len(road_codes) == 1 and len(road_names) == 1:
        return [
            {
                "road": road_names[0],
                "road_name": road_names[0],
                "road_code": road_codes[0],
            }
        ]

    if len(tokens) == 1:
        if road_codes:
            return [{"road": road_codes[0], "road_code": road_codes[0]}]
        return [{"road": road_names[0], "road_name": road_names[0]}]

    parsed_records: list[dict[str, str]] = []
    for token in tokens:
        if looks_like_road_code(token):
            normalized_code = token.upper()
            parsed_records.append({"road": normalized_code, "road_code": normalized_code})
        else:
            parsed_records.append({"road": token, "road_name": token})
    return parsed_records


def looks_like_road_code(value: str) -> bool:
    """Return whether the value is a pure road code."""

    normalized_value = value.strip().upper()
    return _ROAD_CODE_ONLY_PATTERN.search(normalized_value) is not None


def merge_primary_traffic_road_record(
    primary_record: dict[str, str],
    candidate_record: dict[str, str],
    *,
    trust_pair: bool,
) -> bool:
    """Merge a single parsed road record into the primary record when compatible."""

    if not primary_record:
        primary_record.update(candidate_record)
        return True

    road_name = candidate_record.get("road_name")
    road_code = candidate_record.get("road_code")
    road = candidate_record.get("road")
    has_shared_identifier = (
        bool(road_name and primary_record.get("road_name") == road_name)
        or bool(road_code and primary_record.get("road_code") == road_code)
        or bool(road and primary_record.get("road") == road)
    )
    if not trust_pair and not has_shared_identifier:
        return False

    if road_name and not primary_record.get("road_name"):
        primary_record["road_name"] = road_name
    if road_code and not primary_record.get("road_code"):
        primary_record["road_code"] = road_code
    if not primary_record.get("road"):
        primary_record["road"] = road or road_name or road_code or ""
    return True


def append_traffic_road_record(
    records: list[dict[str, str]],
    candidate_record: dict[str, str],
) -> None:
    """Append a parsed road record, merging duplicates when identifiers match."""

    candidate_road = candidate_record.get("road")
    candidate_name = candidate_record.get("road_name")
    candidate_code = candidate_record.get("road_code")
    for existing_record in records:
        has_shared_identifier = (
            bool(candidate_name and existing_record.get("road_name") == candidate_name)
            or bool(candidate_code and existing_record.get("road_code") == candidate_code)
            or bool(candidate_road and existing_record.get("road") == candidate_road)
        )
        if not has_shared_identifier:
            continue
        if candidate_name and not existing_record.get("road_name"):
            existing_record["road_name"] = candidate_name
        if candidate_code and not existing_record.get("road_code"):
            existing_record["road_code"] = candidate_code
        if not existing_record.get("road"):
            existing_record["road"] = candidate_road or candidate_name or candidate_code or ""
        return

    records.append(dict(candidate_record))


def select_query_road_identifier(record: dict[str, str]) -> str:
    """Prefer road code for downstream queries, then fall back to name."""

    return str(
        record.get("road_code") or record.get("road_name") or record.get("road") or ""
    ).strip()


def deduplicate_strings(values: list[str]) -> list[str]:
    """Keep stable unique non-empty strings."""

    unique_values: list[str] = []
    for value in values:
        normalized_value = str(value).strip()
        if normalized_value and normalized_value not in unique_values:
            unique_values.append(normalized_value)
    return unique_values
