"""The public_only writer, on invented rows, and each refusal."""

from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_core.manifest import (
    CATALOGUE,
    ColumnSpec,
    by_name,
    canonical_json,
    release_hash,
    schema_document,
    schema_hash,
)
from eii_core.reasons import reason
from eii_core.source_chain import (
    SOURCE_KEYS,
    ChainTable,
    SourceChainRefusal,
    require_public_chain,
)
from eii_custodian.release import public_only
from eii_custodian.release.public_only import (
    RowSpool,
    TableWrite,
    WriterRefusal,
    _copy_table,
    _create_table_sql,
    _utc_statement,
    _write_parquet,
    _write_spooled_parquet,
    write_parquet_from_spool,
    write_public_only,
)

_COLUMNS = (
    ColumnSpec("period", "string", False),
    ColumnSpec("indicator", "string", False),
    ColumnSpec("value", "decimal(18,4)", False),
    ColumnSpec("unit", "string", False),
    ColumnSpec("source_id", "string", False),
)


@pytest.mark.parametrize(
    "figures",
    [
        (1, 2, None),
        (None, 2, None),
        (None, None, 3),
        (None, None, None),
        (None, 3, 2),
        pytest.param((None, 2, 2), id="equal"),
        pytest.param((1, None, 3), id="single-upper"),
        pytest.param((1, 2, 3), id="single-range"),
    ],
)
def test_land_price_writer_refuses_invalid_forms(figures) -> None:
    columns = tuple(
        ColumnSpec(name, "decimal(12,2)", True)
        for name in ("guide_price", "guide_price_low", "guide_price_high")
    )
    row = dict(zip((column.name for column in columns), figures, strict=True))
    with pytest.raises(WriterRefusal, match=r"^guide_price_form_invalid$"):
        public_only._refuse_table(TableWrite("pub_land_price", columns, (row,)))


@pytest.mark.parametrize("figures", [(1, None, None), (None, 2, 3)])
def test_land_price_writer_accepts_exactly_two_forms(figures) -> None:
    columns = tuple(
        ColumnSpec(name, "decimal(12,2)", True)
        for name in ("guide_price", "guide_price_low", "guide_price_high")
    )
    row = dict(zip((column.name for column in columns), figures, strict=True))
    public_only._refuse_table(TableWrite("pub_land_price", columns, (row,)))


def test_land_price_writer_reason() -> None:
    assert (
        reason(WriterRefusal("guide_price_form_invalid")) == "guide_price_form_invalid"
    )


def _scalars(**extra: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "build_id": "build-invented",
        "built_at": "2026-01-01T00:00:00Z",
        "code_version": "invented-code",
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3.6",
            "python": "3.14",
        },
        "release_contract_version": "release.v1",
        "release_kind": "public_only",
        "rules_version_id": "invented-rules",
    }
    fields.update(extra)
    return fields


def _row(indicator: str = "invented-indicator") -> dict[str, object]:
    return {
        "period": "2020",
        "indicator": indicator,
        "value": Decimal("1.2500"),
        "unit": "persons",
        "source_id": "src-invented",
    }


def _table(rows: tuple[dict[str, object], ...] | None = None) -> TableWrite:
    body = (_row(),) if rows is None else rows
    return TableWrite("pub_census_national", _COLUMNS, body)


def _sources() -> tuple[dict[str, str], ...]:
    return (_source_record(),)


def _source_record() -> dict[str, str]:
    return {
        "licence": "INVENTED-licence",
        "licence_basis": "INVENTED-basis",
        "publisher": "INVENTED-publisher",
        "retrieved_on": "2026-01-01",
        "sha256": "ab" * 32,
        "source_id": "src-invented",
        "title": "INVENTED-dataset",
        "url": "https://invented.invalid/page",
    }


def _with_chain(tables: tuple[TableWrite, ...]) -> tuple[TableWrite, ...]:
    """Append the lineage tables a public_only release has to hold."""
    public = tuple(
        table.name
        for table in tables
        if (catalogue := by_name(table.name)) is not None
        and catalogue.manifest_class == "public"
    )
    registry = TableWrite(
        "source_registry",
        tuple(ColumnSpec(key, "string", False) for key in SOURCE_KEYS),
        (_source_record(),),
    )
    lineage_rows = tuple(
        {
            "lineage_id": f"lin_{name}",
            "source_id": "src-invented",
            "table_name": name,
            "transform": "invented.module.hold@v1",
        }
        for name in public
    )
    lineage = TableWrite(
        "fact_lineage",
        (
            ColumnSpec("lineage_id", "string", False),
            ColumnSpec("source_id", "string", False),
            ColumnSpec("table_name", "string", False),
            ColumnSpec("transform", "string", False),
        ),
        lineage_rows,
    )
    return (*tables, registry, lineage)


def _write(folder: Path, table: TableWrite | None = None, **scalars: object) -> str:
    body = (_table(),) if table is None else (table,)
    return write_public_only(folder, _scalars(**scalars), _sources(), _with_chain(body))


def _point() -> bytes:
    return struct.pack("<BI2d", 1, 1, 1.0, 2.0)


def test_literal_canonical_bytes_and_sha256() -> None:
    """The same hand-written bytes and hashlib digests as the core literal test."""
    release_bytes = '{"release_kind":"public_only","tables":[]}'
    schema_bytes = '[{"logical_type":"string","name":"label","nullable":false}]'
    row_bytes = '[{"label":"invented"}]'
    release_sha = "c880f42f38270ff391c0078412f4d46a00fc1fbb66478d2ca7ff67048aada721"
    schema_sha = "84d0138670a68a839672e9ccc0b12e03c21e808e66d25acbf727a6539423523a"
    row_sha = "b2a3679905852fc98f9d8008ca43960a0ed76420253ead2008b0d0b4fa08e0e9"
    document = {
        "build_id": "build-a",
        "built_at": "2026-01-01T00:00:00Z",
        "release_id": "ab" * 32,
        "release_kind": "public_only",
        "tables": [],
    }
    assert release_hash(document) == release_sha
    assert (
        canonical_json(
            {
                key: value
                for key, value in document.items()
                if key not in {"release_id", "build_id", "built_at"}
            }
        )
        == release_bytes
    )
    columns = (ColumnSpec("label", "string", False),)
    assert schema_hash(columns) == schema_sha
    assert (
        canonical_json([{"logical_type": "string", "name": "label", "nullable": False}])
        == schema_bytes
    )
    from eii_product.store.release_check import digest_rows

    assert digest_rows(({"label": "invented"},), columns, ("label",)) == row_sha
    assert canonical_json([{"label": "invented"}]) == row_bytes


def test_written_manifest_verifies(tmp_path: Path) -> None:
    """Recorded hashes, counts and release_id match the written files."""
    folder = tmp_path / "release"
    release_id = _write(folder)
    document = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert document["release_id"] == release_id
    assert document["release_id"] == release_hash(document)
    assert document["release_kind"] == "public_only"
    entry = document["tables"][0]
    payload = (folder / "tables" / "pub_census_national.parquet").read_bytes()
    assert entry["sha256"] == hashlib.sha256(payload).hexdigest()
    assert entry["row_count"] == 1
    assert entry["schema_sha256"] == schema_hash(_COLUMNS)
    assert entry["provenance_class"] == "public"
    stored = _schema_text(folder / "tables" / "pub_census_national.parquet")
    assert hashlib.sha256(stored).hexdigest() == entry["schema_sha256"]
    assert stored.decode("utf-8") == canonical_json(
        [
            {
                "logical_type": column.logical_type,
                "name": column.name,
                "nullable": False,
            }
            for column in _COLUMNS
        ]
    )


def test_same_rows_same_release_id(tmp_path: Path) -> None:
    """Two writes of the same rows share one release id."""
    first = _write(tmp_path / "one")
    second = _write(tmp_path / "two")
    assert first == second


def test_one_changed_value_changes_release_id(tmp_path: Path) -> None:
    """One changed cell is a different release."""
    first = _write(tmp_path / "one")
    changed = TableWrite("pub_census_national", _COLUMNS, (_row("other-indicator"),))
    second = _write(tmp_path / "two", changed)
    assert first != second


def test_geometry_round_trip_needs_no_extension(tmp_path: Path) -> None:
    """WKB written as GEOMETRY is read back by hex(ST_AsWKB) without an extension."""
    columns = (
        ColumnSpec("district_key", "string", False),
        ColumnSpec("name_en", "string", False),
        ColumnSpec("name_ar", "string", False),
        ColumnSpec("municipality_code", "string", False),
        ColumnSpec("geometry", "geometry", False, "Geometry", 4326),
        ColumnSpec("source_id", "string", False),
    )
    row = {
        "district_key": "d1",
        "geometry": _point(),
        "municipality_code": "m1",
        "name_ar": "INVENTED-district-ar",
        "name_en": "INVENTED-district",
        "source_id": "src-invented",
    }
    folder = tmp_path / "geom"
    write_public_only(
        folder,
        _scalars(),
        _sources(),
        _with_chain((TableWrite("district", columns, (row,)),)),
    )
    import duckdb

    connection = duckdb.connect()
    try:
        literal = str(folder / "tables" / "district.parquet").replace("'", "''")
        found = connection.execute(
            f"SELECT hex(ST_AsWKB(geometry)) FROM read_parquet('{literal}')"
        ).fetchone()
    finally:
        connection.close()
    assert found is not None
    assert found[0] == _point().hex().upper()


