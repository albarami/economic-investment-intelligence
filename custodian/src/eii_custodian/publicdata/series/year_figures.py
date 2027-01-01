"""Build-time Public year figures; no manifest entry or generator is changed.

The lead supplies reviewed activity and category sets from the source file later.
Published hours are whole numbers; the exact result is no finer than those inputs.
"""

from __future__ import annotations

import re
from collections.abc import Set
from dataclasses import dataclass
from fractions import Fraction
from typing import cast

from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.series.parse import (
    confirmed_rows,
    parse_rows,
    source_period,
)

# Document 05, section 3.1, mob.weekly_hours_by_activity and
# mob.summer_discretionary_proxy respectively; not the latest available year.
HOURS_YEAR = 2023
RIDERS_YEAR = 2025
HOURS_FIELDS = (
    "year",
    "gender",
    "ljns",
    "economic_activity",
    "lnsht_lqtsdy",
    "employed_persons",
    "average_work_hours",
)


@dataclass(frozen=True, slots=True)
class WeeklyHours:
    """Combined hours/week per source activity, with its source-byte identity."""

    year: int
    source_id: str
    sha256: str
    hours_by_activity: tuple[tuple[str, Fraction], ...]


@dataclass(frozen=True, slots=True)
class SummerRiderRatio:
    """Dimensionless summer/year monthly-mean ratio, with source-byte identity."""

    year: int
    source_id: str
    sha256: str
    ratio: Fraction


def _rows(
    entry: Entry, body: bytes, sha256: str, source: str
) -> list[dict[str, object]]:
    if entry.key != source or entry.source_id != source:
        raise ValueError("source_entry")
    if sha256_hex(body) != sha256:
        raise ValueError("source_hash")
    try:
        rows = json_body(body)
    except (ValueError, RecursionError):
        raise ValueError("source_json") from None
    if (
        not isinstance(rows, list)
        or not rows
        or any(not isinstance(row, dict) for row in rows)
    ):
        raise ValueError("source_rows")
    try:
        if source == "work_hours_act":
            return parse_rows(entry, rows, {field: field for field in HOURS_FIELDS})
        return confirmed_rows(entry, rows)
    except (ValueError, KeyError):
        # Shared parsers may name a refused field; nothing of it leaves here.
        raise ValueError("source_schema") from None


def _reviewed(values: Set[str]) -> None:
    if (
        not isinstance(values, Set)
        or not values
        or any(not isinstance(label, str) or not label.strip() for label in values)
    ):
        raise ValueError("hours_reviewed_sets")


def weekly_hours_by_activity(
    entry: Entry,
    body: bytes,
    sha256: str,
    activities: Set[str],
    categories: Set[str],
) -> WeeklyHours:
    """Combine the complete reviewed split, weighted by persons, for HOURS_YEAR."""
    rows = _rows(entry, body, sha256, "work_hours_act")
    _reviewed(activities)
    _reviewed(categories)
    seen: set[tuple[str, str]] = set()
    persons = dict.fromkeys(activities, 0)  # persons
    weighted = dict.fromkeys(activities, 0)  # persons * hours/week
    for row in rows:
        year = cast(str, row["year"])
        if re.fullmatch(r"[0-9]{4}", year) is None:
            raise ValueError("hours_period")
        count = cast(int, row["employed_persons"])
        hours = cast(int, row["average_work_hours"])
        if count < 0:
            raise ValueError("hours_persons")
        if not 0 <= hours <= 168:
            raise ValueError("hours_range")
        if year != str(HOURS_YEAR):
            continue
        activity = cast(str, row["economic_activity"])
        category = cast(str, row["gender"])
        if activity not in activities:
            raise ValueError("hours_activity")
        if category not in categories:
            raise ValueError("hours_category")
        pair = (activity, category)
        if pair in seen:
            raise ValueError("hours_duplicate")
        seen.add(pair)
        persons[activity] += count
        weighted[activity] += count * hours
    if not seen:
        raise ValueError("hours_year_missing")
    if seen != {
        (activity, category) for activity in activities for category in categories
    }:
        raise ValueError("hours_incomplete")
    if any(count == 0 for count in persons.values()):
        raise ValueError("hours_no_persons")
    # (persons * hours/week) / persons = hours/week, with no rounding.
    combined = tuple(
        (activity, Fraction(weighted[activity], persons[activity]))
        for activity in sorted(activities)
    )
    return WeeklyHours(HOURS_YEAR, entry.source_id, sha256, combined)


def summer_rider_ratio(entry: Entry, body: bytes, sha256: str) -> SummerRiderRatio:
    """July/August monthly mean over the complete RIDERS_YEAR monthly mean."""
    rows = _rows(entry, body, sha256, "transit_monthly")
    months: dict[str, int] = {}
    for row in rows:
        try:
            period = source_period(entry.source_id, row["year"], row["month"])
        except ValueError:
            raise ValueError("riders_period") from None
        if any(
            cast(int, row[field]) < 0
            for field in ("doha_metro", "public_transport_buses", "lusail_tram")
        ):
            raise ValueError("riders_negative")
        if period is None or not period.startswith(f"{RIDERS_YEAR}-"):
            continue
        if period in months:
            raise ValueError("riders_duplicate")
        months[period] = cast(int, row["doha_metro"])
    expected = {f"{RIDERS_YEAR}-{month:02}" for month in range(1, 13)}
    if months.keys() != expected:
        raise ValueError("riders_incomplete")
    total = sum(months.values())  # riders over twelve months
    if total == 0:
        raise ValueError("riders_zero_year")
    summer = months[f"{RIDERS_YEAR}-07"] + months[f"{RIDERS_YEAR}-08"]
    # (riders / 2 months) / (riders / 12 months) is dimensionless.
    ratio = Fraction(summer, 2) / Fraction(total, 12)
    return SummerRiderRatio(RIDERS_YEAR, entry.source_id, sha256, ratio)
