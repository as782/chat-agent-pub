"""设施目录与快速检索 —— 服务区与收费站的索引、匹配、查询。

数据模型与文本工具已下沉至 `app.domain.facility` 作为规范定义源，
本模块仅保留目录服务（FacilityCatalog）和收费站上下文相关的查询逻辑。
"""

from __future__ import annotations

import json
import re
import time
from functools import lru_cache
from pathlib import Path

from app.agent.facility.index import _RecordPool  # noqa: F401 - re-exported for internal use
from app.core.logger import get_logger
from app.domain.facility import (
    MatchResult,
    ServiceAreaRecord,
    TollStationRecord,
    _normalize_text,
    _unique_strings,
)

LOGGER = get_logger(__name__)

DEFAULT_CATALOG_PATH = Path(__file__).parent.parent / "data" / "facility_catalog.json"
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


def _build_term_index(records: list[ServiceAreaRecord | TollStationRecord]) -> dict[str, set[int]]:
    """Build inverted term index (delegated to facility.index)."""
    from app.agent.facility.index import build_term_index

    return build_term_index(records)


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
        from app.agent.facility.matcher import match_records

        return match_records(
            query=query,
            pool=self._service_pool,
            record_type="service_area",
            limit=limit,
        )

    def match_toll_station(self, query: str, *, limit: int = 5) -> list[MatchResult]:
        from app.agent.facility.matcher import match_records

        return match_records(
            query=query,
            pool=self._toll_pool,
            record_type="toll_station",
            limit=limit,
        )

    def best_service_keyword(self, query: str, *, source: str | None = None) -> str | None:
        from app.agent.facility.matcher import is_strong_service_match, log_facility_lookup

        started_at = time.perf_counter()
        query_norm = _normalize_text(query)
        matches = self.match_service_area(query, limit=5)
        if not matches:
            log_facility_lookup(
                lookup_type="service",
                source=source,
                query=query,
                matches=[],
                started_at=started_at,
            )
            return None

        top_match = matches[0]
        accepted = is_strong_service_match(query_norm, top_match)
        log_facility_lookup(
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

    def best_toll_station(
        self, query: str, *, source: str | None = None
    ) -> TollStationRecord | None:  # noqa: E501
        from app.agent.facility.matcher import log_facility_lookup

        started_at = time.perf_counter()
        query_norm = _normalize_text(query)
        if _is_generic_toll_query(query_norm):
            log_facility_lookup(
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
            log_facility_lookup(
                lookup_type="toll",
                source=source,
                query=query,
                matches=[],
                started_at=started_at,
            )
            return None
        record = matches[0].record
        log_facility_lookup(
            lookup_type="toll",
            source=source,
            query=query,
            matches=matches,
            started_at=started_at,
        )
        return record if isinstance(record, TollStationRecord) else None

    def resolve_service_query_terms(self, query: str, *, limit: int = 3) -> list[str]:
        from app.agent.facility.matcher import is_strong_service_match

        query_norm = _normalize_text(query)
        matches = self.match_service_area(query, limit=limit)
        strong_matches = [match for match in matches if is_strong_service_match(query_norm, match)]  # noqa: E501
        if not strong_matches:
            return []
        preferred_terms: list[str] = []
        for match in strong_matches:
            record = match.record
            if isinstance(record, ServiceAreaRecord):
                preferred_terms.extend(record.preferred_query_terms)
        return list(_unique_strings(preferred_terms))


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


@lru_cache(maxsize=1)
def load_default_facility_catalog() -> FacilityCatalog:
    """Load the generated catalog if it exists."""

    return FacilityCatalog.load_default()
