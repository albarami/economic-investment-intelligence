"""The key log: whole keys, sorted runs in a folder of the caller, one line held."""

import gc
import os
import tempfile
import weakref
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Never

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.conformance import feed, key_log
from eii_custodian.conformance.key_log import KeyLog, KeyLogFailure, repeated, walk
from eii_custodian.conformance.tally import Tally

Key = tuple[str, ...]
MESSAGE = "the key log could not be used"
LONG = "k" * 64
# Texts that a careless line would join or split: separators of fields and of
# lines, the escape itself, an empty text, Arabic, a character outside the basic
# plane, rarer separators of lines, and two texts equal in their first 64.
TEXTS = (
    "",
    "a",
    "b",
    "a\tb",
    "b\tc",
    "a\\tb",
    "\\",
    "\\\\",
    "a\\",
    "\t",
    "\n",
    "\r",
    "\r\n",
    "a\nb",
    "\\n",
    "مؤسسة",
    "\U0001f600",
    "\u2028",
    "a\u2029b",
    "\x85",
    "\x1c",
    "\x0b",
    "\x0c",
    LONG + "x",
    LONG + "y",
)
KEYS = st.integers(min_value=1, max_value=4).flatmap(
    lambda width: st.lists(st.tuples(*[st.sampled_from(TEXTS)] * width), max_size=24)
)
SMALL = 400  # bytes: a run after every two or three lines


def _later_rows(keys: list[Key]) -> list[int]:
    """The plain set: each row whose key stood in an earlier row."""
    seen: set[Key] = set()
    found = []
    for row, key in enumerate(keys):
        if key in seen:
            found.append(row)
        seen.add(key)
    return found


def _log(folder: Path | None, run_bytes: int = SMALL) -> KeyLog:
    """A log on the held folder; the descriptor goes when the log is forgotten."""
    if folder is None:
        return KeyLog(None, run_bytes)
    held = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    log = KeyLog(held, run_bytes)
    weakref.finalize(log, os.close, held)
    return log


def _filled(keys: list[Key], folder: Path | None, run_bytes: int = SMALL) -> KeyLog:
    log = _log(folder, run_bytes)
    for row, key in enumerate(keys):
        log.add(key, row, *key[:1])
    return log


def _runs(folder: Path) -> list[Path]:
    """The runs in their order; every one is a file, no folder is ever made."""
    runs = sorted(folder.iterdir())
    assert runs and all(run.is_file() for run in runs)
    assert all(run.stat().st_mode & 0o077 == 0 for run in runs)  # nobody else reads
    return runs


# ---- T5: the bound ----


def test_a_log_holds_no_more_than_its_bound(tmp_path: Path) -> None:
    run_bytes = 4000
    log = _log(tmp_path, run_bytes)
    for row in range(1000):
        log.add((f"key-{row % 7}", "invented"), row)
        assert log.held <= run_bytes
    assert 0 < log.held <= run_bytes
    assert sorted(repeated(log)) == list(range(7, 1000))
    assert list(tmp_path.iterdir()) == []


def test_a_line_longer_than_the_bound_is_written_at_once(tmp_path: Path) -> None:
    log = _log(tmp_path, 100)
    log.add(("a" * 500,), 0)
    log.add(("a" * 500,), 1)
    assert log.held <= 100
    assert list(repeated(log)) == [1]


# ---- T6: the rows of repeated keys, against a plain set ----

RUNS_ONE_AND_THREE = [("a",), ("b",), ("b",), ("b",), ("b",), ("b",), ("b",), ("a",)]


@settings(max_examples=600, deadline=None)
@given(keys=KEYS)
@example(keys=RUNS_ONE_AND_THREE)
@example(keys=[(LONG + "x",), (LONG + "y",)])
@example(keys=[("a\tb", "c"), ("a", "b\tc")])
@example(keys=[("a",), ("b",), ("b",), ("b",), ("c",), ("c",)])
@example(keys=[("a",), ("b",)])
def test_repeated_gives_the_rows_of_a_plain_set(keys: list[Key]) -> None:
    with tempfile.TemporaryDirectory() as name:
        on_disk = _filled(keys, Path(name))
        assert sorted(repeated(on_disk)) == _later_rows(keys)
        assert list(Path(name).iterdir()) == []
    assert sorted(repeated(_filled(keys, None))) == _later_rows(keys)


@settings(max_examples=600, deadline=None)
@given(keys=KEYS)
@example(keys=RUNS_ONE_AND_THREE)
@example(keys=[("\ud800",), ("\U00010000",), ("\uffff",)])
def test_the_order_in_memory_and_in_the_files_is_the_same(keys: list[Key]) -> None:
    in_memory = list(_filled(keys, None).lines())
    with tempfile.TemporaryDirectory() as name:
        assert list(_filled(keys, Path(name)).lines()) == in_memory
    assert in_memory == sorted(in_memory)
    assert len(in_memory) == len(keys)
    assert all(line.endswith("\n") and line.count("\n") == 1 for line in in_memory)


def _line(key: Key) -> str:
    log = KeyLog()
    log.add(key, 0)
    (line,) = log.lines()
    return line


