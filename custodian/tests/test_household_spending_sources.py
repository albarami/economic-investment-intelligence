"""Household survey declarations; every measure and group in fixtures is invented."""

import hashlib
import json
from dataclasses import replace

import pytest
import yaml
from custodian.tests.test_production_adapters import context
from custodian.tests.test_s2_t19_registry import _transport

from eii_custodian.publicdata.assembly_reports import gather_audit
from eii_custodian.publicdata.assembly_sources import SOURCE_COMPONENTS
from eii_custodian.publicdata.fetch.build import fetch_entry
from eii_custodian.publicdata.fetch.checks import schema_failure
from eii_custodian.publicdata.fetch.registry import (
    RegistryError,
    load_registry,
    registry_path,
)
from eii_custodian.publicdata.frame.build import FrameResult
from eii_custodian.publicdata.review.cache_fixture import write_cached
from eii_custodian.publicdata.singles.families import (
    FamilyError,
    decode_family_archive,
    parse_family_rows,
    row_key,
)

PREFIX = "average-monthly-household-expenditure-and-consumption-by-groups-of-goods-and-services-and-"
KEYS = tuple(
    "survey_ext/" + PREFIX + tail
    for tail in ("household-size", "consumption-quintiles")
)


@pytest.fixture(scope="module")
def entries():
    return {entry.key: entry for entry in load_registry()}


@pytest.fixture(params=KEYS)
def entry(entries, request):
    return entries.get(request.param)


def invented_rows(entry):
    dimension, arabic = (
        ("household_size", "hjm_l_sr")
        if entry.key == KEYS[0]
        else ("consumption_quintile", "khms_lsthlk")
    )
    return [
        {
            "year": "2091",
            "groups_of_goods_and_services": group,
            "mjmw_t_lsl_wlkhdmt": "SYN سلعة",
            dimension: label,
            arabic: "SYN مجموعة",
            "value": value,
        }
        for group, label, value in (
            ("SYN Goods & Services", "SYN A", None),
            ("SYN Goods and Services", "SYN B", 0),
            ("SYN Other", "SYN D", 7),
        )
    ]


def cells(entry, rows):
    return parse_family_rows(
        entry, rows, retrieved_utc="2091-01-01T00:00:00Z", sha256="a" * 64
    )


def test_household_source_is_declared(entry):
    assert entry is not None
    dimension, arabic, count = (
        ("household_size", "hjm_l_sr", 140)
        if entry.key == KEYS[0]
        else ("consumption_quintile", "khms_lsthlk", 137)
    )
    assert entry.source_id == "survey_ext"
    assert entry.kind == "portal_dataset"
    assert entry.release_tables == ("pub_survey_ext",)
    assert entry.slug == entry.key.split("/", 1)[1]
    assert entry.url == (
        "https://www.data.gov.qa/api/explore/v2.1/catalog/datasets/"
        + entry.slug
        + "/exports/json"
    )
    assert entry.row_count_min == entry.row_count_max == count
    assert entry.columns == (
        ("year", "string"),
        ("groups_of_goods_and_services", "string"),
        ("mjmw_t_lsl_wlkhdmt", "string"),
        (dimension, "string"),
        (arabic, "string"),
        ("value", "number"),
    )
    assert entry.period_first == entry.period_last == "2024"
    assert entry.period_field == "sit=row;form=year_text;field=year"


def test_first_three_rows_have_eighteen_cells_and_lineage(entry):
    assert entry is not None
    rows = invented_rows(entry)
    assert {name for name, _ in entry.columns} == set(rows[0])
    assert schema_failure(entry, rows, entry.url) is None
    result = cells(entry, rows)
    assert len(result) == 18
    assert {c.field_name for c in result} == {name for name, _ in entry.columns}
    assert len({row_key(c) for c in result}) == 18
    for cell in result:
        assert cell.source_key == entry.key
        assert cell.publisher == "National Planning Council"
        assert cell.licence_id == "CC-BY-4.0"
        assert cell.licence_basis == "dataset"
        assert cell.retrieved_utc == "2091-01-01T00:00:00Z"
        assert cell.sha256 == "a" * 64


