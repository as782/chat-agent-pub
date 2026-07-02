"""设施记录池与倒排索引构建。

从 FacilityCatalog 中提取的术语索引构建、候选集收集和内部 _RecordPool 容器。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.agent.catalog.facility import ServiceAreaRecord, TollStationRecord


@dataclass(slots=True)
class _RecordPool:
    """已索引设施记录的内部容器。"""

    records: tuple[ServiceAreaRecord | TollStationRecord, ...]
    term_index: dict[str, set[int]]


def build_term_index(
    records: list[ServiceAreaRecord | TollStationRecord],
) -> dict[str, set[int]]:
    """构建倒排术语索引，将搜索词映射到记录位置。

    Args:
        records: 设施记录列表，每条记录包含 search_terms 字段。

    Returns:
        术语到记录位置集合的映射字典。
    """

    term_index: dict[str, set[int]] = {}
    for idx, record in enumerate(records):
        for term in record.search_terms:
            term_index.setdefault(term, set()).add(idx)
    return term_index


def collect_candidate_ids(query_norm: str, pool: _RecordPool) -> set[int]:
    """收集搜索词与查询有交集的候选记录 ID 集合。

    遍历倒排索引，找出所有 term 与查询存在包含关系的记录位置。
    若无命中，回退到全量记录 ID。

    Args:
        query_norm: 归一化后的查询字符串。
        pool: 已索引的记录池。

    Returns:
        候选记录位置 ID 集合。
    """

    candidate_ids: set[int] = set()
    if not query_norm:
        return candidate_ids
    for term, ids in pool.term_index.items():
        if term in query_norm or query_norm in term:
            candidate_ids.update(ids)
    return candidate_ids or set(range(len(pool.records)))
