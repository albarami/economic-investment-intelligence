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
mebibyte with its lines, and one unfinished line, no longer than the longest
line that was written. No whole part is held.
Open handles: the pinned parent chain, the held folder, one handle for each
part whose writer is open, one handle for each part whose reader is open, and
one handle for each part from its making until nothing of it is left, so that
its inode cannot be reused and rows under another name are seen.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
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
# A pipe under the name of a part must not hold the opening up.
_READ_PART = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
_LINE_END = b"\n"
_FORBIDDEN_IN_LINE = (b"\n", b"\r")


class WorkFolderRefusal(Exception):
    """A closed word. No path, part name or line byte stands in it."""

    def __init__(self, reason: str) -> None:
        word = reason if reason in CLOSED else "WORK_IO"
        super().__init__(word)
        self.reason = word


def _tell(error: BaseException) -> None:
    """Say once, beside an earlier error, that something could not be cleared."""
    told = isinstance(error, WorkFolderRefusal) and error.reason == "WORK_CLEANUP"
    if not told and "WORK_CLEANUP" not in getattr(error, "__notes__", ()):
        error.add_note("WORK_CLEANUP")


def _refuse(reason: str, *, noted: bool = False) -> NoReturn:
    """Raise the word alone: an error that the caller is handling names a path."""
    refusal = WorkFolderRefusal(reason)
    if noted:
        _tell(refusal)
    try:
        raise refusal
    except WorkFolderRefusal:
        refusal.__context__ = None
        raise


def _asked[T](call: Callable[[], T], word: str) -> T:
    """Ask the system. Its own error names a path, so only the word goes on."""
    try:
        return call()
    except (OSError, ValueError):
        _refuse(word)


def _tried(call: Callable[[], object]) -> bool:
    """One step of a cleanup: whether it was done. The next one is tried anyway."""
    try:
        return call() is not False
    except OSError:
        return False


def _tried_again(call: Callable[[], object], halted: list[BaseException]) -> bool:
    """One step of the last cleanup. An interruption is kept for the end, and the
    step is taken up once more; every step may be asked twice."""
    for _ in range(2):
        try:
            return _tried(call)
        except BaseException as raised:
            halted.append(raised)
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
    descriptor, word, closed = -1, "WORK_IO", True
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
        closed = _closed(descriptor)
    _refuse(word, noted=not closed)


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
    """After links are followed, refuse a parent that meets an input either way.

    An input that cannot be followed to its end is not known to lie apart.
    """
    here = _asked(partial(parent.resolve, strict=True), "WORK_IO")
    for item in apart_from:
        other = _asked(partial(item.resolve, strict=True), "WORK_IO")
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
    longest: int = 0
    digest: str = ""
    failed: bool = True
    ready: bool = False
    dropped: bool = False
    keeper: int = -1
    hasher: Any = field(default_factory=hashlib.sha256)

    def let_go(self) -> bool:
        """Close both handles. A second call finds nothing to close."""
        writer, self.writer = self.writer, -1
        done = _closed(writer)
        keeper, self.keeper = self.keeper, -1
        return _closed(keeper) and done


class PartWriter:
    """Write one part, one line at a time. A context manager.

    The lines are gathered and written in pieces. The part is whole, and can be
    read, only after the writer was closed without an error. A line that was
    refused ends the part, also when the caller caught the refusal.
    """

    def __init__(self, folder: WorkFolder, part: _Part) -> None:
        self._folder = folder
        self._part = part
        self._waiting = bytearray()
        self._ended = False

    def line(self, text: bytes) -> None:
        """One line without a line end in it."""
        part = self._part
        self._folder._not_released()
        if self._ended or part.failed:
            _refuse("WORK_PART")
        part.failed = True
        if not isinstance(text, (bytes, bytearray)):
            _refuse("WORK_PART")
        if any(mark in text for mark in _FORBIDDEN_IN_LINE):
            _refuse("WORK_PART")
        self._waiting += text
        self._waiting += _LINE_END
        part.lines += 1
        part.longest = max(part.longest, len(text))
        if len(self._waiting) >= BUFFER:
            self._write()
        part.failed = False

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

    def __exit__(
        self, _kind: object, raised: BaseException | None, _trace: object
    ) -> None:
        if self._ended:
            return
        self._ended = True
        part, earlier = self._part, raised
        good = earlier is None and not part.failed
        closed = True
        try:
            if good:
                self._write()
        except BaseException as error:
            earlier = error
            raise
        finally:
            part.failed = True
            descriptor, part.writer = part.writer, -1
            closed = _closed(descriptor)
            if earlier is not None and not closed:
                _tell(earlier)
        if earlier is not None:
            return
        if not good:
            _refuse("WORK_PART", noted=not closed)
        if not closed:
            _refuse("WORK_IO")
        folder = self._folder.descriptor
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
        and stat.S_ISREG(info.st_mode)
        and info.st_size == part.nbytes
        and part.identity is not None
        and name_stands(folder, part.name, part.identity) is True
    )


