"""Document 05 §12.5. The published clocks, separate from the cube's choices.

Use the base schedule day (Sunday to Thursday is "weekday"). A rail query
names the day service opened, including when asking about the following
morning. None means the row gives no answer for that half hour.
"""

import calendar
from dataclasses import dataclass
from datetime import MAXYEAR
from itertools import pairwise
from pathlib import Path

from eii_custodian.mobility.cube import _in_window, employer_bus_open, in_windows
from eii_custodian.mobility.door import text, typed_mapping, whole
from eii_custodian.mobility.inputs import (
    DAY_MINUTES,
    HOUR_MINUTES,
    _clock_minutes,
    _lookup,
    _schedule,
    _yaml_document,
)
from eii_custodian.mobility.models import (
    HALF_HOURS,
    HOURS,
    OFFICE_DAYS,
    SLOT_MINUTES,
    MobilityRefusal,
    Schedule,
)
from eii_custodian.mobility.visitors import _clock_day

# Half-open minutes from midnight on the day the window begins.
type Window = tuple[int, int]
type MonthDay = tuple[int, int]


@dataclass(frozen=True)
class PublishedRules:
    schedule: Schedule
    summer: tuple[MonthDay, MonthDay]
    government_work: Window
    government_arrival: Window
    metro: Window
    metro_friday: Window
    tram: Window
    tram_friday: Window
    bus_passengers_over: int
    doha_bars: tuple[Window, ...]
    ramadan_year: int
    ramadan_government: Window
    ramadan_week_minutes: int
    ramadan_metro: Window
    ramadan_metro_friday_start: int
    ramadan_tram_friday: Window


def _anchor(document: object, key: str, *sources: str) -> object:
    entry = _lookup(document, "sched." + key)
    if isinstance(entry, dict):
        if entry.get("source_ids") != list(sources):
            raise MobilityRefusal("missing_provenance")
        fields = entry.keys() - {"source_ids", "source_keys"}
        if fields == {"status", "value"} and entry["status"] == "ANCHORED":
            return entry["value"]
    raise MobilityRefusal("missing_calibration")


def _count(value: object, maximum: int | None = None) -> int:
    count = whole(value)
    if not count or (maximum is not None and count > maximum):
        raise MobilityRefusal("invalid_count")
    return count


def _clock(value: object) -> int:
    clock = text(value)
    minutes = _clock_minutes(clock)
    if minutes % SLOT_MINUTES or len(clock) != len("HH:MM"):
        raise MobilityRefusal("invalid_clock")
    return minutes


def _window(
    document: object, key: str, source: str, *, overnight: bool = False
) -> Window:
    value = text(_anchor(document, key, source))
    opening, _, closing = value.partition(" to ")
    end_clock = closing.removesuffix(" next day")
    start, end = _clock(opening), _clock(end_clock)
    marked = closing != end_clock
    if marked != overnight or end == start or (end < start) != overnight:
        raise MobilityRefusal("invalid_window")
    return start, end + DAY_MINUTES if marked else end


def cube_hours(document: object) -> tuple[int, int, int]:
    """Only the S25 ban and the S28 daily cap enter the existing cube."""
    start, end = _window(document, "outdoor_ban", "S25")
    hours = _count(_anchor(document, "ramadan_private_daily_hours", "S28"), HOURS)
    return start, end, hours * HOUR_MINUTES


def doha_windows(document: object) -> tuple[Window, ...]:
    """The three S26 windows, once for the cube's buses and for the rules here."""
    windows = tuple(
        _window(document, key, "S26")
        for key in ("doha_morning", "doha_midday", "doha_evening")
    )
    if any(first[1] > second[0] for first, second in pairwise(windows)):
        raise MobilityRefusal("invalid_window")
    return windows


def _summer(document: object) -> tuple[MonthDay, MonthDay]:
    opening = _anchor(document, "summer_start", "S25")
    closing = _anchor(document, "summer_end", "S25")
    try:
        start = _clock_day(opening)
        end = _clock_day(closing)
    except (MobilityRefusal, ValueError, OverflowError):
        # Discard any calendar exception and the day it may carry.
        pass
    else:
        if start > end:
            raise MobilityRefusal("invalid_window")
        return start, end
    raise MobilityRefusal("missing_calibration")


