"""OI-499: release checks and loads reuse one in-memory DuckDB reader.

Every per-file Parquet read of one check or one load runs on one in-memory
connection opened by that check or load and closed when it ends. The count of
connections no longer grows with the number of release tables, and the rows
read on the shared connection equal those read on a fresh connection per file.
Invented fixture release only; no live store.
"""

from __future__ import annotations

import importlib
import shutil
import tempfile
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path

import duckdb
import public_release_fixture as fixture
import pytest
from test_live_public_release_load import _RecordingPostgres

from eii_core.manifest import ColumnSpec
from eii_product.api.point_bind import POINT_TABLES
from eii_product.api.release import MountedRelease
from eii_product.store import loader, release_check, release_shape
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import (
    CheckedRelease,
    check_release,
    digest_rows,
    manifest_rows,
)
from eii_product.store.startup import (
    LOW_MEMORY_READER,
    Snapshot,
    StartupRefusal,
    verify_snapshots,
)

_HELPER = importlib.import_module("product.tests.test_mounted_release_http")
_MOUNT = importlib.import_module("eii_product.api.release")
load_cards = _HELPER.load_cards


@pytest.fixture(scope="module")
def release() -> Iterator[Path]:
    folder = Path(tempfile.mkdtemp(prefix="invented-oi499-"))
    try:
        fixture.build_fixture(folder)
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class _Counter:
    """Wrap duckdb.connect, recording each call's arguments and closing state."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], dict[str, bool]]] = []
        self.opened: list[duckdb.DuckDBPyConnection] = []
        self._real = duckdb.connect

    def __call__(
        self, database: str | None = None, *, read_only: bool | None = None
    ) -> duckdb.DuckDBPyConnection:
        # The product calls connect(), connect(path) and connect(path,
        # read_only=True); each is recorded as it was written.
        args = () if database is None else (database,)
        kwargs = {} if read_only is None else {"read_only": read_only}
        self.calls.append((args, kwargs))
        connection = self._real(
            ":memory:" if database is None else database,
            read_only=False if read_only is None else read_only,
        )
        self.opened.append(connection)
        return connection

    def in_memory(self) -> int:
        return sum(1 for args, kwargs in self.calls if not args and not kwargs)


def _closed(connection: duckdb.DuckDBPyConnection) -> bool:
    try:
        connection.execute("SELECT 1")
    except duckdb.ConnectionException:
        return True
    return False


def _tables(checked: CheckedRelease) -> list[dict[str, object]]:
    tables = checked.document["tables"]
    assert type(tables) is list
    return [entry for entry in tables if type(entry) is dict]


def test_check_release_opens_one_in_memory_connection(
    release: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    checked = check_release(release)
    assert len(_tables(checked)) > 1
    assert counter.in_memory() == 1
    assert len(counter.calls) == 1
    assert all(_closed(connection) for connection in counter.opened)


def test_load_reads_parquet_on_one_in_memory_connection(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "release"
    shutil.copytree(release, folder)
    checked = check_release(folder)
    rows = {
        str(entry["name"]): loader._parquet_rows(
            folder / str(entry["file"]), checked.schemas[str(entry["name"])]
        )
        for entry in _tables(checked)
    }
    rows["release_manifest"] = release_check.manifest_rows(checked.document)
    postgres = _RecordingPostgres(rows, names=tuple(rows), columns=checked.schemas)
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    code = loader.run_load(
        folder,
        host="invented.invalid",
        port=1,
        database="INVENTED",
        connect=lambda **_kw: postgres,
    )
    assert code == 0
    # One for the release check and one for the load's Parquet reads; the
    # embedded reader's own file connections are unchanged and not in memory.
    assert counter.in_memory() == 2
    assert all(_closed(connection) for connection in counter.opened)


def test_shared_reads_equal_fresh_reads(release: Path) -> None:
    checked = check_release(release)
    shared = duckdb.connect()
    try:
        for entry in _tables(checked):
            name = str(entry["name"])
            path = release / str(entry["file"])
            columns = checked.schemas[name]
            fresh = duckdb.connect()
            try:
                assert release_check._parquet_count(
                    path, shared
                ) == release_check._parquet_count(path, fresh)
                assert release_check._schema_bytes(
                    path, shared
                ) == release_check._schema_bytes(path, fresh)
                assert release_shape._chain_rows(
                    path, name, columns, shared
                ) == release_shape._chain_rows(path, name, columns, fresh)
                assert loader._parquet_rows(
                    path, columns, shared
                ) == loader._parquet_rows(path, columns, fresh)
            finally:
                fresh.close()
    finally:
        shared.close()


def test_parquet_rows_without_a_connection_opens_and_closes_its_own(
    release: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked = check_release(release)
    entry = _tables(checked)[0]
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    loader._parquet_rows(
        release / str(entry["file"]), checked.schemas[str(entry["name"])]
    )
    assert counter.in_memory() == 1
    assert all(_closed(connection) for connection in counter.opened)


_SETTINGS_SQL = (
    "SET allocator_bulk_deallocation_flush_threshold = '1MB'; SET threads = 1"
)
_READ_SETTINGS = (
    "SELECT current_setting('allocator_bulk_deallocation_flush_threshold')"
    " || ' on threads ' || current_setting('threads')"
)
_FAULTS = ("cut", "missing", "changed")
_POSITIONS = ("first", "second", "last")


def _copy_release(release: Path, tmp_path: Path) -> Path:
    folder = tmp_path / "release"
    shutil.copytree(release, folder)
    return folder


def _sound_snapshot(
    folder: Path,
) -> tuple[CheckedRelease, dict[str, object], Snapshot]:
    checked = check_release(folder)
    rows: dict[str, tuple[Mapping[str, object], ...]] = {
        str(entry["name"]): loader._parquet_rows(
            folder / str(entry["file"]), checked.schemas[str(entry["name"])]
        )
        for entry in _tables(checked)
    }
    rows["release_manifest"] = manifest_rows(checked.document)
    receipt: dict[str, object] = {
        "engines": ["embedded", "postgres"],
        "tables": sorted(rows),
        "row_counts": {name: len(held) for name, held in rows.items()},
        "digests": {
            name: digest_rows(held, loader._columns(checked, name), loader._key(name))
            for name, held in rows.items()
        },
    }
    return checked, receipt, Snapshot(rows, frozenset(rows))


def _load_folder(folder: Path) -> tuple[CheckedRelease, EmbeddedStore]:
    checked = check_release(folder)
    rows = {
        str(entry["name"]): loader._parquet_rows(
            folder / str(entry["file"]), checked.schemas[str(entry["name"])]
        )
        for entry in _tables(checked)
    }
    rows["release_manifest"] = manifest_rows(checked.document)
    postgres = _RecordingPostgres(rows, names=tuple(rows), columns=checked.schemas)
    code = loader.run_load(
        folder,
        host="invented.invalid",
        port=1,
        database="INVENTED",
        connect=lambda **_kw: postgres,
    )
    assert code == 0
    identity = str(checked.document["release_id"])
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    return checked, store


def _settings_display() -> str:
    probe = duckdb.connect()
    try:
        probe.execute(_SETTINGS_SQL)
        row = probe.execute(_READ_SETTINGS).fetchone()
        assert row is not None
        return str(row[0])
    finally:
        probe.close()


def _table_file(folder: Path, checked: CheckedRelease, name: str) -> Path:
    entry = next(item for item in _tables(checked) if str(item["name"]) == name)
    return folder / str(entry["file"])


def _columns_of(
    folder: Path, checked: CheckedRelease
) -> dict[Path, Sequence[ColumnSpec]]:
    return {
        folder / str(entry["file"]): checked.schemas[str(entry["name"])]
        for entry in _tables(checked)
    }


def _rewrite_one_value(path: Path, columns: Sequence[ColumnSpec]) -> bytes:
    out = path.with_suffix(".rewrite.parquet")
    connection = duckdb.connect()
    try:
        connection.execute(
            f"CREATE TABLE rewritten AS SELECT * FROM read_parquet('{path.as_posix()}')"
        )
        column = next(
            (
                item
                for item in columns
                if item.logical_type in {"string", "month"}
                or item.logical_type == "int"
            ),
            None,
        )
        assert column is not None
        if column.logical_type == "int":
            connection.execute(
                f'UPDATE rewritten SET "{column.name}" = "{column.name}" + 1'
            )
        else:
            connection.execute(
                f'UPDATE rewritten SET "{column.name}" = "{column.name}" || \'-changed\''
            )
        connection.execute(f"COPY rewritten TO '{out.as_posix()}' (FORMAT PARQUET)")
    finally:
        connection.close()
    payload = out.read_bytes()
    out.unlink()
    return payload


def _apply_fault(path: Path, fault: str, columns: Sequence[ColumnSpec]) -> None:
    if fault == "missing":
        path.unlink()
        return
    if fault == "cut":
        data = path.read_bytes()
        path.write_bytes(data[: max(1, len(data) // 2)])
        return
    path.write_bytes(_rewrite_one_value(path, columns))


def _position_index(position: str, count: int) -> int:
    assert count >= 3
    if position == "first":
        return 1
    if position == "second":
        return 2
    return count


def _wrap_reads(
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    on_read: Callable[[int, Path], None],
) -> list[Path]:
    seen: list[Path] = []
    module_name, attr = target.rsplit(".", 1)
    module = importlib.import_module(module_name)
    real: Callable[..., tuple[dict[str, object], ...]] = getattr(module, attr)

    depth = {"n": 0}

    def wrapped(
        path: Path,
        columns: Sequence[ColumnSpec],
        reader: release_check.ParquetReader | None = None,
    ) -> tuple[dict[str, object], ...]:
        # The base readerless path recurses into the same module name; count
        # only the outer call so first, second and last stay table reads.
        outer = depth["n"] == 0
        if outer:
            seen.append(path)
            on_read(len(seen), path)
        depth["n"] += 1
        try:
            if reader is None:
                return real(path, columns)
            return real(path, columns, reader)
        finally:
            depth["n"] -= 1

    monkeypatch.setattr(module, attr, wrapped)
    return seen


def _types(
    rows: Sequence[Mapping[str, object]],
) -> tuple[tuple[type[object], ...], ...]:
    return tuple(tuple(type(row[name]) for name in row) for row in rows)


def _assert_same_rows(
    left: Sequence[Mapping[str, object]],
    right: Sequence[Mapping[str, object]],
    columns: Sequence[ColumnSpec],
    key: Sequence[str],
) -> None:
    assert left == right
    assert _types(left) == _types(right)
    assert digest_rows(left, columns, key) == digest_rows(right, columns, key)


def _mount_names(checked: CheckedRelease) -> list[str]:
    return [
        name
        for name in ("fact_lineage", "source_registry", *POINT_TABLES)
        if name in checked.schemas
    ]


class _ThreadReader:
    """Records the calling thread of execute and close."""

    def __init__(self, inner: duckdb.DuckDBPyConnection) -> None:
        self._inner = inner
        self.threads: list[int] = []

    def execute(self, query: str, /) -> object:
        self.threads.append(threading.get_ident())
        return self._inner.execute(query)

    def close(self) -> None:
        self.threads.append(threading.get_ident())
        self._inner.close()


def test_verify_snapshots_opens_one_in_memory_connection(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    checked, receipt, snapshot = _sound_snapshot(folder)
    assert len(_tables(checked)) > 1
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    verify_snapshots(checked, receipt, snapshot, None)
    assert counter.in_memory() == 1
    assert all(_closed(connection) for connection in counter.opened)


def test_verify_snapshots_early_refusal_opens_no_connection(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    checked, receipt, snapshot = _sound_snapshot(folder)
    interrupted = Snapshot(snapshot.rows, snapshot.names, interrupted=True)
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    with pytest.raises(StartupRefusal, match="interrupted_load_refused"):
        verify_snapshots(checked, receipt, interrupted, None)
    assert counter.in_memory() == 0
    assert counter.calls == []


def test_mounted_release_opens_three_in_memory_connections(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    checked, store = _load_folder(folder)
    try:
        assert "pub_night_lights" in checked.schemas
        counter = _Counter()
        monkeypatch.setattr(duckdb, "connect", counter)
        MountedRelease(store, folder)
        # One for the release check, one for the rows, one for the night lights.
        assert counter.in_memory() == 3
        assert all(_closed(connection) for connection in counter.opened)
    finally:
        store.close()


def test_load_cards_opens_four_in_memory_connections(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    identity = str(check_release(folder).document["release_id"])
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    load_cards(folder, identity)
    # One for the helper's check, one for its rows, and the two of run_load.
    assert counter.in_memory() == 4
    assert all(_closed(connection) for connection in counter.opened)


def _settings_seen(
    real: Callable[..., tuple[dict[str, object], ...]], seen: list[str]
) -> Callable[..., tuple[dict[str, object], ...]]:
    """The real table read, noting first which settings its reader carries."""

    def wrapped(
        path: Path,
        columns: Sequence[ColumnSpec],
        reader: duckdb.DuckDBPyConnection | None = None,
    ) -> tuple[dict[str, object], ...]:
        held = reader
        own: duckdb.DuckDBPyConnection | None = None
        if held is None:
            own = duckdb.connect()
            held = own
        try:
            row = held.execute(_READ_SETTINGS).fetchone()
            assert row is not None
            seen.append(str(row[0]))
            if reader is None:
                return real(path, columns)
            return real(path, columns, reader)
        finally:
            if own is not None:
                own.close()

    return wrapped


def test_verify_snapshots_reader_gives_memory_back(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    checked, receipt, snapshot = _sound_snapshot(folder)
    expected = _settings_display()
    seen: list[str] = []
    real: Callable[..., tuple[dict[str, object], ...]] = loader._parquet_rows
    monkeypatch.setattr(loader, "_parquet_rows", _settings_seen(real, seen))
    verify_snapshots(checked, receipt, snapshot, None)
    assert seen
    assert all(value == expected for value in seen)


def test_mount_reader_gives_memory_back(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    _checked, store = _load_folder(folder)
    expected = _settings_display()
    seen: list[str] = []

    real: Callable[..., tuple[dict[str, object], ...]] = _MOUNT._parquet_rows
    monkeypatch.setattr(_MOUNT, "_parquet_rows", _settings_seen(real, seen))
    try:
        MountedRelease(store, folder)
    finally:
        store.close()
    assert seen
    assert all(value == expected for value in seen)


class _RefusesSettings:
    """A reader whose settings statement fails; everything else is the real one."""

    def __init__(self, inner: duckdb.DuckDBPyConnection) -> None:
        self.inner = inner
        self.asked = False

    def execute(self, query: str, *args: object) -> object:
        if query == LOW_MEMORY_READER:
            self.asked = True
            raise duckdb.InvalidInputException("invented settings refusal")
        return self.inner.execute(query, *args)

    def __getattr__(self, name: str) -> object:
        return getattr(self.inner, name)


def _refuse_settings(monkeypatch: pytest.MonkeyPatch) -> list[_RefusesSettings]:
    opened: list[_RefusesSettings] = []
    real = duckdb.connect

    def connect(
        database: str | None = None, *, read_only: bool | None = None
    ) -> object:
        if database is not None:
            return real(database, read_only=bool(read_only))
        opened.append(_RefusesSettings(real()))
        return opened[-1]

    monkeypatch.setattr(duckdb, "connect", connect)
    return opened


def test_verify_snapshots_closes_a_reader_that_refuses_its_settings(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    checked, receipt, snapshot = _sound_snapshot(_copy_release(release, tmp_path))
    opened = _refuse_settings(monkeypatch)
    with pytest.raises(
        duckdb.InvalidInputException, match=r"^invented settings refusal$"
    ):
        verify_snapshots(checked, receipt, snapshot, None)
    assert [reader.asked for reader in opened] == [True]
    assert all(_closed(reader.inner) for reader in opened)


def test_mount_closes_a_reader_that_refuses_its_settings(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    _checked, store = _load_folder(folder)
    opened = _refuse_settings(monkeypatch)
    try:
        with pytest.raises(ValueError, match=r"^mount_unverified$"):
            MountedRelease(store, folder)
        # The release check's reader never asks; the rows' reader is the last.
        assert [reader.asked for reader in opened] == [False, True]
        assert all(_closed(reader.inner) for reader in opened)
    finally:
        store.close()


def _orders(checked: CheckedRelease) -> dict[str, list[str]]:
    start = [name for name in frozenset(checked.schemas) | {"release_manifest"}]
    mount = _mount_names(checked)
    helper = [str(entry["name"]) for entry in _tables(checked)]
    return {"start": start, "mount": mount, "helper": helper}


def test_shared_reader_rows_match_each_place_order(
    release: Path, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    checked = check_release(folder)
    for order in _orders(checked).values():
        shared = duckdb.connect()
        try:
            for name in order:
                if name == "release_manifest":
                    continue
                path = _table_file(folder, checked, name)
                columns = checked.schemas[name]
                key = loader._key(name)
                fresh = loader._parquet_rows(path, columns)
                held = loader._parquet_rows(path, columns, shared)
                _assert_same_rows(fresh, held, columns, key)
        finally:
            shared.close()


def test_readers_stay_on_the_opening_thread(
    release: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = _copy_release(release, tmp_path)
    checked, receipt, snapshot = _sound_snapshot(folder)
    _checked, store = _load_folder(folder)
    identity = str(checked.document["release_id"])
    opened: list[_ThreadReader] = []
    real = duckdb.connect

    def connect(
        database: str | None = None, *, read_only: bool | None = None
    ) -> object:
        if database is None:
            reader = _ThreadReader(real())
            opened.append(reader)
            return reader
        if read_only is None:
            return real(database)
        return real(database, read_only=read_only)

    monkeypatch.setattr(duckdb, "connect", connect)
    here = threading.get_ident()
    try:
        verify_snapshots(checked, receipt, snapshot, None)
        mounted = MountedRelease(store, folder)
        load_cards(folder, identity)
        assert opened
        for reader in opened:
            assert reader.threads
            assert all(thread == here for thread in reader.threads)
        held = [
            value
            for value in vars(mounted).values()
            if isinstance(value, _ThreadReader)
            or type(value).__name__ == "DuckDBPyConnection"
        ]
        assert held == []
        assert not hasattr(mounted.plot_index, "reader")
    finally:
        store.close()


_NATIVE_REFUSALS: dict[str, type[duckdb.Error]] = {
    "cut": duckdb.InvalidInputException,
    "missing": duckdb.IOException,
}


def _refusal_word(error: BaseException) -> tuple[str, str]:
    word = getattr(error, "reason", None)
    if type(word) is not str:
        word = str(error).split("\n", 1)[0]
    return type(error).__name__, word


def _assert_same_refusal(
    error: BaseException, fault: str, path: Path, columns: Sequence[ColumnSpec]
) -> None:
    """A cut or missing file is refused as a reader of its own refuses it."""
    with pytest.raises(duckdb.Error) as alone:
        loader._parquet_rows(path, columns)
    assert _refusal_word(error) == _refusal_word(alone.value)
    assert type(error) is _NATIVE_REFUSALS[fault]


@pytest.mark.parametrize("fault", _FAULTS)
@pytest.mark.parametrize("position", _POSITIONS)
def test_start_check_refuses_exchanged_table(
    release: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fault: str,
    position: str,
) -> None:
    folder = _copy_release(release, tmp_path)
    checked, receipt, snapshot = _sound_snapshot(folder)
    columns_of = _columns_of(folder, checked)
    real = loader._parquet_rows
    seen_paths = _wrap_reads(
        monkeypatch,
        "eii_product.store.loader._parquet_rows",
        lambda _index, _path: None,
    )
    verify_snapshots(checked, receipt, snapshot, None)
    monkeypatch.undo()
    target = _position_index(position, len(seen_paths))
    previous_rows: dict[str, tuple[Mapping[str, object], ...]] = {}

    def on_read(index: int, path: Path) -> None:
        if index == target:
            if index > 1:
                prev = seen_paths[index - 2]
                previous_rows["held"] = real(prev, columns_of[prev])
            _apply_fault(path, fault, columns_of[path])

    seen = _wrap_reads(monkeypatch, "eii_product.store.loader._parquet_rows", on_read)
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    with pytest.raises((StartupRefusal, duckdb.Error)) as caught:
        verify_snapshots(checked, receipt, snapshot, None)
    kind, word = _refusal_word(caught.value)
    if fault == "changed":
        assert kind == "StartupRefusal"
        assert word == "startup_parity_failed"
    else:
        path = seen_paths[target - 1]
        _assert_same_refusal(caught.value, fault, path, columns_of[path])
    if previous_rows:
        prev = seen_paths[target - 2]
        assert previous_rows["held"] == real(prev, columns_of[prev])
        assert seen[target - 1] != prev
    assert all(_closed(connection) for connection in counter.opened)


@pytest.mark.parametrize("fault", _FAULTS)
@pytest.mark.parametrize("position", _POSITIONS)
def test_mount_refuses_exchanged_table(
    release: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fault: str,
    position: str,
) -> None:
    folder = _copy_release(release, tmp_path)
    checked, store = _load_folder(folder)
    columns_of = _columns_of(folder, checked)
    seen_paths: list[Path] = []

    real: Callable[..., tuple[dict[str, object], ...]] = _MOUNT._parquet_rows

    def count_only(
        path: Path,
        columns: Sequence[ColumnSpec],
        reader: release_check.ParquetReader | None = None,
    ) -> tuple[dict[str, object], ...]:
        seen_paths.append(path)
        if reader is None:
            return real(path, columns)
        return real(path, columns, reader)

    monkeypatch.setattr(_MOUNT, "_parquet_rows", count_only)
    try:
        MountedRelease(store, folder)
        monkeypatch.undo()
        target = _position_index(position, len(seen_paths))
        previous_rows: dict[str, tuple[Mapping[str, object], ...]] = {}

        def on_read(index: int, path: Path) -> None:
            if index == target:
                if index > 1:
                    prev = seen_paths[index - 2]
                    previous_rows["held"] = loader._parquet_rows(prev, columns_of[prev])
                _apply_fault(path, fault, columns_of[path])

        _wrap_reads(monkeypatch, "eii_product.api.release._parquet_rows", on_read)
        counter = _Counter()
        monkeypatch.setattr(duckdb, "connect", counter)
        with pytest.raises(ValueError, match="mount_unverified"):
            MountedRelease(store, folder)
        if previous_rows:
            prev = seen_paths[target - 2]
            # The previous table's sound file is unchanged; restore is not
            # needed because the fault hit only the target path.
            if prev.exists():
                assert previous_rows["held"] == loader._parquet_rows(
                    prev, columns_of[prev]
                )
        assert all(_closed(connection) for connection in counter.opened)
    finally:
        store.close()


@pytest.mark.parametrize("fault", _FAULTS)
@pytest.mark.parametrize("position", _POSITIONS)
def test_helper_refuses_exchanged_table(
    release: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fault: str,
    position: str,
) -> None:
    folder = _copy_release(release, tmp_path)
    checked = check_release(folder)
    identity = str(checked.document["release_id"])
    columns_of = _columns_of(folder, checked)
    seen_paths: list[Path] = []

    real: Callable[..., tuple[dict[str, object], ...]] = _HELPER._parquet_rows

    def count_only(
        path: Path,
        columns: Sequence[ColumnSpec],
        reader: release_check.ParquetReader | None = None,
    ) -> tuple[dict[str, object], ...]:
        seen_paths.append(path)
        if reader is None:
            return real(path, columns)
        return real(path, columns, reader)

    monkeypatch.setattr(_HELPER, "_parquet_rows", count_only)
    load_cards(folder, identity)
    monkeypatch.undo()
    folder = _copy_release(release, tmp_path / "again")
    checked = check_release(folder)
    identity = str(checked.document["release_id"])
    columns_of = _columns_of(folder, checked)
    target = _position_index(position, len(seen_paths))
    previous_rows: dict[str, tuple[Mapping[str, object], ...]] = {}
    order = [folder / str(entry["file"]) for entry in _tables(checked)]

    def on_read(index: int, path: Path) -> None:
        if index == target:
            if index > 1:
                prev = order[index - 2]
                previous_rows["held"] = loader._parquet_rows(prev, columns_of[prev])
            _apply_fault(path, fault, columns_of[path])

    _wrap_reads(
        monkeypatch,
        "product.tests.test_mounted_release_http._parquet_rows",
        on_read,
    )
    counter = _Counter()
    monkeypatch.setattr(duckdb, "connect", counter)
    with pytest.raises((AssertionError, duckdb.Error)) as caught:
        load_cards(folder, identity)
    kind, word = _refusal_word(caught.value)
    if fault == "changed":
        assert kind == "AssertionError"
        assert word
    else:
        path = order[target - 1]
        _assert_same_refusal(caught.value, fault, path, columns_of[path])
    if previous_rows:
        prev = order[target - 2]
        if prev.exists():
            assert previous_rows["held"] == loader._parquet_rows(prev, columns_of[prev])
    assert all(_closed(connection) for connection in counter.opened)