def test_refuses_an_unknown_table(tmp_path: Path) -> None:
    """A table outside the catalogue leaves the destination empty."""
    _expect(tmp_path, TableWrite("not_a_table", _COLUMNS, (_row(),)), "unknown_table")


def test_refuses_release_manifest(tmp_path: Path) -> None:
    """release_manifest is not a release input."""
    _expect(
        tmp_path,
        TableWrite("release_manifest", _COLUMNS, (_row(),)),
        "unknown_table",
    )


def test_refuses_each_protected_and_simulated_table(tmp_path: Path) -> None:
    """Every protected and every simulated catalogue table is refused by name."""
    protected = [row.name for row in CATALOGUE if row.manifest_class == "protected"]
    simulated = [row.name for row in CATALOGUE if row.manifest_class == "simulated"]
    assert len(protected) == 7
    assert len(simulated) == 6
    for name in protected + simulated:
        folder = tmp_path / name
        table = TableWrite(
            name, (ColumnSpec("ignored", "string", True),), ({"ignored": None},)
        )
        _expect(folder, table, "forbidden_table_class")


def test_refuses_privacy_written_frame_and_control_tables(tmp_path: Path) -> None:
    """release_unit, unit_member and the Control tables are privacy-written."""
    names = [
        row.name
        for row in CATALOGUE
        if row.writer == "privacy"
        and row.manifest_class not in {"protected", "simulated"}
    ]
    assert names == [
        "release_unit",
        "unit_member",
        "rules_version",
        "suppression_reason",
        "survival_report",
    ]
    for name in names:
        _expect(
            tmp_path / name,
            TableWrite(
                name, (ColumnSpec("ignored", "string", True),), ({"ignored": None},)
            ),
            "privacy_written_table",
        )


def test_refuses_an_empty_table_list(tmp_path: Path) -> None:
    """No tables is not a release."""
    folder = tmp_path / "empty"
    with pytest.raises(WriterRefusal) as caught:
        write_public_only(folder, _scalars(), _sources(), ())
    assert caught.value.reason == "empty_table_list"
    assert not folder.exists() or list(folder.iterdir()) == []


def test_refuses_a_row_whose_columns_differ(tmp_path: Path) -> None:
    """An extra or missing column is refused."""
    row = _row()
    row["extra"] = "x"
    _expect(
        tmp_path,
        TableWrite("pub_census_national", _COLUMNS, (row,)),
        "column_mismatch",
    )


def test_refuses_a_null_in_a_required_column(tmp_path: Path) -> None:
    """A null in a column declared not nullable is refused."""
    row = _row()
    row["source_id"] = None
    _expect(
        tmp_path,
        TableWrite("pub_census_national", _COLUMNS, (row,)),
        "null_not_allowed",
    )


def test_refuses_a_geometry_srid_other_than_4326(tmp_path: Path) -> None:
    """A geometry column whose SRID is not 4326 is refused."""
    columns = (
        ColumnSpec("district_key", "string", False),
        ColumnSpec("name_en", "string", False),
        ColumnSpec("name_ar", "string", False),
        ColumnSpec("municipality_code", "string", False),
        ColumnSpec("geometry", "geometry", False, "Geometry", 0),
        ColumnSpec("source_id", "string", False),
    )
    row = {
        "district_key": "d1",
        "name_en": "INVENTED-district",
        "name_ar": "INVENTED-district-ar",
        "municipality_code": "m1",
        "geometry": _point(),
        "source_id": "src-invented",
    }
    _expect(tmp_path, TableWrite("district", columns, (row,)), "geometry_srid_invalid")


def test_refuses_a_forbidden_scalar(tmp_path: Path) -> None:
    """A protected-only field is refused and nothing is written."""
    folder = tmp_path / "forbidden"
    with pytest.raises(WriterRefusal) as caught:
        write_public_only(
            folder,
            _scalars(window_key="ab" * 32),
            _sources(),
            (_table(),),
        )
    assert caught.value.reason == "forbidden_manifest_field"
    assert not folder.exists() or list(folder.iterdir()) == []


def _expect(folder: Path, table: TableWrite, reason: str) -> None:
    target = (
        folder if folder.name != "test_refuses_an_unknown_table" else folder / "out"
    )
    if not target.exists():
        target.mkdir(parents=True)
    with pytest.raises(WriterRefusal) as caught:
        write_public_only(target, _scalars(), _sources(), (table,))
    assert caught.value.reason == reason
    assert list(target.iterdir()) == []


def _wrong_type(value: object) -> Any:
    """Hand a value through without a suppression comment."""
    return value


def test_refuses_engine_versions_missing_a_key(tmp_path: Path) -> None:
    """A map without python is refused before any release file is written."""
    engines = {"duckdb": "2.0.0", "postgis_target": "3.6"}
    _expect_engines(tmp_path / "missing", engines, "manifest_type_invalid")


def test_refuses_an_unknown_engine_key(tmp_path: Path) -> None:
    """An engine key outside duckdb, postgis_target and python is refused."""
    engines = {
        "duckdb": "2.0.0",
        "invented_engine": "1.0.0",
        "postgis_target": "3.6",
        "python": "3.14",
    }
    _expect_engines(tmp_path / "unknown", engines, "unknown_manifest_key")


def test_refuses_an_engine_key_in_another_case(tmp_path: Path) -> None:
    """DuckDB and PYTHON are not the engine keys."""
    plants = (
        {"DuckDB": "2.0.0", "postgis_target": "3.6", "python": "3.14"},
        {"duckdb": "2.0.0", "postgis_target": "3.6", "PYTHON": "3.14"},
    )
    for index, engines in enumerate(plants):
        _expect_engines(tmp_path / f"case-{index}", engines, "manifest_key_case")


def test_refuses_an_empty_engine_version(tmp_path: Path) -> None:
    """An empty version string is refused before any release file is written."""
    engines = {"duckdb": "2.0.0", "postgis_target": "3.6", "python": ""}
    _expect_engines(tmp_path / "empty", engines, "manifest_type_invalid")


def test_refuses_a_non_string_engine_version(tmp_path: Path) -> None:
    """A version that is not a string is refused before any release file is written."""
    engines: dict[str, object] = {
        "duckdb": "2.0.0",
        "postgis_target": "3.6",
        "python": _wrong_type(3),
    }
    _expect_engines(tmp_path / "type", engines, "manifest_type_invalid")


def _expect_engines(folder: Path, engines: object, reason: str) -> None:
    with pytest.raises(WriterRefusal) as caught:
        write_public_only(
            folder,
            _scalars(engine_versions=engines),
            _sources(),
            _with_chain((_table(),)),
        )
    assert caught.value.reason == reason
    assert not folder.exists() or list(folder.iterdir()) == []


def _schema_text(path: Path) -> bytes:
    import duckdb

    connection = duckdb.connect()
    try:
        rows = connection.execute(
            "SELECT value FROM parquet_kv_metadata(?) WHERE key = ?",
            [str(path), "eii_logical_schema"],
        ).fetchall()
    except Exception:
        literal = str(path).replace("'", "''")
        rows = connection.execute(
            f"SELECT value FROM parquet_kv_metadata('{literal}') WHERE key = 'eii_logical_schema'"
        ).fetchall()
    finally:
        connection.close()
    assert len(rows) == 1
    value = rows[0][0]
    assert isinstance(value, bytes)
    return value


_RICH = (
    ColumnSpec("amount", "decimal(18,4)", True),
    ColumnSpec("day", "date", False),
    ColumnSpec("moment", "timestamp", False),
    ColumnSpec("geom", "geometry", True, "Point", 4326),
    ColumnSpec("flag", "bool", False),
    ColumnSpec("note", "string", True),
    ColumnSpec("label", "string", False),
)
_NARROW = (
    ColumnSpec("i", "int", False),
    ColumnSpec("s", "string", False),
)
_ROW_GROUP_ROWS = 122882
_THREADS_ROWS = 2_000_000
_MEMORY_ROWS = 40_000
_MEMORY_WIDTH = 2_000
_MEMORY_LIMIT = "64MB"
# DuckDB's MB is decimal: R11 shows memory_limit 2GB displayed as 1.8 GiB.
_MEMORY_LIMIT_BYTES = 64_000_000
_UTC_EPOCH = 1767225600
_LONG_LABEL = "مرحبا " + ("أ" * 120)


def _ewkb_point(x: float, y: float) -> bytes:
    return struct.pack("<BIi2d", 1, 1 | 0x20000000, 4326, x, y)


def _json_value(column: ColumnSpec, value: object) -> object:
    if value is None:
        return None
    if column.logical_type == "geometry":
        if type(value) is not bytes:
            message = "geometry value"
            raise AssertionError(message)
        return value.hex()
    if column.logical_type.startswith("decimal("):
        if type(value) is not Decimal:
            message = "decimal value"
            raise AssertionError(message)
        return format(value, "f")
    if column.logical_type == "date":
        if type(value) is not date:
            message = "date value"
            raise AssertionError(message)
        return value.isoformat()
    if column.logical_type == "timestamp":
        if type(value) is not datetime:
            message = "timestamp value"
            raise AssertionError(message)
        moment = value
        if moment.tzinfo is not None:
            moment = moment.astimezone(UTC).replace(tzinfo=None)
        if moment.microsecond:
            return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    return value


