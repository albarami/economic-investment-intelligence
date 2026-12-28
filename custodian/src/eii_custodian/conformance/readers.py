"""Read a CSV or a Parquet member. Parquet uses the pinned engine's read_parquet."""

import csv
import hashlib
import importlib
import io
from decimal import Decimal
from pathlib import Path
from typing import Any, Self, cast


class ReadFailure(Exception):
    """A table file could not be read."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def sha256_file(path: Path) -> str:
    """Lowercase hexadecimal SHA-256 of the file bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def read_csv_table(path: Path) -> tuple[tuple[str, ...], tuple[dict[str, str], ...]]:
    """Read an RFC 4180 CSV. The first record is the header the caller compares."""
    try:
        text = path.read_text(encoding="utf-8-sig", newline="")
    except UnicodeError as exc:
        raise ReadFailure("UNREADABLE") from exc
    except OSError as exc:
        raise ReadFailure("MISSING_FILE") from exc
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        raise ReadFailure("UNREADABLE") from exc
    if not rows:
        return (), ()
    header = tuple(rows[0])
    records: list[dict[str, str]] = []
    width = len(header)
    for raw in rows[1:]:
        if len(raw) != width:
            raise ReadFailure("ROW_WIDTH")
        records.append({header[index]: raw[index] for index in range(width)})
    return header, tuple(records)


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _quote(name: str) -> str:
    if not name or any(character in name for character in '"\n\r\x00'):
        raise ReadFailure("PARQUET_UNREADABLE")
    return '"' + name + '"'


def _duckdb_error(module: object) -> type[BaseException]:
    candidate = getattr(module, "Error", OSError)
    if isinstance(candidate, type) and issubclass(candidate, BaseException):
        return candidate
    return OSError


