"""Independent levels of invented feeds, checked against the contract inventory."""

import csv
import hashlib
import json

import pytest
from builders import (
    ESTABLISHMENT,
    GROUPS,
    employment_row,
    person,
    write_bundle,
    write_parquet,
)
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

from eii_custodian.conformance import check_feed, feed, marker
from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.readers import read_table
from eii_custodian.conformance.schema_check import load_schema, parquet_type
from eii_custodian.conformance.tally import Tally
from eii_product.backend_origin import (
    BackendOriginRefusal,
    require_generated_output,
    require_markers,
)

CONTRACTS = tuple(marker.CONTRACT_MARKERS)
KEYS = marker.MARKER_KEYS
VARIANTS = (
    ("origin", "simulated"),
    ("generator_name", "mobility"),
    ("generator_version", "vb"),
)
MISSING = [(key, value) for key in KEYS for value in (None, "", " ")]


def specimen(
    tmp_path,
    contract="residence.v1",
    *,
    csv_file=False,
    count=1,
    adapter="synthetic",
    empty=False,
):
    if contract == "business_register.v1":
        return register_feed(tmp_path / "bundle")
    rows = {
        "residence.v1": {
            "residence": [residence_row(person_id=person(i)) for i in range(count)]
        },
        "employment.v1": {
            "employment_spell": [
                employment_row(person_id=person(i)) for i in range(count)
            ]
        },
        "wages.v1": {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
        "mobility.v1": {
            "presence_hourly": presence_table(),
            "od_hourly": [od_row()],
            "presence_split_hourly": presence_splits(groups=GROUPS),
            "od_split_hourly": od_splits(groups=GROUPS),
        },
    }[contract]
    if empty:
        rows = {name: [] for name in rows}
    marks = marker.CONTRACT_MARKERS[contract]
    rows = {
        name: [{**marks, **row} for row in records] for name, records in rows.items()
    }
    extras = {
        name: tuple(
            key for key in KEYS if key not in load_schema(contract, name)["properties"]
        )
        for name in rows
    }
    bundle = write_bundle(
        tmp_path / "bundle",
        contract,
        rows,
        adapter=adapter,
        extra_columns=extras,
        file_override={name: name + ".csv" for name in rows},
    )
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
        types = {
            key: parquet_type(schema, key) if key in schema["properties"] else "VARCHAR"
            for key in columns
        }
        path = old.with_suffix(".parquet")
        write_parquet(path, columns, rows[item["name"]], types, metadata=marks)
        old.unlink()
        item.update(
            file=path.name,
            format="parquet",
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
    manifest_path.write_text(json.dumps(manifest))
    return bundle


def reasons(bundle, contract, tmp_path):
    main, centre = registers(tmp_path)
    cells = (
        mobility_catalogue(tmp_path)
        if contract == "mobility.v1"
        else catalogue(tmp_path)
    )
    deps = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        occupation_release=(("stand in title", "unmapped"),),
    )
    report = check_feed(bundle, contract, main, centre, cells, deps, GROUPS)
    assert set(report.text().split()) <= {
        "feed",
        "pass",
        "refuse",
        "establishment_activity",
        *(entry.rule_id for entry in report.entries),
        *(entry.reason for entry in report.entries),
        *(str(entry.count) for entry in report.entries),
    }
    return sorted(
        (e.rule_id, e.reason, e.count) for e in report.entries if e.verdict == "refuse"
    )


def refused(rule, reason, count=1):
    return [(rule, reason, count)]


def missing_at(level, *other):
    """The refusal of before and the one that names the level, and nothing more."""
    return sorted(refused(*other) + refused("DAT-173", "MARKER_MISSING_" + level))


@pytest.mark.parametrize(
    "contract,csv_file", [(c, False) for c in CONTRACTS] + [("wages.v1", True)]
)
def test_feed_complete_control(tmp_path, contract, csv_file):
    assert (
        reasons(specimen(tmp_path, contract, csv_file=csv_file), contract, tmp_path)
        == []
    )


@pytest.mark.parametrize(
    "contract,csv_file", [(c, False) for c in CONTRACTS] + [("wages.v1", True)]
)
def test_feed_complete_checker(tmp_path, contract, csv_file):
    evidence = marker.bundle_evidence(
        specimen(tmp_path, contract, csv_file=csv_file), contract
    )
    assert evidence is not None, "bundle handed over"
    assert [f["name"] for f in evidence["bundle"]["files"]] == [
        f"{n}.{'csv' if csv_file else 'parquet'}" for n in CONTRACT_TABLES[contract]
    ]
    require_generated_output(evidence["bundle"])
    require_markers("release", evidence["coverage"])


@pytest.mark.parametrize("key", KEYS)
def test_feed_column_missing_control(tmp_path, key):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("key", KEYS)
def test_feed_column_missing_refused(tmp_path, key):
    bundle = specimen(tmp_path)
    change_marker(bundle, "record", key, None, table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == missing_at(
        "RECORD", "DAT-08", "HEADER_MISMATCH"
    )


@pytest.mark.parametrize("suffix", [".csv", ".parquet"])
def test_feed_header_names_the_records_for_markers_alone(suffix):
    """Another column missing, a wrong order or a strange column names no level."""
    schema = load_schema("residence.v1", "residence")
    whole = tuple(schema["properties"])
    unmarked = tuple(name for name in whole if name not in KEYS)
    named = ("DAT-173", "MARKER_MISSING_RECORD", 1)
    for header, expected in (
        (unmarked, True),
        (tuple(name for name in whole if name != KEYS[0]), True),
        (unmarked[1:], False),
        (tuple(name for name in whole if name != unmarked[0]), False),
        (tuple(reversed(whole)), False),
        ((*unmarked, "invented_column"), False),
    ):
        tally = Tally()
        assert not feed._header_ok(tally, header, schema, suffix)
        found = [(e.rule_id, e.reason, e.count) for e in tally.entries()]
        assert (named in found) is expected, header
        assert len(found) == 1 + expected


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("adapter", ["synthetic", "aleph_feed"])
def test_feed_value_blank_control(tmp_path, key, adapter):
    assert (
        reasons(
            specimen(tmp_path, count=200, adapter=adapter), "residence.v1", tmp_path
        )
        == []
    )


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("adapter", ["synthetic", "aleph_feed"])
def test_feed_value_blank_refused(tmp_path, key, adapter):
    bundle = specimen(tmp_path, count=200, adapter=adapter)
    change_marker(bundle, "record", key, "", table="residence", indices=(0, 1, 2))
    assert reasons(bundle, "residence.v1", tmp_path) == sorted(
        refused("DAT-173", "MARKER_BLANK", 3)
        + refused("DAT-10", "QUARANTINE_THRESHOLD")
    )


WRONG = [("origin", v) for v in ("simulated", "Synthetic", "public")] + [
    ("generator_name", "mobility"),
    ("generator_version", "latest"),
    ("generator_version", "v1"),
]


@pytest.mark.parametrize("key,value", WRONG)
def test_feed_value_wrong_control(tmp_path, key, value):
    assert (
        reasons(
            specimen(tmp_path, "employment.v1", count=200), "employment.v1", tmp_path
        )
        == []
    )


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
    assert (
        reasons(
            specimen(tmp_path, "employment.v1", count=200), "employment.v1", tmp_path
        )
        == []
    )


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
    assert reasons(bundle, "residence.v1", tmp_path) == missing_at(
        "TABLE", "DAT-09", "MANIFEST_INVALID"
    )


@pytest.mark.parametrize("key,value", [*MISSING, ("csv", None)])
def test_feed_file_key_missing_control(tmp_path, key, value):
    assert (
        reasons(specimen(tmp_path, csv_file=key == "csv"), "residence.v1", tmp_path)
        == []
    )


@pytest.mark.parametrize("key,value", [*MISSING, ("csv", None)])
def test_feed_file_key_missing_refused(tmp_path, key, value):
    bundle = specimen(tmp_path, csv_file=key == "csv", empty=key == "csv")
    if key != "csv":
        change_marker(bundle, "file", key, value, table="residence")
    # An empty generated CSV also lacks the period month required by DAT-05.
    expected = missing_at("FILE", "DAT-173", "MARKER_MISSING")
    if key == "csv":
        expected += refused("DAT-05", "PERIOD_MONTH_MISSING")
    assert reasons(bundle, "residence.v1", tmp_path) == sorted(expected)


@pytest.mark.parametrize("level", ["bundle", "coverage"])
@pytest.mark.parametrize("key,value", MISSING)
def test_feed_root_key_missing_control(tmp_path, level, key, value):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("level", ["bundle", "coverage"])
@pytest.mark.parametrize("key,value", MISSING)
def test_feed_root_key_missing_refused(tmp_path, level, key, value):
    bundle = specimen(tmp_path)
    change_marker(bundle, level, key, value)
    expected = (
        ("DAT-09", "MANIFEST_INVALID")
        if level == "bundle"
        else ("DAT-06", "COVERAGE_INVALID")
    )
    assert reasons(bundle, "residence.v1", tmp_path) == missing_at(
        level.upper(), *expected
    )


@pytest.mark.parametrize("level", ["table", "file", "record"])
def test_feed_marker_only_on_parent_control(tmp_path, level):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


@pytest.mark.parametrize("level", ["table", "file", "record"])
def test_feed_marker_only_on_parent_refused(tmp_path, level):
    bundle = specimen(tmp_path)
    for key in KEYS:
        change_marker(bundle, level, key, None, table="residence")
    expected = {
        "table": ("DAT-09", "MANIFEST_INVALID"),
        "file": ("DAT-173", "MARKER_MISSING"),
        "record": ("DAT-08", "HEADER_MISMATCH"),
    }[level]
    assert reasons(bundle, "residence.v1", tmp_path) == missing_at(
        level.upper(), *expected
    )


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
    assert level in exc.value.where or (
        level == "table" and ".tables[0]." in exc.value.where
    )


LEVELS = [
    "record",
    "table",
    "file",
    "bundle",
    "coverage",
    "wage_files",
    "wage_files_reverse",
]


@pytest.mark.parametrize("level", LEVELS)
def test_feed_levels_disagree_control(tmp_path, level):
    contract = "wages.v1" if level.startswith("wage_files") else "residence.v1"
    assert reasons(specimen(tmp_path, contract, count=200), contract, tmp_path) == []


@pytest.mark.parametrize("level", LEVELS)
def test_feed_levels_disagree_refused(tmp_path, level):
    contract = "wages.v1" if level.startswith("wage_files") else "residence.v1"
    bundle = specimen(tmp_path, contract, count=200)
    if level.startswith("wage_files"):
        for place in ("record", "table", "file"):
            change_marker(
                bundle,
                place,
                "generator_version",
                "vb",
                table="salary_file"
                if level == "wage_files_reverse"
                else "salary_record",
            )
    else:
        change_marker(
            bundle, level, "generator_version", "vb", table="residence", indices=(0,)
        )
    count = 201 if level == "bundle" else 2 if level.startswith("wage_files") else 1
    expected = refused("DAT-173", "MARKER_DIFFERS", count)
    # A changed root marks every residence row, exceeding the quarantine threshold.
    if level == "bundle":
        expected += refused("DAT-10", "QUARANTINE_THRESHOLD")
    # The disagreeing wage table marks all its rows, so DAT-10 also applies.
    if level.startswith("wage_files"):
        expected += refused("DAT-10", "QUARANTINE_THRESHOLD")
    assert reasons(bundle, contract, tmp_path) == sorted(expected)


def _establishment_as_parquet(bundle):
    """The register's second table as a Parquet file, which has a footer."""
    manifest = json.loads((bundle / "feed_manifest.json").read_text())
    item = manifest["tables"][1]
    old = bundle / item["file"]
    columns, rows, _ = read_table(old)
    path = old.with_suffix(".parquet")
    schema = load_schema("business_register.v1", "establishment")
    write_parquet(
        path, columns, list(rows), {c: parquet_type(schema, c) for c in columns}
    )
    old.unlink()
    item.update(
        file=path.name,
        format="parquet",
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest))


@pytest.mark.parametrize("level", ["bundle", "coverage", "table", "file", "record"])
def test_feed_register_with_marker_control(tmp_path, level):
    assert (
        reasons(
            specimen(tmp_path, "business_register.v1"), "business_register.v1", tmp_path
        )
        == []
    )


@pytest.mark.parametrize("level", ["bundle", "coverage", "table", "file", "record"])
def test_feed_register_with_marker_refused(tmp_path, level):
    bundle = specimen(tmp_path, "business_register.v1")
    if level == "file":
        _establishment_as_parquet(bundle)
    change_marker(bundle, level, "origin", "synthetic", table="establishment")
    expected = (
        ("DAT-08", "HEADER_MISSING")
        if level == "record"
        else ("DAT-173", "MARKER_ON_PUBLIC")
    )
    expected_reasons = refused(*expected)
    if level == "record":
        expected_reasons += refused("DAT-23", "ACTIVITY_WITHOUT_ESTABLISHMENT")
    assert reasons(bundle, "business_register.v1", tmp_path) == sorted(expected_reasons)


@pytest.mark.parametrize("key", KEYS)
def test_public_feed_marker_cannot_hide_in_an_undecodable_footer(tmp_path, key):
    """A marker key whose value is no text is still a marker on a Public file."""
    bundle = specimen(tmp_path, "business_register.v1")
    _establishment_as_parquet(bundle)
    assert reasons(bundle, "business_register.v1", tmp_path) == []
    change_marker(bundle, "file", key, b"\xff", table="establishment")
    assert reasons(bundle, "business_register.v1", tmp_path) == refused(
        "DAT-173", "MARKER_ON_PUBLIC"
    )


@pytest.mark.parametrize("contract", CONTRACTS)
def test_projection_is_the_inventory_checker(tmp_path, contract):
    bundle = specimen(tmp_path, contract)
    for name in CONTRACT_TABLES[contract]:
        for level in ("table", "file", "record"):
            for key in KEYS:
                change_marker(bundle, level, key, None, table=name)
    evidence = marker.bundle_evidence(bundle, contract)
    assert evidence is not None, "inventory handed over"
    assert [f["name"] for f in evidence["bundle"]["files"]] == [
        f"{n}.parquet" for n in CONTRACT_TABLES[contract]
    ]
    assert [
        t["name"] for f in evidence["bundle"]["files"] for t in f["tables"]
    ] == list(CONTRACT_TABLES[contract])
    with pytest.raises(BackendOriginRefusal) as exc:
        require_generated_output(evidence["bundle"])
    assert exc.value.code == "marker_missing"
    assert ".files[0]." in exc.value.where
    assert marker.bundle_evidence(bundle, "business_register.v1") is None


def test_feed_every_root_wrong_control(tmp_path):
    # A populated control supplies the month that the empty refusal must lack.
    assert reasons(specimen(tmp_path, "employment.v1"), "employment.v1", tmp_path) == []


def test_feed_every_root_wrong_refused(tmp_path):
    bundle = specimen(tmp_path, "employment.v1", empty=True)
    for level in ("bundle", "table", "file", "coverage"):
        for key, value in VARIANTS[:2]:
            change_marker(bundle, level, key, value, table="employment_spell")
    # The refused specimen stays empty, and DAT-05 still requires its period month.
    assert reasons(bundle, "employment.v1", tmp_path) == sorted(
        refused("DAT-173", "MARKER_DIFFERS") + refused("DAT-05", "PERIOD_MONTH_MISSING")
    )


def test_feed_footer_not_text_control(tmp_path):
    assert reasons(specimen(tmp_path), "residence.v1", tmp_path) == []


def test_feed_footer_not_text_refused(tmp_path):
    bundle = specimen(tmp_path)
    change_marker(bundle, "file", "origin", b"\xff", table="residence")
    try:
        actual = reasons(bundle, "residence.v1", tmp_path)
    except UnicodeError as exc:
        raise AssertionError(
            "footer decoder must report DAT-173 MARKER_MISSING"
        ) from exc
    assert actual == missing_at("FILE", "DAT-173", "MARKER_MISSING")


def test_feed_three_blank_in_one_row_control(tmp_path):
    assert reasons(specimen(tmp_path, count=200), "residence.v1", tmp_path) == []


def test_feed_three_blank_in_one_row_refused(tmp_path):
    bundle = specimen(tmp_path, count=200)
    for key in KEYS:
        change_marker(bundle, "record", key, "", table="residence", indices=(0,))
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_BLANK"
    )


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
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_BLANK"
    )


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
    expected = {
        "bundle": ("DAT-09", "MANIFEST_INVALID"),
        "table": ("DAT-09", "MANIFEST_INVALID"),
        "coverage": ("DAT-06", "COVERAGE_INVALID"),
        "file": ("DAT-173", "MARKER_MISSING"),
    }[level]
    assert reasons(bundle, "residence.v1", tmp_path) == missing_at(
        level.upper(), *expected
    )


