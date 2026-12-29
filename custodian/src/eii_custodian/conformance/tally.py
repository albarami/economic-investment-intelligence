"""Accumulate one count per refusing reason, and one quarantine mark per row."""

from typing import Self

from eii_custodian.conformance.report import Entry, refuse

Place = tuple[int, int, int, int, int]  # step, table, row, part of the row, order


class Tally:
    """Row hits become one entry per rule and reason."""

    def __init__(self) -> None:
        self._counts: dict[tuple[str, str], int] = {}
        self._first: dict[tuple[str, str], tuple[Place, bool]] = {}
        self._notes: list[tuple[int, Entry]] = []
        self._place: tuple[int, int, int] | None = None
        self._clock = [0]
        self._parent: Tally | None = None
        self._taken = False
        self._marks: dict[str, bytearray] = {}
        self._marked: dict[str, int] = {}

    def at(self, step: int, table: int, part: int = 0) -> None:
        """Set the step, the table and the part of a row for what is said next.

        A reason that only the end of a feed can tell still stands at its row: its
        part says before or after which other reason of that row.
        """
        self._place = (step, table, part)

    def draft(self) -> Self:
        """Start an isolated draft at this place, sharing only the saying clock."""
        draft = type(self)()
        draft._parent = self
        draft._place = self._place
        draft._clock = self._clock
        return draft

    def take(self, draft: Self) -> None:
        """Merge one of this tally's drafts exactly once."""
        if draft._parent is not self or draft._taken:
            raise ValueError("the tally draft cannot be taken")
        for key, count in draft._counts.items():
            self._counts[key] = self._counts.get(key, 0) + count
            if key not in self._first or draft._first[key][0] < self._first[key][0]:
                self._first[key] = draft._first[key]
        self._notes.extend(draft._notes)
        self._take_marks(draft)
        draft._taken = True

    def _take_marks(self, draft: Self) -> None:
        for table, incoming in draft._marks.items():
            if table not in self._marks:
                self._marks[table] = incoming.copy()
                self._marked[table] = draft._marked[table]
                continue
            bits = self._marks[table]
            if len(bits) < len(incoming):
                bits.extend(bytes(len(incoming) - len(bits)))
            added = 0
            for offset, byte in enumerate(incoming):
                previous = bits[offset]
                combined = previous | byte
                added += combined.bit_count() - previous.bit_count()
                bits[offset] = combined
            self._marked[table] += added

    def _mark(self, table: str, index: int) -> None:
        offset, bit = divmod(index, 8)
        bits = self._marks.get(table)
        if bits is None:
            bits = self._marks[table] = bytearray(offset + 1)
            self._marked[table] = 0
        elif offset >= len(bits):
            bits.extend(bytes(offset + 1 - len(bits)))
        mask = 1 << bit
        if not bits[offset] & mask:
            bits[offset] |= mask
            self._marked[table] += 1

    def marked(self, table: str) -> int:
        """Return the number of distinct marked rows without materialising a set."""
        return self._marked.get(table, 0)

    @property
    def quarantine(self) -> set[tuple[str, int]]:
        """Materialise an independent set for legacy readers only."""
        return {
            (table, 8 * offset + bit)
            for table, bits in self._marks.items()
            for offset, byte in enumerate(bits)
            if byte
            for bit in range(8)
            if byte & (1 << bit)
        }

    def _order(self) -> int:
        order = self._clock[0]
        self._clock[0] += 1
        return order

    def _say(self, key: tuple[str, str], once: bool, index: int | None) -> None:
        step, table, part = self._place or (0, 0, 0)
        row = index if self._place is not None and index is not None else -1
        place = (step, table, row, part, self._order())
        self._counts[key] = self._counts.get(key, 0) + (not once)
        if key not in self._first or place < self._first[key][0]:
            self._first[key] = (place, once)

    def hit(
        self,
        rule_id: str,
        reason: str,
        table: str | None = None,
        index: int | None = None,
    ) -> None:
        """Record one defect. A row index is quarantined once."""
        if index is not None and index < 0:
            raise ValueError("the row index must be nonnegative")
        self._say((rule_id, reason), False, index)
        if table is not None and index is not None:
            self._mark(table, index)

    def once(self, rule_id: str, reason: str, index: int | None = None) -> None:
        """Record one reason at its row, without marking or counting that row."""
        if index is not None and index < 0:
            raise ValueError("the row index must be nonnegative")
        self._say((rule_id, reason), True, index)

    def note(self, rule_id: str, reason: str, count: int) -> None:
        """Record a count that is not itself a refusal."""
        self._notes.append(
            (
                self._order(),
                Entry(rule_id=rule_id, reason=reason, count=count, verdict="pass"),
            )
        )

    def entries(self) -> list[Entry]:
        """Return refusals by earliest place, then notes in saying order."""
        refused = [
            refuse(*key, self._counts[key] + int(self._first[key][1]))
            for key in sorted(self._counts, key=lambda key: self._first[key][0])
        ]
        return refused + [entry for _, entry in sorted(self._notes)]
