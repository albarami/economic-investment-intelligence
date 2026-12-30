"""Write the monthly homes as the residence feed, then check and seal."""

from __future__ import annotations

import calendar
import csv
import json
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.readers import sha256_file
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.worldgen.employment.constants import (
    STOCK_DATE,
    STOCK_PERIOD,
    WINDOW_MONTHS,
)
from eii_custodian.worldgen.employment.feed import _month_start
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.snapshot import _seal
from eii_custodian.worldgen.residence.months import HomeRow, HomesReport, MonthlyHomes

CONTRACT = "residence.v1"
TABLE = "residence"
IN_SCOPE = "Persons with a registered address."
NO_EXCLUSION = "Every person of the walk has a row in each month of an open spell."
KNOWN_GAPS = (
    "Addresses not updated after a move (staleness).",
    "Labour-accommodation addresses arranged by employers.",
    "The date of the last update of an address is not recorded.",
)


@dataclass(frozen=True, repr=False)
class ResidenceFeedResult:
    """Conformance, month row counts and the report of the homes; text is empty."""

    report: Report
    counts: dict[str, int]
    homes: HomesReport

    def __repr__(self) -> str:
        return "ResidenceFeedResult()"


def write_residence_feed(
    homes: MonthlyHomes,
    cell_catalogue: Path,
    scratch: Path,
    destination: Path,
    *,
    seed: str,
) -> ResidenceFeedResult:
    """Write, check and seal; a refused feed stays in scratch and is not published."""
    if destination.exists() or scratch.exists():
        raise WorldRefusal("destination_exists")
    columns = list(load_schema(CONTRACT, TABLE)["properties"])
    scratch.mkdir(parents=True)
    counts = _write_rows(homes, scratch, columns)
    _write_documents(scratch, counts, seed)
    unread = scratch / "no-number-file"
    report = check_feed(
        scratch, CONTRACT, unread, unread, cell_catalogue, FeedDependencies(), ()
    )
    if report.verdict == "pass":
        _seal(scratch, destination)
    return ResidenceFeedResult(report, counts, homes.report)


def _row(row: HomeRow) -> dict[str, str]:
    current = _month_start(row.month)
    last_day = calendar.monthrange(current.year, current.month)[1]
    return {
        "as_of_date": current.replace(day=last_day).isoformat(),
        "person_id": row.person_id,
        "residence_cell": "" if row.cell is None else str(row.cell),
        "cell_status": row.status,
        "housing_class": row.housing_class,
        "address_updated_on": "",
        **CONTRACT_MARKERS[CONTRACT],
    }


def _write_rows(
    homes: MonthlyHomes, scratch: Path, columns: list[str]
) -> dict[str, int]:
    counts = {}
    with (scratch / f"{TABLE}.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns, lineterminator="\n")
        writer.writeheader()
        for month in range(1, WINDOW_MONTHS + 1):
            rows = [_row(row) for row in homes.rows(month)]
            rows.sort(key=lambda row: tuple(row[column] for column in columns))
            writer.writerows(rows)
            counts[_month_start(month).strftime("%Y-%m")] = len(rows)
            del rows
    return counts


def _write_documents(scratch: Path, counts: dict[str, int], seed: str) -> None:
    period = f"{_month_start(1):%Y-%m}/{STOCK_PERIOD}"
    markers = CONTRACT_MARKERS[CONTRACT]
    filename = f"{TABLE}.csv"
    table = dict(
        name=TABLE,
        file=filename,
        format="csv",
        row_count=sum(counts.values()),
        sha256=sha256_file(scratch / filename),
        **markers,
    )
    manifest = dict(
        contract=CONTRACT,
        contract_revision="1",
        reference_period=period,
        adapter="synthetic",
        produced_at=f"{STOCK_DATE}T00:00:00Z",
        seed=seed,
        tables=[table],
        **markers,
    )
    coverage = dict(
        contract=CONTRACT,
        reference_period=period,
        in_scope=IN_SCOPE,
        exclusions=[],
        exclusions_none_reason=NO_EXCLUSION,
        known_gaps=list(KNOWN_GAPS),
        months=[dict(month=month, status="complete") for month in counts],
        **markers,
    )
    for name, value in (("feed_manifest.json", manifest), ("coverage.json", coverage)):
        (scratch / name).write_text(
            json.dumps(value, sort_keys=True, separators=(",", ":")), encoding="utf-8"
        )
