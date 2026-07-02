"""设施匹配与评分逻辑。

从 FacilityCatalog 中提取的关键词打分、记录排序、强匹配校验和收费站查询检测。
"""

from __future__ import annotations

import time

from app.agent.facility.index import _RecordPool, collect_candidate_ids
from app.agent.catalog.facility import (
    MatchResult,
    RecordType,
    ServiceAreaRecord,
    TollStationRecord,
    _normalize_text,
    _unique_strings,
)
from app.core.logger import get_logger

LOGGER = get_logger(__name__)


def score_keyword_hits(
    query_norm: str,
    terms: tuple[str, ...],
    *,
    base_score: int,
) -> tuple[int, tuple[str, ...]]:
    """评估查询与一组关键词的匹配程度。

    按精确匹配 > 包含匹配 > 被包含匹配三级递减打分。

    Args:
        query_norm: 归一化后的查询字符串。
        terms: 待匹配的关键词元组。
        base_score: 精确匹配的基础分值。

    Returns:
        (评分, 匹配原因元组) 的二元组。
    """

    score = 0
    reasons: list[str] = []
    for term in terms:
        if not term:
            continue
        if query_norm == term:
            score = max(score, base_score)
            reasons.append(f"exact:{term}")
            continue
        if term in query_norm:
            score = max(score, base_score - 150)
            reasons.append(f"contains:{term}")
            continue
        if query_norm in term:
            score = max(score, base_score - 250)
            reasons.append(f"within:{term}")
    return score, tuple(_unique_strings(reasons))


def reason_specificity(reason: str) -> int:
    """从匹配原因字符串中提取术语长度的特异性。

    用于在相同评分时按术语长度排序，长术语匹配优先。
    """

    _, _, value = reason.partition(":")
    return len(value.strip())


def is_strong_service_match(query_norm: str, match: MatchResult) -> bool:
    """判断服务区匹配结果是否足够强，可以被接受。

    检查规范名、组名、路线编码、核心路线名、推荐查询词中，
    是否存在与查询存在包含关系的匹配。

    Args:
        query_norm: 归一化后的查询字符串。
        match: 候选匹配结果。

    Returns:
        匹配是否足够强。
    """

    record = match.record
    if not isinstance(record, ServiceAreaRecord):
        return False

    candidate_terms = [
        record.canonical_name,
        record.group_name,
        record.road_code,
        record.road_name_core,
        record.road_name_raw,
        *record.preferred_query_terms,
    ]
    for term in candidate_terms:
        normalized_term = _normalize_text(term)
        if not normalized_term:
            continue
        if normalized_term in query_norm or query_norm in normalized_term:
            return True
    return False


def score_record(
    record: ServiceAreaRecord | TollStationRecord,
    query_norm: str,
    *,
    record_type: RecordType,
) -> tuple[int, int, tuple[str, ...]]:
    """对单条设施记录按归一化查询进行综合打分。

    涵盖规范名、组名、别名、搜索词、路线编码、路线名、站点属性等维度，
    按不同权重累加评分并跟踪匹配特异性。

    Args:
        record: 待评分的设施记录。
        query_norm: 归一化后的查询字符串。
        record_type: 记录类型（服务区或收费站），影响字段匹配策略。

    Returns:
        (评分, 特异性, 匹配原因元组) 的三元组。
    """

    score = 0
    specificity = 0
    reasons: list[str] = []

    def add(points: int, reason: str, *, term_length: int | None = None) -> None:
        nonlocal score, specificity
        score += points
        reasons.append(reason)
        if term_length is not None:
            specificity = max(specificity, term_length)

    if query_norm == _normalize_text(record.canonical_name):
        add(
            1000,
            f"exact_name:{record.canonical_name}",
            term_length=len(_normalize_text(record.canonical_name)),
        )
    if query_norm == _normalize_text(record.group_name):
        add(
            980,
            f"exact_group:{record.group_name}",
            term_length=len(_normalize_text(record.group_name)),
        )

    alias_score, alias_reasons = score_keyword_hits(
        query_norm,
        tuple(_normalize_text(alias) for alias in record.aliases),
        base_score=950,
    )
    if alias_score:
        score = max(score, alias_score)
        reasons.extend(alias_reasons)
        alias_specificity = max((reason_specificity(reason) for reason in alias_reasons), default=0)
        specificity = max(specificity, alias_specificity)

    for term in record.search_terms:
        if not term:
            continue
        if term in query_norm:
            add(850, f"contains_term:{term}", term_length=len(term))
        elif query_norm in term:
            add(700, f"within_term:{term}", term_length=len(term))

    if record.road_code:
        road_code_norm = _normalize_text(record.road_code)
        if road_code_norm and road_code_norm in query_norm:
            add(400, f"road_code:{record.road_code}", term_length=len(road_code_norm))
    if record.road_name_core:
        road_name_core_norm = _normalize_text(record.road_name_core)
        if road_name_core_norm and road_name_core_norm in query_norm:
            add(
                300,
                f"road_name_core:{record.road_name_core}",
                term_length=len(road_name_core_norm),
            )
    if getattr(record, "road_name_raw", ""):
        road_name_raw_norm = _normalize_text(record.road_name_raw)
        if road_name_raw_norm and road_name_raw_norm in query_norm:
            add(250, f"road_name_raw:{record.road_name_raw}", term_length=len(road_name_raw_norm))

    if record_type == "service_area" and isinstance(record, ServiceAreaRecord):
        for field_name, value in (
            ("zone", record.geographical_zone),
            ("direction_type", record.direction_type),
            ("direction", record.direction),
            ("direction_name", record.direction_name),
            ("direction_aliasname", record.direction_aliasname),
            ("start_site", record.start_site),
            ("end_site", record.end_site),
        ):
            normalized_value = _normalize_text(value)
            if normalized_value and normalized_value in query_norm:
                add(200, f"{field_name}:{value}", term_length=len(normalized_value))
    if record_type == "toll_station" and isinstance(record, TollStationRecord):
        normalized_kind = _normalize_text(record.station_kind)
        if normalized_kind and normalized_kind in query_norm:
            add(150, f"station_kind:{record.station_kind}", term_length=len(normalized_kind))

    if score == 0:
        fallback_terms = tuple(_normalize_text(term) for term in record.search_terms[:5])
        for term in fallback_terms:
            if term and any(token in query_norm for token in term.split() if token):
                add(100, f"fallback:{term}", term_length=len(term))

    return score, specificity, tuple(_unique_strings(reasons))


