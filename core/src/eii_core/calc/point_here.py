"""MTH-127 beside the point reads: the boxes of outlines and the listed places.

Callers pass release rows. Nothing here reads a file, a clock or the
environment, and no figure is moved off its own geography: a box only says
which rows the exact test of ``eii_core.calc.point_reads`` has to look at.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from eii_core.calc.point_reads import (
    _LAT_MAX,
    _LAT_MIN,
    _LON_MAX,
    _LON_MIN,
    PointFeature,
    _checked_points,
    _coord,
    _measured,
    _query_point,
    _shown_metres,
)

Box = tuple[float, float, float, float]


def box_of(parts: object) -> Box:
    """South, west, north and east of every ring of every part of one outline."""
    latitudes: list[float] = []
    longitudes: list[float] = []
    for part in _filled(parts):
        for ring in _filled(part):
            for vertex in _filled(ring):
                if type(vertex) is not tuple or len(vertex) != 2:
                    raise ValueError("position_invalid")
                latitudes.append(_coord(vertex[0], _LAT_MIN, _LAT_MAX))
                longitudes.append(_coord(vertex[1], _LON_MIN, _LON_MAX))
    return (min(latitudes), min(longitudes), max(latitudes), max(longitudes))


def _filled(value: object) -> tuple[object, ...]:
    if type(value) is not tuple or not value:
        raise ValueError("position_invalid")
    return value


@dataclass(frozen=True)
class TableBoxes:
    """The key and the box of every row of one table, and no geometry."""

    keys: tuple[str, ...]
    south: tuple[float, ...]
    west: tuple[float, ...]
    north: tuple[float, ...]
    east: tuple[float, ...]

    @classmethod
    def of(cls, rows: Iterable[tuple[str, Box]]) -> TableBoxes:
        keys: list[str] = []
        sides: tuple[list[float], list[float], list[float], list[float]] = (
            [],
            [],
            [],
            [],
        )
        for key, box in rows:
            keys.append(key)
            for side, value in zip(sides, box, strict=True):
                side.append(value)
        if len(set(keys)) != len(keys):
            raise ValueError("feature_key_duplicate")
        return cls(tuple(keys), *(tuple(side) for side in sides))

    def __len__(self) -> int:
        return len(self.keys)


def holding(boxes: TableBoxes, latitude: object, longitude: object) -> tuple[str, ...]:
    """The keys whose box holds the point, its edge included, in the given order."""
    lat, lon = _query_point((latitude, longitude))
    return tuple(
        key
        for key, south, west, north, east in zip(
            boxes.keys, boxes.south, boxes.west, boxes.north, boxes.east, strict=True
        )
        if south <= lat <= north and west <= lon <= east
    )


def listed_nearest_first(
    point: tuple[object, object], rows: Sequence[PointFeature], limit: object
) -> tuple[int, tuple[tuple[str, float, int], ...]]:
    """The count of every row, and the nearest ``limit`` with the metres shown.

    The order is the unrounded distance and then the key, so two rows that
    show one rounded distance keep the order of their own distances.
    """
    if type(limit) is not int or limit <= 0:
        raise ValueError("limit_invalid")
    query = _query_point(point)
    measured = _measured(query, _checked_points(rows, kind=None))
    measured.sort(key=lambda item: (item[0], item[1].key))
    return len(measured), tuple(
        (row.key, distance, _shown_metres(distance))
        for distance, row in measured[:limit]
    )


def newest_period(periods: Iterable[str]) -> str | None:
    """The newest of the published periods, which sort as their text; or none."""
    return max(periods, default=None)


def newest_total(rows: Sequence[tuple[str, object]]) -> tuple[str, int] | None:
    """The newest period and the exact sum of its counts; no row has no total."""
    total = 0
    newest = newest_period(period for period, _count in rows)
    for period, count in rows:
        if type(count) is not int or count < 0:
            raise ValueError("count_invalid")
        if period == newest:
            total += count
    return None if newest is None else (newest, total)
