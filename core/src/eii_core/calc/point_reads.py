"""MTH-127 point reads: nearest places, reach counts, zone and multiple.

Callers pass release rows. Distances reuse the sphere functions of
``eii_core.shapes``. Nothing here reads a file, a clock or the environment.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Decimal
from functools import lru_cache

from eii_core.shapes import (
    Polygon,
    PreparedPolygon,
    exact_point,
    great_circle_m,
    within_radius,
)

METHOD_ID = "MTH-127"
METHOD_VERSION = "MTH-127-v1"
PERIOD_ABSENT = "period_not_published"
DISTANCE_KIND = "straight_line_on_sphere"
NO_COVERAGE = "no_coverage"
ROWS_EMPTY = "rows_empty"
NO_ZONE = "no_zone"
NO_MULTIPLE = "no_multiple"
PLANNED_STATION = "planned_station"
CENTRE = "centre"
_LAT_MIN = -90.0
_LAT_MAX = 90.0
_LON_MIN = -180.0
_LON_MAX = 180.0
_METRE = Decimal("1")
# An outline of this many corners is kept in its exact form; a smaller one is
# made exact for each point. A release holds some three hundred of them.
_LONG_OUTLINE = 256
type _Rings = tuple[tuple[tuple[float, float], ...], ...]
type _Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class SourceRef:
    """Published source identity of one input row."""

    source_id: str
    retrieval_date: str
    period: str | None


@dataclass(frozen=True)
class PointFeature:
    """One published point feature handed over by the caller."""

    key: str
    name_en: str | None
    name_ar: str | None
    latitude: object
    longitude: object
    source: SourceRef
    feature_kind: str | None = None


@dataclass(frozen=True)
class ZoneFeature:
    """One published zone polygon handed over by the caller."""

    key: str
    name_en: str | None
    name_ar: str | None
    rings: object
    source: SourceRef


@dataclass(frozen=True)
class ZoneMultiple:
    """Published electricity multiple of one zone, or its recorded absence."""

    zone_key: str
    multiple: Decimal | None
    year_before: int | None
    year_after: int | None
    absent_reason: str | None
    source: SourceRef


@dataclass(frozen=True)
class PointRead:
    """One point-read result. A missing coverage state carries no number."""

    state: str
    reason: str | None
    value: object
    unit: str | None
    period: str | None
    method_id: str
    method_version: str
    sources: tuple[SourceRef, ...]
    distance_kind: str | None = None
    keys: tuple[str, ...] = ()
    distance_m: int | None = None
    distance_m_unrounded: float | None = None
    items: tuple[object, ...] = ()
    shared_edge: bool = False
    year_before: int | None = None
    year_after: int | None = None


def nearest_health_centre(
    point: tuple[object, object], rows: Sequence[PointFeature]
) -> PointRead:
    """Nearest health centre or centres, ties kept, unrounded distances."""
    query = _query_point(point)
    checked = _checked_points(rows, kind=CENTRE)
    if not checked:
        return _empty_read()
    return _nearest_read(query, checked)


def centres_within_reach(
    point: tuple[object, object],
    rows: Sequence[PointFeature],
    reach_m: object,
) -> PointRead:
    """Count and list of centres inside a closed reach, nearest first."""
    query = _query_point(point)
    reach = _reach(reach_m)
    checked = _checked_points(rows, kind=CENTRE)
    if not checked:
        return _empty_read()
    measured = _measured(query, checked)
    inside = [
        item
        for item in measured
        if within_radius(query, (item[1].latitude_f, item[1].longitude_f), float(reach))
    ]
    inside.sort(key=lambda item: (item[0], item[1].key))
    listed = tuple((item[1].key, item[0], _shown_metres(item[0])) for item in inside)
    sources = _sources(checked)
    return PointRead(
        state="ok",
        reason=None,
        value=len(listed),
        unit="count",
        period=_period(sources),
        method_id=METHOD_ID,
        method_version=METHOD_VERSION,
        sources=sources,
        distance_kind=DISTANCE_KIND,
        items=listed,
    )


def nearest_planned_rail_station(
    point: tuple[object, object], rows: Sequence[PointFeature]
) -> PointRead:
    """Nearest planned station. A line or protection zone refuses the call."""
    query = _query_point(point)
    checked = _checked_points(rows, kind=PLANNED_STATION)
    if not checked:
        return _empty_read()
    return _nearest_read(query, checked)


def zone_of_point(
    point: tuple[object, object], rows: Sequence[ZoneFeature]
) -> PointRead:
    """Every zone that holds the point, edge included, in key order."""
    query = _query_point(point)
    checked = _checked_zones(rows)
    if not checked:
        return _empty_read()
    query_exact = exact_point(query[0], query[1])
    forms = [
        (zone, _prepared(zone.rings)) for zone in checked if _in_box(query, zone.box)
    ]
    found = [(zone, form) for zone, form in forms if form.holds(query_exact)]
    held = [zone for zone, _ in found]
    sources_all = _sources(checked)
    if not held:
        return PointRead(
            state=NO_ZONE,
            reason=NO_ZONE,
            value=None,
            unit=None,
            period=_period(sources_all),
            method_id=METHOD_ID,
            method_version=METHOD_VERSION,
            sources=sources_all,
        )
    keys = tuple(sorted(zone.key for zone in held))
    sources = _sources(held)
    on_boundary = sum(1 for _, form in found if form.on_boundary(query_exact))
    return PointRead(
        state="ok",
        reason=None,
        value=keys,
        unit=None,
        period=_period(sources),
        method_id=METHOD_ID,
        method_version=METHOD_VERSION,
        sources=sources,
        keys=keys,
        shared_edge=on_boundary >= 2,
    )


def multipart_zone_of_point(
    point: tuple[object, object], rows: Sequence[ZoneFeature]
) -> PointRead:
    """``zone_of_point`` for rows whose ``rings`` holds complete polygon parts.

    One part stands for its zone, so a key, a source and a boundary count once
    for each zone, however many of its parts hold the point.
    """
    zones: list[ZoneFeature] = []
    for row in rows:
        if type(row.rings) is not tuple or not row.rings:
            raise ValueError("position_invalid")
        parts = [replace(row, rings=rings) for rings in row.rings]
        zones.append(parts[0] if len(parts) == 1 else _holding_part(point, parts))
    return zone_of_point(point, zones)


def electricity_multiple_of_zone(row: ZoneMultiple) -> PointRead:
    """Pass through the published multiple, or the zone's recorded reason."""
    _require_source(row.source)
    sources = _unique_sorted((row.source,))
    period = _period(sources)
    if row.multiple is None:
        if type(row.absent_reason) is not str or row.absent_reason.strip() == "":
            raise ValueError("multiple_reason_missing")
        return PointRead(
            state=NO_MULTIPLE,
            reason=row.absent_reason,
            value=None,
            unit=None,
            period=period,
            method_id=METHOD_ID,
            method_version=METHOD_VERSION,
            sources=sources,
        )
    if row.year_before is None or row.year_after is None:
        raise ValueError("multiple_years_missing")
    return PointRead(
        state="ok",
        reason=None,
        value=row.multiple,
        unit="ratio",
        period=period,
        method_id=METHOD_ID,
        method_version=METHOD_VERSION,
        sources=sources,
        year_before=row.year_before,
        year_after=row.year_after,
    )


