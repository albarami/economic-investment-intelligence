"""Specification reads at exact exchange boundaries; invented repositories only."""

from __future__ import annotations

import io
import os
import signal
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.worldgen.sealed_world_helpers import COMMITMENT_PATH, git
from custodian.tests.worldgen.test_sealed_world_history import _ready, assert_closed
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import history as module
from eii_custodian.worldgen.sealed import sha256


def _descriptors() -> set[int]:
    result = set()
    for name in os.listdir("/proc/self/fd"):
        try:
            os.fstat(int(name))
        except OSError:
            pass
        else:
            result.add(int(name))
    return result


def _assert_descriptors(before: set[int]) -> None:
    after = _descriptors()
    # A broken reader's descriptors belong to this test, not another process.
    for descriptor in after - before:
        os.close(descriptor)
    assert after == before, "specification read leaked descriptors"


@pytest.fixture(autouse=True)
def no_descriptor_leak() -> Iterator[None]:
    before = _descriptors()
    yield
    _assert_descriptors(before)


def _absolute(path: Any, dir_fd: int | None = None) -> Path | None:
    if isinstance(path, int):
        return None
    name = Path(os.fsdecode(path))
    if dir_fd is not None and not name.is_absolute():
        return Path(os.readlink(f"/proc/self/fd/{dir_fd}")) / name
    return name


def _exchange(
    patch: pytest.MonkeyPatch,
    target: Path,
    change: Callable[[], None],
    *,
    after_open: bool = False,
) -> list[bool]:
    """Exchange at the old last look or at the descriptor reader's open call."""
    changed: list[bool] = []
    original_open, original_io, original_look = os.open, io.open, Path.is_symlink

    def swap(path: Path | None) -> None:
        if path is not None and path.is_relative_to(target) and not changed:
            changed.append(True)
            change()

    def look(path: Path) -> bool:
        result = original_look(path)
        if not after_open:
            swap(path)
        return result

    def open_fd(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        name = _absolute(path, kwargs.get("dir_fd"))
        if not after_open:
            swap(name)
        descriptor = original_open(path, flags, *args, **kwargs)
        if after_open:
            swap(name)
        return descriptor

    def open_io(path: Any, *args: Any, **kwargs: Any) -> Any:
        name = _absolute(path)
        if not after_open:
            swap(name)
        stream = original_io(path, *args, **kwargs)
        if after_open:
            swap(name)
        return stream

    patch.setattr(Path, "is_symlink", look)
    patch.setattr(os, "open", open_fd)
    patch.setattr(io, "open", open_io)
    return changed


def _at_specification_read(
    monkeypatch: pytest.MonkeyPatch,
    install: Callable[[pytest.MonkeyPatch, Path], None],
) -> None:
    original = module._file

    def read(root: Path, name: str) -> bytes:
        with monkeypatch.context() as patch:
            install(patch, root / name)
            return original(root, name)

    monkeypatch.setattr(module, "_file", read)


def _outside_spy(patch: pytest.MonkeyPatch, outside: Path) -> list[int]:
    """Record opening the outside inode, including an open through a link."""
    state = outside.stat()
    opened: list[int] = []
    original_open, original_io = os.open, io.open

    def inspect(descriptor: int) -> None:
        actual = os.fstat(descriptor)
        if (actual.st_dev, actual.st_ino) == (state.st_dev, state.st_ino):
            opened.append(descriptor)

    def open_fd(*args: Any, **kwargs: Any) -> int:
        descriptor = original_open(*args, **kwargs)
        inspect(descriptor)
        return descriptor

    def open_io(*args: Any, **kwargs: Any) -> Any:
        stream = original_io(*args, **kwargs)
        inspect(stream.fileno())
        return stream

    patch.setattr(os, "open", open_fd)
    patch.setattr(io, "open", open_io)
    return opened


def _closed(call: Callable[[], object]) -> None:
    before = _descriptors()
    with pytest.raises(Exception, match=r"^SPEC_CHANGED$") as caught:
        call()
    assert_closed(caught.value, "SPEC_CHANGED")
    _assert_descriptors(before)


def _deep_ready(tmp_path: Path) -> tuple[Path, str, str, bytes]:
    root, _head, _body = _ready(tmp_path)
    name, body = "spec/one/two/rules.txt", b"invented specification\n"
    path = root / name
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    git(root, "add", name)
    git(root, "commit", "-qm", "test: deep specification")
    git(root, "commit", "--allow-empty", "-qm", "test: later run")
    return root, git(root, "rev-parse", "HEAD"), name, body


@pytest.mark.parametrize("folder", [None, 0, 1], ids=["C1", "C2-first", "C2-middle"])
def test_link_exchanged_at_open_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: int | None
) -> None:
    root, head, name, body = _deep_ready(tmp_path)
    path = root / name
    target = path if folder is None else root.joinpath(*Path(name).parts[: folder + 1])
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_file = outside / (
        "rules.txt" if folder is None else path.relative_to(target)
    )
    outside_file.parent.mkdir(parents=True, exist_ok=True)
    outside_file.write_bytes(body)
    moved = tmp_path / "moved"

    def change() -> None:
        target.rename(moved)
        target.symlink_to(outside_file if folder is None else outside)

    def install(patch: pytest.MonkeyPatch, _path: Path) -> None:
        spies.append(_outside_spy(patch, outside_file))
        exchanges.append(_exchange(patch, target, change))

    spies: list[list[int]] = []
    exchanges: list[list[bool]] = []
    _at_specification_read(monkeypatch, install)
    _closed(lambda: module.freeze_specs(root, head, (name,)))
    assert exchanges == [[True]]
    assert all(not spy for spy in spies), "outside file was opened"


