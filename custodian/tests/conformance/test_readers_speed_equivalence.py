"""The readers that share one connection per check run return what the old readers did.

The old readers opened one engine connection per read and never closed the one
that read the key-value footer. The reference copies below are those old
functions, kept here only as the reference for the new ones.
"""

import dis
import hashlib
import importlib
import json
import linecache
import sys
import threading
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path
from types import CodeType, FrameType, SimpleNamespace
from typing import Any, NamedTuple, Self, cast

import duckdb
import pytest
from builders import write_parquet, write_release
from feed_builders import parquet_feed
from test_contract_plants import _wage_file, _wage_rows
from test_fourth_pass import _WAGE_TYPES, _wages

from eii_custodian.conformance import readers
from eii_custodian.conformance.readers import (
    ParquetReader,
    ReadFailure,
    parquet_kv,
    read_parquet_table,
    read_table,
)
from eii_custodian.conformance.release import check_release

# Reference: the readers of head 494e2bb, the text that
# `git show 494e2bb:custodian/src/eii_custodian/conformance/readers.py` prints
# from `def _cell_text` to the line before `def read_table`, character for
# character, with these renames only, each on its `def` line, so that the two
# old functions can sit beside the implementation's functions of the same name:
#   read_parquet_table -> _old_read_parquet_table
#   parquet_kv         -> _old_parquet_kv
# Nothing else is renamed: the four helpers keep their names (this file imports
# none of the implementation's helpers), and the local name `duckdb` inside the
# two functions is the old text too. `ReadFailure` is not copied: the reference
# raises the implementation's class, whose text is the same at both heads.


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


def _old_read_parquet_table(
    path: Path,
) -> tuple[tuple[str, ...], tuple[dict[str, str], ...], tuple[str, ...]]:
    """Read one local Parquet file, keeping each column's declared type.

    Values are then text for the semantic checks. DuckDB DESCRIBE supplies the
    physical type (documented for the 2.0 series) before that cast.
    """
    duckdb = importlib.import_module("duckdb")
    engine_error = _duckdb_error(duckdb)
    try:
        connection = duckdb.connect()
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
        raise ReadFailure("PARQUET_UNREADABLE") from exc
    records = [
        {names[index]: _cell_text(cast(Any, row[index])) for index in range(len(names))}
        for row in fetched
    ]
    return names, tuple(records), physical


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


def _old_parquet_kv(path: Path) -> dict[str, str]:
    """Key-value metadata of one Parquet file. An unreadable footer yields nothing."""
    duckdb = importlib.import_module("duckdb")
    engine_error = _duckdb_error(duckdb)
    try:
        rows = (
            duckdb.connect()
            .execute(
                "SELECT key, value FROM parquet_kv_metadata(?)",
                [str(path)],
            )
            .fetchall()
        )
    except (OSError, ValueError, TypeError, engine_error):
        return {}
    found: dict[str, str] = {}
    for key, value in rows:
        text_key = key.decode("utf-8") if isinstance(key, bytes) else str(key)
        if isinstance(value, bytes):
            text_value = value.decode("utf-8")
        else:
            text_value = str(value)
        found[text_key] = text_value
    return found


# Outcomes compared as text, so a type or value difference shows.


def _outcome(read: Callable[[Path], object], path: Path) -> str:
    try:
        result = read(path)
    except ReadFailure as exc:
        cause = exc.__cause__
        return repr(
            (
                "refused",
                exc.reason,
                type(cause).__name__ if cause is not None else None,
                str(cause) if cause is not None else None,
                exc.__suppress_context__,
            )
        )
    return repr(("read", result))


_PLANT_TYPES = {
    "count": "BIGINT",
    "amount": "DECIMAL(18,4)",
    "day": "DATE",
    "flag": "BOOLEAN",
    "stamp": "TIMESTAMPTZ",
    "naive": "TIMESTAMP",
    "share": "DOUBLE",
    "geom": "BLOB",
}
_PLANT_COLUMNS = ("label", *_PLANT_TYPES)
_POINT = "WKB:0101000000000000000000F03F0000000000000040"


def _typed_rows() -> list[dict[str, str]]:
    return [
        {
            "label": "alpha",
            "count": "12",
            "amount": "3.5000",
            "day": "2026-01-31",
            "flag": "true",
            "stamp": "2026-01-31 23:30:00+03",
            "naive": "2026-01-31 23:30:00",
            "share": "0.25",
            "geom": _POINT,
        },
        {
            "label": "it's",
            "count": "",
            "amount": "",
            "day": "",
            "flag": "false",
            "stamp": "",
            "naive": "",
            "share": "",
            "geom": "",
        },
    ]


