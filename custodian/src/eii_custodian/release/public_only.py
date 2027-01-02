"""Write one public_only release through DuckDB. The driver is imported inside."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eii_core.manifest import (
    FORBIDDEN_PUBLIC_ONLY,
    ColumnSpec,
    by_name,
    canonical_json,
    engine_versions_reason,
    listed_inputs_reason,
    release_hash,
    schema_document,
    schema_hash,
    written_by_privacy,
)
from eii_core.source_chain import ChainTable, SourceChainRefusal, require_public_chain

_REASONS = frozenset(
    {
        "column_mismatch",
        "duplicate_key",
        "empty_table_list",
        "forbidden_manifest_field",
        "forbidden_table_class",
        "geometry_srid_invalid",
        "guide_price_form_invalid",
        "manifest_key_case",
        "manifest_type_invalid",
        "null_not_allowed",
        "privacy_written_table",
        "release_kind_unsupported",
        "source_link_incomplete",
        "source_link_mismatch",
        "source_link_missing",
        "source_link_unknown",
        "unknown_manifest_key",
        "unknown_table",
    }
)
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_SRID = 4326
_EWKB_FLAG = 0x20000000
_SCHEMA_KEY = "eii_logical_schema"
_WRITER_THREADS = 1
_WRITER_MEMORY_LIMIT = "2GB"
_READ_CHUNK = 65536
# One statement per row costs about a millisecond: millions of rows took hours.
_ROWS_PER_INSERT = 2_048
# These columns take any value as it reads alone; a list first gives all its values
# one scale, zone or width. So they go as lists of their own type only.
_LISTED_ONLY_AS = {"VARCHAR": str, "BOOLEAN": bool, "GEOMETRY": bytes}
_LIST_DIGITS = 38


class WriterRefusal(Exception):
    """A fixed reason. The destination is left without a release."""

    def __init__(self, reason: str) -> None:
        """Refuse a reason outside the writer's closed list."""
        if reason not in _REASONS:
            message = "refusal reason invalid"
            raise ValueError(message)
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class TableWrite:
    """One table to write: its declared columns and its invented rows."""

    name: str
    columns: tuple[ColumnSpec, ...]
    rows: tuple[Mapping[str, object], ...]


@dataclass(frozen=True)
class RowSpool:
    """Rows of one table as NDJSON on the staging disk, with their count."""

    path: Path
    row_count: int


def write_public_only(
    destination: Path,
    scalars: Mapping[str, object],
    sources: Sequence[Mapping[str, object]],
    tables: Sequence[TableWrite],
    *,
    artefacts: Sequence[Mapping[str, object]] = (),
    listed_inputs: Sequence[Mapping[str, object]] = (),
) -> str:
    """Write Parquet tables and a canonical manifest. Return the release id.

    ``listed_inputs`` names a file read outside the release with its hash; the
    field is written only when an entry is listed (L-1509).
    """
    _refuse_scalars(scalars)
    if listed_inputs:
        listed = listed_inputs_reason(list(listed_inputs))
        if listed is not None:
            raise WriterRefusal(listed)
    if len(tables) == 0:
        raise WriterRefusal("empty_table_list")
    for table in tables:
        _refuse_table(table)
    _refuse_chain(sources, tables)
    destination.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    try:
        table_dir = destination / "tables"
        table_dir.mkdir()
        created.append(table_dir)
        entries: list[dict[str, object]] = []
        for table in tables:
            path = table_dir / f"{table.name}.parquet"
            schema_text = canonical_json(schema_document(table.columns))
            _write_parquet(path, table, schema_text)
            catalogue = by_name(table.name)
            if catalogue is None:
                raise WriterRefusal("unknown_table")
            entries.append(
                {
                    "file": f"tables/{table.name}.parquet",
                    "grain": catalogue.grain,
                    "name": table.name,
                    "provenance_class": catalogue.manifest_class,
                    "row_count": len(table.rows),
                    "schema_sha256": schema_hash(table.columns),
                    "sha256": _file_sha256(path),
                }
            )
        document: dict[str, object] = {
            "artefacts": list(artefacts),
            "build_id": scalars["build_id"],
            "built_at": scalars["built_at"],
            "code_version": scalars["code_version"],
            "engine_versions": scalars["engine_versions"],
            "release_contract_version": scalars["release_contract_version"],
            "release_kind": "public_only",
            "rules_version_id": scalars["rules_version_id"],
            "sources": list(sources),
            "tables": entries,
        }
        if listed_inputs:
            document["listed_inputs"] = list(listed_inputs)
        document["release_id"] = release_hash(document)
        manifest_path = destination / "manifest.json"
        manifest_path.write_bytes(canonical_json(document).encode("utf-8"))
        created.append(manifest_path)
    except WriterRefusal:
        _remove(created)
        raise
    except Exception:
        _remove(created)
        raise
    release_id = document["release_id"]
    if type(release_id) is not str:
        raise WriterRefusal("unknown_table")
    return release_id