def match_records(
    *,
    query: str,
    pool: _RecordPool,
    record_type: RecordType,
    limit: int,
) -> list[MatchResult]:
    """按查询匹配并排序设施记录。

    先收集候选记录，再逐条打分，最后按评分、特异性、名称长度等多级排序，
    返回 top-N 结果。

    Args:
        query: 原始查询字符串。
        pool: 已索引的记录池。
        record_type: 记录类型，影响评分策略。
        limit: 返回结果的最大条数。

    Returns:
        排序后的匹配结果列表，最多 limit 条。
    """

    normalized_query = _normalize_text(query)
    if not normalized_query or not pool.records:
        return []

    candidate_ids = collect_candidate_ids(normalized_query, pool)
    ranked: list[MatchResult] = []
    for idx in candidate_ids:
        record = pool.records[idx]
        sc, sp, rsn = score_record(record, normalized_query, record_type=record_type)
        if sc <= 0:
            continue
        query_term = (
            record.preferred_query_terms[0]
            if record.preferred_query_terms
            else record.group_name
        )
        ranked.append(
            MatchResult(
                record_type=record_type,
                score=sc,
                specificity=sp,
                reasons=rsn,
                query_term=query_term,
                record=record,
            )
        )

    ranked.sort(
        key=lambda item: (
            -item.score,
            -item.specificity,
            len(item.record.group_name),
            item.record.group_name,
            item.record.group_key,
        )
    )
    return ranked[:limit]


def log_facility_lookup(
    *,
    lookup_type: str,
    source: str | None,
    query: str,
    matches: list[MatchResult],
    started_at: float,
    accepted: bool | None = None,
) -> None:
    """记录设施目录查询日志，包含耗时和匹配详情。

    Args:
        lookup_type: 查询类型标识（如 service_area、toll_station）。
        source: 查询来源上下文（可为 None）。
        query: 原始查询字符串。
        matches: 匹配结果列表。
        started_at: 查询开始时间戳（perf_counter）。
        accepted: 匹配是否被业务方接受（可为 None 表示不适用）。
    """

    duration_ms = (time.perf_counter() - started_at) * 1000
    source_text = f" source={source}" if source else ""
    accepted_text = "" if accepted is None else f" accepted={str(accepted).lower()}"
    if not matches:
        LOGGER.info(
            "Facility catalog %s lookup%s: query=%s matched=None%s duration_ms=%.2f",
            lookup_type,
            source_text,
            query,
            accepted_text,
            duration_ms,
        )
        return

    top_match = matches[0]
    record = top_match.record
    if isinstance(record, TollStationRecord):
        record_name = record.canonical_name
        road_code = record.road_code or "-"
        road_name = record.road_name_core or "-"
        detail = f"record={record_name} road_code={road_code} road_name={road_name}"
    elif isinstance(record, ServiceAreaRecord):
        record_name = record.canonical_name
        road_code = record.road_code or "-"
        road_name = record.road_name_core or "-"
        detail = f"record={record_name} road_code={road_code} road_name={road_name}"
    else:
        detail = "record=unknown"
    LOGGER.info(
        "Facility catalog %s lookup%s: query=%s matched=%s score=%s %s%s duration_ms=%.2f",
        lookup_type,
        source_text,
        query,
        top_match.query_term,
        top_match.score,
        detail,
        accepted_text,
        duration_ms,
    )
