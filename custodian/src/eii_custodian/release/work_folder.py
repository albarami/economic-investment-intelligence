"""One private work folder for a step that puts rows or keys on disk.

The parent is pinned with every folder above it. No link is followed. The
folder is made under a name nobody can foresee, held by descriptor, and
removed only while that name still holds what was made. A part is written
once and read whole: lines given out before the end are not yet proved, so a
caller may publish only after the reading has ended.

The boundary, in two sentences: other users of the machine, and a mistake of
a program of ours, are subjects; a hostile program of the same user that acts
between two of our steps is not.

Its callers are steps of our own world build, each in one process of its own and
read before use. An interruption ends such a step: what stayed is told beside it,
and the run that started the step hands on a closed word and none of its text.

Held in memory: the identity, line count, byte count and SHA-256 of each
finished part. Let L be the longest line with its end. An open writer holds the
lines that wait, less than one buffer and L, and a second copy of them while it
writes. An open reader holds one piece of at most one mebibyte, one unfinished
line of less than L, both once more joined together, and the line it gives out:
at most two pieces and three times L. No whole part and no list of lines is held.
Open handles: the pinned parent chain, the held folder and the one that is lent
for its key logs, one handle for each
open writer, one handle for each open reader (a part may have several), and
one handle for each part from its making until nothing of it is left, so that
its inode cannot be reused and rows under another name are seen. Each of them is
written down before it is opened, so an interruption in between is told; one
that comes while the chain above is pinned is always told, as nobody knows. The
release closes them all; a reader that is still held then gives no further line.

An input is known by its path after links and by what it is, its device and
inode, so a second mount of the same folder is seen. A second mount of a
folder that lies deeper in an input is not: its path and its folders above say
nothing of that input.
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import os
import re
import secrets
import stat
import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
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


class _Single:
    """A thing that stands once. A copy would end or finish it a second time."""

    __slots__ = ()

    def __reduce_ex__(self, _protocol: object) -> NoReturn:
        _refuse("WORK_IO")


class _Handle(_Single):
    """One descriptor of ours. It is opened once and asked to close once.

    An opening or a close that was interrupted, and a close that failed, are not
    confirmed, and the answer stays False: nobody knows whether a file is open,
    and the number may belong to another one by then, so it is never closed a
    second time.
    """

    __slots__ = ("_sure", "number")

    def __init__(self) -> None:
        self.number = -1
        self._sure = True

    def take(self, opening: Callable[[], int]) -> int:
        """Open and hold. Only an opening that failed for sure leaves nothing."""
        self._sure = False
        try:
            self.number = opening()
        except (OSError, ValueError):
            self._sure = True
            raise
        self._sure = True
        return self.number

    def let_go(self) -> bool:
        """True when nothing of it is open. A second call gives the same answer."""
        number = self.number
        if number >= 0:
            self._sure = False
            self.number = -1
            if _closed(number):
                self._sure = True
        return self._sure

    def let_go_beside(self, earlier: BaseException | None) -> bool:
        """The same beside an earlier error, which an interruption never replaces.

        A reader that its caller closes has no error: there the interruption is first.
        """
        try:
            closed = self.let_go()
        except BaseException as halt:
            if earlier is None or isinstance(earlier, GeneratorExit):
                _tell(halt)
                raise
            closed = False
        if earlier is not None and not closed:
            _tell(earlier)
        return closed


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


def _one_opening(ours: int, other: int) -> bool:
    """Whether two numbers on one folder stand for one and the same opening.

    Device and inode say only that it is the same folder. A lock belongs to the
    opening: the second number takes it again when it is a copy of the first, and
    is refused when the folder was opened anew. That our own number cannot take
    the lock is an error, for then nothing is known.
    """
    fcntl.flock(ours, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def only_this_user(above: pinned.Target, *, from_root: bool = False) -> None:
    """Refuse a place where another account could exchange a name.

    The folder that takes the work belongs to this account and nobody else
    may write in it. A folder higher up belongs to this account or to root and
    is open to others only with the sticky bit. Inside a user namespace a
    stranger's folder and root's carry one and the same number, so a folder
    with that number refuses. ``from_root`` asks the same of ``/`` itself.
    """
    writable = stat.S_IWGRP | stat.S_IWOTH
    keepers = {os.geteuid(), 0}
    higher, last = _asked(
        lambda: (
            [
                os.fstat(held)
                for held in (
                    *(parent for parent, _, _ in above.directories[:1] if from_root),
                    *(held for _parent, _name, held in above.directories),
                )
            ],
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


def open_made_folder(above: int, name: str, held: _Handle) -> tuple[int, int]:
    """Open a folder just made, and prove it is the one that stands there.

    ``held`` takes the descriptor. It is let go again when the folder is refused.
    """
    word = "WORK_IO"
    try:
        made = os.stat(name, dir_fd=above, follow_symlinks=False)
        descriptor = held.take(lambda: os.open(name, _FOLDER, dir_fd=above))
        info = os.fstat(descriptor)
        named = os.stat(name, dir_fd=above, follow_symlinks=False)
        identity = identity_of(made)
        if (
            identity == identity_of(info) == identity_of(named)
            and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == FOLDER_MODE
            and not os.listdir(descriptor)
        ):
            return identity
        word = "WORK_LOST"
    except OSError:
        pass
    _refuse(word, noted=not held.let_go_beside(WorkFolderRefusal(word)))


def make_folder(above: int, name: str) -> tuple[int, tuple[int, int]]:
    """Make one folder, mode 0700, and give its descriptor and its identity.

    The name is looked at right after the folder was made, without following a
    link, and again after the opening: what was made, what is open and what
    stands under the name must be one folder, this user's, closed to others and
    empty. Otherwise the call refuses, and nothing in the folder is touched.
    """
    _asked(lambda: os.mkdir(name, FOLDER_MODE, dir_fd=above), "WORK_IO")
    held = _Handle()
    try:
        identity = open_made_folder(above, name, held)
        given, held.number = held.number, -1
    except WorkFolderRefusal:
        raise
    except BaseException as halt:
        held.let_go_beside(halt)
        raise
    return given, identity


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


def _ask_apart(pin: pinned.Target, parent: Path, apart_from: Sequence[Path]) -> None:
    """After links are followed, refuse a parent that meets an input either way.

    Both the paths and the folders themselves are compared, so that an input
    under a second name is found too. An input that cannot be followed to its
    end, or asked for what it is, is not known to lie apart. One path alone, or a
    text, is no list of inputs: it is refused before anything of it is read.
    """
    if type(apart_from) not in (tuple, list):
        _refuse("WORK_IO")
    here = _asked(partial(parent.resolve, strict=True), "WORK_IO")
    held = (*(above for above, _, _ in pin.directories), pin.parent)
    chain = _asked(lambda: [identity_of(os.fstat(one)) for one in held], "WORK_IO")
    for item in apart_from:
        if not isinstance(item, Path):
            _refuse("WORK_IO")
        other = _asked(partial(item.resolve, strict=True), "WORK_IO")
        itself, *above = _asked(
            partial(_identities, (other, *other.parents)), "WORK_IO"
        )
        if (
            _inside_or_equal(here, other)
            or _inside_or_equal(other, here)
            or itself in chain
            or chain[-1] in above
        ):
            _refuse("WORK_INSIDE_INPUT")


def _identities(places: Sequence[Path]) -> list[tuple[int, int]]:
    return [identity_of(os.stat(place, follow_symlinks=False)) for place in places]


def _require_part_name(name: object) -> None:
    """Asked before any look into the parts: a name may be of any type."""
    if type(name) is not str or not NAME_RULE.fullmatch(name):
        _refuse("WORK_PART")


@dataclass(repr=False, eq=False)
class _Part(_Single):
    """One part: what was made and written, and the handles held on it.

    Whether its writer was entered and has ended stands here, and not in the
    writer: whatever holds the part sees one and the same answer.
    """

    name: str
    writer: _Handle = field(default_factory=_Handle)
    identity: tuple[int, int] | None = None
    lines: int = 0
    nbytes: int = 0
    longest: int = 0
    digest: str = ""
    failed: bool = True
    ready: bool = False
    entered: bool = False
    ended: bool = False
    waiting: bytearray = field(default_factory=bytearray)
    dropped: bool = False
    keeper: _Handle = field(default_factory=_Handle)
    readers: list[_Handle] = field(default_factory=list)
    hasher: Any = field(default_factory=hashlib.sha256)

    def fail(self) -> None:
        """A part that failed once is never whole again, and keeps no line."""
        self.failed, self.ready = True, False
        self.waiting.clear()

    def let_go(self) -> bool:
        """Close every handle, whatever the one before it did. No line stays."""
        self.waiting.clear()
        handles = (self.writer, self.keeper, *self.readers)
        return all([handle.let_go() for handle in handles])


def _require_whole(part: _Part) -> None:
    """A part is read only while it is finished, and never after a failure."""
    if part.failed or not part.ready:
        _refuse("WORK_PART")


class PartWriter(_Single):
    """Write one part, one line at a time. A context manager.

    The lines are gathered and written in pieces. The part is whole, and can be
    read, only after the writer was closed without an error. A line that was
    refused ends the part, also when the caller caught the refusal. So does a
    second entry while the first one is open: one block writes one part.
    """

    def __init__(self, folder: WorkFolder, part: _Part) -> None:
        self._folder = folder
        self._part = part

    def line(self, text: bytes) -> None:
        """One line without a line end in it."""
        part = self._part
        self._folder._not_released()
        fits = not (part.ended or part.failed)
        # Failed before the input is looked at, and whole again only when the line
        # is taken: whatever stops in between, no shortened part is read.
        part.failed = True
        try:
            # Plain bytes only: another class would answer with code of its own.
            if (
                not fits
                or type(text) not in (bytes, bytearray)
                or any(mark in text for mark in _FORBIDDEN_IN_LINE)
            ):
                _refuse("WORK_PART")
            part.waiting += text
            part.waiting += _LINE_END
            part.lines += 1
            part.longest = max(part.longest, len(text))
            if len(part.waiting) >= BUFFER:
                self._write()
            part.failed = False
        finally:
            if part.failed:
                part.fail()

    def _write(self) -> None:
        """Write what waits. The part has failed until all of it is written."""
        part = self._part
        part.failed = True
        waiting = bytes(part.waiting)
        part.waiting.clear()
        self._folder._alive()
        _asked(lambda: _write_all(part.writer.number, waiting), "WORK_IO")
        part.hasher.update(waiting)
        part.nbytes += len(waiting)
        part.failed = False

    def __enter__(self) -> PartWriter:
        part = self._part
        if part.entered:
            if not part.ended:
                part.fail()
            _refuse("WORK_PART")
        part.entered = True
        self._folder._alive()
        return self

    def __exit__(
        self, _kind: object, raised: BaseException | None, _trace: object
    ) -> None:
        part, earlier = self._part, raised
        if part.ended:
            if raised is not None:
                part.fail()
            return
        part.ended = True
        good = earlier is None and not part.failed
        closed = True
        try:
            if good:
                self._write()
        except BaseException as error:
            earlier = error
            raise
        finally:
            part.fail()
            if earlier is None and not good:
                earlier = WorkFolderRefusal("WORK_PART")
            closed = part.writer.let_go_beside(earlier)
        if raised is not None:
            return
        if not good:
            _refuse("WORK_PART", noted=not closed)
        if not closed:
            _refuse("WORK_IO")
        folder = self._folder._held.number
        if not _asked(lambda: _as_written(folder, part.keeper.number, part), "WORK_IO"):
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


class WorkFolder(_Single):
    """A held work folder. ``descriptor`` is the folder, for KeyLogs."""

    def __init__(
        self,
        place: AbstractContextManager[pinned.Target],
        pin: pinned.Target,
        name: str,
    ) -> None:
        self._held = _Handle()
        self._lent = _Handle()
        self._place = place
        self._pin = pin
        self._pins_closed: bool | None = None
        # Nobody can foresee it. Until the identity is known, whatever stands
        # under this name is told and not removed.
        self._name = name
        self._identity: tuple[int, int] | None = None
        self._parts: dict[str, _Part] = {}
        self._released = False
        self._result: bool | None = None
        self._halted: list[BaseException] = []

    @property
    def descriptor(self) -> int:
        """A second handle on the folder, lent to the key logs of a step.

        The folder is used and removed by a handle of its own. So a caller that
        closes this number by mistake loses this number and nothing else. Asked
        again after that, it refuses: the number may be another folder by then.
        """
        self._alive()
        return self._lent.number

    def _lent_is_ours(self) -> bool:
        """Whether the lent number is still our folder in our own opening."""
        number = self._lent.number
        return identity_of(os.fstat(number)) == self._identity and _one_opening(
            self._held.number, number
        )

    def _make(self) -> None:
        above, name = self._pin.parent, self._name
        _asked(lambda: os.mkdir(name, FOLDER_MODE, dir_fd=above), "WORK_IO")
        made = _asked(
            lambda: os.stat(name, dir_fd=above, follow_symlinks=False), "WORK_CLEANUP"
        )
        self._identity = identity_of(made)

    def _open(self) -> None:
        if open_made_folder(self._pin.parent, self._name, self._held) != self._identity:
            _refuse("WORK_LOST")
        _asked(lambda: self._lent.take(lambda: os.dup(self._held.number)), "WORK_IO")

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
                and identity_of(os.fstat(self._held.number)) == self._identity
                and self._lent_is_ours()
            )

        if not _asked(stands, "WORK_LOST"):
            _refuse("WORK_LOST")

    def new_part(self, name: str) -> PartWriter:
        """Make one part exclusively, mode 0600 whatever the umask."""
        self._alive()
        _require_part_name(name)
        if name in self._parts:
            _refuse("WORK_PART")
        folder = self._held.number
        # Known before it is opened, so that the cleanup finds it whatever follows.
        part = self._parts[name] = _Part(name)
        try:
            descriptor = _asked(
                lambda: part.writer.take(
                    lambda: os.open(name, _NEW_PART, PART_MODE, dir_fd=folder)
                ),
                "WORK_IO",
            )
        except WorkFolderRefusal:
            # Nothing was made: what stands under the name is not ours.
            del self._parts[name]
            raise
        _asked(lambda: part.keeper.take(lambda: os.dup(descriptor)), "WORK_IO")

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
        that, and says nothing of it. Once the part was dropped or the folder
        released, a reader that is still held gives no further line, and its
        handle is closed with the others. A handle that could not be closed is
        told by release.
        """
        self._alive()
        _require_part_name(name)
        part = self._parts.get(name)
        if part is None:
            _refuse("WORK_PART")
        _require_whole(part)
        folder = self._held.number
        reader = _Handle()
        part.readers.append(reader)
        earlier: BaseException | None = None
        try:
            descriptor = _asked(
                lambda: reader.take(lambda: os.open(name, _READ_PART, dir_fd=folder)),
                "WORK_PART",
            )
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
                held, start = rest + piece, 0
                # Neither a whole line nor the unfinished one is longer than any
                # that was written: a part without its line ends stops here.
                while (end := held.find(_LINE_END, start)) >= 0:
                    if end - start > part.longest:
                        _refuse("WORK_PART")
                    lines += 1
                    yield held[start:end]
                    self._not_released()
                    _require_whole(part)
                    start = end + 1
                rest = held[start:]
                if len(rest) > part.longest:
                    _refuse("WORK_PART")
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
            if reader.let_go_beside(earlier):
                part.readers.remove(reader)
            elif earlier is None:
                _refuse("WORK_IO")

    def drop_part(self, name: str) -> None:
        """Unlink one part whose writer is closed, while its name still shows it."""
        self._alive()
        _require_part_name(name)
        part = self._parts.get(name)
        if part is None or part.dropped or part.writer.number >= 0:
            _refuse("WORK_PART")
        if not self._part_gone(part):
            _refuse("WORK_CLEANUP")

    def _part_gone(self, part: _Part) -> bool:
        """Unlink the part while its name shows it, then let its handles go.

        True when nothing of it is left on the disk, under no other name either.
        Otherwise the handles stay, and a later attempt asks them again.
        """
        part.ready = False
        folder = self._held.number
        held = max(part.keeper.number, part.writer.number)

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
        elif stands is None and self._held.number >= 0:
            return os.fstat(self._held.number).st_nlink == 0
        return stands is True

    def _lent_gone(self) -> bool:
        """Close the lent handle while its number is still our opening.

        A caller that closed it by mistake may have another file under that number
        by now, or the same folder opened anew. That is not ours and stays open.
        Only the look at the lent number itself can show that it was closed. An
        error of the comparison shows nothing, so it is told as a failure.
        """
        number = self._lent.number
        if number >= 0:
            try:
                info = os.fstat(number)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
                ours = False
            else:
                ours = identity_of(info) == self._identity and _one_opening(
                    self._held.number, number
                )
            if not ours:
                self._lent.number = -1
        return self._lent.let_go()

    def _pins_gone(self) -> bool:
        """Close the folders above, once and last of all.

        Asked again after an interruption, the exit does what is left of it, or
        nothing when it ran. Nobody can tell which, so that is told as a failure.
        """
        first, self._pins_closed = self._pins_closed is None, False
        self._place.__exit__(None, None, None)
        self._pins_closed = first
        return first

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
                self._lent_gone,
                self._held.let_go,
                self._pins_gone,
            ]
            self._result = all([_tried_again(call, self._halted) for call in calls])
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


