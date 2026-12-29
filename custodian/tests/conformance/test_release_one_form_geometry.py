"""DAT-82 on the public writer's files, before any repair or re-encoding."""

import json
from dataclasses import replace

import duckdb
import public_release_fixture as fixture
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from release_builders import _chain_lineage, release_pairs
from shapely.geometry import MultiPolygon, Point, box

from eii_core.manifest import ColumnSpec, canonical_json, schema_document
from eii_custodian.conformance.readers import parquet_footer
from eii_custodian.conformance.release_pass import geometry_metadata
from eii_custodian.conformance.tally import Tally
from eii_custodian.release import public_only
from eii_product.store import loader, release_check

_POINT = "pub_health_centre"
_AREA = "pub_parcel"
_EMPTY = "pub_zoning"


def _tables(*, empty=True):
    tables = {table.name: table for table in fixture.fixture_tables()}
    point, area = tables[_POINT], tables[_AREA]
    first = box(3, 5, 4, 6)
    second = MultiPolygon([box(-4, 9, -2, 10), box(7, 1, 8, 3)])
    shapes = (
        replace(
            point,
            rows=(
                {
                    **point.rows[0],
                    "feature_kind": "centre",
                    "period": None,
                    "geometry": Point(1.25, -2.5).wkb,
                },
            ),
        ),
        replace(
            area,
            rows=tuple(
                {**area.rows[0], "feature_key": key, "geometry": shape.wkb}
                for key, shape in (
                    ("invented-first", first),
                    ("invented-second", second),
                )
            ),
        ),
    )
    if empty:
        shapes += (replace(tables[_EMPTY], rows=()),)
    registry = tables["source_registry"]
    source = {**registry.rows[0], "kind": "public_dataset", "public_splits": None}
    lineage = tables["fact_lineage"]
    links = []
    for table in (*shapes, registry, lineage):
        link = {key: value or None for key, value in _chain_lineage(table.name).items()}
        links.append({**link, "source_id": fixture.SOURCE_ID})
    return (
        *shapes,
        replace(registry, rows=(source,)),
        replace(lineage, rows=tuple(links)),
    )


def _write(folder, tables):
    return public_only.write_public_only(
        folder, fixture._scalars(), fixture._manifest_sources(), tables
    )


def _file(folder, name):
    return folder / "tables" / f"{name}.parquet"


def _geo(path):
    footer = parquet_footer(path)
    assert footer is not None
    entries = [json.loads(value) for key, value in footer if key == "geo"]
    assert len(entries) == 1
    return entries[0]


def test_t4_writer_meets_both_rules_and_reports_the_whole_file(tmp_path):
    _write(tmp_path, _tables())
    pairs = release_pairs(tmp_path)
    assert not {pair for pair in pairs if pair[0] == "DAT-82"}
    for name, spec in (
        (_POINT, {"geometry_types": ["Point"], "bbox": [1.25, -2.5, 1.25, -2.5]}),
        (
            _AREA,
            {"geometry_types": ["Polygon", "MultiPolygon"], "bbox": [-4, 1, 8, 10]},
        ),
        (_EMPTY, {"geometry_types": []}),
    ):
        assert _geo(_file(tmp_path, name)) == {
            "version": "1.1.0",
            "primary_column": "geometry",
            "columns": {"geometry": {"encoding": "WKB", **spec}},
        }


def _reasons(geo):
    tally = Tally()
    geometry_metadata(_POINT, {"geo": json.dumps(geo)}, tally)
    return [(entry.rule_id, entry.reason) for entry in tally.entries()]


@pytest.mark.parametrize("change", ["version", "column", "encoding", "crs"])
def test_t5_bad_geometry_metadata(tmp_path, change):
    _write(tmp_path, _tables())
    geo = _geo(_file(tmp_path, _POINT))
    assert _reasons(geo) == []
    column = geo["columns"]["geometry"]
    if change == "version":
        geo["version"] = "1.0.0"
    elif change == "column":
        del geo["columns"]["geometry"]
    elif change == "encoding":
        column["encoding"] = "point"
    else:
        column["crs"] = {"id": {"authority": "EPSG", "code": 3857}}
    assert _reasons(geo) == [("DAT-82", "GEOMETRY_ENCODING")]


def _old_copy(connection, quoted, path, schema_text, columns):
    """Use the original DuckDB COPY options, including the engine default for geo."""
    connection.execute(public_only._copy_sql(quoted, path, schema_text))


def _loaded(folder, tables):
    checked = release_check.check_release(folder)
    assert checked.schemas == {table.name: table.columns for table in tables}
    staged = loader._stage_embedded(checked, folder.parent / (folder.name + ".duckdb"))
    rows = {}
    for table in tables:
        name = table.name
        rows[name] = loader._parquet_rows(_file(folder, name), checked.schemas[name])
        assert rows[name] == table.rows
        expected = tuple(
            {
                key: value.hex().upper() if isinstance(value, bytes) else value
                for key, value in row.items()
            }
            for row in table.rows
        )
        assert staged[name] == expected
    return rows