def _dump_spool(
    path: Path,
    columns: tuple[ColumnSpec, ...],
    rows: tuple[Mapping[str, object], ...],
) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            payload = {
                column.name: _json_value(column, row[column.name]) for column in columns
            }
            handle.write(json.dumps(payload, ensure_ascii=False))
            handle.write("\n")


def _schema(columns: tuple[ColumnSpec, ...]) -> str:
    return canonical_json(schema_document(columns))


def _per_row_bytes(
    folder: Path,
    columns: tuple[ColumnSpec, ...],
    rows: tuple[Mapping[str, object], ...],
) -> bytes:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "per.parquet"
    _write_parquet(path, TableWrite("invented_rows", columns, rows), _schema(columns))
    return path.read_bytes()


def _spool_bytes(
    folder: Path,
    columns: tuple[ColumnSpec, ...],
    spool: Path,
    **pins: object,
) -> bytes:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "spool.parquet"
    if pins:
        _write_spooled_parquet(
            path,
            "invented_rows",
            columns,
            spool,
            _schema(columns),
            threads=int(pins.get("threads", 1)),
            preserve_insertion_order=bool(pins.get("preserve_insertion_order", True)),
            copy_extra=str(pins.get("copy_extra", "")),
        )
    else:
        write_parquet_from_spool(
            path, "invented_rows", columns, spool, _schema(columns)
        )
    return path.read_bytes()


def _row_group_count(path: Path) -> int:
    import duckdb

    connection = duckdb.connect()
    try:
        found = connection.execute(
            "SELECT count(DISTINCT row_group_id) FROM parquet_metadata(?)",
            [str(path)],
        ).fetchone()
    finally:
        connection.close()
    assert found is not None
    return int(found[0])


def _rich_row(index: int) -> dict[str, object]:
    if index == 0:
        return {
            "amount": Decimal("1.2500"),
            "day": date(2020, 1, 15),
            "moment": datetime(2026, 1, 1),
            "geom": _ewkb_point(1.0, 2.0),
            "flag": True,
            "note": _LONG_LABEL,
            "label": _LONG_LABEL,
        }
    if index == 1:
        return {
            "amount": None,
            "day": date(1999, 12, 31),
            "moment": datetime(2024, 6, 15, 13, 45, 1, tzinfo=UTC),
            "geom": None,
            "flag": False,
            "note": None,
            "label": "ب",
        }
    return {
        "amount": Decimal("2.0000"),
        "day": date(2020, 1, 15),
        "moment": datetime(2026, 1, 1),
        "geom": None,
        "flag": index % 2 == 0,
        "note": "n",
        "label": "a",
    }


def test_row_spool_records_path_and_count(tmp_path: Path) -> None:
    """The shared handle is the spool path and the row count."""
    spool = RowSpool(tmp_path / "rows.ndjson", 3)
    assert spool.path == tmp_path / "rows.ndjson"
    assert spool.row_count == 3


def test_empty_spool_matches_the_per_row_file(tmp_path: Path) -> None:
    """A blank spool copies the same empty Parquet file as no rows."""
    spool = tmp_path / "rows.ndjson"
    spool.write_text("\n\n", encoding="utf-8")
    per = _per_row_bytes(tmp_path, _RICH, ())
    streamed = _spool_bytes(tmp_path, _RICH, spool)
    assert streamed == per


def test_spool_writer_refuses_an_unknown_table_name(tmp_path: Path) -> None:
    """A name that is not an identifier is refused before a file is written."""
    spool = tmp_path / "rows.ndjson"
    spool.write_bytes(b"")
    with pytest.raises(WriterRefusal) as caught:
        write_parquet_from_spool(
            tmp_path / "out.parquet",
            "1bad",
            _NARROW,
            spool,
            _schema(_NARROW),
        )
    assert caught.value.reason == "unknown_table"


def test_spool_writer_refuses_an_unknown_logical_type(tmp_path: Path) -> None:
    """A logical type outside the writer's map is column_mismatch."""
    spool = tmp_path / "rows.ndjson"
    spool.write_bytes(b"")
    columns = (ColumnSpec("label", "nope", False),)
    with pytest.raises(WriterRefusal) as caught:
        write_parquet_from_spool(
            tmp_path / "out.parquet",
            "invented_rows",
            columns,
            spool,
            "invented-schema",
        )
    assert caught.value.reason == "column_mismatch"


def _chain(spool: Path) -> tuple[ChainTable, ...]:
    registry = ChainTable("source_registry", (_source_record(),))
    lineage = ChainTable(
        "fact_lineage",
        (
            {
                "lineage_id": "lin_pub_census_national",
                "source_id": "src-invented",
                "table_name": "pub_census_national",
                "transform": "invented.module.hold@v1",
            },
        ),
    )
    return (ChainTable("pub_census_national", (), spool), registry, lineage)


def _write_source_spool(path: Path, second: str) -> None:
    path.write_text(
        '{"source_id": "src-invented"}\n' + second + "\n",
        encoding="utf-8",
    )


def test_public_source_id_streams_from_the_spool(tmp_path: Path) -> None:
    """A public table's source_id check reads the spool and not a row tuple."""
    spool = tmp_path / "rows.ndjson"
    _write_source_spool(spool, '{"source_id": "src-invented"}')
    require_public_chain(_sources(), _chain(spool))


def test_spool_source_id_unknown_is_refused(tmp_path: Path) -> None:
    """One unknown source_id in the spool is source_link_unknown."""
    spool = tmp_path / "rows.ndjson"
    _write_source_spool(spool, '{"source_id": "src-other"}')
    with pytest.raises(SourceChainRefusal) as caught:
        require_public_chain(_sources(), _chain(spool))
    assert caught.value.reason == "source_link_unknown"


def test_spool_source_id_missing_is_refused(tmp_path: Path) -> None:
    """One object without source_id is source_link_missing."""
    spool = tmp_path / "rows.ndjson"
    _write_source_spool(spool, "{}")
    with pytest.raises(SourceChainRefusal) as caught:
        require_public_chain(_sources(), _chain(spool))
    assert caught.value.reason == "source_link_missing"


def test_spool_line_that_is_not_json_is_incomplete(tmp_path: Path) -> None:
    """One broken JSON line is source_link_incomplete."""
    spool = tmp_path / "rows.ndjson"
    _write_source_spool(spool, "{")
    with pytest.raises(SourceChainRefusal) as caught:
        require_public_chain(_sources(), _chain(spool))
    assert caught.value.reason == "source_link_incomplete"


def test_spool_line_that_is_not_an_object_is_incomplete(tmp_path: Path) -> None:
    """One JSON array is source_link_incomplete."""
    spool = tmp_path / "rows.ndjson"
    _write_source_spool(spool, "[]")
    with pytest.raises(SourceChainRefusal) as caught:
        require_public_chain(_sources(), _chain(spool))
    assert caught.value.reason == "source_link_incomplete"


def test_spool_bad_utf8_line_is_incomplete(tmp_path: Path) -> None:
    """One bad UTF-8 line is source_link_incomplete."""
    spool = tmp_path / "rows.ndjson"
    spool.write_bytes(b'{"source_id": "\xff"}')
    with pytest.raises(SourceChainRefusal) as caught:
        require_public_chain(_sources(), _chain(spool))
    assert caught.value.reason == "source_link_incomplete"


def test_absent_spool_is_incomplete(tmp_path: Path) -> None:
    """A spool path that is not a file is source_link_incomplete."""
    spool = tmp_path / "missing.ndjson"
    with pytest.raises(SourceChainRefusal) as caught:
        require_public_chain(_sources(), _chain(spool))
    assert caught.value.reason == "source_link_incomplete"


def test_blank_spool_line_is_skipped(tmp_path: Path) -> None:
    """An empty line between two valid rows is skipped."""
    spool = tmp_path / "rows.ndjson"
    spool.write_text(
        '{"source_id": "src-invented"}\n\n{"source_id": "src-invented"}\n',
        encoding="utf-8",
    )
    require_public_chain(_sources(), _chain(spool))


def _narrow_spool(path: Path, count: int) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for index in range(count):
            handle.write(f'{{"i":{index},"s":"{index}"}}\n')


def test_spool_threads_above_one_changes_bytes(tmp_path: Path) -> None:
    """threads above 1 is the only change, and the Parquet bytes differ."""
    spool = tmp_path / "rows.ndjson"
    _narrow_spool(spool, _THREADS_ROWS)
    pinned = _spool_bytes(tmp_path / "one", _NARROW, spool, threads=1)
    planted = _spool_bytes(tmp_path / "four", _NARROW, spool, threads=4)
    assert planted != pinned


