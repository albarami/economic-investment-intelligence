"""Independent origin markers on invented release rows, tables, files and roots."""

import json
import re
import shutil

import pytest
from builders import _file_schema, write_parquet, write_release
from hypothesis import example, given, settings
from hypothesis import strategies as st
from release_builders import (
    CHAIN_SOURCE,
    column_types,
    finish_manifest,
    release_unit_row,
    root_markers,
    table_markers,
)
from test_fifth_specimen import COMPANY_A, COMPANY_B, _blank, _protected_tables
from test_review_release import _group

from eii_custodian.conformance import check_release
from eii_custodian.conformance.marker import CONTRACT_MARKERS, MARKER_KEYS
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.readers import parquet_kv, read_table, sha256_file
from eii_custodian.conformance.release import _columns
from eii_custodian.conformance.release_tables import (
    KEYS,
    PROTECTED,
    REGISTRY,
    SIMULATED,
)
from eii_custodian.conformance.tally import Tally

TABLES = (
    "resident_pay",
    "worker_pay",
    "home_area_share",
    "outlet_register",
    "occupation_pay",
    "register_company_list",
    "month_change",
)
WORLD = CONTRACT_MARKERS["employment.v1"]
MOVE = CONTRACT_MARKERS["mobility.v1"]
RULE = "DAT-174"
ABSENT = object()


def _manifest(release):
    return json.loads((release / "manifest.json").read_text())


def _save(release, document):
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document))


def _entry(document, name):
    return next(item for item in document["tables"] if item["name"] == name)


def _file(release, name, *, rows=None, columns=None, metadata=None):
    path = release / "tables" / (name + ".parquet")
    header, held, _ = read_table(path)
    rows = list(held) if rows is None else rows
    columns = header if columns is None else columns
    metadata = parquet_kv(path) if metadata is None else metadata
    write_parquet(
        path, columns, rows, column_types(name, columns, rows), metadata=metadata
    )
    document = _manifest(release)
    item = _entry(document, name)
    item.update(
        sha256=sha256_file(path),
        row_count=len(rows),
        schema_sha256=_file_schema(name, path),
    )
    _save(release, document)


@pytest.fixture(scope="module")
def marked_source(tmp_path_factory):
    """State all levels explicitly, also when the base writer knows none of them."""
    tables = {
        **{name: [_row(name)] for name in TABLES},
        "release_unit": [
            release_unit_row("unit-alpha"),
            release_unit_row("unit-beta"),
            {
                **release_unit_row("unit-home"),
                "partition_id": "ha_home",
                "unit_kind": "municipality",
                "resolution": "",
            },
        ],
        "pub_register_company": [
            {
                "registration_number": "invented-register-token",
                "registered_cell": "",
                "establishment_nationality": "",
                "source_id": CHAIN_SOURCE,
            }
        ],
        "graph_node": [
            {
                "node_id": "activity_class:alpha",
                "node_type": "activity_class",
                "code": "alpha",
                "label_en": "invented",
                "label_ar": "invented",
                "provenance": "public",
                "source_id": CHAIN_SOURCE,
            }
        ],
    }
    tables["worker_pay"].append({**_row("worker_pay"), "period": "2026-02"})
    release = write_release(
        tmp_path_factory.mktemp("marker") / "release",
        "protected",
        tables,
        complete=True,
        window_period="2026-01/2026-02",
    )
    for name in (*TABLES, *sorted(SIMULATED)):
        marks = WORLD if name in TABLES else MOVE
        header, rows, _ = read_table(release / "tables" / (name + ".parquet"))
        columns = (
            (*header, *(key for key in MARKER_KEYS if key not in header))
            if name in TABLES
            else header
        )
        _file(
            release,
            name,
            rows=[{**row, **marks} for row in rows],
            columns=columns,
            metadata=marks,
        )
    document = _manifest(release)
    for item in document["tables"]:
        if item["name"] in PROTECTED | SIMULATED:
            item.update(WORLD if item["name"] in PROTECTED else MOVE)
    document.update(MOVE)
    _save(release, document)
    return release