class WorkFolder:
    """A held work folder. ``descriptor`` is the folder, for KeyLogs."""

    def __init__(self, pin: pinned.Target) -> None:
        self.descriptor = -1
        self._pin = pin
        # Nobody can foresee it. Until the identity is known, whatever stands
        # under this name is told and not removed.
        self._name = secrets.token_hex(16)
        self._identity: tuple[int, int] | None = None
        self._parts: dict[str, _Part] = {}
        self._released = False
        self._result: bool | None = None
        self._halted: list[BaseException] = []
        self._left_open = False

    def _make(self) -> None:
        above, name = self._pin.parent, self._name
        _asked(lambda: os.mkdir(name, FOLDER_MODE, dir_fd=above), "WORK_IO")
        made = _asked(
            lambda: os.stat(name, dir_fd=above, follow_symlinks=False), "WORK_CLEANUP"
        )
        self._identity = identity_of(made)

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
                self._identity is not None
                and name_stands(self._pin.parent, self._name, self._identity) is True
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

        part.keeper = _asked(lambda: os.dup(descriptor), "WORK_IO")

        def proved() -> bool:
            part.identity = identity_of(os.fstat(descriptor))
            os.fchmod(descriptor, PART_MODE)
            info = os.fstat(descriptor)
            return (
                _as_written(folder, descriptor, part)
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
        that, and says nothing of it. A handle that could not be closed there
        is told by release.
        """
        self._alive()
        part = self._parts.get(name)
        if part is None or not part.ready:
            _refuse("WORK_PART")
        folder = self.descriptor
        descriptor = _asked(
            lambda: os.open(name, _READ_PART, dir_fd=folder), "WORK_PART"
        )
        earlier: BaseException | None = None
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
                # Neither a whole line nor the unfinished one is longer than any
                # that was written: a part without its line ends stops here.
                if max(map(len, (*whole, rest))) > part.longest:
                    _refuse("WORK_PART")
                lines += len(whole)
                yield from whole
            told = (part.lines, part.nbytes, part.digest)
            # The hash covers a last line without its end as well.
            if (lines, nbytes, hasher.hexdigest()) != told:
                _refuse("WORK_PART")
            if not _asked(lambda: _the_same(folder, descriptor, part), "WORK_PART"):
                _refuse("WORK_PART")
        except BaseException as raised:
            earlier = raised
            raise
        finally:
            if not _closed(descriptor):
                if earlier is None:
                    _refuse("WORK_IO")
                if isinstance(earlier, GeneratorExit):
                    # Nobody sees this error, so release tells it.
                    self._left_open = True
                _tell(earlier)

    def drop_part(self, name: str) -> None:
        """Unlink one part whose writer is closed, while its name still shows it."""
        self._alive()
        part = self._parts.get(name)
        if part is None or part.dropped or part.writer >= 0:
            _refuse("WORK_PART")
        if not self._part_gone(part):
            _refuse("WORK_CLEANUP")

    def _part_gone(self, part: _Part) -> bool:
        """Unlink the part while its name shows it, then let its handles go.

        True when nothing of it is left on the disk, under no other name either.
        Otherwise the handles stay, and a later attempt asks them again.
        """
        part.ready = False
        folder, held = self.descriptor, max(part.keeper, part.writer)

        def removed() -> bool:
            identity = part.identity or identity_of(os.fstat(held))
            stands = name_stands(folder, part.name, identity)
            if stands:
                os.unlink(part.name, dir_fd=folder)
            return stands is not False

        if not part.dropped:
            gone = _tried(removed)
            part.dropped = _tried(lambda: os.fstat(held).st_nlink == 0) and gone
        return part.dropped and part.let_go()

    def _folder_gone(self) -> bool:
        """An empty folder goes while its name shows it; nothing else ever does.

        True when nothing of ours stands: a folder whose name is free counts
        only if it has no name left anywhere.
        """
        above = self._pin.parent
        if self._identity is None:
            return name_stands(above, self._name, (-1, -1)) is None
        stands = name_stands(above, self._name, self._identity)
        if stands:
            os.rmdir(self._name, dir_fd=above)
        elif stands is None and self.descriptor >= 0:
            return os.fstat(self.descriptor).st_nlink == 0
        return stands is True

    def _let_go(self) -> bool:
        descriptor, self.descriptor = self.descriptor, -1
        return _closed(descriptor)

    def _clean(self) -> bool:
        """Every removal is tried, whatever the one before it did.

        The answer is kept: what stayed behind is told again to whoever asks.
        """
        self._released = True
        if self._result is None:
            parts = list(self._parts.values())
            calls: list[Callable[[], bool]] = [
                *(partial(self._part_gone, part) for part in parts),
                self._folder_gone,
                *(part.let_go for part in parts),
                self._let_go,
            ]
            steps = [_tried_again(call, self._halted) for call in calls]
            self._result = all(steps) and not self._left_open
        return self._result

    def release(self) -> None:
        """Remove what is ours now. A second call gives the same answer.

        An interruption of the cleanup is raised after the last step of it.
        """
        done = self._clean()
        if self._halted:
            halt = self._halted[0]
            self._halted.clear()
            if not done:
                _tell(halt)
            raise halt
        if not done:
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


@contextmanager
def work_folder(
    parent: Path, *, apart_from: Sequence[Path] = ()
) -> Iterator[WorkFolder]:
    """Hold one private folder beneath ``parent``, then remove what is ours.

    An error of the caller comes out as it is; what stayed is told beside it. An
    interruption of the cleanup comes out after the last step, unless there was
    an error before it.
    """
    held: WorkFolder | None = None
    earlier: BaseException | None = None
    place = pinned.root(parent, "WORK_PLACE")
    pin = _asked(place.__enter__, "WORK_PLACE")
    try:
        only_this_user(pin)
        _ask_apart(parent, apart_from)
        # Known from here on, so that the cleanup finds it whatever follows.
        held = WorkFolder(pin)
        held._make()
        held._open()
        yield held
    except BaseException as raised:
        earlier = raised
        raise
    finally:
        done = held is None or held._clean()
        halted = [] if held is None else held._halted
        done = (
            _tried_again(lambda: place.__exit__(None, None, None) or True, halted)
            and done
        )
        if earlier is None and halted:
            earlier = halted[0]
            if not done:
                _tell(earlier)
            raise earlier
        if not done:
            if earlier is None:
                _refuse("WORK_CLEANUP")
            _tell(earlier)
