"""Document 05 §16. Prepare H2 and H3 after the cube, before calibration.fit.

The caller supplies reviewed public aggregates and pre-panel person trips.
No generator, source file, panel draw or fit decision is needed here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING

from eii_custodian.worldgen.calibration.selection import SourceChain
from eii_custodian.worldgen.calibration.values import _hidden
from eii_custodian.worldgen.employment.constants import (
    HOLDOUT_ACCIDENT_YEAR,
    HOLDOUT_FIRST_YEAR,
    HOLDOUT_FLOW_RESOLUTION,
    HOLDOUT_HALF_HOURS,
    HOLDOUT_LAST_YEAR,
    HOLDOUT_PRESENCE_RESOLUTIONS,
    HOLDOUT_PROFILE_PARTS,
    HOLDOUT_YEAR_END,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.sealed import valid_hash

if TYPE_CHECKING:
    # Importing the mobility package at runtime would also load its generators.
    from eii_custodian.mobility.models import FrameCell, TripStart

type Profile = tuple[str, str]

# Document 05 §3, mob.pt_share. The test checks every point and the default
# against the committed manifest. Callers cannot tune a share to the hold-out.
_PT_SHARES = (Fraction("0.02"), Fraction("0.05"), Fraction("0.1"))

_REFUSALS = frozenset(
    {
        "holdout_rows",
        "holdout_source",
        "holdout_trip",
        "holdout_frame",
        "holdout_flow",
        "holdout_origin",
        "holdout_destination",
        "holdout_ambiguous",
        "holdout_unconfirmed",
        "holdout_crosswalk",
        "holdout_accidents",
        "holdout_year",
        "holdout_days",
        "holdout_calendar",
        "holdout_no_days",
        "holdout_no_trips",
        "holdout_riders",
    }
)


class HoldoutError(WorldRefusal):
    """A closed word only, including when constructed with an unknown code."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in _REFUSALS else "holdout_input"
        )


class _Hidden:
    __slots__ = ()

    def __repr__(self) -> str:
        return _hidden(type(self).__name__)


@dataclass(frozen=True, slots=True, repr=False)
class _Pair(_Hidden):
    observed: tuple[Fraction, ...]
    target: tuple[Fraction, ...]
    source: SourceChain


@dataclass(frozen=True, slots=True, repr=False)
class ZonePairs(_Pair):
    """Pairs in public zone order. Only the zone numbers identify gaps."""

    check_id = "H2"
    observed_unit = "person_trip_ends_per_regular_weekday"
    target_unit = "accidents_per_year"
    zones: tuple[tuple[int, str], ...]
    without_accidents: tuple[str, ...]
    without_trips: tuple[int, ...]

    @property
    def gap_count(self) -> int:
        return len(self.without_accidents) + len(self.without_trips)


@dataclass(frozen=True, slots=True, repr=False)
class DailyRiders(_Pair):
    check_id = "H3"
    observed_unit = "public_transport_person_trips_per_day"
    target_unit = "riders_per_day"
    note = "H3 tests the assumed mob.pt_share more than the model."
    share: Fraction


@dataclass(frozen=True, slots=True, repr=False)
class RiderSweep(_Hidden):
    sweep: tuple[DailyRiders, ...]

    @property
    def scorecard(self) -> DailyRiders:
        return self.sweep[1]


def _source(chain: SourceChain, source_id: str, year: int) -> None:
    try:
        if (
            type(chain) is SourceChain
            and all(type(v) is str for v in chain._fields())
            and chain.complete()
            and chain.source_id == source_id
            and chain.period == str(year)
            and valid_hash(chain.sha256)
            and date.fromisoformat(chain.retrieved).isoformat() == chain.retrieved
        ):
            return
    except ValueError:
        pass
    # Keep the date parser's exception and the input out of the exception chain.
    raise HoldoutError("holdout_source")


def _whole(value: object) -> bool:
    return type(value) is int and value >= 0


def _zone(value: object) -> bool:
    return type(value) is str and value.isascii() and value.isdecimal()


def _profile(key: Profile) -> bool:
    return (
        type(key) is tuple
        and len(key) == HOLDOUT_PROFILE_PARTS
        and all(type(part) is str and part and part.strip() == part for part in key)
    )


def _rows[T](rows: Sequence[T]) -> Sequence[T]:
    if type(rows) not in (list, tuple):
        raise HoldoutError("holdout_rows")
    return rows


def _trips(rows: Sequence[TripStart]) -> Iterator[tuple[TripStart, Fraction]]:
    for row in _rows(rows):
        if (
            type(getattr(row, "trips", None)) is not Decimal
            or not row.trips.is_finite()
            or row.trips < 0
            or not _whole(row.origin_flow)
            or not _whole(row.destination_flow)
            or type(row.origin_zone) is not str
            or type(row.destination_zone) is not str
            or not _whole(row.slot)
            or row.slot >= HOLDOUT_HALF_HOURS
            or not _profile((row.day_type, row.season))
        ):
            raise HoldoutError("holdout_trip")
        yield row, Fraction(row.trips)


