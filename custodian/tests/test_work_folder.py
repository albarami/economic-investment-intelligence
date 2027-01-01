"""S4L3: one private work folder for the steps that put rows on disk."""

from __future__ import annotations

import hashlib
import os
import signal
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.release import work_folder as module
from eii_custodian.release.work_folder import (
    WorkFolder,
    WorkFolderRefusal,
    work_folder,
)

CLOSED = frozenset(
    {
        "WORK_PLACE",
        "WORK_INSIDE_INPUT",
        "WORK_LOST",
        "WORK_PART",
        "WORK_CLEANUP",
        "WORK_IO",
    }
)
PART = "rows"
LINE_A = b"alpha"
LINE_B = b"bravo-bravo"
LINE_HIGH = bytes([0x80, 0xFF, 0x00, 0xC3])
FOREIGN = b"theirs-bytes"
NAME_OK = st.from_regex(r"[a-z0-9][a-z0-9._-]{0,12}", fullmatch=True)
LINE_BYTES = st.binary(min_size=0, max_size=24).filter(
    lambda item: b"\n" not in item and b"\r" not in item
)


def _caught(call: Callable[[], object]) -> BaseException:
    try:
        call()
    except BaseException as error:
        return error
    raise AssertionError("expected a refusal")


def _refusal(call: Callable[[], object], word: str) -> WorkFolderRefusal:
    error = _caught(call)
    assert isinstance(error, WorkFolderRefusal)
    assert error.reason == word
    assert str(error) == word
    assert word in CLOSED
    # A chained error of the system would print the path that it stands for.
    assert error.__cause__ is None
    assert error.__context__ is None
    _no_leak(error)
    return error


def _no_leak(error: BaseException, *forbidden: str) -> None:
    text = f"{error!s}{error!r}{getattr(error, 'reason', '')}"
    notes = getattr(error, "__notes__", ())
    text += "".join(notes)
    for item in forbidden:
        assert item not in text
    assert "/" not in text
    assert "\\" not in text


def _parent(tmp_path: Path) -> Path:
    tmp_path.chmod(0o700)
    place = tmp_path / "place"
    place.mkdir()
    place.chmod(0o700)
    return place


def _listing(folder: Path) -> list[str]:
    return sorted(os.listdir(folder))


def _write(folder: WorkFolder, name: str, lines: list[bytes]) -> None:
    with folder.new_part(name) as writer:
        for line in lines:
            writer.line(line)


def _read(folder: WorkFolder, name: str) -> list[bytes]:
    return list(folder.read_part(name))


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.lstat().st_mode)


def _identity(path: Path) -> tuple[int, int]:
    info = path.lstat()
    return info.st_dev, info.st_ino


def _held_name(parent: Path) -> Path:
    names = [item for item in parent.iterdir() if item.is_dir()]
    assert len(names) == 1
    return names[0]


def _part_path(parent: Path, name: str = PART) -> Path:
    return _held_name(parent) / name


# ---- 1. Parts written and read again ----


@pytest.mark.parametrize(
    "lines",
    (
        [LINE_A],
        [LINE_A, LINE_B, LINE_A + LINE_B],
        [LINE_HIGH, b"", LINE_B],
    ),
)
def test_t1_written_lines_are_read_again(tmp_path: Path, lines: list[bytes]) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, lines)
        assert _read(folder, PART) == lines


def test_t1_an_empty_part_reads_as_no_lines(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [])
        assert _read(folder, PART) == []


