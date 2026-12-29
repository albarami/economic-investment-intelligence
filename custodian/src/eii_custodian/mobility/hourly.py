"""Pooled hourly shape, typical weather, hourly gap and cache identity."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import cast

from eii_custodian.mobility.models import (
    HOURS,
    BusynessRow,
    CacheEntry,
    CalibrationFit,
    MobilityRefusal,
    PooledDayShape,
    PooledShapes,
    SeasonalProfiles,
    ShapeWeight,
    ValidatedWeather,
    VenueGroupLink,
    WeatherConstants,
    WeatherHistoryRule,
    WeatherUnits,
)
from eii_custodian.mobility.visitors import DECIMAL_CONTEXT, fraction_to_decimal

DAY_TYPES = ("weekday", "friday", "saturday")
WEEKDAY_NAMES = (
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
)
DAY_TYPE_OF = {name: "weekday" for name in WEEKDAY_NAMES[:5]}
DAY_TYPE_OF.update({"friday": "friday", "saturday": "saturday"})
SHA_HEX = re.compile(r"[0-9a-f]{64}")


def _check_rows(rows: Sequence[object]) -> tuple[BusynessRow, ...]:
    for row in rows:
        if type(row) is not BusynessRow:
            raise MobilityRefusal("person_row")
        if (
            type(row.hour) is not int
            or not 0 <= row.hour < HOURS
            or type(row.busyness_index) is not int
            or not 0 <= row.busyness_index <= 100
            or row.day_of_week not in WEEKDAY_NAMES
            or not row.place_id
            or not row.source_id
            or (
                row.provider_updated_on is not None
                and type(row.provider_updated_on) is not str
            )
        ):
            raise MobilityRefusal("invalid_probability")
    return cast(tuple[BusynessRow, ...], tuple(rows))


def pool_hourly_shape(
    rows: Sequence[object],
    links: Sequence[object],
    minimum: int | None,
    *,
    hours: int = HOURS,
    entry: CacheEntry | None = None,
) -> PooledShapes:
    """Pool kept venue-days into one shape per category group and day type.

    Every venue-day is normalized by its own daily sum, venue shapes are the
    mean over that venue's kept days of a day type, and venues are averaged
    with equal weight. Shares are the MTH-92 comparison form summing to one;
    weights are the SYN-86 generator form, share times the hour count, mean
    one. Groups below ``minimum`` keep the flat shape and are not anchors.
    """
    if type(minimum) is not int or minimum < 2:
        raise MobilityRefusal("missing_calibration")
    checked = _check_rows(rows)
    link: dict[str, str] = {}
    for item in links:
        if type(item) is not VenueGroupLink:
            raise MobilityRefusal("person_row")
        link[item.place_id] = item.category_group
    venue_days: dict[tuple[str, str], list[BusynessRow]] = defaultdict(list)
    for row in checked:
        if row.place_id not in link:
            raise MobilityRefusal("unmapped_category")
        if row.hour >= hours:
            raise MobilityRefusal("invalid_probability")
        venue_days[(row.place_id, row.day_of_week)].append(row)
    # venue -> day_type -> list of venue-day share vectors.
    venue_shape_days: dict[tuple[str, str], list[tuple[Fraction, ...]]] = defaultdict(
        list
    )
    for (place, day_name), day_rows in venue_days.items():
        counts = [0] * hours
        seen = [False] * hours
        for row in day_rows:
            counts[row.hour] = row.busyness_index
            seen[row.hour] = True
        if not all(seen):
            continue
        total = sum(counts)
        if total == 0:
            continue
        shares = tuple(Fraction(value, total) for value in counts)
        venue_shape_days[(place, DAY_TYPE_OF[day_name])].append(shares)
    # venue -> day_type -> venue shape (equal weight over kept venue-days).
    venue_shapes: dict[tuple[str, str], tuple[Fraction, ...]] = {}
    for key, days in venue_shape_days.items():
        venue_shapes[key] = tuple(
            Fraction(sum(day[h] for day in days), len(days)) for h in range(hours)
        )
    groups = sorted(set(link.values()))
    kept: dict[tuple[str, str], list[tuple[Fraction, ...]]] = defaultdict(list)
    for (place, day_type), shape in venue_shapes.items():
        kept[(link[place], day_type)].append(shape)
    out: list[PooledDayShape] = []
    sources = tuple(sorted({row.source_id for row in checked}))
    for group in groups:
        for day_type in DAY_TYPES:
            shapes = kept.get((group, day_type), [])
            if len(shapes) >= minimum:
                pooled = tuple(
                    Fraction(sum(shape[h] for shape in shapes), len(shapes))
                    for h in range(hours)
                )
                pooled_total = sum(pooled, Fraction(0))
                shares = tuple(value / pooled_total for value in pooled)
                weights = tuple(value * hours for value in shares)
                out.append(
                    PooledDayShape(group, day_type, shares, weights, len(shapes), True)
                )
            else:
                flat = tuple(Fraction(1, hours) for _ in range(hours))
                out.append(
                    PooledDayShape(
                        group,
                        day_type,
                        flat,
                        tuple(Fraction(1) for _ in range(hours)),
                        len(shapes),
                        False,
                    )
                )
    lineage = (
        ("mob.hourly_shape_by_category", "ANCHORED"),
        ("mob.hourly_shape_min_venues", "ASSUMED"),
    )
    retrieved = tuple(sorted({row.retrieved_on for row in checked}))
    return PooledShapes(tuple(out), minimum, sources, lineage, entry, retrieved)


POOLED_LINEAGE = (
    ("mob.hourly_shape_by_category", "ANCHORED"),
    ("mob.hourly_shape_min_venues", "ASSUMED"),
)


def pooled_shape_weights(pooled: object) -> tuple[ShapeWeight, ...]:
    """The generator form: one ShapeWeight per (category, day type, hour).

    The generator boundary enforces the pooling provenance: a minimum of at
    least two venues, at least that many kept venues on every pooled day, the
    declared (entry key, status) lineage pairs and the named input entry. A
    hand-built or single-venue result is refused, never admitted.
    """
    if (
        type(pooled) is not PooledShapes
        or type(pooled.minimum) is not int
        or pooled.minimum < 2
        or any(day.pooled and day.kept_venues < pooled.minimum for day in pooled.days)
        or not all(pair in pooled.lineage for pair in POOLED_LINEAGE)
        or type(pooled.input_entry) is not CacheEntry
    ):
        raise MobilityRefusal("missing_calibration")
    rows: list[ShapeWeight] = []
    for day in pooled.days:
        hours = len(day.weights)
        flat_weights = tuple(Fraction(1) for _ in range(hours))
        flat_shares = tuple(Fraction(1, hours) for _ in range(hours)) if hours else ()
        if (
            hours == 0
            or len(day.shares) != hours
            or day.kept_venues < 0
            or (day.pooled and day.kept_venues < pooled.minimum)
            or (not day.pooled and day.kept_venues >= pooled.minimum)
            or (not day.pooled and day.weights != flat_weights)
            or (not day.pooled and day.shares != flat_shares)
            or sum(day.shares, Fraction(0)) != 1
            or day.weights != tuple(value * hours for value in day.shares)
        ):
            raise MobilityRefusal("missing_calibration")
        for hour, weight in enumerate(day.weights):
            rows.append(
                ShapeWeight(
                    day.category,
                    day.day_type,
                    hour,
                    fraction_to_decimal(weight),
                    day.pooled,
                    day.kept_venues,
                    pooled.minimum,
                )
            )
    return tuple(rows)


def typical_weather_profiles(
    payload: object,
    history: WeatherHistoryRule,
    summer_window: tuple[tuple[int, int], tuple[int, int]],
    *,
    hours: int = HOURS,
) -> SeasonalProfiles:
    """Typical local hourly temperatures by season from a validated payload.

    UTC stamps are shifted by the payload's offset into local time; hours of
    the history years inside the summer window mean into ``summer``, the rest
    into ``regular``. No calendar date survives in the result.
    """
    if type(payload) is not ValidatedWeather:
        raise MobilityRefusal("weather_datetime")
    if type(
        payload.hourly_units
    ) is not WeatherUnits or payload.hourly_units != WeatherUnits("UTC", "°C"):
        raise MobilityRefusal("missing_calibration")
    if (
        type(history) is not WeatherHistoryRule
        or history.years is None
        or not history.years
        or history.location is None
        or tuple(Decimal(str(v)) for v in payload.requested_coordinates)
        != tuple(history.location)
    ):
        raise MobilityRefusal("missing_calibration")
    years = set(history.years)
    offset = timedelta(seconds=payload.utc_offset_seconds)
    start, end = summer_window
    sums: dict[str, list[Decimal]] = {
        "regular": [Decimal(0)] * hours,
        "summer": [Decimal(0)] * hours,
    }
    counts: dict[str, list[int]] = {"regular": [0] * hours, "summer": [0] * hours}
    times = payload.hourly.time
    temps = payload.hourly.temperature_2m
    if len(times) != len(temps):
        raise MobilityRefusal("missing_calibration")
    for stamp, temp in zip(times, temps, strict=True):
        try:
            local = (
                datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
                + offset
            )
        except (ValueError, TypeError) as exc:
            raise MobilityRefusal("weather_datetime") from exc
        if local.year not in years:
            continue
        season = "summer" if start <= (local.month, local.day) <= end else "regular"
        with localcontext(DECIMAL_CONTEXT):
            sums[season][local.hour] += Decimal(str(temp))
        counts[season][local.hour] += 1
    profiles: dict[str, tuple[Decimal, ...]] = {}
    for season in ("regular", "summer"):
        if any(count == 0 for count in counts[season]):
            raise MobilityRefusal("missing_calibration")
        profiles[season] = tuple(
            sums[season][h] / counts[season][h] for h in range(hours)
        )
    return SeasonalProfiles(profiles["regular"], profiles["summer"])


def _weather_range_ok(bounds: object) -> bool:
    """A declared range is a tuple of two Decimals, lower not above upper."""
    return (
        type(bounds) is tuple
        and len(bounds) == 2
        and all(type(bound) is Decimal for bound in bounds)
        and bounds[0] <= bounds[1]
    )


def _weather_sweep_ok(sweep: object, bounds: tuple[Decimal, Decimal]) -> bool:
    """Every declared sweep value is a Decimal inside the declared range."""
    return (
        type(sweep) is tuple
        and bool(sweep)
        and all(
            type(item) is Decimal and bounds[0] <= item <= bounds[1] for item in sweep
        )
    )


def weather_factors(
    generator_weights: Sequence[Decimal],
    seasonal_profile: Sequence[Decimal],
    constants: WeatherConstants,
) -> tuple[Fraction, ...]:
    """Normalized outdoor attraction factors, shape-weighted mean one.

    A hot hour (temperature at or over the threshold) takes ``1 - reduction``;
    the raw factors are divided by their shape-weighted mean so the day's
    shape-weighted total is unchanged. Reduction zero is the identity. The
    constants must lie inside their declared manifest ranges.
    """
    if not seasonal_profile or len(seasonal_profile) != len(generator_weights):
        raise MobilityRefusal("missing_calibration")
    if (
        type(constants) is not WeatherConstants
        or type(constants.heat_threshold) is not Decimal
        or type(constants.heat_reduction) is not Decimal
        or not _weather_range_ok(constants.threshold_range)
        or not _weather_range_ok(constants.reduction_range)
        or not _weather_sweep_ok(constants.threshold_sweep, constants.threshold_range)
        or not _weather_sweep_ok(constants.reduction_sweep, constants.reduction_range)
        or not constants.threshold_range[0]
        <= constants.heat_threshold
        <= constants.threshold_range[1]
        or not constants.reduction_range[0]
        <= constants.heat_reduction
        <= constants.reduction_range[1]
        or any(type(value) is not Decimal for value in generator_weights)
        or any(type(value) is not Decimal for value in seasonal_profile)
    ):
        raise MobilityRefusal("invalid_probability")
    threshold = constants.heat_threshold
    reduction = constants.heat_reduction
    weights = [Fraction(w) for w in generator_weights]
    if any(w < 0 for w in weights) or sum(weights) == 0:
        raise MobilityRefusal("missing_calibration")
    raw = [
        Fraction(1) - Fraction(reduction) if temp >= threshold else Fraction(1)
        for temp in seasonal_profile
    ]
    mean = Fraction(sum(w * r for w, r in zip(weights, raw, strict=True)), sum(weights))
    if mean == 0:
        raise MobilityRefusal("impossible_margin")
    return tuple(r / mean for r in raw)


def hourly_gap(
    simulated_shares: Sequence[Fraction],
    pooled_shares: Sequence[Fraction],
    tolerance: Fraction | None,
    *,
    category: str = "",
    day_type: str = "",
) -> CalibrationFit:
    """F21: the largest hourly share difference, in percentage points.

    Equality at the tolerance passes. A missing tolerance refuses; shapes that
    are not partitions of the same nonzero size refuse rather than compare.
    """
    if tolerance is None:
        raise MobilityRefusal("missing_calibration")
    if (
        len(simulated_shares) != len(pooled_shares)
        or not simulated_shares
        or any(v < 0 for v in simulated_shares)
        or any(v < 0 for v in pooled_shares)
        or sum(simulated_shares) != 1
        or sum(pooled_shares) != 1
    ):
        raise MobilityRefusal("invalid_probability")
    gap = (
        max(abs(a - b) for a, b in zip(simulated_shares, pooled_shares, strict=True))
        * 100
    )
    return CalibrationFit(category, day_type, gap, tolerance, gap <= tolerance)


def public_cache_identity(entries: Sequence[CacheEntry]) -> str:
    """The deterministic digest of the supplied cache membership.

    The set is the caller's verified entry list; it is never walked. Empty
    sets, duplicate names and malformed hashes refuse.
    """
    if not entries:
        raise MobilityRefusal("cache_identity_mismatch")
    names: list[str] = []
    for entry in entries:
        if (
            type(entry) is not CacheEntry
            or not entry.name
            or not SHA_HEX.fullmatch(entry.sha256)
        ):
            raise MobilityRefusal("cache_identity_mismatch")
        names.append(entry.name)
    if len(set(names)) != len(names):
        raise MobilityRefusal("cache_identity_mismatch")
    canonical = json.dumps(
        sorted(
            [{"name": e.name, "sha256": e.sha256} for e in entries],
            key=lambda row: row["name"],
        ),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()
