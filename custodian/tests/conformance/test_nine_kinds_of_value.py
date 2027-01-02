"""Decision 0291 I01. A protected specimen, never a privacy engine output."""

import hashlib
import json
import shutil
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from builders import write_parquet, write_release
from hypothesis import example, given, settings
from nine_values import (
    CASES,
    DRAWN,
    KINDS,
    NAMED,
    PUBLIC,
    assert_exact,
    examples,
    public_tables,
    stored_rows,
    table_write,
    text_rows,
    whole_row,
    write_public,
)
from release_builders import column_types, release_pairs
from shapely import from_wkb, transform
from test_origin_marker_release import _entry, _file, _manifest, _save
from test_review_release import _group

from eii_core.manifest import canonical_json, schema_document
from eii_custodian.conformance.readers import (
    ParquetReader,
    parquet_kv,
    read_table,
    sha256_file,
)
from eii_custodian.conformance.release_tables import REGISTRY
from eii_custodian.conformance.release_tables import (
    schema_document as checker_document,
)
from eii_custodian.release.public_only import _write_parquet
from eii_product.store import loader
from eii_product.store.release_check import check_release as check_public


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    return write_release(
        tmp_path_factory.mktemp("protected-values"),
        "protected",
        {"presence_count": _group("withheld")},
        complete=True,
    )


def _has_geometry(name):
    return any(column.logical == "geometry" for column in REGISTRY[name].columns)


def _polygon_specimen(name, source, target, version="1.1.0"):
    """Separate specimen with a stated footer version (see test_t2_public_footer).

    The builders' default geometry metadata describes a Point. Declare the Polygon
    explicitly and carry the writer's actual WKB and every other cell across.
    """
    header, rows, _ = read_table(source)
    geo = {
        "version": version,
        "primary_column": "geometry",
        "columns": {"geometry": {"encoding": "WKB", "geometry_types": ["Polygon"]}},
    }
    write_parquet(
        target,
        header,
        list(rows),
        column_types(name, header, list(rows)),
        geoparquet=False,
        metadata={"geo": json.dumps(geo)},
    )


def _join(specimen, public):
    """Put the original Public files into the protected specimen."""
    document = _manifest(specimen)
    for item in _manifest(public)["tables"]:
        name = item["name"]
        if name in {"fact_lineage", "source_registry"}:
            continue
        dest = _entry(document, name)
        source, target = public / item["file"], specimen / dest["file"]
        if _has_geometry(name):
            _polygon_specimen(name, source, target)
        else:
            shutil.copyfile(source, target)
        dest.update(sha256=sha256_file(target), row_count=item["row_count"])
    _save(specimen, document)


def _write(root, template, rows):
    public = root / "public"
    write_public(public, rows)
    specimen = shutil.copytree(template, root / "specimen")
    _file(specimen, "presence_count", rows=text_rows(rows["withheld"]))
    _join(specimen, public)
    return specimen, public


def _read(specimen, table, reader=None):
    header, rows, _ = read_table(specimen / "tables" / f"{table}.parquet", reader)
    assert header == tuple(col.name for col in REGISTRY[table].columns)
    return list(rows)


@pytest.fixture(scope="module")
def written(tmp_path_factory, template):
    rows = examples()
    specimen, public = _write(tmp_path_factory.mktemp("nine"), template, rows)
    return specimen, public, rows


def _table_rows(rows, kind):
    if kind == "withheld":
        return rows[kind]
    return public_tables(rows)[CASES[kind].table]


def _compare(specimen, public, rows, kind, reader=None):
    table = CASES[kind].table
    expected = text_rows(_table_rows(rows, kind))
    assert_exact(_read(specimen, table, reader), expected)
    if kind in PUBLIC:
        assert_exact(_read(public, table, reader), expected)
    return kind


@pytest.mark.parametrize("kind", CASES)
def test_t2_round_trip(written, kind):
    _compare(*written, kind)


def test_t2_compares_all_nine(written):
    with ParquetReader() as reader:
        compared = {_compare(*written, kind, reader) for kind in CASES}
    assert compared == {
        "single",
        "range",
        "text",
        "class",
        "shape",
        "series",
        "withheld",
        "missing",
        "zero",
    }


def test_t2_complete_specimen(written):
    specimen, _, _ = written
    assert release_pairs(specimen) == set()
    assert _read(specimen, "pub_accident_zone")[0]["accident_count"] == ""
    assert _read(specimen, "pub_accident_zone")[1]["accident_count"] == "0"