@pytest.fixture
def specimen(marked_source, tmp_path):
    return shutil.copytree(marked_source, tmp_path / "release")


@pytest.fixture(scope="module")
def public_source(tmp_path_factory):
    return write_release(
        tmp_path_factory.mktemp("public-marker") / "release",
        "public_only",
        {
            "pub_register_company": [
                {
                    "registration_number": "invented-register-token",
                    "registered_cell": "",
                    "establishment_nationality": "",
                    "source_id": CHAIN_SOURCE,
                }
            ],
        },
        complete=True,
    )


def _pairs(release):
    return {(entry.rule_id, entry.reason) for entry in _report(release).entries}


def _report(release):
    return check_release(
        release,
        ReleaseDependencies(register_numbers=frozenset({"invented-register-token"})),
    )


def _marker_pairs(release):
    return {pair for pair in _pairs(release) if pair[0] == RULE}


def _row(name):
    """One invented row of a protected table, with all its declared columns."""
    values = {
        "unit_id": "unit-alpha",
        "work_unit_id": "unit-alpha",
        "home_unit_id": "unit-home",
        "period": "2026-01",
        "measure": "net",
        "housing_class": "all",
        "band_from": "B01",
        "band_to": "B01",
        "earner_count": "4",
        "outlet_count": "4",
        "employee_count": "4",
        "activity_node_id": "activity_class:alpha",
        "size_band": "s01_09",
        "basis": "workplace",
        "occupation_group": "1",
        "registration_number": "invented-register-token",
        "table_name": "worker_pay",
        "status": "carried_forward",
        **WORLD,
    }
    if name == "month_change":
        values["period"] = "2026-01/2026-02"
    elif name == "register_company_list":
        values["period"] = "2026-02"
    return {
        column.name: values.get(column.name, "") for column in REGISTRY[name].columns
    } | WORLD


def _change(release, name, level, key, value):
    if level in {"root", "entry"}:
        document = _manifest(release)
        target = document if level == "root" else _entry(document, name)
        if value is ABSENT:
            target.pop(key, None)
        else:
            target[key] = value
        _save(release, document)
        return
    path = release / "tables" / (name + ".parquet")
    header, _rows, _ = read_table(path)
    if level == "file":
        metadata = parquet_kv(path)
        if value is ABSENT:
            metadata.pop(key, None)
        else:
            metadata[key] = value
        _file(release, name, metadata=metadata)
    else:
        row = _row(name)
        if value is ABSENT:
            row.pop(key, None)
            header = tuple(column for column in row)
        else:
            row[key] = value
            header = tuple(row)
        _file(release, name, rows=[row], columns=header)


def test_t1_whole_marker_passes(specimen):
    report = _report(specimen)
    assert report.verdict == "pass", report.text()


@pytest.mark.parametrize("name", TABLES)
def test_t1_valid_row_passes(specimen, name):
    row = _row(name)
    _file(specimen, name, rows=[row], columns=tuple(row))
    report = _report(specimen)
    assert report.verdict == "pass", report.text()


@pytest.mark.parametrize("name", TABLES)
def test_t1_empty_table_passes(specimen, name):
    _file(specimen, name, rows=[])
    report = _report(specimen)
    assert report.verdict == "pass", report.text()


@pytest.mark.parametrize("name", TABLES)
def test_t1_contract_columns(name):
    columns = {
        column.name: column
        for column in REGISTRY[name].columns
        if column.name in MARKER_KEYS
    }
    assert set(columns) == set(MARKER_KEYS)
    assert all(
        column.logical == "string" and column.null == "never"
        for column in columns.values()
    )
    assert columns["origin"].closed == ("synthetic",)
    assert columns["generator_name"].closed == ("worldgen",)
    assert columns["generator_version"].pattern == "^v[a-z]{1,4}$"


@pytest.mark.parametrize("name", sorted(SIMULATED))
def test_t1_simulated_columns_stay_closed(name):
    assert set(MARKER_KEYS).isdisjoint(column.name for column in REGISTRY[name].columns)


