"""BE-12: the entries of one answer, collected beside the event loop."""

from typing import Any

from eii_product.ledger.local import COLUMNS, Ledger, LocalLedger, decoded


class Recorder(Ledger):
    """Hold the rows of one answer until the ledger's own thread writes them."""

    def __init__(self) -> None:
        self._rows: list[list[Any]] = []

    def _add(self, values: list[Any]) -> None:
        self._rows.append(values)

    def _read(self, column: str, wanted: set[str]) -> list[dict[str, Any]]:
        at = COLUMNS.index(column)
        return [decoded(row) for row in self._rows if row[at] in wanted]

    def write_to(self, ledger: LocalLedger) -> None:
        """Pass every entry through the ledger's own checks; the caller commits."""
        entries = [decoded(row) for row in self._rows]
        for entry in entries:
            ledger.write(entry)
            ledger.require_entry(entry)
        ledger.require_entries(entries)
