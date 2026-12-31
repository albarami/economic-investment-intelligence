"""Hourly-shape tolerance from venue rows (decision 0062, F21).

The number is one median over every kept venue of every cell that has enough
venues. A cell below the smallest number gives no gap. After the median is
known, a cell whose pooled shape is within that tolerance of the flat shape
is named flat_passes; its gaps stay in the median. Nothing here writes the
scorecard or judges a simulated cube.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from statistics import median

from eii_custodian.mobility.hourly import DAY_TYPES, _kept_venue_shapes
from eii_custodian.mobility.models import (
    EXEMPT_CATEGORIES,
    HOURS,
    NON_EXEMPT_CATEGORIES,
    BusynessRow,
    MobilityRefusal,
    VenueGroupLink,
)
from eii_custodian.worldgen.calibration.fit import loo_gaps, max_gap, mean_rows
from eii_custodian.worldgen.employment.constants import (
    FIT_MIN_SHAPE_ROWS,
    FIT_PERCENT_SCALE,
)

CATEGORIES = NON_EXEMPT_CATEGORIES | EXEMPT_CATEGORIES
JUDGED = "judged"
TOO_FEW = "too_few_venues"
FLAT_PASSES = "flat_passes"


@dataclass(frozen=True, slots=True)
class HourlyCell:
    """One group and day type: kept-venue count and one closed word."""

    group: str
    day_type: str
    kept_venues: int
    word: str


@dataclass(frozen=True, slots=True)
class HourlyTolerance:
    """One tolerance in percentage points, or none, and every cell in order."""

    tolerance: Fraction | None
    cells: tuple[HourlyCell, ...]


def hourly_tolerance(
    *,
    rows: Sequence[object],
    links: Sequence[object],
    smallest: object,
    hours: int = HOURS,
) -> HourlyTolerance:
    """Return the F21 tolerance and the closed word of each cell.

    ``smallest`` is a whole number, not a boolean, and at least the
    leave-one-out minimum. There is no default. ``hours`` is the length of the
    day: a file that lacks an hour of it keeps no such day and never makes the
    day shorter.
    """
    floor = _require_smallest(smallest)
    # Both readers below walk the same kept items, never the handed sequence again.
    rows, links = tuple(rows), tuple(links)
    _require_one_reading(rows, links)
    _checked, link, venue_shapes = _kept_venue_shapes(rows, links, hours=hours)
    kept = _shapes_by_cell(link, venue_shapes)
    groups = tuple(sorted(set(link.values())))
    pending: list[tuple[str, str, int, list[tuple[Fraction, ...]]]] = []
    gaps: list[Fraction] = []
    for group in groups:
        for day_type in DAY_TYPES:
            shapes = kept.get((group, day_type), [])
            pending.append((group, day_type, len(shapes), shapes))
            if len(shapes) >= floor:
                gaps.extend(loo_gaps(shapes))
    tolerance = Fraction(median(gaps)) * FIT_PERCENT_SCALE if gaps else None
    cells = tuple(
        HourlyCell(
            group,
            day_type,
            count,
            _word(count, shapes, floor, hours, tolerance),
        )
        for group, day_type, count, shapes in pending
    )
    return HourlyTolerance(tolerance, cells)


def _require_smallest(smallest: object) -> int:
    if type(smallest) is not int or smallest < FIT_MIN_SHAPE_ROWS:
        raise MobilityRefusal("missing_calibration")
    return smallest


def _require_one_reading(rows: Sequence[object], links: Sequence[object]) -> None:
    """Refuse input whose result would hang on its order, or name a venue.

    A repeated equal row or link says nothing new and stays allowed. An entry of
    another type is left to the shared reader, which refuses it.
    """
    group_of: dict[str, str] = {}
    for link in links:
        if type(link) is not VenueGroupLink:
            continue
        place, group = link.place_id, link.category_group
        if type(place) is not str or type(group) is not str or not place:
            raise MobilityRefusal("unmapped_category")
        # The groups stand in the result, so each is a word of the closed list.
        if group not in CATEGORIES:
            raise MobilityRefusal("unmapped_category")
        if group_of.setdefault(place, group) != group:
            raise MobilityRefusal("unmapped_category")
    # A venue that bears the name of a category would still be told by its group.
    if not group_of.keys().isdisjoint(group_of.values()):
        raise MobilityRefusal("unmapped_category")
    index_at: dict[tuple[str, str, int], int] = {}
    for row in rows:
        if type(row) is not BusynessRow:
            continue
        if (
            type(row.place_id) is not str
            or type(row.day_of_week) is not str
            or type(row.hour) is not int
        ):
            raise MobilityRefusal("invalid_probability")
        hour = (row.place_id, row.day_of_week, row.hour)
        if index_at.setdefault(hour, row.busyness_index) != row.busyness_index:
            raise MobilityRefusal("invalid_probability")


def _shapes_by_cell(
    link: dict[str, str],
    venue_shapes: dict[tuple[str, str], tuple[Fraction, ...]],
) -> dict[tuple[str, str], list[tuple[Fraction, ...]]]:
    kept: dict[tuple[str, str], list[tuple[Fraction, ...]]] = defaultdict(list)
    for (place, day_type), shape in venue_shapes.items():
        kept[(link[place], day_type)].append(shape)
    return kept


def _word(
    count: int,
    shapes: list[tuple[Fraction, ...]],
    floor: int,
    hours: int,
    tolerance: Fraction | None,
) -> str:
    if count < floor or tolerance is None:
        return TOO_FEW
    pooled = tuple(mean_rows(shapes))
    flat = tuple(Fraction(1, hours) for _ in range(hours))
    if max_gap(flat, pooled) * FIT_PERCENT_SCALE <= tolerance:
        return FLAT_PASSES
    return JUDGED
