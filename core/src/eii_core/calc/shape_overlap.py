"""Geodesic overlap of a drawn shape with official geographies.

Shapely intersects straight segments in the degree plane. Those vertices are
a planar approximation. Each resulting part is then measured with
``polygon_area_m2`` on the WGS 84 ellipsoid. A circle is replaced by the
720-vertex spherical ring before that intersection.

A geography that only touches the shape, or misses it, is kept and its
intersection area is zero. A geography whose geodesic area is not positive is
refused with ``polygon_area_empty``. This module does not return C18
``NO_DATA`` and it does not call ``apportion``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from eii_core.calc.apportion import Lineage
from eii_core.geodesic import (
    _floats,
    _refuse_unsupported_domain,
    circle_ring,
    polygon_area_m2,
)

_SHAPE_EMPTY = "shape_empty"
_SHAPE_INVALID = "shape_invalid"
_AREA_EMPTY = "polygon_area_empty"
_NO_AREA = frozenset(
    {"Point", "LineString", "LinearRing", "MultiPoint", "MultiLineString"}
)


@dataclass(frozen=True)
class Circle:
    """Centre in degrees, latitude then longitude, and a radius in metres."""

    latitude: float
    longitude: float
    radius_m: float


@dataclass(frozen=True)
class PolygonShape:
    """Latitude-longitude rings. The first ring is the exterior; later rings are holes."""

    rings: tuple[tuple[tuple[float, float], ...], ...]


@dataclass(frozen=True)
class MultiPolygonShape:
    """Disjoint polygon parts of one drawn shape."""

    parts: tuple[PolygonShape, ...]


@dataclass(frozen=True)
class Geography:
    """One official geography, its polygon parts and its boundary lineage."""

    code: str
    parts: tuple[PolygonShape, ...]
    lineage: Lineage


@dataclass(frozen=True)
class Overlap:
    """Geodesic areas in square metres, with the geography's lineage unchanged."""

    code: str
    area_m2: Decimal
    intersection_m2: Decimal
    geometry_lineage: Lineage


def shape_overlap(
    shape: PolygonShape | MultiPolygonShape | Circle,
    geographies: tuple[Geography, ...],
) -> tuple[Overlap, ...]:
    """Return every geography's area and its intersection with ``shape``.

    Results follow the input order, including a zero intersection. Areas are
    exact ``Decimal`` conversions of the measured floats, in square metres.

    Raises:
        ValueError: ``shape_empty``, ``shape_invalid``, ``circle_ring_invalid``,
            ``geodesic_domain_unsupported`` or ``polygon_area_empty``.
    """
    drawn = _drawn(shape)
    return tuple(_overlap(drawn, geography) for geography in geographies)


def _planar(latitude: float, longitude: float) -> tuple[float, float]:
    """Shapely's planar axes are longitude, then latitude. {deg}"""
    return (longitude, latitude)


def _drawn(
    shape: PolygonShape | MultiPolygonShape | Circle,
) -> tuple[BaseGeometry, ...]:
    if isinstance(shape, Circle):
        return (_circle(shape),)
    if isinstance(shape, PolygonShape):
        return (_polygon(shape),)
    if isinstance(shape, MultiPolygonShape):
        if not shape.parts:
            raise ValueError(_SHAPE_EMPTY)
        return tuple(_polygon(part) for part in shape.parts)
    raise ValueError(_SHAPE_INVALID)


def _circle(shape: Circle) -> BaseGeometry:
    centre = (shape.latitude, shape.longitude)
    _refuse_unsupported_domain((centre,), closed=False)
    ring = circle_ring(shape.latitude, shape.longitude, shape.radius_m)
    _refuse_unsupported_domain(ring, closed=True)
    return _polygon(PolygonShape((ring,)))


def _polygon(shape: PolygonShape) -> BaseGeometry:
    rings = _checked_rings(shape.rings)
    polygon = _with_holes(rings)
    if not polygon.is_valid:
        raise ValueError(_SHAPE_INVALID)
    return polygon


def _with_holes(
    rings: Sequence[Sequence[tuple[float, float]]],
) -> BaseGeometry:
    """Shell minus each hole. The installed stub's Polygon takes the shell only."""
    shell = [_planar(latitude, longitude) for latitude, longitude in rings[0]]
    polygon: BaseGeometry = Polygon(shell)
    for ring in rings[1:]:
        hole = [_planar(latitude, longitude) for latitude, longitude in ring]
        polygon = polygon.difference(Polygon(hole))
    return polygon


