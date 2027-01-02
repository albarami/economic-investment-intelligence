"""Faults of the join in parts: the disk, the parts, the publishing, the parent."""

from __future__ import annotations

import csv
import errno
import hashlib
import json
import os
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import pytest
from builders import person
from linkage_fixtures import (
    CELL_A,
    E_A,
    INVENTED_LINK_KEY,
    P_LEAVER,
    P_STAYER,
    P_TWO,
    REG_A,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    residence,
    salary_file,
    salary_record,
    spell,
)
from test_link_in_parts import BASELINE, _link, _plain, _set_hash, _sums, _two_month

from eii_custodian.conformance.identifiers import normalise
from eii_custodian.linkage import LinkageRefusal, link, publish
from eii_custodian.linkage import parts as parts_module
from eii_custodian.linkage.guard import canonical_form, seen_forms
from eii_custodian.linkage.rows_on_disk import CLOSED_CELL, RowStore, _cells
from eii_custodian.release import work_folder as work

P_LATE = person(99)


def _word(call: Callable[[], object]) -> str:
    """The closed word of a refusal, or the name of whatever else came out."""
    try:
        call()
    except LinkageRefusal as error:
        assert error.__cause__ is None and error.__context__ is None
        return error.reason
    except BaseException as error:
        return type(error).__name__
    return "no refusal"


def _left(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir()) if folder.exists() else []


def _rewrite(bundle: Path, table: str, change: Callable[[list], None]) -> None:
    path = bundle / f"{table}.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header, rows = tuple(reader.fieldnames or ()), list(reader)
    change(rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    _set_hash(bundle, path.name)


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    """Every block at the moment it goes to the disk, with whole lines in it."""
    blocks: list[bytes] = []
    real = work._write_all

    def watched(descriptor: int, data: bytes) -> None:
        blocks.append(bytes(data))
        real(descriptor, data)

    monkeypatch.setattr(work, "_write_all", watched)
    return blocks


def _on_disk(blocks: list[bytes]) -> list[str]:
    return [
        cell
        for block in blocks
        for line in block.splitlines()
        for cell in json.loads(line)
    ]


def _wide(text: str) -> str:
    return "".join(chr(ord(c) + 0xFEE0) if 33 <= ord(c) <= 126 else c for c in text)


FORMS: dict[str, Callable[[str], str]] = {
    "raw": str,
    "upper": str.upper,
    "wide": _wide,
    "dash": lambda text: text.replace("-", "\u2011"),
    "hash": lambda text: hashlib.sha256(normalise(text).encode()).hexdigest(),
    "body": lambda text: f"x{normalise(text).split('-')[2]}x",
}


def _bringing(folder: Path, place: str) -> tuple[dict[str, Path], tuple]:
    """P_LATE is named for the first time by a later row, table or month."""
    spells = [spell("2026-01", P_STAYER, E_A), spell("2026-02", P_LEAVER, E_A)]
    homes = [
        residence("2026-01", P_STAYER, CELL_A),
        residence("2026-02", P_LEAVER, CELL_A),
    ]
    if place == "row":
        spells.insert(1, spell("2026-01", P_LATE, E_A))
    elif place == "month":
        spells.append(spell("2026-02", P_LATE, E_A))
    else:
        homes.append(residence("2026-01", P_LATE, CELL_A))
    return one_establishment_world(
        folder,
        months=("2026-01", "2026-02"),
        spells=spells,
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_A, "2026-02", "3000.00", "1"),
        ],
        records=[salary_record(1, "1", P_STAYER), salary_record(2, "1", P_LEAVER)],
        homes=homes,
    )