@pytest.mark.parametrize("key", KEYS)
def test_feed_csv_blank_is_only_a_row_failure(tmp_path, key):
    bundle = specimen(tmp_path, csv_file=True, count=200)
    change_marker(bundle, "record", key, "", table="residence", indices=(0,))
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_BLANK"
    )


@pytest.mark.parametrize(
    "fault,shown", [("short", "ROW_WIDTH"), ("header", "HEADER_MISSING")]
)
def test_feed_table_that_is_not_read_hides_its_marker(tmp_path, fault, shown):
    """A table that cannot be read ends there. Its repair shows the wrong marker."""
    bundle = specimen(tmp_path, csv_file=True, count=200)
    change_marker(
        bundle, "record", "generator_version", "vb", table="residence", indices=(0,)
    )
    path = bundle / "residence.csv"
    whole = path.read_text(encoding="utf-8")
    header, *rows = whole.splitlines()
    if fault == "short":
        rows[-1] = rows[-1].rsplit(",", 1)[0]
    else:
        header = header.replace("generator_version", "generator_edition")
    write_table(bundle, path, "\n".join((header, *rows)) + "\n")
    assert reasons(bundle, "residence.v1", tmp_path) == refused("DAT-08", shown)
    write_table(bundle, path, whole)
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_DIFFERS"
    )