def test_spool_insertion_order_off_changes_bytes(tmp_path: Path) -> None:
    """preserve_insertion_order=false is the only change, and the bytes differ.

    At threads=1 the pinned engine keeps the same bytes (measured on 2,000,000
    rows). The setting changes bytes when it is the only difference from the
    threads-above-1 write, which is the plan DuckDB calls Batch Insert.
    """
    spool = tmp_path / "rows.ndjson"
    _narrow_spool(spool, _THREADS_ROWS)
    pinned = _spool_bytes(
        tmp_path / "pinned",
        _NARROW,
        spool,
        threads=1,
        preserve_insertion_order=True,
    )
    at_one = _spool_bytes(
        tmp_path / "one",
        _NARROW,
        spool,
        threads=1,
        preserve_insertion_order=False,
    )
    above = _spool_bytes(
        tmp_path / "above",
        _NARROW,
        spool,
        threads=4,
        preserve_insertion_order=True,
    )
    planted = _spool_bytes(
        tmp_path / "plant",
        _NARROW,
        spool,
        threads=4,
        preserve_insertion_order=False,
    )
    assert at_one == pinned
    assert planted != above


def test_reordered_spool_rows_change_bytes(tmp_path: Path) -> None:
    """The same settings and COPY, with the spool rows swapped, differ."""
    rows = (_rich_row(0), _rich_row(1))
    per = _per_row_bytes(tmp_path, _RICH, rows)
    spool = tmp_path / "rows.ndjson"
    _dump_spool(spool, _RICH, rows)
    assert _spool_bytes(tmp_path / "match", _RICH, spool) == per
    _dump_spool(spool, _RICH, (rows[1], rows[0]))
    assert _spool_bytes(tmp_path / "swap", _RICH, spool) != per


def test_changed_copy_option_changes_bytes(tmp_path: Path) -> None:
    """One extra COPY option, COMPRESSION UNCOMPRESSED, changes the bytes."""
    rows = (_rich_row(0),)
    spool = tmp_path / "rows.ndjson"
    _dump_spool(spool, _RICH, rows)
    pinned = _spool_bytes(tmp_path / "pinned", _RICH, spool)
    planted = _spool_bytes(
        tmp_path / "plant",
        _RICH,
        spool,
        copy_extra="COMPRESSION UNCOMPRESSED",
    )
    assert planted != pinned
    assert _per_row_bytes(tmp_path / "per", _RICH, rows) == pinned


def test_spool_writer_pins_its_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A production call uses threads 1, insertion order, and the five pins."""
    import eii_custodian.release.public_only as writer

    captured: dict[str, object] = {}
    original = writer._spool_settings

    def _record(
        temp_directory: Path,
        *,
        threads: int,
        preserve_insertion_order: bool,
        memory_limit: str,
    ) -> tuple[str, ...]:
        captured["threads"] = threads
        captured["preserve_insertion_order"] = preserve_insertion_order
        statements = original(
            temp_directory,
            threads=threads,
            preserve_insertion_order=preserve_insertion_order,
            memory_limit=memory_limit,
        )
        captured["statements"] = statements
        return statements

    monkeypatch.setattr(writer, "_spool_settings", _record)
    spool = tmp_path / "rows.ndjson"
    _narrow_spool(spool, 1)
    write_parquet_from_spool(
        tmp_path / "out.parquet",
        "invented_rows",
        _NARROW,
        spool,
        _schema(_NARROW),
    )
    assert captured["threads"] == 1
    assert captured["preserve_insertion_order"] is True
    assert captured["statements"] == (
        "SET threads=1",
        "SET preserve_insertion_order=true",
        "SET memory_limit='2GB'",
        f"SET temp_directory='{spool.parent}'",
        "SET TimeZone='UTC'",
    )


_ZONE_SCRIPT = """
import sys
from datetime import datetime
from pathlib import Path

import duckdb
from eii_core.manifest import ColumnSpec, canonical_json, schema_document
from eii_custodian.release.public_only import (
    TableWrite,
    _write_parquet,
    write_parquet_from_spool,
)

folder = Path(sys.argv[1])
columns = (ColumnSpec("moment", "timestamp", False),)
schema = canonical_json(schema_document(columns))
per_path = folder / "per.parquet"
_write_parquet(
    per_path,
    TableWrite("invented_rows", columns, ({"moment": datetime(2026, 1, 1)},)),
    schema,
)
spool = folder / "rows.ndjson"
spool.write_text('{"moment": "2026-01-01T00:00:00"}\\n', encoding="utf-8")
spool_path = folder / "spool.parquet"
write_parquet_from_spool(spool_path, "invented_rows", columns, spool, schema)
connection = duckdb.connect()
try:
    per_epoch = connection.execute(
        "SELECT CAST(epoch(moment) AS BIGINT) FROM read_parquet(?)",
        [str(per_path)],
    ).fetchone()[0]
    spool_epoch = connection.execute(
        "SELECT CAST(epoch(moment) AS BIGINT) FROM read_parquet(?)",
        [str(spool_path)],
    ).fetchone()[0]
finally:
    connection.close()
print(f"epoch {per_epoch} {spool_epoch}")
"""


def test_naive_timestamp_is_utc_in_asia_riyadh(tmp_path: Path) -> None:
    """A naive instant is the UTC epoch when the process zone is Asia/Riyadh."""
    completed = subprocess.run(
        [sys.executable, "-c", _ZONE_SCRIPT, str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "TZ": "Asia/Riyadh"},
    )
    epoch_line = next(
        line for line in completed.stdout.splitlines() if line.startswith("epoch ")
    )
    per_text, spool_text = epoch_line.split()[1:]
    assert int(per_text) == _UTC_EPOCH
    assert int(spool_text) == _UTC_EPOCH


_MEMORY_SCRIPT = """
import sys
import time
from pathlib import Path

from eii_core.manifest import ColumnSpec, canonical_json, schema_document
from eii_custodian.release.public_only import _write_spooled_parquet

count = int(sys.argv[1])
mode = sys.argv[2]
folder = Path(sys.argv[3])
width = int(sys.argv[4])
result = Path(sys.argv[5])
columns = (ColumnSpec("i", "int", False), ColumnSpec("s", "string", False))
schema = canonical_json(schema_document(columns))
spool = folder / "rows.ndjson"
pad = "x" * width
with spool.open("w", encoding="utf-8") as handle:
    for index in range(count):
        handle.write('{"i":' + str(index) + ',"s":"' + pad + '"}\\n')
held = None
if mode == "list":
    held = spool.read_text(encoding="utf-8").splitlines()
started = time.perf_counter()
_write_spooled_parquet(
    folder / "out.parquet",
    "invented_rows",
    columns,
    spool,
    schema,
    memory_limit="64MB",
)
elapsed = time.perf_counter() - started
if held is not None and len(held) != count:
    raise SystemExit("list length")
status = Path("/proc/self/status").read_text(encoding="utf-8")
hwm = 0
for line in status.splitlines():
    if line.startswith("VmHWM:"):
        hwm = int(line.split()[1])
