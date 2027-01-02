"""Rows of one join in verified parts of the shared private work folder."""

import json
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import closing
from pathlib import Path
from typing import cast

from eii_custodian.linkage.guard import (
    TOKEN_FIELDS,
    Seen,
    canonical_form,
    cell_holds_identifier,
    seen_forms,
)
from eii_custodian.linkage.refusals import raise_closed
from eii_custodian.release.work_folder import (
    PartWriter,
    WorkFolderRefusal,
    work_folder,
)

Row = dict[str, str]
CLOSED_CELL = "[held-in-memory]"
_INPUT_TOKENS = frozenset({"person_id", "establishment_id", "file_id"})
# Only columns read by the remaining linkage steps may reach disk.
_INPUT_COLUMNS = {
    "employment_spell": frozenset(
        {
            "person_id",
            "establishment_id",
            "reference_month",
            "spell_start",
            "spell_end",
            "occupation_code",
            "nationality_group",
        }
    ),
    "salary_record": frozenset(
        {
            "person_id",
            "file_id",
            "payment_frequency",
            "net_salary",
            "basic_salary",
            "extra_income",
            "deductions",
            "working_days",
        }
    ),
    "residence": frozenset(
        {"person_id", "as_of_date", "residence_cell", "cell_status", "housing_class"}
    ),
}


def _cells(line: bytes) -> list[str]:
    """One line as the store wrote it: a list of texts. Any other shape is a fault."""
    try:
        cells = json.loads(line)
    except RecursionError:
        cells = None
    if not isinstance(cells, list) or not all(type(cell) is str for cell in cells):
        raise ValueError
    return cells


def _io[T](call: Callable[[], T]) -> T:
    """Translate a failed work-folder operation without exposing its context."""
    try:
        return call()
    except (WorkFolderRefusal, OSError, ValueError):
        pass
    raise_closed("IO_FAILURE")


class RowStore:
    """One disk door; unsafe text stays in memory until its row is read again.

    This memory has no upper bound on faulty input. It is empty on sound input
    except for numbers equal to registrations by chance. The whole-table join
    held all of these cells, and all sound cells, in memory.
    """

    def __init__(
        self, parent: Path, *, apart_from: Sequence[Path] = (), seen: Seen | None = None
    ) -> None:
        self._months: dict[str, int] = {}
        self._writers: dict[str, tuple[PartWriter, tuple[str, ...], int]] = {}
        self._written: set[str] = set()
        self._held: dict[str, dict[tuple[int, str], str]] = {}
        self._seen = seen if seen is not None else seen_forms(frozenset(), frozenset())
        self._place = work_folder(parent, apart_from=apart_from)
        self._work = _io(self._place.__enter__)
        self.folder = parent / self._work._name
        self._removed: bool | None = None

    def _name(self, table: str, month: str, index: int | None) -> str:
        number = self._months.setdefault(month, len(self._months))
        return f"{table}.{number}.{'all' if index is None else index}"

    def _disk_row(
        self, part: str, table: str, position: int, row: Mapping[str, str]
    ) -> Row:
        """Mask every unsafe cell at the only door used by every writer."""
        columns = _INPUT_COLUMNS.get(table)
        safe: Row = {}
        for name, value in row.items():
            if columns is not None and name not in columns:
                continue
            token = name in TOKEN_FIELDS or name in _INPUT_TOKENS
            folded = canonical_form(value)
            unsafe = (
                value == CLOSED_CELL
                or cell_holds_identifier(value, self._seen, token=token)
                or folded in self._seen.hashes
                or folded in self._seen.numbers
            )
            if unsafe:
                self._held.setdefault(part, {})[position, name] = value
            safe[name] = CLOSED_CELL if unsafe else value
        return safe

    def append(
        self, table: str, month: str, index: int | None, row: Mapping[str, str]
    ) -> None:
        """Add one row. A part is made once, and finished by ``flush``."""
        part = self._name(table, month, index)
        if part not in self._writers:
            if part in self._written:
                raise_closed("IO_FAILURE")
            writer = _io(lambda: self._work.new_part(part))
            self._writers[part] = writer, (), 0
            self._written.add(part)
        writer, names, position = self._writers[part]
        safe = self._disk_row(part, table, position, row)
        if position == 0:
            names = tuple(safe)
            _io(lambda: writer.line(json.dumps(names).encode()))
        elif tuple(safe) != names:
            raise_closed("IO_FAILURE")
        _io(lambda: writer.line(json.dumps(list(safe.values())).encode()))
        self._writers[part] = writer, names, position + 1

    def _close(self) -> bool:
        closed = True
        while self._writers:
            _part, (writer, _names, _position) = self._writers.popitem()
            try:
                writer.__exit__(None, None, None)
            except (WorkFolderRefusal, OSError, ValueError):
                closed = False
        return closed

    def flush(self) -> None:
        """Finish every writer. A failed close is always the closed I/O word."""
        if not self._close():
            raise_closed("IO_FAILURE")

    def rows(self, table: str, month: str, index: int | None) -> Iterator[Row]:
        """Read a whole proved part. Only a part never written is empty."""
        part = self._name(table, month, index)
        if part not in self._written:
            return
        failed = False
        try:
            reader = cast("Generator[bytes]", self._work.read_part(part))
            with closing(reader) as lines:
                names = _cells(next(lines))
                if len(set(names)) != len(names):
                    raise ValueError
                held = self._held.get(part, {})
                for position, line in enumerate(lines):
                    row = dict(zip(names, _cells(line), strict=True))
                    for name in row:
                        if (position, name) in held:
                            row[name] = held[position, name]
                    yield row
        except (WorkFolderRefusal, OSError, ValueError, StopIteration):
            failed = True
        if failed:
            raise_closed("IO_FAILURE")

    def drop(self, table: str, month: str, index: int | None) -> None:
        """Remove a used part by the identity kept by the shared work folder."""
        part = self._name(table, month, index)
        if part in self._written:
            _io(lambda: self._work.drop_part(part))
            self._held.pop(part, None)

    def remove(self) -> bool:
        """Release the folder and pin. Keep the answer for every later request."""
        if self._removed is None:
            closed = self._close()
            released = True
            try:
                self._work.release()
            except (WorkFolderRefusal, OSError, ValueError):
                released = False
            try:
                self._place.__exit__(None, None, None)
            except (WorkFolderRefusal, OSError, ValueError):
                released = False
            self._removed = closed and released
            self._held.clear()
        return self._removed
