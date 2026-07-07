from __future__ import annotations

from app.agent.catalog.facility import (
    FacilityCatalog,
    _is_generic_toll_query,
)
from app.domain.facility import (
    MatchResult,
    ServiceAreaRecord,
    TollStationRecord,
    _build_search_terms,
    _infer_station_kind,
    _normalize_text,
    _road_name_core,
    _strip_toll_suffix,
    _unique_strings,
)


def test_service_area_match_prefers_normalized_group_name() -> None:
    catalog = FacilityCatalog.from_raw_rows(
        service_rows=[
            {
                "name": "嵊州服务区(常台)",
                "geographical_zone": "东区",
                "road_id": "33161",
                "road_gb_code": "G1522",
                "road_name": "G1522常台高速（上三）",
                "direction_type": "02",
                "direction": "下行",
                "direction_name": "绍兴方向",
                "direction_aliasname": "绍向",
                "start_site": "台州",
                "end_site": "绍兴",
            },
            {
                "name": "嵊州服务区(常台)",
                "geographical_zone": "西区",
                "road_id": "33161",
                "road_gb_code": "G1522",
                "road_name": "G1522常台高速（上三）",
                "direction_type": "01",
                "direction": "上行",
                "direction_name": "台州方向",
                "direction_aliasname": "台向",
                "start_site": "绍兴",
                "end_site": "台州",
            },
        ]
    )

    matches = catalog.match_service_area("嵊州服务区怎么样")

    assert matches
    assert matches[0].record.canonical_name == "嵊州服务区(常台)"
    assert matches[0].record.group_name == "嵊州服务区"
    assert catalog.best_service_keyword("嵊州服务区怎么样") == "嵊州服务区"
    assert "嵊州服务区" in catalog.resolve_service_query_terms("嵊州服务区怎么样")


def test_toll_station_match_disambiguates_by_road_code() -> None:
    catalog = FacilityCatalog.from_raw_rows(
        toll_rows=[
            {
                "facility_id": "1031",
                "name": "机场收费站",
                "road_id": "33141",
                "road_name": "G92杭州湾环线高速（杭甬）",
                "road_gb_code": "G92",
            },
            {
                "facility_id": "3463",
                "name": "机场收费站",
                "road_id": "34241",
                "road_name": "G1523甬莞高速（温州段）",
                "road_gb_code": "G1523",
            },
        ]
    )

    matches = catalog.match_toll_station("G1523机场收费站")

    assert matches
    assert matches[0].record.canonical_name == "机场收费站"
    assert matches[0].record.road_code == "G1523"
    assert matches[0].record.road_name_core == "甬莞高速（温州段）"
    assert catalog.best_toll_station("G1523机场收费站").road_code == "G1523"


def test_toll_station_match_respects_station_kind_aliases() -> None:
    catalog = FacilityCatalog.from_raw_rows(
        toll_rows=[
            {
                "facility_id": "1013",
                "name": "嘉善收费主站",
                "road_id": "33102",
                "road_name": "G60沪昆高速（沪杭）",
                "road_gb_code": "G60",
            }
        ]
    )

    matches = catalog.match_toll_station("嘉善主站")

    assert matches
    assert matches[0].record.group_name == "嘉善"
    assert matches[0].record.station_kind == "收费主站"
    assert "嘉善收费站" in matches[0].record.preferred_query_terms


def test_toll_station_match_resolves_road_code_for_canonical_station() -> None:
    catalog = FacilityCatalog.load_default()

    match = catalog.best_toll_station("嘉善收费主站")

    assert match is not None
    assert match.canonical_name == "嘉善收费主站"
    assert match.road_code == "G60"


def test_service_area_match_prefers_more_specific_prefix_name() -> None:
    catalog = FacilityCatalog.load_default()

    assert catalog.best_service_keyword("神仙居服务区状况如何", source="test") == "神仙居服务区"


def test_toll_station_lookup_rejects_generic_station_queries() -> None:
    catalog = FacilityCatalog.load_default()

    assert catalog.best_toll_station("收费站关闭", source="test") is None
    assert catalog.best_toll_station("G25收费站关闭", source="test") is None


# ---------------------------------------------------------------------------
# _normalize_text
# ---------------------------------------------------------------------------


