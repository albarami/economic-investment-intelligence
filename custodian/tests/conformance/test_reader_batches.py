"""Small invented tables: streaming must preserve the whole-table readers."""

import csv
import gc
import tracemalloc
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any

import duckdb
import pytest
from builders import write_parquet
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.conformance import readers


def csv_stream(path: Path, size: int) -> Any:
    """Before implementation, exercise the existing whole-table behaviour."""
    if hasattr(readers, "csv_batches"):
        return readers.csv_batches(path, size)
    return baseline_csv(path)


def baseline_csv(path: Path) -> Any:
    header, rows = readers.read_csv_table(path)
    yield header, ()
    if rows:
        yield list(rows)


def parquet_stream(reader: readers.ParquetReader, path: Path, size: int) -> Any:
    if hasattr(reader, "batches"):
        return reader.batches(path, size)
    return baseline_parquet(reader, path)


def baseline_parquet(reader: readers.ParquetReader, path: Path) -> Any:
    header, rows, types = reader.table(path)
    yield header, types
    if rows:
        yield list(rows)


def write_csv(path: Path, header: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)


def specimen(root: Path) -> tuple[Path, Path]:
    header = ("label", "text", "instant")
    rows = [
        {"label": str(index), "text": text, "instant": "2026-02-01T00:00:00.800000Z"}
        for index, text in enumerate(["العربية", 'a,"b"', "a\r\nb", "", "tail\n"])
    ]
    csv_path, parquet_path = root / "invented.csv", root / "invented.parquet"
    write_csv(csv_path, header, rows)
    write_parquet(parquet_path, header, rows)
    return csv_path, parquet_path


@pytest.mark.parametrize("form", ["csv", "parquet"])
def test_no_batch_is_longer_than_asked(tmp_path: Path, form: str) -> None:
    csv_path, parquet_path = specimen(tmp_path)
    with readers.ParquetReader() as reader:
        stream = (
            csv_stream(csv_path, 2)
            if form == "csv"
            else parquet_stream(reader, parquet_path, 2)
        )
        next(stream)
        assert [len(batch) for batch in stream] == [2, 2, 1]


@pytest.mark.parametrize("size", [1, 2, 3, 5, 9])
def test_rows_header_and_types_equal_present_readers(tmp_path: Path, size: int) -> None:
    csv_path, parquet_path = specimen(tmp_path)
    header, rows = readers.read_csv_table(csv_path)
    stream = csv_stream(csv_path, size)
    assert next(stream) == (header, ())
    assert tuple(row for batch in stream for row in batch) == rows
    with readers.ParquetReader() as reader:
        header, rows, types = reader.table(parquet_path)
        stream = parquet_stream(reader, parquet_path, size)
        assert next(stream) == (header, types)
        assert tuple(row for batch in stream for row in batch) == rows


def outcome(path: Path, *, batched: bool) -> object:
    try:
        if batched:
            stream = csv_stream(path, 1)
            header, types = next(stream)
            assert types == ()
            return header, tuple(row for batch in stream for row in batch)
        return readers.read_csv_table(path)
    except readers.ReadFailure as exc:
        return exc.reason
    except Exception as exc:
        return type(exc).__name__, str(exc)


@pytest.mark.parametrize(
    "payload",
    [
        b"a,b\nshort\n",
        b"a,b\nshort\n" + b"x,y\n" * 4000 + b"\xff",
        b'a,b\nshort\n"broken',
        b"a,b\nx,\xff",
        b"",
        b"a,b\n",
        b"\xef\xbb\xbf",
    ],
)
def test_csv_end_decides(tmp_path: Path, payload: bytes) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(payload)
    assert outcome(path, batched=True) == outcome(path, batched=False)


def test_csv_missing_file(tmp_path: Path) -> None:
    path = tmp_path / "absent.csv"
    assert outcome(path, batched=True) == outcome(path, batched=False) == "MISSING_FILE"


def test_wrong_width_stops_rows_but_reads_to_end(tmp_path: Path) -> None:
    path = tmp_path / "invented.csv"
    path.write_text("a,b\none,two\nshort\nlater,row\n", encoding="utf-8")
    stream = csv_stream(path, 1)
    assert next(stream) == (("a", "b"), ())
    assert next(stream) == [{"a": "one", "b": "two"}]
    with pytest.raises(readers.ReadFailure, match=r"^ROW_WIDTH$"):
        for _batch in stream:
            raise AssertionError("no batch may be yielded after a wrong-width row")