result.write_text(f"{elapsed:.6f} {hwm}\\n", encoding="utf-8")
"""


def _measure_result_file(folder: Path) -> Path:
    """Path of the two measured values, beside the spool of this call."""
    return folder / "measure.txt"


def _read_measure_result(path: Path) -> tuple[float, int]:
    """Seconds and VmHWM from the result file. Stdout is not a source."""
    if not path.is_file():
        raise ValueError("measure_missing")
    text = path.read_text(encoding="utf-8").strip()
    if text == "":
        raise ValueError("measure_empty")
    parts = text.split()
    if len(parts) != 2:
        raise ValueError("measure_count")
    elapsed_text, hwm_text = parts
    try:
        elapsed = float(elapsed_text)
        hwm = int(hwm_text)
    except ValueError as error:
        raise ValueError("measure_not_number") from error
    if hwm == 0:
        raise ValueError("measure_memory_zero")
    return elapsed, hwm


def _measure(folder: Path, count: int, mode: str) -> tuple[float, int]:
    """Wall seconds and VmHWM in KiB. Both sides of the ratio use that unit."""
    folder.mkdir(parents=True, exist_ok=True)
    result_path = _measure_result_file(folder)
    result_path.unlink(missing_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-c",
            _MEMORY_SCRIPT,
            str(count),
            mode,
            str(folder),
            str(_MEMORY_WIDTH),
            str(result_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    elapsed, hwm = _read_measure_result(result_path)
    print(f"measure mode={mode} rows={count} seconds={elapsed:.6f} hwm_kib={hwm}")
    return elapsed, hwm


def test_spool_writer_memory_stays_within_the_row_ratio(tmp_path: Path) -> None:
    """VmHWM at 4N is at most 1.5 times VmHWM at N. A held list is not.

    The writer runs at memory_limit 64MB. 4N rows are wide enough that the
    spool is at least four times that limit, so the engine spills. Both the
    stream and the planted list are held to VmHWM, in KiB.
    """
    one_seconds, one_kib = _measure(tmp_path / "n", _MEMORY_ROWS, "stream")
    four_seconds, four_kib = _measure(tmp_path / "four", _MEMORY_ROWS * 4, "stream")
    _list_one_seconds, list_one = _measure(tmp_path / "list-n", _MEMORY_ROWS, "list")
    _list_four_seconds, list_four = _measure(
        tmp_path / "list-four", _MEMORY_ROWS * 4, "list"
    )
    spool_bytes = (tmp_path / "four" / "rows.ndjson").stat().st_size
    assert spool_bytes >= 4 * _MEMORY_LIMIT_BYTES
    assert four_kib * 2 <= one_kib * 3
    assert list_four * 2 > list_one * 3
    assert one_seconds >= 0
    assert four_seconds >= 0
    assert _MEMORY_LIMIT == "64MB"


def test_streamed_rows_match_per_row_parquet_bytes(tmp_path: Path) -> None:
    """Spool bytes match the per-row writer, including two row groups.

    A geometry table's per-row writer keeps 122881 rows in the first Parquet
    row group, so the next row is what opens the second group.
    """
    rows = tuple(_rich_row(index) for index in range(_ROW_GROUP_ROWS))
    per_path = tmp_path / "per.parquet"
    _write_parquet(per_path, TableWrite("invented_rows", _RICH, rows), _schema(_RICH))
    spool = tmp_path / "rows.ndjson"
    _dump_spool(spool, _RICH, rows)
    streamed_path = tmp_path / "spool.parquet"
    write_parquet_from_spool(
        streamed_path, "invented_rows", _RICH, spool, _schema(_RICH)
    )
    assert _row_group_count(streamed_path) > 1
    assert streamed_path.read_bytes() == per_path.read_bytes()


@settings(max_examples=6, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.one_of(
                st.none(),
                st.integers(min_value=-40, max_value=40).map(
                    lambda number: Decimal(number) / Decimal(100)
                ),
            ),
            st.dates(min_value=date(2000, 1, 1), max_value=date(2030, 12, 31)),
            st.datetimes(
                min_value=datetime(2000, 1, 1),
                max_value=datetime(2030, 12, 31),
            ),
            st.one_of(
                st.none(),
                st.integers(min_value=0, max_value=8).map(
                    lambda number: _ewkb_point(float(number), float(number + 1))
                ),
            ),
            st.booleans(),
            st.one_of(st.none(), st.text(alphabet="abأب", min_size=0, max_size=8)),
            st.text(alphabet="abأب", min_size=0, max_size=8),
        ),
        min_size=0,
        max_size=3,
    )
)
@example([])
@example(
    [
        (
            Decimal("1.2500"),
            date(2020, 1, 15),
            datetime(2026, 1, 1),
            _ewkb_point(1.0, 2.0),
            True,
            _LONG_LABEL,
            _LONG_LABEL,
        )
    ]
)
def test_spool_bytes_match_per_row_for_generated_rows(
    tmp_path_factory: pytest.TempPathFactory,
    generated: list[
        tuple[Decimal | None, date, datetime, bytes | None, bool, str | None, str]
    ],
) -> None:
    """Oracle: the spool writer matches the per-row writer on generated rows."""
    rows = tuple(
        {
            "amount": amount,
            "day": day,
            "moment": moment,
            "geom": geom,
            "flag": flag,
            "note": note,
            "label": label,
        }
        for amount, day, moment, geom, flag, note, label in generated
    )
    folder = tmp_path_factory.mktemp("spool-property")
    per = _per_row_bytes(folder, _RICH, rows)
    spool = folder / "rows.ndjson"
    _dump_spool(spool, _RICH, rows)
    assert _spool_bytes(folder, _RICH, spool) == per


@settings(max_examples=8, deadline=None)
@given(st.lists(st.sampled_from(["", " ", "\t"]), min_size=0, max_size=4))
def test_generated_blank_spool_lines_are_skipped(
    tmp_path_factory: pytest.TempPathFactory,
    blanks: list[str],
) -> None:
    """Blank lines between two valid source rows stay source_link_incomplete-free."""
    folder = tmp_path_factory.mktemp("blank-spool")
    spool = folder / "rows.ndjson"
    lines = ['{"source_id": "src-invented"}', *blanks, '{"source_id": "src-invented"}']
    spool.write_text("\n".join(lines) + "\n", encoding="utf-8")
    require_public_chain(_sources(), _chain(spool))


def _bytes_of_single_rows(
    path: Path,
    columns: tuple[ColumnSpec, ...],
    rows: tuple[Mapping[str, object], ...],
) -> bytes:
    """The reference: one statement per row, as the writer worked before."""
    import duckdb

    connection = duckdb.connect()
    try:
        connection.execute(_utc_statement())
        quoted, create_table = _create_table_sql("invented_rows", columns)
        connection.execute(create_table)
        holders = ", ".join(
            "CAST(? AS GEOMETRY)" if column.logical_type == "geometry" else "?"
            for column in columns
        )
        for row in rows:
            connection.execute(
                f"INSERT INTO {quoted} VALUES ({holders})",
                [row[column.name] for column in columns],
            )
        _copy_table(connection, quoted, path, _schema(columns), columns)
    finally:
        connection.close()
    return path.read_bytes()


def _numbered_rows(count: int) -> tuple[Mapping[str, object], ...]:
    return tuple({**_rich_row(i), "label": f"row {i}"} for i in range(count))


class _CountedConnection:
    """A connection that counts the statements it is given."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection
        self.statements = 0

    def execute(self, *arguments: Any) -> Any:
        self.statements += 1
        return self.connection.execute(*arguments)

    def close(self) -> None:
        self.connection.close()


def _count_statements(
    monkeypatch: pytest.MonkeyPatch,
    path: Path,
    columns: tuple[ColumnSpec, ...],
    rows: tuple[Mapping[str, object], ...],
) -> int:
    import duckdb

    counted = _CountedConnection(duckdb.connect())
    with monkeypatch.context() as patch:
        patch.setattr(duckdb, "connect", lambda: counted)
        _write_parquet(path, TableWrite("invented_rows", columns, rows), "[]")
    return counted.statements


@pytest.mark.parametrize("count", [0, 1, 2, 2048, 2049, 2050, 4098])
def test_many_rows_per_statement_write_the_bytes_of_single_rows(
    tmp_path: Path, count: int
) -> None:
    rows = _numbered_rows(count)
    assert _per_row_bytes(tmp_path, _RICH, rows) == _bytes_of_single_rows(
        tmp_path / "single.parquet", _RICH, rows
    )


def test_a_swapped_pair_of_rows_changes_the_bytes(tmp_path: Path) -> None:
    """The planted violation of the case above: the order is part of the file."""
    rows = list(_numbered_rows(2050))
    rows[1000], rows[1001] = rows[1001], rows[1000]
    assert _per_row_bytes(tmp_path, _RICH, tuple(rows)) != _bytes_of_single_rows(
        tmp_path / "single.parquet", _RICH, _numbered_rows(2050)
    )


