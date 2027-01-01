"""Typical hourly air temperature of two seasons from a held file; switched off.

The method is the one the movement step already uses (document 05, section 12.9). The
history years are the registered ones. The summer window comes from two ANCHORED
entries of the manifest (decision 0313, item 3). No calendar date leaves.
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any, cast

import yaml

from eii_custodian.mobility.hourly import (
    WEATHER_GRID_POINT,
    WEATHER_POINT,
    typical_weather_profiles,
)
from eii_custodian.mobility.models import (
    HOURS,
    MobilityRefusal,
    ValidatedWeather,
    WeatherHistoryRule,
    WeatherHourly,
    WeatherUnits,
)
from eii_custodian.mobility.visitors import DECIMAL_CONTEXT
from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.grids.contracts import GridError
from eii_custodian.publicdata.grids.weather import validate_weather
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.employment.constants import FIELD_PAIR

SOURCE = "weather_openmeteo"
WEATHER_KEY = f"{SOURCE}/2024-2025/point"
PERIOD = ("2024-01-01T00:00", "2025-12-31T23:00")
VARIABLES = ("temperature_2m",)
SEASONS = ("regular", "summer")
INDEX = tuple(f"{season} {hour:02d}" for season in SEASONS for hour in range(HOURS))
WINDOW = {"start": "sched.summer_start", "end": "sched.summer_end"}
UNIT = "degrees Celsius"

Window = tuple[tuple[int, int], tuple[int, int]]


def weather_reviewed_bytes(manifest: Path) -> bytes:
    """Pack the summer window of the manifest; both entries must be ANCHORED."""
    try:
        held = yaml.safe_load(manifest.read_text("utf-8"))
        rows = {name: held[key] for name, key in WINDOW.items()}
        if any(row["status"] != "ANCHORED" for row in rows.values()):
            raise ValueError("public_reviewed")
        packed = json.dumps(
            {name: row["value"] for name, row in rows.items()},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        _window(packed)
    except (OSError, ValueError, yaml.YAMLError, KeyError, TypeError):
        pass
    else:
        return packed
    raise ValueError("public_reviewed")


def hourly_weather_by_season(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> tuple[tuple[str, Decimal], ...]:
    """Return the mean of each local hour, the regular season first, then summer."""
    entry, anchor = _file(files)
    if type(complete_years) is not tuple or complete_years:
        raise ValueError("public_years")
    window = _window(reviewed)
    try:
        weather = _weather(entry, anchor)
        latitude, longitude = (Decimal(str(degrees)) for degrees in WEATHER_POINT)
        rule = WeatherHistoryRule(_years(entry), (latitude, longitude))
        # The last digit of a mean must not depend on the caller's own context.
        with localcontext(DECIMAL_CONTEXT):
            profiles = typical_weather_profiles(weather, rule, window)
        return tuple(zip(INDEX, (*profiles.regular, *profiles.summer), strict=True))
    except (
        ValueError,
        GridError,
        MobilityRefusal,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        ArithmeticError,
    ):
        pass
    # Raise outside the handler so source text is absent even from the context.
    raise ValueError("public_computation")


def _file(files: tuple[tuple[Entry, PublicAnchor], ...]) -> tuple[Entry, PublicAnchor]:
    if type(files) is tuple and len(files) == 1:
        pair = files[0]
        if (
            type(pair) is tuple
            and len(pair) == FIELD_PAIR
            and type(pair[0]) is Entry
            and type(pair[1]) is PublicAnchor
            and (pair[0].key, pair[0].source_id) == (WEATHER_KEY, SOURCE)
            and (pair[0].period_first, pair[0].period_last) == PERIOD
            and pair[0].variables == VARIABLES
            and pair[0].point == WEATHER_POINT
        ):
            return pair
    raise ValueError("public_files")


def _years(entry: Entry) -> tuple[int, ...]:
    """The history years are the years of the registered period."""
    first, last = (
        datetime.fromisoformat(end).year
        for end in (entry.period_first, entry.period_last)
    )
    return tuple(range(first, last + 1))


def _window(reviewed: bytes | None) -> Window:
    if type(reviewed) is not bytes:
        raise ValueError("public_reviewed")
    try:
        held = json_body(reviewed)
        if type(held) is dict and set(held) == set(WINDOW):
            start, end = _day(held["start"]), _day(held["end"])
            if start <= end:
                return start, end
    except (ValueError, TypeError, RecursionError):
        pass
    raise ValueError("public_reviewed")


def _day(text: object) -> tuple[int, int]:
    """A day and a month in words; the leap year only lets 29 February stand."""
    if type(text) is not str:
        raise ValueError("public_reviewed")
    day = datetime.strptime(f"{text} 2000", "%d %B %Y")
    return day.month, day.day


def _weather(entry: Entry, anchor: PublicAnchor) -> ValidatedWeather:
    if sha256_hex(anchor.payload) != anchor.sha256:
        raise ValueError("source_hash")
    # The strict reader refuses a repeated name; the validator takes plain numbers only.
    json_body(anchor.payload)
    held = validate_weather(
        cast("dict[str, Any]", json.loads(anchor.payload)),
        cast("tuple[float, float]", entry.point),
        entry.period_first,
        entry.period_last,
    )
    if tuple(held["provider_coordinates"]) != WEATHER_GRID_POINT:
        raise ValueError("source_place")
    return ValidatedWeather(
        source_id=held["source_id"],
        requested_coordinates=tuple(held["requested_coordinates"]),
        provider_coordinates=tuple(held["provider_coordinates"]),
        hourly=WeatherHourly(
            tuple(held["hourly"]["time"]), tuple(held["hourly"]["temperature_2m"])
        ),
        hourly_units=WeatherUnits(**held["hourly_units"]),
        timezone=held["timezone"],
        utc_offset_seconds=held["utc_offset_seconds"],
        attribution=held["attribution"],
        licence_basis=held["licence_basis"],
        release_tables=tuple(held["release_tables"]),
    )