@pytest.mark.parametrize("name", TABLES)
@pytest.mark.parametrize("key", MARKER_KEYS)
@pytest.mark.parametrize("value", [ABSENT, "", " "], ids=["absent", "null", "blank"])
def test_t2_row_requires_each_marker(specimen, name, key, value):
    _change(specimen, name, "row", key, value)
    assert (RULE, "MARKER_MISSING") in _pairs(specimen)


@pytest.mark.parametrize("name", TABLES)
@pytest.mark.parametrize("value", ["v1", "vabcde"])
def test_t2_row_version_pattern(specimen, name, value):
    _change(specimen, name, "row", "generator_version", value)
    assert (RULE, "MARKER_MISSING") in _pairs(specimen)


@pytest.mark.parametrize("level", ["row", "entry", "file", "root"])
@pytest.mark.parametrize("key", MARKER_KEYS)
def test_t3_each_level_is_independent(specimen, level, key):
    _change(specimen, "worker_pay", level, key, ABSENT)
    named = {"row": "RECORD", "entry": "TABLE", "file": "FILE", "root": "RELEASE"}
    found = {reason for _rule, reason in _marker_pairs(specimen) if "MISSING" in reason}
    assert found == {"MARKER_MISSING", "MARKER_MISSING_" + named[level]}


@pytest.mark.parametrize("level", ["entry", "root"])
@pytest.mark.parametrize("key", MARKER_KEYS)
@pytest.mark.parametrize("value", [None, "", " ", 7, [], {}])
def test_t3_metadata_requires_text(specimen, level, key, value):
    _change(specimen, "worker_pay", level, key, value)
    assert (RULE, "MARKER_MISSING") in _pairs(specimen)


@pytest.mark.parametrize("level", ["entry", "file", "root"])
@pytest.mark.parametrize("value", ["v1", "vabcde"])
def test_t3_metadata_version_pattern(specimen, level, value):
    _change(specimen, "worker_pay", level, "generator_version", value)
    assert (RULE, "MARKER_MISSING") in _pairs(specimen)


@pytest.mark.parametrize("name", sorted(SIMULATED))
@pytest.mark.parametrize("level", ["entry", "file"])
@pytest.mark.parametrize("key", MARKER_KEYS)
@pytest.mark.parametrize("value", [ABSENT, "", " "], ids=["absent", "null", "blank"])
def test_t3_simulated_metadata_is_independent(specimen, name, level, key, value):
    _change(specimen, name, level, key, value)
    assert (RULE, "MARKER_MISSING") in _pairs(specimen)


def test_t3_non_utf8_footer_refused(specimen):
    _file(specimen, "worker_pay", metadata={**WORLD, "generator_version": b"\xff"})
    try:
        pairs = _pairs(specimen)
    except UnicodeError:
        pairs = {("unhandled", "UnicodeError")}
    assert (RULE, "MARKER_MISSING") in pairs


@pytest.mark.parametrize("key", MARKER_KEYS)
def test_t3_empty_table_requires_marker_columns(specimen, key):
    path = specimen / "tables" / "worker_pay.parquet"
    header, _, _ = read_table(path)
    _file(
        specimen,
        "worker_pay",
        rows=[],
        columns=tuple(column for column in header if column != key),
    )
    found = {reason for _rule, reason in _marker_pairs(specimen) if "MISSING" in reason}
    assert found == {"MARKER_MISSING", "MARKER_MISSING_RECORD"}


@pytest.mark.parametrize("level", ["row", "entry", "file", "root"])
def test_t4_differing_level(specimen, level):
    _change(specimen, "worker_pay", level, "generator_version", "vb")
    assert (RULE, "MARKER_DIFFERS") in _pairs(specimen)


def test_t4_every_row_is_checked(specimen):
    row = _row("worker_pay")
    second = {**row, "unit_id": "unit-beta", "generator_version": "vb"}
    _file(specimen, "worker_pay", rows=[row, second], columns=tuple(row))
    assert (RULE, "MARKER_DIFFERS") in _pairs(specimen)