def write_table(bundle, path, text):
    path.write_text(text, encoding="utf-8")
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["tables"][0]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def test_projection_empty_table_checker(tmp_path):
    bundle = specimen(tmp_path, "wages.v1", empty=True)
    evidence = marker.bundle_evidence(bundle, "wages.v1")
    assert evidence is not None, "empty wage tables handed over"
    assert [t["name"] for t in evidence["empty_tables"]] == [
        "salary_file",
        "salary_record",
    ]
    for table in evidence["empty_tables"]:
        assert table["file"]["name"] == table["name"] + ".parquet"
        assert table["table"]["name"] == table["name"]
        require_markers("file", table["file"])
        require_markers("table", table["table"])
    require_markers("release", evidence["coverage"])


def test_version_grammar_refused():
    from hypothesis import given, settings
    from hypothesis import strategies as st

    from eii_custodian.conformance.schema_check import row_errors

    @settings(deadline=None)
    @given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=5, max_size=12))
    def check(suffix):
        row = {
            **employment_row(),
            **marker.CONTRACT_MARKERS["employment.v1"],
            "generator_version": "v" + suffix,
        }
        assert row_errors(load_schema("employment.v1", "employment_spell"), row) == (
            "pattern:generator_version",
        )

    check()


UNKNOWN_WORDS = [(key, word) for key in KEYS[:2] for word in ("public", "Synthetic")]