@dataclass(frozen=True)
class _Point:
    key: str
    latitude_f: float
    longitude_f: float
    source: SourceRef


@dataclass(frozen=True)
class _Zone:
    key: str
    rings: _Rings
    box: _Box
    source: SourceRef


def _query_point(point: tuple[object, object]) -> tuple[float, float]:
    if type(point) is not tuple or len(point) != 2:
        raise ValueError("position_invalid")
    return (_coord(point[0], _LAT_MIN, _LAT_MAX), _coord(point[1], _LON_MIN, _LON_MAX))


def _coord(value: object, low: float, high: float) -> float:
    if type(value) is int:
        number = float(value)
    elif type(value) is float:
        number = value
    else:
        raise ValueError("position_invalid")
    if not math.isfinite(number) or number < low or number > high:
        raise ValueError("position_invalid")
    return number


def _reach(reach_m: object) -> int:
    if type(reach_m) is not int or reach_m <= 0:
        raise ValueError("reach_invalid")
    return reach_m


def _require_source(source: SourceRef) -> None:
    if type(source.source_id) is not str or not source.source_id:
        raise ValueError("source_missing")
    if type(source.retrieval_date) is not str or not source.retrieval_date:
        raise ValueError("source_missing")


def _checked_points(
    rows: Sequence[PointFeature], *, kind: str | None
) -> tuple[_Point, ...]:
    seen: set[str] = set()
    checked: list[_Point] = []
    for row in rows:
        _require_source(row.source)
        if row.key in seen:
            raise ValueError("feature_key_duplicate")
        seen.add(row.key)
        if kind is not None and row.feature_kind != kind:
            raise ValueError("feature_kind_invalid")
        checked.append(
            _Point(
                row.key,
                _coord(row.latitude, _LAT_MIN, _LAT_MAX),
                _coord(row.longitude, _LON_MIN, _LON_MAX),
                row.source,
            )
        )
    return tuple(checked)


