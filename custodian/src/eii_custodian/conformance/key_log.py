"""Whole keys in a sorted log: equal keys meet in one walk, wherever their rows stood.

A line begins with the whole key, never a digest of it. With a folder the lines
that wait are written as sorted runs and merged; without one they stay in memory
and nothing is written.
"""

import heapq
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Generator, Hashable, Iterable, Iterator, Sequence
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from typing import Self

MESSAGE = "the key log could not be used"
HELD_NOTE = "at this closing, the folder of a key log could not be removed"
ROW_LIMIT = 10**15  # a row number is written with fifteen digits
_ESCAPES = str.maketrans({"\\": "\\\\", "\t": "\\t", "\n": "\\n", "\r": "\\r"})
_ESCAPED = re.compile(r"\\(.)")
_PLAIN = {"\\": "\\", "t": "\t", "n": "\n", "r": "\r"}


class KeyLogFailure(Exception):
    """The files of a key log failed. It says nothing about the feed."""


def _safe(text: str) -> str:
    """One field of a line: no tab and no line end is left in it."""
    return text.translate(_ESCAPES)


def _plain(field: str) -> str:
    return _ESCAPED.sub(lambda found: _PLAIN[found.group(1)], field)


def _close_after_error(close: Callable[[], None]) -> None:
    """Attempt cleanup without replacing an error already being reported."""
    try:
        close()
    except BaseException:
        pass  # The owner retains every folder whose removal did not finish.


class KeyLog:
    """One kind of key of one table."""

    def __init__(self, folder: Path | None = None, run_bytes: int = 20_000_000) -> None:
        self._folder = folder
        self._run_bytes = run_bytes
        self._waiting: list[str] = []
        self._size = 0
        self._home: Path | None = None
        self._runs: list[Path] = []
        self.width: int | None = None
        self.held = 0  # the most bytes of lines that ever waited

    def __enter__(self) -> Self:
        return self

    def __exit__(self, kind: object, *_raised: object) -> None:
        if kind is None:
            self.close()
        else:
            _close_after_error(self.close)

    @property
    def folder_held(self) -> bool:
        """Whether this log still holds a folder of its own, as after a failed removal.

        It tells what the log holds, not what is on the disk: a folder that somebody
        else removed is let go at the next `close`.
        """
        return self._home is not None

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
        if not self._waiting:
            return
        self._waiting.sort()
        failed = False
        try:
            if self._home is None:
                self._home = Path(tempfile.mkdtemp(dir=self._folder))
            path = self._home / f"{len(self._runs):06d}"
            with path.open(
                "w", encoding="utf-8", errors="surrogatepass", newline="\n"
            ) as run:
                run.writelines(self._waiting)
            self._runs.append(path)
        except OSError:
            failed = True
        except BaseException:
            _close_after_error(self.close)
            raise
        self._waiting.clear()
        self._size = 0
        if failed:
            _close_after_error(self.close)
            raise KeyLogFailure(MESSAGE)

    def lines(self) -> Generator[str]:
        """Every line once, in one order for memory and files; then the log is closed.

        A removal that fails after an early stop or beside another error is not raised
        here: `folder_held` tells it, and the next plain `close` tries again.
        """
        failed = False
        try:
            self._waiting.sort()
            with ExitStack() as opened:
                runs = [
                    opened.enter_context(
                        path.open(
                            encoding="utf-8", errors="surrogatepass", newline="\n"
                        )
                    )
                    for path in self._runs
                ]
                yield from heapq.merge(*runs, self._waiting)
        except (OSError, UnicodeError):
            failed = True
        except BaseException:
            _close_after_error(self.close)
            raise
        else:
            self.close()
        if failed:
            _close_after_error(self.close)
            raise KeyLogFailure(MESSAGE)

    def close(self) -> None:
        """Forget the lines and remove the folder of the runs."""
        self._waiting.clear()
        self._size = 0
        self._runs.clear()
        home = self._home
        if home is None:
            return
        failed = False
        try:
            shutil.rmtree(home)
        except FileNotFoundError:
            failed = home.exists()  # A missing child does not prove the folder is gone.
        except OSError:
            failed = True
        if failed:
            raise KeyLogFailure(MESSAGE)
        self._home = None


class KeyLogs[Name: Hashable]:
    """Named logs with shared configuration and one protected closing."""

    def __init__(
        self,
        names: Iterable[Name],
        folder: Path | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._logs: dict[Name, KeyLog] = {}
        self._folder = folder
        self._run_bytes = run_bytes
        with self.closed_on_error():
            for name in names:
                if name not in self._logs:
                    self._logs[name] = KeyLog(folder, run_bytes)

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
    def folder_held(self) -> bool:
        """Whether any of these logs still holds a folder of its own."""
        return any(log.folder_held for log in self._logs.values())

    def _close_beside(self, problem: BaseException) -> None:
        """Close beside an error in flight, and note on it once that files stayed."""
        _close_after_error(self.close)
        try:
            if self.folder_held and HELD_NOTE not in getattr(problem, "__notes__", ()):
                problem.add_note(HELD_NOTE)
        except BaseException:
            pass  # An error that takes no note is still the one that comes out.

    def renew(self, *names: Name) -> None:
        """Replace the named logs; a failure closes the whole set."""
        with self.closed_on_error():
            for name in names:
                self._logs[name].close()
                self._logs[name] = KeyLog(self._folder, self._run_bytes)

    def close(self) -> None:
        """Try every log and report the first error, retaining failed folders."""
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
    an early stop or another error, `folder_held` of each log tells whether its folder
    could not be removed, and the next plain `close` tries again.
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