def _refuse_scalars(scalars: Mapping[str, object]) -> None:
    for key in scalars:
        if key in FORBIDDEN_PUBLIC_ONLY:
            raise WriterRefusal("forbidden_manifest_field")
    kind = scalars.get("release_kind", "public_only")
    if kind != "public_only":
        raise WriterRefusal("release_kind_unsupported")
    required = (
        "build_id",
        "built_at",
        "code_version",
        "engine_versions",
        "release_contract_version",
        "rules_version_id",
    )
    for key in required:
        if key not in scalars:
            raise WriterRefusal("column_mismatch")
    reason = engine_versions_reason(scalars.get("engine_versions"))
    if reason is not None:
        raise WriterRefusal(reason)


def _refuse_chain(
    sources: Sequence[Mapping[str, object]],
    tables: Sequence[TableWrite],
) -> None:
    """The source chain is refused before any release file is written."""
    try:
        require_public_chain(
            sources,
            tuple(ChainTable(table.name, table.rows) for table in tables),
        )
    except SourceChainRefusal as fault:
        raise WriterRefusal(fault.reason) from None


def _refuse_table(table: TableWrite) -> None:
    catalogue = by_name(table.name)
    if catalogue is None:
        raise WriterRefusal("unknown_table")
    if catalogue.manifest_class in {"protected", "simulated"}:
        raise WriterRefusal("forbidden_table_class")
    if written_by_privacy(catalogue):
        raise WriterRefusal("privacy_written_table")
    expected = [column.name for column in table.columns]
    if len(expected) != len(set(expected)):
        raise WriterRefusal("column_mismatch")
    for column in table.columns:
        if column.logical_type == "geometry" and (
            column.srid != _SRID or not column.geometry_type
        ):
            raise WriterRefusal("geometry_srid_invalid")
    for row in table.rows:
        if set(row) != set(expected):
            raise WriterRefusal("column_mismatch")
        if table.name == "pub_land_price":
            _refuse_land_price(row)
        for column in table.columns:
            value = row[column.name]
            if value is None and not column.nullable:
                raise WriterRefusal("null_not_allowed")
            if column.logical_type == "geometry" and value is not None:
                if type(value) is not bytes or _embedded_srid(value) not in {
                    None,
                    _SRID,
                }:
                    raise WriterRefusal("geometry_srid_invalid")


def _refuse_land_price(row: Mapping[str, Any]) -> None:
    """Refuse a mixed, incomplete, empty or unordered guide-price form."""
    single, low, high = (
        row.get(name) for name in ("guide_price", "guide_price_low", "guide_price_high")
    )
    if not (
        (single is not None and low is None and high is None)
        or (single is None and low is not None and high is not None and low < high)
    ):
        raise WriterRefusal("guide_price_form_invalid")


def _embedded_srid(value: bytes) -> int | None:
    if len(value) < 9:
        return None
    order = value[0]
    if order == 1:
        kind = int.from_bytes(value[1:5], "little")
        if kind & _EWKB_FLAG:
            return int.from_bytes(value[5:9], "little")
        return None
    if order == 0:
        kind = int.from_bytes(value[1:5], "big")
        if kind & _EWKB_FLAG:
            return int.from_bytes(value[5:9], "big")
    return None


def write_parquet_from_spool(
    path: Path,
    name: str,
    columns: tuple[ColumnSpec, ...],
    spool: Path,
    schema_text: str,
) -> None:
    """Write one Parquet file from an NDJSON spool.

    The connection is pinned to one thread, insertion order, a 2GB memory
    limit, a temp directory on the spool's folder and UTC. Geometry values
    are the hex text of WKB (``wkb_hex``); ``read_ndjson`` rejects that text
    as GEOMETRY, so those columns are read as VARCHAR and projected with
    ``ST_GeomFromWKB(from_hex(...))``. Every other column uses ``_duck_type``.
    A geometry table is loaded as its first row, then the rest. Geometry
    tables written per row have a first Parquet row group of 122,881 rows
    when they hold more rows than that (observed at 250,000); a smaller
    table is one group. The ``COPY`` options are the per-row writer's.
    """
    _write_spooled_parquet(path, name, columns, spool, schema_text)


