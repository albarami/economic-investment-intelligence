"""S4L3: one private work folder for the steps that put rows on disk."""

from __future__ import annotations

import copy
import errno
import fcntl
import hashlib
import os
import pickle
import signal
import stat
import tracemalloc
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.release import pinned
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


class _Closed(bytes):
    """Bytes that cannot be looked into: the question itself raises."""

    __contains__ = None  # type: ignore[assignment]


class _Broken(bytes):
    """Bytes whose own code stops the writer."""

    def __contains__(self, _key: object) -> bool:
        raise KeyboardInterrupt


@pytest.mark.parametrize("before", ([], [LINE_A]))
@pytest.mark.parametrize(
    "bad",
    (_Closed(b"a"), _Broken(b"a"), _Closed()),
    ids=("closed", "broken", "closed and empty"),
)
def test_l2_an_input_that_cannot_be_looked_into_ends_the_part(
    tmp_path: Path, before: list[bytes], bad: bytes
) -> None:
    """Whatever it raises and whoever catches it: no shortened part is whole."""
    parent = _parent(tmp_path)

    def body(folder: WorkFolder) -> None:
        with folder.new_part(PART) as writer:
            for line in before:
                writer.line(line)
            _refusal(lambda: writer.line(bad), "WORK_PART")

    with work_folder(parent) as folder:
        _refusal(lambda: body(folder), "WORK_PART")
        _refusal(lambda: _read(folder, PART), "WORK_PART")


def test_l2_a_line_that_stops_half_way_ends_the_part(tmp_path: Path) -> None:
    """The line was looked at and is good; what comes after it fails."""
    parent = _parent(tmp_path)

    def short(*_args: object) -> int:
        raise MemoryError("invented")

    def body(folder: WorkFolder) -> None:
        with folder.new_part(PART) as writer:
            writer.line(LINE_A)
            with patch.object(module, "max", short, create=True):
                assert type(_caught(lambda: writer.line(LINE_A))) is MemoryError
            assert not writer._part.waiting

    with work_folder(parent) as folder:
        _refusal(lambda: body(folder), "WORK_PART")
        _refusal(lambda: _read(folder, PART), "WORK_PART")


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

    def exchanged(above: int, name: str, held: Any) -> tuple[int, int]:
        (parent / name).rename(tmp_path / "ours")
        (parent / name).mkdir(mode=0o700)
        theirs.append(parent / name)
        return real(above, name, held)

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

    ctx = work_folder(parent)
    folder = ctx.__enter__()
    writer = folder.new_part(PART)
    writer.__enter__()
    writer.line(LINE_A)
    with patch("os.close", closed):
        error = _refusal(lambda: writer.__exit__(None, None, None), "WORK_IO")
    _no_leak(error, str(tmp_path))
    _refusal(lambda: _read(folder, PART), "WORK_PART")
    # Nobody can prove that closing, so the end tells it again.
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _listing(parent) == []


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
def _closing_fails(at: int, what: Path | None = None) -> Iterator[None]:
    """The closing at this place is done, and an error comes out of it.

    ``what`` names the folder that must stand behind the number at this place.
    """
    real = os.close
    seen: list[int] = []

    def closed(descriptor: int) -> None:
        if len(seen) + 1 == at and what is not None:
            assert os.path.samestat(os.fstat(descriptor), what.stat())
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
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A])
    if damaged:
        _part_path(parent).write_bytes(LINE_B + b"\n")
    with _closing_fails(1):
        error = _refusal(
            lambda: _read(folder, PART), "WORK_PART" if damaged else "WORK_IO"
        )
    assert getattr(error, "__notes__", []) == (["WORK_CLEANUP"] if damaged else [])
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _listing(parent) == []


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

    ctx = work_folder(parent)
    writer = ctx.__enter__().new_part(PART)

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
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _listing(parent) == []


@pytest.mark.parametrize("failed", (False, True))
def test_t5_a_pinned_folder_that_cannot_be_closed_is_told(
    tmp_path: Path, failed: bool
) -> None:
    parent = _parent(tmp_path)
    earlier = RuntimeError("invented earlier fault")

    def body() -> None:
        # The lent handle is closed first, then the folder, the parent and those above.
        with _closing_fails(3, parent):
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
                lambda: module.open_made_folder(above, "made", module._Handle()),
                "WORK_LOST",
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


# The six blocking findings and the comments of the second independent read.


