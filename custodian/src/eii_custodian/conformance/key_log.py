"""Whole keys in a sorted log: equal keys meet in one walk, wherever their rows stood.

A line begins with the whole key, never a digest of it. With a folder the lines
that wait are written into it as sorted runs and merged; without one they stay in
memory and nothing is written. The folder belongs to the caller, who holds it open
and hands over that descriptor: no folder is made, removed or looked up by a path.
The number is looked at before each use. Closed by mistake and given out again, it
may be another folder: then the log fails, and nothing there is made or removed.
"""

import errno
import heapq
import os
import re
import secrets
import sys
from collections.abc import Generator, Hashable, Iterable, Iterator, Sequence
from contextlib import ExitStack, closing, contextmanager, suppress
from functools import partial
from itertools import batched
from typing import Self, TextIO

MESSAGE = "the key log could not be used"
HELD_NOTE = "at this closing, not every file of a key log could be removed"
ROW_LIMIT = 10**15  # a row number is written with fifteen digits
_LINES_AT_ONCE = 64  # so many lines are made into bytes together
_ESCAPES = str.maketrans({"\\": "\\\\", "\t": "\\t", "\n": "\\n", "\r": "\\r"})
_ESCAPED = re.compile(r"\\(.)")
_NEW_RUN = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_RUN = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
_PLAIN = {"\\": "\\", "t": "\t", "n": "\n", "r": "\r"}


class KeyLogFailure(Exception):
    """The files of a key log failed. It says nothing about the feed."""


def _safe(text: str) -> str:
    """One field of a line: no tab and no line end is left in it."""
    return text.translate(_ESCAPES)


def _plain(field: str) -> str:
    return _ESCAPED.sub(lambda found: _PLAIN[found.group(1)], field)


def _text(descriptor: int) -> TextIO:
    """A reader of a run. The descriptor keeps its owner, whatever happens here."""
    return os.fdopen(
        descriptor,
        encoding="utf-8",
        errors="surrogatepass",
        newline="\n",
        closefd=False,
    )


class _Loan:
    """The number of a folder that somebody else holds, and which folder it was."""

    def __init__(self, number: int | None) -> None:
        self._number = number
        self._lent: os.stat_result | None = None
        if number is not None:
            with suppress(OSError):  # a number that is no file fails at its first use
                self._lent = os.fstat(number)

    def folder(self) -> int | None:
        """The number, while it is still the folder that was lent."""
        if self._number is None:
            return None
        if self._lent is None or not os.path.samestat(
            self._lent, os.fstat(self._number)
        ):
            raise OSError(errno.ESTALE, MESSAGE)
        return self._number


class _Descriptors:
    """Descriptors with one owner from the moment they are open, closed once each.

    Each step that opens and keeps one, or lets one go and closes it, is one call
    into C. An interruption comes before such a step or after it, never inside. What
    was not closed when the owner is forgotten is closed then.
    """

    def __init__(self) -> None:
        self._held: list[int] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, kind: object, *_raised: object) -> None:
        if kind is None:
            self.close()
        else:
            with suppress(BaseException):  # the first error is the one that comes out
                self.close()

    def __del__(self) -> None:
        self.close()

    @property
    def last(self) -> int | None:
        return self._held[-1] if self._held else None

    def open(self, name: str, flags: int, folder: int | None) -> int:
        """Open a file of the folder and keep it, in one step."""
        opener = partial(os.open, name, mode=0o600, dir_fd=folder)
        self._held.extend(map(opener, (flags,)))
        return self._held[-1]

    def close(self) -> None:
        """Close each one. A close that fails has let go of its descriptor too."""
        while self._held:
            with suppress(OSError):
                next(map(os.close, map(self._held.pop, (-1,))))


