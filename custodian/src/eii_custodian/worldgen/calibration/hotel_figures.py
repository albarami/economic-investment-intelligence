"""Exact public hotel figures for a later reviewed calibration entry."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import cast

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.visitors import (
    Projection,
    _hotel_periods,
    _hotel_supply,
    _one_lineage_hash,
    _require_hotel_source,
    _text,
    _whole,
    _year_month,
    admit_rows,
    canonical_rows,
)
from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.series.parse import confirmed_rows
from eii_custodian.worldgen.employment.constants import MONTHS_PER_YEAR


@dataclass(frozen=True)
class MunicipalHotelShares:
    """Facility-count shares, their year and the verified projection identity."""

    shares: tuple[tuple[str, Fraction], ...]
    year: str
    source_id: str
    sha256: str


@dataclass(frozen=True)
class HotelOccupancy:
    """Occupied / available room-nights, window and verified source identity."""

    value: Fraction
    period_first: str
    period_last: str
    source_id: str
    sha256: str


def municipal_hotel_shares(projection: Projection) -> MunicipalHotelShares:
    """Return latest-year shares of both facility types after chain checks."""
    rows = admit_rows(projection.chain)
    if not rows:
        raise MobilityRefusal("missing_calibration")
    if canonical_rows(projection.rows) != canonical_rows(rows):
        raise MobilityRefusal("source_hash")
    _one_lineage_hash(rows)
    _require_hotel_source(projection.chain, rows)
    _hotel_periods(rows)
    # The supply helper needs the known municipality set, without any frame join.
    located = {
        index: ("", _text(row, "municipality_code")) for index, row in enumerate(rows)
    }
    supplies = _hotel_supply(rows, located)
    years = {_text(row, "period") for row in rows}
    for year in years:
        if (
            sum(_whole(row, "facility_count") for row in rows if row["period"] == year)
            == 0
        ):
            raise MobilityRefusal("zero_supply")
    # Facilities / facilities is dimensionless; no room or guest factor enters.
    total = sum(supplies.values())
    return MunicipalHotelShares(
        tuple((code, Fraction(count, total)) for code, count in supplies.items()),
        max(years),
        projection.chain.source_id,
        projection.chain.sha256,
    )


def mean_hotel_occupancy(
    entry: Entry, body: bytes, sha256: str, star_classes: frozenset[str]
) -> HotelOccupancy:
    """The lead supplies the reviewed star classes from the file later."""
    if entry.key != "hotel_segment" or entry.source_id != "hotel_segment":
        raise ValueError("wrong_source")
    if hashlib.sha256(body).hexdigest() != sha256:
        raise ValueError("source_hash")
    if not star_classes or any(
        not isinstance(item, str) or not item.strip() for item in star_classes
    ):
        raise ValueError("star_classes")
    rows = _export_rows(entry, body)
    months = _monthly_counts(rows, star_classes)
    last = max(months)
    first = last - MONTHS_PER_YEAR + 1
    window = set(range(first, last + 1))
    if not window <= months.keys():
        raise ValueError("incomplete_months")
    supply = demand = 0  # Both totals have the same unit: room-nights.
    for month in sorted(window):
        classes = months[month]
        if classes.keys() != star_classes:
            raise ValueError("incomplete_classes")
        for available, occupied in classes.values():
            if occupied > available:
                raise ValueError("demand_above_supply")
            supply += available
            demand += occupied
    if supply == 0:
        raise ValueError("zero_supply")
    return HotelOccupancy(
        Fraction(demand, supply),
        _period_text(first),
        _period_text(last),
        entry.source_id,
        sha256,
    )


def _export_rows(entry: Entry, body: bytes) -> list[dict[str, object]]:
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
        return confirmed_rows(entry, rows)
    except (ValueError, KeyError):
        raise ValueError("source_schema") from None


def _monthly_counts(
    rows: Sequence[dict[str, object]], star_classes: frozenset[str]
) -> dict[int, dict[str, tuple[int, int]]]:
    months: dict[int, dict[str, tuple[int, int]]] = {}
    for row in rows:
        period = cast(str, row["date"])
        parsed = _year_month(period)
        if parsed is None or not period.isascii() or parsed[0] < 1:
            raise ValueError("invalid_month")
        year, month = parsed
        index = year * MONTHS_PER_YEAR + month - 1
        star_class = cast(str, row["segment"])
        if star_class not in star_classes:
            raise ValueError("unknown_class")
        classes = months.setdefault(index, {})
        if star_class in classes:
            raise ValueError("duplicate_class")
        supply, demand = cast(int, row["supply"]), cast(int, row["demand"])
        if supply < 0 or demand < 0:
            raise ValueError("negative_count")
        classes[star_class] = supply, demand
    return months


def _period_text(index: int) -> str:
    year, month = divmod(index, MONTHS_PER_YEAR)
    return f"{year:04d}-{month + 1:02d}"
