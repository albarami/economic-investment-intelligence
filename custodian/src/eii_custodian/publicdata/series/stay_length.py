"""Compute a hotel stay length from an explicitly supplied export."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from fractions import Fraction

from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.series.parse import parse_rows

_STAY_KEY = "hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month"


@dataclass(frozen=True, slots=True)
class StayLength:
    """An exact nights-per-guest ratio and its source identity, without counts."""

    year: int
    ratio: Fraction
    key: str
    sha256: str


def _rows(entry: Entry, body: bytes) -> list[dict[str, object]]:
    try:
        rows = json_body(body)
    except (ValueError, DecimalException, RecursionError):
        raise ValueError("stay_json") from None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("stay_rows")
    try:
        return parse_rows(entry, rows, {name: name for name, _ in entry.columns})
    except ValueError:
        raise ValueError("stay_columns") from None


def _labels(months: Sequence[str], guests_label: str, nights_label: str) -> None:
    if (
        not isinstance(months, Sequence)
        or isinstance(months, (str, bytes))
        or len(months) != 12
        or any(not isinstance(month, str) or not month.strip() for month in months)
        or len(set(months)) != 12
    ):
        raise ValueError("stay_months")
    if not isinstance(guests_label, str) or not guests_label.strip():
        raise ValueError("stay_guests_label")
    if not isinstance(nights_label, str) or not nights_label.strip():
        raise ValueError("stay_nights_label")
    if guests_label == nights_label:
        raise ValueError("stay_measure_labels")


def mean_length_of_stay(
    entry: Entry,
    body: bytes,
    sha256: str,
    months: Sequence[str],
    guests_label: str,
    nights_label: str,
) -> StayLength:
    """Return annual nights divided by guests, with lead-supplied label lists.

    Before use, the lead must confirm guest nights rather than room nights and
    confirm the table is in the build cache. The published table ends in 2023.
    It counts hotel guests, including Qatar residents; stays with family and
    same-day visitors are outside its coverage.
    """
    if entry.key != _STAY_KEY:
        raise ValueError("stay_entry")
    if not isinstance(body, bytes):
        raise ValueError("stay_body")
    if sha256_hex(body) != sha256:
        raise ValueError("stay_hash")
    _labels(months, guests_label, nights_label)
    pattern = re.compile(
        r"([0-9]{4}) (" + re.escape(guests_label) + "|" + re.escape(nights_label) + ")"
    )
    years: dict[int, dict[str, dict[str, int]]] = {}
    for row in _rows(entry, body):
        match = pattern.fullmatch(str(row["year"]))
        if match is None:
            raise ValueError("stay_year")
        year, measure = int(match[1]), match[2]
        month = str(row["month"])
        if month not in months:
            raise ValueError("stay_month")
        value = Decimal(str(row["value"]))
        if value < 0:
            raise ValueError("stay_negative")
        if value != value.to_integral_value():
            raise ValueError("stay_fraction")
        values = years.setdefault(year, {}).setdefault(measure, {})
        if month in values:
            raise ValueError("stay_duplicate")
        values[month] = int(value)
    complete = [
        year
        for year, measures in years.items()
        if all(
            len(measures.get(label, {})) == 12 for label in (guests_label, nights_label)
        )
    ]
    if not complete:
        raise ValueError("stay_incomplete")
    year = max(complete)
    # Add only like units: {guests} and {guest nights}, before {nights/guest}.
    guests = sum(years[year][guests_label].values())
    nights = sum(years[year][nights_label].values())
    if guests == 0:
        raise ValueError("stay_zero_guests")
    if nights < guests:
        raise ValueError("stay_fewer_nights")
    return StayLength(year, Fraction(nights, guests), entry.key, sha256)