@settings(max_examples=600, deadline=None)
@given(keys=KEYS)
@example(keys=[("a\tb", "c"), ("a", "b\tc")])
@example(keys=[("a\nb",), ("a\\nb",)])
@example(keys=[(LONG + "x",), (LONG + "y",)])
def test_two_different_keys_never_give_one_line(keys: list[Key]) -> None:
    lines = {key: _line(key) for key in keys}
    assert len(set(lines.values())) == len(lines)


@settings(max_examples=600, deadline=None)
@given(keys=KEYS)
def test_walk_gives_back_every_key_whole(keys: list[Key]) -> None:
    with tempfile.TemporaryDirectory() as name:
        walked = list(walk(_filled(keys, Path(name))))
    assert Counter(walked) == Counter(
        (key, row, key[:1]) for row, key in enumerate(keys)
    )


def test_the_rows_of_one_key_stand_in_the_order_of_the_feed(tmp_path: Path) -> None:
    log = _log(tmp_path, SMALL)
    for row in (0, 1, 2, 10, 100, 1000):
        log.add(("a",), row, f"rest {row}")
    assert [(row, rest) for _key, row, rest in walk(log)] == [
        (row, (f"rest {row}",)) for row in (0, 1, 2, 10, 100, 1000)
    ]


@settings(max_examples=600, deadline=None)
@given(keys=KEYS, sides=st.lists(st.integers(0, 2), min_size=40, max_size=40))
def test_several_logs_are_walked_like_one(keys: list[Key], sides: list[int]) -> None:
    with tempfile.TemporaryDirectory() as name:
        logs = [_log(Path(name), SMALL) for _ in range(3)]
        for row, key in enumerate(keys):
            logs[sides[row % 40]].add(key, row, key[0])
        assert list(walk(*logs)) == list(walk(_filled(keys, None)))
        assert list(Path(name).iterdir()) == []


def test_several_logs_leave_no_file_when_the_walk_stops(tmp_path: Path) -> None:
    logs = [_filled([("a",), ("b",)] * 20, tmp_path) for _ in range(2)]
    assert len({run.name.split("-")[0] for run in _runs(tmp_path)}) == 2
    lines = walk(*logs)
    assert next(lines)[0] == ("a",)
    lines.close()
    assert list(tmp_path.iterdir()) == []


def test_logs_with_keys_of_two_widths_are_not_walked_together() -> None:
    logs = [_filled([("a",)], None), _filled([("a", "b")], None)]
    with pytest.raises(ValueError, match="of one width"):
        next(walk(*logs))
    assert list(walk()) == []


def test_two_widths_leave_no_file(tmp_path: Path) -> None:
    logs = [
        _filled([("a",), ("b",)] * 20, tmp_path),
        _filled([("a", "b"), ("b", "a")] * 20, tmp_path),
    ]
    assert len({run.name.split("-")[0] for run in _runs(tmp_path)}) == 2
    with pytest.raises(ValueError, match="of one width"):
        next(walk(*logs))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("broken", [0, 1, 2])
def test_one_log_that_cannot_be_read_leaves_no_file_of_any(
    tmp_path: Path, broken: int
) -> None:
    logs = []
    for number in range(3):
        home = tmp_path / str(number)
        home.mkdir()
        logs.append(_filled([("a",), ("b",)] * 20, home))
    run = _runs(tmp_path / str(broken))[0]
    run.rename(tmp_path / "taken away")
    with pytest.raises(KeyLogFailure) as caught:
        next(walk(*logs))
    assert str(caught.value) == "the key log could not be used"
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert [list((tmp_path / str(n)).iterdir()) for n in range(3)] == [[], [], []]


# ---- T7: the folder ----


def test_no_folder_is_made_or_removed(tmp_path: Path) -> None:
    identity = tmp_path.stat().st_ino
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    assert len(_runs(tmp_path)) > 1
    assert sorted(repeated(log)) == list(range(2, 40))
    assert list(tmp_path.iterdir()) == []
    assert tmp_path.stat().st_ino == identity


@pytest.mark.parametrize("what", ("empty", "filled", "link"))
@pytest.mark.parametrize("moment", ("before", "after"))
def test_a_folder_put_in_place_of_the_held_one_is_never_touched(
    tmp_path: Path, moment: str, what: str
) -> None:
    """The held folder is moved, before the first run or after it, and another
    folder, or a link to one, stands under its name. The log goes on in its own."""
    folder, moved, theirs = (tmp_path / name for name in ("work", "moved", "theirs"))
    folder.mkdir()
    theirs.mkdir()
    keys = [("a",), ("b",)] * 20
    log = _log(folder)
    if moment == "after":
        for row, key in enumerate(keys[:20]):
            log.add(key, row)
        assert _runs(folder)
    folder.rename(moved)
    if what == "link":
        folder.symlink_to(theirs)
    else:
        folder.mkdir()
    if what != "empty":
        (folder / "note").write_text("theirs", encoding="utf-8")
    identity, names = folder.stat().st_ino, [item.name for item in folder.iterdir()]
    start = 20 if moment == "after" else 0
    for row, key in enumerate(keys[start:], start):
        log.add(key, row)
        assert [item.name for item in folder.iterdir()] == names
    assert _runs(moved)
    assert sorted(repeated(log)) == list(range(2, 40))
    assert list(moved.iterdir()) == []
    assert folder.stat().st_ino == identity
    assert [item.name for item in folder.iterdir()] == names


