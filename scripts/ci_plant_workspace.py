"""Per-checkout plant scratch leases on Linux.

Only this private namespace is considered. The inode tag survives partial
removal, including a crash just before the final rmdir. Legacy scratch
folders and ambiguous evidence are never candidates.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import secrets
import select
import stat
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TextIO

TAG = "user.eii.plants.v1"
RUN = re.compile(r"run-([1-9][0-9]{0,9})-([0-9]{1,12})-[a-f0-9]{32}")
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _private(fd: int) -> bool:
    info = os.fstat(fd)
    return info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700


def _identity(parent: int, path: Path, fd: int) -> bytes:
    base, run = os.fstat(parent), os.fstat(fd)
    token = f"{base.st_dev}:{base.st_ino}:{run.st_dev}:{run.st_ino}:".encode()
    return token + hashlib.sha256(os.fsencode(path)).digest()


def tag_child(path: Path) -> None:
    """Register the exact disposable directory before writing any payload."""
    parent = os.open(path.parent, DIRECTORY)
    try:
        fd = os.open(path.name, DIRECTORY, dir_fd=parent)
        try:
            os.setxattr(fd, TAG, _identity(parent, path, fd), os.XATTR_CREATE)
        finally:
            os.close(fd)
    finally:
        os.close(parent)


class ScratchError(OSError):
    """An ambiguous workspace must be preserved for review."""


class CaseHeld(ScratchError):
    """The failing case has already been identified."""


def _predates(entry: Path, born: int) -> bool:
    """Only excuse an inaccessible process provably older than this run."""
    # The command name can contain spaces and parentheses. Start time is
    # field 22, counted in clock ticks since boot. A tie stays unresolved.
    fields = (entry / "stat").read_bytes().rsplit(b")", 1)[-1].split()
    return (
        len(fields) > 19
        and fields[19].isdigit()
        and int(fields[19]) < born * os.sysconf("SC_CLK_TCK")
    )


def _exited(pid: int) -> bool:
    """A procfs permission error can coincide with exit. Require kernel proof."""
    try:
        fd = os.pidfd_open(pid)
    except ProcessLookupError:
        return True
    try:
        poller = select.poll()
        poller.register(fd, select.POLLIN)
        return any(events & select.POLLIN for _, events in poller.poll(100))
    finally:
        os.close(fd)


def _unused(path: Path, born: int, own: int) -> bool:
    """A checker can remain active after its parent dies or times out."""
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            if (entry / "cwd").readlink().is_relative_to(path):
                return False
            with (entry / "maps").open("rb") as maps:
                target = os.fsencode(path) + b"/"
                if any(target in row for row in maps):
                    return False
            for item in (entry / "fd").iterdir():
                if entry.name == str(os.getpid()) and item.name == str(own):
                    continue
                try:
                    if item.readlink().is_relative_to(path):
                        return False
                except FileNotFoundError:
                    continue  # Descriptor closed during the snapshot.
        except PermissionError:
            try:
                if _predates(entry, born):
                    continue
            except OSError:
                pass  # Only a confirmed exit can now excuse the unreadable task.
            if not _exited(int(entry.name)):
                raise
        except (FileNotFoundError, ProcessLookupError):
            continue  # Process exited during the snapshot.
    return True


def _mounted(path: Path) -> bool:
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), line.split()[4])
        if Path(point).is_relative_to(path):
            return True
    return False


def _same(parent: int, name: str, fd: int) -> None:
    current = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if not os.path.samestat(os.fstat(fd), current):
        raise ScratchError("replaced scratch directory")


def _owned(parent: int, path: Path, fd: int) -> None:
    _same(parent, path.name, fd)
    if (
        not _private(fd)
        or not os.path.samestat(os.fstat(fd), path.lstat())
        or os.getxattr(fd, TAG) != _identity(parent, path, fd)
    ):
        raise ScratchError("unrecognized scratch directory")


def _mount_id(fd: int) -> str:
    for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines():
        if line.startswith("mnt_id:"):
            return line
    raise ScratchError("unknown mount")


def _empty(fd: int, mount: str) -> None:
    """Descend only through pinned descriptors on the same mount."""
    with os.scandir(fd) as entries:
        for entry in entries:
            if not entry.is_dir(follow_symlinks=False):
                os.unlink(entry.name, dir_fd=fd)
                continue
            child = os.open(entry.name, DIRECTORY, dir_fd=fd)
            try:
                if entry.inode() != os.fstat(child).st_ino or _mount_id(child) != mount:
                    raise ScratchError("unexpected scratch tree")
                _empty(child, mount)
                _same(fd, entry.name, child)
                os.rmdir(entry.name, dir_fd=fd)
            finally:
                os.close(child)


def _idle(path: Path, run: str, fd: int) -> None:
    match = RUN.fullmatch(run)
    if not match or not _unused(path, int(match[2]), fd) or _mounted(path):
        raise ScratchError("busy or mounted scratch directory")


def _remove(parent: int, path: Path, fd: int) -> None:
    _idle(path, path.parent.name, fd)
    _owned(parent, path, fd)
    mount = _mount_id(parent)
    if _mount_id(fd) != mount:
        raise ScratchError("different scratch mount")
    _empty(fd, mount)
    _owned(parent, path, fd)
    os.rmdir(path.name, dir_fd=parent)


@contextmanager
def case_directory(run: Path) -> Iterator[Path]:
    """Keep the original case descriptor open throughout the check."""
    parent = os.open(run, DIRECTORY)
    try:
        path = run / f"case-{secrets.token_hex(8)}"
        os.mkdir(path.name, mode=0o700, dir_fd=parent)
        fd = os.open(path.name, DIRECTORY, dir_fd=parent)
        try:
            os.setxattr(fd, TAG, _identity(parent, path, fd), os.XATTR_CREATE)
            try:
                yield path
            finally:
                try:
                    _remove(parent, path, fd)
                except OSError as exc:
                    raise CaseHeld(
                        f"case held for review {run.name}/{path.name}"
                    ) from exc
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def _release(base: Path, parent: int, name: str, fd: int) -> None:
    """Release a completed or abandoned run through the same checked path."""
    path = base / name
    _owned(parent, path, fd)
    _idle(path, name, fd)
    children = os.listdir(fd)
    if any(
        child != "config" and not re.fullmatch(r"case-[a-f0-9]{16}", child)
        for child in children
    ):
        raise ScratchError("unknown scratch contents")
    # Validate all children before touching any of them. Never re-open a checked name.
    with ExitStack() as handles:
        pinned = {}
        for child in children:
            sub = os.open(child, DIRECTORY, dir_fd=fd)
            handles.callback(os.close, sub)
            _owned(fd, path / child, sub)
            pinned[child] = sub
        for child, sub in pinned.items():
            _remove(fd, path / child, sub)
    _owned(parent, path, fd)
    os.rmdir(name, dir_fd=parent)


def _recover(base: Path, parent: int) -> list[tuple[Path, str]]:
    held = []
    for name in os.listdir(parent):
        match = RUN.fullmatch(name)
        if not match or Path("/proc", match[1]).exists():
            continue
        try:
            fd = os.open(name, DIRECTORY, dir_fd=parent)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                _release(base, parent, name, fd)
            finally:
                os.close(fd)
        except OSError as error:
            reason = type(error).__name__
            if isinstance(error, ScratchError):
                reason += f": {error}"
            elif error.errno is not None:
                reason += f": {os.strerror(error.errno)}"
            held.append((base / name, reason))
    return held


@contextmanager
def workspace(root: Path, err: TextIO | None = None) -> Iterator[Path]:
    """Recover interrupted copies before allocating a fresh isolated run."""
    digest = hashlib.sha256(os.fsencode(root.resolve())).hexdigest()[:24]
    base = Path(tempfile.gettempdir()) / f"eii-plants-{os.getuid()}-{digest}"
    if not base.is_absolute() or base != base.resolve():
        raise OSError("plant scratch must use a direct temporary path")
    base.mkdir(mode=0o700, exist_ok=True)
    parent = os.open(base, DIRECTORY)
    try:
        if not _private(parent):
            raise OSError("plant scratch directory is not private")
        for path, reason in _recover(base, parent):
            print(
                f"plant scratch held {base.name}/{path.name} ({reason})",
                file=sys.stderr if err is None else err,
            )
        born = int(time.clock_gettime(time.CLOCK_BOOTTIME))
        name = f"run-{os.getpid()}-{born}-{secrets.token_hex(16)}"
        os.mkdir(name, mode=0o700, dir_fd=parent)
        fd = os.open(name, DIRECTORY, dir_fd=parent)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            os.setxattr(fd, TAG, _identity(parent, base / name, fd), os.XATTR_CREATE)
            try:
                try:
                    yield base / name
                except ScratchError:
                    raise  # Never retry an uncertain removal in the same attempt.
                except BaseException:
                    _release(base, parent, name, fd)
                    raise
                else:
                    _release(base, parent, name, fd)
            except CaseHeld:
                raise
            except OSError as exc:
                raise ScratchError(f"run held {base.name}/{name}") from exc
        finally:
            os.close(fd)
    finally:
        os.close(parent)