def test_csv_memory_is_one_batch(tmp_path: Path) -> None:
    def peak(count: int) -> int:
        path = tmp_path / "invented.csv"
        with path.open("w", encoding="utf-8") as stream:
            stream.write("a,b\n")
            for _ in range(count):
                stream.write("invented,العربية\n")
        gc.collect()
        tracemalloc.start()
        try:
            stream = csv_stream(path, 100)
            next(stream)
            seen = 0
            for batch in stream:
                seen += len(batch)
            assert seen == count
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    small, large = peak(20_000), peak(60_000)
    assert large - small < 1_000_000, (small, large)


def test_truncated_parquet_closes(tmp_path: Path) -> None:
    _, good = specimen(tmp_path)
    broken = tmp_path / "cut.parquet"
    payload = good.read_bytes()
    broken.write_bytes(payload[: len(payload) // 2])
    with readers.ParquetReader() as reader:
        with pytest.raises(readers.ReadFailure, match=r"^PARQUET_UNREADABLE$"):
            list(parquet_stream(reader, broken, 2))
        assert reader._connection is None
        assert len(reader.table(good)[1]) == 5


class EngineFailure(Exception):
    pass


class FakeConnection:
    """A pending result is released only by replacement or connection close."""

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.pending = False
        self.closed = False
        self.statement = ""
        self.calls: list[int] = []

    def execute(self, statement: str, parameters: object = None) -> Any:
        if self.pending and statement != "SELECT 1":
            raise EngineFailure("pending result")
        self.statement = statement
        if statement == "SELECT 1":
            self.pending = False
        return self

    def fetchall(self) -> Any:
        if self.statement.startswith("DESCRIBE"):
            return [("label", "VARCHAR")]
        if "parquet_kv" in self.statement:
            return []
        return [("one",), ("two",)]

    def fetchmany(self, size: int) -> Any:
        self.calls.append(size)
        if len(self.calls) == 1:
            self.pending = True
            return [("one",)]
        if self.fail:
            raise EngineFailure("invented late engine failure")
        self.pending = False
        return []

    def close(self) -> None:
        self.closed = True
        self.pending = False


def fake_driver(
    monkeypatch: pytest.MonkeyPatch, *, fail: bool = False
) -> list[FakeConnection]:
    connections: list[FakeConnection] = []

    def connect() -> FakeConnection:
        connection = FakeConnection(fail=fail)
        connections.append(connection)
        return connection

    monkeypatch.setattr(
        readers.importlib,
        "import_module",
        lambda _: SimpleNamespace(connect=connect, Error=EngineFailure),
    )
    return connections


def test_engine_failure_after_first_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connections = fake_driver(monkeypatch, fail=True)
    with readers.ParquetReader() as reader:
        stream = parquet_stream(reader, tmp_path / "invented.parquet", 1)
        next(stream)
        next(stream)
        error: Exception | None = None
        try:
            list(stream)
        except Exception as exc:
            error = exc
        assert isinstance(error, readers.ReadFailure), repr(error)
        assert error.reason == "PARQUET_UNREADABLE"
        assert reader._connection is None
        assert connections[0].closed


@pytest.mark.parametrize("fault", [EngineFailure, RuntimeError])
def test_failed_open_closes_the_published_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: type[Exception]
) -> None:
    connections = fake_driver(monkeypatch)
    original = readers.ParquetReader._open

    def interrupted_open(reader: readers.ParquetReader, driver: Any) -> Any:
        original(reader, driver)
        raise fault("invented acquisition interruption")

    monkeypatch.setattr(readers.ParquetReader, "_open", interrupted_open)
    with readers.ParquetReader() as reader:
        error: Exception | None = None
        try:
            list(parquet_stream(reader, tmp_path / "invented.parquet", 1))
        except Exception as exc:
            error = exc
        if fault is EngineFailure:
            assert isinstance(error, readers.ReadFailure), repr(error)
            assert error.reason == "PARQUET_UNREADABLE"
        else:
            assert type(error) is RuntimeError, repr(error)
            assert str(error) == "invented acquisition interruption"
        assert reader._connection is None
        assert len(connections) == 1
        assert connections[0].closed


def test_one_connection_for_all_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, path = specimen(tmp_path)
    opened: list[Any] = []
    original = duckdb.connect

    def connect() -> Any:
        connection = original()
        opened.append(connection)
        return connection

    monkeypatch.setattr(duckdb, "connect", connect)
    with readers.ParquetReader() as reader:
        reader.kv(path)
        reader.table(path)
        list(parquet_stream(reader, path, 2))
        assert len(opened) == 1


@pytest.mark.parametrize("action", ["stop", "raise"])
def test_caller_closes_pending_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    connections = fake_driver(monkeypatch)
    path = tmp_path / "invented.parquet"
    with readers.ParquetReader() as reader:
        try:
            with closing(parquet_stream(reader, path, 1)) as stream:
                next(stream)
                next(stream)
                assert connections[0].pending, (
                    "the first batch must leave a live result"
                )
                if action == "raise":
                    raise RuntimeError("invented caller failure")
        except RuntimeError as exc:
            assert str(exc) == "invented caller failure"
        assert not connections[0].pending
        assert not connections[0].closed
        assert reader.table(path)[1] == ({"label": "one"}, {"label": "two"})
        assert len(connections) == 1
        assert connections[0].calls == [1]


@pytest.mark.parametrize("operation", ["table", "kv", "batches"])
def test_second_read_is_refused_without_mixing(tmp_path: Path, operation: str) -> None:
    _, path = specimen(tmp_path)
    with readers.ParquetReader() as reader:
        with closing(parquet_stream(reader, path, 2)) as stream:
            next(stream)
            first = next(stream)
            with pytest.raises(readers.ReadFailure, match=r"^PARQUET_BUSY$"):
                if operation == "batches":
                    list(parquet_stream(reader, path, 1))
                else:
                    getattr(reader, operation)(path)
            assert reader._connection is not None
            rest = list(stream)
        assert [row["label"] for batch in [first, *rest] for row in batch] == [
            "0",
            "1",
            "2",
            "3",
            "4",
        ]
        assert len(reader.table(path)[1]) == 5


def test_reader_exit_closes_an_abandoned_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connections = fake_driver(monkeypatch)
    with readers.ParquetReader() as reader:
        stream = parquet_stream(reader, tmp_path / "invented.parquet", 1)
        next(stream)
        next(stream)
    assert connections[0].closed
    assert reader._connection is None
    stream.close()


def test_cleanup_engine_failure_closes_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connections = fake_driver(monkeypatch)
    original = FakeConnection.execute

    def execute(
        connection: FakeConnection, statement: str, parameters: object = None
    ) -> Any:
        if statement == "SELECT 1":
            raise EngineFailure("invented cleanup failure")
        return original(connection, statement, parameters)

    monkeypatch.setattr(FakeConnection, "execute", execute)
    with readers.ParquetReader() as reader:
        stream = parquet_stream(reader, tmp_path / "invented.parquet", 1)
        next(stream)
        next(stream)
        error: Exception | None = None
        try:
            stream.close()
        except Exception as exc:
            error = exc
        assert isinstance(error, readers.ReadFailure), repr(error)
        assert error.reason == "PARQUET_UNREADABLE"
        assert reader._connection is None
        assert connections[0].closed
        assert len(reader.table(tmp_path / "another.parquet")[1]) == 2


@pytest.mark.parametrize("stage", ["import", "convert", "fetch", "cleanup"])
def test_unexpected_failure_closes_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    connections = fake_driver(monkeypatch)
    path = tmp_path / "invented.parquet"
    with readers.ParquetReader() as reader:
        reader.table(path)

        def fail(*_args: Any) -> Any:
            raise RuntimeError("invented interruption")

        if stage == "import":
            monkeypatch.setattr(readers.importlib, "import_module", fail)
        elif stage == "convert":
            monkeypatch.setattr(readers, "_cell_text", fail)
        elif stage == "fetch":
            monkeypatch.setattr(FakeConnection, "fetchmany", fail)
        else:
            original = FakeConnection.execute

            def execute(
                connection: FakeConnection, statement: str, parameters: object = None
            ) -> Any:
                if statement == "SELECT 1":
                    return fail()
                return original(connection, statement, parameters)

            monkeypatch.setattr(FakeConnection, "execute", execute)
        error: Exception | None = None
        try:
            list(parquet_stream(reader, path, 1))
        except Exception as exc:
            error = exc
        assert type(error) is RuntimeError, repr(error)
        assert str(error) == "invented interruption"
        assert reader._connection is None
        assert connections[0].closed


@pytest.mark.parametrize("action", ["stop", "raise"])
def test_native_early_close_then_another_file(tmp_path: Path, action: str) -> None:
    _, first = specimen(tmp_path)
    other = tmp_path / "another.parquet"
    write_parquet(other, ("other",), [{"other": "distinct"}])
    with readers.ParquetReader() as reader:
        try:
            with closing(parquet_stream(reader, first, 2)) as stream:
                next(stream)
                next(stream)
                if action == "raise":
                    raise RuntimeError("invented caller failure")
        except RuntimeError as exc:
            assert str(exc) == "invented caller failure"
        assert reader.table(other) == (
            ("other",),
            ({"other": "distinct"},),
            ("VARCHAR",),
        )


@pytest.mark.parametrize("size", [0, -1, True, False, 1.5, "2", None])
@pytest.mark.parametrize("form", ["csv", "parquet"])
def test_size_refused_before_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: Any, form: str
) -> None:
    opened: list[object] = []
    original = Path.open

    def tracked_open(path: Path, *args: Any, **kwargs: Any) -> Any:
        opened.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", tracked_open)
    with readers.ParquetReader() as reader:
        error: Exception | None = None
        try:
            if form == "csv":
                list(csv_stream(tmp_path / "absent.csv", size))
            else:
                list(parquet_stream(reader, tmp_path / "absent.parquet", size))
        except Exception as exc:
            error = exc
        assert isinstance(error, ValueError), repr(error)
        assert str(error) == "size must be a positive integer"
        assert opened == []
        assert reader._connection is None