def test_a_link_under_the_name_of_the_next_run_is_not_followed(tmp_path: Path) -> None:
    held, theirs = tmp_path / "held", tmp_path / "theirs"
    held.mkdir()
    log = _log(held)
    while not log._runs:
        log.add(("a",), log._size)
    first = _runs(held)[0]
    (held / f"{first.name.split('-')[0]}-000001").symlink_to(theirs)
    with pytest.raises(KeyLogFailure) as caught:
        for row in range(40):
            log.add(("a",), row)
    assert _is_bare(caught.value)
    assert not theirs.exists()


def test_the_runs_are_removed_after_an_exception_inside_the_walk(
    tmp_path: Path,
) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    with pytest.raises(RuntimeError, match="invented"):
        for _line in walk(log):
            assert _runs(tmp_path)
            raise RuntimeError("invented")
    assert list(tmp_path.iterdir()) == []


def test_the_runs_are_removed_when_the_reader_stops_half_way(tmp_path: Path) -> None:
    lines = _filled([("a",), ("b",)] * 20, tmp_path).lines()
    assert next(lines).startswith("a\t")
    assert _runs(tmp_path)
    lines.close()
    assert list(tmp_path.iterdir()) == []


def test_the_runs_are_removed_when_nobody_reads_the_lines(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="invented"), _log(tmp_path, SMALL) as log:
        for row in range(40):
            log.add(("a",), row)
        assert _runs(tmp_path)
        raise RuntimeError("invented")
    assert list(tmp_path.iterdir()) == []


def test_a_log_without_a_folder_writes_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    log = _filled([("a",), ("b",)] * 500, None, run_bytes=100)
    assert list(tmp_path.iterdir()) == []
    assert sorted(repeated(log)) == list(range(2, 1000))
    assert list(tmp_path.iterdir()) == []


# ---- T8: a failure of these files ----


def _is_bare(failure: KeyLogFailure) -> bool:
    return (
        failure.args == (MESSAGE,)
        and failure.__cause__ is None
        and failure.__context__ is None
    )


def test_a_folder_that_is_gone_is_a_bare_failure(tmp_path: Path) -> None:
    folder = tmp_path / "gone"
    folder.mkdir()
    log = _log(folder)
    folder.rmdir()
    with pytest.raises(KeyLogFailure) as caught:
        for row in range(40):
            log.add(("a",), row)
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)


def test_a_failure_to_write_is_bare_and_leaves_no_file(tmp_path: Path) -> None:
    log = _log(tmp_path, SMALL)
    row = 10
    for earlier in range(row):
        log.add(("a",), earlier)
    (written,) = _runs(tmp_path)  # the first run is written
    log_name, number = written.name.split("-")
    taken = tmp_path / f"{log_name}-{int(number) + 1:06d}"
    taken.mkdir()  # the next run cannot be a file
    with pytest.raises(KeyLogFailure) as caught:
        for later in range(row, row + 40):
            log.add(("a",), later)
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)
    # the run is gone; the folder that this log did not make stays
    assert list(tmp_path.iterdir()) == [taken]


def test_a_failure_to_read_is_bare_and_leaves_no_file(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    first = _runs(tmp_path)[0]
    first.unlink()
    first.mkdir()  # a run that cannot be read
    with pytest.raises(KeyLogFailure) as caught:
        list(log.lines())
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == [first]


def test_a_file_under_the_name_of_a_run_stays_and_the_closing_fails(
    tmp_path: Path,
) -> None:
    """The run is deleted first, so the system may give its number again."""
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    place = _runs(tmp_path)[0]
    place.unlink()
    place.write_text("theirs", encoding="utf-8")
    before = (place.stat().st_ino, place.read_bytes())
    with pytest.raises(KeyLogFailure) as caught:
        log.close()
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == [place]
    assert (place.stat().st_ino, place.read_bytes()) == before


def test_a_file_beside_the_runs_stays(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    place = tmp_path / "theirs"
    place.write_text("theirs", encoding="utf-8")
    log.close()
    assert list(tmp_path.iterdir()) == [place]
    assert place.read_text(encoding="utf-8") == "theirs"


def test_a_run_that_is_no_text_is_a_bare_failure(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    _runs(tmp_path)[0].write_bytes(b"\xff\xfe\n")
    with pytest.raises(KeyLogFailure) as caught:
        list(log.lines())
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_a_run_that_cannot_be_removed_is_a_bare_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_name: str, *, dir_fd: int) -> None:
        raise OSError("an invented path")

    log = _filled([("a",), ("b",)] * 20, tmp_path)
    monkeypatch.setattr(key_log.os, "unlink", refuse)
    with pytest.raises(KeyLogFailure) as caught:
        list(log.lines())
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)


# ---- cleanup T1: failed removal must remain reachable ----


REMOVE = os.unlink


class _Removal:
    """The removal of a run, with a fault before it; the logs asked, in their order."""

    def __init__(self, fault: Callable[[str], None]) -> None:
        self.fault = fault
        self.asked: list[str] = []
        self.names: list[str] = []

    def __call__(self, name: str, *, dir_fd: int) -> None:
        log = name.split("-")[0]
        self.names.append(name)
        if self.asked[-1:] != [log]:
            self.asked.append(log)
        self.fault(log)
        REMOVE(name, dir_fd=dir_fd)


def _raising(problem: BaseException, times: int | None = None) -> _Removal:
    """A removal that fails, always or only the first times."""

    def fault(_log: str) -> None:
        if times is None or len(removal.names) <= times:
            raise problem

    removal = _Removal(fault)
    return removal


def _held(folder: Path) -> int:
    """The descriptor of a folder for a set of logs; the test process keeps it."""
    descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    HELD.append(descriptor)
    return descriptor


HELD: list[int] = []


@pytest.fixture(autouse=True)
def _let_go() -> Iterator[None]:
    yield
    while HELD:
        os.close(HELD.pop())


def _stand(log: str, folder: Path) -> list[Path]:
    """The files of one log that stand in the folder."""
    return sorted(path for path in folder.iterdir() if path.name.startswith(log))


def _files(log: KeyLog, folder: Path) -> str:
    """The name that all files of this log begin with; there are several."""
    runs = _stand(log._name, folder)
    assert len(runs) > 1 and all(run.is_file() for run in runs)
    return log._name


@pytest.mark.parametrize("missing", [False, True])
def test_t1_failed_removal_can_be_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: bool
) -> None:
    """Also a removal that says the file is missing while it stands there."""
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    runs = _stand(_files(log, tmp_path), tmp_path)
    fault = FileNotFoundError if missing else OSError
    removal = _raising(fault("invented removal"), 1)
    monkeypatch.setattr(key_log.os, "unlink", removal)
    with pytest.raises(KeyLogFailure) as caught:
        log.close()
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == runs[:1] and log.files_held
    assert log._waiting == [] and log._runs == [] and log._size == 0
    log.close()
    assert list(tmp_path.iterdir()) == [] and not log.files_held
    log.close()
    assert removal.names == [run.name for run in [*runs, runs[0]]]