class _Closing:
    """``os.close`` from before the pinning on, with one fault once it is armed.

    The pins keep the function that stood there when they were made, so a fault
    put in afterwards would never reach them.
    """

    def __init__(self) -> None:
        self.at = 0
        self.seen = 0
        self.done = True
        self.fault: BaseException | None = None
        self.real = os.close
        self.withheld: list[int] = []
        self.what: Path | None = None

    def arm(
        self,
        fault: BaseException | None,
        at: int,
        *,
        done: bool = True,
        what: Path | None = None,
    ) -> None:
        self.fault, self.at, self.done, self.seen = fault, at, done, 0
        self.what = what

    def __call__(self, descriptor: int) -> None:
        self.seen += 1
        now = self.fault is not None and self.seen == self.at
        if now and self.what is not None:
            assert os.path.samestat(os.fstat(descriptor), self.what.stat())
        if not now or self.done:
            self.real(descriptor)
        else:
            self.withheld.append(descriptor)
        if now and self.fault is not None:
            raise self.fault


@pytest.fixture
def closing() -> Iterator[_Closing]:
    fault = _Closing()
    with patch("os.close", fault):
        yield fault
    # What a case left open on purpose is not left to the next one.
    for descriptor in fault.withheld:
        fault.real(descriptor)


@pytest.mark.parametrize("caught", (False, True))
def test_b1_a_writer_is_entered_once(tmp_path: Path, caught: bool) -> None:
    parent = _parent(tmp_path)
    fault = RuntimeError("invented outer fault")
    with work_folder(parent) as folder:
        writer = folder.new_part(PART)

        def inner() -> None:
            with writer:
                writer.line(LINE_B)

        def outer() -> None:
            with writer:
                writer.line(LINE_A)
                _refusal(inner, "WORK_PART")
                if not caught:
                    raise fault

        if caught:
            _refusal(outer, "WORK_PART")
        else:
            assert _caught(outer) is fault
        _refusal(lambda: next(folder.read_part(PART)), "WORK_PART")
        folder.drop_part(PART)


def test_b1_a_finished_writer_is_not_entered_again(tmp_path: Path) -> None:
    with work_folder(_parent(tmp_path)) as folder:
        writer = folder.new_part(PART)
        with writer:
            writer.line(LINE_A)
        _refusal(writer.__enter__, "WORK_PART")
        # What was proved before stays proved: nothing more was written.
        assert _read(folder, PART) == [LINE_A]


@pytest.mark.parametrize("how", ("release", "drop"))
def test_b2_a_held_reader_ends_with_its_part(tmp_path: Path, how: str) -> None:
    parent = _parent(tmp_path)
    before = _handles()
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A, LINE_B])
        readers: list[Any] = [folder.read_part(PART) for _ in range(2)]
        assert [next(reader) for reader in readers] == [LINE_A, LINE_A]
        held = _handles()
        if how == "release":
            folder.release()
            assert _handles() == before
        else:
            folder.drop_part(PART)
            # Both readers and the handle of the part itself.
            assert _handles() == held - 3
        word = "WORK_LOST" if how == "release" else "WORK_PART"
        for reader in readers:
            _refusal(lambda reader=reader: next(reader), word)
            reader.close()
        folder.release() if how == "release" else None
    assert _handles() == before


def test_b2_a_held_reader_that_cannot_be_closed_is_told_by_every_release(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    published: list[str] = []
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A, LINE_B])
    reader: Any = folder.read_part(PART)
    assert next(reader) == LINE_A

    def publish() -> None:
        folder.release()
        published.append("published")

    # The handle of the part is closed first, the one of its reader after it.
    with _closing_fails(2):
        _refusal(publish, "WORK_CLEANUP")
    _refusal(publish, "WORK_CLEANUP")
    reader.close()
    _refusal(publish, "WORK_CLEANUP")
    assert published == [] == _listing(parent)
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")


def _close_places(tmp_path: Path, closing: _Closing) -> int:
    """How many handles one release closes: part, reader, both of the folder, above."""
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A, LINE_B])
    reader: Any = folder.read_part(PART)
    next(reader)
    closing.arm(None, 0)
    ctx.__exit__(None, None, None)
    seen = closing.seen
    parent.rmdir()
    assert seen == 4 + len(parent.parts)
    return seen


