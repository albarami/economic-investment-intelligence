"""Write the pay of the covered jobs as one wage feed, month by month, then check it."""

from __future__ import annotations

import csv
import json
import os
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import IO, NoReturn

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.readers import sha256_file
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.worldgen.employment.constants import (
    DIGEST_SPACE,
    MONTHS_PER_YEAR,
    STOCK_DATE,
    STOCK_PERIOD,
    WAGE_FIRST_YEAR,
    WINDOW_MONTHS,
)
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import seed_digest
from eii_custodian.worldgen.register.snapshot import _seal
from eii_custodian.worldgen.wages.months import MONTH_REPEATED, MonthRecord
from eii_custodian.worldgen.wages.parts import MonthPay
from eii_custodian.worldgen.wages.spell_levels import LEVEL_CONTEXT

CONTRACT = "wages.v1"
FILE_TABLE = "salary_file"
RECORD_TABLE = "salary_record"
# Late filing keeps a stream of its own; RNG_STREAMS of December must not grow.
STREAM_LATE = "wages.b.v1.late"
FREQUENCY = "M"
# Document 03 section 6.3: the text the contract gives for a version that is not there.
VERSION_ABSENT = "0"
RATE = "WAGE_FEED_RATE"
FEED_MONTH_MISSING = "WAGE_FEED_MONTH_MISSING"
FEED_MONTH_EXTRA = "WAGE_FEED_MONTH_EXTRA"
FEED_MONTH_TWICE = "WAGE_FEED_MONTH_REPEATED"
FEED_MONTH_ORDER = "WAGE_FEED_MONTH_ORDER"
RECORD_MONTH = "WAGE_FEED_RECORD_MONTH"
OVERTIME_ZERO = "WAGE_FEED_OVERTIME_ZERO"
PART_ZERO = "WAGE_FEED_PART_ZERO"
OVERTIME = "overtime_allowance"
# The amounts that the contract lets be empty; DAT-07 refuses a zero in them.
OPTIONAL_AMOUNTS = (
    "housing_allowance",
    "food_allowance",
    "transport_allowance",
    OVERTIME,
)
IN_SCOPE = (
    "Synthetic pay of the covered private-sector jobs, "
    "one file for each employer and month."
)
# Document 03 section 6.3: the eight exclusions of the wage contract.
EXCLUSIONS = (
    ("government_entities", "Government entities are outside this feed."),
    ("oil_and_derivatives", "Employers in oil and its derivatives are outside."),
    ("armed_forces_police", "The armed forces and the police are outside."),
    ("financial_centre_employers", "Employers of the financial centre are outside."),
    ("casual_workers", "Casual workers are outside this feed."),
    ("domestic_workers", "Domestic workers are outside this feed."),
    ("employer_family_members", "Family members of an employer are outside."),
    ("agriculture", "Agriculture is outside this feed."),
)
KNOWN_GAPS = (
    "Late files are missing in the last month.",
    "The number of files that are missing is not given.",
    "Pay covers only the covered jobs of the private sector.",
    "Amounts are generated and were filed by nobody.",
)


def _label(index: int) -> str:
    years, months = divmod(index, MONTHS_PER_YEAR)
    return f"{WAGE_FIRST_YEAR + years}-{months + 1:02d}"


# January 2024 to December 2025, in their order.
WINDOW = tuple(_label(index) for index in range(WINDOW_MONTHS))


@dataclass(frozen=True, repr=False)
class WageFeedResult:
    """Conformance, files and records by month, late employers; no input value."""

    report: Report
    files: dict[str, int]
    records: dict[str, int]
    late_employers: int

    def __repr__(self) -> str:
        return "WageFeedResult()"