def test_t6_loader_and_embedded_store_preserve_rows(tmp_path, monkeypatch):
    # A legacy file needs at least one shape for DuckDB to emit the geo key.
    tables = _tables(empty=False)
    old, new = tmp_path / "old", tmp_path / "new"
    with monkeypatch.context() as patch:
        # Before the shared copy step existed, the writer already used this default.
        patch.setattr(public_only, "_copy_table", _old_copy, raising=False)
        _write(old, tables)
    _write(new, tables)
    for name in (_POINT, _AREA):
        assert _geo(_file(old, name))["version"] == "1.0.0"
        assert _geo(_file(new, name))["version"] == "1.1.0"
    assert ("DAT-82", "GEOMETRY_ENCODING") in release_pairs(old)
    assert _loaded(old, tables) == _loaded(new, tables)


def test_t7_repeatable_files_preserve_raw_wkb(tmp_path):
    tables = _tables()
    first, second = tmp_path / "first", tmp_path / "second"
    assert _write(first, tables) == _write(second, tables)
    assert (first / "manifest.json").read_bytes() == (
        second / "manifest.json"
    ).read_bytes()
    with duckdb.connect() as reader:
        reader.execute("SET enable_geoparquet_conversion=false")
        for table in tables:
            path = _file(first, table.name)
            other = _file(second, table.name)
            assert path.read_bytes() == other.read_bytes()
            assert parquet_footer(path) == parquet_footer(other)
            if table.name in {_POINT, _AREA, _EMPTY}:
                assert _geo(path)["version"] == "1.1.0"
                physical = reader.execute(
                    "SELECT type, logical_type FROM parquet_schema(?) WHERE name='geometry'",
                    [str(path)],
                ).fetchall()
                assert physical == [("BYTE_ARRAY", None)]
                assert reader.execute(
                    "SELECT geometry FROM read_parquet(?)", [str(path)]
                ).fetchall() == [(row["geometry"],) for row in table.rows]


def test_t4_spool_keeps_null_only_and_populated_geometry_columns(tmp_path):
    columns = (
        ColumnSpec("site", "geometry", False, "Point", 4326),
        ColumnSpec("outline", "geometry", True, "Geometry", 4326),
    )
    spool = tmp_path / "rows.ndjson"
    spool.write_text(
        json.dumps({"site": Point(7.5, -3).wkb_hex, "outline": None}) + "\n"
    )
    path = tmp_path / "shapes.parquet"
    public_only.write_parquet_from_spool(
        path, "shapes", columns, spool, canonical_json(schema_document(columns))
    )
    assert _geo(path) == {
        "version": "1.1.0",
        "primary_column": "site",
        "columns": {
            "site": {
                "encoding": "WKB",
                "geometry_types": ["Point"],
                "bbox": [7.5, -3, 7.5, -3],
            },
            "outline": {"encoding": "WKB", "geometry_types": []},
        },
    }
    assert loader._parquet_rows(path, columns) == (
        {"site": Point(7.5, -3).wkb, "outline": None},
    )


def test_t4_missing_engine_metadata_for_a_populated_column_refuses(
    tmp_path, monkeypatch
):
    original = public_only._copy_sql

    def no_geo(*args, **kwargs):
        extra = kwargs.get("extra", "")
        kwargs["extra"] = (extra + ", " if extra else "") + "GEOPARQUET_VERSION 'NONE'"
        return original(*args, **kwargs)

    monkeypatch.setattr(public_only, "_copy_sql", no_geo)
    with pytest.raises(public_only.WriterRefusal, match=r"^column_mismatch$"):
        _write(tmp_path, _tables())
    assert not (tmp_path / "tables").exists()


@settings(max_examples=16, deadline=None)
@example(points=[(0, 0), (-180, 90), (180, -90)])
@given(
    points=st.lists(
        st.tuples(st.integers(-180, 180), st.integers(-90, 90)), min_size=1, max_size=12
    )
)
def test_t7_only_the_geo_version_changes(tmp_path_factory, points):
    columns = (
        ColumnSpec("text", "string", False),
        ColumnSpec("g", "geometry", False, "Point", 4326),
    )
    schema = canonical_json(schema_document(columns))
    label = '{"version":"1.0.0","primary_column":"g"}' + schema
    rows = tuple({"text": label, "g": Point(x, y).wkb} for x, y in points)
    path = tmp_path_factory.mktemp("points") / "points.parquet"
    public_only._write_parquet(
        path, public_only.TableWrite("points", columns, rows), schema
    )
    xs, ys = zip(*points, strict=True)
    assert _geo(path) == {
        "version": "1.1.0",
        "primary_column": "g",
        "columns": {
            "g": {
                "encoding": "WKB",
                "geometry_types": ["Point"],
                "bbox": [min(xs), min(ys), max(xs), max(ys)],
            },
        },
    }
    assert loader._parquet_rows(path, columns) == rows
