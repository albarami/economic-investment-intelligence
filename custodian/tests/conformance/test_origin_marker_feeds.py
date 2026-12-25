"""Independent levels of invented feeds, checked against the contract inventory."""

import csv
import hashlib
import json
from pathlib import Path

import pytest
from builders import ESTABLISHMENT, GROUPS, employment_row, person, write_bundle, write_parquet
from feed_builders import (
    catalogue,
    change_marker,
    mobility_catalogue,
    od_row,
    od_splits,
    presence_splits,
    presence_table,
    register_feed,
    registers,
    residence_row,
)
from test_contract_plants import _wage_file, _wage_rows

from eii_custodian.conformance import check_feed, marker
from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.readers import read_table
from eii_custodian.conformance.schema_check import load_schema, parquet_type
from eii_product.backend_origin import (
    BackendOriginRefusal,
    require_generated_output,
    require_markers,
)

CONTRACTS = tuple(marker.CONTRACT_MARKERS)
KEYS = marker.MARKER_KEYS
VARIANTS = (("origin", "simulated"), ("generator_name", "mobility"), ("generator_version", "vb"))
MISSING = [(key, value) for key in KEYS for value in (None, "", " ")]


def specimen(tmp_path, contract="residence.v1", *, csv_file=False, count=1, adapter="synthetic", empty=False):
    if contract == "business_register.v1":
        return register_feed(tmp_path / "bundle")
    rows = {
        "residence.v1": {"residence": [residence_row(person_id=person(i)) for i in range(count)]},
        "employment.v1": {"employment_spell": [employment_row(person_id=person(i)) for i in range(count)]},
        "wages.v1": {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
        "mobility.v1": {"presence_hourly": presence_table(), "od_hourly": [od_row()], "presence_split_hourly": presence_splits(groups=GROUPS), "od_split_hourly": od_splits(groups=GROUPS)},
    }[contract]
    if empty:
        rows = {name: [] for name in rows}
    marks = marker.CONTRACT_MARKERS[contract]
    rows = {name: [{**marks, **row} for row in records] for name, records in rows.items()}
    extras = {name: tuple(key for key in KEYS if key not in load_schema(contract, name)["properties"]) for name in rows}
    bundle = write_bundle(tmp_path / "bundle", contract, rows, adapter=adapter, extra_columns=extras, file_override={name: name + ".csv" for name in rows})
    for level in ("bundle", "coverage"):
        for key, value in marks.items():
            change_marker(bundle, level, key, value)
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for item in manifest["tables"]:
        item.update(marks)
        if csv_file:
            continue
        old = bundle / item["file"]
        with old.open(newline="", encoding="utf-8") as handle:
            columns = tuple(next(csv.reader(handle)))
        schema = load_schema(contract, item["name"])
        types = {key: parquet_type(schema, key) if key in schema["properties"] else "VARCHAR" for key in columns}
        path = old.with_suffix(".parquet")
        write_parquet(path, columns, rows[item["name"]], types, metadata=marks)
        old.unlink()
        item.update(file=path.name, format="parquet", sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    manifest_path.write_text(json.dumps(manifest))
    return bundle


def reasons(bundle, contract, tmp_path):
    main, centre = registers(tmp_path)
    cells = mobility_catalogue(tmp_path) if contract == "mobility.v1" else catalogue(tmp_path)
    deps = FeedDependencies(register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),), occupation_release=(("stand in title", "unmapped"),))
    report = check_feed(bundle, contract, main, centre, cells, deps, GROUPS)
    assert set(report.text().split()) <= {"feed", "pass", "refuse", *(entry.rule_id for entry in report.entries), *(entry.reason for entry in report.entries), *(str(entry.count) for entry in report.entries)}
    return sorted((e.rule_id, e.reason, e.count) for e in report.entries if e.verdict == "refuse")


def refused(rule, reason, count=1):
    return [(rule, reason, count)]


@pytest.mark.parametrize("contract,csv_file", [(c, False) for c in CONTRACTS] + [("wages.v1", True)])
def test_feed_complete_control(tmp_path, contract, csv_file):
    assert reasons(specimen(tmp_path, contract, csv_file=csv_file), contract, tmp_path) == []


@pytest.mark.parametrize("contract,csv_file", [(c, False) for c in CONTRACTS] + [("wages.v1", True)])
def test_feed_complete_checker(tmp_path, contract, csv_file):
    evidence = marker.bundle_evidence(specimen(tmp_path, contract, csv_file=csv_file), contract)
    assert evidence is not None, "bundle handed over"
    assert [f["name"] for f in evidence["bundle"]["files"]] == [f"{n}.{'csv' if csv_file else 'parquet'}" for n in CONTRACT_TABLES[contract]]
    require_generated_output(evidence["bundle"])
    require_markers("release", evidence["coverage"])