class ParquetReader:
    """One engine connection for the Parquet reads of one check run.

    Opening a connection costs far more than a read, so a check run opens one,
    lazily, and closes it on exit. It keeps no view, table or cache keyed on a
    path. The connection is closed after every failed read that began, and the
    next read starts on a fresh connection. An interruption before a read begins
    leaves the connection as the previous successful read left it, and context
    exit closes it. An interruption inside duckdb.connect() or before the reader
    stores the new connection is beyond the reader's reach; whether it closes
    rests on the engine's own destruction, which is not established. The reader
    serves one single-threaded check run and has no lock. kv relies on no session
    setting.
    """

    def __init__(self) -> None:
        self._connection: Any = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the connection, if one is open, retaining ownership on failure."""
        connection = self._connection
        if connection is None:
            return
        try:
            connection.close()
        except BaseException:
            return  # Ownership retained; an enclosing handler or exit retries.
        self._connection = None

    def _open(self, duckdb: Any) -> Any:
        if self._connection is None:
            self._connection = duckdb.connect()
        return self._connection

    def table(
        self, path: Path
    ) -> tuple[tuple[str, ...], tuple[dict[str, str], ...], tuple[str, ...]]:
        """Read one local Parquet file, keeping each column's declared type.

        Values are then text for the semantic checks. DuckDB DESCRIBE supplies the
        physical type (documented for the 2.0 series) before that cast.
        """
        try:
            duckdb = importlib.import_module("duckdb")
            engine_error = _duckdb_error(duckdb)
        except BaseException:
            # A failure before any query is raised as it always was, never as
            # a refusal; the read failed all the same, so a connection held
            # from an earlier read is closed first.
            self.close()
            raise
        try:
            connection = self._open(duckdb)
            connection.execute("SET TimeZone='UTC'")
            described = connection.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)",
                [str(path)],
            ).fetchall()
            names = tuple(str(row[0]) for row in described)
            physical = tuple(str(row[1]) for row in described)
            selected = ", ".join(
                _select_text(name, declared)
                for name, declared in zip(names, physical, strict=False)
            )
            fetched = connection.execute(
                f"SELECT {selected} FROM read_parquet(?)",
                [str(path)],
            ).fetchall()
        except (OSError, ValueError, TypeError, engine_error) as exc:
            self.close()
            raise ReadFailure("PARQUET_UNREADABLE") from exc
        except BaseException:
            self.close()
            raise
        try:
            records = [
                {
                    names[index]: _cell_text(cast(Any, row[index]))
                    for index in range(len(names))
                }
                for row in fetched
            ]
            return names, tuple(records), physical
        except BaseException:
            # A failure while the rows become text is raised as it always was,
            # never as a refusal; the read failed all the same, so the
            # connection is closed first.
            self.close()
            raise

    def kv(self, path: Path, *, keys_only: bool = False) -> dict[str, str]:
        """Decode values strictly, or retain only key presence with empty values."""
        try:
            duckdb = importlib.import_module("duckdb")
            engine_error = _duckdb_error(duckdb)
        except BaseException:
            # A failure before any query is raised as it always was, never as {};
            # the read failed all the same, so a connection held from an earlier
            # read is closed first.
            self.close()
            raise
        try:
            rows = (
                self._open(duckdb)
                .execute(
                    "SELECT key, value FROM parquet_kv_metadata(?)",
                    [str(path)],
                )
                .fetchall()
            )
        except (OSError, ValueError, TypeError, engine_error):
            self.close()
            return {}
        except BaseException:
            self.close()
            raise
        try:
            found: dict[str, str] = {}
            for key, value in rows:
                errors = "replace" if keys_only else "strict"
                text_key = (
                    key.decode("utf-8", errors=errors)
                    if isinstance(key, bytes)
                    else str(key)
                )
                if keys_only:
                    text_value = ""
                elif isinstance(value, bytes):
                    text_value = value.decode("utf-8")
                else:
                    text_value = str(value)
                found[text_key] = text_value
        except BaseException:
            # A key or value that is not UTF-8 raises as it always did, never {};
            # the read failed all the same, so the connection is closed first.
            self.close()
            raise
        return found


def read_parquet_table(
    path: Path, reader: ParquetReader | None = None
) -> tuple[tuple[str, ...], tuple[dict[str, str], ...], tuple[str, ...]]:
    """Read one Parquet file on the check run's reader, or on one of its own."""
    if reader is not None:
        return reader.table(path)
    with ParquetReader() as own:
        return own.table(path)


def _select_text(name: str, declared: str) -> str:
    quoted = _quote(name)
    normal = declared.upper().replace(" ", "")
    if normal.startswith("GEOMETRY"):
        return (
            f"CASE WHEN {quoted} IS NULL THEN NULL "
            f"ELSE 'WKB:' || hex(CAST({quoted} AS BLOB)) END AS {quoted}"
        )
    if normal in {"TIMESTAMPTZ", "TIMESTAMPWITHTIMEZONE"}:
        return (
            f"strftime({quoted} AT TIME ZONE 'UTC', '%Y-%m-%dT%H:%M:%SZ') AS {quoted}"
        )
    return f"CAST({quoted} AS VARCHAR) AS {quoted}"


def parquet_kv(
    path: Path, reader: ParquetReader | None = None, *, keys_only: bool = False
) -> dict[str, str]:
    """Footer metadata; keys_only serves an already-refused undecodable footer."""
    if reader is not None:
        return reader.kv(path, keys_only=True) if keys_only else reader.kv(path)
    with ParquetReader() as own:
        return own.kv(path, keys_only=True) if keys_only else own.kv(path)


def read_table(
    path: Path, reader: ParquetReader | None = None
) -> tuple[tuple[str, ...], tuple[dict[str, str], ...], tuple[str, ...]]:
    """Dispatch on the file suffix. CSV has no physical types."""
    if path.suffix == ".parquet":
        return read_parquet_table(path, reader)
    if path.suffix == ".csv":
        header, rows = read_csv_table(path)
        return header, rows, ()
    raise ReadFailure("FORMAT")