def load_published_rules(path: Path) -> PublishedRules:
    """Admit the named intervals and limits from one manifest read."""
    document = _yaml_document(path)
    schedule = _schedule(document)
    whole(_anchor(document, "friday_closure_minutes", "S23"))
    for name in ("friday_prayer_start", "school_day_start", "school_day_end"):
        entry = typed_mapping(_lookup(document, "sched." + name))
        if entry.get("status") != "ASSUMED" or entry.get("source_ids", []) != []:
            raise MobilityRefusal("missing_calibration")
    year = _count(_anchor(document, "ramadan_work_year", "S27", "S28"), MAXYEAR)
    if _count(_anchor(document, "ramadan_rail_year", "S29"), MAXYEAR) != year:
        raise MobilityRefusal("invalid_year")
    week_hours = _count(
        _anchor(document, "ramadan_private_weekly_hours", "S28"),
        HOURS * len(calendar.day_name),
    )
    week_minutes = week_hours * HOUR_MINUTES
    if week_minutes < schedule.ramadan_work_minutes:
        raise MobilityRefusal("invalid_count")
    return PublishedRules(
        schedule=schedule,
        summer=_summer(document),
        government_work=_window(document, "government_work", "S22"),
        government_arrival=_window(document, "government_arrival", "S22"),
        metro=_window(document, "metro", "S24", overnight=True),
        metro_friday=_window(document, "metro_friday", "S24", overnight=True),
        tram=_window(document, "tram", "S24", overnight=True),
        tram_friday=_window(document, "tram_friday", "S24", overnight=True),
        bus_passengers_over=_count(
            _anchor(document, "doha_bus_passengers_over", "S26")
        ),
        doha_bars=schedule.large_vehicle_windows,
        ramadan_year=year,
        ramadan_government=_window(document, "ramadan_government", "S27"),
        ramadan_week_minutes=week_minutes,
        ramadan_metro=_window(document, "ramadan_metro", "S29", overnight=True),
        ramadan_metro_friday_start=_clock(
            _anchor(document, "ramadan_metro_friday_start", "S29")
        ),
        ramadan_tram_friday=_window(
            document, "ramadan_tram_friday", "S29", overnight=True
        ),
    )


def government_working(
    day: str, season: str, slot: int, rules: PublishedRules, *, arrival: bool = False
) -> bool | None:
    """S22 and S27. The Ramadan row gives no flexible arrival window."""
    if day not in OFFICE_DAYS:
        return False
    if season == "ramadan":
        return None if arrival else _in_window(slot, *rules.ramadan_government)
    window = rules.government_arrival if arrival else rules.government_work
    return _in_window(slot, *window)


def ramadan_private_work_allowed(
    daily_minutes: int, weekly_minutes: int, rules: PublishedRules
) -> bool:
    """S28. Both maxima are inclusive."""
    return (
        whole(daily_minutes) <= rules.schedule.ramadan_work_minutes
        and whole(weekly_minutes) <= rules.ramadan_week_minutes
    )


def rail_service(
    day: str,
    season: str,
    slot: int,
    rules: PublishedRules,
    *,
    tram: bool,
    next_day: bool = False,
) -> bool | None:
    """S24. Set next_day for a slot after midnight of this service day."""
    if season == "ramadan":
        return ramadan_rail_service(day, slot, rules, tram=tram, next_day=next_day)
    if tram:
        window = rules.tram_friday if day == "friday" else rules.tram
    else:
        window = rules.metro_friday if day == "friday" else rules.metro
    return _in_window(slot + HALF_HOURS if next_day else slot, *window)


def ramadan_rail_service(
    day: str, slot: int, rules: PublishedRules, *, tram: bool, next_day: bool = False
) -> bool | None:
    """S29. Friday metro has only an opening. Other days have no tram window."""
    service_slot = slot + HALF_HOURS if next_day else slot
    if day != "friday":
        return None if tram else _in_window(service_slot, *rules.ramadan_metro)
    if tram:
        return _in_window(service_slot, *rules.ramadan_tram_friday)
    minute = service_slot * SLOT_MINUTES
    opening = rules.ramadan_metro_friday_start
    return minute == opening if minute <= opening else None


def lorry_barred(
    slot: int, rules: PublishedRules, *, inside_doha: bool, permit: bool
) -> bool:
    """S26. All lorries are subject to the same three windows."""
    return inside_doha and not permit and in_windows(slot, rules.doha_bars)


def bus_barred(
    slot: int,
    passengers: int,
    rules: PublishedRules,
    *,
    inside_doha: bool,
    permit: bool,
) -> bool:
    """S26. Only buses above the passenger threshold share the lorry bar."""
    return whole(passengers) > rules.bus_passengers_over and lorry_barred(
        slot, rules, inside_doha=inside_doha, permit=permit
    )


def employer_bus_allowed(slot: int, rules: PublishedRules, *, returning: bool) -> bool:
    """S26. Large unpermitted bus in Doha, from or back to accommodation."""
    return employer_bus_open(slot, rules.doha_bars, returning=returning)
