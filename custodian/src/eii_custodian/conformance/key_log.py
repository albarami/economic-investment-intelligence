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
from collections.abc import Generator, Sequence
from contextlib import ExitStack, closing
from pathlib import Path
from typing import Self

MESSAGE = "the key log could not be used"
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

    def __exit__(self, *_raised: object) -> None:
        self.close()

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
        self._waiting.clear()
        self._size = 0
        if failed:
            self.close()
            raise KeyLogFailure(MESSAGE)

    def lines(self) -> Generator[str]:
        """Every line once, in one order for memory and files; then the log is closed."""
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
        finally:
            self.close()
        if failed:
            raise KeyLogFailure(MESSAGE)

    def close(self) -> None:
        """Forget the lines and remove the folder of the runs."""
        self._waiting.clear()
        self._size = 0
        self._runs.clear()
        home, self._home = self._home, None
        if home is None:
            return
        failed = False
        try:
            shutil.rmtree(home)
        except OSError:
            failed = True
        if failed:
            raise KeyLogFailure(MESSAGE)


def walk(*logs: KeyLog) -> Generator[tuple[tuple[str, ...], int, tuple[str, ...]]]:
    """Each line as its key, its row and its rest. One line is held, never a group.

    The lines of several logs come in one order, as if one log had taken them all.
    Every log is closed at the end, also one whose lines were never asked for.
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
