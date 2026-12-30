"""Semantic checks for residence.v1."""

from eii_custodian.conformance.constants import (
    RESIDENCE_RESOLVED_MINIMUM,
    TABLE_ORDINALS,
    UNKNOWN_HOUSING_MAXIMUM,
    Step,
)
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.quality import share_below, share_reaches
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]


def check_residence(
    tally: Tally,
    rows: tuple[Row, ...],
    catalogue: dict[str, tuple[str, str]] | None,
) -> None:
    """Run the residence predicates."""
    tally.at(Step.RESIDENCE_ROWS, TABLE_ORDINALS["residence"])
    seen: set[tuple[str, str]] = set()
    for index, row in enumerate(rows):
        key = (normalise(row.get("person_id", "")), row.get("as_of_date", ""))
        if key in seen:
            tally.hit("DAT-52", "DUPLICATE_PERSON_MONTH", "residence", index)
        seen.add(key)
        _cell(tally, row, index, catalogue)
    if not rows:
        return
    tally.at(Step.RESIDENCE_RESOLVED, TABLE_ORDINALS["residence"])
    resolved = sum(1 for row in rows if _counts_as_resolved(row, catalogue))
    tally.at(Step.RESIDENCE_UNKNOWN, TABLE_ORDINALS["residence"])
    unknown = sum(1 for row in rows if _housing_unknown(row))
    _shares(tally, resolved, unknown, len(rows))


def _housing_unknown(row: Row) -> bool:
    return row.get("housing_class") == "unknown"


def _shares(tally: Tally, resolved: int, unknown: int, rows: int) -> None:
    """Judge the two shares of DAT-54 from the counts of a table that has rows."""
    tally.at(Step.RESIDENCE_RESOLVED_SHARE, TABLE_ORDINALS["residence"])
    if share_below(resolved, rows, RESIDENCE_RESOLVED_MINIMUM):
        tally.once("DAT-54", "QUALITY_SHARE_MISMATCH")
    tally.at(Step.RESIDENCE_UNKNOWN_SHARE, TABLE_ORDINALS["residence"])
    if share_reaches(unknown, rows, UNKNOWN_HOUSING_MAXIMUM):
        tally.once("DAT-54", "QUALITY_SHARE_MISMATCH")


def _cell(
    tally: Tally, row: Row, index: int, catalogue: dict[str, tuple[str, str]] | None
) -> None:
    cell = row.get("residence_cell", "")
    status = row.get("cell_status", "")
    if status == "unresolved" and cell != "":
        tally.hit("DAT-53", "UNRESOLVED_PLACED", "residence", index)
    if status == "resolved" and cell == "":
        tally.hit("DAT-51", "RESOLVED_WITHOUT_CELL", "residence", index)
        return
    if cell == "":
        return
    if catalogue is None:
        tally.once("DAT-51", "MISSING_CELL_CATALOGUE", index)
        return
    if cell not in catalogue:
        tally.hit("DAT-51", "CELL_NOT_IN_CATALOGUE", "residence", index)
        return
    resolution, in_greater_doha = catalogue[cell]
    if resolution not in {"8", "9"} or in_greater_doha not in {"true", "false"}:
        tally.hit("DAT-51", "CATALOGUE_RESOLUTION_MISSING", "residence", index)


def _counts_as_resolved(row: Row, catalogue: dict[str, tuple[str, str]] | None) -> bool:
    """A resolved row counts when its catalogue cell has resolution 8 or 9."""
    if row.get("cell_status") != "resolved":
        return False
    cell = row.get("residence_cell", "")
    if cell == "" or catalogue is None or cell not in catalogue:
        return False
    resolution = catalogue[cell][0]
    return resolution in {"8", "9"}
