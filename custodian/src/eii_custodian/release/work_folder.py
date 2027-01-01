"""One private work folder for a step that puts rows or keys on disk.

The parent is pinned with every folder above it. No link is followed. The
folder is made under a name nobody can foresee, held by descriptor, and
removed only while that name still holds what was made. A part is written
once and read whole: lines given out before the end are not yet proved, so a
caller may publish only after the reading has ended.

The boundary, in two sentences: other users of the machine, and a mistake of
a program of ours, are subjects; a hostile program of the same user that acts
between two of our steps is not.

Held in memory: the identity, line count, byte count and SHA-256 of each
finished part; one piece of at most one mebibyte while a part is read; one
unfinished line. No list of lines and no whole part is held. Open handles:
the pinned parent chain, the held folder, one handle for each part whose
writer is open, one handle for each part whose reader is open, and one
handle kept open for each finished part so its inode cannot be reused.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from collections.abc import Iterable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NoReturn

from eii_custodian.release import pinned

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
PIECE = 1024 * 1024
FOLDER_MODE = 0o700
PART_MODE = 0o600
NAME_RULE = re.compile(r"[a-z0-9][a-z0-9._-]*\Z")
_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_NEW_PART = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_PART = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
_LINE_END = b"\n"
_FORBIDDEN_IN_LINE = (b"\n", b"\r")


class WorkFolderRefusal(Exception):
    """A closed word. No path, part name or line byte stands in it."""

    def __init__(self, reason: str) -> None:
        word = reason if reason in CLOSED else "WORK_IO"
        super().__init__(word)
        self.reason = word


def _refuse(reason: str) -> NoReturn:
    raise WorkFolderRefusal(reason)


def identity_of(info: os.stat_result) -> tuple[int, int]:
    """The identity of one opened or named object: device and inode."""
    return info.st_dev, info.st_ino


def name_stands(folder: int, name: str, identity: tuple[int, int]) -> bool | None:
    """True when the name holds what was made, False when it holds another
    thing, None when it holds nothing."""
    try:
        info = os.stat(name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return identity_of(info) == identity


def only_this_user(above: pinned.Target) -> None:
    """Refuse a place where another account could exchange a name.

    The folder that takes the work belongs to this account and nobody else
    may write in it. A folder higher up belongs to this account or to root and
    is open to others only with the sticky bit. Inside a user namespace a
    stranger's folder and root's carry one and the same number, so a folder
    with that number refuses.
    """
    writable = stat.S_IWGRP | stat.S_IWOTH
    keepers = {os.geteuid(), 0}
    try:
        higher = [os.fstat(held) for _parent, _name, held in above.directories]
        last = os.fstat(above.parent)
    except OSError:
        _refuse("WORK_IO")
    closed = last.st_uid == os.geteuid() and not last.st_mode & writable
    if not closed or any(
        info.st_uid not in keepers
        or (info.st_mode & writable and not info.st_mode & stat.S_ISVTX)
        for info in higher
    ):
        _refuse("WORK_PLACE")


def open_made_folder(above: int, name: str) -> tuple[int, tuple[int, int]]:
    """Open a folder just made, and prove it is the one that stands there."""
    descriptor = -1
    try:
        made = os.stat(name, dir_fd=above, follow_symlinks=False)
        descriptor = os.open(name, _FOLDER, dir_fd=above)
        info = os.fstat(descriptor)
        named = os.stat(name, dir_fd=above, follow_symlinks=False)
        identity = identity_of(made)
        if (
            identity == identity_of(info) == identity_of(named)
            and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == FOLDER_MODE
            and not os.listdir(descriptor)
        ):
            given, descriptor = descriptor, -1
            return given, identity
    except OSError:
        _refuse("WORK_IO")
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    _refuse("WORK_LOST")


def make_folder(above: int, name: str) -> tuple[int, tuple[int, int]]:
    """Make one folder, mode 0700, and give its descriptor and its identity.

    The name is looked at right after the folder was made, without following a
    link, and again after the opening: what was made, what is open and what
    stands under the name must be one folder, this user's, closed to others and
    empty. Otherwise the call refuses, and nothing in the folder is touched.
    """
    try:
        os.mkdir(name, FOLDER_MODE, dir_fd=above)
    except OSError:
        _refuse("WORK_IO")
    return open_made_folder(above, name)


def unlink_own_files(files: Iterable[tuple[int, str, tuple[int, int]]]) -> None:
    """Unlink each file, by its held folder, name and identity.

    Whatever else holds the name, or stands beside it, stays as it is.
    """
    for folder, name, identity in files:
        if name_stands(folder, name, identity):
            os.unlink(name, dir_fd=folder)


def remove_own_folders(
    folders: Sequence[tuple[int, str, tuple[int, int]]],
) -> bool:
    """Remove own folders, the inner ones first.

    ``rmdir`` takes an empty folder and nothing else, so what somebody put into
    one stays, and the answer is False.
    """
    for above, name, identity in reversed(folders):
        stands = name_stands(above, name, identity)
        if stands is None:
            continue
        if not stands:
            return False
        try:
            os.rmdir(name, dir_fd=above)
        except OSError:
            return False
    return True


def _resolved(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        _refuse("WORK_IO")


def _inside_or_equal(inner: Path, outer: Path) -> bool:
    return inner == outer or outer in inner.parents


def _ask_apart(parent: Path, apart_from: Sequence[Path]) -> None:
    """After links are followed, refuse a parent that meets an input either way."""
    here = _resolved(parent)
    for item in apart_from:
        other = _resolved(item)
        if _inside_or_equal(here, other) or _inside_or_equal(other, here):
            _refuse("WORK_INSIDE_INPUT")


def _part_name_ok(name: str) -> bool:
    return bool(NAME_RULE.fullmatch(name)) and not name.startswith(".")


@dataclass
class _Part:
    """One part: its kept identity and counts, or the open writer."""

    name: str
    identity: tuple[int, int] | None = None
    lines: int = 0
    nbytes: int = 0
    digest: str = ""
    ready: bool = False
    failed: bool = False
    dropped: bool = False
    writer: int = -1
    keeper: int = -1
    hasher: Any = field(default_factory=hashlib.sha256)


class PartWriter:
    """Write one part, one line at a time. A context manager."""

    def __init__(self, folder: WorkFolder, part: _Part) -> None:
        self._folder = folder
        self._part = part
        self._closed = False

    def line(self, text: bytes) -> None:
        """One line without a line end in it."""
        self._folder._alive()
        if self._closed or self._part.writer < 0:
            _refuse("WORK_PART")
        if not isinstance(text, (bytes, bytearray)):
            _refuse("WORK_PART")
        payload = bytes(text)
        if any(mark in payload for mark in _FORBIDDEN_IN_LINE):
            _refuse("WORK_PART")
        try:
            written = payload + _LINE_END
            view = memoryview(written)
            while view:
                view = view[os.write(self._part.writer, view) :]
        except OSError:
            self._part.failed = True
            _refuse("WORK_IO")
        self._part.lines += 1
        self._part.nbytes += len(written)
        self._part.hasher.update(written)

    def __enter__(self) -> PartWriter:
        self._folder._alive()
        return self

    def __exit__(self, kind: object, *_raised: object) -> None:
        self._closed = True
        descriptor = self._part.writer
        self._part.writer = -1
        close_failed = False
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                close_failed = True
        if kind is not None or close_failed or self._part.failed:
            self._part.failed = True
            self._part.ready = False
            if close_failed and kind is None:
                _refuse("WORK_IO")
            return
        try:
            keeper = os.open(
                self._part.name, _READ_PART, dir_fd=self._folder.descriptor
            )
            info = os.fstat(keeper)
        except OSError:
            self._part.failed = True
            _refuse("WORK_IO")
        if self._part.identity is None or identity_of(info) != self._part.identity:
            os.close(keeper)
            self._part.failed = True
            _refuse("WORK_PART")
        self._part.keeper = keeper
        self._part.digest = self._part.hasher.hexdigest()
        self._part.ready = True


class WorkFolder:
    """A held work folder. ``descriptor`` is the folder, for KeyLogs."""

    def __init__(
        self,
        parent_pin: pinned.Target,
        parent_fd: int,
        name: str,
        descriptor: int,
        identity: tuple[int, int],
        stack: ExitStack,
    ) -> None:
        self.descriptor = descriptor
        self._pin = parent_pin
        self._parent_fd = parent_fd
        self._name = name
        self._identity = identity
        self._stack = stack
        self._parts: dict[str, _Part] = {}
        self._released = False

    def _alive(self) -> None:
        if self._released:
            _refuse("WORK_LOST")
        try:
            self._pin.check()
        except (OSError, ValueError):
            _refuse("WORK_LOST")
        stands = name_stands(self._parent_fd, self._name, self._identity)
        if stands is not True:
            _refuse("WORK_LOST")
        try:
            held = os.fstat(self.descriptor)
        except OSError:
            _refuse("WORK_LOST")
        if identity_of(held) != self._identity:
            _refuse("WORK_LOST")

    def new_part(self, name: str) -> PartWriter:
        """Make one part exclusively, mode 0600 whatever the umask."""
        self._alive()
        if not _part_name_ok(name) or name in self._parts:
            _refuse("WORK_PART")
        descriptor = -1
        try:
            descriptor = os.open(name, _NEW_PART, PART_MODE, dir_fd=self.descriptor)
            os.fchmod(descriptor, PART_MODE)
            info = os.fstat(descriptor)
            named = os.stat(name, dir_fd=self.descriptor, follow_symlinks=False)
            if (
                identity_of(info) != identity_of(named)
                or not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != PART_MODE
            ):
                _refuse("WORK_PART")
        except WorkFolderRefusal:
            if descriptor >= 0:
                os.close(descriptor)
            raise
        except OSError:
            if descriptor >= 0:
                os.close(descriptor)
            _refuse("WORK_IO")
        part = _Part(name=name, identity=identity_of(info), writer=descriptor)
        self._parts[name] = part
        return PartWriter(self, part)

    def read_part(self, name: str) -> Iterator[bytes]:
        """The lines, in their order.

        The part is opened by the held folder without following a link.
        Identity and size are compared first; the lines are handed out while
        the count and the hash are kept. At the end all are compared. Lines
        given out before the end are not yet proved, so a caller may publish
        only after the reading has ended. A reader that was stopped before the
        end leaves the part as not proved; release does not hide that, and
        says nothing of it.
        """
        self._alive()
        part = self._parts.get(name)
        if part is None or not part.ready or part.failed or part.dropped:
            _refuse("WORK_PART")
        if part.identity is None:
            _refuse("WORK_PART")
        descriptor = -1
        try:
            descriptor = os.open(name, _READ_PART, dir_fd=self.descriptor)
            info = os.fstat(descriptor)
            named = os.stat(name, dir_fd=self.descriptor, follow_symlinks=False)
            if (
                identity_of(info) != part.identity
                or identity_of(named) != part.identity
                or info.st_size != part.nbytes
            ):
                _refuse("WORK_PART")
            yield from self._lines_of(descriptor, part)
        except WorkFolderRefusal:
            raise
        except OSError:
            _refuse("WORK_PART")
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    def _count_hash(self, descriptor: int) -> tuple[int, int, str, bytes]:
        """Count lines and bytes and hash from the current place. One piece."""
        hasher = hashlib.sha256()
        lines = 0
        nbytes = 0
        pending = b""
        while True:
            piece = os.read(descriptor, PIECE)
            if not piece:
                break
            hasher.update(piece)
            nbytes += len(piece)
            pending += piece
            while True:
                cut = pending.find(_LINE_END)
                if cut < 0:
                    break
                pending = pending[cut + 1 :]
                lines += 1
        return lines, nbytes, hasher.hexdigest(), pending

    def _prove_part(self, descriptor: int, part: _Part) -> None:
        """Compare identity, size, line count, byte count and hash now."""
        try:
            os.lseek(descriptor, 0, os.SEEK_SET)
            lines, nbytes, digest, pending = self._count_hash(descriptor)
            info = os.fstat(descriptor)
            named = os.stat(part.name, dir_fd=self.descriptor, follow_symlinks=False)
        except OSError:
            _refuse("WORK_PART")
        if pending:
            _refuse("WORK_PART")
        if (
            identity_of(info) != part.identity
            or identity_of(named) != part.identity
            or nbytes != part.nbytes
            or info.st_size != part.nbytes
            or lines != part.lines
            or digest != part.digest
        ):
            _refuse("WORK_PART")

    def _lines_of(self, descriptor: int, part: _Part) -> Iterator[bytes]:
        hasher = hashlib.sha256()
        lines = 0
        nbytes = 0
        pending = b""
        while True:
            piece = os.read(descriptor, PIECE)
            if not piece:
                break
            hasher.update(piece)
            nbytes += len(piece)
            pending += piece
            while True:
                cut = pending.find(_LINE_END)
                if cut < 0:
                    break
                line, pending = pending[:cut], pending[cut + 1 :]
                lines += 1
                yield line
        if pending:
            _refuse("WORK_PART")
        try:
            info = os.fstat(descriptor)
            named = os.stat(part.name, dir_fd=self.descriptor, follow_symlinks=False)
        except OSError:
            _refuse("WORK_PART")
        if (
            identity_of(info) != part.identity
            or identity_of(named) != part.identity
            or nbytes != part.nbytes
            or info.st_size != part.nbytes
            or lines != part.lines
            or hasher.hexdigest() != part.digest
        ):
            _refuse("WORK_PART")
        self._prove_part(descriptor, part)

    def drop_part(self, name: str) -> None:
        """Unlink one finished part while its name still shows its identity."""
        self._alive()
        part = self._parts.get(name)
        if part is None or part.dropped or part.identity is None:
            _refuse("WORK_PART")
        if part.writer >= 0:
            _refuse("WORK_PART")
        stands = name_stands(self.descriptor, name, part.identity)
        if stands is not True:
            _refuse("WORK_CLEANUP")
        try:
            os.unlink(name, dir_fd=self.descriptor)
        except OSError:
            _refuse("WORK_CLEANUP")
        if part.keeper >= 0:
            try:
                os.close(part.keeper)
            except OSError:
                _refuse("WORK_IO")
            part.keeper = -1
        part.dropped = True
        part.ready = False

    def release(self) -> None:
        """Remove what is ours now. A second call does nothing."""
        if self._released:
            return
        self._released = True
        failed = False
        leftover = False
        folder_stands = False
        try:
            folder_stands = (
                name_stands(self._parent_fd, self._name, self._identity) is True
            )
        except OSError:
            failed = True
        if self.descriptor >= 0:
            for part in self._parts.values():
                if part.writer >= 0:
                    try:
                        os.close(part.writer)
                    except OSError:
                        failed = True
                    part.writer = -1
                if part.keeper >= 0:
                    try:
                        os.close(part.keeper)
                    except OSError:
                        failed = True
                    part.keeper = -1
                if not folder_stands:
                    continue
                if part.identity is None or part.dropped:
                    continue
                try:
                    stands = name_stands(self.descriptor, part.name, part.identity)
                except OSError:
                    failed = True
                    continue
                if stands is True:
                    try:
                        os.unlink(part.name, dir_fd=self.descriptor)
                    except OSError:
                        failed = True
                elif stands is False:
                    failed = True
            try:
                names = os.listdir(self.descriptor)
            except OSError:
                names = []
                failed = True
            if names:
                leftover = True
        folder_failed = False
        try:
            stands = name_stands(self._parent_fd, self._name, self._identity)
        except OSError:
            stands = False
            folder_failed = True
        if stands is True and not leftover:
            try:
                os.rmdir(self._name, dir_fd=self._parent_fd)
            except OSError:
                folder_failed = True
        elif stands is False:
            folder_failed = True
        elif leftover:
            folder_failed = True
        if self.descriptor >= 0:
            try:
                os.close(self.descriptor)
            except OSError:
                failed = True
            self.descriptor = -1
        try:
            self._stack.close()
        except OSError:
            failed = True
        if failed or folder_failed:
            _refuse("WORK_CLEANUP")


def _pin_parent(parent: Path, stack: ExitStack) -> pinned.Target:
    try:
        held = stack.enter_context(pinned.root(parent, "WORK_PLACE"))
    except FileNotFoundError:
        _refuse("WORK_PLACE")
    except (OSError, ValueError):
        _refuse("WORK_PLACE")
    only_this_user(held)
    return held


def _abandon_made(parent_fd: int, name: str, identity: tuple[int, int]) -> None:
    """After a failed opening: remove the folder only while it is still ours."""
    try:
        if name_stands(parent_fd, name, identity) is True:
            os.rmdir(name, dir_fd=parent_fd)
    except OSError:
        _refuse("WORK_CLEANUP")


@contextmanager
def work_folder(
    parent: Path, *, apart_from: Sequence[Path] = ()
) -> Iterator[WorkFolder]:
    """Hold one private folder beneath ``parent``, then remove what is ours."""
    stack = ExitStack()
    held: WorkFolder | None = None
    try:
        pin = _pin_parent(parent, stack)
        _ask_apart(parent, apart_from)
        name = secrets.token_hex(16)
        try:
            os.mkdir(name, FOLDER_MODE, dir_fd=pin.parent)
            made = os.stat(name, dir_fd=pin.parent, follow_symlinks=False)
        except OSError:
            _refuse("WORK_IO")
        identity = identity_of(made)
        held = WorkFolder(pin, pin.parent, name, -1, identity, stack)
        try:
            descriptor, proved = open_made_folder(pin.parent, name)
        except WorkFolderRefusal:
            try:
                _abandon_made(pin.parent, name, identity)
            except WorkFolderRefusal:
                pass
            raise
        if proved != identity:
            os.close(descriptor)
            _abandon_made(pin.parent, name, identity)
            _refuse("WORK_LOST")
        held.descriptor = descriptor
        held._identity = proved
    except BaseException:
        if held is not None and not held._released:
            try:
                held.release()
            except WorkFolderRefusal:
                pass
        else:
            try:
                stack.close()
            except OSError:
                pass
        raise
    error: BaseException | None = None
    if held is None:
        _refuse("WORK_IO")
    try:
        yield held
    except BaseException as raised:
        error = raised
        raise
    finally:
        if held is not None and not held._released:
            try:
                held.release()
            except WorkFolderRefusal as cleanup:
                if error is None:
                    raise
                try:
                    error.add_note(cleanup.reason)
                except BaseException:
                    pass