def test_t1_files_already_removed_are_told_once(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    for run in _stand(_files(log, tmp_path), tmp_path):
        run.unlink()
    with pytest.raises(KeyLogFailure) as caught:
        log.close()
    assert _is_bare(caught.value) and not log.files_held
    log.close()
    assert list(tmp_path.iterdir()) == []


def test_a_foreign_file_met_beside_an_error_is_told_at_the_next_closing(
    tmp_path: Path,
) -> None:
    logs = key_log.KeyLogs(["a"], _held(tmp_path), SMALL)
    for row in range(40):
        logs["a"].add(("a",), row)
    place = _stand(_files(logs["a"], tmp_path), tmp_path)[0]
    place.unlink()
    place.write_text("theirs", encoding="utf-8")
    problem = RuntimeError("invented work")
    _raised_in(logs, "with", problem)
    assert getattr(problem, "__notes__", []) == [key_log.HELD_NOTE]
    assert logs.files_held
    with pytest.raises(KeyLogFailure):
        logs.close()
    logs.close()
    assert not logs.files_held
    assert [path.read_text(encoding="utf-8") for path in tmp_path.iterdir()] == [
        "theirs"
    ]


def test_a_run_that_cannot_be_opened_for_writing_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_descriptor: int) -> Never:
        assert list(tmp_path.iterdir())  # the file of the run stands already
        raise OSError("invented")

    log = _log(tmp_path)
    log.add(("a",), 0)
    monkeypatch.setattr(key_log.os, "dup", refuse)
    with pytest.raises(KeyLogFailure) as caught:
        log._write_run()
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_a_forgotten_log_lets_go_of_its_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gc.collect()  # what earlier tests left goes first
    held, before = _held(tmp_path), len(os.listdir("/proc/self/fd"))
    log = KeyLog(held, SMALL)
    for row in range(40):
        log.add(("a",), row)
    with monkeypatch.context() as patch:  # a kept error would keep the log alive
        patch.setattr(key_log.os, "unlink", _raising(OSError("invented")))
        with pytest.raises(KeyLogFailure):
            log.close()
    assert len(os.listdir("/proc/self/fd")) > before
    del log
    gc.collect()
    assert len(os.listdir("/proc/self/fd")) == before