def test_credit_is_whole(entry, entries):
    assert entry is not None
    sister = entries[
        "survey_ext/hotels-and-restaurants-statistics-production-value-by-type-of-revenue-and-main-economic-activity"
    ]
    assert entry.publisher == "National Planning Council"
    assert entry.licence_id == "CC-BY-4.0"
    assert entry.licence_url == "https://creativecommons.org/licenses/by/4.0/"
    assert entry.landing_url == (
        "https://www.data.gov.qa/explore/dataset/" + entry.slug + "/"
    )
    assert entry.terms_words == sister.terms_words
    assert entry.terms_url == sister.terms_url
    assert entry.terms_read_on == sister.terms_read_on == "2026-11-15"


def test_notes_keep_unit_and_geography_limits(entry):
    assert entry is not None
    assert "Qatar" in entry.basis_note
    assert "2024" in entry.basis_note
    assert "No area apportionment or joins" in entry.basis_note
    assert "Labels remain as published" in entry.basis_note
    if entry.key == KEYS[0]:
        assert "Publisher unit: Qatari riyals" in entry.basis_note
        assert "Tobacco, Cigarettes & Alcoholic Beverages" in entry.basis_note
    else:
        assert "Publisher description names no unit" in entry.basis_note
        assert "No figure with a unit before lead clearance" in entry.basis_note
        assert "Publisher unit: Qatari riyals" not in entry.basis_note
        assert "137 of 140" in entry.basis_note
        assert "First, Second and Third Quintiles" in entry.basis_note
        assert "Tobacco, Cigarettes, and Alcoholic Beverages" in entry.basis_note


def test_null_zero_absent_pairs_and_labels_remain_distinct(entry):
    assert entry is not None
    rows = invented_rows(entry)
    result = cells(entry, rows)
    assert [c.field_value for c in result if c.field_name == "value"] == [
        "null",
        "0",
        "7",
    ]
    assert {c.row_index for c in result} == {0, 1, 2}
    restored = [
        {
            c.field_name: json.loads(c.field_value)
            for c in result
            if c.row_index == index
        }
        for index in range(3)
    ]
    assert restored == rows


@pytest.mark.parametrize("fault", ("missing", "extra", "text"))
def test_bad_fields_are_refused(entry, fault):
    assert entry is not None
    rows = invented_rows(entry)
    if fault == "missing":
        del rows[0]["mjmw_t_lsl_wlkhdmt"]
        failure = schema_failure(entry, rows, entry.url)
        assert failure is not None
        assert (failure.check, failure.expected, failure.observed) == (
            "schema_missing",
            "mjmw_t_lsl_wlkhdmt",
            "missing",
        )
    elif fault == "extra":
        rows[0]["SYN_extra"] = "SYN"
    else:
        rows[0]["value"] = "SYN text"
        failure = schema_failure(entry, rows, entry.url)
        assert failure is not None
        assert failure.check == "schema_retyped"
    reason = "field_kind" if fault == "text" else "unexpected_column"
    with pytest.raises(FamilyError, match=f"^{reason}$"):
        cells(entry, rows)


@pytest.mark.parametrize("delta", (-1, 1))
def test_wrong_count_is_refused_before_storage(entry, tmp_path, delta):
    assert entry is not None
    fixture = replace(entry, period_first="2091", period_last="2091")
    count = entry.row_count_min
    rows = [invented_rows(entry)[index % 3] for index in range(count + delta)]
    failure = fetch_entry(
        fixture,
        _transport(fixture, rows),
        tmp_path,
        lambda: "2091-01-01T00:00:00Z",
        lambda _: None,
    )
    assert failure is not None
    assert (failure.check, failure.expected, failure.observed) == (
        "row_count",
        f"{count}..{count}",
        str(count + delta),
    )
    assert list(tmp_path.rglob("*.meta.json")) == []


def test_duplicate_object_member_is_refused(entry):
    assert entry is not None
    body = (
        json.dumps(invented_rows(entry), ensure_ascii=False)
        .replace('"value": null', '"value": null, "value": 0')
        .encode()
    )
    with pytest.raises(FamilyError, match=r"^duplicate_member$"):
        decode_family_archive(body)


def test_duplicate_registry_key_is_refused(entry, tmp_path):
    assert entry is not None
    raw = yaml.safe_load(registry_path().read_text())
    row = next(row for row in raw["sources"] if row["key"] == entry.key)
    path = tmp_path / "SYN-registry.yaml"
    path.write_text(yaml.safe_dump({"sources": [row, row]}))
    with pytest.raises(RegistryError, match=r"^duplicate key$"):
        load_registry(path)


