"""Accumulate one count per refusing reason, and one quarantine mark per row."""

from eii_custodian.conformance.report import Entry, refuse


class Tally:
    """Row hits become one entry per rule and reason."""

    def __init__(self) -> None:
        self._counts: dict[tuple[str, str], int] = {}
        self._notes: list[Entry] = []
        self.quarantine: set[tuple[str, int]] = set()

    def hit(
        self,
        rule_id: str,
        reason: str,
        table: str | None = None,
        index: int | None = None,
    ) -> None:
        """Record one defect. A row index is quarantined once."""
        key = (rule_id, reason)
        self._counts[key] = self._counts.get(key, 0) + 1
        if table is not None and index is not None:
            self.quarantine.add((table, index))

    def once(self, rule_id: str, reason: str) -> None:
        """Record a defect that is not a per-row count."""
        key = (rule_id, reason)
        if key not in self._counts:
            self._counts[key] = 1

    def note(self, rule_id: str, reason: str, count: int) -> None:
        """Record a count that is not itself a refusal."""
        self._notes.append(
            Entry(rule_id=rule_id, reason=reason, count=count, verdict="pass")
        )

    def entries(self) -> list[Entry]:
        """Return the refusing entries in the order they were first seen, then the notes."""
        refused = [
            refuse(rule_id, reason, count)
            for (rule_id, reason), count in self._counts.items()
        ]
        return refused + self._notes