@pytest.mark.parametrize("form", tuple(FORMS))
@pytest.mark.parametrize("place", ["row", "table", "month"])
@pytest.mark.parametrize("column", ["occupation_code", "housing_class"])
def test_a_later_identifier_never_reaches_the_disk(
    tmp_path: Path, written: list[bytes], column: str, place: str, form: str
) -> None:
    """Looked at in every single write, before and after the assembly."""
    planted = FORMS[form](P_LATE)
    bundles, structure = _bringing(tmp_path / "in", place)
    if column == "housing_class":
        bundle, table = bundles["residence.v1"], "residence"
    else:
        bundle, table = bundles["employment.v1"], "employment_spell"
    _rewrite(bundle, table, lambda rows: rows[0].__setitem__(column, planted))
    word = _word(lambda: _link(bundles, structure, tmp_path / "out", 1))
    raw = column == "housing_class" and form != "hash"
    assert word == ("RAW_IDENTIFIER" if raw else "SCHEMA_REJECTED")
    cells = _on_disk(written)
    assert CLOSED_CELL in cells, "nothing was held: the case does not reach the door"
    sign = canonical_form(planted)
    assert not [cell for cell in cells if sign in canonical_form(cell)]
    assert _left(tmp_path / "out") == [] and _left(tmp_path / "out-work") == []


@pytest.mark.parametrize("form", ["raw", "upper", "wide", "hash"])
def test_a_registration_number_never_reaches_the_disk(
    tmp_path: Path, written: list[bytes], form: str
) -> None:
    bundles, structure = _plain(tmp_path / "in")
    planted = FORMS[form](REG_A)
    _rewrite(
        bundles["residence.v1"],
        "residence",
        lambda rows: rows[0].__setitem__("housing_class", planted),
    )
    word = _word(lambda: _link(bundles, structure, tmp_path / "out", 1))
    assert word == ("SCHEMA_REJECTED" if form == "hash" else "RAW_IDENTIFIER")
    cells = [canonical_form(cell) for cell in _on_disk(written)]
    assert canonical_form(CLOSED_CELL) in cells
    assert canonical_form(planted) not in cells


def test_an_assembled_row_passes_the_same_door(tmp_path: Path) -> None:
    """The store masks a row of the joined tables as it masks an input row."""
    seen = seen_forms(frozenset({P_LATE}), frozenset({REG_A}))
    parent = link_work(tmp_path / "out")
    store = RowStore(parent, seen=seen)
    row = {"person_token": "a" * 64, "occupation_code": P_LATE, "net_salary": REG_A}
    store.append("linked_job_month", "2026-01", 0, row)
    store.flush()
    (path,) = store.folder.iterdir()
    lines = [json.loads(line) for line in path.read_bytes().splitlines()]
    assert lines == [list(row), ["a" * 64, CLOSED_CELL, CLOSED_CELL]]
    assert list(store.rows("linked_job_month", "2026-01", 0)) == [row]
    assert store.remove()


def test_a_token_of_an_input_is_compared_before_it_is_written(tmp_path: Path) -> None:
    """A raw identifier in a token column stays in memory like any other."""
    store = RowStore(
        link_work(tmp_path / "out"), seen=seen_forms(frozenset({P_LATE}), frozenset())
    )
    store.append("residence", "2026-01", None, {"person_id": P_LATE})
    store.flush()
    (path,) = store.folder.iterdir()
    assert path.read_bytes().splitlines()[1] == json.dumps([CLOSED_CELL]).encode()
    assert store.remove()


def test_no_raw_identifier_of_a_sound_run_is_written(
    tmp_path: Path, written: list[bytes]
) -> None:
    bundles, structure = _two_month(tmp_path / "in")
    word = _word(lambda: _link(bundles, structure, tmp_path / "out", 1))
    cells = [canonical_form(cell) for cell in _on_disk(written)]
    assert cells and not [cell for cell in cells if "syn-" in cell]
    assert word == "no refusal"
    assert canonical_form(CLOSED_CELL) not in cells, "a sound run holds nothing back"


def test_the_closed_sign_itself_comes_back(tmp_path: Path) -> None:
    store = RowStore(link_work(tmp_path / "out"))
    rows = [{"a": CLOSED_CELL, "b": "1"}, {"a": "2", "b": CLOSED_CELL}]
    for row in rows:
        store.append("roundtrip", "2026-01", 0, row)
    store.flush()
    assert list(store.rows("roundtrip", "2026-01", 0)) == rows
    assert sum(len(held) for held in store._held.values()) == 2
    assert store.remove()