def _frame(cells: Sequence[FrameCell]) -> dict[int, set[str]]:
    # Like CheckedInputs.flow_of, use presence cells, not the flow rows.
    zones: dict[int, set[str]] = defaultdict(set)
    for cell in _rows(cells):
        if (
            type(getattr(cell, "resolution", None)) is not int
            or cell.resolution
            not in (HOLDOUT_FLOW_RESOLUTION, *HOLDOUT_PRESENCE_RESOLUTIONS)
            or not _whole(cell.flow_cell)
            or not _zone(cell.zone)
        ):
            raise HoldoutError("holdout_frame")
        if cell.resolution != HOLDOUT_FLOW_RESOLUTION:
            zones[cell.flow_cell].add(cell.zone)
    return zones


def _endpoint(zones: dict[int, set[str]], flow: int, named: str, wrong: str) -> str:
    """The zone that the row names, or the only zone of its flow cell."""
    candidates = zones.get(flow, set())
    if not candidates:
        raise HoldoutError("holdout_flow")
    if named:
        if named not in candidates:
            raise HoldoutError(wrong)
        return named
    if len(candidates) != 1:
        raise HoldoutError("holdout_ambiguous")
    return next(iter(candidates))


def h2(
    trips: Sequence[TripStart],
    frame: Sequence[FrameCell],
    *,
    accidents: dict[int, int],
    crosswalk: dict[int, str],
    confirmed: bool,
    source: SourceChain,
) -> ZonePairs:
    """Pair one year's accident counts with both ends of a regular weekday's trips.

    The confirmed mapping runs from public zone number to frame zone code.
    A published zero is an observation. Missing partners are gaps.
    """
    _source(source, "accident", HOLDOUT_ACCIDENT_YEAR)
    if confirmed is not True:
        raise HoldoutError("holdout_unconfirmed")
    if (
        type(crosswalk) is not dict
        or any(not _whole(k) or not _zone(v) for k, v in crosswalk.items())
        or len(set(crosswalk.values())) != len(crosswalk)
    ):
        raise HoldoutError("holdout_crosswalk")
    if type(accidents) is not dict or any(
        not _whole(k) or not _whole(v) for k, v in accidents.items()
    ):
        raise HoldoutError("holdout_accidents")

    zones = _frame(frame)
    ends: dict[str, Fraction] = defaultdict(Fraction)
    for trip, count in _trips(trips):
        if (trip.day_type, trip.season) != ("weekday", "regular"):
            continue
        origin = _endpoint(zones, trip.origin_flow, trip.origin_zone, "holdout_origin")
        destination = _endpoint(
            zones, trip.destination_flow, trip.destination_zone, "holdout_destination"
        )
        ends[origin] += count
        ends[destination] += count

    paired = tuple(
        (number, crosswalk[number])
        for number in sorted(accidents.keys() & crosswalk.keys())
        if crosswalk[number] in ends
    )
    return ZonePairs(
        observed=tuple(ends[zone] for _, zone in paired),
        target=tuple(Fraction(accidents[number]) for number, _ in paired),
        source=source,
        zones=paired,
        without_accidents=tuple(sorted(ends.keys() - {zone for _, zone in paired})),
        without_trips=tuple(sorted(accidents.keys() - {n for n, _ in paired})),
    )


def h3(
    trips: Sequence[TripStart],
    *,
    days: dict[Profile, int],
    year: int,
    riders: int,
    source: SourceChain,
) -> RiderSweep:
    """Prepare daily pairs. Each represented profile needs an explicit weight."""
    if type(year) is not int or not HOLDOUT_FIRST_YEAR <= year <= HOLDOUT_LAST_YEAR:
        raise HoldoutError("holdout_year")
    _source(source, "transit_monthly", year)
    if not _whole(riders):
        raise HoldoutError("holdout_riders")
    if type(days) is not dict or any(
        not _profile(key) or not _whole(n) for key, n in days.items()
    ):
        raise HoldoutError("holdout_days")
    day_count = date(year, *HOLDOUT_YEAR_END).timetuple().tm_yday
    if sum(days.values()) != day_count:
        raise HoldoutError("holdout_calendar")

    totals: dict[Profile, Fraction] = defaultdict(Fraction)
    for trip, count in _trips(trips):
        totals[trip.day_type, trip.season] += count
    if totals.keys() - days.keys():
        raise HoldoutError("holdout_no_days")
    if any(n and not totals.get(key) for key, n in days.items()):
        raise HoldoutError("holdout_no_trips")

    # Weight each daily person-trip total by its days in the published year.
    annual = sum((totals[key] * n for key, n in days.items() if n), Fraction())
    daily = annual / day_count
    target = Fraction(riders, day_count)
    return RiderSweep(
        tuple(
            DailyRiders((daily * share,), (target,), source, share)
            for share in _PT_SHARES
        )
    )