@pytest.mark.parametrize(
    "key,value",
    [
        ("origin", "simulated"),
        ("generator_name", "mobility"),
        ("origin", "unknown"),
        ("generator_name", "unknown"),
    ],
)
def test_t4_wrong_pair(specimen, key, value):
    _change(specimen, "worker_pay", "entry", key, value)
    assert (RULE, "MARKER_DIFFERS") in _pairs(specimen)


def test_t4_one_version_per_generator(specimen):
    row = {**_row("worker_pay"), "generator_version": "vb"}
    _file(
        specimen,
        "worker_pay",
        rows=[row],
        columns=tuple(row),
        metadata={**WORLD, "generator_version": "vb"},
    )
    _change(specimen, "worker_pay", "entry", "generator_version", "vb")
    assert (RULE, "MARKER_DIFFERS") in _pairs(specimen)


def test_t4_consistent_wrong_pair_is_not_a_generator(specimen):
    bad = {**WORLD, "origin": "simulated"}
    for name in TABLES:
        header, rows, _ = read_table(specimen / "tables" / (name + ".parquet"))
        _file(
            specimen,
            name,
            rows=[{**row, **bad} for row in rows],
            columns=header,
            metadata=bad,
        )
    document = _manifest(specimen)
    for item in document["tables"]:
        if item["name"] in PROTECTED:
            item.update(bad)
    _save(specimen, document)
    assert (RULE, "MARKER_DIFFERS") in _pairs(specimen)


@pytest.mark.parametrize("kind", ["protected", "public_only"])
@pytest.mark.parametrize("level", ["row", "entry", "file"])
@pytest.mark.parametrize("key", MARKER_KEYS)
def test_t5_public_marker_refused(tmp_path, specimen, public_source, kind, level, key):
    release = (
        specimen
        if kind == "protected"
        else shutil.copytree(public_source, tmp_path / "public")
    )
    if level == "row":
        header, rows, _ = read_table(
            release / "tables" / "pub_register_company.parquet"
        )
        _file(
            release,
            "pub_register_company",
            rows=[{**row, key: WORLD[key]} for row in rows],
            columns=(*header, key),
        )
    else:
        _change(release, "pub_register_company", level, key, WORLD[key])
    assert (RULE, "MARKER_ON_PUBLIC") in _pairs(release)


@pytest.mark.parametrize("key", MARKER_KEYS)
@pytest.mark.parametrize("value", ["synthetic", None, ""])
def test_t5_public_root_refused(tmp_path, public_source, key, value):
    release = shutil.copytree(public_source, tmp_path / "public")
    _change(release, "pub_register_company", "root", key, value)
    assert (RULE, "MARKER_ON_PUBLIC") in _pairs(release)


def test_t6_least_real_root(specimen):
    assert _marker_pairs(specimen) == set()
    document = _manifest(specimen)
    document.update(WORLD)
    _save(specimen, document)
    assert (RULE, "MARKER_DIFFERS") in _pairs(specimen)


def test_t6_synthetic_only_root(specimen):
    document = _manifest(specimen)
    document["tables"] = [
        item for item in document["tables"] if item["name"] not in SIMULATED
    ]
    for name in SIMULATED:
        (specimen / "tables" / (name + ".parquet")).unlink()
    document.update(WORLD)
    _save(specimen, document)
    assert _marker_pairs(specimen) == set()


@pytest.mark.parametrize("name", TABLES)
def test_t7_fourth_column_stays_closed(specimen, name):
    path = specimen / "tables" / (name + ".parquet")
    header, _, _ = read_table(path)
    _file(specimen, name, columns=(*header, "fourth_marker"))
    assert ("DAT-71", "COLUMN_NOT_ALLOWED") in _pairs(specimen)