def test_a_dropped_row_with_forbidden_text_refuses_nothing(
    tmp_path: Path, written: list[bytes]
) -> None:
    """The home of a person without a job leaves the join before any guard."""

    def world(folder: Path) -> tuple[dict[str, Path], tuple]:
        return one_establishment_world(
            folder,
            homes=[
                residence("2026-01", P_STAYER, CELL_A),
                residence("2026-01", P_TWO, CELL_A),
            ],
        )

    bundles, structure = world(tmp_path / "in")
    _rewrite(
        bundles["residence.v1"],
        "residence",
        lambda rows: rows[1].__setitem__("housing_class", P_LATE),
    )
    assert _word(lambda: _link(bundles, structure, tmp_path / "out", 1)) == "no refusal"
    _link(*world(tmp_path / "sound"), tmp_path / "other", 1)
    assert _sums(tmp_path / "out") == _sums(tmp_path / "other")
    assert P_LATE not in _on_disk(written)


def test_a_pay_equal_to_a_registration_gives_the_same_bytes(
    tmp_path: Path, written: list[bytes]
) -> None:
    bundles, structure = _plain(tmp_path / "in")
    _rewrite(
        bundles["business_register.v1"],
        "establishment",
        lambda rows: [
            row.__setitem__("registration_number", "3000.00") for row in rows[:1]
        ],
    )
    _link(bundles, structure, tmp_path / "out", 1)
    assert _sums(tmp_path / "out") == BASELINE["plain"]
    assert CLOSED_CELL in _on_disk(written)