@pytest.mark.parametrize("key,word", UNKNOWN_WORDS)
def test_feed_unknown_word_root_refused(tmp_path, key, word):
    bundle = specimen(tmp_path)
    assert reasons(bundle, "residence.v1", tmp_path) == []
    change_marker(bundle, "bundle", key, word)
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_DIFFERS"
    )


@pytest.mark.parametrize("key,word", UNKNOWN_WORDS)
def test_feed_unknown_word_entry_refused(tmp_path, key, word):
    bundle = specimen(tmp_path)
    assert reasons(bundle, "residence.v1", tmp_path) == []
    change_marker(bundle, "table", key, word, table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_DIFFERS"
    )


@pytest.mark.parametrize("key,word", UNKNOWN_WORDS)
def test_feed_unknown_word_footer_refused(tmp_path, key, word):
    bundle = specimen(tmp_path)
    assert reasons(bundle, "residence.v1", tmp_path) == []
    change_marker(bundle, "file", key, word, table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_DIFFERS"
    )


@pytest.mark.parametrize("key,word", UNKNOWN_WORDS)
def test_feed_unknown_word_coverage_refused(tmp_path, key, word):
    bundle = specimen(tmp_path)
    assert reasons(bundle, "residence.v1", tmp_path) == []
    change_marker(bundle, "coverage", key, word)
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_DIFFERS"
    )