def _checked_zones(rows: Sequence[ZoneFeature]) -> tuple[_Zone, ...]:
    seen: set[str] = set()
    checked: list[_Zone] = []
    for row in rows:
        _require_source(row.source)
        if row.key in seen:
            raise ValueError("feature_key_duplicate")
        seen.add(row.key)
        rings, box = _checked(row.rings)
        checked.append(_Zone(row.key, rings, box, row.source))
    return tuple(checked)


def _holding_part(
    point: tuple[object, object], parts: Sequence[ZoneFeature]
) -> ZoneFeature:
    """A part that holds the point, one with it inside before one with it on an edge.

    Every part is read, so a broken later part still refuses.
    """
    held = [part for part in parts if zone_of_point(point, (part,)).keys]
    query = exact_point(*_query_point(point))
    inside = [
        part
        for part in held
        if not _prepared(_checked(part.rings)[0]).on_boundary(query)
    ]
    return (inside or held or parts)[0]


def _once_in_a_row(
    corners: tuple[tuple[float, float], ...],
) -> tuple[tuple[float, float], ...]:
    """Keep one of each corner that stands twice or more in a row."""
    kept: list[tuple[float, float]] = []
    for corner in corners:
        if not kept or kept[-1] != corner:
            kept.append(corner)
    return tuple(kept)


def _different_corner_count(ring: tuple[tuple[float, float], ...]) -> int:
    """How many corners the ring has, a closing repeat counted once."""
    body = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
    return len(set(body))


def _checked(rings: object) -> tuple[_Rings, _Box]:
    """The checked corners of an outline and the box of its outer ring."""
    try:
        # Equality alone aliases nested bool/Decimal corners with int/float ones.
        # Retaining rings in the key prevents reuse of its identity while cached.
        return _checked_once(rings, id(rings))
    except TypeError:
        # A list in the place of a tuple cannot be kept and is no outline.
        raise ValueError("position_invalid") from None


def check_outline(rings: object) -> None:
    """Check one outline before the first point asks about it, and make a long one."""
    checked = _checked(rings)[0]
    if _is_long(checked):
        _prepared(checked)


