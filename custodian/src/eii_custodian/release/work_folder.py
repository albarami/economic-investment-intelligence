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
finished part; for each open writer the lines that wait to be written, at
most one buffer and one line; for each open reader one piece of at most one
mebibyte with its lines, and one unfinished line. No whole part is held.
Open handles: the pinned parent chain, the held folder, one handle for each
part whose writer is open, one handle for each part whose reader is open, and
one handle kept open for each finished part so its inode cannot be reused.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from collections.abc import Callable, Iterable, Iterator, Sequence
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
BUFFER = 64 * 1024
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


def _asked[T](call: Callable[[], T], word: str) -> T:
    """Ask the system. Its own error names a path, so only the word goes on."""
    try:
        return call()
    except (OSError, ValueError):
        # The refusal is raised below, outside the handler: it keeps no context.
        pass
    _refuse(word)


def _tried(call: Callable[[], object]) -> bool:
    """One step of a cleanup: whether it was done. The next one is tried anyway."""
    try:
        return call() is not False
    except OSError:
        return False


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
    higher, last = _asked(
        lambda: (
            [os.fstat(held) for _parent, _name, held in above.directories],
            os.fstat(above.parent),
        ),
        "WORK_IO",
    )
    closed = last.st_uid == os.geteuid() and not last.st_mode & writable
    if not closed or any(
        info.st_uid not in keepers
        or (info.st_mode & writable and not info.st_mode & stat.S_ISVTX)
        for info in higher
    ):
        _refuse("WORK_PLACE")


def open_made_folder(above: int, name: str) -> tuple[int, tuple[int, int]]:
    """Open a folder just made, and prove it is the one that stands there."""
    descriptor, word = -1, "WORK_IO"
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
        word = "WORK_LOST"
    except OSError:
        pass
    finally:
        _closed(descriptor)
    _refuse(word)


def make_folder(above: int, name: str) -> tuple[int, tuple[int, int]]:
    """Make one folder, mode 0700, and give its descriptor and its identity.

    The name is looked at right after the folder was made, without following a
    link, and again after the opening: what was made, what is open and what
    stands under the name must be one folder, this user's, closed to others and
    empty. Otherwise the call refuses, and nothing in the folder is touched.
    """
    _asked(lambda: os.mkdir(name, FOLDER_MODE, dir_fd=above), "WORK_IO")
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


def _closed(descriptor: int) -> bool:
    return descriptor < 0 or _tried(lambda: os.close(descriptor))


def _inside_or_equal(inner: Path, outer: Path) -> bool:
    return inner == outer or outer in inner.parents


def _ask_apart(parent: Path, apart_from: Sequence[Path]) -> None:
    """After links are followed, refuse a parent that meets an input either way."""
    here = _asked(parent.resolve, "WORK_IO")
    for item in apart_from:
        other = _asked(item.resolve, "WORK_IO")
        if _inside_or_equal(here, other) or _inside_or_equal(other, here):
            _refuse("WORK_INSIDE_INPUT")


def _part_name_ok(name: str) -> bool:
    return bool(NAME_RULE.fullmatch(name)) and not name.startswith(".")


@dataclass(repr=False)
class _Part:
    """One part: what was made and written, and the handles held on it."""

    name: str
    writer: int
    identity: tuple[int, int] | None = None
    lines: int = 0
    nbytes: int = 0
    digest: str = ""
    failed: bool = True
    ready: bool = False
    dropped: bool = False
    keeper: int = -1
    hasher: Any = field(default_factory=hashlib.sha256)


class PartWriter:
    """Write one part, one line at a time. A context manager.

    The lines are gathered and written in pieces. The part is whole, and can be
    read, only after the writer was closed without an error.
    """

    def __init__(self, folder: WorkFolder, part: _Part) -> None:
        self._folder = folder
        self._part = part
        self._waiting = bytearray()
        self._ended = False

    def line(self, text: bytes) -> None:
        """One line without a line end in it."""
        self._folder._not_released()
        if self._ended or self._part.failed:
            _refuse("WORK_PART")
        if not isinstance(text, (bytes, bytearray)):
            _refuse("WORK_PART")
        if any(mark in text for mark in _FORBIDDEN_IN_LINE):
            _refuse("WORK_PART")
        self._waiting += text
        self._waiting += _LINE_END
        self._part.lines += 1
        if len(self._waiting) >= BUFFER:
            self._write()

    def _write(self) -> None:
        """Write what waits. The part has failed until all of it is written."""
        part, waiting = self._part, bytes(self._waiting)
        part.failed = True
        self._folder._alive()
        _asked(lambda: _write_all(part.writer, waiting), "WORK_IO")
        part.hasher.update(waiting)
        part.nbytes += len(waiting)
        self._waiting.clear()
        part.failed = False

    def __enter__(self) -> PartWriter:
        self._folder._alive()
        return self

    def __exit__(self, kind: object, *_raised: object) -> None:
        if self._ended:
            return
        self._ended = True
        part = self._part
        good = kind is None and not part.failed
        try:
            if good:
                self._write()
        finally:
            part.failed = True
            descriptor, part.writer = part.writer, -1
            closed = _closed(descriptor)
        if kind is not None:
            return
        if not good:
            _refuse("WORK_PART")
        if not closed:
            _refuse("WORK_IO")
        folder = self._folder.descriptor
        part.keeper = _asked(
            lambda: os.open(part.name, _READ_PART, dir_fd=folder), "WORK_IO"
        )
        if not _asked(lambda: _as_written(folder, part.keeper, part), "WORK_IO"):
            _refuse("WORK_PART")
        part.digest = part.hasher.hexdigest()
        part.failed = False
        part.ready = True


