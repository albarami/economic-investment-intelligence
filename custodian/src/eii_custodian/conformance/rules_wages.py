"""Semantic checks for wages.v1."""

import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation, Overflow
from typing import NamedTuple

from eii_custodian.conformance.constants import (
    BASIC_BELOW_FLOOR_MAXIMUM,
    FULL_MONTH_DAYS,
    TABLE_ORDINALS,
    WAGE_FLOOR,
    WAGE_TOTAL_TOLERANCE,
    Step,
)
from eii_custodian.conformance.coverage_check import span_months, span_reversed
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.quality import (
    load_wage_bands,
    share_reaches,
)
from eii_custodian.conformance.schema_check import too_long_for_int, unsigned_whole
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
INTEGER_FORM = re.compile(r"-?[0-9]+")


def sequence_key(text: str) -> object:
    """A convertible sequence as a number; a too-long or other text as itself."""
    if INTEGER_FORM.fullmatch(text) is None or too_long_for_int(text):
        return text
    return int(text)


def readable_amount(text: str) -> Decimal | None:
    """A finite decimal amount, or None when the cell is left to DAT-08."""
    if text == "":
        return None
    try:
        value = Decimal(text)
    except (InvalidOperation, Overflow, ValueError):
        return None
    if not value.is_finite():
        return None
    return value


def with_net(total: Decimal | None, text: str) -> Decimal | None:
    """The sum with one more cell; None once a filled cell could not be added.

    A part of a sum is no sum: from then on the file has no total to hold against.
    """
    if total is None or text == "":
        return total
    amount = readable_amount(text)
    if amount is None:
        return None
    try:
        return total + amount
    except (Overflow, InvalidOperation):
        return None


def check_wages(
    tally: Tally,
    files: tuple[Row, ...],
    records: tuple[Row, ...],
    dependencies: FeedDependencies,
    coverage_months: tuple[tuple[str, str], ...],
    reference_period: str = "",
) -> None:
    """Run the wage predicates, including the computed month band and the file totals."""
    _files(tally, files, records)
    _records(tally, records)
    _bands(tally, files, records)
    _register(tally, files, dependencies)
    _window(tally, coverage_months, dependencies)
    _covered(tally, files, coverage_months, reference_period)
    _normalisation(tally, dependencies)


def _files(tally: Tally, files: tuple[Row, ...], records: tuple[Row, ...]) -> None:
    tally.at(Step.WAGES_FILE_IDENTITIES, TABLE_ORDINALS["salary_file"])
    identities = [normalise(row.get("file_id", "")) for row in files]
    tally.at(Step.WAGES_FILE_DUPLICATES, TABLE_ORDINALS["salary_file"])
    if len(identities) != len(set(identities)):
        tally.once("DAT-41", "DUPLICATE_FILE")
    known = set(identities)
    sequences: dict[str, set[object]] = defaultdict(set)
    tally.at(Step.WAGES_FILE_RECORDS, TABLE_ORDINALS["salary_record"])
    for index, record in enumerate(records):
        file_id = normalise(record.get("file_id", ""))
        if file_id not in known:
            tally.hit("DAT-41", "ORPHAN_RECORD", "salary_record", index)
        text = record.get("record_sequence", "")
        sequence: object = sequence_key(text)
        if sequence in sequences[file_id]:
            tally.hit("DAT-41", "DUPLICATE_SEQUENCE", "salary_record", index)
        sequences[file_id].add(sequence)
    counted: dict[str, int] = defaultdict(int)
    nets: dict[str, Decimal | None] = defaultdict(Decimal)
    tally.at(Step.WAGES_FILE_SUMS, TABLE_ORDINALS["salary_record"])
    for record in records:
        file_id = normalise(record.get("file_id", ""))
        counted[file_id] += 1
        nets[file_id] = with_net(nets[file_id], record.get("net_salary", ""))
    tally.at(Step.WAGES_FILE_TOTALS, TABLE_ORDINALS["salary_file"])
    for index, row in enumerate(files):
        file_id = normalise(row.get("file_id", ""))
        count, net = counted.get(file_id, 0), nets.get(file_id, Decimal("0"))
        _file_totals(tally, row, index, count, net)