def test_cleanup_countercase(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    _files(log, tmp_path)
    log.close()
    log.close()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("interrupted", [False, True])
def test_t2_partial_removal_can_be_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupted: bool
) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    runs = _stand(_files(log, tmp_path), tmp_path)
    problem = KeyboardInterrupt("invented interrupt")

    def partial(_log: str) -> None:
        if len(removal.names) <= len(runs) // 2:
            return
        raise problem if interrupted else OSError("invented partial removal")

    removal = _Removal(partial)
    monkeypatch.setattr(key_log.os, "unlink", removal)
    with pytest.raises(BaseException) as caught:
        log.close()
    if interrupted:
        assert caught.value is problem
    else:
        assert isinstance(caught.value, KeyLogFailure) and _is_bare(caught.value)
    assert sorted(tmp_path.iterdir()) == runs[len(runs) // 2 :]
    monkeypatch.setattr(key_log.os, "unlink", REMOVE)
    log.close()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "route",
    [
        "context",
        "write",
        "lines",
        "walk",
        "reader_lines",
        "reader_walk",
        "throw_lines",
        "throw_walk",
    ],
)
@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("cleanup_interrupt", [False, True])
def test_t3_first_error_survives(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    interrupted: bool,
    cleanup_interrupt: bool,
) -> None:
    logs = [_filled([("a",), ("b",)] * 20, tmp_path) for _ in range(2)]
    logs[0].add(("tail",), 100)
    homes = [_files(log, tmp_path) for log in logs]
    primary = (
        KeyboardInterrupt("invented work") if interrupted else RuntimeError("work")
    )
    removal = _raising(
        KeyboardInterrupt("invented cleanup interrupt")
        if cleanup_interrupt
        else OSError("invented cleanup")
    )

    def fail_open(*_args: object, **_kwargs: object) -> Never:
        raise primary

    monkeypatch.setattr(key_log.os, "unlink", removal)
    with pytest.raises(BaseException) as caught:
        if route == "context":
            with logs[0]:
                raise primary
        elif route == "write":
            with monkeypatch.context() as patch:
                patch.setattr(key_log, "_text", fail_open)
                logs[0]._write_run()
        elif route in ("lines", "walk"):
            with monkeypatch.context() as patch:
                patch.setattr(key_log, "_text", fail_open)
                next(logs[0].lines() if route == "lines" else walk(*logs))
        elif route.startswith("throw_"):
            stream = logs[0].lines() if route == "throw_lines" else walk(*logs)
            next(stream)
            stream.throw(primary)
        else:
            stream = logs[0].lines() if route == "reader_lines" else walk(*logs)
            with closing(stream):
                next(stream)
                raise primary
    assert caught.value is primary
    assert set(removal.asked) == set(homes if route.endswith("walk") else homes[:1])
    assert all(_stand(home, tmp_path) for home in homes)
    assert all(log.files_held for log in logs)
    monkeypatch.setattr(key_log.os, "unlink", REMOVE)
    for log in logs:
        log.close()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("route", ["lines", "walk"])
def test_t3_early_stop_defers_cleanup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    logs = [_filled([("a",), ("b",)] * 20, tmp_path) for _ in range(2)]
    homes = [_files(log, tmp_path) for log in logs]
    stream = logs[0].lines() if route == "lines" else walk(*logs)
    next(stream)
    monkeypatch.setattr(key_log.os, "unlink", _raising(OSError("invented cleanup")))
    stream.close()
    assert all(_stand(home, tmp_path) for home in homes)
    assert all(log.files_held for log in logs)
    for log in logs[:1] if route == "lines" else logs:
        with pytest.raises(KeyLogFailure) as caught:
            log.close()
        assert _is_bare(caught.value)
    monkeypatch.setattr(key_log.os, "unlink", REMOVE)
    for log in logs:
        log.close()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("route", ["write", "lines", "walk"])
def test_t3_io_failure_is_bare_despite_cleanup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    logs = [_filled([("a",), ("b",)] * 20, tmp_path) for _ in range(2)]
    logs[0].add(("tail",), 100)
    for log in logs:
        _files(log, tmp_path)

    def fail_open(*_args: object, **_kwargs: object) -> Never:
        raise OSError("invented I/O")

    monkeypatch.setattr(
        key_log.os, "unlink", _raising(RuntimeError("invented cleanup"))
    )
    with monkeypatch.context() as patch:
        patch.setattr(key_log, "_text", fail_open)
        with pytest.raises(BaseException) as caught:
            if route == "write":
                logs[0]._write_run()
            else:
                next(logs[0].lines() if route == "lines" else walk(*logs))
    assert isinstance(caught.value, KeyLogFailure) and _is_bare(caught.value)
    monkeypatch.setattr(key_log.os, "unlink", REMOVE)
    for log in logs:
        log.close()
    assert list(tmp_path.iterdir()) == []


def _fill_logs(logs: key_log.KeyLogs[str], folder: Path) -> list[str]:
    for name in ("a", "b", "c"):
        for row in range(40):
            logs[name].add((name,), row)
    return [_files(logs[name], folder) for name in ("a", "b", "c")]


@pytest.mark.parametrize("broken", [0, 1, 2])
def test_t4_set_close_tries_every_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: int
) -> None:
    assert hasattr(key_log, "KeyLogs")
    logs = key_log.KeyLogs(("a", "b", "c"), _held(tmp_path), SMALL)
    homes = _fill_logs(logs, tmp_path)
    problem = KeyboardInterrupt("invented removal")
    told = []

    def fail_once(home: str) -> None:
        if home == homes[broken] and not told:
            told.append(home)
            raise problem

    removal = _Removal(fail_once)
    monkeypatch.setattr(key_log.os, "unlink", removal)
    with pytest.raises(KeyboardInterrupt) as caught:
        logs.close()
    assert caught.value is problem
    assert removal.asked == homes
    left = _stand(homes[broken], tmp_path)
    assert len(left) > 1 and sorted(tmp_path.iterdir()) == left
    removal.asked.clear()
    logs.close()
    assert list(tmp_path.iterdir()) == []
    logs.close()
    assert removal.asked == [homes[broken]]


def test_t4_set_close_raises_first_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert hasattr(key_log, "KeyLogs")
    logs = key_log.KeyLogs(("a", "b", "c"), _held(tmp_path), SMALL)
    homes = _fill_logs(logs, tmp_path)
    problems = {home: RuntimeError(f"failure {i}") for i, home in enumerate(homes)}

    def refuse(home: str) -> Never:
        raise problems[home]

    removal = _Removal(refuse)
    monkeypatch.setattr(key_log.os, "unlink", removal)
    with pytest.raises(RuntimeError) as caught:
        logs.close()
    assert caught.value is problems[homes[0]]
    assert removal.asked == homes
    monkeypatch.setattr(key_log.os, "unlink", REMOVE)
    logs.close()
    assert list(tmp_path.iterdir()) == []