def test_normalize_text_strips_whitespace_and_lowercases() -> None:
    assert _normalize_text("  Hello World  ") == "helloworld"


def test_normalize_text_removes_punctuation_and_delimiters() -> None:
    assert _normalize_text("G60-沪昆高速（沪杭）") == "g60沪昆高速沪杭"


def test_normalize_text_handles_none_and_empty() -> None:
    assert _normalize_text(None) == ""
    assert _normalize_text("") == ""
    assert _normalize_text("   ") == ""


# ---------------------------------------------------------------------------
# _unique_strings
# ---------------------------------------------------------------------------


def test_unique_strings_deduplicates_while_preserving_order() -> None:
    result = _unique_strings(["a", "b", "a", "c", "b"])

    assert result == ("a", "b", "c")


def test_unique_strings_filters_empty_and_whitespace() -> None:
    result = _unique_strings(["", "  ", "valid", ""])

    assert result == ("valid",)


# ---------------------------------------------------------------------------
# _strip_toll_suffix
# ---------------------------------------------------------------------------


def test_strip_toll_suffix_removes_known_suffixes() -> None:
    assert _strip_toll_suffix("嘉善收费主站") == "嘉善"
    assert _strip_toll_suffix("机场收费站") == "机场"
    assert _strip_toll_suffix("某地收费副站") == "某地"
    assert _strip_toll_suffix("某某收费口") == "某某"
    assert _strip_toll_suffix("某某主站") == "某某"
    assert _strip_toll_suffix("某某副站") == "某某"


def test_strip_toll_suffix_preserves_text_without_suffix() -> None:
    assert _strip_toll_suffix("嘉善") == "嘉善"
    assert _strip_toll_suffix("杭州北") == "杭州北"


def test_strip_toll_suffix_also_strips_parentheses() -> None:
    assert _strip_toll_suffix("某某(测试)收费站") == "某某"


# ---------------------------------------------------------------------------
# _infer_station_kind
# ---------------------------------------------------------------------------


def test_infer_station_kind_detects_variants() -> None:
    assert _infer_station_kind("某某收费主站") == "收费主站"
    assert _infer_station_kind("某某收费副站") == "收费副站"
    assert _infer_station_kind("某某收费口") == "收费口"
    assert _infer_station_kind("某某收费站") == "收费站"
    assert _infer_station_kind("某某入口") == "入口"
    assert _infer_station_kind("某某出口") == "出口"


def test_infer_station_kind_defaults_to_toll_station() -> None:
    assert _infer_station_kind("某某") == "收费站"
    assert _infer_station_kind("") == "收费站"


# ---------------------------------------------------------------------------
# _road_name_core
# ---------------------------------------------------------------------------


def test_road_name_core_strips_leading_road_code() -> None:
    assert _road_name_core("G1522常台高速（上三）", road_code="G1522") == "常台高速（上三）"


def test_road_name_core_handles_empty_input() -> None:
    assert _road_name_core(None) == ""
    assert _road_name_core("") == ""


# ---------------------------------------------------------------------------
# _build_search_terms
# ---------------------------------------------------------------------------


def test_build_search_terms_collects_and_normalizes_values() -> None:
    terms = _build_search_terms("Hello", "World", "Hello")

    assert "hello" in terms
    assert "world" in terms


def test_build_search_terms_handles_nested_sequences() -> None:
    terms = _build_search_terms(["A", "B"], "C")

    assert "a" in terms
    assert "b" in terms
    assert "c" in terms


def test_build_search_terms_filters_empty_values() -> None:
    terms = _build_search_terms(None, "", "  ", "valid")

    assert terms == ("valid",)


# ---------------------------------------------------------------------------
# _is_generic_toll_query
# ---------------------------------------------------------------------------


def test_is_generic_toll_query_rejects_pure_status_tokens() -> None:
    assert _is_generic_toll_query(_normalize_text("关闭")) is True
    assert _is_generic_toll_query(_normalize_text("管制")) is True
    assert _is_generic_toll_query(_normalize_text("施工")) is True


def test_is_generic_toll_query_rejects_road_code_only() -> None:
    assert _is_generic_toll_query(_normalize_text("G25")) is True
    assert _is_generic_toll_query(_normalize_text("G1523")) is True


