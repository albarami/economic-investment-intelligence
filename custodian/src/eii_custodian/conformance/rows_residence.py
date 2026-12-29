"""Judge residence.v1 one row at a time, with the report of check_residence."""

from pathlib import Path
from typing import Self

from eii_custodian.conformance.constants import (
    RESIDENCE_RESOLVED_MINIMUM,
    TABLE_ORDINALS,
    UNKNOWN_HOUSING_MAXIMUM,
    Step,
)
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.key_log import KeyLog, repeated
from eii_custodian.conformance.quality import share_below, share_reaches
from eii_custodian.conformance.rules_residence import _cell, _counts_as_resolved
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
TABLE = "residence"
CONTRACT_REFUSAL = "the table is not of the contract"
# Duplicate is known only at the end and stands before the cell reasons of its row.
DUPLICATE_PART = 0
CELL_PART = 1


class ResidenceRows:
    """Residence rules over single rows. A work folder bounds the key log."""

    def __init__(
        self,
        catalogue: dict[str, tuple[str, str]] | None,
        *,
        work_folder: Path | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._catalogue = catalogue
        self._folder = work_folder
        self._run_bytes = run_bytes
        self._log = KeyLog(work_folder, run_bytes)
        self._rows = 0
        self._resolved = 0
        self._unknown = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_raised: object) -> None:
        self.close()

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Say what this row tells alone, keep the counts, and write its key."""
        try:
            self._check_table(table)
            self._keep_row(tally, index, row)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _check_table(table: str) -> None:
        if table != TABLE:
            raise ValueError(CONTRACT_REFUSAL)

    def _keep_row(self, tally: Tally, index: int, row: Row) -> None:
        tally.at(Step.RESIDENCE_ROWS, TABLE_ORDINALS[TABLE], CELL_PART)
        _cell(tally, row, index, self._catalogue)
        self._rows += 1
        if _counts_as_resolved(row, self._catalogue):
            self._resolved += 1
        if row.get("housing_class") == "unknown":
            self._unknown += 1
        key = (normalise(row.get("person_id", "")), row.get("as_of_date", ""))
        self._log.add(key, index)

    def forget(self, table: str) -> None:
        """Drop every line, count and flag of a table refused after some rows."""
        self.close()
        self._check_table(table)
        self._log = KeyLog(self._folder, self._run_bytes)
        self._rows = 0
        self._resolved = 0
        self._unknown = 0

    def end(self, tally: Tally) -> None:
        """Say the duplicate and the two shares, then leave no log and no file."""
        try:
            tally.at(Step.RESIDENCE_ROWS, TABLE_ORDINALS[TABLE], DUPLICATE_PART)
            for index in repeated(self._log):
                tally.hit("DAT-52", "DUPLICATE_PERSON_MONTH", TABLE, index)
            if not self._rows:
                return
            tally.at(Step.RESIDENCE_RESOLVED_SHARE, TABLE_ORDINALS[TABLE])
            if share_below(self._resolved, self._rows, RESIDENCE_RESOLVED_MINIMUM):
                tally.once("DAT-54", "QUALITY_SHARE_MISMATCH")
            tally.at(Step.RESIDENCE_UNKNOWN_SHARE, TABLE_ORDINALS[TABLE])
            if share_reaches(self._unknown, self._rows, UNKNOWN_HOUSING_MAXIMUM):
                tally.once("DAT-54", "QUALITY_SHARE_MISMATCH")
        finally:
            self.close()

    def close(self) -> None:
        """Remove every file of the key log, also after an error."""
        self._log.close()