def _write_parquet(path: Path, table: TableWrite, schema_text: str) -> None:
    """Write one table from its rows: as lists if all in it is plain, else in turn.

    The promise is the content and its order: past one row group the bytes can
    differ from a file written row by row, whose groups depended on the load.
    """
    import duckdb

    connection = duckdb.connect()
    try:
        connection.execute(_utc_statement())
        columns = table.columns
        quoted, create_table = _create_table_sql(table.name, columns)
        connection.execute(create_table)
        if table.rows:
            if _plain_table(connection, table):
                _insert_batches(connection, quoted, table)
            else:
                holders = ", ".join(
                    "CAST(? AS GEOMETRY)" if column.logical_type == "geometry" else "?"
                    for column in table.columns
                )
                insert = f"INSERT INTO {quoted} VALUES ({holders})"
                for row in table.rows:
                    connection.execute(
                        insert,
                        [row[column.name] for column in table.columns],
                    )
        _copy_table(connection, quoted, path, schema_text, columns)
    finally:
        connection.close()


def _plain_table(connection: Any, table: TableWrite) -> bool:
    """True when no code of a caller can run while the table is read.

    The assembly builds such tables only. This looks with "is" alone: a comparison,
    a hash or a text of an own object could already change a row not yet read.
    """
    if not (
        type(table) is TableWrite
        and type(table.name) is str
        and type(table.columns) is tuple
        and type(table.rows) is tuple
    ):
        return False
    for column in table.columns:
        if not (
            type(column) is ColumnSpec
            and type(column.name) is str
            and type(column.logical_type) is str
        ):
            return False
    # The types of a day, a time, an amount, a fixed zone and its shift.
    first, second, third = connection.execute(
        "SELECT DATE '2000-01-01', TIMESTAMP '2000-01-01', CAST(0.5 AS DECIMAL(2,1))"
    ).fetchone()
    day, moment, amount = type(first), type(second), type(third)
    zone = type(second.fromisoformat("2000-01-01T00:00:00+00:00").tzinfo)
    shift = type(second - second)
    for row in table.rows:
        if type(row) is not dict:
            return False
        for key in row:
            if type(key) is not str:
                return False
        for value in row.values():
            kind = type(value)
            if kind is moment:
                held: Any = value
                if held.tzinfo is not None and not (
                    type(held.tzinfo) is zone and type(held.utcoffset()) is shift
                ):
                    return False
            elif not (
                value is None
                or kind is str
                or kind is int
                or kind is amount
                or kind is float
                or kind is day
                or kind is bool
                or kind is bytes
            ):
                return False
    return True


def _insert_batches(connection: Any, quoted: str, table: TableWrite) -> None:
    """Insert the rows of a plain table in their order, as lists where that is exact.

    The first row goes alone: a geometry table then keeps its row groups.
    """
    rows, columns = table.rows, table.columns
    single = [
        "CAST(? AS GEOMETRY)" if column.logical_type == "geometry" else "?"
        for column in columns
    ]
    one_row = f"INSERT INTO {quoted} VALUES ({', '.join(single)})"
    listed = [
        # Geometry travels as its bytes.
        f"unnest(CAST(? AS {_duck_type(column).replace('GEOMETRY', 'BLOB')}[])) "
        f"AS v{place}"
        for place, column in enumerate(columns)
    ]
    values = [text.replace("?", f"v{place}") for place, text in enumerate(single)]
    many_rows = (
        f"INSERT INTO {quoted} SELECT {', '.join(values)} "
        f"FROM (SELECT {', '.join(listed)})"
    )
    for start in (0, *range(1, len(rows), _ROWS_PER_INSERT)):
        part = rows[start : start + _ROWS_PER_INSERT if start else 1]
        if not _insert_lists(connection, many_rows, columns, part):
            for row in part:
                connection.execute(one_row, [row[column.name] for column in columns])


def _insert_lists(
    connection: Any,
    statement: str,
    columns: tuple[ColumnSpec, ...],
    part: tuple[Mapping[str, object], ...],
) -> bool:
    """Insert the part as one list per column. False: nothing went, go row by row.

    A part with a missing value, or one that the engine refuses as lists, goes row
    by row too, and the statement for one row then accepts or refuses as before.
    """
    try:
        held = [[row[column.name] for row in part] for column in columns]
        exact = all(
            _exact_as_list(column, kept)
            for column, kept in zip(columns, held, strict=True)
        )
        if exact:
            connection.execute(statement, held)
    except Exception:
        return False
    return exact