def test_t5_renew_is_one_protected_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert hasattr(key_log, "KeyLogs")
    logs = key_log.KeyLogs(("a", "b", "c"), _held(tmp_path), SMALL)
    homes = _fill_logs(logs, tmp_path)
    old = logs["a"]
    other = logs["c"]
    logs.renew("a", "b")
    assert logs["a"] is not old and logs["a"].width is None
    assert list(logs["a"].lines()) == []
    assert not _stand(homes[0], tmp_path) and not _stand(homes[1], tmp_path)
    assert logs["c"] is other and _files(other, tmp_path) == homes[2]
    assert list(walk(other)) == [(("c",), row, ()) for row in range(40)]
    assert list(tmp_path.iterdir()) == []
    logs.close()
    with pytest.raises(KeyError) as caught:
        logs["missing"]
    assert caught.value.args == ("missing",)


@pytest.mark.parametrize("during", ["close", "make", "unknown"])
@pytest.mark.parametrize("interrupted", [False, True])
def test_t5_failed_renew_closes_the_set(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    during: str,
    interrupted: bool,
) -> None:
    assert hasattr(key_log, "KeyLogs")
    logs = key_log.KeyLogs(("a", "b", "c"), _held(tmp_path), SMALL)
    homes = _fill_logs(logs, tmp_path)
    primary = KeyboardInterrupt("renew") if interrupted else RuntimeError("renew")
    original = key_log.KeyLog
    calls = 0

    def fail_make(folder: int | None = None, run_bytes: int = 20_000_000) -> KeyLog:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise primary
        log = original(folder, run_bytes)
        for row in range(40):
            log.add(("new",), row)
        _files(log, tmp_path)
        return log

    with monkeypatch.context() as patch:
        if during == "close":
            patch.setattr(key_log.os, "unlink", _raising(primary, 1))
        elif during == "make":
            patch.setattr(key_log, "KeyLog", fail_make)
        with pytest.raises(BaseException) as caught:
            logs.renew("a", "missing" if during == "unknown" else "b")
    if during == "unknown":
        assert isinstance(caught.value, KeyError)
        assert caught.value.args == ("missing",)
    else:
        assert caught.value is primary
    assert not any(_stand(home, tmp_path) for home in homes)
    logs.close()
    assert list(tmp_path.iterdir()) == []


def _logs_in(folder: Path) -> int:
    """How many logs have files in the folder."""
    return len({path.name.split("-")[0] for path in folder.iterdir()})


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("during", ["make", "names"])
def test_t5_constructor_failure_closes_partial_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupted: bool, during: str
) -> None:
    assert hasattr(key_log, "KeyLogs")
    original = key_log.KeyLog
    primary = KeyboardInterrupt("make") if interrupted else RuntimeError("make")
    calls = 0

    def fail_make(folder: int | None = None, run_bytes: int = 20_000_000) -> KeyLog:
        nonlocal calls
        calls += 1
        if calls == 3:
            assert _logs_in(tmp_path) == 2
            raise primary
        log = original(folder, run_bytes)
        for row in range(40):
            log.add(("new",), row)
        _files(log, tmp_path)
        return log

    def names() -> Iterator[str]:
        yield "a"
        yield "b"
        assert _logs_in(tmp_path) == 2
        raise primary

    monkeypatch.setattr(key_log, "KeyLog", fail_make)
    with pytest.raises(BaseException) as caught:
        key_log.KeyLogs(
            names() if during == "names" else ("a", "b", "c"), _held(tmp_path), SMALL
        )
    assert caught.value is primary
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("mode", ["closed_on_error", "closed_at_end", "context"])
@pytest.mark.parametrize("body", ["good", "error", "interrupt"])
@pytest.mark.parametrize("cleanup", ["good", "error", "interrupt"])
def test_t6_contexts_keep_first_error_and_close_as_promised(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    body: str,
    cleanup: str,
) -> None:
    assert hasattr(key_log, "KeyLogs")
    logs = key_log.KeyLogs(("a", "b", "c"), _held(tmp_path), SMALL)
    homes = _fill_logs(logs, tmp_path)
    work = KeyboardInterrupt("work") if body == "interrupt" else RuntimeError("work")
    removal = (
        KeyboardInterrupt("remove")
        if cleanup == "interrupt"
        else RuntimeError("remove")
    )
    unlink = _raising(removal, 0 if cleanup == "good" else 1)
    monkeypatch.setattr(key_log.os, "unlink", unlink)
    context = logs if mode == "context" else getattr(logs, mode)()
    caught = None
    try:
        with context:
            assert all(_stand(home, tmp_path) for home in homes)
            if body != "good":
                raise work
    except BaseException as problem:
        caught = problem
    closes = mode != "closed_on_error" or body != "good"
    expected = (
        work if body != "good" else removal if closes and cleanup != "good" else None
    )
    assert caught is expected
    assert unlink.asked == (homes if closes else [])
    assert [bool(_stand(home, tmp_path)) for home in homes] == (
        [cleanup != "good", False, False] if closes else [True, True, True]
    )
    monkeypatch.setattr(key_log.os, "unlink", REMOVE)
    logs.close()
    assert list(tmp_path.iterdir()) == []