def _pinned(
    parent: Path,
) -> tuple[AbstractContextManager[pinned.Target], pinned.Target]:
    """Hold the parent and every folder above it, or refuse and hold none."""
    if not isinstance(parent, Path):
        _refuse("WORK_PLACE")
    place = pinned.root(parent, "WORK_PLACE")
    handled = sys.exception()
    try:
        return place, place.__enter__()
    except BaseException as error:
        # The error that came first decides. A later one comes from a handle that
        # could not be closed, or was interrupted while it was closed.
        first = error
        while first.__context__ is not None and first.__context__ is not handled:
            first = first.__context__
        unclosed = first is not error
    if isinstance(first, (OSError, ValueError)):
        _refuse("WORK_PLACE", noted=unclosed)
    # Anything else may have come between an opening and the note of its number.
    _tell(first)
    raise first


@contextmanager
def work_folder(
    parent: Path, *, apart_from: Sequence[Path] = ()
) -> Iterator[WorkFolder]:
    """Hold one private folder beneath ``parent``, then remove what is ours.

    An error of the caller comes out as it is; what stayed is told beside it. An
    interruption of the cleanup comes out after the last step, unless there was
    an error before it.
    """
    # Asked before anything is held: nothing may fail between the pins and the
    # folder that lets them go.
    name = _asked(lambda: secrets.token_hex(16), "WORK_IO")
    place, pin = _pinned(parent)
    held = WorkFolder(place, pin, name)
    earlier: BaseException | None = None
    try:
        only_this_user(pin, from_root=True)
        _ask_apart(pin, parent, apart_from)
        held._make()
        held._open()
        yield held
    except BaseException as raised:
        earlier = raised
        raise
    finally:
        done = held._clean()
        # Told here once; a later release answers with the word alone.
        halted = held._halted.copy()
        held._halted.clear()
        if earlier is None and halted:
            earlier = halted[0]
            if not done:
                _tell(earlier)
            raise earlier
        if not done:
            if earlier is None:
                _refuse("WORK_CLEANUP")
            _tell(earlier)