class KeyLog:
    """One kind of key of one table.

    ``folder`` is the descriptor of a folder that the caller keeps open for as long
    as the log lives. The log never closes it.
    """

    def __init__(self, folder: int | None = None, run_bytes: int = 20_000_000) -> None:
        self._loan = _Loan(folder)
        self._made: dict[str, _Descriptors] = {}  # each file still to remove, held open
        self._astray = False  # a file of this log was gone or changed; not yet told
        self._folder = folder
        self._run_bytes = run_bytes
        self._waiting: list[str] = []
        self._size = 0
        self._name = secrets.token_hex(8)  # several logs may share one folder
        self._number = 0
        self._runs: list[str] = []
        self.width: int | None = None
        self.held = 0  # the most bytes of lines that ever waited

    def __enter__(self) -> Self:
        return self

    def __exit__(self, kind: object, *_raised: object) -> None:
        if kind is None:
            self.close()
        else:
            self.close_beside_error()

    @property
    def files_held(self) -> bool:
        """Whether a file of this log still waits to be removed, or was astray.

        After a plain `close` that fails, a file that could not be removed is still
        held, and the next `close` tries it again. A file that is gone, or in whose
        place another one stands, is told once and let go.
        """
        return bool(self._made) or self._astray

    def add(self, key: Sequence[str], row: int, *rest: str) -> None:
        """Write one line: the key, the row number, and what else the walk needs."""
        if self.width is None:
            self.width = len(key)
        if len(key) != self.width:
            raise ValueError("every key of one log has the same number of fields")
        if not 0 <= row < ROW_LIMIT:
            raise ValueError("a row number has at most fifteen digits")
        line = "\t".join([*map(_safe, key), f"{row:015d}", *map(_safe, rest)]) + "\n"
        size = sys.getsizeof(line)
        if self._folder is not None and self._size + size > self._run_bytes:
            self._write_run()
        self._waiting.append(line)
        self._size += size
        if self._folder is not None and self._size > self._run_bytes:
            self._write_run()  # one line longer than the bound waits for nothing
        self.held = max(self.held, self._size)

    def _write_run(self) -> None:
        """Sort the lines that wait, write them as one file and forget them."""
        if self._folder is None or not self._waiting:
            return
        failed = False
        try:
            folder = self._loan.folder()
            self._waiting.sort()
            name = f"{self._name}-{self._number:06d}"
            self._number += 1
            self._made[name] = made = _Descriptors()  # the owner stands first
            descriptor = made.open(name, _NEW_RUN, folder)
            for lines in batched(self._waiting, _LINES_AT_ONCE, strict=False):
                left = memoryview("".join(lines).encode("utf-8", "surrogatepass"))
                while left:
                    left = left[os.write(descriptor, left) :]
            self._runs.append(name)
            self._waiting.clear()
            self._size = 0
        except OSError:
            failed = True
        except BaseException:
            self.close_beside_error()
            raise
        if failed:
            self.close_beside_error()
            self._astray = False  # this very error tells it
            raise KeyLogFailure(MESSAGE)

    def lines(self) -> Generator[str]:
        """Every line once, in one order for memory and files; then the log is closed.

        A removal that fails after an early stop or beside another error is not raised
        here: `files_held` tells it, and the next plain `close` tries again.
        """
        failed = False
        try:
            self._waiting.sort()
            with _Descriptors() as opened:
                runs = [
                    _text(opened.open(name, _READ_RUN, self._loan.folder()))
                    for name in self._runs
                ]
                yield from heapq.merge(*runs, self._waiting)
        except (OSError, UnicodeError):
            failed = True
        except BaseException:
            self.close_beside_error()
            raise
        else:
            self.close()
        if failed:
            self.close_beside_error()
            self._astray = False  # this very error tells it
            raise KeyLogFailure(MESSAGE)

    def close(self) -> None:
        """Forget the lines and unlink the runs of this log; no folder is touched.

        Only a file that this log made is unlinked. A run that no longer stands
        under its name fails the closing, and what stands there instead stays.
        """
        self._sweep()
        astray, self._astray = self._astray, False
        if astray or self._made:
            raise KeyLogFailure(MESSAGE)

    def close_beside_error(self) -> None:
        """Close without replacing an error in flight; `files_held` tells the rest."""
        try:
            self._sweep()
        except BaseException:
            pass  # Every file whose removal did not finish is still held.

    def _sweep(self) -> None:
        """Forget the lines and try each file once; what cannot be removed is kept."""
        self._waiting.clear()
        self._size = 0
        self._runs.clear()
        for name, made in list(self._made.items()):
            try:
                if not self._removed(name, made.last):
                    self._astray = True
            except OSError:
                continue
            made.close()
            del self._made[name]

    def _removed(self, name: str, descriptor: int | None) -> bool:
        """Unlink the file that this log made; False when it does not stand there.

        Without a descriptor no file was made. Whatever stands there then is not
        known to be of this log: it stays, and the log tells that it is astray.
        """
        folder = self._loan.folder()
        try:
            found = os.stat(name, dir_fd=folder, follow_symlinks=False)
        except FileNotFoundError:
            return descriptor is None
        if descriptor is None or not os.path.samestat(found, os.fstat(descriptor)):
            return False
        os.unlink(name, dir_fd=folder)
        return True