def test_t6_hashable_names_share_configuration(tmp_path: Path) -> None:
    assert hasattr(key_log, "KeyLogs")
    names = [("table", "purpose"), ("other", "purpose")]
    logs = key_log.KeyLogs(names, _held(tmp_path), 100)
    assert logs[names[0]] is not logs[names[1]]
    for index, name in enumerate(names, start=1):
        logs[name].add(("long" * 100,), 0)
        assert _logs_in(tmp_path) == index
        assert len(_stand(logs[name]._name, tmp_path)) == 1
        assert logs[name].held <= 100
    logs.close()
    assert list(tmp_path.iterdir()) == []


def test_t6_empty_and_duplicate_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert hasattr(key_log, "KeyLogs")
    original = key_log.KeyLog
    calls = 0

    def make(folder: int | None = None, run_bytes: int = 20_000_000) -> KeyLog:
        nonlocal calls
        calls += 1
        log = original(folder, run_bytes)
        for row in range(40):
            log.add(("new",), row)
        return log

    monkeypatch.setattr(key_log, "KeyLog", make)
    with key_log.KeyLogs[str]((), _held(tmp_path), SMALL) as empty:
        empty.renew()
    assert calls == 0
    with key_log.KeyLogs(("a", "a"), _held(tmp_path), SMALL) as logs:
        _files(logs["a"], tmp_path)
        logs.renew()
    assert calls == 1
    assert list(tmp_path.iterdir()) == []


def _raised_in(logs: key_log.KeyLogs[str], route: str, problem: BaseException) -> None:
    with pytest.raises(type(problem)) as caught:
        if route == "with":
            with logs:
                raise problem
        elif route == "on_error":
            with logs.closed_on_error():
                raise problem
        elif route == "at_end":
            with logs.closed_at_end():
                raise problem
        else:
            with logs, logs.closed_on_error():
                raise problem
    assert caught.value is problem


@pytest.mark.parametrize("route", ["with", "on_error", "at_end", "both"])
@pytest.mark.parametrize("work", [RuntimeError, KeyboardInterrupt, KeyLogFailure])
def test_t8_a_folder_that_stayed_is_told_once_on_the_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    work: type[BaseException],
) -> None:
    """The error in flight carries one constant sentence, and only if files stayed."""

    for stays in (True, False):
        logs = key_log.KeyLogs(["a", "b"], _held(tmp_path), 200)
        for number in range(40):
            logs["b"].add((f"k{number}",), number)
        home = _files(logs["b"], tmp_path)
        assert logs.files_held and logs["b"].files_held
        assert not logs["a"].files_held
        refuse = _raising(OSError("invented cleanup"))
        monkeypatch.setattr(key_log.os, "unlink", refuse if stays else REMOVE)
        problem = work("invented work")
        _raised_in(logs, route, problem)
        assert bool(_stand(home, tmp_path)) is stays and logs.files_held is stays
        assert getattr(problem, "__notes__", []) == [key_log.HELD_NOTE] * stays
        monkeypatch.setattr(key_log.os, "unlink", REMOVE)
        logs.close()
        assert not logs.files_held and list(tmp_path.iterdir()) == []
    assert str(tmp_path) not in key_log.HELD_NOTE


class _NoteFault(BaseException):
    """Not an `Exception`, and one that a test run reports instead of ending at it."""


class _Unnotable(RuntimeError):
    """An error that takes no note."""

    def add_note(self, _note: str) -> Never:
        raise _NoteFault("invented note")


@pytest.mark.parametrize("route", ["with", "on_error", "at_end", "both"])
@pytest.mark.parametrize("fault", ["notes that cannot be walked", "add_note raises"])
def test_t8_an_error_that_takes_no_note_still_comes_out_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, route: str, fault: str
) -> None:
    """The note is a help only: `_raised_in` holds that the same object comes out."""

    problem: BaseException = _Unnotable("invented work")
    if fault == "notes that cannot be walked":
        problem = RuntimeError("invented work")
        vars(problem)["__notes__"] = None
    logs = key_log.KeyLogs(["a"], _held(tmp_path), 200)
    for number in range(40):
        logs["a"].add((f"k{number}",), number)
    monkeypatch.setattr(key_log.os, "unlink", _raising(OSError("invented cleanup")))
    _raised_in(logs, route, problem)
    assert logs.files_held
    monkeypatch.setattr(key_log.os, "unlink", REMOVE)
    logs.close()
    assert not logs.files_held and list(tmp_path.iterdir()) == []


OPERATIONS = st.lists(
    st.tuples(
        st.sampled_from(["add", "renew", "close"]), st.sampled_from(["a", "b", "c"])
    ),
    min_size=1,
    max_size=24,
)


