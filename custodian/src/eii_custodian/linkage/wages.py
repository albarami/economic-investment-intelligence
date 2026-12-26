"""Combine monthly pay and retain the latest basic rate (DAT-44)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from eii_custodian.linkage.counts import count_combined_biweekly
from eii_custodian.linkage.refusals import LinkageRefusal


@dataclass(frozen=True)
class Money:
    """Exact pay fields. No float is used."""

    net_salary: Decimal
    basic_salary: Decimal
    extra_income: Decimal
    deductions: Decimal
    working_days: int


@dataclass(frozen=True)
class MonthChoice:
    """Which records of one month are summed, and how many were duplicates."""

    indexes: tuple[int, ...]
    combined: int
    duplicates: int


def select_month(frequencies: Sequence[str]) -> MonthChoice:
    """Sum only frequency B. Two or more of another frequency are not attached.

    A single record of another frequency is the month when no B record is
    present. One such record beside B records is counted and left out of the sum.
    """
    biweekly = tuple(index for index, item in enumerate(frequencies) if item == "B")
    others = tuple(index for index, item in enumerate(frequencies) if item != "B")
    duplicates = 0
    if len(others) >= 2:
        duplicates = len(others)
        others = ()
    elif len(others) == 1 and biweekly:
        duplicates = 1
        others = ()
    chosen = biweekly if biweekly else others
    combined = count_combined_biweekly(tuple(frequencies[index] for index in chosen))
    return MonthChoice(chosen, combined, duplicates)


def sum_month(
    records: Sequence[tuple[str, Money]], created_at: Sequence[datetime]
) -> tuple[Money, int]:
    """Sum amounts, but take the latest monthly basic rate; count combined B rows.

    ASSUMPTION: order by the parent salary_file.file_created_at UTC instant.
    Document 03, section 6.3, Eligible person-month requires the latest record
    but supplies no ordering rule and labels this timestamp provenance only.
    Pending owner confirmation, use that chronology, never file identifiers,
    input order or record_sequence (unique only within a file under DAT-42).
    Tied latest records must agree on basic; otherwise refuse with the fixed
    AMBIGUOUS_BASIC_RATE reason. Earlier ties cannot change the latest rate.
    The caller supplies validated timestamps, one per selected record.
    """
    basic, _instant = latest_basic(
        tuple(item.basic_salary for _frequency, item in records), created_at
    )
    total = Money(
        sum((item.net_salary for _frequency, item in records), Decimal(0)),
        basic,
        sum((item.extra_income for _frequency, item in records), Decimal(0)),
        sum((item.deductions for _frequency, item in records), Decimal(0)),
        sum(item.working_days for _frequency, item in records),
    )
    combined = count_combined_biweekly(tuple(frequency for frequency, _item in records))
    return total, combined


def money_text(value: Decimal) -> str:
    """Render an exact decimal the way its arithmetic produced it."""
    return format(value, "f")


def latest_basic(
    basics: Sequence[Decimal], created_at: Sequence[datetime]
) -> tuple[Decimal, datetime | None]:
    """Share the sum_month ordering assumption at establishment and group grain.

    For numerically agreeing latest rates, select the lexicographically smallest
    fixed-point Decimal text (money_text). This selects an existing exact value,
    without rounding or relying on the contract scale or input order. At group
    grain, original source text breaks ties between identical Decimal texts,
    also lexicographically; this preserves untied source padding losslessly.
    """
    latest = max(created_at, default=None)
    rates = [
        basic
        for basic, instant in zip(basics, created_at, strict=True)
        if instant == latest
    ]
    if len(set(rates)) > 1:
        raise LinkageRefusal("AMBIGUOUS_BASIC_RATE")
    return min(rates, key=money_text, default=Decimal(0)), latest