@pytest.mark.parametrize("key", KEYS)
def test_feed_column_missing_control(tmp_path, key):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("key", KEYS)
def test_feed_column_missing_refused(tmp_path, key):
    bundle = specimen(tmp_path)
    change_marker(bundle, "record", key, None, table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-08", "HEADER_MISMATCH")


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("adapter", ["synthetic", "aleph_feed"])
def test_feed_value_blank_control(tmp_path, key, adapter):
    assert reasons(specimen(tmp_path, count=200, adapter=adapter), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("adapter", ["synthetic", "aleph_feed"])
def test_feed_value_blank_refused(tmp_path, key, adapter):
    bundle = specimen(tmp_path, count=200, adapter=adapter)
    change_marker(bundle, "record", key, "", table="residence", indices=(0, 1, 2))
    assert reasons(bundle, "residence.v1", tmp_path) == sorted(refused("DAT-173", "MARKER_BLANK", 3) + refused("DAT-10", "QUARANTINE_THRESHOLD"))


WRONG = [("origin", v) for v in ("simulated", "Synthetic", "public")] + [("generator_name", "mobility"), ("generator_version", "latest"), ("generator_version", "v1")]


@pytest.mark.parametrize("key,value", WRONG)
def test_feed_value_wrong_control(tmp_path, key, value):
    assert reasons(specimen(tmp_path, "employment.v1", count=200), "employment.v1", tmp_path) == []


@pytest.mark.parametrize("key,value", WRONG)
def test_feed_value_wrong_refused(tmp_path, key, value):
    bundle = specimen(tmp_path, "employment.v1", count=200)
    change_marker(bundle, "record", key, value, table="employment_spell", indices=(0,))
    expected = refused("DAT-08", "SCHEMA_REJECTED")
    if value in ("simulated", "mobility"):
        expected += refused("DAT-173", "MARKER_DIFFERS")
    assert reasons(bundle, "employment.v1", tmp_path) == sorted(expected)


@pytest.mark.parametrize("key,value", VARIANTS)
def test_feed_row_unlike_manifest_control(tmp_path, key, value):
    assert reasons(specimen(tmp_path, "employment.v1", count=200), "employment.v1", tmp_path) == []


@pytest.mark.parametrize("key,value", VARIANTS)
def test_feed_row_unlike_manifest_refused(tmp_path, key, value):
    bundle = specimen(tmp_path, "employment.v1", count=200)
    change_marker(bundle, "record", key, value, table="employment_spell", indices=(0,))
    expected = refused("DAT-173", "MARKER_DIFFERS")
    if key != "generator_version":
        expected += refused("DAT-08", "SCHEMA_REJECTED")
    assert reasons(bundle, "employment.v1", tmp_path) == sorted(expected)


@pytest.mark.parametrize("key,value", MISSING)
def test_feed_entry_key_missing_control(tmp_path, key, value):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("key,value", MISSING)
def test_feed_entry_key_missing_refused(tmp_path, key, value):
    bundle = specimen(tmp_path)
    change_marker(bundle, "table", key, value, table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-09", "MANIFEST_INVALID")


@pytest.mark.parametrize("key,value", MISSING + [("csv", None)])
def test_feed_file_key_missing_control(tmp_path, key, value):
    assert reasons(specimen(tmp_path, csv_file=key == "csv"), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("key,value", MISSING + [("csv", None)])
def test_feed_file_key_missing_refused(tmp_path, key, value):
    bundle = specimen(tmp_path, csv_file=key == "csv", empty=key == "csv")
    if key != "csv":
        change_marker(bundle, "file", key, value, table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-173", "MARKER_MISSING")


@pytest.mark.parametrize("level", ["bundle", "coverage"])
@pytest.mark.parametrize("key,value", MISSING)
def test_feed_root_key_missing_control(tmp_path, level, key, value):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("level", ["bundle", "coverage"])
@pytest.mark.parametrize("key,value", MISSING)
def test_feed_root_key_missing_refused(tmp_path, level, key, value):
    bundle = specimen(tmp_path)
    change_marker(bundle, level, key, value)
    expected = ("DAT-09", "MANIFEST_INVALID") if level == "bundle" else ("DAT-06", "COVERAGE_INVALID")
    assert reasons(bundle, "residence.v1", tmp_path) == refused(*expected)


@pytest.mark.parametrize("level", ["table", "file", "record"])
def test_feed_marker_only_on_parent_control(tmp_path, level):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("level", ["table", "file", "record"])
def test_feed_marker_only_on_parent_refused(tmp_path, level):
    bundle = specimen(tmp_path)
    for key in KEYS:
        change_marker(bundle, level, key, None, table="residence")
    expected = {"table": ("DAT-09", "MANIFEST_INVALID"), "file": ("DAT-173", "MARKER_MISSING"), "record": ("DAT-08", "HEADER_MISMATCH")}[level]
    assert reasons(bundle, "residence.v1", tmp_path) == refused(*expected)


@pytest.mark.parametrize("level", ["table", "file", "record"])
def test_feed_marker_only_on_parent_checker(tmp_path, level):
    bundle = specimen(tmp_path)
    for key in KEYS:
        change_marker(bundle, level, key, None, table="residence")
    evidence = marker.bundle_evidence(bundle, "residence.v1")
    assert evidence is not None, "residence file handed over"
    assert evidence["bundle"]["files"][0]["name"] == "residence.parquet"
    assert evidence["bundle"]["files"][0]["tables"][0]["name"] == "residence"
    with pytest.raises(BackendOriginRefusal) as exc:
        require_generated_output(evidence["bundle"])
    assert exc.value.code == "marker_missing"
    assert level in exc.value.where or (level == "table" and ".tables[0]." in exc.value.where)


LEVELS = ["record", "table", "file", "bundle", "coverage", "wage_files"]


@pytest.mark.parametrize("level", LEVELS)
def test_feed_levels_disagree_control(tmp_path, level):
    contract = "wages.v1" if level == "wage_files" else "residence.v1"
    assert reasons(specimen(tmp_path, contract, count=200), contract, tmp_path) == []


@pytest.mark.parametrize("level", LEVELS)
def test_feed_levels_disagree_refused(tmp_path, level):
    contract = "wages.v1" if level == "wage_files" else "residence.v1"
    bundle = specimen(tmp_path, contract, count=200)
    if level == "wage_files":
        for place in ("record", "table", "file"):
            change_marker(bundle, place, "generator_version", "vb", table="salary_record")
    else:
        change_marker(bundle, level, "generator_version", "vb", table="residence", indices=(0,))
    count = 201 if level == "bundle" else 2 if level == "wage_files" else 1
    assert reasons(bundle, contract, tmp_path) == refused("DAT-173", "MARKER_DIFFERS", count)


@pytest.mark.parametrize("level", ["bundle", "coverage", "table", "file", "record"])
def test_feed_register_with_marker_control(tmp_path, level):
    assert reasons(specimen(tmp_path, "business_register.v1"), "business_register.v1", tmp_path) == []


@pytest.mark.parametrize("level", ["bundle", "coverage", "table", "file", "record"])
def test_feed_register_with_marker_refused(tmp_path, level):
    bundle = specimen(tmp_path, "business_register.v1")
    if level == "file":
        manifest = json.loads((bundle / "feed_manifest.json").read_text())
        item = manifest["tables"][1]
        old = bundle / item["file"]
        columns, rows, _ = read_table(old)
        path = old.with_suffix(".parquet")
        schema = load_schema("business_register.v1", "establishment")
        write_parquet(path, columns, list(rows), {c: parquet_type(schema, c) for c in columns})
        old.unlink()
        item.update(file=path.name, format="parquet", sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        (bundle / "feed_manifest.json").write_text(json.dumps(manifest))
    change_marker(bundle, level, "origin", "synthetic", table="establishment")
    expected = ("DAT-08", "HEADER_MISSING") if level == "record" else ("DAT-173", "MARKER_ON_PUBLIC")
    expected_reasons = refused(*expected)
    if level == "record":
        expected_reasons += refused("DAT-23", "ACTIVITY_WITHOUT_ESTABLISHMENT")
    assert reasons(bundle, "business_register.v1", tmp_path) == sorted(expected_reasons)


@pytest.mark.parametrize("contract", CONTRACTS)
def test_projection_is_the_inventory_checker(tmp_path, contract):
    bundle = specimen(tmp_path, contract)
    for name in CONTRACT_TABLES[contract]:
        for level in ("table", "file", "record"):
            for key in KEYS:
                change_marker(bundle, level, key, None, table=name)
    evidence = marker.bundle_evidence(bundle, contract)
    assert evidence is not None, "inventory handed over"
    assert [f["name"] for f in evidence["bundle"]["files"]] == [f"{n}.parquet" for n in CONTRACT_TABLES[contract]]
    assert [t["name"] for f in evidence["bundle"]["files"] for t in f["tables"]] == list(CONTRACT_TABLES[contract])
    with pytest.raises(BackendOriginRefusal) as exc:
        require_generated_output(evidence["bundle"])
    assert exc.value.code == "marker_missing"
    assert ".files[0]." in exc.value.where
    assert marker.bundle_evidence(bundle, "business_register.v1") is None


def test_feed_every_root_wrong_control(tmp_path):
    assert reasons(specimen(tmp_path, "employment.v1", empty=True), "employment.v1", tmp_path) == []


def test_feed_every_root_wrong_refused(tmp_path):
    bundle = specimen(tmp_path, "employment.v1", empty=True)
    for level in ("bundle", "table", "file", "coverage"):
        for key, value in VARIANTS[:2]:
            change_marker(bundle, level, key, value, table="employment_spell")
    assert reasons(bundle, "employment.v1", tmp_path) == refused("DAT-173", "MARKER_DIFFERS")


def test_feed_footer_not_text_control(tmp_path):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


def test_feed_footer_not_text_refused(tmp_path):
    bundle = specimen(tmp_path)
    change_marker(bundle, "file", "origin", b"\xff", table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-173", "MARKER_MISSING")


def test_feed_three_blank_in_one_row_control(tmp_path):
    assert reasons(specimen(tmp_path, count=200), "residence.v1", tmp_path) == []


def test_feed_three_blank_in_one_row_refused(tmp_path):
    bundle = specimen(tmp_path, count=200)
    for key in KEYS:
        change_marker(bundle, "record", key, "", table="residence", indices=(0,))
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-173", "MARKER_BLANK")


def test_feed_adapter_list_is_empty_control():
    assert marker.NULL_ADAPTERS == frozenset()


def test_feed_adapter_list_is_empty_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(marker, "NULL_ADAPTERS", frozenset({"invented_adapter"}))
    bundle = specimen(tmp_path, count=200, adapter="invented_adapter")
    for key in KEYS:
        change_marker(bundle, "record", key, "", table="residence", indices=(0,))
    assert reasons(bundle, "residence.v1", tmp_path) == []
    path = bundle / "feed_manifest.json"
    document = json.loads(path.read_text())
    document["adapter"] = "aleph_feed"
    path.write_text(json.dumps(document))
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-173", "MARKER_BLANK")


def test_register_month_unchanged_control(tmp_path):
    from custodian.tests.worldgen.month_support import SEED, month_args
    from eii_custodian.worldgen.register.snapshot import write_december_month

    args = month_args(tmp_path)
    report = write_december_month(*args, seed=SEED, interim=True).report
    assert report.verdict == "pass", report.text()
    manifest = json.loads((args[5] / "feed_manifest.json").read_text())
    coverage = json.loads((args[5] / "coverage.json").read_text())
    assert not set(KEYS) & manifest.keys()
    assert not set(KEYS) & coverage.keys()
    for entry in manifest["tables"]:
        assert not set(KEYS) & entry.keys()
        columns, rows, _ = read_table(args[5] / entry["file"])
        assert not set(KEYS) & set(columns)
        assert all(not set(KEYS) & row.keys() for row in rows)


@pytest.mark.parametrize("level", ["bundle", "table", "file", "coverage"])
@pytest.mark.parametrize("value", ["latest", "v1", "vaaaaa", "va\n"])
def test_feed_version_form_refused(tmp_path, level, value):
    bundle = specimen(tmp_path)
    change_marker(bundle, level, "generator_version", value, table="residence")
    expected = {"bundle": ("DAT-09", "MANIFEST_INVALID"), "table": ("DAT-09", "MANIFEST_INVALID"), "coverage": ("DAT-06", "COVERAGE_INVALID"), "file": ("DAT-173", "MARKER_MISSING")}[level]
    assert reasons(bundle, "residence.v1", tmp_path) == refused(*expected)


@pytest.mark.parametrize("key", KEYS)
def test_feed_csv_blank_is_only_a_row_failure(tmp_path, key):
    bundle = specimen(tmp_path, csv_file=True, count=200)
    change_marker(bundle, "record", key, "", table="residence", indices=(0,))
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-173", "MARKER_BLANK")


def test_projection_empty_table_checker(tmp_path):
    bundle = specimen(tmp_path, "wages.v1", empty=True)
    evidence = marker.bundle_evidence(bundle, "wages.v1")
    assert evidence is not None, "empty wage tables handed over"
    assert [t["name"] for t in evidence["empty_tables"]] == ["salary_file", "salary_record"]
    for table in evidence["empty_tables"]:
        assert table["file"]["name"] == table["name"] + ".parquet"
        assert table["table"]["name"] == table["name"]
        require_markers("file", table["file"])
        require_markers("table", table["table"])
    require_markers("release", evidence["coverage"])


def test_version_grammar_refused():
    from hypothesis import given, strategies as st
    from eii_custodian.conformance.schema_check import row_errors

    @given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=5, max_size=12))
    def check(suffix):
        row = {**employment_row(), **marker.CONTRACT_MARKERS["employment.v1"], "generator_version": "v" + suffix}
        assert row_errors(load_schema("employment.v1", "employment_spell"), row) == ("pattern:generator_version",)

    check()