def _checked_rings(
    rings: Sequence[Sequence[tuple[float, float]]],
) -> tuple[tuple[tuple[float, float], ...], ...]:
    if not rings or any(len(ring) < 3 for ring in rings):
        raise ValueError(_SHAPE_EMPTY)
    checked = tuple(_floats(ring) for ring in rings)
    for ring in checked:
        _refuse_unsupported_domain(ring, closed=True)
    return checked


def _overlap(drawn: tuple[BaseGeometry, ...], geography: Geography) -> Overlap:
    if not geography.parts:
        raise ValueError(_AREA_EMPTY)
    area = Decimal(0)
    shared = Decimal(0)
    for part in geography.parts:
        rings = _geography_rings(part)
        area += Decimal.from_float(_part_area_m2(rings))
        shared += _intersection_m2(drawn, _with_holes(rings))
    return Overlap(geography.code, area, shared, geography.lineage)


def _geography_rings(
    part: PolygonShape,
) -> tuple[tuple[tuple[float, float], ...], ...]:
    checked = tuple(_floats(ring) for ring in part.rings)
    for ring in checked:
        _refuse_unsupported_domain(ring, closed=True)
    return checked


def _part_area_m2(rings: Sequence[Sequence[tuple[float, float]]]) -> float:
    """Geodesic area of one geography part, holes subtracted. {m2}"""
    return polygon_area_m2(rings)


def _intersection_m2(drawn: tuple[BaseGeometry, ...], part: BaseGeometry) -> Decimal:
    """Geodesic area of the planar intersection. {m2}"""
    total = Decimal(0)
    for piece in drawn:
        shared = piece.intersection(part)
        for rings in _parts(shared):
            total += Decimal.from_float(_piece_or_zero(rings))
    return total


def _piece_or_zero(rings: Sequence[Sequence[tuple[float, float]]]) -> float:
    """Geodesic piece area, or zero when the piece has no positive area. {m2}"""
    try:
        return _intersection_piece_m2(rings)
    except ValueError as error:
        if error.args == (_AREA_EMPTY,):
            return 0.0
        raise


def _intersection_piece_m2(
    rings: Sequence[Sequence[tuple[float, float]]],
) -> float:
    """Geodesic area of one intersection polygon. {m2}"""
    return polygon_area_m2(rings)


def _parts(
    geom: BaseGeometry,
) -> tuple[tuple[tuple[tuple[float, float], ...], ...], ...]:
    if geom.is_empty or geom.geom_type in _NO_AREA:
        return ()
    return _from_mapping(geom.__geo_interface__)


def _from_mapping(
    payload: dict[str, object],
) -> tuple[tuple[tuple[tuple[float, float], ...], ...], ...]:
    kind = payload.get("type")
    if kind == "Polygon":
        rings = _coordinate_rings(payload.get("coordinates"))
        return (rings,) if rings else ()
    if kind == "MultiPolygon":
        groups = payload.get("coordinates")
        if not isinstance(groups, (list, tuple)):
            return ()
        return tuple(rings for group in groups if (rings := _coordinate_rings(group)))
    if kind == "GeometryCollection":
        items = payload.get("geometries")
        if not isinstance(items, (list, tuple)):
            return ()
        return tuple(
            rings
            for item in items
            if isinstance(item, dict)
            for rings in _from_mapping(item)
        )
    return ()


def _coordinate_rings(
    value: object,
) -> tuple[tuple[tuple[float, float], ...], ...] | None:
    if not isinstance(value, (list, tuple)) or not value:
        return None
    rings: list[tuple[tuple[float, float], ...]] = []
    for ring in value:
        if not isinstance(ring, (list, tuple)):
            return None
        points: list[tuple[float, float]] = []
        for pair in ring:
            decoded = _pair(pair)
            if decoded is None:
                return None
            points.append(decoded)
        if len(points) >= 3:
            rings.append(tuple(points))
    return tuple(rings) if rings else None


def _pair(value: object) -> tuple[float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    x, y = value[0], value[1]
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return None
    return _latitude_longitude(float(x), float(y))


def _latitude_longitude(x: float, y: float) -> tuple[float, float]:
    """Read a Shapely vertex: x is longitude and y is latitude. {deg}"""
    longitude = x
    latitude = y
    return (latitude, longitude)