def test_t6_registry():
    rows = examples()
    assert len(KINDS.strip().splitlines()) == len(CASES) == 9
    assert rows.keys() == CASES.keys()
    for kind, case in CASES.items():
        table = REGISTRY[case.table]
        assert table.release_class == case.release_class
        columns = {column.name for column in table.columns}
        for field in (case.value, case.state, case.unit, case.place, case.period):
            if field not in {"=required", "=count", "=text", "=category", "=degrees"}:
                assert set(field.split(",")) <= columns, (kind, field)
        for row in rows[kind]:
            assert set(row) == columns


def test_t6_case_names_its_columns():
    """The filling hides no column that a case forgets, and none that it invents."""
    rows = examples()
    assert NAMED.keys() == {CASES[kind].table for kind in PUBLIC}
    for kind in PUBLIC:
        table = CASES[kind].table
        case = {key: rows[kind][0][key] for key in NAMED[table]}
        assert whole_row(table, case) == rows[kind][0]
        for key in case:
            forgotten = {name: value for name, value in case.items() if name != key}
            with pytest.raises(ValueError, match=rf"missing \['{key}'\] unknown \[\]"):
                whole_row(table, forgotten)
        with pytest.raises(ValueError, match=r"missing \[\] unknown \['invented'\]"):
            whole_row(table, {**case, "invented": None})


@settings(deadline=None)
@example(rows=examples())
@given(rows=DRAWN)
def test_t3_drawn_round_trip(template, tmp_path_factory, rows):
    with TemporaryDirectory(dir=tmp_path_factory.getbasetemp()) as work:
        specimen, public = _write(Path(work), template, rows)
        assert release_pairs(specimen) == set()
        stored = loader._stage_embedded(
            check_public(public), Path(work) / "values.duckdb"
        )
        with ParquetReader() as reader:
            for kind, case in CASES.items():
                _compare(specimen, public, rows, kind, reader)
                if kind in PUBLIC:
                    assert_exact(
                        stored[case.table], stored_rows(_table_rows(rows, kind))
                    )


def test_t2_public_footer(written, tmp_path):
    """Unmodified writer output reads exactly and meets the 1.1 footer rule.

    The same table under the old footer version is still refused.
    """
    specimen, public, rows = written
    other = shutil.copytree(specimen, tmp_path / "writer-footer")
    document = _manifest(other)
    item = _entry(document, "pub_parcel")
    path = public / item["file"]
    geo = json.loads(parquet_kv(path)["geo"])
    assert geo["version"] == "1.1.0"
    assert geo["columns"]["geometry"]["encoding"] == "WKB"
    target = other / item["file"]
    shutil.copyfile(path, target)
    item["sha256"] = sha256_file(path)
    _save(other, document)
    assert_exact(_read(other, "pub_parcel"), text_rows(rows["shape"]))
    assert release_pairs(other) == set()
    _polygon_specimen("pub_parcel", path, target, version="1.0.0")
    item["sha256"] = sha256_file(target)
    _save(other, document)
    assert_exact(_read(other, "pub_parcel"), text_rows(rows["shape"]))
    assert release_pairs(other) == {("DAT-82", "GEOMETRY_ENCODING")}


def test_t2_schema_encodings(written, tmp_path):
    """Writer and checker hash one schema document; the old wrapped form is refused."""
    specimen, public, _ = written
    other = shutil.copytree(specimen, tmp_path / "writer-schema")
    document = _manifest(other)
    # A table with a geometry is written anew for the specimen. This one is copied.
    table = next(name for name in public_tables(examples()) if not _has_geometry(name))
    target = _entry(document, table)
    source = _entry(_manifest(public), table)
    assert source["sha256"] == target["sha256"]
    assert source["schema_sha256"] == target["schema_sha256"]
    wrapped = canonical_json({"columns": checker_document(REGISTRY[table])})
    target["schema_sha256"] = hashlib.sha256(wrapped.encode("utf-8")).hexdigest()
    _save(other, document)
    assert release_pairs(other) == {("DAT-82", "SCHEMA_SHA")}


def _replace_public(public, name, rows):
    """Plant *after* writer validation and bind the altered bytes, never stale hashes."""
    document = _manifest(public)
    item = _entry(document, name)
    path = public / item["file"]
    table = table_write(name, rows)
    _write_parquet(path, table, canonical_json(schema_document(table.columns)))
    item.update(row_count=len(rows), sha256=sha256_file(path))
    _save(public, document)