_TEXT_TABLES = st.integers(min_value=1, max_value=5).flatmap(
    lambda width: st.tuples(
        st.just(width),
        st.lists(
            st.lists(
                st.text(
                    alphabet=st.characters(blacklist_categories=("Cs",)), max_size=12
                ),
                min_size=width,
                max_size=width,
            ),
            max_size=9,
        ),
    )
)


@settings(max_examples=30, deadline=None)
@example((1, [["\x00"], ["العربية"]]), 1)
@example((1, []), 2)
@given(_TEXT_TABLES, st.integers(min_value=1, max_value=15))
def test_any_text_table_matches_present_reader(
    table: tuple[int, list[list[str]]], size: int
) -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        width, cells = table
        header = tuple(f"column_{index}" for index in range(width))
        rows = [dict(zip(header, row, strict=True)) for row in cells]
        csv_path, parquet_path = root / "invented.csv", root / "invented.parquet"
        write_csv(csv_path, header, rows)
        # Parameters also admit NUL cells, which SQL string fixtures cannot hold.
        with duckdb.connect() as connection:
            columns = ", ".join(f"{name} VARCHAR" for name in header)
            connection.execute(f"CREATE TABLE invented ({columns})")
            if cells:
                placeholders = ", ".join("?" for _ in header)
                connection.executemany(
                    f"INSERT INTO invented VALUES ({placeholders})", cells
                )
            connection.sql("SELECT * FROM invented").write_parquet(str(parquet_path))
        csv_result = csv_stream(csv_path, size)
        assert next(csv_result) == (header, ())
        batches = list(csv_result)
        assert all(0 < len(batch) <= size for batch in batches)
        assert (
            tuple(row for batch in batches for row in batch)
            == readers.read_csv_table(csv_path)[1]
        )
        with readers.ParquetReader() as reader:
            names, expected, types = reader.table(parquet_path)
            stream = parquet_stream(reader, parquet_path, size)
            assert next(stream) == (names, types)
            batches = list(stream)
            assert all(0 < len(batch) <= size for batch in batches)
            assert tuple(row for batch in batches for row in batch) == expected
