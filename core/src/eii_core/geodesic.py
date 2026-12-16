"""WGS 84 polygon areas and the spherical ring of a circle.

``PolygonArea`` measures each ring on ``Geodesic.WGS84`` and subtracts holes.
``circle_ring`` places 720 vertices on the sphere of ``EARTH_RADIUS_M``. The
ring is that approximation, not an ellipsoidal disk. Lengths, contact rules
and the exact clip are not part of this module.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction

from geographiclib.geodesic import Geodesic
from geographiclib.polygonarea import PolygonArea

from eii_core.shapes import EARTH_RADIUS_M

CIRCLE_VERTICES = 720
_ANTIPODAL_DISTANCE_M = math.pi * EARTH_RADIUS_M
# Absolute latitude and longitude of the supported overlap domain. {deg}
DOMAIN_LATITUDE = 80.0
DOMAIN_LONGITUDE = 180.0
GEODESIC_DOMAIN_REFUSED = "geodesic_domain_unsupported"
_GEODESIC = Geodesic.WGS84


def circle_ring(
    latitude: float, longitude: float, radius_m: float
) -> tuple[tuple[float, float], ...]:
    """Closed ring at azimuths 0, 0.5, ..., 359.5 degrees on ``EARTH_RADIUS_M``."""
    return sphere_ring(latitude, longitude, radius_m, CIRCLE_VERTICES)


def sphere_ring(
    latitude: float, longitude: float, radius_m: float, vertices: int
) -> tuple[tuple[float, float], ...]:
    """Closed spherical ring with a positive radius short of the antipode."""
    if (
        type(vertices) is not int
        or vertices < 3
        or type(radius_m) is not float
        or not math.isfinite(radius_m)
        or radius_m <= 0
        or radius_m >= _ANTIPODAL_DISTANCE_M
        or any(
            type(value) is not float or not math.isfinite(value)
            for value in (latitude, longitude)
        )
    ):
        raise ValueError("circle_ring_invalid")
    step = 360.0 / vertices
    points = tuple(
        _destination(latitude, longitude, step * index, radius_m)
        for index in range(vertices)
    )
    return (*points, points[0])


def polygon_area_m2(rings: Sequence[Sequence[tuple[float, float]]]) -> float:
    """Geodesic area in square metres. Each later ring is a hole and is subtracted.

    The value is a WGS 84 geodesic area, in square metres.
    """
    if not rings or any(len(ring) < 3 for ring in rings):
        raise ValueError("polygon_area_empty")
    area = _ring_area_m2(rings[0]) - sum(_ring_area_m2(ring) for ring in rings[1:])
    if not math.isfinite(area) or area <= 0:
        raise ValueError("polygon_area_empty")
    return area


def _float_pair(point: tuple[float, float]) -> tuple[float, float]:
    """Convert both ordinates before indexing or doing coordinate arithmetic."""
    if not isinstance(point, (tuple, list)) or len(point) != 2:
        raise ValueError(GEODESIC_DOMAIN_REFUSED)
    if any(type(value) not in (int, float, Decimal, Fraction) for value in point):
        raise ValueError(GEODESIC_DOMAIN_REFUSED)
    latitude, longitude = point
    try:
        return float(latitude), float(longitude)
    except (OverflowError, ValueError):
        raise ValueError(GEODESIC_DOMAIN_REFUSED) from None


def _floats(piece: Sequence[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """Latitude then longitude, in degrees."""
    return tuple(_float_pair(point) for point in piece)


def _refuse_unsupported_domain(
    points: Sequence[tuple[float, float]],
    *,
    closed: bool,
) -> tuple[tuple[float, float], ...]:
    """Return the converted points after checking the overlap domain.

    Absolute latitude above 80 degrees, absolute longitude above 180 degrees,
    and a non-finite coordinate are refused. A segment, including a ring's
    implicit closing edge, that spans 180 degrees of longitude or more is
    refused. The length cap of a clipped line is not applied.
    """
    checked = _floats(points)
    previous: tuple[float, float] | None = None
    for here in checked:
        if not abs(here[0]) <= DOMAIN_LATITUDE:
            raise ValueError(GEODESIC_DOMAIN_REFUSED)
        if not abs(here[1]) <= DOMAIN_LONGITUDE:
            raise ValueError(GEODESIC_DOMAIN_REFUSED)
        if previous is not None:
            _refuse_unsupported_segment(previous, here)
        previous = here
    if closed and checked and checked[-1] != checked[0]:
        _refuse_unsupported_segment(checked[-1], checked[0])
    return checked


def _refuse_unsupported_segment(
    start: tuple[float, float], end: tuple[float, float]
) -> None:
    if abs(end[1] - start[1]) >= 180.0:
        raise ValueError(GEODESIC_DOMAIN_REFUSED)


def _destination(
    latitude: float, longitude: float, azimuth_deg: float, distance_m: float
) -> tuple[float, float]:
    """Point reached on the sphere of ``EARTH_RADIUS_M``. Returns degrees."""
    arc = distance_m / EARTH_RADIUS_M
    bearing = math.radians(azimuth_deg)
    lat1 = math.radians(latitude)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(arc)
        + math.cos(lat1) * math.sin(arc) * math.cos(bearing)
    )
    lon2 = math.radians(longitude) + math.atan2(
        math.sin(bearing) * math.sin(arc) * math.cos(lat1),
        math.cos(arc) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), math.degrees(lon2)


def _ring_area_m2(ring: Sequence[tuple[float, float]]) -> float:
    """Absolute geodesic area of one ring, in square metres."""
    polygon = PolygonArea(_GEODESIC)
    points = _floats(ring)
    if points[0] == points[-1]:
        points = points[:-1]
    for latitude, longitude in points:
        polygon.AddPoint(latitude, longitude)
    _count, _perimeter, area = polygon.Compute(sign=True)
    measured = abs(float(area))
    if not math.isfinite(measured):
        raise ValueError("polygon_area_empty")
    return measured