def _specimens(root: Path) -> list[Path]:
    """Every Parquet file of invented specimens the suites already build."""
    paths: list[Path] = []
    protected = write_release(root / "protected", "protected", {}, complete=True)
    public = write_release(
        root / "public",
        "public_only",
        {
            "pub_labour_sex_municipality": [
                {
                    "municipality_code": "area-alpha",
                    "period": "2026",
                    "sex": "source-category",
                    "indicator": "employed",
                    "value": "12.5000",
                    "unit": "persons",
                    "source_id": "source-alpha",
                }
            ]
        },
        complete=True,
    )
    feed = parquet_feed(
        root / "feed",
        "wages.v1",
        _WAGE_TYPES,
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    for directory in (protected / "tables", public / "tables", feed):
        paths.extend(sorted(directory.glob("*.parquet")))
    typed = root / "typed.parquet"
    write_parquet(typed, _PLANT_COLUMNS, _typed_rows(), _PLANT_TYPES)
    plain = root / "typed_plain.parquet"
    write_parquet(plain, _PLANT_COLUMNS, _typed_rows(), _PLANT_TYPES, geoparquet=False)
    empty = root / "typed_empty.parquet"
    write_parquet(empty, _PLANT_COLUMNS, [], _PLANT_TYPES)
    paths.extend([typed, plain, empty])
    return paths


def _damaged(root: Path) -> list[Path]:
    """Files no reader may accept, and one whose footer cannot be read."""
    root.mkdir(parents=True, exist_ok=True)
    good = root / "good.parquet"
    write_parquet(good, _PLANT_COLUMNS, _typed_rows(), _PLANT_TYPES)
    payload = good.read_bytes()
    truncated = root / "truncated.parquet"
    truncated.write_bytes(payload[: len(payload) // 2])
    garbage = root / "garbage.parquet"
    garbage.write_bytes(b"PAR1" + b"not a parquet body" + b"PAR1")
    empty = root / "empty.parquet"
    empty.write_bytes(b"")
    bad_wkb = root / "bad_wkb.parquet"
    write_parquet(bad_wkb, ("geom",), [{"geom": "RAW:00"}], {"geom": "BLOB"})
    quoted = root / "quoted_name.parquet"
    target = str(quoted).replace("'", "''")
    connection = duckdb.connect()
    connection.execute(f"""COPY (SELECT 1 AS "a""b") TO '{target}' (FORMAT parquet)""")
    connection.close()
    missing = root / "missing.parquet"
    return [truncated, garbage, empty, bad_wkb, quoted, missing, good]


def test_each_read_is_byte_identical_to_the_old_reader(tmp_path: Path) -> None:
    paths = _specimens(tmp_path / "specimens")
    assert len(paths) > 80
    with ParquetReader() as shared:
        for path in paths:
            old_table = _outcome(_old_read_parquet_table, path)
            assert _outcome(read_parquet_table, path) == old_table
            assert _outcome(shared.table, path) == old_table
            assert _outcome(lambda p: read_table(p, shared), path) == old_table
            old_kv = repr(_old_parquet_kv(path))
            assert repr(parquet_kv(path)) == old_kv
            assert repr(shared.kv(path)) == old_kv


def test_a_timestamp_with_zone_reads_as_utc_text(tmp_path: Path) -> None:
    path = tmp_path / "typed.parquet"
    write_parquet(path, _PLANT_COLUMNS, _typed_rows(), _PLANT_TYPES)
    with ParquetReader() as shared:
        _names, rows, physical = shared.table(path)
    assert physical[_PLANT_COLUMNS.index("stamp")] == "TIMESTAMP WITH TIME ZONE"
    assert rows[0]["stamp"] == "2026-01-31T20:30:00Z"
    assert repr(rows) == repr(_old_read_parquet_table(path)[1])


def test_a_damaged_file_is_refused_as_before(tmp_path: Path) -> None:
    paths = _damaged(tmp_path / "damaged")
    for order in (paths, list(reversed(paths))):
        with ParquetReader() as shared:
            for path in order:
                old_table = _outcome(_old_read_parquet_table, path)
                assert _outcome(read_parquet_table, path) == old_table
                assert _outcome(shared.table, path) == old_table
                old_kv = repr(_old_parquet_kv(path))
                assert repr(parquet_kv(path)) == old_kv
                assert repr(shared.kv(path)) == old_kv
    refused = {path.name: _outcome(read_parquet_table, path) for path in paths}
    for name in ("truncated", "garbage", "empty", "bad_wkb", "quoted_name", "missing"):
        assert "'refused', 'PARQUET_UNREADABLE'" in refused[f"{name}.parquet"]
    for name in ("truncated", "garbage", "empty", "missing"):
        assert parquet_kv(tmp_path / "damaged" / f"{name}.parquet") == {}
    assert "geo" in parquet_kv(tmp_path / "damaged" / "bad_wkb.parquet")


class _Opened:
    """Every connection the readers open during one test."""

    def __init__(self) -> None:
        self.connections: list[Any] = []

    def open_ones(self) -> list[Any]:
        still: list[Any] = []
        for connection in self.connections:
            try:
                connection.execute("SELECT 1").fetchall()
            except duckdb.ConnectionException:
                continue
            still.append(connection)
        return still


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Opened]:
    record = _Opened()
    original = duckdb.connect

    def recording(*args: Any, **kwargs: Any) -> Any:
        connection = original(*args, **kwargs)
        record.connections.append(connection)
        return connection

    engine = importlib.import_module("duckdb")
    assert engine is duckdb
    monkeypatch.setattr(duckdb, "connect", recording)
    yield record


def test_a_check_run_opens_one_connection_and_closes_it(
    tmp_path: Path, opened: _Opened
) -> None:
    release = write_release(tmp_path / "typed", "protected", {}, complete=True)
    opened.connections.clear()
    assert check_release(release).verdict == "pass"
    assert len(opened.connections) == 1
    assert opened.open_ones() == []


def test_a_check_run_over_a_damaged_file_leaves_no_connection_open(
    tmp_path: Path, opened: _Opened
) -> None:
    release = write_release(tmp_path / "typed", "protected", {}, complete=True)
    (release / "tables" / "presence_count.parquet").write_bytes(b"PAR1broken")
    opened.connections.clear()
    report = check_release(release)
    assert "PARQUET_UNREADABLE" in {entry.reason for entry in report.entries}
    assert opened.connections
    assert opened.open_ones() == []


def test_a_feed_check_and_single_reads_leave_no_connection_open(
    tmp_path: Path, opened: _Opened
) -> None:
    bundle = parquet_feed(
        tmp_path / "feed",
        "wages.v1",
        _WAGE_TYPES,
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    opened.connections.clear()
    assert _wages(bundle, tmp_path).verdict == "pass"
    assert len(opened.connections) == 1
    path = bundle / "salary_file.parquet"
    read_parquet_table(path)
    parquet_kv(path)
    read_table(path)
    parquet_kv(tmp_path / "missing.parquet")
    assert opened.open_ones() == []


def test_a_rewritten_file_is_read_afresh_within_one_check_run(
    tmp_path: Path, opened: _Opened
) -> None:
    path = tmp_path / "same.parquet"
    write_parquet(path, ("label",), [{"label": "first"}])
    second = tmp_path / "second.parquet"
    write_parquet(second, _PLANT_COLUMNS, _typed_rows(), _PLANT_TYPES)
    old_second = _outcome(_old_read_parquet_table, second)
    old_second_kv = _old_parquet_kv(second)
    opened.connections.clear()
    with ParquetReader() as shared:
        assert shared.table(path)[1] == ({"label": "first"},)
        assert "geo" not in shared.kv(path)
        assert len(opened.connections) == 1
        engine = opened.connections[0]
        settings = dict(
            engine.execute(
                "SELECT name, value FROM duckdb_settings() WHERE name IN "
                "('TimeZone', 'cache_local_files', 'parquet_metadata_cache')"
            ).fetchall()
        )
        assert settings == {
            "TimeZone": "UTC",
            "cache_local_files": "false",
            "parquet_metadata_cache": "false",
        }
        held = engine.execute(
            "SELECT (SELECT count(*) FROM duckdb_tables()) "
            "+ (SELECT count(*) FROM duckdb_views() WHERE NOT internal)"
        ).fetchall()
        assert held == [(0,)]
        path.write_bytes(second.read_bytes())
        assert _outcome(shared.table, path) == old_second
        assert "geo" in old_second_kv
        assert shared.kv(path) == old_second_kv
        path.write_bytes(b"PAR1broken")
        assert "'refused', 'PARQUET_UNREADABLE'" in _outcome(shared.table, path)
        assert shared.kv(path) == {}
    assert opened.open_ones() == []


def _invalid_utf8_footers(root: Path) -> tuple[Path, Path, Path]:
    """A footer whose key is not UTF-8, one whose value is not, and the valid file."""
    root.mkdir(parents=True, exist_ok=True)
    good = root / "good.parquet"
    target = str(good).replace("'", "''")
    connection = duckdb.connect()
    try:
        connection.execute(
            f"COPY (SELECT 'alpha' AS label) TO '{target}' "
            "(FORMAT parquet, KV_METADATA {marker: 'AAAA'})"
        )
    finally:
        connection.close()
    payload = good.read_bytes()
    assert payload.count(b"marker") == 1
    assert payload.count(b"AAAA") == 1
    bad_key = root / "bad_key.parquet"
    bad_key.write_bytes(payload.replace(b"marker", b"mark\xff\xfe"))
    bad_value = root / "bad_value.parquet"
    bad_value.write_bytes(payload.replace(b"AAAA", b"\xff\xfeAA"))
    return bad_key, bad_value, good


def _raised(read: Callable[[Path], object], path: Path) -> str:
    """The exception a read lets through, as text, so any difference shows."""
    with pytest.raises(UnicodeDecodeError) as caught:
        read(path)
    exc = caught.value
    return repr(
        (
            type(exc).__name__,
            exc.args,
            str(exc),
            exc.__cause__,
            exc.__context__,
            exc.__suppress_context__,
        )
    )


def test_an_invalid_utf8_footer_raises_as_before_and_resets_the_connection(
    tmp_path: Path, opened: _Opened
) -> None:
    bad_key, bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    old_good_kv = repr(_old_parquet_kv(good))
    old_good_table = _outcome(_old_read_parquet_table, good)
    assert old_good_kv == repr({"marker": "AAAA"})
    for bad, marker in ((bad_key, rb"b'mark\xff\xfe'"), (bad_value, rb"b'\xff\xfeAA'")):
        old = _raised(_old_parquet_kv, bad)
        assert old.startswith("('UnicodeDecodeError', ('utf-8', " + marker.decode())
        old_bad_table = _outcome(_old_read_parquet_table, bad)
        assert old_bad_table == old_good_table
        opened.connections.clear()
        assert _raised(parquet_kv, bad) == old
        assert len(opened.connections) == 1
        assert opened.open_ones() == []
        opened.connections.clear()
        with ParquetReader() as shared:
            assert repr(shared.kv(good)) == old_good_kv
            assert len(opened.connections) == 1
            assert len(opened.open_ones()) == 1
            assert _raised(shared.kv, bad) == old
            assert len(opened.connections) == 1
            assert opened.open_ones() == []
            assert repr(shared.kv(good)) == old_good_kv
            assert len(opened.connections) == 2
            assert _outcome(shared.table, good) == old_good_table
            assert _outcome(shared.table, bad) == old_bad_table
            assert len(opened.connections) == 2
            assert len(opened.open_ones()) == 1
        assert opened.open_ones() == []


# F4 and the lines beside it: whatever a read does once its query has returned,
# a failure there closes the reader's connection at once and reaches the caller
# as the very exception that was raised, never as a refusal and never as {}.


class _Interruption(BaseException):
    """A planted interruption: no handler of the readers names it."""


_PLANTED_KINDS: tuple[type[BaseException], ...] = (
    MemoryError,
    _Interruption,
    ValueError,
    TypeError,
    OSError,
    duckdb.Error,
)


def test_a_failure_while_converting_rows_propagates_unchanged_and_resets_the_connection(
    tmp_path: Path, opened: _Opened, monkeypatch: pytest.MonkeyPatch
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    old_table = _outcome(_old_read_parquet_table, good)
    old_kv = repr(_old_parquet_kv(good))
    assert "'alpha'" in old_table
    for kind in _PLANTED_KINDS:
        planted = kind("planted")

        def failing(_value: object, planted: BaseException = planted) -> str:
            raise planted

        with monkeypatch.context() as patch:
            patch.setitem(globals(), "_cell_text", failing)
            with pytest.raises(kind) as before:
                _old_read_parquet_table(good)
        assert before.value is planted
        opened.connections.clear()
        with ParquetReader() as shared:
            assert _outcome(shared.table, good) == old_table
            assert len(opened.connections) == 1
            assert len(opened.open_ones()) == 1
            with monkeypatch.context() as patch:
                patch.setattr(readers, "_cell_text", failing)
                with pytest.raises(kind) as caught:
                    shared.table(good)
            assert caught.value is planted
            assert (planted.__cause__, planted.__context__) == (None, None)
            assert len(opened.connections) == 1
            assert opened.open_ones() == []
            assert _outcome(shared.table, good) == old_table
            assert len(opened.connections) == 2
            assert repr(shared.kv(good)) == old_kv
            assert len(opened.connections) == 2
            assert len(opened.open_ones()) == 1
        assert opened.open_ones() == []
        opened.connections.clear()
        with monkeypatch.context() as patch:
            patch.setattr(readers, "_cell_text", failing)
            with pytest.raises(kind) as alone:
                read_parquet_table(good)
        assert alone.value is planted
        assert len(opened.connections) == 1
        assert opened.open_ones() == []


def _read_failing_before(
    filename: str,
    line: str,
    planted: BaseException,
    read: Callable[[Path], object],
    path: Path,
) -> None:
    """Run one read; raise `planted` the first time `line` of `filename` is about to run.

    An exception a trace function raises on a line is raised in that function
    on that line, as a failure of the line itself would be. Each `line` below
    starts a statement. A read that never reaches the line returns, and the
    caller's `pytest.raises` then fails.
    """
    fired: list[int] = []

    def tracer(frame: FrameType, event: str, _arg: object) -> Any:
        if frame.f_code.co_filename != filename:
            return None
        if event == "line" and not fired:
            if linecache.getline(filename, frame.f_lineno).strip() == line:
                fired.append(frame.f_lineno)
                raise planted
        return tracer

    previous = sys.gettrace()
    sys.settrace(tracer)
    try:
        read(path)
    finally:
        sys.settrace(previous)


def _a_failure_before_each_line_resets_the_connection(
    name: str, lines: tuple[str, ...], good: Path, opened: _Opened
) -> None:
    """Each planted failure reaches the caller unchanged, as from the old reader,
    and closes the connection; the next read gives the old result on a new one."""
    old_read = {"table": _old_read_parquet_table, "kv": _old_parquet_kv}[name]
    old = _outcome(old_read, good)
    assert "'refused'" not in old
    plants = [(line, kind) for line in lines for kind in _PLANTED_KINDS]
    for line, kind in plants:
        planted = kind("planted")
        with pytest.raises(kind) as before:
            _read_failing_before(__file__, line, planted, old_read, good)
        assert before.value is planted
    opened.connections.clear()
    with ParquetReader() as shared:
        read = {"table": shared.table, "kv": shared.kv}[name]
        assert _outcome(read, good) == old
        for count, (line, kind) in enumerate(plants, start=1):
            planted = kind("planted")
            assert len(opened.connections) == count
            assert len(opened.open_ones()) == 1
            with pytest.raises(kind) as caught:
                _read_failing_before(readers.__file__, line, planted, read, good)
            assert caught.value is planted
            assert (planted.__cause__, planted.__context__) == (None, None)
            assert len(opened.connections) == count
            assert opened.open_ones() == []
            assert _outcome(read, good) == old
        assert len(opened.connections) == len(plants) + 1
        assert len(opened.open_ones()) == 1
    assert opened.open_ones() == []


def test_a_failure_on_the_lines_that_build_and_return_the_rows_resets_the_connection(
    tmp_path: Path, opened: _Opened
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    lines = ("records = [", "return names, tuple(records), physical")
    _a_failure_before_each_line_resets_the_connection("table", lines, good, opened)


def test_a_failure_on_the_line_that_starts_the_footer_result_resets_the_connection(
    tmp_path: Path, opened: _Opened
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    lines = ("found: dict[str, str] = {}",)
    _a_failure_before_each_line_resets_the_connection("kv", lines, good, opened)


@pytest.mark.parametrize("name", ("kv", "footer"))
@pytest.mark.parametrize("kind", _PLANTED_KINDS)
def test_a_failure_on_the_line_that_returns_the_metadata_resets_the_connection(
    tmp_path: Path, opened: _Opened, name: str, kind: type[BaseException]
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    opened.connections.clear()
    planted = kind("planted")
    with ParquetReader() as shared:
        read = {"kv": shared.kv, "footer": shared.footer}[name]
        with pytest.raises(kind) as caught:
            _read_failing_before(
                readers.__file__, "return found, tuple(pairs)", planted, read, good
            )
        assert caught.value is planted
        assert opened.open_ones() == []


# F5: the two operations a read runs before its query, the load of the engine
# module and the choice of its error class. A failure there has issued no query,
# yet the read failed: it reaches the caller as the very exception that was
# raised, never as a refusal and never as {}, and a connection the reader holds
# from an earlier read is closed at once.


def _plant_in_setup(
    patch: pytest.MonkeyPatch,
    namespace: dict[str, Any],
    operation: str,
    planted: BaseException,
    seen: list[tuple[object, ...]],
) -> None:
    """Make one setup operation of the readers in `namespace` raise `planted`."""

    def failing(*args: object) -> Any:
        seen.append(args)
        raise planted

    if operation == "import_module":
        stand_in = SimpleNamespace(import_module=failing)
        patch.setitem(namespace, "importlib", stand_in)
    else:
        assert operation == "_duckdb_error"
        patch.setitem(namespace, "_duckdb_error", failing)


def _a_setup_failure_resets_the_connection(
    name: str,
    operation: str,
    good: Path,
    opened: _Opened,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each planted failure reaches the caller unchanged, as from the old reader,
    and closes the connection; the next read gives the old result on a new one."""
    old_read = {"table": _old_read_parquet_table, "kv": _old_parquet_kv}[name]
    old = _outcome(old_read, good)
    assert "'refused'" not in old
    assert {"table": "'alpha'", "kv": "'marker'"}[name] in old
    argument = {"import_module": "duckdb", "_duckdb_error": duckdb}[operation]
    for kind in _PLANTED_KINDS:
        planted = kind("planted")
        seen: list[tuple[object, ...]] = []
        with monkeypatch.context() as patch:
            _plant_in_setup(patch, globals(), operation, planted, seen)
            with pytest.raises(kind) as before:
                old_read(good)
        assert before.value is planted
        assert seen == [(argument,)]
    opened.connections.clear()
    with ParquetReader() as shared:
        read = {"table": shared.table, "kv": shared.kv}[name]
        assert _outcome(read, good) == old
        for count, kind in enumerate(_PLANTED_KINDS, start=1):
            planted = kind("planted")
            seen = []
            assert len(opened.connections) == count
            assert len(opened.open_ones()) == 1
            held = opened.connections[-1]
            with monkeypatch.context() as patch:
                _plant_in_setup(patch, vars(readers), operation, planted, seen)
                with pytest.raises(kind) as caught:
                    read(good)
                assert len(opened.connections) == count
                assert opened.open_ones() == []
            assert caught.value is planted
            assert (planted.__cause__, planted.__context__) == (None, None)
            assert seen == [(argument,)]
            assert _outcome(read, good) == old
            assert len(opened.connections) == count + 1
            assert opened.connections[-1] is not held
            assert opened.open_ones() == [opened.connections[-1]]
        assert len(opened.connections) == len(_PLANTED_KINDS) + 1
    assert opened.open_ones() == []


def test_a_failed_engine_import_in_a_table_read_resets_the_connection(
    tmp_path: Path, opened: _Opened, monkeypatch: pytest.MonkeyPatch
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    _a_setup_failure_resets_the_connection(
        "table", "import_module", good, opened, monkeypatch
    )


def test_a_failed_error_class_choice_in_a_table_read_resets_the_connection(
    tmp_path: Path, opened: _Opened, monkeypatch: pytest.MonkeyPatch
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    _a_setup_failure_resets_the_connection(
        "table", "_duckdb_error", good, opened, monkeypatch
    )


def test_a_failed_engine_import_in_a_footer_read_resets_the_connection(
    tmp_path: Path, opened: _Opened, monkeypatch: pytest.MonkeyPatch
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    _a_setup_failure_resets_the_connection(
        "kv", "import_module", good, opened, monkeypatch
    )


def test_a_failed_error_class_choice_in_a_footer_read_resets_the_connection(
    tmp_path: Path, opened: _Opened, monkeypatch: pytest.MonkeyPatch
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    _a_setup_failure_resets_the_connection(
        "kv", "_duckdb_error", good, opened, monkeypatch
    )


# F6: an interruption before the method is called has not started a read. The
# previous connection stays as the successful read left it, and context exit
# still closes it. The next read must not expose state from the earlier file.


@pytest.mark.parametrize("name", ("table", "kv"))
def test_an_entry_interruption_keeps_only_the_previous_clean_read_state(
    name: str, tmp_path: Path, opened: _Opened, monkeypatch: pytest.MonkeyPatch
) -> None:
    documented = " ".join((ParquetReader.__doc__ or "").split())
    assert "after every failed read that began" in documented
    assert (
        "An interruption before a read begins leaves the connection as the previous "
        "successful read left it, and context exit closes it."
    ) in documented
    assert (
        "An interruption inside duckdb.connect() or before the reader stores the "
        "new connection is beyond the reader's reach; whether it closes rests on "
        "the engine's own destruction, which is not established."
    ) in documented
    assert "one single-threaded check run and has no lock" in documented
    assert "kv relies on no session setting" in documented
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    old_read = {"table": _old_read_parquet_table, "kv": _old_parquet_kv}[name]
    old = _outcome(old_read, good)
    default = duckdb.connect()
    try:
        default_timezone = default.execute(
            "SELECT current_setting('TimeZone')"
        ).fetchone()[0]
    finally:
        default.close()
    opened.connections.clear()
    with ParquetReader() as shared:
        read = getattr(shared, name)
        assert _outcome(read, good) == old
        assert len(opened.connections) == 1
        held = opened.connections[0]
        planted = _Interruption("before method entry")

        def interrupted(_path: Path) -> object:
            raise planted

        with monkeypatch.context() as patch:
            patch.setattr(shared, name, interrupted)
            with pytest.raises(_Interruption) as caught:
                getattr(shared, name)(good)
        assert caught.value is planted
        assert opened.open_ones() == [held]
        assert _outcome(read, good) == old
        assert len(opened.connections) == 1
        settings = dict(
            held.execute(
                "SELECT name, value FROM duckdb_settings() WHERE name IN "
                "('TimeZone', 'cache_local_files', 'parquet_metadata_cache')"
            ).fetchall()
        )
        assert settings == {
            "TimeZone": "UTC" if name == "table" else default_timezone,
            "cache_local_files": "false",
            "parquet_metadata_cache": "false",
        }
        assert held.execute(
            "SELECT (SELECT count(*) FROM duckdb_tables()) "
            "+ (SELECT count(*) FROM duckdb_views() WHERE NOT internal)"
        ).fetchall() == [(0,)]
    assert opened.open_ones() == []


# F7: an interruption during cleanup must not discard ownership of a connection
# that still needs closing. The recorder keeps an independent reference and
# queries it after the failed read and again after context exit.


class _InterruptOnFirstClose:
    """Delegate reads to a real connection but interrupt its first close."""

    def __init__(self, connection: Any, planted: BaseException) -> None:
        self.connection = connection
        self.planted = planted
        self.interrupted = False

    def execute(self, *args: object, **kwargs: object) -> Any:
        return self.connection.execute(*args, **kwargs)

    def close(self) -> None:
        if not self.interrupted:
            self.interrupted = True
            raise self.planted
        self.connection.close()


def _a_cleanup_interruption_keeps_connection_ownership(
    name: str,
    site: str,
    good: Path,
    opened: _Opened,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    planted = _Interruption(f"cleanup {site}")
    with monkeypatch.context() as patch:
        if site == "inside engine close":
            real_connect = duckdb.connect

            def connecting() -> _InterruptOnFirstClose:
                return _InterruptOnFirstClose(real_connect(), planted)

            patch.setattr(duckdb, "connect", connecting)
        with ParquetReader() as shared:
            read = getattr(shared, name)
            read(good)
            assert len(opened.connections) == 1
            held = opened.connections[0]

            def fail_open(_self: object, _duckdb: object) -> object:
                raise MemoryError("start cleanup")

            with monkeypatch.context() as read_patch:
                read_patch.setattr(readers.ParquetReader, "_open", fail_open)
                if site != "inside engine close":
                    close_code = readers.ParquetReader.close.__code__
                    ownership = next(
                        instruction.offset
                        for instruction in dis.get_instructions(close_code)
                        if instruction.opname == "STORE_ATTR"
                        and instruction.argval == "_connection"
                    )
                    fired = [False]
                    passed_ownership = [False]

                    def tracer(frame: FrameType, event: str, _arg: object) -> Any:
                        if frame.f_code is not close_code:
                            return None
                        frame.f_trace_opcodes = True
                        if event == "opcode" and not fired[0]:
                            at_ownership = frame.f_lasti == ownership
                            if site == "before ownership store" and at_ownership:
                                fired[0] = True
                                raise planted
                            if site == "after ownership store":
                                if passed_ownership[0]:
                                    fired[0] = True
                                    raise planted
                                if at_ownership:
                                    passed_ownership[0] = True
                        return tracer

                    previous = sys.gettrace()
                    sys.settrace(tracer)
                    try:
                        with pytest.raises(_Interruption) as caught:
                            read(good)
                    finally:
                        sys.settrace(previous)
                    assert fired[0]
                else:
                    with pytest.raises(MemoryError) as caught:
                        read(good)
                    assert str(caught.value) == "start cleanup"
                if site != "inside engine close":
                    assert caught.value is planted
                still_open = opened.open_ones()
                if site == "inside engine close":
                    assert still_open == [held]
                else:
                    assert still_open == []
        assert opened.open_ones() == []


@pytest.mark.parametrize("name", ("table", "kv"))
@pytest.mark.parametrize(
    "site", ("before ownership store", "after ownership store", "inside engine close")
)
def test_an_interrupted_cleanup_retains_ownership_until_context_exit(
    name: str,
    site: str,
    tmp_path: Path,
    opened: _Opened,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "footers")
    opened.connections.clear()
    _a_cleanup_interruption_keeps_connection_ownership(
        name, site, good, opened, monkeypatch
    )


# L-803: every observable instruction boundary, including entries and cleanup,
# gets one deterministic BaseException. The engine proxy separately faults each
# execute, fetchall and close call with an engine error and KeyboardInterrupt.


class _OpcodeFault(BaseException):
    """An opcode plant, outside every named handler of the readers."""


class _PrimaryFault(BaseException):
    """A first failure that guides a run into one of the reader's handlers."""


class _BadText:
    def __str__(self) -> str:
        raise _PrimaryFault("describe row conversion")


_EMPTY_FAULTS: dict[tuple[str, int], BaseException] = {}
_EMPTY_RESULTS: dict[int, list[tuple[object, ...]]] = {}


class _ScriptPlan(NamedTuple):
    faults: dict[tuple[str, int], BaseException] = _EMPTY_FAULTS
    results: dict[int, list[tuple[object, ...]]] = _EMPTY_RESULTS


class _ScriptedConnection:
    """A connection proxy whose script restarts for each planted operation."""

    def __init__(self, connection: Any, plan: _ScriptPlan) -> None:
        self.connection = connection
        self.plan = plan
        self.calls = {"execute": 0, "fetchall": 0, "close": 0}
        self.fired: list[tuple[str, int, BaseException]] = []

    def script(self, plan: _ScriptPlan) -> None:
        self.plan = plan
        self.calls = {"execute": 0, "fetchall": 0, "close": 0}

    def _next(self, method: str) -> int:
        self.calls[method] += 1
        occurrence = self.calls[method]
        planted = self.plan.faults.get((method, occurrence))
        if planted is not None:
            self.fired.append((method, occurrence, planted))
            raise planted
        return occurrence

    def execute(self, *args: object, **kwargs: object) -> Self:
        self._next("execute")
        self.connection.execute(*args, **kwargs)
        return self

    def fetchall(self) -> list[tuple[object, ...]]:
        occurrence = self._next("fetchall")
        if occurrence in self.plan.results:
            return self.plan.results[occurrence]
        return cast(list[tuple[object, ...]], self.connection.fetchall())

    def close(self) -> None:
        self._next("close")
        self.connection.close()

    def is_open(self) -> bool:
        try:
            self.connection.execute("SELECT 1").fetchall()
        except duckdb.ConnectionException:
            return False
        return True


class _ScriptedConnections:
    """An independent recorder of every real connection and its proxy."""

    def __init__(self) -> None:
        self.connections: list[_ScriptedConnection] = []
        self.plan = _ScriptPlan()

    def record(self, connection: Any) -> _ScriptedConnection:
        proxy = _ScriptedConnection(connection, self.plan)
        self.connections.append(proxy)
        return proxy

    def script(self, plan: _ScriptPlan) -> None:
        self.plan = plan
        # A scenario's reader can hold only the newest recorded proxy; older
        # proxies were proved closed after their own scenario. New proxies take
        # this plan directly from record().
        for proxy in self.connections[-1:]:
            proxy.script(plan)

    def open_ones(self, start: int = 0) -> list[_ScriptedConnection]:
        return [proxy for proxy in self.connections[start:] if proxy.is_open()]


class _SweepScenario(NamedTuple):
    method: str
    specimen: str | None = None
    attribute: str | None = None
    close_failure: bool = False
    results: dict[int, list[tuple[object, ...]]] = _EMPTY_RESULTS
    engine_close_fault: type[BaseException] | None = None


_SWEEP_SCENARIOS = (
    _SweepScenario("close"),
    _SweepScenario("table", "good"),
    _SweepScenario("table", "garbage"),
    _SweepScenario("table", "good", "_duckdb_error"),
    _SweepScenario("table", "good", "_select_text"),
    _SweepScenario("table", "good", "_cell_text"),
    _SweepScenario("table", "good", results={1: [(_BadText(), "VARCHAR")]}),
    _SweepScenario("table", "good", results={1: [("label", _BadText())]}),
    _SweepScenario("table", "good", "_duckdb_error", close_failure=True),
    _SweepScenario("table", "good", "_select_text", close_failure=True),
    _SweepScenario("table", "good", "_cell_text", close_failure=True),
    _SweepScenario("kv", "good"),
    _SweepScenario("kv", "garbage"),
    _SweepScenario("kv", "good", "_duckdb_error"),
    _SweepScenario("kv", "good", "ParquetReader._open"),
    _SweepScenario("kv", "bad_value"),
    _SweepScenario("kv", "good", "_duckdb_error", close_failure=True),
    _SweepScenario("kv", "good", "ParquetReader._open", close_failure=True),
    _SweepScenario("kv", "bad_value", close_failure=True),
    _SweepScenario("footer", "good"),
    _SweepScenario("footer", "garbage"),
    _SweepScenario("footer", "bad_value"),
    _SweepScenario("close", engine_close_fault=duckdb.Error),
    _SweepScenario("close", engine_close_fault=KeyboardInterrupt),
)


def _sweep_has_primary(scenario: _SweepScenario) -> bool:
    return (
        scenario.attribute is not None
        or bool(scenario.results)
        or scenario.specimen in {"garbage", "bad_value"}
    )


def _sweep_call(
    reader: ParquetReader, method: str, paths: dict[str, Path], specimen: str | None
) -> object:
    if method == "close":
        return reader.close()
    assert specimen is not None
    return getattr(reader, method)(paths[specimen])


def _sweep_prepare(
    reader: ParquetReader,
    method: str,
    state: str,
    paths: dict[str, Path],
    recorder: _ScriptedConnections,
) -> None:
    recorder.script(_ScriptPlan())
    read_method = "table" if method == "close" else method
    if state == "fresh":
        return
    if state == "successful":
        _sweep_call(reader, read_method, paths, "good")
        return
    assert state == "refused"
    if read_method == "table":
        with pytest.raises(ReadFailure):
            reader.table(paths["garbage"])
    else:
        assert reader.kv(paths["garbage"]) == {}


def _sweep_context_outcome(
    reader: ParquetReader,
    scenario: _SweepScenario,
    paths: dict[str, Path],
    mode: str,
) -> tuple[str, BaseException | None, object]:
    try:
        with reader:
            if mode == "caught":
                try:
                    result = _sweep_call(
                        reader, scenario.method, paths, scenario.specimen
                    )
                except BaseException as exc:
                    return "caught", exc, None
            else:
                result = _sweep_call(reader, scenario.method, paths, scenario.specimen)
        return "returned", None, result
    except BaseException as exc:
        return "escaped", exc, None


def _in_fresh_thread[Result](run: Callable[[], Result]) -> Result:
    """Run alone and join, discarding interpreter state local to the thread.

    A fault at PUSH_EXC_INFO can leave an exception handled after the reader
    and its caller return. The fresh thread keeps that state, and the trace
    and opcode flags, away from the next scenario and test.
    """
    results: list[Result] = []
    failures: list[BaseException] = []

    def isolated() -> None:
        try:
            results.append(run())
        except BaseException as exc:
            failures.append(exc)

    worker = threading.Thread(target=isolated)
    worker.start()
    worker.join()
    if failures:
        raise failures[0]
    return results[0]


def _sweep_traced(
    run: Callable[[], tuple[str, BaseException | None, object]],
    codes: frozenset[CodeType],
    target: tuple[CodeType, int] | None = None,
) -> tuple[tuple[str, BaseException | None, object], set[tuple[CodeType, int]], bool]:
    """Collect or fault events without leaking opcode exception state."""
    return _in_fresh_thread(lambda: _sweep_traced_current_thread(run, codes, target))


def _sweep_traced_current_thread(
    run: Callable[[], tuple[str, BaseException | None, object]],
    codes: frozenset[CodeType],
    target: tuple[CodeType, int] | None = None,
) -> tuple[tuple[str, BaseException | None, object], set[tuple[CodeType, int]], bool]:
    """Collect or fault call/opcode events; offset zero arrives at method entry."""
    observed: set[tuple[CodeType, int]] = set()
    fired = False

    def tracer(frame: FrameType, event: str, _arg: object) -> Any:
        nonlocal fired
        code = frame.f_code
        if code not in codes:
            return None
        frame.f_trace_opcodes = True
        if event == "call":
            offset = 0
        elif event == "opcode":
            offset = frame.f_lasti
        else:
            return tracer
        observed.add((code, offset))
        if target == (code, offset) and not fired:
            fired = True
            raise _OpcodeFault(f"{code.co_qualname}@{offset}")
        return tracer

    previous = sys.gettrace()
    sys.settrace(tracer)
    try:
        outcome = run()
    finally:
        sys.settrace(previous)
    return outcome, observed, fired


def _sweep_operation(
    reader: ParquetReader,
    scenario: _SweepScenario,
    paths: dict[str, Path],
    mode: str,
    recorder: _ScriptedConnections,
    patch: pytest.MonkeyPatch,
    codes: frozenset[CodeType],
    target: tuple[CodeType, int] | None = None,
) -> tuple[tuple[str, BaseException | None, object], set[tuple[CodeType, int]], bool]:
    close_faults = (
        {("close", 1): scenario.engine_close_fault("engine close")}
        if scenario.engine_close_fault is not None
        else _EMPTY_FAULTS
    )
    recorder.script(_ScriptPlan(faults=close_faults, results=scenario.results))
    with patch.context() as scoped:
        if scenario.attribute is not None:
            owner: Any = readers
            attribute = scenario.attribute
            if attribute.startswith("ParquetReader."):
                owner = readers.ParquetReader
                attribute = attribute.removeprefix("ParquetReader.")

            def failing(*_args: object, **_kwargs: object) -> Any:
                raise _PrimaryFault(attribute)

            scoped.setattr(owner, attribute, failing)
        if scenario.close_failure:

            def failing_close() -> None:
                raise _PrimaryFault("handler cleanup")

            scoped.setattr(reader, "close", failing_close)
        outcome = _sweep_traced(
            lambda: _sweep_context_outcome(reader, scenario, paths, mode),
            codes,
            target,
        )
    assert sys.exc_info() == (None, None, None), (scenario, mode, target)
    return outcome


def _sweep_user_objects(proxy: _ScriptedConnection) -> object:
    return proxy.connection.execute(
        "SELECT (SELECT count(*) FROM duckdb_tables()) "
        "+ (SELECT count(*) FROM duckdb_views() WHERE NOT internal)"
    ).fetchall()


def _sweep_close_and_compare(
    reader: ParquetReader,
    method: str,
    paths: dict[str, Path],
    recorder: _ScriptedConnections,
    references: dict[str, object],
    start: int,
) -> None:
    """One further close must suffice; the next result must be pristine."""
    reader.close()
    assert recorder.open_ones(start) == []
    read_method = {"close": "table", "_metadata": "kv"}.get(method, method)
    recorder.script(_ScriptPlan())
    with reader:
        actual = _sweep_call(reader, read_method, paths, "good")
        assert repr(actual) == repr(references[read_method])
        held = reader._connection
        assert isinstance(held, _ScriptedConnection)
        assert _sweep_user_objects(held) == [(0,)]
    assert recorder.open_ones(start) == []
    assert len(recorder.connections) >= start


def test_every_instruction_and_engine_call_fault_closes_and_preserves_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """L-803's deterministic opcode, entry, engine-call and context-exit sweep."""
    bad_key, bad_value, good = _invalid_utf8_footers(tmp_path / "sweep")
    paths = {"bad_key": bad_key, "bad_value": bad_value, "good": good}
    paths["garbage"] = tmp_path / "garbage.parquet"
    paths["garbage"].write_bytes(b"PAR1not a parquet bodyPAR1")
    recorder = _ScriptedConnections()
    real_connect = duckdb.connect

    def recording(*args: object, **kwargs: object) -> _ScriptedConnection:
        return recorder.record(real_connect(*args, **kwargs))

    monkeypatch.setattr(duckdb, "connect", recording)
    references: dict[str, object] = {}
    for method in ("table", "kv", "footer"):
        with ParquetReader() as fresh:
            references[method] = _sweep_call(fresh, method, paths, "good")
            held = fresh._connection
            assert isinstance(held, _ScriptedConnection)
            assert _sweep_user_objects(held) == [(0,)]
    assert recorder.open_ones() == []

    codes = frozenset(
        getattr(ParquetReader, method).__code__
        for method in ("table", "kv", "footer", "_metadata", "close")
    )
    static = {
        code: {instruction.offset for instruction in dis.get_instructions(code)}
        for code in codes
    }
    for code in codes:
        assert 0 in static[code]

    boundaries = 0
    boundary_counts: dict[tuple[str, str], int] = {}
    observed_reachable: set[tuple[CodeType, int]] = set()
    targeted: set[tuple[CodeType, int]] = set()
    for state in ("fresh", "successful", "refused"):
        for mode in ("caught", "escaping"):
            choices: dict[CodeType, dict[int, _SweepScenario]] = {
                code: {} for code in codes
            }
            for scenario in _SWEEP_SCENARIOS:
                start = len(recorder.connections)
                reader = ParquetReader()
                _sweep_prepare(reader, scenario.method, state, paths, recorder)
                _outcome, observed, fired = _sweep_operation(
                    reader,
                    scenario,
                    paths,
                    mode,
                    recorder,
                    monkeypatch,
                    codes,
                )
                assert not fired
                assert observed
                observed_reachable.update(observed)
                for code, offset in observed:
                    assert offset in static[code]
                    if (
                        code.co_name == "close"
                        and scenario.method != "close"
                        and _sweep_has_primary(scenario)
                    ):
                        # Exercise a second failure with an exception in flight,
                        # not only the same close instruction on a normal exit.
                        choices[code][offset] = scenario
                    else:
                        choices[code].setdefault(offset, scenario)
                reader.close()
                assert recorder.open_ones(start) == []

            boundary_counts[(state, mode)] = sum(
                len(offsets) for offsets in choices.values()
            )
            for code in codes:
                for offset, scenario in choices[code].items():
                    boundaries += 1
                    start = len(recorder.connections)
                    reader = ParquetReader()
                    _sweep_prepare(reader, scenario.method, state, paths, recorder)
                    _outcome, observed, fired = _sweep_operation(
                        reader,
                        scenario,
                        paths,
                        mode,
                        recorder,
                        monkeypatch,
                        codes,
                        (code, offset),
                    )
                    assert fired, (code.co_qualname, offset, state, mode)
                    observed_reachable.update(observed)
                    targeted.add((code, offset))
                    _sweep_close_and_compare(
                        reader,
                        code.co_name,
                        paths,
                        recorder,
                        references,
                        start,
                    )

    assert len(boundary_counts) == 6
    assert boundaries == sum(boundary_counts.values())
    assert boundaries > 0
    # Every offset the interpreter emitted in a guiding run was then faulted;
    # pseudo-instructions with no call/opcode event are not counted as coverage.
    # An offset first reached by an injection is reachable but uncovered: it must
    # have had a guiding run and a targeted injection of its own.
    non_observable = {
        code: static[code]
        - {
            offset
            for observed_code, offset in observed_reachable
            if observed_code is code
        }
        for code in codes
    }
    uncovered_reachable = observed_reachable - targeted
    assert not uncovered_reachable, sorted(
        (code.co_qualname, offset) for code, offset in uncovered_reachable
    )
    print(
        f"opcode coverage: {len(observed_reachable)} reachable offsets, "
        f"{sum(map(len, non_observable.values()))} non-observable instructions, "
        f"{len(uncovered_reachable)} uncovered reachable offsets; "
        f"{boundaries} targeted runs"
    )
    for method in ("table", "kv"):
        for fault_method, occurrences in (
            ("execute", 3 if method == "table" else 1),
            ("fetchall", 2 if method == "table" else 1),
            ("close", 1),
        ):
            for occurrence in range(1, occurrences + 1):
                for kind in (duckdb.Error, KeyboardInterrupt):
                    for state in ("fresh", "successful", "refused"):
                        for mode in ("caught", "escaping"):
                            start = len(recorder.connections)
                            reader = ParquetReader()
                            _sweep_prepare(reader, method, state, paths, recorder)
                            planted = kind(f"{method} {fault_method} {occurrence}")
                            recorder.script(
                                _ScriptPlan(
                                    faults={(fault_method, occurrence): planted}
                                )
                            )
                            scenario = _SweepScenario(method, "good")
                            _sweep_context_outcome(reader, scenario, paths, mode)
                            assert any(
                                fired == (fault_method, occurrence, planted)
                                for proxy in recorder.connections[start:]
                                for fired in proxy.fired
                            )
                            _sweep_close_and_compare(
                                reader, method, paths, recorder, references, start
                            )

    # Direct close has no execute/fetchall calls. Its close fault is covered in
    # the one state where a connection exists; fresh/refused close instructions
    # are covered above without manufacturing a connection contrary to the state.
    for kind in (duckdb.Error, KeyboardInterrupt):
        for mode in ("caught", "escaping"):
            start = len(recorder.connections)
            reader = ParquetReader()
            _sweep_prepare(reader, "close", "successful", paths, recorder)
            planted = kind("context exit close")
            recorder.script(_ScriptPlan(faults={("close", 1): planted}))
            _sweep_context_outcome(reader, _SweepScenario("close"), paths, mode)
            assert any(
                fired == ("close", 1, planted)
                for proxy in recorder.connections[start:]
                for fired in proxy.fired
            )
            _sweep_close_and_compare(
                reader, "close", paths, recorder, references, start
            )

    # The pinned engine and the proxy both treat an already-closed close as OK.
    reader = ParquetReader()
    reader.table(paths["good"])
    held = reader._connection
    assert isinstance(held, _ScriptedConnection)
    held.connection.close()
    reader.close()
    assert reader._connection is None
    assert recorder.open_ones() == []


@pytest.mark.parametrize("method", ("table", "kv"))
@pytest.mark.parametrize(
    "site", ("inside duckdb.connect", "_open before ownership store")
)
def test_the_acquisition_window_is_detected_and_closed_through_its_recorder(
    method: str,
    site: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """L-803(c): the reader cannot own a connection it has not received."""
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "acquisition")
    paths = {"good": good}
    recorder = _ScriptedConnections()
    real_connect = duckdb.connect
    planted = _Interruption("inside duckdb.connect")

    def recording(*args: object, **kwargs: object) -> _ScriptedConnection:
        proxy = recorder.record(real_connect(*args, **kwargs))
        if site == "inside duckdb.connect":
            raise planted
        return proxy

    monkeypatch.setattr(duckdb, "connect", recording)
    reader = ParquetReader()
    scenario = _SweepScenario(method, "good")
    if site == "inside duckdb.connect":
        outcome = _in_fresh_thread(
            lambda: _sweep_context_outcome(reader, scenario, paths, "caught")
        )
        assert outcome[0] == "caught"
        assert outcome[1] is planted
    else:
        open_code = readers.ParquetReader._open.__code__
        instructions = list(dis.get_instructions(open_code))
        ownership = next(
            index
            for index, instruction in enumerate(instructions)
            if instruction.opname == "STORE_ATTR"
            and instruction.argval == "_connection"
        )
        before_store = instructions[ownership - 1].offset
        outcome, observed, fired = _sweep_traced(
            lambda: _sweep_context_outcome(reader, scenario, paths, "caught"),
            frozenset({open_code}),
            (open_code, before_store),
        )
        assert fired
        assert (open_code, before_store) in observed
        assert outcome[0] == "caught"
        assert isinstance(outcome[1], _OpcodeFault)
    assert sys.exc_info() == (None, None, None)
    assert len(recorder.connections) == 1
    held = recorder.connections[0]
    assert reader._connection is None
    assert recorder.open_ones() == [held]
    reader.close()
    assert recorder.open_ones() == [held]
    # The accepted acquisition limit is detected, not repaired by reader code.
    # The independent engine reference, never garbage collection, closes it.
    held.close()
    assert recorder.open_ones() == []


def test_the_sweep_restores_trace_and_handled_exception_state() -> None:
    assert sys.gettrace() is None
    try:
        raise ValueError("fresh raise after the sweep")
    except ValueError as caught:
        assert caught.__context__ is None


def test_context_exit_close_fault_does_not_mask_the_inflight_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both an engine error and an interrupt on exit preserve the original."""
    _bad_key, _bad_value, good = _invalid_utf8_footers(tmp_path / "exit")
    for kind in (duckdb.Error, KeyboardInterrupt):
        with monkeypatch.context() as scoped:
            recorder = _ScriptedConnections()
            real_connect = duckdb.connect

            def recording(
                recorder: _ScriptedConnections = recorder,
                connect: Callable[[], Any] = real_connect,
            ) -> _ScriptedConnection:
                return recorder.record(connect())

            scoped.setattr(duckdb, "connect", recording)
            reader = ParquetReader()
            reader.table(good)
            close_fault = kind("close during context exit")
            recorder.script(_ScriptPlan(faults={("close", 1): close_fault}))
            pending = _PrimaryFault("in-flight")
            with pytest.raises(_PrimaryFault) as caught:
                with reader:
                    raise pending
            assert caught.value is pending
            assert caught.value is not close_fault
            assert len(recorder.open_ones()) == 1
            reader.close()
            assert recorder.open_ones() == []


# Isolation: the first test plants into its own specimen; the second, run after
# it in the same session, builds its own and sees none of that change.

_SEEN: dict[str, str] = {}


def _digest(release: Path) -> str:
    manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    return hashlib.sha256(
        json.dumps(manifest["tables"], sort_keys=True).encode("utf-8")
    ).hexdigest()


def test_isolation_one_test_plants_into_its_own_specimen(tmp_path: Path) -> None:
    release = write_release(tmp_path / "typed", "protected", {}, complete=True)
    _SEEN["pristine"] = _digest(release)
    planted = release / "tables" / "presence_count.parquet"
    planted.write_bytes(b"PAR1broken")
    _SEEN["planted"] = str(planted)
    report = check_release(release)
    assert "PARQUET_UNREADABLE" in {entry.reason for entry in report.entries}


def test_isolation_a_second_test_does_not_see_that_plant(tmp_path: Path) -> None:
    release = write_release(tmp_path / "typed", "protected", {}, complete=True)
    own = release / "tables" / "presence_count.parquet"
    if "planted" in _SEEN:
        assert str(own) != _SEEN["planted"]
        assert _digest(release) == _SEEN["pristine"]
    assert own.read_bytes().startswith(b"PAR1")
    assert own.read_bytes() != b"PAR1broken"
    assert check_release(release).verdict == "pass"


def test_the_readers_hold_no_module_connection() -> None:
    held = [
        name
        for name, value in vars(readers).items()
        if type(value).__name__ == "DuckDBPyConnection"
    ]
    assert held == []