@contextmanager
def _pipe_limit() -> Iterator[None]:
    def expired(_signal: int, _frame: object) -> None:
        raise AssertionError("specification read blocked on a named pipe")

    previous = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, 1)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def test_pipe_exchanged_at_open_refuses_promptly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _head, _body = _ready(tmp_path)
    path = root / COMMITMENT_PATH

    def change() -> None:
        path.unlink()
        os.mkfifo(path)

    changed = _exchange(monkeypatch, path, change)
    with _pipe_limit():
        _closed(lambda: module._file(root, COMMITMENT_PATH))
    assert changed == [True]


@pytest.mark.parametrize("same", [False, True], ids=["C4-other-bytes", "same-bytes"])
def test_plain_replacement_before_open_is_judged_by_its_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, same: bool
) -> None:
    root, head, _body = _ready(tmp_path)
    path = root / COMMITMENT_PATH
    body = path.read_bytes()
    replacement = tmp_path / "replacement"
    replacement.write_bytes(body if same else body + b"changed")
    exchanges: list[list[bool]] = []

    def install(patch: pytest.MonkeyPatch, path: Path) -> None:
        exchanges.append(_exchange(patch, path, lambda: replacement.replace(path)))

    _at_specification_read(monkeypatch, install)
    if same:
        frozen = module.freeze_specs(root, head, (COMMITMENT_PATH,))
        assert frozen.files[0].sha256 == sha256(body)
    else:
        _closed(lambda: module.freeze_specs(root, head, (COMMITMENT_PATH,)))
    assert exchanges == [[True]]


@pytest.mark.parametrize("replacement_kind", ["file", "pipe"])
def test_replacement_after_open_reads_the_opened_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement_kind: str
) -> None:
    root, _head, _body = _ready(tmp_path)
    path = root / COMMITMENT_PATH
    body = path.read_bytes()

    def change() -> None:
        path.rename(tmp_path / "opened")
        if replacement_kind == "pipe":
            os.mkfifo(path)
        else:
            path.write_bytes(b"different bytes in a new file")

    changed = _exchange(monkeypatch, path, change, after_open=True)
    with _pipe_limit():
        assert module._file(root, COMMITMENT_PATH) == body
    assert changed == [True]


@pytest.mark.parametrize("part", ["root", "first", "middle", "leaf"])
@pytest.mark.parametrize("fault", ["missing", "denied"])
def test_open_failure_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, part: str, fault: str
) -> None:
    root, _head, name, _body = _deep_ready(tmp_path)
    targets = {
        "root": root,
        "first": root / "spec",
        "middle": root / "spec/one",
        "leaf": root / name,
    }
    target = targets[part]
    if fault == "missing":
        target.rename(tmp_path / "removed")
    else:
        original = os.open

        def denied(path: Any, *args: Any, **kwargs: Any) -> int:
            if _absolute(path, kwargs.get("dir_fd")) == target:
                raise PermissionError("invented-private-path: denied")
            return original(path, *args, **kwargs)

        monkeypatch.setattr(os, "open", denied)
    _closed(lambda: module._file(root, name))


def test_descriptor_stat_failure_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _head, _body = _ready(tmp_path)

    def failed(_descriptor: int) -> os.stat_result:
        raise OSError("invented-private-path: descriptor stat failed")

    def read() -> bytes:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fstat", failed)
            return module._file(root, COMMITMENT_PATH)

    _closed(read)


def test_directory_instead_of_file_refuses(tmp_path: Path) -> None:
    root, _head, _body = _ready(tmp_path)
    path = root / COMMITMENT_PATH
    path.unlink()
    path.mkdir()
    _closed(lambda: module._file(root, COMMITMENT_PATH))


def test_a_second_name_of_the_file_refuses_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _head, _body = _ready(tmp_path)
    (tmp_path / "second-name").hardlink_to(root / COMMITMENT_PATH)

    def read(_descriptor: int, _size: int) -> bytes:
        raise AssertionError("the file was read")

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", read)
        _closed(lambda: module._file(root, COMMITMENT_PATH))


def test_read_failure_halfway_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _head, _body = _ready(tmp_path)
    path = root / COMMITMENT_PATH
    path.write_bytes(b"x" * (module.PIECE * 2))
    original = os.read
    pieces: list[bytes] = []

    def read(descriptor: int, size: int) -> bytes:
        if pieces:
            raise OSError("invented-private-path: midway read failure")
        piece = original(descriptor, size)
        pieces.append(piece)
        return piece

    monkeypatch.setattr(os, "read", read)
    _closed(lambda: module._file(root, COMMITMENT_PATH))
    assert pieces and len(pieces[0]) < path.stat().st_size


def test_unchanged_three_folder_tree_matches_commit(tmp_path: Path) -> None:
    root, head, name, body = _deep_ready(tmp_path)
    committed = git(root, "show", head + ":" + name).encode() + b"\n"
    assert module._file(root, name) == body == committed
    assert module.freeze_specs(root, head, (name,)).files[0].sha256 == sha256(committed)


@settings(max_examples=12, deadline=None)
@given(body=st.binary(max_size=32768), depth=st.integers(min_value=0, max_value=5))
def test_generated_plain_file_bytes_are_exact(body: bytes, depth: int) -> None:
    before = _descriptors()
    with tempfile.TemporaryDirectory() as folder:
        root, _head, _body = _ready(Path(folder))
        name = "/".join(["spec"] * depth + ["rules.bin"])
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        assert module._file(root, name) == body
    assert _descriptors() == before