def write_wage_feed(
    months: Iterable[Iterable[MonthRecord]],
    late_filing_rate: Fraction,
    register_months: Sequence[RegisterMonth],
    nationality_groups: Sequence[str],
    scratch: Path,
    destination: Path,
    *,
    seed: str,
) -> WageFeedResult:
    """Stage one month after the other; publish only unchanged conformance's pass."""
    if destination.exists() or scratch.exists():
        _refuse("destination_exists")
    if type(late_filing_rate) not in (int, Fraction):
        _refuse(RATE)
    if not 0 <= late_filing_rate <= 1:
        _refuse(RATE)
    scratch.mkdir(parents=True)
    folder = os.open(scratch, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        files, records, late = _write_tables(months, late_filing_rate, scratch, seed)
    except WorldRefusal:
        _take_away(scratch, folder)
        raise
    finally:
        os.close(folder)
    _write_documents(scratch, files, records, seed)
    unread = scratch / "no-number-file"
    report = check_feed(
        scratch,
        CONTRACT,
        unread,
        unread,
        None,
        # The last month is incomplete in every run and stays out of the window.
        FeedDependencies(
            register_months=tuple(register_months), release_window=WINDOW[:-1]
        ),
        nationality_groups,
    )
    if report.verdict == "pass":
        _seal(scratch, destination)
    return WageFeedResult(report, files, records, late)


def _take_away(scratch: Path, folder: int) -> None:
    """Remove the two tables of this call, and its folder when nothing else is in it.

    `folder` is the open folder that this call made. What else has come into it, or
    has taken its place, belongs to somebody else and stays. A failure here never
    hides the refusal: the next run at the same place meets the folder and refuses.
    """
    for table in (FILE_TABLE, RECORD_TABLE):
        with suppress(OSError):
            os.unlink(f"{table}.csv", dir_fd=folder)
    with suppress(OSError):
        if os.path.samestat(os.fstat(folder), os.lstat(scratch)):
            scratch.rmdir()


def _refuse(code: str) -> NoReturn:
    raise WorldRefusal(code) from None


@contextmanager
def _open_table(
    scratch: Path, table: str
) -> Iterator[tuple[IO[str], csv.DictWriter[str]]]:
    columns = list(load_schema(CONTRACT, table)["properties"])
    with (scratch / f"{table}.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns, lineterminator="\n")
        writer.writeheader()
        yield handle, writer


def _write_tables(
    months: Iterable[Iterable[MonthRecord]], rate: Fraction, scratch: Path, seed: str
) -> tuple[dict[str, int], dict[str, int], int]:
    identifiers = IdentifierSequence(seed, "F")
    files: dict[str, int] = {}
    records: dict[str, int] = {}
    late = 0
    source = iter(months)
    with (
        _open_table(scratch, FILE_TABLE) as (file_handle, file_writer),
        _open_table(scratch, RECORD_TABLE) as (record_handle, record_writer),
    ):
        for index, month in enumerate(WINDOW):
            # What is written is on the disk before the next month is asked for.
            file_handle.flush()
            record_handle.flush()
            groups = _files_of(_month_rows(next(source, None), index))
            if month == STOCK_PERIOD:
                filed = {
                    employer: rows
                    for employer, rows in groups.items()
                    if not _late(seed, employer, rate)
                }
                late = len(groups) - len(filed)
                groups = filed
            for employer, rows in groups.items():
                # An identifier is taken only for a file that is written.
                file_id = identifiers.next()
                file_writer.writerow(_file_row(file_id, employer, index, rows))
                for sequence, record in enumerate(rows, 1):
                    record_writer.writerow(
                        _record_row(file_id, sequence, record, record_writer.fieldnames)
                    )
            files[month] = len(groups)
            records[month] = sum(len(rows) for rows in groups.values())
        if next(source, None) is not None:
            _refuse(FEED_MONTH_EXTRA)
    return files, records, late


def _month_rows(given: Iterable[MonthRecord] | None, index: int) -> list[MonthRecord]:
    """The records of the month that is due, in the order of employer and person."""
    if given is None:
        _refuse(FEED_MONTH_MISSING)
    held = sorted(given, key=lambda record: (record.establishment_id, record.person_id))
    found = {record.salary_month for record in held}
    if found <= {WINDOW[index]}:
        return held
    if len(found) > 1 or not found <= set(WINDOW):
        _refuse(RECORD_MONTH)
    if found <= set(WINDOW[:index]):
        _refuse(FEED_MONTH_TWICE)
    _refuse(FEED_MONTH_ORDER)


def _files_of(held: Sequence[MonthRecord]) -> dict[str, list[MonthRecord]]:
    """One file for each employer; a person stands once in it."""
    groups: dict[str, list[MonthRecord]] = {}
    seen: set[tuple[str, str]] = set()
    for record in held:
        key = (record.establishment_id, record.person_id)
        if key in seen:
            _refuse(MONTH_REPEATED)
        seen.add(key)
        groups.setdefault(record.establishment_id, []).append(record)
    return groups


def _late(seed: str, employer: str, rate: Fraction) -> bool:
    """One draw for one employer: the digest, as a share of its space, below the rate."""
    digest = seed_digest(seed, ":".join((STREAM_LATE, employer)))
    return Fraction(int.from_bytes(digest, "big"), DIGEST_SPACE) < rate


def _file_row(
    file_id: str, employer: str, index: int, rows: Sequence[MonthRecord]
) -> dict[str, str]:
    # QAR/month: the exact sum of the net amounts of the rows written, in cents.
    with localcontext(LEVEL_CONTEXT):
        total = sum((Decimal(record.pay.net_salary) for record in rows), Decimal(0))
    return {
        "file_id": file_id,
        "employer_establishment_id": employer,
        "salary_month": WINDOW[index],
        # The first moment of the next month, never the clock.
        "file_created_at": f"{_label(index + 1)}-01T00:00:00Z",
        "total_salaries": format(total, "f"),
        "record_count": str(len(rows)),
        "sif_version": VERSION_ABSENT,
        **CONTRACT_MARKERS[CONTRACT],
    }


def _record_row(
    file_id: str, sequence: int, record: MonthRecord, columns: Iterable[str]
) -> dict[str, str]:
    """Only columns of the contract go out; every other part of the pay stays inside."""
    fixed = {
        "file_id": file_id,
        "record_sequence": str(sequence),
        "person_id": record.person_id,
        "payment_frequency": FREQUENCY,
        **CONTRACT_MARKERS[CONTRACT],
    }
    return {
        name: fixed[name] if name in fixed else _text(record.pay, name)
        for name in columns
    }


def _text(pay: MonthPay, name: str) -> str:
    """The text the pay row holds; a value that is not there is an empty field."""
    value = getattr(pay, name)
    if value is None:
        return ""
    if name in OPTIONAL_AMOUNTS and Decimal(value) == 0:
        if name != OVERTIME:
            _refuse(PART_ZERO)
        if Decimal(pay.extra_hours) != 0:
            _refuse(OVERTIME_ZERO)
        # Decision 0242 item 13: extra_hours, always filled, says why it is empty.
        return ""
    return str(value)


def _write_documents(
    scratch: Path, files: dict[str, int], records: dict[str, int], seed: str
) -> None:
    period = f"{WINDOW[0]}/{WINDOW[-1]}"
    markers = CONTRACT_MARKERS[CONTRACT]
    counts = {FILE_TABLE: sum(files.values()), RECORD_TABLE: sum(records.values())}
    manifest = dict(
        contract=CONTRACT,
        contract_revision="1",
        reference_period=period,
        adapter="synthetic",
        produced_at=f"{STOCK_DATE}T00:00:00Z",
        seed=seed,
        tables=[
            dict(
                name=name,
                file=f"{name}.csv",
                format="csv",
                row_count=count,
                sha256=sha256_file(scratch / f"{name}.csv"),
                **markers,
            )
            for name, count in counts.items()
        ],
        **markers,
    )
    coverage = dict(
        contract=CONTRACT,
        reference_period=period,
        in_scope=IN_SCOPE,
        exclusions=[
            dict(code=code, description=description, estimated_share=None)
            for code, description in EXCLUSIONS
        ],
        exclusions_none_reason=None,
        known_gaps=list(KNOWN_GAPS),
        # The last month is incomplete in every run, also when nobody is late.
        months=[
            dict(
                month=month,
                status="incomplete" if month == STOCK_PERIOD else "complete",
            )
            for month in WINDOW
        ],
        **markers,
    )
    for name, value in (("feed_manifest.json", manifest), ("coverage.json", coverage)):
        (scratch / name).write_text(
            json.dumps(value, sort_keys=True, separators=(",", ":")), encoding="utf-8"
        )