def test_a_held_guard_fault_writes_no_linked_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guard stands between the assembly and the disk, in every later part too."""
    real, kept, guarded, refused = RowStore.append, [], [], []

    def append(store: RowStore, table: str, *given: object) -> None:
        kept.append(table)
        real(store, table, *given)

    def refuses(table: str, rows: tuple, *_given: object) -> None:
        guarded.append(table)
        if rows and not refused:  # the first part with a row in it
            refused.append(len(guarded))
            raise LinkageRefusal("RAW_IDENTIFIER")

    monkeypatch.setattr(RowStore, "append", append)
    monkeypatch.setattr(parts_module, "guard_rows", refuses)
    bundles, structure = _two_month(tmp_path / "in")
    word = _word(lambda: _link(bundles, structure, tmp_path / "out", 1))
    assert word == "RAW_IDENTIFIER"
    assert len(guarded) > refused[0], "the later parts were not guarded"
    assert not [table for table in kept if table.startswith("linked_")]


def _hurt(path: Path, damage: str) -> None:
    raw = path.read_bytes()
    lines = raw.splitlines(keepends=True)
    assert len(lines) > 1
    if damage == "gone":
        path.unlink()
    elif damage == "cut":
        path.write_bytes(b"".join(lines[:-1]))
    elif damage == "changed":
        at = raw.rindex(b'"', 0, -3) - 1
        other = b"1" if raw[at : at + 1] != b"1" else b"2"
        path.write_bytes(raw[:at] + other + raw[at + 1 :])
        assert path.stat().st_size == len(raw) and path.read_bytes() != raw
    else:
        path.unlink()
        path.write_bytes(raw)


@pytest.mark.parametrize("damage", ["gone", "cut", "changed", "replaced"])
@pytest.mark.parametrize("when", ["assembly", "guarded", "staging"])
def test_a_hurt_part_ends_the_join_at_every_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str, damage: str
) -> None:
    stores: list[RowStore] = []
    hurt: list[str] = []

    def strike(table: str) -> None:
        path = next(
            p for p in stores[0].folder.iterdir() if p.name.startswith(f"{table}.")
        )
        _hurt(path, damage)
        hurt.append(path.name)

    split, writes, write = (
        parts_module._split_ranges,
        parts_module.write_outputs,
        publish._write_csv,
    )

    def after_split(store: RowStore, *given: object) -> object:
        found = split(store, *given)
        stores.append(store)
        if when == "assembly":
            strike("salary_record")
        return found

    def before_writing(*given: object, **named: object) -> None:
        if when == "guarded":
            strike("linked_job_month")
        writes(*given, **named)

    def after_first_table(made: object, *given: object) -> None:
        write(made, *given)
        if when == "staging" and not hurt:
            strike("linked_resident_month")

    monkeypatch.setattr(parts_module, "_split_ranges", after_split)
    monkeypatch.setattr(parts_module, "write_outputs", before_writing)
    monkeypatch.setattr(publish, "_write_csv", after_first_table)
    bundles, structure = _two_month(tmp_path / "in")
    word = _word(lambda: _link(bundles, structure, tmp_path / "out", 1))
    assert hurt, "no part was hurt"
    assert word == "IO_FAILURE"
    assert _left(tmp_path / "out") == []


@pytest.mark.parametrize(
    ("line", "text"),
    [
        (0, b'[["a"],"b"]'),
        (0, b"null"),
        (0, b'["b","b"]'),
        (0, b'{"a":"b"}'),
        (1, b"null"),
        (1, b"[1,2]"),
        (1, b'["1"]'),
        (1, b"[["),
    ],
)
def test_a_line_of_another_shape_is_the_closed_word_at_once(
    tmp_path: Path, line: int, text: bytes
) -> None:
    """Same size, same file: the shape is refused before a row is handed out."""
    store = RowStore(link_work(tmp_path / "out"))
    store.append("roundtrip", "2026-01", 0, {"a": "1" * 9, "b": "2" * 9})
    store.append("roundtrip", "2026-01", 0, {"a": "3" * 9, "b": "4" * 9})
    store.flush()
    (path,) = store.folder.iterdir()
    lines = path.read_bytes().split(b"\n")
    spare = len(lines[line]) - len(text)
    lines[line] = text.ljust(len(lines[line]))
    if spare < 0:  # the header is short; the last line gives the signs back
        lines[2] = lines[2][:spare]
    with path.open("r+b") as handle:
        handle.write(b"\n".join(lines))
    with closing(store.rows("roundtrip", "2026-01", 0)) as rows:
        assert _word(lambda: next(rows)) == "IO_FAILURE"
    store.remove()
    assert _left(tmp_path / "out-work") == []


def test_a_line_nested_without_end_is_no_row() -> None:
    try:
        _cells(b"[" * 200_000)
    except ValueError:
        return
    except RecursionError:
        raise AssertionError("the error of the decoder came out as it is") from None
    raise AssertionError("a broken line was read")


@pytest.mark.parametrize("error", [OSError, work.WorkFolderRefusal])
def test_a_writer_that_cannot_be_closed_is_the_closed_word(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    real = work.PartWriter.__exit__
    store = RowStore(link_work(tmp_path / "out"))
    store.append("roundtrip", "2026-01", 0, {"a": "1"})

    def close(writer: object, *given: object) -> None:
        real(writer, *given)
        raise error("WORK_IO")

    with monkeypatch.context() as patched:
        patched.setattr(work.PartWriter, "__exit__", close)
        assert _word(store.flush) == "IO_FAILURE"
    store.remove()


def test_a_reader_that_stops_leaves_no_handle(tmp_path: Path) -> None:
    store = RowStore(link_work(tmp_path / "out"))
    for number in range(3):
        store.append("roundtrip", "2026-01", 0, {"a": str(number)})
    store.flush()
    before = len(os.listdir("/proc/self/fd"))
    rows = store.rows("roundtrip", "2026-01", 0)
    assert next(rows) == {"a": "0"}
    assert len(os.listdir("/proc/self/fd")) == before + 1
    rows.close()
    assert len(os.listdir("/proc/self/fd")) == before
    store.remove()


def test_a_feed_that_changes_between_the_readings_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundles, structure = _plain(tmp_path / "in")
    path = bundles["employment.v1"] / "employment_spell.csv"
    real = parts_module._first_walk

    def walk(*given: object) -> object:
        found = real(*given)
        raw = path.read_bytes()
        path.write_bytes(raw.replace(b"1111", b"2222", 1))
        assert path.read_bytes() != raw
        return found

    monkeypatch.setattr(parts_module, "_first_walk", walk)
    word = _word(lambda: _link(bundles, structure, tmp_path / "out", 1))
    assert word == "HASH_MISMATCH"


@pytest.mark.parametrize("table", ["establishment_activity", "salary_record"])
def test_a_second_reading_with_another_count_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    bundles, structure = _plain(tmp_path / "in")
    real, asked = parts_module.iter_rows, []

    def fewer(path: Path) -> Iterator[dict[str, str]]:
        rows = list(real(path))
        if path.stem == table:
            asked.append(path)
            rows = rows[: -1 if len(asked) > 1 else None]
        return iter(rows)

    monkeypatch.setattr(parts_module, "iter_rows", fewer)
    word = _word(lambda: _link(bundles, structure, tmp_path / "out", 1))
    assert len(asked) == 2 and word == "IO_FAILURE"


class _Os:
    """The system calls of the publisher, with one that fails where it is told."""

    def __init__(self, **calls: Callable[..., object]) -> None:
        self.__dict__.update(calls)

    def __getattr__(self, name: str) -> object:
        return getattr(os, name)


def _publish(output: Path) -> None:
    """The publisher alone, with two small tables."""
    from eii_custodian.linkage.link_report import LinkageReport

    report = LinkageReport(
        linked_job_months=1,
        linked_resident_months=1,
        unlinked=(),
        merged_spells=0,
        combined_biweekly=0,
        deduplicated_rows=0,
        rejected_identifiers=0,
    )
    publish.write_outputs(output, ("a",), [{"a": "1"}], ("b",), [{"b": "2"}], report)


def _fails_at(call: Callable[..., object], *at: int) -> Callable[..., object]:
    """The call is made, and then told as failed, at the given numbers."""
    made: list[object] = []

    def failing(*given: object, **named: object) -> object:
        made.append(given)
        found = call(*given, **named)
        if len(made) in at:
            raise OSError(errno.EIO, "invented failure", "invented-name")
        return found

    return failing


@pytest.mark.parametrize("number", [1, 2, 3])
def test_a_handle_that_cannot_be_closed_takes_the_set_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    output = tmp_path / "out"
    monkeypatch.setattr(publish, "os", _Os(close=_fails_at(os.close, number)))
    assert _word(lambda: _publish(output)) == "IO_FAILURE"
    assert _left(output) == []


def test_taking_back_after_a_failed_close_keeps_a_strange_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "out"
    strange = output / "linked_resident_month.csv"

    def close(descriptor: int) -> None:
        os.close(descriptor)
        if not (output / "other").exists() and strange.read_bytes() != b"strange\n":
            (output / "other").write_bytes(b"strange\n")
            (output / "other").replace(strange)
            raise OSError(errno.EIO, "invented failure")

    monkeypatch.setattr(publish, "os", _Os(close=close))
    assert _word(lambda: _publish(output)) == "IO_FAILURE"
    assert _left(output) == [strange.name]
    assert strange.read_bytes() == b"strange\n"


@pytest.mark.parametrize("number", [1, 2, 3])
def test_a_file_made_but_not_known_is_taken_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    """The first look at a new file fails; the second one proves it is ours."""
    output = tmp_path / "out"
    monkeypatch.setattr(publish, "os", _Os(fstat=_fails_at(os.fstat, number)))
    assert _word(lambda: _publish(output)) == "IO_FAILURE"
    assert _left(output) == []


def test_a_file_that_cannot_be_known_is_told_and_not_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "out"
    monkeypatch.setattr(publish, "os", _Os(fstat=_fails_at(os.fstat, 1, 2)))
    assert _word(lambda: _publish(output)) == "IO_FAILURE"
    assert _left(output) == [".linked_job_month.csv.staging"]


def test_a_strange_file_at_the_staging_name_is_never_written_or_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "out"
    real = publish._write_csv
    strange: list[Path] = []

    def write(made: object, *given: object) -> None:
        if not strange:
            (output / "other").write_bytes(b"strange\n")
            (output / "other").replace(made.path)
            strange.append(made.path)
        real(made, *given)

    monkeypatch.setattr(publish, "_write_csv", write)
    assert _word(lambda: _publish(output)) == "IO_FAILURE"
    assert [output / name for name in _left(output)] == strange
    assert strange[0].read_bytes() == b"strange\n"


@pytest.mark.parametrize("name", publish.OUTPUT_NAMES)
def test_a_final_name_that_is_taken_stays_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    output = tmp_path / "out"
    real = publish._publish

    def taken(*given: object) -> None:
        (output / name).write_bytes(b"strange\n")
        real(*given)

    monkeypatch.setattr(publish, "_publish", taken)
    assert _word(lambda: _publish(output)) == "OUTPUT_NOT_EMPTY"
    assert _left(output) == [name]
    assert (output / name).read_bytes() == b"strange\n"


def test_every_removal_is_tried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "out"
    real, tried = Path.unlink, []

    def unlink(path: Path, *given: object, **named: object) -> None:
        tried.append(path.name)
        if len(tried) == 1:
            raise OSError(errno.EACCES, "invented failure", str(path))
        real(path, *given, **named)

    def stops(*_given: object) -> None:
        raise OSError(errno.EIO, "invented failure")

    monkeypatch.setattr(publish, "_publish", stops)
    monkeypatch.setattr(Path, "unlink", unlink)
    assert _word(lambda: _publish(output)) == "IO_FAILURE"
    assert len(tried) == 3
    assert _left(output) == [".linked_job_month.csv.staging"]


def _call(
    bundles: dict[str, Path], structure: tuple, output: Path, parent: Path
) -> str:
    return _word(
        lambda: link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=parent,
        )
    )


def test_bundles_output_and_work_side_by_side(tmp_path: Path) -> None:
    """One folder holds them all, as in a run of the world steps."""
    bundles, structure = _plain(tmp_path)
    parent = tmp_path / "step-work"
    parent.mkdir(mode=0o700)
    assert all(bundle.parent == tmp_path for bundle in bundles.values())
    assert _call(bundles, structure, tmp_path / "out", parent) == "no refusal"
    assert _sums(tmp_path / "out") == BASELINE["plain"]
    assert _left(parent) == []


@pytest.mark.parametrize("contract", sorted(parts_module.FEEDS))
@pytest.mark.parametrize("place", ["equal", "inside", "above", "link"])
def test_a_work_parent_that_meets_a_bundle_is_refused(
    tmp_path: Path, written: list[bytes], place: str, contract: str
) -> None:
    bundles, structure = _plain(tmp_path / "in")
    home = tmp_path / "one"
    home.mkdir(mode=0o700)
    bundles[contract] = bundles[contract].rename(home / "feed")
    parent = {
        "equal": home / "feed",
        "inside": home / "feed" / "deep",
        "above": home,
        "link": tmp_path / "way",
    }[place]
    if place == "inside":
        parent.mkdir(mode=0o700)
    if place == "link":
        parent.symlink_to(home / "feed", target_is_directory=True)
    before = {bundle: _left(bundle) for bundle in bundles.values()}
    assert _call(bundles, structure, tmp_path / "out", parent) == "IO_FAILURE"
    assert written == [] and not (tmp_path / "out").exists()
    assert {bundle: _left(bundle) for bundle in bundles.values()} == before
    assert _left(home) == ["feed"]


def test_a_missing_work_parent_is_refused_and_not_made(
    tmp_path: Path, written: list[bytes]
) -> None:
    bundles, structure = _plain(tmp_path / "in")
    parent = tmp_path / "nowhere"
    assert _call(bundles, structure, tmp_path / "out", parent) == "IO_FAILURE"
    assert written == [] and not parent.exists() and not (tmp_path / "out").exists()


def test_an_interruption_is_not_told_as_a_failure_of_the_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stops(*_given: object) -> object:
        raise KeyboardInterrupt

    def stays(store: RowStore) -> bool:
        remove(store)
        return False

    remove = RowStore.remove
    monkeypatch.setattr(parts_module, "assemble", stops)
    monkeypatch.setattr(RowStore, "remove", stays)
    bundles, structure = _plain(tmp_path / "in")
    with pytest.raises(KeyboardInterrupt):
        _link(bundles, structure, tmp_path / "out", 1)
    assert _left(tmp_path / "out") == []