def test_registry_keys_are_unique():
    rows = yaml.safe_load(registry_path().read_text())["sources"]
    keys = [row["key"] for row in rows]
    assert len(keys) == len(set(keys))


def test_repeated_bytes_keep_cells_and_keys(entry):
    assert entry is not None
    body = json.dumps(invented_rows(entry), ensure_ascii=False).encode()
    first = cells(entry, decode_family_archive(body))
    second = cells(entry, decode_family_archive(body))
    assert first == second
    assert [row_key(c) for c in first] == [row_key(c) for c in second]


def test_assembly_keeps_both_sets_beside_existing_survey(entries, tmp_path):
    assert set(KEYS) <= set(entries)
    sister = entries[
        "survey_ext/hotels-and-restaurants-statistics-production-value-by-type-of-revenue-and-main-economic-activity"
    ]
    selected = (*(entries[key] for key in KEYS), sister)
    build = context(tmp_path, selected)
    expected = []
    for item in selected:
        rows = (
            invented_rows(item)
            if item.key in KEYS
            else [
                {name: "2091" if kind == "string" else 9 for name, kind in item.columns}
            ]
        )
        body = json.dumps(rows, ensure_ascii=False).encode()
        build.selected[item.key] = write_cached(tmp_path, item, body).stem
        expected.extend(
            (item.key, index, field)
            for index in range(len(rows))
            for field, _ in item.columns
        )
    build.frame_result = FrameResult({"grid_cell": []}, [], {}, {})
    build.gis_property_singles()
    actual = build.tables["pub_survey_ext"]
    assert sorted(
        (r["source_key"], r["row_index"], r["field_name"]) for r in actual
    ) == sorted(expected)
    assert build.table_sources["pub_survey_ext"] == {item.key for item in selected}
    for item in selected:
        assert build.source_tables[item.key] == ["pub_survey_ext"]
        assert {r["sha256"] for r in actual if r["source_key"] == item.key} == {
            build.selected[item.key]
        }


def test_completeness_expects_both_and_reports_absent(entries, tmp_path):
    assert set(KEYS) <= set(entries)
    assert set(KEYS) <= SOURCE_COMPONENTS["survey_ext"]
    build = context(tmp_path, tuple(entries.values()))
    record = gather_audit(build)["completeness"]
    for key in KEYS:
        assert {
            "id": key,
            "state": "failed",
            "reason": "source_receipt_missing: missing or invalid receipt",
        } in record
    assert not [r for r in record if r["reason"].startswith("source_completeness:")]


BASE_OTHER_ROWS_SHA256 = (
    "a4fc2004716656b4665906af38c656680ab81da1b6b99af455d49b375e30c9df"
)


def test_other_sources_are_unchanged():
    rows = yaml.safe_load(registry_path().read_text())["sources"]
    other = sorted(
        (row for row in rows if row["key"] not in KEYS), key=lambda row: row["key"]
    )
    digest = hashlib.sha256(
        json.dumps(
            other, sort_keys=True, ensure_ascii=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    assert digest == BASE_OTHER_ROWS_SHA256


APPROVED_ADDITIONS = {
    "survey_ext/average-monthly-household-expenditure-and-consumption-by-groups-of-goods-and-services-and-household-size": "3b6ecfbe29a804138eb14dbea03f2a86fe0224496bd67b1b8679d865033ed116",
    "survey_ext/average-monthly-household-expenditure-and-consumption-by-groups-of-goods-and-services-and-consumption-quintiles": "e0605246725c272ae35d2bdfeed005982c78e5c5afe6ca41c94443abbf72a309",
}


def remove_household_additions(rows):
    """Verify exactly the reviewed new rows, then restore historical inventories."""
    additions = [row for row in rows if row["key"] in KEYS]
    assert len(additions) == len(KEYS), "household additions must exist exactly once"
    assert {row["key"] for row in additions} == set(KEYS)
    for row in additions:
        actual = hashlib.sha256(
            json.dumps(
                row, sort_keys=True, ensure_ascii=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        assert actual == APPROVED_ADDITIONS[row["key"]], (
            "household approved row sha256 differs"
        )
    return [row for row in rows if row["key"] not in KEYS]
