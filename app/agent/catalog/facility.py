"""设施目录与快速检索 —— 服务区与收费站的索引、匹配、查询。"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.agent.facility.index import _RecordPool  # noqa: F401 - re-exported for internal use
from app.core.logger import get_logger

RecordType = Literal["service_area", "toll_station"]

LOGGER = get_logger(__name__)

DEFAULT_CATALOG_PATH = Path(__file__).parent.parent / "data" / "facility_catalog.json"

_NORMALIZE_PATTERN = re.compile(r"[\s\-_—–,，。\.、;；:：/\\|·`'\"\u201c\u201d\u2018\u2019（）()【】\[\]{}<>《》]+")  # noqa: E501
_PAREN_PATTERN = re.compile(r"[（(][^（）()]*[）)]")
_ROAD_CODE_PATTERN = re.compile(r"^[GS]\d{1,4}$", re.IGNORECASE)
_GENERIC_TOLL_TOKENS: tuple[str, ...] = (
    "收费站",
    "收费口",
    "收费主站",
    "收费副站",
    "主站",
    "副站",
)
_TOLL_QUERY_STATUS_TOKENS: tuple[str, ...] = (
    "关闭",
    "封闭",
    "管制",
    "施工",
    "事故",
    "堵车",
    "拥堵",
    "缓行",
    "通行",
    "正常",
)


def _unique_strings(values: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        normalized = value.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(normalized)
    return tuple(ordered)


def _normalize_text(value: object | None) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    if not text:
        return ""
    text = _NORMALIZE_PATTERN.sub("", text)
    return text


def _normalize_road_code(value: object | None) -> str:
    text = _normalize_text(value).upper()
    return text if _ROAD_CODE_PATTERN.fullmatch(text) else text


def _strip_parentheses(value: str) -> str:
    return _PAREN_PATTERN.sub("", value).strip()


def _road_name_core(value: object | None, road_code: str | None = None) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    normalized_code = _normalize_road_code(road_code)
    if normalized_code and text.upper().startswith(normalized_code):
        text = text[len(normalized_code) :].strip()
    text = text.lstrip("：:").strip()
    return text


def _road_name_aliases(value: object | None, road_code: str | None = None) -> list[str]:
    raw_text = str(value or "").strip()
    core_text = _road_name_core(raw_text, road_code=road_code)
    aliases: list[str] = []
    if raw_text:
        aliases.append(raw_text)
    if core_text:
        aliases.append(core_text)
        aliases.append(_strip_parentheses(core_text))
        paren_match = re.search(r"[（(]([^（）()]+)[）)]", core_text)
        if paren_match is not None:
            aliases.append(paren_match.group(1).strip())
    if road_code:
        aliases.append(f"{road_code}{core_text}" if core_text else road_code)
    return list(_unique_strings([alias for alias in aliases if alias]))


def _build_search_terms(*values: object | None) -> tuple[str, ...]:
    terms: list[str] = []
    for value in values:
        if isinstance(value, (list, tuple, set)):
            for item in value:
                normalized = _normalize_text(item)
                if normalized:
                    terms.append(normalized)
            continue
        normalized = _normalize_text(value)
        if normalized:
            terms.append(normalized)
    return _unique_strings(terms)


@dataclass(frozen=True, slots=True)
class ServiceAreaRecord:
    """Normalized service area record."""

    record_id: str
    canonical_name: str
    group_name: str
    road_id: str
    road_code: str
    road_name_raw: str
    road_name_core: str
    geographical_zone: str
    direction_type: str
    direction: str
    direction_name: str
    direction_aliasname: str
    start_site: str
    end_site: str
    aliases: tuple[str, ...]
    preferred_query_terms: tuple[str, ...]
    search_terms: tuple[str, ...]
    group_key: str

    @classmethod
    def from_mapping(cls, mapping: dict[str, object], *, record_id: str | None = None) -> ServiceAreaRecord:  # noqa: E501
        name = str(
            mapping.get("canonical_name")
            or mapping.get("name")
            or mapping.get("service_area_name")
            or ""
        ).strip()
        group_name = _strip_parentheses(name)
        road_code = _normalize_road_code(mapping.get("road_code") or mapping.get("road_gb_code"))
        road_name_raw = str(mapping.get("road_name_raw") or mapping.get("road_name") or "").strip()
        road_name_core = _road_name_core(road_name_raw, road_code=road_code)
        geographical_zone = str(mapping.get("geographical_zone") or mapping.get("zone") or "").strip()  # noqa: E501
        direction_type = str(mapping.get("direction_type") or "").strip()
        direction = str(mapping.get("direction") or "").strip()
        direction_name = str(mapping.get("direction_name") or "").strip()
        direction_aliasname = str(mapping.get("direction_aliasname") or "").strip()
        start_site = str(mapping.get("start_site") or "").strip()
        end_site = str(mapping.get("end_site") or "").strip()
        aliases = _unique_strings(
            [
                name,
                group_name,
                f"{group_name}{geographical_zone}" if group_name and geographical_zone else "",
                f"{group_name}{direction_name}" if group_name and direction_name else "",
                f"{group_name}{direction_aliasname}" if group_name and direction_aliasname else "",
                f"{group_name}{direction}" if group_name and direction else "",
                road_name_core,
                road_name_raw,
                start_site,
                end_site,
            ]
        )
        preferred_query_terms = _unique_strings(
            [
                f"{group_name}{geographical_zone}" if group_name and geographical_zone else "",
                f"{group_name}{direction_name}" if group_name and direction_name else "",
                f"{group_name}{direction_aliasname}" if group_name and direction_aliasname else "",
                group_name,
            ]
        )
        search_terms = _build_search_terms(
            aliases,
            road_code,
            road_name_core,
            road_name_raw,
            geographical_zone,
            direction_type,
            direction,
            direction_name,
            direction_aliasname,
            start_site,
            end_site,
        )
        group_key = f"{group_name}|{road_code or road_name_core}"
        return cls(
            record_id=record_id or str(mapping.get("record_id") or mapping.get("id") or len(group_name)),  # noqa: E501
            canonical_name=name,
            group_name=group_name,
            road_id=str(mapping.get("road_id") or "").strip(),
            road_code=road_code,
            road_name_raw=road_name_raw,
            road_name_core=road_name_core,
            geographical_zone=geographical_zone,
            direction_type=direction_type,
            direction=direction,
            direction_name=direction_name,
            direction_aliasname=direction_aliasname,
            start_site=start_site,
            end_site=end_site,
            aliases=aliases,
            preferred_query_terms=preferred_query_terms,
            search_terms=search_terms,
            group_key=group_key,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "record_id": self.record_id,
            "canonical_name": self.canonical_name,
            "group_name": self.group_name,
            "road_id": self.road_id,
            "road_code": self.road_code,
            "road_name_raw": self.road_name_raw,
            "road_name_core": self.road_name_core,
            "geographical_zone": self.geographical_zone,
            "direction_type": self.direction_type,
            "direction": self.direction,
            "direction_name": self.direction_name,
            "direction_aliasname": self.direction_aliasname,
            "start_site": self.start_site,
            "end_site": self.end_site,
            "aliases": list(self.aliases),
            "preferred_query_terms": list(self.preferred_query_terms),
            "search_terms": list(self.search_terms),
            "group_key": self.group_key,
        }


@dataclass(frozen=True, slots=True)
class TollStationRecord:
    """Normalized toll station record."""

    record_id: str
    facility_id: str
    canonical_name: str
    group_name: str
    road_id: str
    road_code: str
    road_name_raw: str
    road_name_core: str
    station_kind: str
    aliases: tuple[str, ...]
    preferred_query_terms: tuple[str, ...]
    search_terms: tuple[str, ...]
    group_key: str

    @classmethod
    def from_mapping(cls, mapping: dict[str, object], *, record_id: str | None = None) -> TollStationRecord:  # noqa: E501
        name = str(mapping.get("canonical_name") or mapping.get("name") or mapping.get("station_name") or "").strip()  # noqa: E501
        group_name = _strip_toll_suffix(name)
        road_code = _normalize_road_code(mapping.get("road_code") or mapping.get("road_gb_code"))
        road_name_raw = str(mapping.get("road_name_raw") or mapping.get("road_name") or "").strip()
        road_name_core = _road_name_core(road_name_raw, road_code=road_code)
        station_kind = _infer_station_kind(name)
        aliases = _unique_strings(
            [
                name,
                group_name,
                f"{group_name}收费站" if group_name else "",
                f"{group_name}收费主站" if group_name else "",
                f"{group_name}收费副站" if group_name else "",
                f"{group_name}主站" if group_name else "",
                f"{group_name}副站" if group_name else "",
                road_name_core,
                road_name_raw,
                road_code,
            ]
        )
        preferred_query_terms = _unique_strings(
            [
                name,
                f"{group_name}收费站" if group_name else "",
                f"{group_name}收费主站" if group_name else "",
                f"{group_name}收费副站" if group_name else "",
                f"{group_name}主站" if group_name else "",
                f"{group_name}副站" if group_name else "",
                group_name,
            ]
        )
        search_terms = _build_search_terms(
            aliases,
            road_code,
            road_name_core,
            road_name_raw,
            station_kind,
        )
        group_key = f"{group_name}|{road_code or road_name_core}"
        return cls(
            record_id=record_id or str(mapping.get("record_id") or mapping.get("facility_id") or len(group_name)),  # noqa: E501
            facility_id=str(mapping.get("facility_id") or mapping.get("id") or "").strip(),
            canonical_name=name,
            group_name=group_name,
            road_id=str(mapping.get("road_id") or "").strip(),
            road_code=road_code,
            road_name_raw=road_name_raw,
            road_name_core=road_name_core,
            station_kind=station_kind,
            aliases=aliases,
            preferred_query_terms=preferred_query_terms,
            search_terms=search_terms,
            group_key=group_key,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "record_id": self.record_id,
            "facility_id": self.facility_id,
            "canonical_name": self.canonical_name,
            "group_name": self.group_name,
            "road_id": self.road_id,
            "road_code": self.road_code,
            "road_name_raw": self.road_name_raw,
            "road_name_core": self.road_name_core,
            "station_kind": self.station_kind,
            "aliases": list(self.aliases),
            "preferred_query_terms": list(self.preferred_query_terms),
            "search_terms": list(self.search_terms),
            "group_key": self.group_key,
        }


@dataclass(frozen=True, slots=True)
class MatchResult:
    """Single ranked match result."""

    record_type: RecordType
    score: int
    specificity: int
    reasons: tuple[str, ...]
    query_term: str
    record: ServiceAreaRecord | TollStationRecord

    def to_dict(self) -> dict[str, object]:
        return {
            "record_type": self.record_type,
            "score": self.score,
            "specificity": self.specificity,
            "reasons": list(self.reasons),
            "query_term": self.query_term,
            "record": self.record.to_dict(),
        }


def _build_term_index(records: list[ServiceAreaRecord | TollStationRecord]) -> dict[str, set[int]]:
    """Build inverted term index (delegated to facility.index)."""
    from app.agent.facility.index import build_term_index

    return build_term_index(records)


def _collect_candidate_ids(query_norm: str, pool: _RecordPool) -> set[int]:
    """Collect candidate IDs (delegated to facility.index)."""
    from app.agent.facility.index import collect_candidate_ids

    return collect_candidate_ids(query_norm, pool)


def _score_keyword_hits(query_norm: str, terms: tuple[str, ...], *, base_score: int) -> tuple[int, tuple[str, ...]]:  # noqa: E501
    """Score keyword hits (delegated to facility.matcher)."""
    from app.agent.facility.matcher import score_keyword_hits

    return score_keyword_hits(query_norm, terms, base_score=base_score)


def _strip_toll_suffix(value: str) -> str:
    text = _strip_parentheses(value).strip()
    for suffix in ("收费主站", "收费副站", "收费站", "收费口", "主站", "副站"):
        if text.endswith(suffix):
            return text[: -len(suffix)].strip()
    return text


def _infer_station_kind(value: str) -> str:
    text = str(value or "").strip()
    if "收费主站" in text:
        return "收费主站"
    if "收费副站" in text:
        return "收费副站"
    if "收费口" in text:
        return "收费口"
    if "收费站" in text:
        return "收费站"
    if "入口" in text:
        return "入口"
    if "出口" in text:
        return "出口"
    return "收费站"


class FacilityCatalog:
    """Separate searchable catalogs for service areas and toll stations."""

    def __init__(
        self,
        *,
        service_areas: list[ServiceAreaRecord] | None = None,
        toll_stations: list[TollStationRecord] | None = None,
    ) -> None:
        self._service_areas = tuple(service_areas or [])
        self._toll_stations = tuple(toll_stations or [])
        self._service_pool = _RecordPool(
            records=self._service_areas,
            term_index=_build_term_index(list(self._service_areas)),
        )
        self._toll_pool = _RecordPool(
            records=self._toll_stations,
            term_index=_build_term_index(list(self._toll_stations)),
        )

    @classmethod
    def empty(cls) -> FacilityCatalog:
        return cls()

    @classmethod
    def from_raw_rows(
        cls,
        *,
        service_rows: list[dict[str, object]] | None = None,
        toll_rows: list[dict[str, object]] | None = None,
    ) -> FacilityCatalog:
        service_areas = [
            ServiceAreaRecord.from_mapping(row, record_id=str(index + 1))
            for index, row in enumerate(service_rows or [])
        ]
        toll_stations = [
            TollStationRecord.from_mapping(row, record_id=str(index + 1))
            for index, row in enumerate(toll_rows or [])
        ]
        return cls(service_areas=service_areas, toll_stations=toll_stations)

    @classmethod
    def from_json_payload(cls, payload: dict[str, object]) -> FacilityCatalog:
        service_areas_payload = payload.get("service_areas", [])
        toll_stations_payload = payload.get("toll_stations", [])
        service_areas = [
            ServiceAreaRecord.from_mapping(item, record_id=str(index + 1))
            for index, item in enumerate(service_areas_payload)
            if isinstance(item, dict)
        ]
        toll_stations = [
            TollStationRecord.from_mapping(item, record_id=str(index + 1))
            for index, item in enumerate(toll_stations_payload)
            if isinstance(item, dict)
        ]
        return cls(service_areas=service_areas, toll_stations=toll_stations)

    @classmethod
    def load_default(cls) -> FacilityCatalog:
        if not DEFAULT_CATALOG_PATH.exists():
            return cls.empty()
        payload = json.loads(DEFAULT_CATALOG_PATH.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return cls.empty()
        return cls.from_json_payload(payload)

    def to_json_payload(self) -> dict[str, object]:
        return {
            "service_areas": [record.to_dict() for record in self._service_areas],
            "toll_stations": [record.to_dict() for record in self._toll_stations],
        }

    def save_json(self, path: Path | str = DEFAULT_CATALOG_PATH) -> Path:
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(self.to_json_payload(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return output_path

    def match_service_area(self, query: str, *, limit: int = 5) -> list[MatchResult]:
        return self._match_records(
            query=query,
            pool=self._service_pool,
            record_type="service_area",
            limit=limit,
        )

    def match_toll_station(self, query: str, *, limit: int = 5) -> list[MatchResult]:
        return self._match_records(
            query=query,
            pool=self._toll_pool,
            record_type="toll_station",
            limit=limit,
        )

    def best_service_keyword(self, query: str, *, source: str | None = None) -> str | None:
        started_at = time.perf_counter()
        query_norm = _normalize_text(query)
        matches = self.match_service_area(query, limit=5)
        if not matches:
            self._log_lookup(
                lookup_type="service",
                source=source,
                query=query,
                matches=[],
                started_at=started_at,
            )
            return None

        top_match = matches[0]
        accepted = self._is_strong_service_match(query_norm, top_match)
        self._log_lookup(
            lookup_type="service",
            source=source,
            query=query,
            matches=matches,
            started_at=started_at,
            accepted=accepted,
        )
        if not accepted:
            return None

        record = top_match.record
        if isinstance(record, ServiceAreaRecord):
            return record.group_name or record.canonical_name
        return None

    def best_toll_station(self, query: str, *, source: str | None = None) -> TollStationRecord | None:  # noqa: E501
        started_at = time.perf_counter()
        query_norm = _normalize_text(query)
        if _is_generic_toll_query(query_norm):
            self._log_lookup(
                lookup_type="toll",
                source=source,
                query=query,
                matches=[],
                started_at=started_at,
                accepted=False,
            )
            return None
        matches = self.match_toll_station(query, limit=3)
        if not matches:
            self._log_lookup(
                lookup_type="toll",
                source=source,
                query=query,
                matches=[],
                started_at=started_at,
            )
            return None
        record = matches[0].record
        self._log_lookup(
            lookup_type="toll",
            source=source,
            query=query,
            matches=matches,
            started_at=started_at,
        )
        return record if isinstance(record, TollStationRecord) else None

    def resolve_service_query_terms(self, query: str, *, limit: int = 3) -> list[str]:
        query_norm = _normalize_text(query)
        matches = self.match_service_area(query, limit=limit)
        strong_matches = [match for match in matches if self._is_strong_service_match(query_norm, match)]  # noqa: E501
        if not strong_matches:
            return []
        preferred_terms: list[str] = []
        for match in strong_matches:
            record = match.record
            if isinstance(record, ServiceAreaRecord):
                preferred_terms.extend(record.preferred_query_terms)
        return list(_unique_strings(preferred_terms))

    @staticmethod
    def _log_lookup(
        *,
        lookup_type: str,
        source: str | None,
        query: str,
        matches: list[MatchResult],
        started_at: float,
        accepted: bool | None = None,
    ) -> None:
        """Log facility lookup (delegated to facility.matcher)."""
        from app.agent.facility.matcher import log_facility_lookup

        log_facility_lookup(
            lookup_type=lookup_type,
            source=source,
            query=query,
            matches=matches,
            started_at=started_at,
            accepted=accepted,
        )

    @staticmethod
    def _is_strong_service_match(query_norm: str, match: MatchResult) -> bool:
        """Check strong service match (delegated to facility.matcher)."""
        from app.agent.facility.matcher import is_strong_service_match

        return is_strong_service_match(query_norm, match)

    def _match_records(
        self,
        *,
        query: str,
        pool: _RecordPool,
        record_type: RecordType,
        limit: int,
    ) -> list[MatchResult]:
        """Match facility records (delegated to facility.matcher)."""
        from app.agent.facility.matcher import match_records

        return match_records(
            query=query,
            pool=pool,
            record_type=record_type,
            limit=limit,
        )

    def _score_record(
        self,
        record: ServiceAreaRecord | TollStationRecord,
        query_norm: str,
        *,
        record_type: RecordType,
    ) -> tuple[int, int, tuple[str, ...]]:
        """Score a record (delegated to facility.matcher)."""
        from app.agent.facility.matcher import score_record

        return score_record(record, query_norm, record_type=record_type)


def _is_generic_toll_query(query_norm: str) -> bool:
    if not query_norm:
        return True

    stripped = query_norm
    for token in _GENERIC_TOLL_TOKENS:
        stripped = stripped.replace(_normalize_text(token), "")

    stripped = stripped.strip()
    if not stripped:
        return True

    stripped = re.sub(r"[gs]\d{1,4}", "", stripped, flags=re.IGNORECASE).strip()
    if not stripped:
        return True

    if any(token in query_norm for token in ("那个", "这个", "该", "哪", "几", "些")):
        if any(status_token in query_norm for status_token in _TOLL_QUERY_STATUS_TOKENS):
            return True

    if stripped in _TOLL_QUERY_STATUS_TOKENS:
        return True

    if len(stripped) < 2:
        return True

    return False


def _reason_specificity(reason: str) -> int:
    """Extract specificity from reason (delegated to facility.matcher)."""
    from app.agent.facility.matcher import reason_specificity

    return reason_specificity(reason)


@lru_cache(maxsize=1)
def load_default_facility_catalog() -> FacilityCatalog:
    """Load the generated catalog if it exists."""

    return FacilityCatalog.load_default()