@pytest.mark.parametrize("key,word", UNKNOWN_WORDS)
@pytest.mark.parametrize("csv_file", [False, True])
def test_feed_unknown_word_row_refused(tmp_path, key, word, csv_file):
    bundle = specimen(tmp_path, csv_file=csv_file, count=200)
    assert reasons(bundle, "residence.v1", tmp_path) == []
    change_marker(bundle, "record", key, word, table="residence", indices=(0,))
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-08", "SCHEMA_REJECTED"
    )


@pytest.mark.parametrize("key,word", UNKNOWN_WORDS)
@pytest.mark.parametrize("level", ["table", "coverage"])
def test_feed_unknown_word_matches_invalid_root_refused(tmp_path, key, word, level):
    bundle = specimen(tmp_path)
    assert reasons(bundle, "residence.v1", tmp_path) == []
    change_marker(bundle, "bundle", key, word)
    change_marker(bundle, level, key, word, table="residence")
    assert reasons(bundle, "residence.v1", tmp_path) == refused(
        "DAT-173", "MARKER_DIFFERS"
    )


@pytest.mark.parametrize("key,word", UNKNOWN_WORDS + list(VARIANTS[:2]))
def test_feed_coverage_without_manifest_refused(tmp_path, key, word):
    from eii_custodian.conformance.coverage_check import read_coverage
    from eii_custodian.conformance.tally import Tally

    bundle = specimen(tmp_path)
    control = Tally()
    assert read_coverage(bundle, control, "residence.v1", "2026-01/2026-01") == (
        ("2026-01", "complete"),
    )
    assert control.entries() == []
    change_marker(bundle, "coverage", key, word)
    tally = Tally()
    read_coverage(bundle, tally, "residence.v1", "2026-01/2026-01")
    assert [(e.rule_id, e.reason, e.count) for e in tally.entries()] == refused(
        "DAT-173", "MARKER_DIFFERS"
    )


