"""The key log: whole keys, sorted runs in a folder of the caller, one line held."""

import stat
import tempfile
from collections import Counter
from pathlib import Path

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


def _filled(keys: list[Key], folder: Path | None, run_bytes: int = SMALL) -> KeyLog:
    log = KeyLog(folder, run_bytes)
    for row, key in enumerate(keys):
        log.add(key, row, *key[:1])
    return log


def _run_folder(work: Path) -> Path:
    folders = list(work.iterdir())
    assert len(folders) == 1  # the folder of the runs, and nothing beside it
    return folders[0]


# ---- T5: the bound ----


def test_a_log_holds_no_more_than_its_bound(tmp_path: Path) -> None:
    run_bytes = 4000
    log = KeyLog(tmp_path, run_bytes)
    for row in range(1000):
        log.add((f"key-{row % 7}", "invented"), row)
        assert log.held <= run_bytes
    assert 0 < log.held <= run_bytes
    assert sorted(repeated(log)) == list(range(7, 1000))
    assert list(tmp_path.iterdir()) == []


def test_a_line_longer_than_the_bound_is_written_at_once(tmp_path: Path) -> None:
    log = KeyLog(tmp_path, 100)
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
    log = KeyLog(tmp_path, SMALL)
    for row in (0, 1, 2, 10, 100, 1000):
        log.add(("a",), row, f"rest {row}")
    assert [(row, rest) for _key, row, rest in walk(log)] == [
        (row, (f"rest {row}",)) for row in (0, 1, 2, 10, 100, 1000)
    ]


@settings(max_examples=600, deadline=None)
@given(keys=KEYS, sides=st.lists(st.integers(0, 2), min_size=40, max_size=40))
def test_several_logs_are_walked_like_one(keys: list[Key], sides: list[int]) -> None:
    with tempfile.TemporaryDirectory() as name:
        logs = [KeyLog(Path(name), SMALL) for _ in range(3)]
        for row, key in enumerate(keys):
            logs[sides[row % 40]].add(key, row, key[0])
        assert list(walk(*logs)) == list(walk(_filled(keys, None)))
        assert list(Path(name).iterdir()) == []


def test_several_logs_leave_no_folder_when_the_walk_stops(tmp_path: Path) -> None:
    logs = [_filled([("a",), ("b",)] * 20, tmp_path) for _ in range(2)]
    assert len(list(tmp_path.iterdir())) == 2
    lines = walk(*logs)
    assert next(lines)[0] == ("a",)
    lines.close()
    assert list(tmp_path.iterdir()) == []


def test_logs_with_keys_of_two_widths_are_not_walked_together() -> None:
    logs = [_filled([("a",)], None), _filled([("a", "b")], None)]
    with pytest.raises(ValueError, match="of one width"):
        next(walk(*logs))
    assert list(walk()) == []


def test_two_widths_leave_no_folder(tmp_path: Path) -> None:
    logs = [
        _filled([("a",), ("b",)] * 20, tmp_path),
        _filled([("a", "b"), ("b", "a")] * 20, tmp_path),
    ]
    assert len(list(tmp_path.iterdir())) == 2
    with pytest.raises(ValueError, match="of one width"):
        next(walk(*logs))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("broken", [0, 1, 2])
def test_one_log_that_cannot_be_read_leaves_no_folder_of_any(
    tmp_path: Path, broken: int
) -> None:
    logs = []
    for number in range(3):
        home = tmp_path / str(number)
        home.mkdir()
        logs.append(_filled([("a",), ("b",)] * 20, home))
    run = min(_run_folder(tmp_path / str(broken)).iterdir())
    run.rename(tmp_path / "taken away")
    with pytest.raises(KeyLogFailure) as caught:
        next(walk(*logs))
    assert str(caught.value) == "the key log could not be used"
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert [list((tmp_path / str(n)).iterdir()) for n in range(3)] == [[], [], []]


# ---- T7: the folder ----


def test_the_folder_of_the_runs_is_open_to_its_owner_only(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    folder = _run_folder(tmp_path)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert len(list(folder.iterdir())) > 1
    assert sorted(repeated(log)) == list(range(2, 40))
    assert list(tmp_path.iterdir()) == []


def test_the_folder_is_removed_after_an_exception_inside_the_walk(
    tmp_path: Path,
) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    with pytest.raises(RuntimeError, match="invented"):
        for _line in walk(log):
            assert len(list(tmp_path.iterdir())) == 1
            raise RuntimeError("invented")
    assert list(tmp_path.iterdir()) == []


def test_the_folder_is_removed_when_the_reader_stops_half_way(tmp_path: Path) -> None:
    lines = _filled([("a",), ("b",)] * 20, tmp_path).lines()
    assert next(lines).startswith("a\t")
    assert len(list(tmp_path.iterdir())) == 1
    lines.close()
    assert list(tmp_path.iterdir()) == []


def test_the_folder_is_removed_when_nobody_reads_the_lines(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="invented"), KeyLog(tmp_path, SMALL) as log:
        for row in range(40):
            log.add(("a",), row)
        assert len(list(tmp_path.iterdir())) == 1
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


def test_a_folder_that_cannot_be_made_is_a_bare_failure(tmp_path: Path) -> None:
    log = KeyLog(tmp_path / "absent", SMALL)
    with pytest.raises(KeyLogFailure) as caught:
        for row in range(40):
            log.add(("a",), row)
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)


def test_a_failure_to_write_is_bare_and_leaves_nothing(tmp_path: Path) -> None:
    log = KeyLog(tmp_path, SMALL)
    row = 10
    for earlier in range(row):
        log.add(("a",), earlier)
    assert len(list(tmp_path.iterdir())) == 1  # the first run is written
    folder = _run_folder(tmp_path)
    (written,) = folder.iterdir()
    (folder / f"{int(written.name) + 1:06d}").mkdir()  # the next run cannot be a file
    with pytest.raises(KeyLogFailure) as caught:
        for later in range(row, row + 40):
            log.add(("a",), later)
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_a_failure_to_read_is_bare_and_leaves_nothing(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    first = min(_run_folder(tmp_path).iterdir())
    first.unlink()
    first.mkdir()  # a run that cannot be read
    with pytest.raises(KeyLogFailure) as caught:
        list(log.lines())
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_a_run_that_is_no_text_is_a_bare_failure(tmp_path: Path) -> None:
    log = _filled([("a",), ("b",)] * 20, tmp_path)
    min(_run_folder(tmp_path).iterdir()).write_bytes(b"\xff\xfe\n")
    with pytest.raises(KeyLogFailure) as caught:
        list(log.lines())
    assert _is_bare(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_a_folder_that_cannot_be_removed_is_a_bare_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_folder: Path) -> None:
        raise OSError("an invented path")

    log = _filled([("a",), ("b",)] * 20, tmp_path)
    monkeypatch.setattr(key_log.shutil, "rmtree", refuse)
    with pytest.raises(KeyLogFailure) as caught:
        list(log.lines())
    assert str(caught.value) == MESSAGE
    assert _is_bare(caught.value)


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