@settings(max_examples=100, deadline=None)
@given(
    operations=OPERATIONS,
    failure_call=st.integers(1, 40),
    failure_site=st.sampled_from(["remove", "make"]),
)
@example(operations=[("close", "a")], failure_call=1, failure_site="remove")
@example(
    operations=[("close", "a"), ("add", "a"), ("add", "a"), ("add", "a")],
    failure_call=1,
    failure_site="remove",
)
@example(
    operations=[("renew", "a"), ("add", "b"), ("close", "c")],
    failure_call=1,
    failure_site="make",
)
def test_t7_generated_operations_match_plain_model(
    operations: list[tuple[str, str]], failure_call: int, failure_site: str
) -> None:
    assert hasattr(key_log, "KeyLogs")
    with (
        tempfile.TemporaryDirectory() as directory,
        pytest.MonkeyPatch.context() as patch,
    ):
        folder = Path(directory)
        logs = key_log.KeyLogs(("a", "b", "c"), _held(folder), 100)
        model: dict[str, list[tuple[str, int]]] = {name: [] for name in ("a", "b", "c")}
        for name in model:
            for row in range(4):
                logs[name].add((name,), row)
                model[name].append((name, row))
            _files(logs[name], folder)
            original = key_log.KeyLog
        calls = 0
        primary = RuntimeError("generated removal")
        observed = 0

        def fail_once(home: str) -> None:
            nonlocal calls
            assert _stand(home, folder)  # a planted failure never precedes real files
            if failure_site == "remove":
                calls += 1
                if calls == failure_call:
                    raise primary

        def make(folder: int | None = None, run_bytes: int = 20_000_000) -> KeyLog:
            nonlocal calls
            if failure_site == "make":
                calls += 1
                if calls == failure_call:
                    raise primary
            return original(folder, run_bytes)

        patch.setattr(key_log.os, "unlink", _Removal(fail_once))
        patch.setattr(key_log, "KeyLog", make)
        for row, (operation, name) in enumerate(operations, start=4):
            try:
                if operation == "add":
                    logs[name].add((name,), row)
                    model[name].append((name, row))
                elif operation == "renew":
                    logs.renew(name)
                    model[name] = []
                else:
                    logs.close()
                    model = {key: [] for key in model}
            except RuntimeError as caught:
                assert caught is primary
                observed += 1
                model = {key: [] for key in model}
            for key, expected in model.items():
                log = logs[key]
                stored = list(log._waiting)
                for run in log._runs:
                    text = (folder / run).read_text(encoding="utf-8")
                    stored.extend(text.splitlines(keepends=True))
                assert sorted(stored) == sorted(
                    f"{value}\t{index:015d}\n" for value, index in expected
                )
        try:
            logs.close()
        except RuntimeError as caught:
            assert caught is primary
            observed += 1
        logs.close()
        assert observed == int(calls >= failure_call)
        assert list(folder.iterdir()) == []


# ---- the two refusals of a programming fault ----


def test_a_key_of_another_number_of_fields_is_refused_at_once() -> None:
    log = KeyLog()
    log.add(("a", "b"), 0)
    with pytest.raises(
        ValueError, match=r"^every key of one log has the same number of fields$"
    ):
        log.add(("a",), 1)


@pytest.mark.parametrize("row", [-1, 10**15])
def test_a_row_number_outside_fifteen_digits_is_refused(row: int) -> None:
    with pytest.raises(ValueError, match=r"^a row number has at most fifteen digits$"):
        KeyLog().add(("a",), row)


def test_the_largest_row_number_is_taken() -> None:
    log = KeyLog()
    log.add(("a",), 10**15 - 1)
    log.add(("a",), 0)
    assert list(repeated(log)) == [10**15 - 1]


# ---- T9: the grain ----


def _old_grain(tally: Tally, name: str, rows: tuple[dict[str, str], ...]) -> None:
    fields = feed.GRAIN_KEYS.get(name)
    if fields is None:
        return
    rule_id = "DAT-61" if name in feed.MOBILITY_GRAIN_TABLES else "DAT-20"
    seen: set[tuple[str, ...]] = set()
    for index, row in enumerate(rows):
        key = tuple(row.get(field, "") for field in fields)
        if key in seen:
            tally.hit(rule_id, "DUPLICATE_GRAIN", name, index)
        seen.add(key)


def _grain_said(grain: object, name: str, rows: tuple[dict[str, str], ...]) -> object:
    tally = Tally()
    grain(tally, name, rows)  # type: ignore[operator]
    return tally.entries(), tally.quarantine


def test_a_tab_in_a_key_is_not_the_same_text_in_two_fields() -> None:
    rows = (
        {"legal_entity_id": "a\tb", "as_of_date": "c"},
        {"legal_entity_id": "a", "as_of_date": "b\tc"},
    )
    assert _grain_said(feed._grain, "legal_entity", rows) == ([], set())


GRAIN_ROWS = st.lists(
    st.fixed_dictionaries(
        {},
        optional={
            "legal_entity_id": st.sampled_from(TEXTS),
            "establishment_id": st.sampled_from(TEXTS[:4]),
            "as_of_date": st.sampled_from(TEXTS),
        },
    ),
    max_size=12,
).map(tuple)


@settings(max_examples=600, deadline=None)
@given(
    name=st.sampled_from(["legal_entity", "establishment", "no such table"]),
    rows=GRAIN_ROWS,
)
def test_the_grain_answers_as_before(
    name: str, rows: tuple[dict[str, str], ...]
) -> None:
    assert _grain_said(feed._grain, name, rows) == _grain_said(_old_grain, name, rows)