@pytest.mark.parametrize("name", TABLES)
def test_t8_marker_is_never_a_key_or_dimension(name):
    assert set(MARKER_KEYS).isdisjoint(KEYS[name])
    assert REGISTRY[name].key == KEYS[name]
    row = _row(name)

    def pairs(rows):
        tally = Tally()
        _columns(
            name,
            rows,
            tuple(rows[0]),
            ReleaseDependencies(
                register_numbers=frozenset({"invented-register-token"})
            ),
            tally,
        )
        return {(entry.rule_id, entry.reason) for entry in tally.entries()}

    bare = {key: value for key, value in row.items() if key not in MARKER_KEYS}
    assert ("DAT-75", "DUPLICATE_KEY") in pairs((bare, bare))
    assert ("DAT-75", "DUPLICATE_KEY") in pairs((row, {**row, "origin": "simulated"}))
    assert pairs((row,)) - {("DAT-71", "MISSING_COLUMN")} == pairs((bare,)) - {
        ("DAT-71", "MISSING_COLUMN")
    }


@pytest.mark.parametrize(
    "column,reason",
    [
        ("sex", "SEX_OR_GENDER_COLUMN"),
        ("gender", "SEX_OR_GENDER_COLUMN"),
        ("nationality_group", "NATIONALITY_COLUMN"),
        ("person_id", "FORBIDDEN_IDENTIFIER_COLUMN"),
    ],
)
def test_t8_forbidden_columns_unchanged(column, reason):
    from eii_custodian.conformance.release_checks import COUNT_FIELDS

    assert set(MARKER_KEYS).isdisjoint(COUNT_FIELDS)
    row = {**_row("worker_pay"), column: "invented"}
    bare = {key: value for key, value in row.items() if key not in MARKER_KEYS}
    results = []
    for data in (row, bare):
        tally = Tally()
        _columns("worker_pay", (data,), tuple(data), ReleaseDependencies(), tally)
        results.append({entry.reason for entry in tally.entries()} - {"MISSING_COLUMN"})
    assert results[0] == results[1]
    assert reason in results[0]


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("none", None),
        ("zero", "OMISSION_AS_ZERO"),
        ("mixed", "MIXED_SEGMENT_STATUS"),
        ("split", "WITHHELD_SPLIT"),
    ],
)
def test_t8_withheld_splits_and_totals_unchanged(fault, reason):
    from eii_custodian.conformance.release import _presence, _splits

    rows = _group("withheld")
    split = {
        key: value
        for key, value in rows[0].items()
        if key not in {"segment", "estimate", "low", "high"}
    } | {"split_kind": "gender", "split_value": "female", "count": ""}
    if fault == "zero":
        rows[-1]["estimate"] = "0"
    elif fault == "mixed":
        rows[-1].update(
            status="published",
            estimate="2",
            low="1",
            high="3",
            suppression_reason_code="",
        )
    elif fault == "split":
        split["count"] = "4"
    results = []
    for marks in ({}, MOVE):
        tally = Tally()
        parents = _presence(tuple({**row, **marks} for row in rows), tally)
        _splits(({**split, **marks},), tally, ("unit_id",), parents)
        results.append({entry.reason for entry in tally.entries()})
    assert results[0] == results[1]
    assert (not results[0]) if reason is None else (reason in results[0])


@settings(max_examples=16, derandomize=True)
@given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=4))
@example("abcd")
def test_t8_versions_are_labels_not_numeric_dimensions(letters):
    from eii_custodian.conformance.marker import check_level

    tally = Tally()
    marks = {**WORLD, "generator_version": "v" + letters}
    check_level(
        tally, "employment.v1", marks, None, RULE, "MARKER_MISSING", level="record"
    )
    assert not tally.entries()


def test_t2_null_defence_in_depth(specimen):
    """Either the marker guard or the existing null guard independently refuses."""
    _change(specimen, "worker_pay", "row", "origin", "")
    pairs = _pairs(specimen)
    assert pairs & {(RULE, "MARKER_MISSING"), ("DAT-75", "NULL_COLUMN")}