def test_feed_geoparquet_retains_marker_and_geo(tmp_path):
    from eii_custodian.conformance.readers import parquet_kv

    path = tmp_path / "invented.parquet"
    marks = marker.CONTRACT_MARKERS["residence.v1"]
    write_parquet(
        path, ("invented_geometry",), [], {"invented_geometry": "BLOB"}, metadata=marks
    )
    metadata = parquet_kv(path)
    assert {key: metadata[key] for key in KEYS} == marks
    assert "geo" in metadata
    assert json.loads(metadata["geo"]) == {
        "version": "1.1.0",
        "primary_column": "invented_geometry",
        "columns": {
            "invented_geometry": {"encoding": "WKB", "geometry_types": ["Point"]}
        },
    }


def test_feed_specimen_keeps_its_own_row_marker(tmp_path):
    row = residence_row(generator_version="vb")
    bundle = write_bundle(tmp_path / "invented", "residence.v1", {"residence": [row]})
    manifest = json.loads((bundle / "feed_manifest.json").read_text())
    _, rows, _ = read_table(bundle / manifest["tables"][0]["file"])
    assert rows[0]["generator_version"] == "vb"
    assert manifest["generator_version"] == "va"


def test_feed_unknown_word_property_refused():
    from hypothesis import given
    from hypothesis import strategies as st

    from eii_custodian.conformance.tally import Tally

    @given(
        st.sampled_from(KEYS[:2]),
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=24),
    )
    def check(key, suffix):
        expected = marker.CONTRACT_MARKERS["residence.v1"]
        tally = Tally()
        marker.check_level(
            tally,
            "residence.v1",
            {**expected, key: "invented_" + suffix},
            expected,
            "DAT-09",
            "MANIFEST_INVALID",
            level="table",
        )
        assert [(e.rule_id, e.reason, e.count) for e in tally.entries()] == refused(
            "DAT-173", "MARKER_DIFFERS"
        )

    check()