@pytest.mark.parametrize("earlier", (False, True))
@pytest.mark.parametrize("done", (False, True))
def test_b3_an_interrupted_closing_is_told_whatever_handle_it_was(
    tmp_path: Path, closing: _Closing, done: bool, earlier: bool
) -> None:
    for at in range(1, _close_places(tmp_path, closing) + 1):
        parent = _parent(tmp_path)
        before = _handles()
        ctx = work_folder(parent)
        folder = ctx.__enter__()
        _write(folder, PART, [LINE_A, LINE_B])
        reader: Any = folder.read_part(PART)
        next(reader)
        halt = KeyboardInterrupt("invented interruption")
        fault = RuntimeError("invented earlier fault") if earlier else None
        kind = type(fault) if fault else None
        closing.arm(halt, at, done=done)
        outcome = _caught(lambda ctx=ctx, k=kind, f=fault: _left(ctx, k, f))
        closing.arm(None, 0)
        assert outcome is (fault or halt), at
        assert getattr(outcome, "__notes__", []) == ["WORK_CLEANUP"], at
        # Never closed twice: what was not closed is open still, and was told.
        assert _handles() == before + (0 if done else 1), at
        _refusal(folder.release, "WORK_CLEANUP")
        assert _listing(parent) == [], at
        parent.rmdir()


def _left(ctx: Any, kind: Any, fault: BaseException | None) -> None:
    """Leave the block as ``with`` does: an error that is not taken goes on."""
    if not ctx.__exit__(kind, fault, None) and fault is not None:
        raise fault


@pytest.mark.parametrize("done", (False, True))
def test_b3_an_interrupted_closing_of_a_writer_is_told(
    tmp_path: Path, closing: _Closing, done: bool
) -> None:
    parent = _parent(tmp_path)
    before = _handles()
    ctx = work_folder(parent)
    writer = ctx.__enter__().new_part(PART)
    writer.__enter__()
    writer.line(LINE_A)
    halt = KeyboardInterrupt("invented interruption")
    closing.arm(halt, 1, done=done)
    assert _caught(lambda: writer.__exit__(None, None, None)) is halt
    closing.arm(None, 0)
    assert _caught(lambda: _left(ctx, type(halt), halt)) is halt
    assert getattr(halt, "__notes__", []) == ["WORK_CLEANUP"]
    assert _handles() == before + (0 if done else 1)
    assert _listing(parent) == []


def test_b4_a_folder_above_that_cannot_be_closed_is_told_before_publish(
    tmp_path: Path, closing: _Closing
) -> None:
    parent = _parent(tmp_path)
    before = _handles()
    published: list[str] = []
    ctx = work_folder(parent)
    folder = ctx.__enter__()

    def publish() -> None:
        folder.release()
        published.append("published")

    # The lent handle is closed first, then the folder, the parent and those above.
    closing.arm(OSError(5, "invented close fault"), 3, what=parent)
    _refusal(publish, "WORK_CLEANUP")
    _refusal(publish, "WORK_CLEANUP")
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert published == [] == _listing(parent)
    assert _handles() == before


def test_b4_every_handle_is_closed_before_a_good_release_returns(
    tmp_path: Path,
) -> None:
    parent = _parent(tmp_path)
    before = _handles()
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        next(folder.read_part(PART))
        folder.release()
        assert _handles() == before
        assert _listing(parent) == []