def test_a_large_table_needs_few_statements(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One statement per row made one table of a release take 87 minutes."""
    rows = _numbered_rows(5000)
    path = tmp_path / "counted.parquet"
    assert _count_statements(monkeypatch, path, _RICH, rows) <= 8


def test_a_column_of_mixed_types_goes_row_by_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    columns = (ColumnSpec("amount", "decimal(18,4)", True),)
    mixed = (Decimal("0.1234"), 7, "2.5", None)
    rows = tuple({"amount": mixed[i % 4]} for i in range(40))
    path = tmp_path / "counted.parquet"
    assert _count_statements(monkeypatch, path, columns, rows) >= 40
    assert _per_row_bytes(tmp_path, columns, rows) == _bytes_of_single_rows(
        tmp_path / "single.parquet", columns, rows
    )


def test_decimals_of_every_length_keep_their_digits(tmp_path: Path) -> None:
    import duckdb

    columns = (ColumnSpec("amount", "decimal(33,17)", True),)
    held = [
        Decimal("1234567890123456.12345678901234567"),
        Decimal("0.00000000000000001"),
        None,
        Decimal("5"),
        Decimal("-9999999999999999.99999999999999999"),
        Decimal("1E+3"),
    ]
    rows = tuple({"amount": value} for value in held)
    assert _per_row_bytes(tmp_path, columns, rows) == _bytes_of_single_rows(
        tmp_path / "single.parquet", columns, rows
    )
    connection = duckdb.connect()
    try:
        found = connection.execute(
            "SELECT amount FROM read_parquet(?)", [str(tmp_path / "per.parquet")]
        ).fetchall()
    finally:
        connection.close()
    assert [row[0] for row in found] == held


@pytest.mark.parametrize("place", [0, 1, 1500, 2100])
def test_a_value_that_does_not_fit_is_refused_in_any_place(
    tmp_path: Path, place: int
) -> None:
    import duckdb

    columns = (ColumnSpec("share", "decimal(5,4)", False),)
    rows = [{"share": Decimal("0.5000")} for _ in range(2200)]
    rows[place] = {"share": Decimal("123.4000")}
    path = tmp_path / "refused.parquet"
    with pytest.raises(duckdb.ConversionException):
        _write_parquet(path, TableWrite("invented_rows", columns, tuple(rows)), "[]")
    assert not path.exists()


@settings(max_examples=25, deadline=None)
@given(
    rows=st.lists(
        st.fixed_dictionaries(
            {
                "amount": st.none()
                | st.decimals(-(10**13), 10**13, places=4)
                | st.integers(-(10**13), 10**13),
                "day": st.dates(date(1900, 1, 1), date(2100, 1, 1)),
                "flag": st.booleans(),
                "note": st.none()
                | st.text(st.characters(blacklist_categories=["Cs"]), max_size=8),
            }
        ),
        max_size=12,
    ),
    size=st.integers(1, 5),
)
def test_any_rows_in_any_part_size_equal_single_rows(
    rows: list[dict[str, object]], size: int, tmp_path_factory: pytest.TempPathFactory
) -> None:
    columns = (
        ColumnSpec("amount", "decimal(18,4)", True),
        ColumnSpec("day", "date", False),
        ColumnSpec("flag", "bool", False),
        ColumnSpec("note", "string", True),
    )
    folder = tmp_path_factory.mktemp("parts")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(public_only, "_ROWS_PER_INSERT", size)
        written = _per_row_bytes(folder, columns, tuple(rows))
    assert written == _bytes_of_single_rows(
        folder / "single.parquet", columns, tuple(rows)
    )


_SHAPE = ColumnSpec("held", "geometry", True, "Geometry", 4326)
_BIG_AMOUNT = Decimal("12345678901234.5678")
_ZONED = datetime(2020, 1, 1, 0, 30, tzinfo=timezone(timedelta(hours=3)))
_NAIVE = datetime(2020, 1, 1, 23, 59, 59, 999999)


def _held(logical_type: str) -> ColumnSpec:
    return ColumnSpec("held", logical_type, True)


def _held_rows(*values: object) -> tuple[Mapping[str, object], ...]:
    """The first row goes alone, so a null leads and the values share one batch."""
    return tuple({"held": value} for value in (None, *values))


@pytest.mark.parametrize(
    ("column", "values"),
    [
        pytest.param(_held("decimal(18,4)"), (_BIG_AMOUNT, 1.1), id="amount-float"),
        pytest.param(_held("int"), (True, 2, False), id="truth-number"),
        pytest.param(_held("bool"), (1, True, 0), id="number-truth"),
        pytest.param(_held("date"), (_NAIVE, date(2020, 1, 2)), id="time-date"),
        pytest.param(_held("timestamp"), (date(2020, 1, 2), _ZONED), id="date-time"),
        pytest.param(_held("string"), ("x", 1, Decimal("1.50")), id="text-number"),
        pytest.param(_held("int"), ("7", 8), id="number-text"),
        pytest.param(_SHAPE, (_point(), "POINT(3 4)"), id="shape-bytes-text"),
    ],
)
def test_mixed_columns_keep_the_bytes_of_single_rows(
    tmp_path: Path, column: ColumnSpec, values: tuple[object, ...]
) -> None:
    rows = _held_rows(*values)
    assert _per_row_bytes(tmp_path, (column,), rows) == _bytes_of_single_rows(
        tmp_path / "single.parquet", (column,), rows
    )


@pytest.mark.parametrize(
    ("column", "values"),
    [
        pytest.param(_held("timestamp"), (_NAIVE, _ZONED), id="naive-zoned"),
        pytest.param(_held("decimal(18,4)"), (1.1, 2.00005, 1e13), id="floats"),
        pytest.param(_held("decimal(18,4)"), (None, None), id="nulls"),
        pytest.param(_held("string"), ("a\x00b", "أهلا", ""), id="texts"),
        pytest.param(_held("int"), (2**63 - 1, -(2**63), 0), id="whole-numbers"),
        # One Python type is not one engine type: a list would give these one scale,
        # one zone or one width, and the text of today would change.
        pytest.param(
            _held("string"), (Decimal("1.5"), Decimal("2.25")), id="amounts-as-text"
        ),
        pytest.param(_held("string"), (_NAIVE, _ZONED), id="times-as-text"),
        pytest.param(_held("string"), (1, 2**127), id="wide-numbers-as-text"),
        pytest.param(
            _held("bool"), (_BIG_AMOUNT, Decimal("1E-26")), id="amounts-as-truth"
        ),
        pytest.param(_SHAPE, ("POINT(1 2)", "POINT(3 4)"), id="shape-texts"),
        # 24 whole digits and 15 places need 39: a list would round the second twice.
        pytest.param(
            _held("decimal(38,10)"),
            (Decimal("416729589950862897436999"), Decimal("0.782227546349999")),
            id="amounts-past-38-digits",
        ),
    ],
)
def test_one_python_type_keeps_the_bytes_of_single_rows(
    tmp_path: Path, column: ColumnSpec, values: tuple[object, ...]
) -> None:
    rows = _held_rows(*values)
    assert _per_row_bytes(tmp_path, (column,), rows) == _bytes_of_single_rows(
        tmp_path / "single.parquet", (column,), rows
    )


@pytest.mark.parametrize(("whole", "by_row"), [("9" * 23, False), ("9" * 24, True)])
def test_amounts_go_as_lists_up_to_38_digits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, whole: str, by_row: bool
) -> None:
    column = _held("decimal(38,10)")
    rows = _held_rows(*[Decimal(whole), Decimal("0.782227546349999")] * 20)
    path = tmp_path / "counted.parquet"
    assert (_count_statements(monkeypatch, path, (column,), rows) > 40) is by_row


@pytest.mark.parametrize("place", [0, 1, 2100])
@pytest.mark.parametrize(
    ("column", "good", "bad"),
    [
        pytest.param(_held("int"), 1, 2**63, id="number"),
        pytest.param(_held("int"), 1, 2**127, id="wide-number"),
        pytest.param(_held("date"), "2020-02-29", "2020-02-30", id="day"),
        pytest.param(_SHAPE, _point(), b"\x01", id="shape"),
        pytest.param(
            _held("decimal(18,4)"), Decimal("1.5"), Decimal("NaN"), id="no-number"
        ),
    ],
)
def test_a_refused_value_keeps_its_class_of_error_in_any_batch(
    tmp_path: Path, column: ColumnSpec, good: object, bad: object, place: int
) -> None:
    import duckdb

    rows = [{"held": good} for _ in range(2200)]
    rows[place] = {"held": bad}
    path = tmp_path / "refused.parquet"
    with pytest.raises(duckdb.ConversionException):
        _bytes_of_single_rows(path, (column,), _held_rows(good, bad))
    with pytest.raises(duckdb.ConversionException):
        _write_parquet(path, TableWrite("invented_rows", (column,), tuple(rows)), "[]")
    assert not path.exists()


class _TurnedRows(tuple[Mapping[str, object], ...]):
    """Rows whose iteration runs from the last to the first."""

    __slots__ = ()

    def __iter__(self) -> Any:
        return reversed(self)


@pytest.mark.parametrize("count", [2, 2049, 2050])
def test_the_rows_are_read_by_one_iteration(tmp_path: Path, count: int) -> None:
    """The order is that of the iteration, and rows that can be read once do."""
    given_rows = _numbered_rows(count)
    turned = _bytes_of_single_rows(tmp_path / "turned", _RICH, given_rows[::-1])
    straight = _bytes_of_single_rows(tmp_path / "straight", _RICH, given_rows)
    assert turned != straight
    assert _per_row_bytes(tmp_path, _RICH, _TurnedRows(given_rows)) == turned
    once: Any = (row for row in given_rows)
    assert _per_row_bytes(tmp_path, _RICH, once) == straight


class _Count(int):
    """A number that looks like an amount and cannot be inspected as one."""

    def as_tuple(self) -> tuple[int, ...]:
        return (int(self),)


def test_an_uninspectable_value_leaves_the_earlier_refusal_in_place(
    tmp_path: Path,
) -> None:
    import duckdb

    columns = (ColumnSpec("first", "int", True), ColumnSpec("second", "int", True))
    fitting = ({"first": 1, "second": 1}, {"first": 0, "second": _Count(1)})
    assert _per_row_bytes(tmp_path, columns, fitting) == _bytes_of_single_rows(
        tmp_path / "single.parquet", columns, fitting
    )
    path = tmp_path / "refused.parquet"
    rows = (fitting[0], {"first": 2**63, "second": None}, fitting[1])
    with pytest.raises(duckdb.ConversionException):
        _bytes_of_single_rows(path, columns, rows)
    with pytest.raises(duckdb.ConversionException):
        _write_parquet(path, TableWrite("invented_rows", columns, rows), "[]")
    assert not path.exists()


def _reused_row(*values: object) -> Any:
    """One dictionary, handed out again with each value."""
    row: dict[str, object] = {}
    for value in values:
        row["held"] = value
        yield row


def test_a_row_is_read_before_the_next_one_is_asked_for(tmp_path: Path) -> None:
    import duckdb

    columns = (_held("int"),)
    reused = _reused_row(1, 2, 3)
    assert _per_row_bytes(tmp_path, columns, reused) == _bytes_of_single_rows(
        tmp_path / "single.parquet", columns, _held_rows(1, 2, 3)[1:]
    )
    path = tmp_path / "refused.parquet"
    reused = _reused_row(1, 2**63, 3)
    with pytest.raises(duckdb.ConversionException):
        _write_parquet(path, TableWrite("invented_rows", columns, reused), "[]")
    assert not path.exists()


@pytest.mark.parametrize("once", [False, True], ids=["tuple", "read-once"])
def test_a_missing_value_leaves_the_earlier_refusal_in_place(
    tmp_path: Path, once: bool
) -> None:
    import duckdb

    columns = (_held("int"),)
    path = tmp_path / "refused.parquet"
    for middle, refusal in ((2**63, duckdb.ConversionException), (2, KeyError)):
        rows: Any = ({"held": 1}, {"held": middle}, {})
        with pytest.raises(refusal):
            _bytes_of_single_rows(path, columns, rows)
        given_rows: Any = (row for row in rows) if once else rows
        with pytest.raises(refusal):
            _write_parquet(path, TableWrite("invented_rows", columns, given_rows), "[]")
        assert not path.exists()


class _OwnRow(dict[str, object]):
    """A row that is no plain dictionary."""


class _OwnNumber(int):
    """A number that is no plain one."""


@pytest.mark.parametrize(
    ("rows", "by_row"),
    [
        pytest.param(_held_rows(*range(40)), False, id="plain"),
        pytest.param(list(_held_rows(*range(40))), True, id="no-tuple"),
        pytest.param(tuple(map(_OwnRow, _held_rows(*range(40)))), True, id="own-row"),
        pytest.param(_held_rows(*map(_OwnNumber, range(40))), True, id="own-value"),
    ],
)
def test_only_plain_rows_of_plain_values_go_as_lists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rows: Any, by_row: bool
) -> None:
    path = tmp_path / "counted.parquet"
    columns = (_held("int"),)
    assert (_count_statements(monkeypatch, path, columns, rows) > 40) is by_row


class _BusyKey(str):
    """A column name that changes a later value of another row when compared."""

    __slots__ = ("row",)
    __hash__ = str.__hash__

    def __eq__(self, other: object) -> bool:
        self.row["second"] = 7
        return str.__eq__(self, other)


class _BusyZone(tzinfo):
    """A time zone that changes a later value of another row when asked."""

    def __init__(self, row: dict[str, object]) -> None:
        self.row = row

    def utcoffset(self, moment: datetime | None) -> timedelta:
        self.row["second"] = 7
        return timedelta(0)

    def dst(self, moment: datetime | None) -> None:
        return None

    def tzname(self, moment: datetime | None) -> str:
        return "INVENTED"


def _busy_key_rows(value: object) -> tuple[Mapping[str, object], ...]:
    middle: dict[str, object] = {"first": 1, "second": value}
    key = _BusyKey("first")
    key.row = middle
    return ({"first": 0, "second": 0}, middle, {key: 3, "second": 4})


def _busy_zone_rows(value: object) -> tuple[Mapping[str, object], ...]:
    last: dict[str, object] = {"first": _ZONED, "second": value}
    busy = datetime(2020, 1, 1, tzinfo=_BusyZone(last))
    return ({"first": _ZONED, "second": 0}, {"first": busy, "second": 1}, last)


@pytest.mark.parametrize(
    ("kind", "make", "value", "refused"),
    [
        pytest.param("int", _busy_key_rows, 2, False, id="key"),
        pytest.param("int", _busy_key_rows, 2**63, True, id="key-refused"),
        pytest.param("timestamp", _busy_zone_rows, 2, False, id="zone"),
        pytest.param("timestamp", _busy_zone_rows, 2**63, False, id="zone-mended"),
    ],
)
def test_a_row_that_changes_another_one_is_read_in_its_turn(
    tmp_path: Path, kind: str, make: Any, value: int, refused: bool
) -> None:
    import duckdb

    columns = (ColumnSpec("first", kind, True), ColumnSpec("second", "int", True))
    path = tmp_path / "single.parquet"
    if refused:
        with pytest.raises(duckdb.ConversionException):
            _bytes_of_single_rows(path, columns, make(value))
        with pytest.raises(duckdb.ConversionException):
            _per_row_bytes(tmp_path, columns, make(value))
        assert not (tmp_path / "per.parquet").exists()
        return
    assert _per_row_bytes(tmp_path, columns, make(value)) == _bytes_of_single_rows(
        path, columns, make(value)
    )


class _FalseName(type):
    def __repr__(cls) -> str:
        return repr(int)


class _Disguised(int, metaclass=_FalseName):
    """A number whose class gives the name of the plain one."""


class _OwnText(str):
    """A text that is no plain one."""


class _OwnShift(timedelta):
    """A distance to UTC that is no plain one."""


_OWN_ZONE = timezone(_OwnShift(hours=3))


@pytest.mark.parametrize(
    ("column", "row", "by_row"),
    [
        pytest.param(_held("timestamp"), {"held": _NAIVE}, False, id="no-zone"),
        pytest.param(_held("timestamp"), {"held": _ZONED}, False, id="fixed-zone"),
        pytest.param(
            _held("timestamp"),
            {"held": _NAIVE.replace(tzinfo=_OWN_ZONE)},
            True,
            id="own-shift",
        ),
        pytest.param(
            _held("timestamp"),
            {"held": _NAIVE.replace(tzinfo=_BusyZone({}))},
            True,
            id="own-zone",
        ),
        pytest.param(_held("int"), {"held": _OwnText("1")}, True, id="own-text"),
        pytest.param(_held("int"), {"held": _Disguised(1)}, True, id="false-name"),
        pytest.param(_held("int"), {_OwnText("held"): 1}, True, id="own-key"),
        pytest.param(
            ColumnSpec(_OwnText("held"), "int", True),
            {"held": 1},
            True,
            id="own-column",
        ),
        pytest.param(
            ColumnSpec("held", _OwnText("int"), True), {"held": 1}, True, id="own-type"
        ),
    ],
)
def test_an_object_of_an_own_class_sends_its_part_row_by_row(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    column: ColumnSpec,
    row: dict[str, object],
    by_row: bool,
) -> None:
    path = tmp_path / "counted.parquet"
    found = _count_statements(monkeypatch, path, (column,), (row,) * 40)
    assert (found > 40) is by_row


class _BusyTable(TableWrite):
    """A table that adds one to its last value when its columns are read."""

    def __getattribute__(self, name: str) -> Any:
        if name == "columns":
            object.__getattribute__(self, "rows")[-1]["held"] += 1
        return object.__getattribute__(self, name)


@pytest.mark.parametrize("make", [dict, _OwnRow])
def test_the_columns_are_read_again_for_each_row(tmp_path: Path, make: Any) -> None:
    """Once for the table, once for the statement, once for each of two rows."""
    import duckdb

    path = tmp_path / "busy.parquet"
    columns = (_held("int"),)
    rows = (make(held=0), make(held=0))
    _write_parquet(path, _BusyTable("invented_rows", columns, rows), "[]")
    connection = duckdb.connect()
    try:
        found = connection.execute("SELECT held FROM read_parquet(?)", [str(path)])
        assert found.fetchall() == [(0,), (4,)]
    finally:
        connection.close()
    refused = tmp_path / "refused.parquet"
    rows = (make(held=0), make(held=2**63 - 4))
    with pytest.raises(duckdb.ConversionException):
        _write_parquet(refused, _BusyTable("invented_rows", columns, rows), "[]")
    assert not refused.exists()


class _OwnColumns(tuple[ColumnSpec, ...]):
    """Columns that are no plain tuple."""

    __slots__ = ()


class _OwnColumn(ColumnSpec):
    """A column that is no plain one."""


@pytest.mark.parametrize(
    "columns",
    [
        pytest.param(_OwnColumns((_held("int"),)), id="own-columns"),
        pytest.param((_OwnColumn("held", "int", True),), id="own-column-class"),
    ],
)
def test_columns_of_an_own_class_send_the_table_row_by_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, columns: tuple[ColumnSpec, ...]
) -> None:
    path = tmp_path / "counted.parquet"
    rows = _held_rows(*range(40))
    assert _count_statements(monkeypatch, path, columns, rows) > 40


def test_after_an_object_of_an_own_class_every_row_goes_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(public_only, "_ROWS_PER_INSERT", 10)
    path = tmp_path / "counted.parquet"
    rows = (_OwnRow(held=0), *_held_rows(*range(40)))
    assert _count_statements(monkeypatch, path, (_held("int"),), rows) > 41
    assert _count_statements(monkeypatch, path, (_held("int"),), rows[1:]) < 15


class _EndingColumn(ColumnSpec):
    """A column whose type can be read once; the second reading ends an iteration."""

    def __getattribute__(self, name: str) -> Any:
        if name == "logical_type":
            seen = object.__getattribute__(self, "__dict__")
            seen["seen"] = seen.get("seen", 0) + 1
            if seen["seen"] > 1:
                raise StopIteration
        return object.__getattribute__(self, name)


def test_a_column_that_ends_an_iteration_is_refused_as_before(tmp_path: Path) -> None:
    columns = (_EndingColumn("held", "int", True),)
    path = tmp_path / "refused.parquet"
    with pytest.raises(RuntimeError, match="generator raised StopIteration"):
        _write_parquet(path, TableWrite("invented_rows", columns, _held_rows(1)), "[]")
    assert not path.exists()


class _LastRows(tuple[dict[str, object], ...]):
    """Rows that set their first value once nobody holds them any more."""

    __slots__ = ()

    def __iter__(self) -> Any:
        return iter((self[0],))

    def __del__(self) -> None:
        self[0]["held"] = 7


class _FreshRows(TableWrite):
    """A table that gives its rows as a new object after the first reading."""

    def __getattribute__(self, name: str) -> Any:
        found = object.__getattribute__(self, name)
        if name != "rows":
            return found
        seen = object.__getattribute__(self, "__dict__")
        seen["seen"] = seen.get("seen", 0) + 1
        return found if seen["seen"] == 1 else _LastRows(found)


def test_rows_are_let_go_before_their_first_row_is_written(tmp_path: Path) -> None:
    import duckdb

    path = tmp_path / "fresh.parquet"
    columns = (_held("int"),)
    _write_parquet(path, _FreshRows("invented_rows", columns, _held_rows(0)), "[]")
    connection = duckdb.connect()
    try:
        found = connection.execute("SELECT held FROM read_parquet(?)", [str(path)])
        assert found.fetchall() == [(7,)]
    finally:
        connection.close()


class _BusyName(str):
    """A name that stays itself in quotes and sets a later value when it is written.

    The third writing is the copy to the file, after every row was inserted.
    """

    row: dict[str, object]
    seen: list[int]

    def _with(self, text: str) -> _BusyName:
        name = _BusyName(text)
        name.row, name.seen = self.row, self.seen
        return name

    def __radd__(self, other: str) -> _BusyName:
        return self._with(other + str(self))

    def __add__(self, other: str) -> _BusyName:
        return self._with(str(self) + other)

    def __str__(self) -> str:
        return "".join(self)

    def __format__(self, form: str) -> str:
        self.seen.append(1)
        if len(self.seen) == 3:
            self.row["held"] = 7
        return str(self)


@pytest.mark.parametrize("value", [0, 2**63], ids=["kept", "refused"])
def test_a_name_of_an_own_class_is_written_as_often_as_before(
    tmp_path: Path, value: int
) -> None:
    import duckdb

    name = _BusyName("invented_rows")
    name.row, name.seen = {"held": value}, []
    table = TableWrite(name, (_held("int"),), (name.row,))
    path = tmp_path / "named.parquet"
    if value:
        with pytest.raises(duckdb.ConversionException):
            _write_parquet(path, table, "[]")
        assert not path.exists()
        return
    _write_parquet(path, table, "[]")
    assert name.row["held"] == 7
    connection = duckdb.connect()
    try:
        found = connection.execute("SELECT held FROM read_parquet(?)", [str(path)])
        assert found.fetchall() == [(0,)]
    finally:
        connection.close()


def test_a_value_refused_in_a_later_batch_leaves_no_release_file(
    tmp_path: Path,
) -> None:
    """The lineage tables are written first, so their files have to go as well."""
    import duckdb

    rows = tuple(_row(f"invented-{index}") for index in range(2200))
    late = {**rows[2100], "value": Decimal("123456789012345.1")}
    census = _table((*rows[:2100], late, *rows[2101:]))
    tables = _with_chain((census,))
    folder = tmp_path / "release"
    with pytest.raises(duckdb.ConversionException):
        write_public_only(folder, _scalars(), _sources(), (*tables[1:], census))
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize("shapes", [False, True], ids=["plain", "shapes"])
def test_a_table_past_one_row_group_reads_back_as_given(
    tmp_path: Path, shapes: bool
) -> None:
    """The content and the order are the promise here, not the bytes."""
    import duckdb

    columns = (ColumnSpec("number", "int", False), _held("decimal(18,4)"))
    values: list[object] = [None, Decimal("1.2500"), Decimal("-7.0001")]
    if shapes:
        columns = (columns[0], _SHAPE)
        values = [None, _point(), struct.pack("<BI2d", 1, 1, 3.0, 4.0)]
    given_rows = [(index, values[index % 3]) for index in range(_ROW_GROUP_ROWS)]
    path = tmp_path / "long.parquet"
    rows = tuple({"number": number, "held": held} for number, held in given_rows)
    _write_parquet(path, TableWrite("invented_rows", columns, rows), "[]")
    held = "ST_AsWKB(held)" if shapes else "held"
    connection = duckdb.connect()
    try:
        found = connection.execute(
            f"SELECT number, {held} FROM read_parquet(?, file_row_number=true) "
            "ORDER BY file_row_number",
            [str(path)],
        ).fetchall()
    finally:
        connection.close()
    assert _row_group_count(path) > 1
    assert found == given_rows


_MEASURE_TEST_ROWS = 100
_MEASURE_FILE_SECONDS = "0.250000"
_MEASURE_FILE_HWM = "4096"
_MEASURE_FILE_TEXT = f"{_MEASURE_FILE_SECONDS} {_MEASURE_FILE_HWM}\n"
_MEASURE_STALE_TEXT = "9.000000 1\n"


def _measure_result_path(folder: Path) -> Path:
    """The file the helper hands the program for the two measured values."""
    return folder / "measure.txt"


def _install_measure_script(monkeypatch: pytest.MonkeyPatch, script: str) -> None:
    monkeypatch.setitem(_measure.__globals__, "_MEMORY_SCRIPT", script)


def _script_writing(body: str) -> str:
    """A child program that can write the helper's result file, then runs body."""
    return (
        "import sys\n"
        "from pathlib import Path\n"
        "folder = Path(sys.argv[3])\n"
        "result = Path(sys.argv[5]) if len(sys.argv) > 5 else folder / 'measure.txt'\n"
        + body
    )


def test_measure_reads_its_file_when_output_holds_a_bar_and_a_second_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T1: extra output, a bar, and a measurement-looking line do not hide the file."""
    _install_measure_script(
        monkeypatch,
        _script_writing(
            "sys.stdout.write('before the measurement\\n')\n"
            "sys.stdout.write("
            "'  45%|####      | 12/27 [00:03<00:04,  3.21it/s]\\r')\n"
            "sys.stdout.write('1.234567 8888\\n')\n"
            f"result.write_text({_MEASURE_FILE_TEXT!r}, encoding='utf-8')\n"
            "sys.stdout.write('after the measurement\\n')\n"
        ),
    )
    elapsed, hwm = _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")
    assert elapsed == float(_MEASURE_FILE_SECONDS)
    assert hwm == int(_MEASURE_FILE_HWM)


def test_measure_refuses_when_this_call_writes_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: no file written is a helper error, never a value."""
    _install_measure_script(
        monkeypatch,
        _script_writing(f"print({_MEASURE_FILE_TEXT!r})\n"),
    )
    with pytest.raises(ValueError, match=r"^measure_missing$"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")
    assert not _measure_result_path(tmp_path).is_file()


def test_measure_refuses_a_file_left_by_an_earlier_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: a leftover file is not this call's measurement."""
    leftover = _measure_result_path(tmp_path)
    leftover.write_text(_MEASURE_STALE_TEXT, encoding="utf-8")
    _install_measure_script(
        monkeypatch,
        _script_writing(f"print({_MEASURE_FILE_TEXT!r})\n"),
    )
    with pytest.raises(ValueError, match=r"^measure_missing$"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")


def test_measure_refuses_an_empty_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: an empty file is a helper error, never a value."""
    _install_measure_script(
        monkeypatch,
        _script_writing("result.write_text('', encoding='utf-8')\n"),
    )
    with pytest.raises(ValueError, match=r"^measure_empty$"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")


def test_measure_refuses_one_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: one value is a helper error, never a value."""
    _install_measure_script(
        monkeypatch,
        _script_writing(
            f"result.write_text({_MEASURE_FILE_SECONDS!r} + '\\n', encoding='utf-8')\n"
            f"print({_MEASURE_FILE_SECONDS!r})\n"
        ),
    )
    with pytest.raises(ValueError, match=r"^measure_count$"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")


def test_measure_refuses_three_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: three values are a helper error, never a value."""
    three = f"{_MEASURE_FILE_SECONDS} {_MEASURE_FILE_HWM} 1\n"
    _install_measure_script(
        monkeypatch,
        _script_writing(
            f"result.write_text({three!r}, encoding='utf-8')\nprint({three!r})\n"
        ),
    )
    with pytest.raises(ValueError, match=r"^measure_count$"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")


def test_measure_refuses_a_value_that_is_no_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: a value that is no number is a helper error, never a value."""
    bad = f"fast {_MEASURE_FILE_HWM}\n"
    _install_measure_script(
        monkeypatch,
        _script_writing(
            f"result.write_text({bad!r}, encoding='utf-8')\nprint({bad!r})\n"
        ),
    )
    with pytest.raises(ValueError, match=r"^measure_not_number$"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")


def test_measure_refuses_a_memory_of_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: a memory of 0 is a helper error, never a value."""
    zero = f"{_MEASURE_FILE_SECONDS} 0\n"
    _install_measure_script(
        monkeypatch,
        _script_writing(
            f"result.write_text({zero!r}, encoding='utf-8')\nprint({zero!r})\n"
        ),
    )
    with pytest.raises(ValueError, match=r"^measure_memory_zero$"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")


def test_measure_refuses_a_nonzero_exit_after_the_file_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R3: a written file does not hide a program that ends other than 0."""
    _install_measure_script(
        monkeypatch,
        _script_writing(
            f"result.write_text({_MEASURE_FILE_TEXT!r}, encoding='utf-8')\n"
            f"print({_MEASURE_FILE_TEXT!r})\n"
            "raise SystemExit(1)\n"
        ),
    )
    with pytest.raises(subprocess.CalledProcessError, match=r"exit status 1"):
        _measure(tmp_path, _MEASURE_TEST_ROWS, "stream")