@pytest.mark.parametrize("kind", ["protected", "public_only"])
@pytest.mark.parametrize("key", MARKER_KEYS)
@pytest.mark.parametrize("fault", ["value", "unrelated"])
def test_t5_public_marker_cannot_hide_in_undecodable_footer(
    tmp_path, specimen, public_source, kind, key, fault
):
    release = (
        specimen
        if kind == "protected"
        else shutil.copytree(public_source, tmp_path / "public")
    )
    metadata = (
        {key: b"\xff"} if fault == "value" else {key: WORLD[key], "unrelated": b"\xff"}
    )
    _file(release, "pub_register_company", metadata=metadata)
    try:
        pairs = _pairs(release)
    except UnicodeError:
        pairs = {("unhandled", "UnicodeError")}
    assert (RULE, "MARKER_ON_PUBLIC") in pairs


def test_t3_unmarked_undecodable_footer_is_still_refused(specimen):
    _file(specimen, "pub_register_company", metadata={"unrelated": b"\xff"})
    try:
        pairs = _pairs(specimen)
    except UnicodeError:
        pairs = {("unhandled", "UnicodeError")}
    assert ("DAT-82", "PARQUET_UNREADABLE") in pairs
    assert (RULE, "MARKER_ON_PUBLIC") not in pairs


def test_t3_raw_metadata_decoder_keeps_strict_default(specimen):
    _file(specimen, "worker_pay", metadata={**WORLD, "generator_version": b"\xff"})
    try:
        value = parquet_kv(specimen / "tables" / "worker_pay.parquet")
    except UnicodeError:
        value = None
    assert value is None


def test_t1_shared_protected_specimen_carries_the_marker(tmp_path):
    """The older files' shared protected specimen holds the marker at each level."""
    release = write_release(
        tmp_path / "shared",
        "protected",
        _protected_tables(),
        window_period="2026-01/2026-02",
        complete=True,
    )
    report = check_release(
        release,
        ReleaseDependencies(register_numbers=frozenset({COMPANY_A, COMPANY_B})),
    )
    assert {entry.reason for entry in report.entries} == set(), report.text()
    document = _manifest(release)
    assert {key: document[key] for key in MARKER_KEYS} == root_markers(
        "protected", _protected_tables()
    )
    for name in TABLES:
        marks = table_markers(name)
        item = _entry(document, name)
        assert {key: item[key] for key in MARKER_KEYS} == marks
        path = release / "tables" / (name + ".parquet")
        footer = parquet_kv(path)
        assert {key: footer[key] for key in MARKER_KEYS} == marks
        _header, rows, _ = read_table(path)
        assert rows
        for row in rows:
            assert {key: row[key] for key in MARKER_KEYS} == marks


def test_t1_blank_fits_every_patterned_never_null_column():
    """A patterned never-null column gets a fitting blank, named when it does not."""
    for table_name, table in REGISTRY.items():
        for column in table.columns:
            if not column.pattern or column.null != "never":
                continue
            value = _blank(column)
            assert re.fullmatch(column.pattern, value) is not None, (
                table_name,
                column.name,
                value,
            )


@pytest.mark.parametrize(
    "helper",
    ["shared", "complete", "partial"],
)
def test_t2_protected_helper_has_no_marker_reason(tmp_path, helper):
    """A protected specimen without a planted marker fault has no marker reason."""
    if helper == "shared":
        tables = _protected_tables()
        deps = ReleaseDependencies(register_numbers=frozenset({COMPANY_A, COMPANY_B}))
        window = "2026-01/2026-02"
    elif helper == "complete":
        tables = {}
        deps = None
        window = None
    else:
        tables = {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "band_from": "ALL",
                    "band_to": "ALL",
                    "earner_count": "2",
                }
            ]
        }
        deps = None
        window = None
    release = write_release(
        tmp_path / helper,
        "protected",
        tables,
        window_period=window,
        complete=True,
    )
    report = check_release(release, deps)
    reasons = {
        entry.reason
        for entry in report.entries
        if entry.rule_id == RULE
        or entry.reason in {"MARKER_MISSING", "MARKER_DIFFERS", "MARKER_ON_PUBLIC"}
    }
    assert reasons == set(), report.text()