class KeyLogs[Name: Hashable]:
    """Named logs with shared configuration and one protected closing."""

    def __init__(
        self,
        names: Iterable[Name],
        folder: int | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._logs: dict[Name, KeyLog] = {}
        self._folder = folder
        self._loan = _Loan(folder)
        self._run_bytes = run_bytes
        with self.closed_on_error():
            for name in names:
                if name not in self._logs:
                    self._logs[name] = KeyLog(self._lent(), run_bytes)

    def __getitem__(self, name: Name) -> KeyLog:
        return self._logs[name]

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, _kind: object, problem: BaseException | None, _trace: object
    ) -> None:
        if problem is None:
            self.close()
        else:
            self._close_beside(problem)

    @property
    def files_held(self) -> bool:
        """Whether any of these logs still has a file to remove, or one astray."""
        return any(log.files_held for log in self._logs.values())

    def _close_beside(self, problem: BaseException) -> None:
        """Close beside an error in flight, and note on it once that files stayed."""
        for log in self._logs.values():
            log.close_beside_error()
        try:
            if self.files_held and HELD_NOTE not in getattr(problem, "__notes__", ()):
                problem.add_note(HELD_NOTE)
        except BaseException:
            pass  # An error that takes no note is still the one that comes out.

    def renew(self, *names: Name) -> None:
        """Replace the named logs; a failure closes the whole set."""
        with self.closed_on_error():
            for name in names:
                self._logs[name].close()
                self._logs[name] = KeyLog(self._lent(), self._run_bytes)

    def _lent(self) -> int | None:
        """The folder for a new log. What was lent to the set is asked, not a number."""
        with suppress(OSError):
            return self._loan.folder()
        raise KeyLogFailure(MESSAGE)

    def close(self) -> None:
        """Try every log and report the first error, retaining what stayed."""
        first: BaseException | None = None
        for log in self._logs.values():
            try:
                log.close()
            except BaseException as problem:
                if first is None:
                    first = problem
        if first is not None:
            raise first

    @contextmanager
    def closed_on_error(self) -> Iterator[Self]:
        """Keep the logs on success; close them without masking any body error."""
        try:
            yield self
        except BaseException as problem:
            self._close_beside(problem)
            raise

    @contextmanager
    def closed_at_end(self) -> Iterator[Self]:
        """Always close, preserving a body error ahead of any cleanup error."""
        with self.closed_on_error():
            yield self
        self.close()


def walk(*logs: KeyLog) -> Generator[tuple[tuple[str, ...], int, tuple[str, ...]]]:
    """Each line as its key, its row and its rest. One line is held, never a group.

    The lines of several logs come in one order, as if one log had taken them all.
    Every log is closed at the end, also one whose lines were never asked for. After
    an early stop or another error, `files_held` of each log tells whether a file of
    it could not be removed, and the next plain `close` tries again.
    """
    with ExitStack() as opened:
        for log in logs:
            opened.enter_context(log)
        widths = {log.width for log in logs if log.width is not None}
        if len(widths) > 1:
            raise ValueError("logs that are walked together have keys of one width")
        width = max(widths, default=0)
        each = [opened.enter_context(closing(log.lines())) for log in logs]
        for line in heapq.merge(*each):
            fields = [_plain(field) for field in line[:-1].split("\t")]
            yield tuple(fields[:width]), int(fields[width]), tuple(fields[width + 1 :])


def repeated(log: KeyLog) -> Generator[int]:
    """The row of each line whose key stood in an earlier row; the first row never."""
    previous: tuple[str, ...] | None = None
    with closing(walk(log)) as lines:
        for key, row, _rest in lines:
            if key == previous:
                yield row
            previous = key
