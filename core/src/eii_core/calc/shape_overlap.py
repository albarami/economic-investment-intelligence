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

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import cast

from shapely.geometry import shape as planar_shape
from shapely.geometry.base import BaseGeometry

from eii_core.calc.apportion import Lineage
from eii_core.geodesic import (
    _refuse_unsupported_domain,
    circle_ring,
    polygon_area_m2,
)

_SHAPE_EMPTY = "shape_empty"
_SHAPE_INVALID = "shape_invalid"
_AREA_EMPTY = "polygon_area_empty"

type _Rings = tuple[tuple[tuple[float, float], ...], ...]


@dataclass(frozen=True)
class Circle:
    """Centre in degrees, latitude then longitude, and a radius in metres."""

    latitude: float
    longitude: float
    radius_m: float


@dataclass(frozen=True)
class PolygonShape:
    """Latitude-longitude rings. The first ring is the exterior; later rings are holes."""

    rings: _Rings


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
    drawn = _geometry(_drawn_parts(shape), empty=_SHAPE_EMPTY, invalid=_SHAPE_INVALID)
    # Validate the entire batch before the first overlay.
    boundaries = tuple(
        _geometry(g.parts, empty=_AREA_EMPTY, invalid=_AREA_EMPTY) for g in geographies
    )
    return tuple(
        Overlap(
            geography.code,
            _area_m2(boundary),
            _area_m2(drawn.intersection(boundary)),
            geography.lineage,
        )
        for geography, boundary in zip(geographies, boundaries, strict=True)
    )


def _drawn_parts(
    shape: PolygonShape | MultiPolygonShape | Circle,
) -> tuple[PolygonShape, ...]:
    if isinstance(shape, Circle):
        centre = (shape.latitude, shape.longitude)
        _refuse_unsupported_domain((centre,), closed=False)
        ring = circle_ring(*centre, shape.radius_m)
        return (PolygonShape((ring,)),)
    if isinstance(shape, PolygonShape):
        return (shape,)
    if isinstance(shape, MultiPolygonShape):
        return shape.parts
    raise ValueError(_SHAPE_INVALID)


def _geometry(
    parts: tuple[PolygonShape, ...], *, empty: str, invalid: str
) -> BaseGeometry:
    """Validate shells, their holes and the relation between islands together."""
    if not parts:
        raise ValueError(empty)
    polygons = tuple(_reverse_axes(_checked_rings(part, empty)) for part in parts)
    if len(polygons) == 1:
        geometry = planar_shape({"type": "Polygon", "coordinates": polygons[0]})
    else:
        geometry = planar_shape({"type": "MultiPolygon", "coordinates": polygons})
    if not geometry.is_valid:
        raise ValueError(invalid)
    return geometry


def _checked_rings(part: PolygonShape, empty: str) -> _Rings:
    if not part.rings or any(len(ring) < 3 for ring in part.rings):
        raise ValueError(empty)
    return tuple(_refuse_unsupported_domain(ring, closed=True) for ring in part.rings)


def _reverse_axes(rings: _Rings) -> _Rings:
    """Exchange latitude-longitude and Shapely's longitude-latitude in degrees."""
    return tuple(tuple((second, first) for first, second in ring) for ring in rings)


def _area_m2(geometry: BaseGeometry) -> Decimal:
    """Sum positive polygon measurements exactly. Empty and contact give zero."""
    if geometry.is_empty:
        return Decimal(0)
    total = Fraction()
    for polygon in _parts(geometry.__geo_interface__):
        measured = polygon_area_m2(_reverse_axes(polygon))
        total += Fraction.from_float(measured)

    # A sum of binary floats has denominator 2**places. Multiply by 5**places
    # to obtain the exact decimal coefficient without using the caller's context.
    places = total.denominator.bit_length() - 1
    coefficient = total.numerator * 5**places
    return Decimal((0, Decimal(coefficient).as_tuple().digits, -places))


def _parts(mapping: dict[str, object]) -> Iterator[_Rings]:
    """Read polygon coordinates from Shapely, ignoring point and line contacts."""
    kind = mapping["type"]
    if kind == "Polygon":
        yield cast(_Rings, mapping["coordinates"])
    elif kind == "MultiPolygon":
        yield from cast(tuple[_Rings, ...], mapping["coordinates"])
    elif kind == "GeometryCollection":
        for item in cast(list[dict[str, object]], mapping["geometries"]):
            yield from _parts(item)