def _write_all(descriptor: int, text: bytes) -> None:
    view = memoryview(text)
    while view:
        view = view[os.write(descriptor, view) :]


def _as_written(folder: int, descriptor: int, part: _Part) -> bool:
    """What is open and what stands under the name is the part, in its size."""
    info = os.fstat(descriptor)
    return (
        identity_of(info) == part.identity
        and info.st_size == part.nbytes
        and part.identity is not None
        and name_stands(folder, part.name, part.identity) is True
    )


class WorkFolder:
    """A held work folder. ``descriptor`` is the folder, for KeyLogs."""

    def __init__(
        self, pin: pinned.Target, name: str, identity: tuple[int, int]
    ) -> None:
        self.descriptor = -1
        self._pin = pin
        self._name = name
        self._identity = identity
        self._parts: dict[str, _Part] = {}
        self._released = False
        self._cleaned = False

    def _open(self) -> None:
        self.descriptor, proved = open_made_folder(self._pin.parent, self._name)
        if proved != self._identity:
            _refuse("WORK_LOST")

    def _not_released(self) -> None:
        if self._released:
            _refuse("WORK_LOST")

    def _alive(self) -> None:
        """The folder and every folder above it still stand under their names."""
        self._not_released()

        def stands() -> bool:
            self._pin.check()
            return (
                name_stands(self._pin.parent, self._name, self._identity) is True
                and identity_of(os.fstat(self.descriptor)) == self._identity
            )

        if not _asked(stands, "WORK_LOST"):
            _refuse("WORK_LOST")

    def new_part(self, name: str) -> PartWriter:
        """Make one part exclusively, mode 0600 whatever the umask."""
        self._alive()
        if not _part_name_ok(name) or name in self._parts:
            _refuse("WORK_PART")
        folder = self.descriptor
        descriptor = _asked(
            lambda: os.open(name, _NEW_PART, PART_MODE, dir_fd=folder), "WORK_IO"
        )
        # Known from here on, so that the cleanup finds it whatever follows.
        part = self._parts[name] = _Part(name, descriptor)

        def proved() -> bool:
            part.identity = identity_of(os.fstat(descriptor))
            os.fchmod(descriptor, PART_MODE)
            info = os.fstat(descriptor)
            return (
                _as_written(folder, descriptor, part)
                and stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and stat.S_IMODE(info.st_mode) == PART_MODE
            )

        if not _asked(proved, "WORK_IO"):
            _refuse("WORK_PART")
        part.failed = False
        return PartWriter(self, part)

    def read_part(self, name: str) -> Iterator[bytes]:
        """The lines, in their order.

        The part is opened by the held folder without following a link.
        Identity and size are compared first; the lines are handed out while
        the count and the hash are kept. At the end all are compared, and the
        part is hashed once more, so that a change behind the reader is seen
        too. Lines given out before the end are not yet proved, so a caller may
        publish only after the reading has ended. A reader that was stopped
        before the end leaves the part as not proved; release does not hide
        that, and says nothing of it.
        """
        self._alive()
        part = self._parts.get(name)
        if part is None or not part.ready:
            _refuse("WORK_PART")
        folder = self.descriptor
        descriptor = _asked(
            lambda: os.open(name, _READ_PART, dir_fd=folder), "WORK_PART"
        )
        try:
            if not _asked(lambda: _as_written(folder, descriptor, part), "WORK_PART"):
                _refuse("WORK_PART")
            hasher = hashlib.sha256()
            lines = nbytes = 0
            rest = b""
            while piece := _asked(lambda: os.read(descriptor, PIECE), "WORK_PART"):
                hasher.update(piece)
                nbytes += len(piece)
                if nbytes > part.nbytes:
                    _refuse("WORK_PART")
                *whole, rest = (rest + piece).split(_LINE_END)
                lines += len(whole)
                yield from whole
            told = (part.lines, part.nbytes, part.digest)
            # The hash covers a last line without its end as well.
            if (lines, nbytes, hasher.hexdigest()) != told:
                _refuse("WORK_PART")
            if not _asked(lambda: _the_same(folder, descriptor, part), "WORK_PART"):
                _refuse("WORK_PART")
        finally:
            _closed(descriptor)

    def drop_part(self, name: str) -> None:
        """Unlink one part whose writer is closed, while its name still shows it."""
        self._alive()
        part = self._parts.get(name)
        if part is None or part.dropped or part.writer >= 0:
            _refuse("WORK_PART")
        if not self._part_gone(part):
            _refuse("WORK_CLEANUP")

    def _part_gone(self, part: _Part) -> bool:
        """Unlink the part while its name shows it, and let its handles go.

        True when nothing of it is left on the disk, under no other name either.
        """
        if part.dropped:
            return True
        part.ready = False
        identity, folder = part.identity, self.descriptor
        held = part.keeper if part.keeper >= 0 else part.writer

        def removed() -> bool:
            if identity is None:
                return False
            stands = name_stands(folder, part.name, identity)
            if stands:
                os.unlink(part.name, dir_fd=folder)
            return stands is not False

        gone = _tried(removed)
        if held >= 0:
            gone = _tried(lambda: os.fstat(held).st_nlink == 0) and gone
        part.dropped = gone
        (writer, part.writer), (keeper, part.keeper) = (
            (part.writer, -1),
            (part.keeper, -1),
        )
        return all([_closed(writer), _closed(keeper), gone])

    def _folder_gone(self) -> bool:
        """An empty folder goes while its name shows it; nothing else ever does."""
        above = self._pin.parent
        if name_stands(above, self._name, self._identity) is not True:
            return False
        os.rmdir(self._name, dir_fd=above)
        return True

    def _clean(self) -> bool:
        """Every removal is tried, whatever the one before it did."""
        self._released = True
        if self._cleaned:
            return True
        steps = [self._part_gone(part) for part in self._parts.values()]
        steps.append(_tried(self._folder_gone))
        descriptor, self.descriptor = self.descriptor, -1
        steps.append(_closed(descriptor))
        self._cleaned = True
        return all(steps)

    def release(self) -> None:
        """Remove what is ours now. A second call does nothing."""
        if not self._clean():
            _refuse("WORK_CLEANUP")


