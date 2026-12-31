"""The register of companies for each month of the window (S4-T02, SYN-72).

A company stands in a month from the month of its registration on. One without a
date stands in every month and is counted. The one kept register file is read for
all months: it shows no closing date, so no company leaves (decision 0244 item 3).

The file shows the state of a registration and of a licence at its own date alone.
December holds them, as the December month does; the months before leave both
empty and the coverage says so, because no file shows them. The dates of a licence
are the register's own and stand in every month.

The name, the place, the activity and the nationality of a company are those of the
one file in every month: in this world a company changes only by its own dates and
nothing else moves between months (document 05 section 7.1). That is a rule of the
invented world, not a statement about the month, and the coverage says so. Every
other rule is that of the December month, whose rows are the last month here.
"""

from __future__ import annotations

import calendar
import csv
import hashlib
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.worldgen.employment.company_lists import company_lists
from eii_custodian.worldgen.employment.constants import STOCK_PERIOD
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import company_months
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.register.snapshot import (
    CONTRACT,
    TABLES,
    MonthResult,
    _assign,
    _checked,
    _coverage,
    _month_rows,
    _seal,
    _tables,
    _write_documents,
)
from eii_custodian.worldgen.register.words import RegisterWords
from eii_custodian.worldgen.wages.feed import WINDOW

STATE_GAP = (
    "The register shows the state of a registration and of a licence only at the date"
    " of its file: both are empty in every month before the last one."
)
CARRIED_GAP = (
    "The name, the place, the activity and the nationality of a company are those of"
    " the one register file in every month. The file does not show whether they were"
    " the same in an earlier month; no move or change of a company is shown."
)
SCOPE = (
    "Companies of both registers that publish an activity text, each in every month"
    " from its registration on; one without a registration date stands in every month."
)
_STATES = {"legal_entity": "registration_status", "establishment": "licence_status"}

Rows = dict[str, list[dict[str, str]]]


def write_register_window(
    registers: RegisterInputs,
    identifiers: Mapping[str, tuple[str, str]],
    words: RegisterWords,
    nationality_groups: Sequence[str],
    scratch: Path,
    destination: Path,
    cell_catalogue: Path,
    *,
    seed: str,
    interim: bool,
) -> MonthResult:
    """Write all months as one feed after unchanged conformance, or no month."""
    if destination.exists() or scratch.exists():
        raise WorldRefusal("destination_exists")
    assigned = _assign(registers, identifiers)
    present, counts = _month_rows(assigned, words, nationality_groups)
    counts["no_date"] = sum(not row.registration_issue_date for row, *_ in present)
    finished = not (
        counts["left_out_biz_register"]
        or counts["left_out_fc_register"]
        or counts["nationality_unsettled"]
    )
    if not finished and not interim:
        raise WorldRefusal("register_month_unfinished")
    companies = company_months(
        replace(registers, rows=tuple(row for row, *_ in present)), identifiers
    )

    def months() -> Iterator[Rows]:
        for month in company_lists(companies):
            standing = [item for item in present if item[1] in month.establishment_ids]
            tables = _tables(standing, _last_day(month.month))
            if month.month != STOCK_PERIOD:
                for table, field in _STATES.items():
                    for row in tables[table]:
                        row[field] = ""
            yield tables

    listed = _write_tables(scratch, months())
    period = f"{WINDOW[0]}/{WINDOW[-1]}"
    coverage = _coverage(counts, finished, period)
    gaps = coverage["known_gaps"]
    assert isinstance(gaps, list)
    status = "complete" if finished else "incomplete"
    coverage |= dict(
        in_scope=SCOPE,
        known_gaps=[*gaps, STATE_GAP, CARRIED_GAP],
        months=[dict(month=month, status=status) for month in WINDOW],
    )
    _write_documents(scratch, listed, coverage, period, seed)
    report = _checked(registers, scratch, cell_catalogue, nationality_groups)
    if report.verdict == "pass":
        _seal(scratch, destination)
    return MonthResult(report, finished, counts)


def _last_day(month: str) -> str:
    year, number = map(int, month.split("-"))
    return f"{month}-{calendar.monthrange(year, number)[1]:02d}"


def _write_tables(scratch: Path, months: Iterator[Rows]) -> list[dict[str, object]]:
    """Write month after month: the rows of one month alone are held at a time."""
    scratch.mkdir(parents=True)
    counts = dict.fromkeys(TABLES, 0)
    with ExitStack() as opened:
        writers = {}
        for name in TABLES:
            columns = list(load_schema(CONTRACT, name)["properties"])
            path = scratch / f"{name}.csv"
            handle = opened.enter_context(path.open("w", encoding="utf-8", newline=""))
            writers[name] = csv.DictWriter(handle, columns, lineterminator="\n")
            writers[name].writeheader()
        for tables in months:
            for name, writer in writers.items():
                order = writer.fieldnames
                rows = sorted(tables[name], key=lambda row: [row[key] for key in order])
                writer.writerows(rows)
                counts[name] += len(rows)
    listed: list[dict[str, object]] = []
    for name in TABLES:
        with (scratch / f"{name}.csv").open("rb") as body:
            digest = hashlib.file_digest(body, "sha256").hexdigest()
        listed.append(
            dict(
                name=name,
                file=f"{name}.csv",
                format="csv",
                row_count=counts[name],
                sha256=digest,
            )
        )
    return listed
