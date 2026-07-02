"""设施匹配基准测试。

度量 facility_catalog 核心匹配路径的性能，
便于在匹配算法调整时检测性能回归。
"""

from __future__ import annotations

from app.agent.facility.index import _RecordPool, build_term_index
from app.agent.facility.matcher import match_records, score_record
from app.agent.facility_catalog import (
    ServiceAreaRecord,
    TollStationRecord,
    _normalize_text,
)
from benchmarks.conftest import BenchmarkTimer


def _make_service_area(name: str, group: str, terms: list[str]) -> ServiceAreaRecord:
    """构造测试用服务区记录。"""

    return ServiceAreaRecord(
        record_id=f"sa_{name}",
        canonical_name=name,
        group_name=group,
        group_key=group,
        road_id="G15",
        road_code="",
        road_name_core="",
        road_name_raw="",
        geographical_zone="",
        direction_type="",
        direction="",
        direction_name="",
        direction_aliasname="",
        start_site="",
        end_site="",
        aliases=(),
        preferred_query_terms=(),
        search_terms=tuple(terms),
    )


def _make_toll_station(name: str, group: str, terms: list[str]) -> TollStationRecord:
    """构造测试用收费站记录。"""

    return TollStationRecord(
        record_id=f"ts_{name}",
        facility_id=f"f_{name}",
        canonical_name=name,
        group_name=group,
        group_key=group,
        road_id="G15",
        road_code="",
        road_name_core="",
        road_name_raw="",
        station_kind="",
        aliases=(),
        preferred_query_terms=(),
        search_terms=tuple(terms),
    )


class TestFacilityMatchBench:
    """设施匹配性能基准。"""

    def test_match_records_1000_records(
        self, benchmark_timer: BenchmarkTimer
    ) -> None:
        """1000 条服务区记录的匹配性能。"""

        records = [
            _make_service_area(
                name=f"服务区{i}",
                group=f"G{i % 10}",
                terms=[f"term{j}" for j in range(i % 5 + 1)],
            )
            for i in range(1000)
        ]
        term_index = build_term_index(records)
        pool = _RecordPool(records=tuple(records), term_index=term_index)

        def _run() -> None:
            match_records(
                query="服务区500",
                pool=pool,
                record_type="service_area",
                limit=10,
            )

        result = benchmark_timer.measure(_run)
        # 基准断言：1000 条记录匹配应在 50ms 内完成（中位数）
        median_ms = result["median"] * 1000
        assert median_ms < 50, (
            f"设施匹配性能回归：1000 条记录中位数耗时 {median_ms:.2f}ms，"
            f"超出 50ms 阈值。"
        )

    def test_score_record_hot_path(
        self, benchmark_timer: BenchmarkTimer
    ) -> None:
        """单条记录评分的性能（最热路径）。"""

        record = _make_service_area(
            name="杭州湾跨海大桥北岸服务区",
            group="G15",
            terms=["杭州湾", "北岸", "服务区", "跨海大桥"],
        )
        query_norm = _normalize_text("杭州湾北岸")

        def _run() -> None:
            score_record(record, query_norm, record_type="service_area")

        result = benchmark_timer.measure(_run)
        # 单条记录评分应在 0.5ms 内完成
        median_us = result["median"] * 1_000_000
        assert median_us < 500, (
            f"记录评分性能回归：中位数耗时 {median_us:.1f}μs，"
            f"超出 500μs 阈值。"
        )

    def test_build_term_index_1000_records(
        self, benchmark_timer: BenchmarkTimer
    ) -> None:
        """1000 条记录的索引构建性能。"""

        records = [
            _make_toll_station(
                name=f"收费站{i}",
                group=f"G{i % 10}",
                terms=[f"term{j}" for j in range(i % 8 + 1)],
            )
            for i in range(1000)
        ]

        def _run() -> None:
            build_term_index(records)

        result = benchmark_timer.measure(_run)
        median_ms = result["median"] * 1000
        assert median_ms < 20, (
            f"索引构建性能回归：1000 条记录中位数耗时 {median_ms:.2f}ms，"
            f"超出 20ms 阈值。"
        )