def _the_same(folder: int, descriptor: int, part: _Part) -> bool:
    """The whole part once more, from its first byte."""
    hasher = hashlib.sha256()
    os.lseek(descriptor, 0, os.SEEK_SET)
    left = part.nbytes
    while left > 0 and (piece := os.read(descriptor, min(PIECE, left))):
        hasher.update(piece)
        left -= len(piece)
    return hasher.hexdigest() == part.digest and _as_written(folder, descriptor, part)


def _make_named(pin: pinned.Target) -> WorkFolder:
    """A new folder under a name nobody can foresee, known to its cleanup."""
    name = secrets.token_hex(16)
    _asked(lambda: os.mkdir(name, FOLDER_MODE, dir_fd=pin.parent), "WORK_IO")
    # Without its identity an empty folder stays, and the word says so.
    made = _asked(
        lambda: os.stat(name, dir_fd=pin.parent, follow_symlinks=False),
        "WORK_CLEANUP",
    )
    return WorkFolder(pin, name, identity_of(made))


@contextmanager
def work_folder(
    parent: Path, *, apart_from: Sequence[Path] = ()
) -> Iterator[WorkFolder]:
    """Hold one private folder beneath ``parent``, then remove what is ours."""
    held: WorkFolder | None = None
    earlier: BaseException | None = None
    with ExitStack() as stack:
        pin = _asked(
            lambda: stack.enter_context(pinned.root(parent, "WORK_PLACE")),
            "WORK_PLACE",
        )
        only_this_user(pin)
        _ask_apart(parent, apart_from)
        try:
            held = _make_named(pin)
            held._open()
            yield held
        except BaseException as raised:
            earlier = raised
            raise
        finally:
            if held is not None and not held._clean():
                if earlier is None:
                    _refuse("WORK_CLEANUP")
                # That error comes out as it is; what stayed is told beside it.
                earlier.add_note("WORK_CLEANUP")
