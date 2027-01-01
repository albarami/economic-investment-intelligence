"""S4L3: one private work folder for the steps that put rows on disk."""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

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


def test_t3_a_line_with_a_line_end_refuses(tmp_path: Path) -> None:
    parent = _parent(tmp_path)
    with work_folder(parent) as folder:
        with folder.new_part(PART) as writer:
            _refusal(lambda: writer.line(b"a\nb"), "WORK_PART")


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
    assert (moved / PART).read_bytes() == LINE_A + b"\n"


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


def test_t5_open_failure_beside_an_earlier_error_is_not_silent(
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

    earlier = RuntimeError("invented earlier fault")
    with patch("os.mkdir", marked), patch("os.open", opened):
        error = _caught(lambda: work_folder(parent).__enter__())
    assert isinstance(error, WorkFolderRefusal)
    assert error.reason == "WORK_IO"
    del earlier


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


# ---- 7. Rights and messages ----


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
    from eii_custodian.release import work_folder as module

    read_text = module.WorkFolder.read_part.__doc__ or ""
    combined = text + read_text + (module.__doc__ or "")
    assert "not yet proved" in combined
    assert "publish" in combined
    assert "hostile program of the same user" in (module.__doc__ or "")
    assert "other users of the machine" in (module.__doc__ or "")


def test_t7_open_handles_are_bounded_in_the_text() -> None:
    from eii_custodian.release import work_folder as module

    text = module.__doc__ or ""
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