def _exact_as_list(column: ColumnSpec, values: list[object]) -> bool:
    """True when a list keeps each value as it is alone: one type beside null.

    The engine gives a list of decimals one type of at most 38 digits, so their
    longest whole part and their longest fraction have to fit into it together.
    """
    kinds = {type(value) for value in values if value is not None}
    only = _LISTED_ONLY_AS.get(_duck_type(column))
    if len(kinds) > 1 or (only is not None and not kinds <= {only}):
        return False
    amounts: list[Any] = [value for value in values if hasattr(value, "as_tuple")]
    if not all(amount.is_finite() for amount in amounts):
        return False
    whole = max((amount.adjusted() + 1 for amount in amounts), default=0)
    places = max((-amount.as_tuple().exponent for amount in amounts), default=0)
    return max(whole, 0) + max(places, 0) <= _LIST_DIGITS


def _write_spooled_parquet(
    path: Path,
    name: str,
    columns: tuple[ColumnSpec, ...],
    spool: Path,
    schema_text: str,
    *,
    threads: int = _WRITER_THREADS,
    preserve_insertion_order: bool = True,
    memory_limit: str = _WRITER_MEMORY_LIMIT,
    copy_extra: str = "",
) -> None:
    """Load ``spool`` and copy it. Keyword arguments are the tests' plants."""
    import duckdb

    connection = duckdb.connect()
    try:
        for statement in _spool_settings(
            spool.parent,
            threads=threads,
            preserve_insertion_order=preserve_insertion_order,
            memory_limit=memory_limit,
        ):
            connection.execute(statement)
        quoted, create_table = _create_table_sql(name, columns)
        connection.execute(create_table)
        if _spool_has_row(spool):
            _load_spool(connection, quoted, columns, spool)
        _copy_table(connection, quoted, path, schema_text, columns, extra=copy_extra)
    finally:
        connection.close()


def _utc_statement() -> str:
    return "SET TimeZone='UTC'"


def _create_table_sql(name: str, columns: tuple[ColumnSpec, ...]) -> tuple[str, str]:
    """Quoted table name and the one CREATE TABLE both writers execute."""
    quoted = _quote(name)
    definitions = ", ".join(
        f"{_quote(column.name)} {_duck_type(column)}" for column in columns
    )
    return quoted, f"CREATE TABLE {quoted} ({definitions})"


def _spool_settings(
    temp_directory: Path,
    *,
    threads: int,
    preserve_insertion_order: bool,
    memory_limit: str = _WRITER_MEMORY_LIMIT,
) -> tuple[str, ...]:
    """Session pins for the spool writer. ``2GB`` is the engine's decimal unit."""
    preserve = "true" if preserve_insertion_order else "false"
    return (
        f"SET threads={threads}",
        f"SET preserve_insertion_order={preserve}",
        f"SET memory_limit={_sql_literal(memory_limit)}",
        f"SET temp_directory={_sql_literal(str(temp_directory))}",
        _utc_statement(),
    )


def _spool_has_row(spool: Path) -> bool:
    """True when the spool has a non-blank byte. The file is not loaded."""
    with spool.open("rb") as handle:
        chunk = handle.read(_READ_CHUNK)
        while chunk:
            if chunk.strip() != b"":
                return True
            chunk = handle.read(_READ_CHUNK)
    return False


def _load_spool(
    connection: Any,
    quoted: str,
    columns: tuple[ColumnSpec, ...],
    spool: Path,
) -> None:
    """Load the spool. Geometry uses two inserts so row groups match the per-row writer."""
    statement = _insert_spool_sql(quoted, columns, spool)
    if any(column.logical_type == "geometry" for column in columns):
        connection.execute(f"{statement} LIMIT 1")
        connection.execute(f"{statement} OFFSET 1")
        return
    connection.execute(statement)


def _insert_spool_sql(
    quoted: str,
    columns: tuple[ColumnSpec, ...],
    spool: Path,
) -> str:
    mapping = ", ".join(
        f"{_quote(column.name)}: {_sql_literal(_ndjson_type(column))}"
        for column in columns
    )
    projected = ", ".join(_projection(column) for column in columns)
    return (
        f"INSERT INTO {quoted} SELECT {projected} FROM read_ndjson("
        f"{_sql_literal(str(spool))}, columns={{{mapping}}})"
    )


def _ndjson_type(column: ColumnSpec) -> str:
    if column.logical_type == "geometry":
        return "VARCHAR"
    return _duck_type(column)