def _fault(written, tmp_path, kind, change, reasons):
    """Check the clean control, the exact damage, and every independent refusal."""
    clean, public, rows = written
    table = CASES[kind].table
    _compare(*written, kind)
    before = _table_rows(rows, kind)
    after = deepcopy(before)
    change(after)
    specimen = shutil.copytree(clean, tmp_path / "changed")
    if kind == "withheld":
        _file(specimen, table, rows=text_rows(after))
    else:
        altered = shutil.copytree(public, tmp_path / "public")
        _replace_public(altered, table, after)
        _join(specimen, altered)
        stored = loader._stage_embedded(
            check_public(altered), tmp_path / "changed.duckdb"
        )
        assert_exact(stored[table], stored_rows(after))
        assert list(stored[table]) != stored_rows(before)
    assert release_pairs(specimen) == reasons
    observed = _read(specimen, table)
    assert_exact(observed, text_rows(after))
    assert observed != text_rows(before)


def test_t4_middle_for_range(written, tmp_path):
    def midpoint(rows):
        (row,) = rows
        middle = (row["guide_price_low"] + row["guide_price_high"]) / 2
        assert middle == Decimal("35.12")
        row.update(guide_price=middle, guide_price_low=None, guide_price_high=None)

    _fault(written, tmp_path, "range", midpoint, set())


def test_t4_zero_for_missing(written, tmp_path):
    def zero(rows):
        assert rows[0]["coverage_key"] == "geography_missing"
        rows[0]["accident_count"] = 0

    _fault(written, tmp_path, "missing", zero, set())


@pytest.mark.parametrize(
    "change,reasons",
    [
        pytest.param(
            lambda rows: rows.pop(), {("DAT-138", "SEGMENT_MISSING")}, id="one-segment"
        ),
        pytest.param(list.clear, set(), id="whole-group"),
        pytest.param(
            lambda rows: rows[0].update(status=None, suppression_reason_code=None),
            {
                ("DAT-75", "NULL_COLUMN"),
                ("DAT-138", "MIXED_SEGMENT_STATUS"),
                ("DAT-138", "STATUS_VALUE"),
            },
            id="lost-state-and-reason",
        ),
    ],
)
def test_t4_missing_for_withheld(written, tmp_path, change, reasons):
    _fault(written, tmp_path, "withheld", change, reasons)


def _withhold_zero(rows):
    for row in rows:
        row.update(
            status="withheld",
            estimate=None,
            low=None,
            high=None,
            suppression_reason_code="BELOW_PANEL_MINIMUM",
        )


def _swap_ends(rows):
    (row,) = rows
    row["guide_price_low"], row["guide_price_high"] = (
        row["guide_price_high"],
        row["guide_price_low"],
    )


def _swap_periods(rows):
    left, right = rows[:2]
    left["period"], right["period"] = right["period"], left["period"]


def _swap_axes(rows):
    (row,) = rows
    row["geometry"] = transform(from_wkb(row["geometry"]), lambda xy: xy[:, ::-1]).wkb


WITH_FIGURE = {("DAT-138", "WITHHELD_VALUE"), ("DAT-138", "WITHHELD_PRESENCE")}


@pytest.mark.parametrize(
    "kind,change,reasons",
    [
        pytest.param("range", _swap_ends, set(), id="reversed"),
        pytest.param(
            "range", lambda r: r[0].update(guide_price_high=None), set(), id="one-end"
        ),
        pytest.param(
            "withheld",
            lambda r: r[0].update(estimate=7),
            WITH_FIGURE,
            id="figure-withheld",
        ),
        pytest.param(
            "withheld",
            lambda r: r[0].update(estimate=0),
            WITH_FIGURE | {("DAT-07", "OMISSION_AS_ZERO")},
            id="zero-withheld",
        ),
        pytest.param("withheld", _withhold_zero, set(), id="published-zero-lost"),
        pytest.param("series", lambda r: r.pop(1), set(), id="lost-period"),
        pytest.param(
            "series",
            lambda r: r.insert(1, r[1].copy()),
            {("DAT-75", "DUPLICATE_KEY")},
            id="double-period",
        ),
        pytest.param("series", _swap_periods, set(), id="swapped-periods"),
        pytest.param(
            "text",
            lambda r: r[0].update(name_ar=r[0]["name_ar"].splitlines()[0]),
            set(),
            id="line-break",
        ),
        pytest.param("shape", _swap_axes, set(), id="axes"),
    ],
)
def test_t5_mixups(written, tmp_path, kind, change, reasons):
    if change is _withhold_zero:
        # Withholding a whole published zero group is different from leaving a
        # zero next to "withheld". Both forms are structurally valid on their own.
        clean, public, rows = written
        clean = shutil.copytree(clean, tmp_path / "published")
        rows = deepcopy(rows)
        for row in rows["withheld"]:
            row.update(
                status="published",
                estimate=0,
                low=0,
                high=0,
                suppression_reason_code=None,
            )
        _file(clean, "presence_count", rows=text_rows(rows["withheld"]))
        assert release_pairs(clean) == set()
        written = clean, public, rows
    _fault(written, tmp_path, kind, change, reasons)