def test_t1_several_writers_open_at_once(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        first = folder.new_part("one")
        second = folder.new_part("two")
        with first, second:
            first.line(LINE_A)
            second.line(LINE_B)
            first.line(LINE_HIGH)
        assert _read(folder, "one") == [LINE_A, LINE_HIGH]
        assert _read(folder, "two") == [LINE_B]


def test_t1_two_sizes_of_part(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    short = [LINE_A]
    long = [bytes([0x80 + (index % 32)]) * 40 for index in range(80)]
    with work_folder(parent) as folder:
        _write(folder, "short", short)
        _write(folder, "long", long)
        assert _read(folder, "short") == short
        assert _read(folder, "long") == long


@given(name=NAME_OK, lines=st.lists(LINE_BYTES, max_size=8))
@settings(max_examples=20, deadline=None)
def test_t1_roundtrip_of_invented_lines(
    tmp_path_factory: pytest.TempPathFactory, name: str, lines: list[bytes]
) -> None:
    parent = _parent(tmp_path_factory.mktemp("round"))
    with work_folder(parent) as folder:
        _write(folder, name, lines)
        assert _read(folder, name) == lines


# ---- 2. The place ----


def test_t2_a_missing_parent_refuses_and_makes_nothing(tmp_path: Path) -> None:
    parent = tmp_path / "missing"
    before = _listing(tmp_path)
    _refusal(lambda: work_folder(parent).__enter__(), "WORK_PLACE")
    assert _listing(tmp_path) == before
    assert not parent.exists()


def test_t2_a_parent_that_is_a_link_refuses(tmp_path: Path) -> None:
    real = _parent(tmp_path)
    link = tmp_path / "as-link"
    link.symlink_to(real)
    before = _listing(real)
    _refusal(lambda: work_folder(link).__enter__(), "WORK_PLACE")
    assert _listing(real) == before


def test_t2_a_link_above_the_parent_refuses(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    real.chmod(0o700)
    inner = real / "place"
    inner.mkdir()
    inner.chmod(0o700)
    above = tmp_path / "above"
    above.symlink_to(real)
    before = _listing(inner)
    _refusal(lambda: work_folder(above / "place").__enter__(), "WORK_PLACE")
    assert _listing(inner) == before


def test_t2_a_parent_writable_for_others_refuses(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    parent.chmod(0o770)
    before = _listing(parent)
    _refusal(lambda: work_folder(parent).__enter__(), "WORK_PLACE")
    assert _listing(parent) == before


@pytest.mark.parametrize("how", ("equal", "in", "above"))
def test_t2_apart_from_refuses_before_anything_is_made(
    tmp_path: Path, how: str
) -> None:
    root = _parent(tmp_path)
    if how == "equal":
        parent, other = root, root
    elif how == "in":
        parent = root / "inner"
        parent.mkdir()
        parent.chmod(0o700)
        other = root
    else:
        parent = root
        other = root / "input"
        other.mkdir()
        other.chmod(0o700)
    before_parent = _listing(parent)
    before_root = _listing(root)
    _refusal(
        lambda: work_folder(parent, apart_from=(other,)).__enter__(),
        "WORK_INSIDE_INPUT",
    )
    assert _listing(parent) == before_parent
    assert _listing(root) == before_root


@pytest.mark.parametrize("how", ("equal", "in", "above"))
def test_t2_apart_from_by_a_link_refuses(tmp_path: Path, how: str) -> None:
    root = _parent(tmp_path)
    if how == "equal":
        parent = root
        target = root
    elif how == "in":
        parent = root / "inner"
        parent.mkdir()
        parent.chmod(0o700)
        target = root
    else:
        parent = root
        target = root / "input"
        target.mkdir()
        target.chmod(0o700)
    link = tmp_path / "pointed"
    link.symlink_to(target)
    before = _listing(parent)
    _refusal(
        lambda: work_folder(parent, apart_from=(link,)).__enter__(),
        "WORK_INSIDE_INPUT",
    )
    assert _listing(parent) == before


def test_t2_apart_from_is_asked_after_links_of_the_parent_are_followed(
    tmp_path: Path,
) -> None:
    real = _parent(tmp_path)
    inner = real / "inner"
    inner.mkdir()
    inner.chmod(0o700)
    pointed = tmp_path / "pointed"
    pointed.symlink_to(inner)
    before = _listing(inner)
    _refusal(
        lambda: work_folder(pointed, apart_from=(real,)).__enter__(),
        "WORK_PLACE",
    )
    assert _listing(inner) == before


@pytest.mark.parametrize("how", ("loop", "missing"))
def test_t2_an_input_that_cannot_be_followed_refuses(tmp_path: Path, how: str) -> None:
    parent = _parent(tmp_path)
    given = tmp_path / "given"
    if how == "loop":
        given.symlink_to(given)
    _refusal(lambda: work_folder(parent, apart_from=(given,)).__enter__(), "WORK_IO")
    assert _listing(parent) == []


# ---- 3. A broken part is never read as whole ----


def _ready(tmp_path: Path) -> tuple[Path, Any]:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A, LINE_B, LINE_HIGH])
    return parent, (ctx, folder)


def _close(held: tuple[Any, WorkFolder]) -> None:
    held[0].__exit__(None, None, None)


def test_t3_a_name_that_was_never_written_refuses(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _refusal(lambda: _read(folder, "never"), "WORK_PART")


@pytest.mark.parametrize(
    "how",
    ("removed", "cut-line", "cut-within", "longer", "exchanged", "replaced"),
)
@pytest.mark.parametrize("when", ("before", "during"))
def test_t3_a_changed_part_refuses(tmp_path: Path, how: str, when: str) -> None:
    parent, held = _ready(tmp_path)
    folder = held[1]
    path = _part_path(parent)
    original = path.read_bytes()

    def damage() -> None:
        if how == "removed":
            path.unlink()
        elif how == "cut-line":
            path.write_bytes(LINE_A + b"\n")
        elif how == "cut-within":
            path.write_bytes(original[: len(LINE_A) + 2])
        elif how == "longer":
            path.write_bytes(original + b"x\n")
        elif how == "exchanged":
            path.write_bytes(LINE_B + b"\n" + LINE_A + b"\n" + LINE_HIGH + b"\n")
        else:
            path.unlink()
            path.write_bytes(original)
            path.chmod(0o600)

    try:
        if when == "before":
            damage()
            _refusal(lambda: _read(folder, PART), "WORK_PART")
        else:
            reader = folder.read_part(PART)
            first = next(reader)
            assert first == LINE_A
            damage()
            _refusal(lambda: list(reader), "WORK_PART")
    finally:
        try:
            _close(held)
        except WorkFolderRefusal:
            pass


def test_t3_a_part_whose_writer_raised_cannot_be_read(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        writer = folder.new_part(PART)
        with pytest.raises(RuntimeError, match="invented writer fault"):
            with writer:
                writer.line(LINE_A)
                raise RuntimeError("invented writer fault")
        _refusal(lambda: _read(folder, PART), "WORK_PART")


def test_t3_a_bad_part_name_refuses(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        for name in (".hidden", "HasUpper", "a/b", "", "with space"):
            _refusal(lambda n=name: folder.new_part(n), "WORK_PART")


def test_t3_the_same_part_is_made_once(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        _refusal(lambda: folder.new_part(PART), "WORK_PART")


@pytest.mark.parametrize("before", ([], [LINE_A]))
@pytest.mark.parametrize("bad", (b"a\nb", b"a\rb", "text"))
def test_t3_a_refused_line_ends_the_part_also_when_it_was_caught(
    tmp_path: Path, before: list[bytes], bad: Any
) -> None:
    parent = _parent(tmp_path)

    def body(folder: WorkFolder) -> None:
        with folder.new_part(PART) as writer:
            for line in before:
                writer.line(line)
            _refusal(lambda: writer.line(bad), "WORK_PART")

    with work_folder(parent) as folder:
        _refusal(lambda: body(folder), "WORK_PART")
        _refusal(lambda: _read(folder, PART), "WORK_PART")
    assert _listing(parent) == []


def test_t3_a_failed_writer_leaves_nothing_to_read(tmp_path: Path) -> None:
    """Its first rows are on the disk, whole lines, in the size that was counted."""
    parent = _parent(tmp_path)

    def body(folder: WorkFolder) -> None:
        with folder.new_part(PART) as writer:
            writer.line(b"x" * module.BUFFER)
            raise RuntimeError("invented writer fault")

    with work_folder(parent) as folder:
        assert type(_caught(lambda: body(folder))) is RuntimeError
        assert _part_path(parent).stat().st_size == module.BUFFER + 1
        _refusal(lambda: _read(folder, PART), "WORK_PART")


def test_t3_a_pipe_under_the_name_does_not_hold_the_reading_up(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    path = _part_path(parent)
    path.unlink()
    os.mkfifo(path, 0o600)

    def late(*_args: object) -> None:
        raise AssertionError("the opening waits for a writer")

    previous = signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, 5)
    try:
        _refusal(lambda: _read(folder, PART), "WORK_PART")
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert stat.S_ISFIFO(path.lstat().st_mode)


# ---- 4. Only what is ours is removed ----


def test_t4_a_replaced_folder_stays_and_the_word_is_cleanup(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    held = _held_name(parent)
    moved = tmp_path / "moved-away"
    held.rename(moved)
    held.mkdir()
    (held / "theirs.txt").write_bytes(FOREIGN)
    before = (held / "theirs.txt").read_bytes()
    identity = _identity(held)
    error = _caught(lambda: ctx.__exit__(None, None, None))
    assert isinstance(error, WorkFolderRefusal)
    assert error.reason == "WORK_CLEANUP"
    _no_leak(error, str(tmp_path), "theirs")
    assert held.is_dir()
    assert _identity(held) == identity
    assert (held / "theirs.txt").read_bytes() == before
    # The rows do not stay on the disk in the folder that was moved away.
    assert _listing(moved) == []


def test_t4_an_empty_folder_of_another_under_the_name_stays(tmp_path: Path) -> None:
    """An empty folder would go at once if only its name were asked for."""
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    held = _held_name(parent)
    held.rename(tmp_path / "moved-away")
    held.mkdir()
    identity = _identity(held)
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _identity(held) == identity


def test_t4_no_part_is_made_in_a_folder_that_was_moved_away(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    moved = tmp_path / "moved-away"
    _held_name(parent).rename(moved)
    _refusal(lambda: folder.new_part(PART), "WORK_LOST")
    assert _listing(moved) == []
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")


def test_t4_a_folder_exchanged_before_its_opening_is_not_used(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    real = module.open_made_folder
    theirs: list[Path] = []

    def exchanged(above: int, name: str) -> tuple[int, tuple[int, int]]:
        (parent / name).rename(tmp_path / "ours")
        (parent / name).mkdir(mode=0o700)
        theirs.append(parent / name)
        return real(above, name)

    with patch.object(module, "open_made_folder", exchanged):
        error = _refusal(lambda: work_folder(parent).__enter__(), "WORK_LOST")
    assert getattr(error, "__notes__", None) == ["WORK_CLEANUP"]
    assert theirs[0].is_dir()


def test_t4_a_foreign_file_stays_and_ours_are_gone(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    _write(folder, "other", [LINE_B])
    held = _held_name(parent)
    foreign = held / "theirs.txt"
    foreign.write_bytes(FOREIGN)
    error = _caught(lambda: ctx.__exit__(None, None, None))
    assert isinstance(error, WorkFolderRefusal)
    assert error.reason == "WORK_CLEANUP"
    assert foreign.read_bytes() == FOREIGN
    assert not (held / PART).exists()
    assert not (held / "other").exists()
    assert held.is_dir()


def test_t4_a_replaced_part_stays_and_ours_are_gone(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    _write(folder, "other", [LINE_B])
    path = _part_path(parent)
    path.unlink()
    path.write_bytes(FOREIGN)
    identity = _identity(path)
    error = _caught(lambda: ctx.__exit__(None, None, None))
    assert isinstance(error, WorkFolderRefusal)
    assert error.reason == "WORK_CLEANUP"
    assert path.read_bytes() == FOREIGN
    assert _identity(path) == identity
    held = _held_name(parent)
    assert not (held / "other").exists()


# ---- 5. Failures while opening, writing, closing, removing ----


def test_t5_a_failure_while_the_folder_is_opened_after_making(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    real_open = os.open
    real_mkdir = os.mkdir
    made: list[str] = []

    def marked(path: Any, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("dir_fd") is not None:
            made.append(str(path))
        real_mkdir(path, *args, **kwargs)

    def opened(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if made and str(path) == made[-1] and flags & os.O_DIRECTORY:
            raise OSError(5, "invented open fault")
        return real_open(path, flags, *args, **kwargs)

    with patch("os.mkdir", marked), patch("os.open", opened):
        error = _refusal(lambda: work_folder(parent).__enter__(), "WORK_IO")
    _no_leak(error, str(tmp_path), "invented")
    assert _listing(parent) == []


def test_t5_a_failure_while_a_part_is_written(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    real = os.write

    def written(descriptor: int, data: Any) -> int:
        if LINE_A in bytes(data):
            raise OSError(5, "invented write fault")
        return real(descriptor, data)

    with work_folder(parent) as folder:
        with patch("os.write", written):
            with pytest.raises(WorkFolderRefusal) as caught:
                with folder.new_part(PART) as writer:
                    writer.line(LINE_A)
        assert caught.value.reason == "WORK_IO"
        _no_leak(caught.value, str(tmp_path), LINE_A.decode())
        _refusal(lambda: _read(folder, PART), "WORK_PART")


def test_t5_a_failure_while_a_part_is_closed(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    real = os.close
    seen: list[int] = []

    def closed(descriptor: int) -> None:
        seen.append(descriptor)
        if len(seen) == 1:
            real(descriptor)
            raise OSError(5, "invented close fault")
        real(descriptor)

    with work_folder(parent) as folder:
        writer = folder.new_part(PART)
        writer.__enter__()
        writer.line(LINE_A)
        with patch("os.close", closed):
            error = _refusal(lambda: writer.__exit__(None, None, None), "WORK_IO")
        _no_leak(error, str(tmp_path))
        _refusal(lambda: _read(folder, PART), "WORK_PART")


def test_t5_a_failure_while_one_part_is_removed(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    _write(folder, "other", [LINE_B])
    real = os.unlink
    tried: list[str] = []

    def unlinked(name: str, *args: Any, **kwargs: Any) -> None:
        tried.append(name)
        if name == PART:
            raise OSError(5, "invented unlink fault")
        real(name, *args, **kwargs)

    with patch("os.unlink", unlinked):
        error = _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    _no_leak(error, str(tmp_path))
    assert PART in tried and "other" in tried
    held = list(parent.iterdir())
    assert held
    assert not (held[0] / "other").exists()


def test_t5_a_failure_while_the_folder_is_removed(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])

    def refused(name: str, *args: Any, **kwargs: Any) -> None:
        raise OSError(5, "invented rmdir fault")

    with patch("os.rmdir", refused):
        error = _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    _no_leak(error, str(tmp_path))
    held = _held_name(parent)
    assert not (held / PART).exists()
    assert held.is_dir()


def test_t5_cleanup_beside_an_earlier_error_keeps_that_error(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    earlier = RuntimeError("invented earlier fault")
    held_box: list[Path] = []

    def body() -> None:
        with work_folder(parent) as folder:
            _write(folder, PART, [LINE_A])
            held = _held_name(parent)
            held_box.append(held)
            (held / "theirs.txt").write_bytes(FOREIGN)
            raise earlier

    error = _caught(body)
    held = held_box[0]
    assert error is earlier
    notes = getattr(error, "__notes__", ())
    assert list(notes) == ["WORK_CLEANUP"]
    _no_leak(error, str(tmp_path), "theirs")
    assert (held / "theirs.txt").read_bytes() == FOREIGN
    assert not (held / PART).exists()


def test_t5_a_failed_opening_with_a_failed_cleanup_is_not_silent(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    real_open = os.open

    def opened(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        name = str(path)
        if len(name) == 32 and not name.strip("0123456789abcdef"):
            raise OSError(5, "invented open fault")
        return real_open(path, flags, *args, **kwargs)

    def kept(name: str, *args: Any, **kwargs: Any) -> None:
        raise OSError(5, "invented rmdir fault")

    with patch("os.open", opened), patch("os.rmdir", kept):
        error = _refusal(lambda: work_folder(parent).__enter__(), "WORK_IO")
    assert getattr(error, "__notes__", None) == ["WORK_CLEANUP"]
    assert len(_listing(parent)) == 1


@pytest.mark.parametrize(
    "fault,at", (("dup", 1), ("fstat", 1), ("fstat", 2), ("fchmod", 1), ("stat", 1))
)
def test_t5_a_part_that_was_half_made_is_removed(
    tmp_path: Path, fault: str, at: int
) -> None:
    parent = _parent(tmp_path)
    real_open = os.open
    made: list[int] = []

    def opened(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        descriptor = real_open(path, flags, *args, **kwargs)
        if path == PART:
            made.append(descriptor)
        return descriptor

    real = getattr(os, fault)
    calls: list[object] = []

    def broken(what: Any, *args: Any, **kwargs: Any) -> Any:
        if made and what in (made[0], PART):
            calls.append(what)
            # The first look at the open part reads its identity.
            if len(calls) == at:
                raise OSError(5, "invented fault")
        return real(what, *args, **kwargs)

    with work_folder(parent) as folder:
        with patch("os.open", opened), patch(f"os.{fault}", broken):
            _refusal(lambda: folder.new_part(PART), "WORK_IO")
        assert _listing(_held_name(parent)) == [PART]
        _refusal(lambda: _read(folder, PART), "WORK_PART")
    assert _listing(parent) == []


def test_t5_a_write_fault_that_was_caught_still_ends_the_part(tmp_path: Path) -> None:
    parent = _parent(tmp_path)

    def broken(_descriptor: int, _data: Any) -> int:
        raise OSError(28, "invented full disk")

    def body(folder: WorkFolder) -> None:
        with folder.new_part(PART) as writer:
            with patch("os.write", broken):
                _refusal(lambda: writer.line(b"x" * module.BUFFER), "WORK_IO")
            _refusal(lambda: writer.line(LINE_A), "WORK_PART")

    with work_folder(parent) as folder:
        _refusal(lambda: body(folder), "WORK_PART")
        _refusal(lambda: _read(folder, PART), "WORK_PART")
        folder.drop_part(PART)
        assert _listing(_held_name(parent)) == []


def test_t4_rows_under_a_second_name_elsewhere_are_told(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    os.link(_part_path(parent), tmp_path / "second")
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _listing(parent) == []


def test_t5_an_interrupted_cleanup_is_taken_up_again(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    real = os.unlink
    tried: list[str] = []

    def unlinked(name: str, *args: Any, **kwargs: Any) -> None:
        tried.append(name)
        if len(tried) == 1:
            raise KeyboardInterrupt
        real(name, *args, **kwargs)

    def body() -> None:
        with work_folder(parent) as folder:
            _write(folder, PART, [LINE_A])
            _write(folder, "other", [LINE_B])
            folder.release()

    with patch("os.unlink", unlinked):
        assert type(_caught(body)) is KeyboardInterrupt
    assert _listing(parent) == []


def test_t4_rows_of_a_failed_writer_under_a_second_name_are_told(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()

    def body() -> None:
        with folder.new_part(PART) as writer:
            writer.line(b"x" * module.BUFFER)
            os.link(_part_path(parent), tmp_path / "second")
            raise RuntimeError("invented writer fault")

    assert type(_caught(body)) is RuntimeError
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _listing(parent) == []


@pytest.mark.parametrize("cleared", (False, True))
def test_t4_a_failed_drop_is_asked_again_at_the_end(
    tmp_path: Path, cleared: bool
) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    second = tmp_path / "second"
    os.link(_part_path(parent), second)
    _refusal(lambda: folder.drop_part(PART), "WORK_CLEANUP")
    if cleared:
        second.unlink()
        ctx.__exit__(None, None, None)
    else:
        _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _listing(parent) == []


@pytest.mark.parametrize("step", ("unlink", "rmdir"))
@pytest.mark.parametrize("when", ("before", "after"))
@pytest.mark.parametrize("left", (False, True))
def test_t5_an_interruption_at_the_end_of_the_block_removes_the_rest(
    tmp_path: Path, step: str, when: str, left: bool
) -> None:
    parent = _parent(tmp_path)
    real = getattr(os, step)
    tried: list[object] = []
    halt = KeyboardInterrupt()

    def halted(name: Any, *args: Any, **kwargs: Any) -> None:
        tried.append(name)
        if len(tried) > 1:
            real(name, *args, **kwargs)
            return
        if when == "after":
            real(name, *args, **kwargs)
        raise halt

    def body() -> None:
        with work_folder(parent) as folder:
            _write(folder, PART, [LINE_A])
            _write(folder, "other", [LINE_B])
            if left:
                os.link(_part_path(parent), tmp_path / "second")

    before = _handles()
    with patch(f"os.{step}", halted):
        assert _caught(body) is halt
    assert getattr(halt, "__notes__", []) == (["WORK_CLEANUP"] if left else [])
    assert _listing(parent) == []
    assert _handles() == before


def test_t5_an_interruption_beside_an_earlier_error_keeps_that_error(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    earlier = RuntimeError("invented earlier fault")
    real = os.unlink
    tried: list[str] = []

    def halted(name: str, *args: Any, **kwargs: Any) -> None:
        tried.append(name)
        if len(tried) == 1:
            raise KeyboardInterrupt
        real(name, *args, **kwargs)

    def body() -> None:
        with work_folder(parent) as folder:
            _write(folder, PART, [LINE_A])
            raise earlier

    with patch("os.unlink", halted):
        assert _caught(body) is earlier
    assert getattr(earlier, "__notes__", []) == []
    assert _listing(parent) == []


def test_t5_an_interruption_before_the_folder_is_known_is_told(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    real = os.mkdir
    halt = KeyboardInterrupt()

    def halted(*args: Any, **kwargs: Any) -> None:
        real(*args, **kwargs)
        raise halt

    with patch("os.mkdir", halted):
        assert _caught(lambda: work_folder(parent).__enter__()) is halt
    assert getattr(halt, "__notes__", []) == ["WORK_CLEANUP"]
    assert len(_listing(parent)) == 1


def test_t5_a_folder_whose_identity_is_not_known_is_told(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    real_mkdir, real_stat = os.mkdir, os.stat
    made: list[str] = []

    def marked(name: Any, *args: Any, **kwargs: Any) -> None:
        real_mkdir(name, *args, **kwargs)
        made.append(name)

    def blind(name: Any, *args: Any, **kwargs: Any) -> Any:
        if made and name == made[0]:
            raise OSError(5, "invented fault")
        return real_stat(name, *args, **kwargs)

    with patch("os.mkdir", marked), patch("os.stat", blind):
        _refusal(lambda: work_folder(parent).__enter__(), "WORK_CLEANUP")
    assert _listing(parent) == made


def _handles() -> int:
    return len(os.listdir("/proc/self/fd"))


@contextmanager
def _closing_fails(at: int) -> Iterator[None]:
    """The closing at this place is done, and an error comes out of it."""
    real = os.close
    seen: list[int] = []

    def closed(descriptor: int) -> None:
        real(descriptor)
        seen.append(descriptor)
        if len(seen) == at:
            raise OSError(5, "invented close fault")

    with patch("os.close", closed):
        yield
    assert len(seen) >= at


@pytest.mark.parametrize("damaged", (False, True))
def test_t5_a_reader_that_cannot_be_closed_is_told(
    tmp_path: Path, damaged: bool
) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        if damaged:
            _part_path(parent).write_bytes(LINE_B + b"\n")
        with _closing_fails(1):
            error = _refusal(
                lambda: _read(folder, PART), "WORK_PART" if damaged else "WORK_IO"
            )
    assert getattr(error, "__notes__", []) == (["WORK_CLEANUP"] if damaged else [])


def test_t5_a_stopped_reader_that_cannot_be_closed_is_told_by_release(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A, LINE_B])
    reader: Any = folder.read_part(PART)
    assert next(reader) == LINE_A
    with _closing_fails(1):
        reader.close()
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _listing(parent) == []


@pytest.mark.parametrize("how", ("raised", "caught", "unwritten"))
def test_t5_a_writer_that_cannot_be_closed_is_told_beside_the_error(
    tmp_path: Path, how: str
) -> None:
    parent = _parent(tmp_path)

    def broken(_descriptor: int, _data: Any) -> int:
        raise OSError(28, "invented full disk")

    with work_folder(parent) as folder:
        writer = folder.new_part(PART)

        def body() -> None:
            with writer:
                writer.line(LINE_A)
                if how == "raised":
                    raise RuntimeError("invented writer fault")
                if how == "caught":
                    _caught(lambda: writer.line(b"a\nb"))

        with _closing_fails(1), patch("os.write", broken):
            error = _caught(body)
        words = {"raised": "invented writer fault", "caught": "WORK_PART"}
        assert str(error) == words.get(how, "WORK_IO")
        assert getattr(error, "__notes__", []) == ["WORK_CLEANUP"]


@pytest.mark.parametrize("failed", (False, True))
def test_t5_a_pinned_folder_that_cannot_be_closed_is_told(
    tmp_path: Path, failed: bool
) -> None:
    parent = _parent(tmp_path)
    earlier = RuntimeError("invented earlier fault")

    def body() -> None:
        # The work folder itself is closed first, then the parent and those above.
        with _closing_fails(2):
            with work_folder(parent):
                if failed:
                    raise earlier

    before = _handles()
    if failed:
        assert _caught(body) is earlier
        assert getattr(earlier, "__notes__", []) == ["WORK_CLEANUP"]
    else:
        _refusal(body, "WORK_CLEANUP")
    assert _listing(parent) == []
    assert _handles() == before


def test_t5_an_opened_folder_that_cannot_be_closed_is_told(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    above = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        (parent / "made").mkdir(mode=0o755)
        with _closing_fails(1):
            error = _refusal(
                lambda: module.open_made_folder(above, "made"), "WORK_LOST"
            )
        assert getattr(error, "__notes__", []) == ["WORK_CLEANUP"]
    finally:
        os.close(above)


# ---- 8. Bounded work ----


def test_t8_a_part_that_lost_its_line_ends_is_not_gathered_whole(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    reads: list[int] = []
    real = os.read

    def read(descriptor: int, count: int) -> bytes:
        reads.append(count)
        return real(descriptor, count)

    with patch.object(module, "PIECE", 4):
        with work_folder(parent) as folder:
            _write(folder, PART, [b"abcdefg"] * 50)
            path = _part_path(parent)
            path.write_bytes(path.read_bytes().replace(b"\n", b"x"))
            with patch("os.read", read):
                _refusal(lambda: _read(folder, PART), "WORK_PART")
    assert len(reads) == 2


@given(lines=st.lists(LINE_BYTES, max_size=12), piece=st.integers(1, 9))
@settings(max_examples=40, deadline=None)
def test_t8_a_line_may_lie_across_any_two_pieces(
    tmp_path_factory: pytest.TempPathFactory, lines: list[bytes], piece: int
) -> None:
    parent = _parent(tmp_path_factory.mktemp("pieces"))
    with patch.object(module, "PIECE", piece), patch.object(module, "BUFFER", piece):
        with work_folder(parent) as folder:
            _write(folder, PART, lines)
            assert _read(folder, PART) == lines


def test_t8_a_line_longer_than_any_written_is_not_given_out(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    given_out: list[bytes] = []
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A, LINE_A, LINE_A])
        path = _part_path(parent)
        path.write_bytes(path.read_bytes().replace(b"\n", b"x", 1))
        _refusal(lambda: given_out.extend(folder.read_part(PART)), "WORK_PART")
    assert given_out == []


def test_t8_many_lines_are_written_and_read_in_few_pieces(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    lines = [b"%07d" % number for number in range(50_000)]
    size = sum(len(line) + 1 for line in lines)
    writes: list[int] = []
    reads: list[int] = []
    real_write, real_read = os.write, os.read

    def written(descriptor: int, data: Any) -> int:
        writes.append(len(data))
        return real_write(descriptor, data)

    def read(descriptor: int, count: int) -> bytes:
        reads.append(count)
        return real_read(descriptor, count)

    with patch("os.write", written), patch("os.read", read):
        with work_folder(parent) as folder:
            _write(folder, PART, lines)
            assert _read(folder, PART) == lines
    assert sum(writes) == size
    assert len(writes) <= size // module.BUFFER + 1
    assert len(reads) <= 4


def test_t8_a_part_that_grows_while_it_is_read_stops_the_reading(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    given_out = 0
    with patch.object(module, "PIECE", 4):
        with work_folder(parent) as folder:
            _write(folder, PART, [b"abc"] * 3)
            path = _part_path(parent)

            def grow() -> None:
                nonlocal given_out
                for line in folder.read_part(PART):
                    given_out += 1
                    assert given_out <= 3
                    with path.open("ab") as more:
                        more.write(line + b"\n")

            _refusal(grow, "WORK_PART")
    assert given_out == 3


def test_t7_no_printed_form_holds_a_name(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        writer = folder.new_part("invented-part")
        with writer:
            writer.line(LINE_A)
        printed = repr(folder) + repr(writer) + repr(vars(writer)["_part"])
        for needle in ("invented-part", _held_name(parent).name, str(parent)):
            assert needle not in printed


# ---- 6. release ----


def test_t6_release_then_every_other_call_refuses(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        folder.release()
        _refusal(lambda: folder.new_part("again"), "WORK_LOST")
        _refusal(lambda: _read(folder, PART), "WORK_LOST")
        _refusal(lambda: folder.drop_part(PART), "WORK_LOST")
        assert _listing(parent) == []


def test_t6_release_twice_does_nothing(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        folder.release()
        folder.release()
        assert _listing(parent) == []


def test_t6_release_failure_is_raised_before_publish(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    published: list[str] = []
    with pytest.raises(WorkFolderRefusal) as caught:
        with work_folder(parent) as folder:
            _write(folder, PART, [LINE_A])
            held = _held_name(parent)
            (held / "theirs.txt").write_bytes(FOREIGN)
            folder.release()
            published.append("published")
    assert caught.value.reason == "WORK_CLEANUP"
    assert published == []


def test_t6_a_failed_release_is_told_again_before_publish(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    published: list[str] = []

    def body() -> None:
        with work_folder(parent) as folder:
            _write(folder, PART, [LINE_A])
            (_held_name(parent) / "theirs.txt").write_bytes(FOREIGN)
            _refusal(folder.release, "WORK_CLEANUP")
            folder.release()
            published.append("published")

    error = _refusal(body, "WORK_CLEANUP")
    assert getattr(error, "__notes__", []) == []
    assert published == []


def test_t6_a_failed_release_that_was_caught_is_told_at_the_end(tmp_path: Path) -> None:
    parent = _parent(tmp_path)

    def body() -> None:
        with work_folder(parent) as folder:
            (_held_name(parent) / "theirs.txt").write_bytes(FOREIGN)
            _refusal(folder.release, "WORK_CLEANUP")

    _refusal(body, "WORK_CLEANUP")


# ---- 7. Rights and messages ----


@pytest.mark.parametrize("how", ("direct", "system", "opening"))
def test_t7_a_refusal_does_not_carry_the_error_that_the_caller_handles(
    tmp_path: Path, how: str
) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        _part_path(parent).unlink()
        _write(folder, "other", [LINE_B])
        calls: dict[str, tuple[Callable[[], object], str]] = {
            "direct": (lambda: folder.new_part("Bad"), "WORK_PART"),
            "system": (lambda: _read(folder, PART), "WORK_PART"),
            "opening": (
                lambda: work_folder(tmp_path / "missing").__enter__(),
                "WORK_PLACE",
            ),
        }
        try:
            raise OSError(2, "invented", str(tmp_path / "invented"))
        except OSError:
            _refusal(*calls[how])


@pytest.mark.parametrize("mask", (0o200, 0o400))
def test_t7_a_part_has_its_rights_whatever_the_umask_takes(
    tmp_path: Path, mask: int
) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        previous = os.umask(mask)
        try:
            writer = folder.new_part(PART)
        finally:
            os.umask(previous)
        with writer:
            writer.line(LINE_A)
        assert _mode(_part_path(parent)) == 0o600
        assert _read(folder, PART) == [LINE_A]


@pytest.mark.parametrize("mask", (0o000, 0o077))
def test_t7_rights_ignore_the_umask(tmp_path: Path, mask: int) -> None:
    parent = _parent(tmp_path)
    previous = os.umask(mask)
    try:
        with work_folder(parent) as folder:
            held = _held_name(parent)
            assert _mode(held) == 0o700
            _write(folder, PART, [LINE_A])
            assert _mode(held / PART) == 0o600
            assert _read(folder, PART) == [LINE_A]
    finally:
        os.umask(previous)


def test_t7_no_path_and_no_content_in_any_message(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    marker = "secret-line-bytes"
    with work_folder(parent) as folder:
        _write(folder, PART, [marker.encode()])
        path = _part_path(parent)
        path.write_bytes(b"changed\n")
        error = _refusal(lambda: _read(folder, PART), "WORK_PART")
        _no_leak(error, str(tmp_path), marker, PART, parent.name)


def test_t7_the_folder_name_cannot_be_foreseen(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    names: list[str] = []
    for _ in range(3):
        with work_folder(parent) as folder:
            del folder
            names.append(_held_name(parent).name)
        assert _listing(parent) == []
    assert len(set(names)) == 3
    for name in names:
        assert name not in {"work", "place", "tmp"}
        assert len(name) >= 16


def test_t7_read_part_says_lines_are_proved_only_at_the_end() -> None:
    text = work_folder.__doc__ or ""
    read_text = module.WorkFolder.read_part.__doc__ or ""
    combined = text + read_text + (module.__doc__ or "")
    assert "not yet proved" in combined
    assert "publish" in combined
    assert "hostile program of the same user" in (module.__doc__ or "")
    assert "other users of the machine" in (module.__doc__ or "")


def test_t7_open_handles_are_bounded_in_the_text() -> None:
    text = " ".join((module.__doc__ or "").split())
    assert "Open handles" in text
    assert "one mebibyte" in text or "1024" in text


def test_drop_part_removes_only_that_part(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        _write(folder, "other", [LINE_B])
        folder.drop_part(PART)
        _refusal(lambda: _read(folder, PART), "WORK_PART")
        assert _read(folder, "other") == [LINE_B]
        held = _held_name(parent)
        assert not (held / PART).exists()


def test_a_part_that_could_not_be_dropped_is_not_read_again(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])

        def kept(*_args: Any, **_kwargs: Any) -> None:
            raise OSError(5, "invented unlink fault")

        with patch("os.unlink", kept):
            _refusal(lambda: folder.drop_part(PART), "WORK_CLEANUP")
        assert _part_path(parent).is_file()
        _refusal(lambda: _read(folder, PART), "WORK_PART")
        folder.drop_part(PART)
        assert _listing(_held_name(parent)) == []


def test_descriptor_is_the_held_folder(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        held = _held_name(parent)
        info = os.fstat(folder.descriptor)
        named = held.stat()
        assert (info.st_dev, info.st_ino) == (named.st_dev, named.st_ino)
        digest = hashlib.sha256()
        digest.update(LINE_A)
        assert digest.hexdigest()