def _projection(column: ColumnSpec) -> str:
    quoted = _quote(column.name)
    if column.logical_type == "geometry":
        return f"ST_GeomFromWKB(from_hex({quoted}))"
    return quoted


# In the pinned writer's compact Parquet footer, our schema value is followed
# by STOP, the binary key "geo", then a length-prefixed binary JSON value.
# Anchor there so neither data nor a statistic containing similar text can match.
_ENGINE_GEO = re.compile(
    rb"\x00\x18\x03geo\x18[\x80-\xff]*[\x00-\x7f]"
    rb'({"version":"(1\.0\.0)","primary_column":[^\x00]+})\x00'
)


def _finish_geo(
    path: Path, schema_text: str, names: list[str]
) -> dict[str, Any] | None:
    """Finish a populated footer in place or return the incomplete column map.

    DuckDB 2.0 computes kinds and bounds from the actual WKB. Its 1.0.0
    version field has exactly the width of 1.1.0. Change only those bytes
    in the newly created file, before hashing it or publishing anything.
    """
    with path.open("r+b") as target:
        target.seek(-8, 2)
        size = int.from_bytes(target.read(4), "little")
        start = target.seek(-8 - size, 2)
        footer = target.read(size)
        schema = schema_text.encode()
        match = _ENGINE_GEO.match(footer, footer.rindex(schema) + len(schema))
        if match is None:
            return {}
        specs: dict[str, Any] = json.loads(match[1])["columns"]
        if set(specs) != set(names):
            return specs
        target.seek(start + match.start(2))
        target.write(b"1.1.0")
        return None


def _copy_table(
    connection: Any,
    quoted: str,
    path: Path,
    schema_text: str,
    columns: tuple[ColumnSpec, ...],
    **options: str,
) -> None:
    """Write GeoParquet 1.1 for both the in-memory and the spooled writer."""
    connection.execute(_copy_sql(quoted, path, schema_text, **options))
    names = [column.name for column in columns if column.logical_type == "geometry"]
    if not names:
        return
    specs = _finish_geo(path, schema_text, names)
    if specs is None:
        return
    # DuckDB omits all-null columns, including those of a zero-row table.
    # Check each absence against the staged values before supplying an empty
    # type list. Copy as WKB so the engine cannot emit a second geo key.
    checks = ", ".join(f"count({_quote(name)})" for name in names)
    counts = connection.execute(f"SELECT {checks} FROM {quoted}").fetchone()
    populated = {name for name, count in zip(names, counts, strict=True) if count}
    if set(specs) != populated:
        raise WriterRefusal("column_mismatch")
    for name in names:
        specs.setdefault(name, {"encoding": "WKB", "geometry_types": []})
    geo = json.dumps(
        {"version": "1.1.0", "primary_column": names[0], "columns": specs},
        separators=(",", ":"),
        allow_nan=False,
    )
    wkb = ", ".join(f"ST_AsWKB({_quote(name)}) AS {_quote(name)}" for name in names)
    source = f"(SELECT * REPLACE ({wkb}) FROM {quoted})"
    connection.execute(_copy_sql(source, path, schema_text, geo, **options))


def _copy_sql(
    quoted: str,
    path: Path,
    schema_text: str,
    geo: str | None = None,
    *,
    extra: str = "",
) -> str:
    """The engine COPY, plus extra options only for the option plant."""
    metadata = f"{_SCHEMA_KEY}: {_sql_literal(schema_text)}"
    if geo is not None:
        metadata += f", geo: {_sql_literal(geo)}"
    options = f"FORMAT PARQUET, KV_METADATA {{{metadata}}}"
    if extra != "":
        options = f"{options}, {extra}"
    return f"COPY {quoted} TO {_sql_literal(str(path))} ({options})"


def _duck_type(column: ColumnSpec) -> str:
    logical = column.logical_type
    if logical in {"string", "month"}:
        return "VARCHAR"
    if logical in {"int", "cell"}:
        return "BIGINT"
    if logical.startswith("decimal("):
        return logical.upper()
    if logical == "bool":
        return "BOOLEAN"
    if logical == "date":
        return "DATE"
    if logical == "timestamp":
        return "TIMESTAMPTZ"
    if logical == "geometry":
        return "GEOMETRY"
    raise WriterRefusal("column_mismatch")


def _quote(name: str) -> str:
    if _IDENT.fullmatch(name) is None:
        raise WriterRefusal("unknown_table")
    return '"' + name + '"'


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _remove(created: list[Path]) -> None:
    for path in reversed(created):
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