def _file_totals(
    tally: Tally, row: Row, index: int, count: int, net: Decimal | None
) -> None:
    """Hold what one pay file states against the count and net sum of its records."""
    parsed = unsigned_whole(row.get("record_count", ""))
    stated = parsed if parsed is not None else -1
    if stated != count:
        tally.hit("DAT-41", "RECORD_COUNT", "salary_file", index)
    total = readable_amount(row.get("total_salaries", ""))
    if total is not None and net is not None:
        try:
            gap = abs(total - net)
        except (Overflow, InvalidOperation):
            return
        if gap > WAGE_TOTAL_TOLERANCE:
            tally.hit("DAT-47", "WAGE_TOTAL", "salary_file", index)


def _records(tally: Tally, records: tuple[Row, ...]) -> None:
    tally.at(Step.WAGES_RECORD_ROWS, TABLE_ORDINALS["salary_record"])
    seen: set[tuple[str, str]] = set()
    full = 0
    below = 0
    floor = Decimal(WAGE_FLOOR)
    for index, row in enumerate(records):
        key = (normalise(row.get("file_id", "")), normalise(row.get("person_id", "")))
        if key in seen:
            tally.hit("DAT-42", "DUPLICATE_PERSON_FILE", "salary_record", index)
        seen.add(key)
        is_full, is_below = record_row(tally, row, index, floor)
        full += is_full
        below += is_below
    tally.at(Step.WAGES_RECORD_SHARE, TABLE_ORDINALS["salary_record"])
    if full and share_reaches(below, full, BASIC_BELOW_FLOOR_MAXIMUM):
        tally.once("DAT-47", "QUALITY_SHARE_MISMATCH")


def record_row(tally: Tally, row: Row, index: int, floor: Decimal) -> tuple[bool, bool]:
    """Judge basic pay and deductions once; return full-month and below-floor flags.

    Basic pay and the floor have the same currency unit. Decimal construction
    keeps every digit; the comparison does not round either amount.
    """
    basic = row.get("basic_salary", "")
    basic_amount = readable_amount(basic)
    if basic_amount is not None and basic_amount <= 0:
        tally.hit("DAT-43", "BASIC_NOT_POSITIVE", "salary_record", index)
    deductions = row.get("deductions", "")
    deducted = readable_amount(deductions)
    if (
        deducted is not None
        and deducted != 0
        and row.get("deduction_reason_code", "") == ""
    ):
        tally.hit("DAT-43", "DEDUCTION_REASON", "salary_record", index)
    if _full_month(row) and basic_amount is not None:
        return True, basic_amount < floor
    return False, False


def _full_month(row: Row) -> bool:
    """Whether the basic wage of this record counts in the share of DAT-47."""
    days = unsigned_whole(row.get("working_days", ""))
    basic = row.get("basic_salary", "")
    return days is not None and days >= FULL_MONTH_DAYS and basic != ""


def _bands(tally: Tally, files: tuple[Row, ...], records: tuple[Row, ...]) -> None:
    """DAT-44: the wage-band table has no gap and its top band is open."""
    del files, records
    tally.at(Step.WAGES_BANDS, TABLE_ORDINALS["salary_record"])
    if _band_table_gapped(load_wage_bands()):
        tally.once("DAT-44", "BAND_MISSING")


def _band_table_gapped(
    bands: tuple[tuple[str, int | None, int | None], ...],
) -> bool:
    if not bands or bands[0][1] is not None or bands[-1][2] is not None:
        return True
    previous = bands[0][2]
    for _name, lower, upper in bands[1:]:
        if previous is None or lower is None or lower != previous + 1:
            return True
        previous = upper
    return False


class RegisterSets(NamedTuple):
    """The register of every month, prepared once for all pay files of a feed."""

    anywhere: dict[str, str]
    members: dict[str, dict[str, frozenset[str]]]
    known: dict[str, set[str]]


