"""OI-499: release checks and loads reuse one in-memory DuckDB reader.

Every per-file Parquet read of one check or one load runs on one in-memory
connection opened by that check or load and closed when it ends. The count of
connections no longer grows with the number of release tables, and the rows
read on the shared connection equal those read on a fresh connection per file.
Invented fixture release only; no live store.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import duckdb
import public_release_fixture as fixture
import pytest
from test_live_public_release_load import _RecordingPostgres

from eii_product.store import loader, release_check, release_shape
from eii_product.store.release_check import CheckedRelease, check_release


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