@pytest.mark.parametrize("meets", ("input is the parent", "input is above", "below"))
def test_b5_an_input_under_a_second_name_refuses(tmp_path: Path, meets: str) -> None:
    """A second mount of one folder: another path, the same device and inode."""
    parent = _parent(tmp_path)
    other = tmp_path / "second-name"
    (other / "deep").mkdir(parents=True)
    same_as = {
        "input is the parent": (other / "deep", parent),
        "input is above": (other / "deep", tmp_path.parent),
        "below": (other, parent),
    }
    alias, true = same_as[meets]
    real = os.stat

    def mounted(name: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        return real(true if name == alias else name, *args, **kwargs)

    made: list[str] = []
    with patch("os.stat", mounted), patch("os.mkdir", lambda *a, **_k: made.append(a)):
        _refusal(
            lambda: work_folder(parent, apart_from=(other / "deep",)).__enter__(),
            "WORK_INSIDE_INPUT",
        )
    assert made == [] == _listing(parent)
    with work_folder(parent, apart_from=(other / "deep",)):
        pass


def test_b5_an_input_that_cannot_be_asked_what_it_is_refuses(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    other = tmp_path / "input"
    other.mkdir()
    real = os.stat

    def blind(name: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if name == other:
            raise OSError(5, "invented fault")
        return real(name, *args, **kwargs)

    with patch("os.stat", blind):
        _refusal(
            lambda: work_folder(parent, apart_from=(other,)).__enter__(), "WORK_IO"
        )
    assert _listing(parent) == []


class _Unhashable(str):
    """A text with good signs that no table of names can look up."""

    __hash__ = None  # type: ignore[assignment]


@pytest.mark.parametrize(
    "wrong",
    (b"rows", ["rows"], None, 3, "", ".a", "a/b", "A", _Unhashable(PART)),
    ids=repr,
)
@pytest.mark.parametrize("call", ("new_part", "read_part", "drop_part"))
def test_b6_a_name_of_any_type_gives_the_closed_word_alone(
    tmp_path: Path, call: str, wrong: Any
) -> None:
    with work_folder(_parent(tmp_path)) as folder:
        _write(folder, PART, [LINE_A])

        def asked() -> None:
            given = getattr(folder, call)(wrong)
            if call == "read_part":
                next(given)

        try:
            raise OSError(2, "invented", str(tmp_path / "private"))
        except OSError:
            _no_leak(_refusal(asked, "WORK_PART"), "private")
        assert _read(folder, PART) == [LINE_A]


@pytest.mark.parametrize("wrong", (None, "a place", 3))
def test_b6_a_place_of_any_type_gives_a_closed_word(tmp_path: Path, wrong: Any) -> None:
    _refusal(lambda: work_folder(wrong).__enter__(), "WORK_PLACE")
    parent = _parent(tmp_path)
    _refusal(lambda: work_folder(parent, apart_from=(wrong,)).__enter__(), "WORK_IO")
    assert _listing(parent) == []


def test_c1_the_root_folder_is_asked_for_its_rights(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    root = os.stat("/")
    real = os.fstat

    def opened(descriptor: int) -> os.stat_result:
        info = real(descriptor)
        if (info.st_dev, info.st_ino) != (root.st_dev, root.st_ino):
            return info
        return os.stat_result([info.st_mode | 0o022, *info[1:]])

    with pinned.root(parent, "WORK_PLACE") as pin, patch("os.fstat", opened):
        module.only_this_user(pin)
        _refusal(lambda: module.only_this_user(pin, from_root=True), "WORK_PLACE")
        _refusal(lambda: work_folder(parent).__enter__(), "WORK_PLACE")
    assert _listing(parent) == []


@pytest.mark.parametrize("handled", (False, True))
@pytest.mark.parametrize("unclosed", (False, True))
def test_c2_a_handle_left_by_a_refused_place_is_told(
    tmp_path: Path, unclosed: bool, handled: bool
) -> None:
    parent = _parent(tmp_path) / "missing"
    before = _handles()

    def asked() -> BaseException:
        if not unclosed:
            return _refusal(lambda: work_folder(parent).__enter__(), "WORK_PLACE")
        with _closing_fails(1):
            return _refusal(lambda: work_folder(parent).__enter__(), "WORK_PLACE")

    if handled:
        try:
            raise OSError(2, "invented", str(tmp_path / "private"))
        except OSError:
            error = asked()
    else:
        error = asked()
    assert getattr(error, "__notes__", []) == (["WORK_CLEANUP"] if unclosed else [])
    assert _handles() == before


def test_c3_a_part_is_read_line_by_line(tmp_path: Path) -> None:
    """One piece of short lines is never turned into a list of them."""
    lines = 200_000
    with work_folder(_parent(tmp_path)) as folder:
        with folder.new_part(PART) as writer:
            for _ in range(lines):
                writer.line(b"ab")
        tracemalloc.start()
        try:
            count = sum(1 for _ in folder.read_part(PART))
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
    assert count == lines
    # The piece twice, once read and once joined; a list would take 8 more each.
    assert peak < 3 * module.PIECE


def test_c4_an_unproved_part_gives_no_line(tmp_path: Path) -> None:
    with work_folder(_parent(tmp_path)) as folder:
        writer = folder.new_part(PART)
        writer.__enter__()
        for _ in range(module.BUFFER // 64 + 1):
            writer.line(b"x" * 63)
        given: list[bytes] = []

        def first() -> None:
            given.append(next(folder.read_part(PART)))

        assert _part_path_size(folder) > 0
        _refusal(first, "WORK_PART")
        assert given == []
        writer.__exit__(None, None, None)
        first()
        assert given == [b"x" * 63]


def _part_path_size(folder: WorkFolder) -> int:
    return os.stat(PART, dir_fd=folder.descriptor).st_size


def test_c4_an_empty_file_of_another_is_not_taken_as_a_part(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    theirs = _held_name(parent) / PART
    theirs.touch(mode=0o600)
    _refusal(lambda: folder.new_part(PART), "WORK_IO")
    assert theirs.stat().st_size == 0
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert theirs.exists()


# ---- The third read: one thing stands once, and is known before it is opened ----


@pytest.mark.parametrize("how", (copy.copy, copy.deepcopy, pickle.dumps))
def test_d1_nothing_of_a_work_folder_can_be_copied(
    tmp_path: Path, how: Callable[[object], object]
) -> None:
    with work_folder(_parent(tmp_path)) as folder:
        with folder.new_part(PART) as writer:
            writer.line(LINE_A)
            for thing in (folder, writer, writer._part, writer._part.writer):
                _refusal(lambda thing=thing: how(thing), "WORK_IO")
        assert _read(folder, PART) == [LINE_A]


@pytest.mark.parametrize("second", ("enters", "only ends"))
def test_d1_a_second_hand_on_a_part_never_makes_a_failed_part_whole(
    tmp_path: Path, second: str
) -> None:
    """The writer fails after something else has ended its part."""
    fault = RuntimeError("invented outer fault")
    with work_folder(_parent(tmp_path)) as folder:
        writer = folder.new_part(PART)
        other = module.PartWriter(folder, writer._part)

        def body() -> None:
            with writer:
                writer.line(LINE_A)
                if second == "enters":
                    _refusal(other.__enter__, "WORK_PART")
                else:
                    other.__exit__(None, None, None)
                    assert _read(folder, PART) == [LINE_A]
                raise fault

        assert _caught(body) is fault
        given: list[bytes] = []
        _refusal(lambda: given.extend(folder.read_part(PART)), "WORK_PART")
        assert given == []


def test_d1_a_line_after_the_end_ends_the_part_also_when_it_was_caught(
    tmp_path: Path,
) -> None:
    """A second hand has ended the writer; the block goes on and comes to its end."""
    with work_folder(_parent(tmp_path)) as folder:
        with folder.new_part(PART) as writer:
            writer.line(LINE_A)
            module.PartWriter(folder, writer._part).__exit__(None, None, None)
            _refusal(lambda: writer.line(LINE_B), "WORK_PART")
        given: list[bytes] = []
        _refusal(lambda: given.extend(folder.read_part(PART)), "WORK_PART")
        assert given == []


def test_d1_a_reader_stops_when_its_part_fails(tmp_path: Path) -> None:
    with work_folder(_parent(tmp_path)) as folder:
        _write(folder, PART, [LINE_A, LINE_B])
        reader = folder.read_part(PART)
        assert next(reader) == LINE_A
        folder._parts[PART].failed = True
        _refusal(lambda: next(reader), "WORK_PART")


class _Opening:
    """``os.open`` or ``os.dup`` that is interrupted once, after it has opened."""

    def __init__(self, name: str) -> None:
        self.real = getattr(os, name)
        self.armed = False
        self.opened: list[int] = []

    def __call__(self, *args: Any, **kwargs: Any) -> int:
        descriptor: int = self.real(*args, **kwargs)
        if self.armed:
            self.armed = False
            self.opened.append(descriptor)
            raise KeyboardInterrupt
        return descriptor


@contextmanager
def _interrupted(name: str) -> Iterator[_Opening]:
    opening = _Opening(name)
    with patch(f"os.{name}", opening):
        yield opening
    for descriptor in opening.opened:
        os.close(descriptor)


@pytest.mark.parametrize(
    ("call", "what"), (("open", "reader"), ("open", "part"), ("dup", "part"))
)
def test_d2_an_interrupted_opening_is_told_by_every_release(
    tmp_path: Path, call: str, what: str
) -> None:
    """The file is open and nobody knows its number: that is never called clean."""
    before = _handles()
    with _interrupted(call) as opening:
        ctx = work_folder(_parent(tmp_path))
        folder = ctx.__enter__()
        _write(folder, PART, [LINE_A])
        opening.armed = True
        asked = {
            "reader": lambda: next(folder.read_part(PART)),
            "part": lambda: folder.new_part("another"),
        }
        assert isinstance(_caught(asked[what]), KeyboardInterrupt)
        _refusal(folder.release, "WORK_CLEANUP")
        _refusal(folder.release, "WORK_CLEANUP")
        _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    assert _handles() == before


@pytest.mark.parametrize("call", ("open", "dup"))
def test_d2_an_interrupted_opening_of_the_folder_is_told(
    tmp_path: Path, call: str
) -> None:
    parent = _parent(tmp_path)
    with _interrupted(call) as opening:
        real = module.open_made_folder

        def armed(*args: Any) -> tuple[int, int]:
            opening.armed = True
            return real(*args)

        with patch.object(module, "open_made_folder", armed):
            error = _caught(lambda: work_folder(parent).__enter__())
    assert isinstance(error, KeyboardInterrupt)
    assert getattr(error, "__notes__", []) == ["WORK_CLEANUP"]
    assert _listing(parent) == []


@pytest.mark.parametrize("what", ("reader", "part"))
def test_d2_an_opening_that_failed_for_sure_leaves_nothing_to_tell(
    tmp_path: Path, what: str
) -> None:
    before = _handles()
    real = os.open

    def full(name: Any, *args: Any, **kwargs: Any) -> int:
        if kwargs.get("dir_fd") is not None and name in (PART, "another"):
            raise OSError(24, "invented: too many files", name)
        return real(name, *args, **kwargs)

    with work_folder(_parent(tmp_path)) as folder:
        _write(folder, PART, [LINE_A])
        with patch("os.open", full):
            if what == "reader":
                _refusal(lambda: next(folder.read_part(PART)), "WORK_PART")
            else:
                _refusal(lambda: folder.new_part("another"), "WORK_IO")
        assert folder._parts[PART].readers == []
        _write(folder, "another", [LINE_B])
        folder.release()
    assert _handles() == before


@pytest.mark.parametrize("taken", ("nothing", "a file", "a folder", "the same folder"))
def test_d3_a_lent_number_that_was_closed_by_mistake_takes_nothing_along(
    tmp_path: Path, taken: str
) -> None:
    parent = _parent(tmp_path)
    (tmp_path / "unrelated").write_bytes(FOREIGN)
    (tmp_path / "elsewhere").mkdir()
    with work_folder(parent) as folder:
        _write(folder, PART, [LINE_A])
        number = folder.descriptor
        place = {
            "a file": tmp_path / "unrelated",
            "a folder": tmp_path / "elsewhere",
            "the same folder": _held_name(parent),
        }.get(taken)
        os.close(number)
        if place is not None:
            source = os.open(place, os.O_RDONLY)
            if source != number:
                os.dup2(source, number)
                os.close(source)
            there = _stat_of(number)
        # The mistake is seen at the next step, and nothing is written past it.
        _refusal(lambda: folder.new_part("another"), "WORK_LOST")
        _refusal(lambda: folder.descriptor, "WORK_LOST")
    assert _listing(parent) == []
    if place is not None:
        # The file or folder of the caller is open still, under its own number.
        assert _stat_of(number) == there
        os.close(number)


def _stat_of(descriptor: int) -> tuple[int, int]:
    info = os.fstat(descriptor)
    return info.st_dev, info.st_ino


def test_d3_a_lent_number_that_cannot_be_compared_is_left_open_and_told(
    tmp_path: Path,
) -> None:
    """Another opening of the folder holds its lock, so nothing can be proved."""
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    lent = folder._lent.number
    fcntl.flock(folder._held.number, fcntl.LOCK_UN)
    other = os.open(_held_name(parent), os.O_RDONLY)
    fcntl.flock(other, fcntl.LOCK_EX)
    _refusal(folder.release, "WORK_CLEANUP")
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    os.close(other)
    os.close(lent)


def test_d3_a_lent_number_that_cannot_be_asked_is_told(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    lent, real = folder.descriptor, os.fstat

    def blind(descriptor: int) -> os.stat_result:
        if descriptor == lent:
            raise OSError(5, "invented fault")
        return real(descriptor)

    with patch("os.fstat", blind):
        _refusal(folder.release, "WORK_CLEANUP")
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    os.close(lent)


@pytest.mark.parametrize("at", (1, 2))
def test_l1_a_lock_that_cannot_be_asked_is_no_proof_that_a_number_is_closed(
    tmp_path: Path, at: int
) -> None:
    """The lent number was looked at and is open. Only the comparison fails."""
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    lent, real, calls = folder.descriptor, fcntl.flock, 0

    def lost(descriptor: int, how: int) -> None:
        nonlocal calls
        calls += 1
        if calls == at:
            raise OSError(errno.EBADF, "invented bad descriptor")
        real(descriptor, how)

    there = _stat_of(lent)
    with patch("fcntl.flock", lost):
        _refusal(folder.release, "WORK_CLEANUP")
    assert calls == at
    assert _stat_of(lent) == there
    _refusal(folder.release, "WORK_CLEANUP")
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")
    os.close(lent)


def _bare(tmp_path: Path) -> list[Any]:
    """Wrong lists over a place that lies apart: as a list of it, it is taken."""
    place = tmp_path / "private"
    place.mkdir()
    return [place, None, str(place), bytes(place), 3, {place}, iter([place])]


@pytest.mark.parametrize("at", range(7))
def test_d4_a_wrong_list_of_inputs_gives_the_closed_word_alone(
    tmp_path: Path, at: int
) -> None:
    parent = _parent(tmp_path)
    before = _handles()
    wrong = _bare(tmp_path)[at]
    try:
        raise OSError(2, "invented", str(tmp_path / "private"))
    except OSError:
        error = _refusal(
            lambda: work_folder(parent, apart_from=wrong).__enter__(), "WORK_IO"
        )
        _no_leak(error, "private")
    assert _listing(parent) == []
    assert _handles() == before
    if isinstance(wrong, Iterator):
        assert list(wrong) == [tmp_path / "private"], "the list was read"


@pytest.mark.parametrize("kind", (list, tuple))
def test_d4_a_list_of_a_place_that_lies_apart_is_taken(
    tmp_path: Path, kind: Any
) -> None:
    given = kind(_bare(tmp_path)[:1])
    with work_folder(_parent(tmp_path), apart_from=given) as folder:
        _write(folder, PART, [LINE_A])


@pytest.mark.parametrize("handled", (False, True))
@pytest.mark.parametrize("done", (False, True))
def test_d5_a_refused_place_stays_refused_when_its_closing_is_interrupted(
    tmp_path: Path, closing: _Closing, done: bool, handled: bool
) -> None:
    parent = _parent(tmp_path) / "missing"

    def asked() -> BaseException:
        closing.arm(KeyboardInterrupt(), 1, done=done)
        return _refusal(lambda: work_folder(parent).__enter__(), "WORK_PLACE")

    if handled:
        try:
            raise OSError(2, "invented", str(tmp_path / "private"))
        except OSError:
            error = asked()
    else:
        error = asked()
    assert getattr(error, "__notes__", []) == ["WORK_CLEANUP"]


@pytest.mark.parametrize("opened", (False, True))
@pytest.mark.parametrize("unclosed", (False, True))
def test_d5_an_interruption_that_came_first_stays_one(
    tmp_path: Path, closing: _Closing, unclosed: bool, opened: bool
) -> None:
    """It is told each time: whether the folder above was open, nobody knows."""
    parent = _parent(tmp_path)
    halt, real, seen = KeyboardInterrupt(), os.open, [0]
    before, lost = _handles(), list[int]()

    def third(*args: Any, **kwargs: Any) -> int:
        seen[0] += 1
        if seen[0] == 3:
            if opened:
                lost.append(real(*args, **kwargs))
            raise halt
        return real(*args, **kwargs)

    if unclosed:
        closing.arm(OSError(5, "invented close fault"), 1)
    with patch("os.open", third):
        assert _caught(lambda: work_folder(parent).__enter__()) is halt
    assert halt.__context__ is None
    assert getattr(halt, "__notes__", []) == ["WORK_CLEANUP"]
    assert _handles() == before + opened
    for descriptor in lost:
        os.close(descriptor)


@pytest.mark.parametrize("done", (False, True))
@pytest.mark.parametrize("what", ("body", "refused line", "nothing"))
def test_d6_an_interrupted_closing_of_a_writer_never_replaces_an_error(
    tmp_path: Path, closing: _Closing, what: str, done: bool
) -> None:
    fault, halt = RuntimeError("invented fault"), KeyboardInterrupt()
    ctx = work_folder(_parent(tmp_path))
    folder = ctx.__enter__()

    def body() -> None:
        with folder.new_part(PART) as writer:
            writer.line(LINE_A)
            if what == "refused line":
                _refusal(lambda: writer.line(b"a\nb"), "WORK_PART")
            closing.arm(halt, 1, done=done)
            if what == "body":
                raise fault

    if what == "refused line":
        error: BaseException = _refusal(body, "WORK_PART")
    else:
        error = _caught(body)
        assert error is (fault if what == "body" else halt)
    assert getattr(error, "__notes__", []) == ["WORK_CLEANUP"]
    _refusal(lambda: next(folder.read_part(PART)), "WORK_PART")
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")


@pytest.mark.parametrize("done", (False, True))
@pytest.mark.parametrize("what", ("changed part", "closed by its caller", "read whole"))
def test_d6_an_interrupted_closing_of_a_reader_never_replaces_an_error(
    tmp_path: Path, closing: _Closing, what: str, done: bool
) -> None:
    halt = KeyboardInterrupt()
    parent = _parent(tmp_path)
    ctx = work_folder(parent)
    folder = ctx.__enter__()
    _write(folder, PART, [LINE_A, LINE_B])
    reader: Any = folder.read_part(PART)
    assert next(reader) == LINE_A
    if what == "changed part":
        with _part_path(parent).open("ab") as added:
            added.write(FOREIGN)
    closing.arm(halt, 1, done=done)
    if what == "changed part":
        error: BaseException = _refusal(lambda: list(reader), "WORK_PART")
    else:
        end = reader.close if what == "closed by its caller" else lambda: list(reader)
        error = _caught(end)
        assert error is halt
    assert getattr(error, "__notes__", []) == ["WORK_CLEANUP"]
    _refusal(lambda: ctx.__exit__(None, None, None), "WORK_CLEANUP")


@pytest.mark.parametrize("done", (False, True))
def test_d6_an_interrupted_closing_of_a_refused_folder_is_told(
    tmp_path: Path, closing: _Closing, done: bool
) -> None:
    parent = _parent(tmp_path)
    (parent / "made").mkdir(mode=0o755)
    above = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
    held = module._Handle()
    closing.arm(KeyboardInterrupt(), 1, done=done)
    error = _refusal(lambda: module.open_made_folder(above, "made", held), "WORK_LOST")
    assert getattr(error, "__notes__", []) == ["WORK_CLEANUP"]
    assert held.let_go() is False
    os.close(above)


@pytest.mark.parametrize("unclosed", (False, True))
def test_d6_an_interrupted_making_of_a_folder_leaves_no_handle(
    tmp_path: Path, closing: _Closing, unclosed: bool
) -> None:
    """The way of the step that sets rows aside: no folder takes the handle there."""
    above = os.open(_parent(tmp_path), os.O_RDONLY | os.O_DIRECTORY)
    before, halt = _handles(), KeyboardInterrupt()
    if unclosed:
        closing.arm(OSError(5, "invented close fault"), 1)
    with patch("os.listdir", side_effect=halt):
        assert _caught(lambda: module.make_folder(above, "made")) is halt
    notes = getattr(halt, "__notes__", [])
    assert notes == (["WORK_CLEANUP"] if unclosed else [])
    assert _handles() == before
    os.close(above)


def test_d7_a_name_that_cannot_be_drawn_holds_no_place(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    before = _handles()
    fault = OSError(5, "invented", str(tmp_path / "private"))
    with patch.object(module.secrets, "token_hex", side_effect=fault):
        error = _refusal(lambda: work_folder(parent).__enter__(), "WORK_IO")
        # The error is still held here, and so is every frame that it names.
        assert _handles() == before
    _no_leak(error, "private")


@pytest.mark.parametrize("lines", ([], [LINE_A, b"", LINE_HIGH], [b"z" * 70_000]))
def test_d8_a_finished_part_is_known_by_its_own_bytes(
    tmp_path: Path, lines: list[bytes]
) -> None:
    expected = b"".join(line + b"\n" for line in lines)
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        _write(folder, PART, lines)
        part = folder._parts[PART]
        told = (part.digest, part.nbytes, part.lines)
        assert told == (hashlib.sha256(expected).hexdigest(), len(expected), len(lines))
        assert _part_path(parent).read_bytes() == expected


def test_l3_lines_that_could_not_be_written_go_at_once(tmp_path: Path) -> None:
    """Asked inside the block, before the end of the writer clears them as well."""

    def full(_descriptor: int, _data: Any) -> int:
        raise OSError(28, "invented full disk")

    def body(folder: WorkFolder) -> None:
        with folder.new_part(PART) as writer:
            with patch("os.write", full), patch.object(module._Part, "fail"):
                _refusal(lambda: writer.line(b"x" * module.BUFFER), "WORK_IO")
                assert not writer._part.waiting

    with work_folder(_parent(tmp_path)) as folder:
        _refusal(lambda: body(folder), "WORK_PART")


@pytest.mark.parametrize("how", ("raised", "refused line", "full disk", "released"))
def test_d9_a_part_that_failed_keeps_no_line(tmp_path: Path, how: str) -> None:
    """The folder knows its parts to its end, but not the rows of a failed one."""

    def full(_descriptor: int, _data: Any) -> int:
        raise OSError(28, "invented full disk")

    def body(writer: Any) -> None:
        with writer:
            writer.line(LINE_A * 1000)
            if how == "raised":
                raise RuntimeError("invented writer fault")
            if how == "refused line":
                writer.line(b"a\nb")

    with work_folder(_parent(tmp_path)) as folder:
        for at in range(3):
            writer = folder.new_part(f"{PART}{at}")
            if how == "released":
                writer.line(LINE_A * 1000)
                continue
            with patch("os.write", full) if how == "full disk" else nullcontext():
                _caught(lambda writer=writer: body(writer))
            assert not writer._part.waiting
        folder.release()
        assert [bool(part.waiting) for part in folder._parts.values()] == [False] * 3