@lru_cache(maxsize=16_384)
def _checked_once(rings: object, _identity: int) -> tuple[_Rings, _Box]:
    """Check every corner of an outline; the outlines of a release do not change.

    A corner is a float, which is exact: a point outside the closed box of the
    outer ring is outside the outline, by the same exact comparison.
    """
    if type(rings) is not tuple or not rings:
        raise ValueError("position_invalid")
    corners: list[tuple[tuple[float, float], ...]] = []
    boxes: list[_Box] = []
    for ring in rings:
        if type(ring) is not tuple or len(ring) < 3:
            raise ValueError("position_invalid")
        lats: list[float] = []
        lons: list[float] = []
        for vertex in ring:
            if type(vertex) is not tuple or len(vertex) != 2:
                raise ValueError("position_invalid")
            lats.append(_coord(vertex[0], _LAT_MIN, _LAT_MAX))
            lons.append(_coord(vertex[1], _LON_MIN, _LON_MAX))
        cleaned = _once_in_a_row(tuple(zip(lats, lons, strict=True)))
        if _different_corner_count(cleaned) < 3:
            raise ValueError("position_invalid")
        corners.append(cleaned)
        held_lats = [corner[0] for corner in cleaned]
        held_lons = [corner[1] for corner in cleaned]
        boxes.append((min(held_lats), min(held_lons), max(held_lats), max(held_lons)))
    return tuple(corners), boxes[0]


def _in_box(point: tuple[float, float], box: _Box) -> bool:
    south, west, north, east = box
    return south <= point[0] <= north and west <= point[1] <= east


def _is_long(rings: _Rings) -> bool:
    return sum(len(ring) for ring in rings) >= _LONG_OUTLINE


def _prepared(rings: _Rings) -> PreparedPolygon:
    """The exact form of a checked outline whose box holds the point.

    A long one is made once, most of them already by ``check_outline`` at the
    start. Small ones are made for each point and cannot take its place.
    """
    if _is_long(rings):
        return PreparedPolygon.kept(rings)
    return PreparedPolygon(_polygon(rings))


def _polygon(rings: _Rings) -> Polygon:
    """The exact corners of a checked outline."""
    return tuple(tuple(exact_point(lat, lon) for lat, lon in ring) for ring in rings)


def _measured(
    query: tuple[float, float], rows: Sequence[_Point]
) -> list[tuple[float, _Point]]:
    return [
        (great_circle_m(query, (row.latitude_f, row.longitude_f)), row) for row in rows
    ]


def _nearest_read(query: tuple[float, float], rows: Sequence[_Point]) -> PointRead:
    measured = _measured(query, rows)
    best = min(item[0] for item in measured)
    winners = [item[1] for item in measured if item[0] == best]
    keys = tuple(sorted(row.key for row in winners))
    sources = _sources(winners)
    return PointRead(
        state="ok",
        reason=None,
        value=keys,
        unit="metres",
        period=_period(sources),
        method_id=METHOD_ID,
        method_version=METHOD_VERSION,
        sources=sources,
        distance_kind=DISTANCE_KIND,
        keys=keys,
        distance_m=_shown_metres(best),
        distance_m_unrounded=best,
    )


def _shown_metres(distance_m: float) -> int:
    return int(
        Decimal.from_float(distance_m).quantize(_METRE, rounding=ROUND_HALF_EVEN)
    )


def _sources(rows: Sequence[_Point] | Sequence[_Zone]) -> tuple[SourceRef, ...]:
    return _unique_sorted(tuple(row.source for row in rows))


def _unique_sorted(sources: Sequence[SourceRef]) -> tuple[SourceRef, ...]:
    unique = {
        (item.source_id, item.retrieval_date, item.period): item for item in sources
    }
    return tuple(unique[key] for key in sorted(unique, key=_source_order))


def _source_order(
    key: tuple[str, str, str | None],
) -> tuple[str, str, str]:
    return (key[0], key[1], "" if key[2] is None else key[2])


def _period(sources: Sequence[SourceRef]) -> str:
    periods = {item.period for item in sources}
    published = {period for period in periods if period is not None}
    if not published:
        return PERIOD_ABSENT
    if None in periods or len(published) != 1:
        raise ValueError("period_ambiguous")
    return next(iter(published))


def _empty_read() -> PointRead:
    return PointRead(
        state=NO_COVERAGE,
        reason=ROWS_EMPTY,
        value=None,
        unit=None,
        period=PERIOD_ABSENT,
        method_id=METHOD_ID,
        method_version=METHOD_VERSION,
        sources=(),
    )