def test_is_generic_toll_query_rejects_ambiguous_reference_with_status() -> None:
    assert _is_generic_toll_query(_normalize_text("那个收费站关闭")) is True
    assert _is_generic_toll_query(_normalize_text("这个收费站拥堵")) is True


def test_is_generic_toll_query_accepts_specific_station_name() -> None:
    assert _is_generic_toll_query(_normalize_text("嘉善收费站")) is False
    assert _is_generic_toll_query(_normalize_text("机场收费站")) is False


# ---------------------------------------------------------------------------
# ServiceAreaRecord.from_mapping
# ---------------------------------------------------------------------------


def test_service_area_record_from_mapping_minimal_fields() -> None:
    record = ServiceAreaRecord.from_mapping({"name": "测试服务区"})

    assert record.canonical_name == "测试服务区"
    assert record.group_name == "测试服务区"
    assert record.road_code == ""
    assert record.road_name_raw == ""


def test_service_area_record_from_mapping_with_all_fields() -> None:
    record = ServiceAreaRecord.from_mapping(
        {
            "name": "嵊州服务区(常台)",
            "geographical_zone": "东区",
            "road_id": "33161",
            "road_gb_code": "G1522",
            "road_name": "G1522常台高速（上三）",
            "direction_type": "02",
            "direction": "下行",
            "direction_name": "绍兴方向",
            "direction_aliasname": "绍向",
            "start_site": "台州",
            "end_site": "绍兴",
        }
    )

    assert record.canonical_name == "嵊州服务区(常台)"
    assert record.group_name == "嵊州服务区"
    assert record.road_code == "G1522"
    assert "嵊州服务区" in record.aliases
    assert "嵊州服务区东区" in record.preferred_query_terms


def test_service_area_record_to_dict_roundtrip_keys() -> None:
    record = ServiceAreaRecord.from_mapping({"name": "测试服务区"})
    result = record.to_dict()

    assert "record_id" in result
    assert "canonical_name" in result
    assert "group_name" in result
    assert result["canonical_name"] == "测试服务区"


# ---------------------------------------------------------------------------
# TollStationRecord.from_mapping
# ---------------------------------------------------------------------------


def test_toll_station_record_from_mapping_minimal_fields() -> None:
    record = TollStationRecord.from_mapping({"name": "机场收费站"})

    assert record.canonical_name == "机场收费站"
    assert record.group_name == "机场"
    assert record.station_kind == "收费站"


def test_toll_station_record_to_dict_roundtrip_keys() -> None:
    record = TollStationRecord.from_mapping({"name": "测试收费站"})
    result = record.to_dict()

    assert "record_id" in result
    assert "facility_id" in result
    assert "station_kind" in result
    assert result["station_kind"] == "收费站"


# ---------------------------------------------------------------------------
# FacilityCatalog lifecycle
# ---------------------------------------------------------------------------


def test_empty_catalog_returns_no_matches() -> None:
    catalog = FacilityCatalog.empty()

    assert catalog.match_service_area("anything") == []
    assert catalog.match_toll_station("anything") == []
    assert catalog.best_service_keyword("anything") is None
    assert catalog.best_toll_station("anything") is None


def test_from_raw_rows_with_empty_inputs_creates_empty_catalog() -> None:
    catalog = FacilityCatalog.from_raw_rows()

    assert catalog.match_service_area("test") == []
    assert catalog.match_toll_station("test") == []


def test_from_raw_rows_with_none_inputs_creates_empty_catalog() -> None:
    catalog = FacilityCatalog.from_raw_rows(service_rows=None, toll_rows=None)

    assert catalog.match_service_area("test") == []


# ---------------------------------------------------------------------------
# MatchResult
# ---------------------------------------------------------------------------


def test_match_result_to_dict_includes_all_fields() -> None:
    record = ServiceAreaRecord.from_mapping({"name": "测试服务区"})
    result = MatchResult(
        record_type="service_area",
        score=950,
        specificity=5,
        reasons=("exact:测试服务区",),
        query_term="测试服务区",
        record=record,
    )
    d = result.to_dict()

    assert d["record_type"] == "service_area"
    assert d["score"] == 950
    assert d["specificity"] == 5
    assert d["reasons"] == ["exact:测试服务区"]
    assert d["query_term"] == "测试服务区"
    assert isinstance(d["record"], dict)