def register_sets(dependencies: FeedDependencies) -> RegisterSets:
    """Prepare the register once: its cost must not grow with the pay files."""
    by_month = {item.month: item for item in dependencies.register_months}
    anywhere: dict[str, str] = {}
    for item in dependencies.register_months:
        for establishment_id in item.establishment_ids:
            anywhere.setdefault(normalise(establishment_id), item.month)
        for legal_entity, _members in item.legal_entity_establishments:
            anywhere.setdefault(normalise(legal_entity), item.month)
    members = {
        month: {
            normalise(legal_entity): establishments
            for legal_entity, establishments in snapshot.legal_entity_establishments
        }
        for month, snapshot in by_month.items()
    }
    known_establishments = {
        month: {
            normalise(establishment_id)
            for establishment_id in snapshot.establishment_ids
        }
        for month, snapshot in by_month.items()
    }
    return RegisterSets(anywhere, members, known_establishments)


def register_row(tally: Tally, row: Row, index: int, register: RegisterSets) -> None:
    """Judge the employer of one pay file against the prepared register."""
    salary_month = row.get("salary_month", "")
    employer = normalise(row.get("employer_establishment_id", ""))
    members = register.members.get(salary_month, {})
    if employer in members:
        if len(members[employer]) != 1:
            tally.hit("DAT-01", "AMBIGUOUS_REGISTRATION", "salary_file", index)
        return
    if employer in register.known.get(salary_month, ()):
        return
    if employer in register.anywhere:
        tally.hit("DAT-46", "WRONG_MONTH", "salary_file", index)
    else:
        tally.hit("DAT-46", "ESTABLISHMENT_ABSENT", "salary_file", index)


def _register(
    tally: Tally, files: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    if not files:
        return
    tally.at(Step.WAGES_REGISTER_CHECK, TABLE_ORDINALS["salary_file"])
    if not dependencies.register_months:
        tally.once("DAT-46", "MISSING_REGISTER_SNAPSHOT")
        return
    register = register_sets(dependencies)
    tally.at(Step.WAGES_REGISTER_ROWS, TABLE_ORDINALS["salary_file"])
    for index, row in enumerate(files):
        register_row(tally, row, index, register)


def _window(
    tally: Tally,
    coverage_months: tuple[tuple[str, str], ...],
    dependencies: FeedDependencies,
) -> None:
    tally.at(Step.WAGES_WINDOW, TABLE_ORDINALS["salary_file"])
    incomplete = {month for month, status in coverage_months if status == "incomplete"}
    if not incomplete:
        return
    if dependencies.release_window is None:
        tally.once("DAT-45", "MISSING_RELEASE_WINDOW")
        return
    if incomplete.intersection(dependencies.release_window):
        tally.once("DAT-45", "INCOMPLETE_MONTH_IN_WINDOW")


def _covered(
    tally: Tally,
    files: tuple[Row, ...],
    coverage_months: tuple[tuple[str, str], ...],
    reference_period: str,
) -> None:
    tally.at(Step.WAGES_COVERED_PERIOD, TABLE_ORDINALS["salary_file"])
    listed = {month for month, _status in coverage_months}
    if span_reversed(reference_period):
        tally.once("DAT-05", "PERIOD_REVERSED")
    else:
        for month in span_months(reference_period):
            if month not in listed:
                tally.once("DAT-45", "WAGE_PERIOD_UNCOVERED")
    tally.at(Step.WAGES_COVERED_ROWS, TABLE_ORDINALS["salary_file"])
    for index, row in enumerate(files):
        month = row.get("salary_month", "")
        if month and month not in listed:
            tally.hit("DAT-45", "WAGE_MONTH_UNCOVERED", "salary_file", index)


def _normalisation(tally: Tally, dependencies: FeedDependencies) -> None:
    tally.at(Step.WAGES_NORMALISATION, TABLE_ORDINALS["salary_file"])
    if dependencies.normalisation_sif is not None:
        tally.note(
            "DAT-43", "NORMALISATION_SIF_VERSION", dependencies.normalisation_sif
        )
    if dependencies.normalisation_payment is not None:
        tally.note(
            "DAT-43", "NORMALISATION_PAYMENT_TYPE", dependencies.normalisation_payment
        )
