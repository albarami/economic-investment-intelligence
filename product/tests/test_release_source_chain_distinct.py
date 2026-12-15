"""Distinct source-chain reads against a kept copy of the row-wise read.

The copy below is the base ``_select`` behaviour. The production read is
compared with it on invented Parquet only. Two threads make an unordered
grouping of the mixed-fault ids come back in a different order from first
occurrence; the production ``ORDER BY`` is what keeps that order.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from eii_core.manifest import ColumnSpec, by_name
from eii_core.source_chain import (
    SOURCE_KEYS,
    ChainTable,
    SourceChainRefusal,
    require_public_chain,
)
from eii_product.store import release_shape
from eii_product.store.release_check import ReleaseRefusal
from eii_product.store.release_shape import require_source_chain

_PUBLIC = "pub_census_national"
_BARE = "pub_place"
_NON_PUBLIC = "grid_cell"
_CITED = "INVENTED-cited"
_UNKNOWN = "INVENTED-unknown"
_UNCITED = "INVENTED-uncited"
_REGISTRY = (
    "source_registry",
    (*SOURCE_KEYS, "kind", "origin", "terms_words", "terms_read_on"),
)
_LINEAGE = (
    "fact_lineage",
    ("source_id", "table_name", "transform", "input_class"),
)
_THREADS = 2
_FILLER_COUNT = 24
_TRANSFORM = "invented.hold@v1"
_PASS = "pass"


@dataclass(frozen=True)
class _TableFile:
    """One invented Parquet table."""

    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]


@dataclass(frozen=True)
class _Sides:
    """The production read and the row-wise reference over one release."""

    reason_new: str
    reason_old: str
    rows_new: dict[str, tuple[dict[str, object], ...]]
    rows_old: dict[str, tuple[dict[str, object], ...]]


def _source(source_id: str) -> dict[str, str]:
    body = {
        "licence": "INVENTED-licence",
        "licence_basis": "dataset",
        "publisher": "INVENTED-publisher",
        "retrieved_on": "2026-11-20",
        "sha256": "bc" * 32,
        "source_id": source_id,
        "title": "INVENTED-dataset",
        "url": "https://invented.invalid/dataset",
    }
    assert set(body) == set(SOURCE_KEYS)
    return body


def _fillers() -> tuple[str, ...]:
    return tuple(f"INVENTED-v{index:02d}" for index in range(_FILLER_COUNT))


def _first(
    rows: tuple[dict[str, object], ...],
) -> tuple[dict[str, object], ...]:
    """Distinct rows in first-occurrence order. This is the specification."""
    seen: set[tuple[tuple[str, object], ...]] = set()
    kept: list[dict[str, object]] = []
    for row in rows:
        token = tuple(sorted(row.items()))
        if token in seen:
            continue
        seen.add(token)
        kept.append(dict(row))
    return tuple(kept)


def _literal(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def _reference_select(
    path: Path,
    columns: tuple[ColumnSpec, ...],
    reader: duckdb.DuckDBPyConnection,
) -> tuple[dict[str, object], ...]:
    """The base row-wise read: every row, in scan order."""
    if len(columns) == 0:
        return ()
    names = ", ".join(f'"{column.name}"' for column in columns)
    fetched = reader.execute(
        f"SELECT {names} FROM read_parquet({_literal(path)})"
    ).fetchall()
    return tuple(
        {column.name: row[index] for index, column in enumerate(columns)}
        for row in fetched
    )


def _reference_rows(
    path: Path,
    name: str,
    columns: tuple[ColumnSpec, ...],
    reader: duckdb.DuckDBPyConnection,
) -> tuple[dict[str, object], ...]:
    """The base ``_chain_rows`` dispatch, calling the row-wise read."""
    catalogue = by_name(name)
    if name == "source_registry":
        wanted = set(_REGISTRY[1])
        return _reference_select(
            path,
            tuple(column for column in columns if column.name in wanted),
            reader,
        )
    if name == "fact_lineage":
        wanted = {"source_id", "table_name", "transform", "input_class"}
        return _reference_select(
            path,
            tuple(column for column in columns if column.name in wanted),
            reader,
        )
    if catalogue is not None and catalogue.manifest_class == "public":
        if not any(column.name == "source_id" for column in columns):
            return ({},)
        return _reference_select(
            path,
            tuple(column for column in columns if column.name == "source_id"),
            reader,
        )
    return ()


def _write_table(
    connection: duckdb.DuckDBPyConnection,
    path: Path,
    columns: tuple[str, ...],
    rows: tuple[tuple[object, ...], ...],
) -> None:
    quoted = ", ".join(f'"{name}" VARCHAR' for name in columns)
    connection.execute(f"CREATE OR REPLACE TABLE invented ({quoted})")
    if rows:
        marks = ", ".join("?" for _ in columns)
        connection.executemany(
            f"INSERT INTO invented VALUES ({marks})",
            [list(row) for row in rows],
        )
    connection.execute(f"COPY invented TO {_literal(path)} (FORMAT PARQUET)")


def _registry_rows(source_ids: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    rows: list[tuple[str, ...]] = []
    for source_id in source_ids:
        source = _source(source_id)
        rows.append(
            (
                *(source[key] for key in SOURCE_KEYS),
                "public_dataset",
                "public",
                "INVENTED terms of this receipt",
                "2026-04-05",
            )
        )
    return tuple(rows)


def _lineage_rows(
    pairs: tuple[tuple[str, str], ...],
) -> tuple[tuple[str, ...], ...]:
    return tuple(
        (source_id, table_name, _TRANSFORM, "public") for source_id, table_name in pairs
    )


def _sides(
    folder: Path,
    *,
    public_ids: tuple[str | None, ...],
    registry_ids: tuple[str, ...],
    cited_ids: tuple[str, ...],
    lineage: tuple[tuple[str, str], ...],
    bare: bool = False,
) -> _Sides:
    tables_dir = folder / "tables"
    tables_dir.mkdir()
    tables = [
        _TableFile("source_registry", _REGISTRY[1], _registry_rows(registry_ids)),
        _TableFile("fact_lineage", _LINEAGE[1], _lineage_rows(lineage)),
    ]
    if bare:
        tables.append(_TableFile(_BARE, ("place_id",), (("INVENTED-place",),)))
    else:
        tables.append(
            _TableFile(
                _PUBLIC,
                ("source_id",),
                tuple((source_id,) for source_id in public_ids),
            )
        )
    writer = duckdb.connect()
    try:
        for table in tables:
            _write_table(
                writer, tables_dir / f"{table.name}.parquet", table.columns, table.rows
            )
    finally:
        writer.close()
    schemas = {
        table.name: tuple(
            ColumnSpec(column, "string", True) for column in table.columns
        )
        for table in tables
    }
    document: dict[str, object] = {
        "tables": [{"name": table.name} for table in tables],
        "sources": [_source(source_id) for source_id in cited_ids],
    }
    reader = duckdb.connect()
    try:
        reader.execute(f"SET threads={_THREADS}")
        rows_old: dict[str, tuple[dict[str, object], ...]] = {}
        rows_new: dict[str, tuple[dict[str, object], ...]] = {}
        built: list[ChainTable] = []
        for table in tables:
            path = tables_dir / f"{table.name}.parquet"
            columns = schemas[table.name]
            old = _reference_rows(path, table.name, columns, reader)
            new = release_shape._chain_rows(path, table.name, columns, reader)
            rows_old[table.name] = old
            rows_new[table.name] = new
            built.append(ChainTable(table.name, old))
        sources = document["sources"]
        assert type(sources) is list
        reason_old = _reference_reason(sources, tuple(built))
        reason_new = _production_reason(folder, document, schemas, reader)
    finally:
        reader.close()
    return _Sides(reason_new, reason_old, rows_new, rows_old)


def _reference_reason(sources: list[object], tables: tuple[ChainTable, ...]) -> str:
    try:
        require_public_chain(sources, tables)
    except SourceChainRefusal as fault:
        return fault.reason
    return _PASS


def _production_reason(
    folder: Path,
    document: dict[str, object],
    schemas: dict[str, tuple[ColumnSpec, ...]],
    reader: duckdb.DuckDBPyConnection,
) -> str:
    try:
        require_source_chain(folder, document, schemas, reader)
    except ReleaseRefusal as fault:
        return fault.reason
    return _PASS


def test_repeated_ids_pass_as_one_value(tmp_path: Path) -> None:
    """Behaviour. Repeated valid ids pass, and the read keeps one of them."""
    sides = _sides(
        tmp_path,
        public_ids=(_CITED, _CITED, _CITED),
        registry_ids=(_CITED,),
        cited_ids=(_CITED,),
        lineage=((_CITED, _PUBLIC),),
    )
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == _PASS
    assert sides.rows_new[_PUBLIC] == _first(sides.rows_old[_PUBLIC])


def test_null_id_refuses_unknown(tmp_path: Path) -> None:
    """Behaviour. A null source id is refused as unknown."""
    sides = _sides(
        tmp_path,
        public_ids=(None, None, None),
        registry_ids=(_CITED,),
        cited_ids=(_CITED,),
        lineage=((_CITED, _PUBLIC),),
    )
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == "source_link_unknown"
    assert sides.rows_new[_PUBLIC] == _first(sides.rows_old[_PUBLIC])


def test_unknown_id_refuses_unknown(tmp_path: Path) -> None:
    """Behaviour. An id absent from the registry is refused as unknown."""
    sides = _sides(
        tmp_path,
        public_ids=(_UNKNOWN, _UNKNOWN),
        registry_ids=(_CITED,),
        cited_ids=(_CITED,),
        lineage=((_CITED, _PUBLIC),),
    )
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == "source_link_unknown"
    assert sides.rows_new[_PUBLIC] == _first(sides.rows_old[_PUBLIC])


def test_uncited_id_refuses_missing(tmp_path: Path) -> None:
    """Behaviour. A registry id that the manifest does not cite is missing."""
    sides = _sides(
        tmp_path,
        public_ids=(_UNCITED, _UNCITED),
        registry_ids=(_CITED, _UNCITED),
        cited_ids=(_CITED,),
        lineage=((_CITED, _PUBLIC),),
    )
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == "source_link_missing"
    assert sides.rows_new[_PUBLIC] == _first(sides.rows_old[_PUBLIC])


def test_mixed_fault_follows_first_occurrence(tmp_path: Path) -> None:
    """Behaviour. Unknown, then an uncited id: the first of those wins."""
    fillers = _fillers()
    sides = _sides(
        tmp_path,
        public_ids=(_UNKNOWN, _UNKNOWN, _UNCITED, *fillers),
        registry_ids=(_UNCITED, *fillers),
        cited_ids=fillers,
        lineage=((fillers[0], _PUBLIC),),
    )
    assert sides.rows_new[_PUBLIC] == _first(sides.rows_old[_PUBLIC])
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == "source_link_unknown"


def test_empty_table_passes(tmp_path: Path) -> None:
    """Behaviour. An empty public table has no row to refuse."""
    sides = _sides(
        tmp_path,
        public_ids=(),
        registry_ids=(_CITED,),
        cited_ids=(_CITED,),
        lineage=((_CITED, _PUBLIC),),
    )
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == _PASS
    assert sides.rows_new[_PUBLIC] == _first(sides.rows_old[_PUBLIC])


def test_public_table_without_source_id_refuses_missing(tmp_path: Path) -> None:
    """Behaviour. A public table with no source_id column is missing."""
    sides = _sides(
        tmp_path,
        public_ids=(),
        registry_ids=(_CITED,),
        cited_ids=(_CITED,),
        lineage=((_CITED, _BARE),),
        bare=True,
    )
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == "source_link_missing"
    assert sides.rows_new[_BARE] == ({},)


def test_lineage_repeat_and_non_public_name_pass(tmp_path: Path) -> None:
    """Behaviour. A repeated lineage tuple and a non-public name still pass."""
    sides = _sides(
        tmp_path,
        public_ids=(_CITED,),
        registry_ids=(_CITED,),
        cited_ids=(_CITED,),
        lineage=(
            (_CITED, _PUBLIC),
            (_CITED, _PUBLIC),
            (_CITED, _PUBLIC),
            (_CITED, _NON_PUBLIC),
        ),
    )
    assert sides.reason_new == sides.reason_old
    assert sides.reason_new == _PASS
    assert sides.rows_new["fact_lineage"] == _first(sides.rows_old["fact_lineage"])
    assert _NON_PUBLIC in {row["table_name"] for row in sides.rows_old["fact_lineage"]}
