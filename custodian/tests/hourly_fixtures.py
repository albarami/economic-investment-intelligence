"""Invented fixtures for the pooled hourly shape, weather and cache identity."""

from __future__ import annotations

import hashlib
from decimal import Decimal
from fractions import Fraction

from eii_custodian.mobility.models import (
    BusynessRow,
    CacheEntry,
    SeasonalProfiles,
    ValidatedWeather,
    VenueGroupLink,
    WeatherConstants,
    WeatherHistoryRule,
    WeatherHourly,
    WeatherUnits,
)

SOURCE = "busy_besttime"
WEATHER_SOURCE = "weather_openmeteo"


def busyness_rows(
    place: str,
    indices: tuple[int, ...],
    *,
    day: str = "monday",
    source: str = SOURCE,
) -> tuple[BusynessRow, ...]:
    """One venue-day of invented rows, one index per hour starting at zero."""
    return tuple(
        BusynessRow(place, day, hour, index, "2025-12-01", "2025-11-30", source)
        for hour, index in enumerate(indices)
    )


def links(*pairs: tuple[str, str]) -> tuple[VenueGroupLink, ...]:
    """Reviewed venue-to-group links: (place_id, group) pairs."""
    return tuple(VenueGroupLink(place, group) for place, group in pairs)


def weather_payload(
    *,
    years: tuple[int, ...] = (2020,),
    summer_temps: tuple[Decimal, ...] | None = None,
    regular_temps: tuple[Decimal, ...] | None = None,
    offset: int = 10800,
) -> ValidatedWeather:
    """An invented validated UTC payload.

    One June day per history year (summer hours once the offset shifts them)
    plus one January day per history year (regular hours).
    """
    summer = summer_temps or (Decimal(20),) * 24
    regular = regular_temps or (Decimal(5),) * 24
    stamps: list[str] = []
    values: list[float] = []
    for year in years:
        for hour in range(24):
            stamps.append(f"{year}-06-15T{hour:02d}:00:00Z")
            values.append(float(summer[hour]))
        for hour in range(24):
            stamps.append(f"{year}-01-15T{hour:02d}:00:00Z")
            values.append(float(regular[hour]))
    return ValidatedWeather(
        WEATHER_SOURCE,
        (25.5, 51.5),
        (25.5, 51.5),
        WeatherHourly(tuple(stamps), tuple(values)),
        WeatherUnits("UTC", "°C"),
        "Asia/Qatar",
        offset,
        "Open-Meteo (CC-BY 4.0) — invented fixture",
        "provider_terms",
        (),
    )


def history_rule(
    years: tuple[int, ...] | None = (2020,),
    location: tuple[Decimal, Decimal] | None = (Decimal("25.5"), Decimal("51.5")),
) -> WeatherHistoryRule:
    return WeatherHistoryRule(years, location)


def cache_bytes(name: str, content: bytes) -> CacheEntry:
    return CacheEntry(name, hashlib.sha256(content).hexdigest())


def shares(*parts: tuple[int, ...]) -> tuple[Fraction, ...]:
    """Shares summing to one, built from integer parts."""
    total = sum(parts)
    return tuple(Fraction(part, total) for part in parts)


def flat_profiles(hours: int, temps: tuple[Decimal, ...]) -> SeasonalProfiles:
    return SeasonalProfiles(temps, temps)


def weather_constants(
    threshold: str = "35", reduction: str = "0.5"
) -> WeatherConstants:
    """The manifest-shaped constants record on invented values."""
    return WeatherConstants(
        Decimal(threshold),
        (Decimal(30), Decimal(40)),
        tuple(Decimal(v) for v in ("30", "35", "40")),
        Decimal(reduction),
        (Decimal(0), Decimal("0.8")),
        tuple(Decimal(v) for v in ("0", "0.5", "0.8")),
    )
