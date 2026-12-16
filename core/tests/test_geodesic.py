"""WGS 84 polygon areas and the spherical circle ring.

Behaviour tests: the base has no ``eii_core.geodesic``. A missing module makes
each assertion compare the absent result with the required one.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from itertools import pairwise

import pytest

from eii_core.shapes import great_circle_m, within_radius

# Official geographiclib 2.1 code page: Constants.WGS84_a and WGS84_f.
_EQUATORIAL_RADIUS_M = 6378137.0
_FLATTENING = 1.0 / 298.257223563
_QATAR_SOUTH_DEG = 25.0
_QATAR_NORTH_DEG = 25.5
_QATAR_WEST_DEG = 51.0
_QATAR_EAST_DEG = 51.5
_PARALLEL_SEGMENTS = 256
# Chord-versus-parallel excess at this span is far below a fixed-scale planar error.
_ZONE_BOUND_M2 = 200.0


def _geodesic():
    try:
        import eii_core.geodesic as geodesic
    except ImportError:
        return None
    return geodesic


def _reason(callback: Callable[[], object]) -> str | None:
    try:
        callback()
    except ImportError:
        return None
    except ValueError as error:
        if len(error.args) == 1 and type(error.args[0]) is str:
            return error.args[0]
        return None
    return ""


def _area(rings: Sequence[Sequence[tuple[float, float]]]) -> float:
    geodesic = _geodesic()
    if geodesic is None:
        return float("nan")
    return geodesic.polygon_area_m2(rings)


def _zone_area_m2(south: float, north: float, west: float, east: float) -> float:
    """Ellipsoidal area of a meridian-and-parallel quadrilateral, in square metres.

    The integrand is the product of the meridional and prime-vertical radii
    times the cosine of latitude. Its antiderivative is closed.
    """
    eccentricity_sq = _FLATTENING * (2.0 - _FLATTENING)
    eccentricity = math.sqrt(eccentricity_sq)

    def primitive(latitude_deg: float) -> float:
        sine = math.sin(math.radians(latitude_deg))
        denominator = 1.0 - eccentricity_sq * sine * sine
        return sine / (2.0 * denominator) + math.atanh(eccentricity * sine) / (
            2.0 * eccentricity
        )

    delta_longitude = math.radians(east - west)
    scale = _EQUATORIAL_RADIUS_M * _EQUATORIAL_RADIUS_M * (1.0 - eccentricity_sq)
    return delta_longitude * scale * (primitive(north) - primitive(south))


def _parallel_rectangle(
    south: float, north: float, west: float, east: float, segments: int
) -> tuple[tuple[float, float], ...]:
    """Latitude-longitude ring. North and south edges sample the parallel."""
    step = (east - west) / segments
    south_edge = tuple((south, west + step * index) for index in range(segments + 1))
    north_edge = tuple((north, east - step * index) for index in range(segments + 1))
    return south_edge + north_edge


def test_circle_ring_meets_the_stated_bounds() -> None:
    geodesic = _geodesic()
    centre = (25.3, 51.5)
    for radius in (250.0, 500.0, 1000.0):
        ring = (
            ()
            if geodesic is None
            else geodesic.circle_ring(centre[0], centre[1], radius)
        )
        assert len(ring) == 721 and ring[0] == ring[-1]
        for latitude, longitude in ring[:-1]:
            assert abs(great_circle_m(centre, (latitude, longitude)) - radius) <= 0.001
        sag = radius * (1 - math.cos(math.pi / 720))
        for start, end in pairwise(ring):
            mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            assert within_radius(centre, mid, radius)
            gap = radius - great_circle_m(centre, mid)
            assert 0 <= gap <= sag + 0.001
        fine = (
            ()
            if geodesic is None
            else geodesic.sphere_ring(centre[0], centre[1], radius, 1440)
        )
        coarse = _area((ring,))
        reference = _area((fine,))
        assert abs(coarse - reference) / reference <= 1e-4
    assert within_radius(centre, centre, 250.0)


def test_circle_ring_rejects_a_non_positive_radius() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.circle_ring(0.0, 0.0, 0.0)

    assert _reason(call) == "circle_ring_invalid"


def test_circle_ring_rejects_a_non_float_radius() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.circle_ring(0.0, 0.0, 1)  # type: ignore[arg-type]

    assert _reason(call) == "circle_ring_invalid"


def test_circle_ring_rejects_a_non_finite_radius() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.circle_ring(0.0, 0.0, math.nan)

    assert _reason(call) == "circle_ring_invalid"


def test_polygon_area_rejects_no_rings() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.polygon_area_m2(())

    assert _reason(call) == "polygon_area_empty"


def test_polygon_area_rejects_a_short_ring() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.polygon_area_m2((((0.0, 0.0), (1.0, 1.0)),))

    assert _reason(call) == "polygon_area_empty"


def test_polygon_area_rejects_a_non_positive_net() -> None:
    outer = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0))

    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.polygon_area_m2((outer, outer))

    assert _reason(call) == "polygon_area_empty"


def test_open_and_closed_rings_have_the_same_area() -> None:
    opened = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0))
    closed = (*opened, opened[0])
    assert _area((opened,)) == pytest.approx(_area((closed,)))


def test_hole_area_is_subtracted() -> None:
    """Plant P10 fails this test when a hole is left in the area."""
    outer = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))
    hole = ((0.2, 0.2), (0.2, 0.4), (0.4, 0.4), (0.4, 0.2), (0.2, 0.2))
    whole = _area((outer,))
    opened = _area((outer, hole))
    hole_area = _area((hole,))
    assert opened < whole
    assert opened == pytest.approx(whole - hole_area, rel=1e-9)


def test_qatar_zone_area_matches_ellipsoidal_closed_form() -> None:
    """Plant P7 fails this test when the area is planar.

    The reference is the closed-form area of the WGS 84 zone bounded by the
    same parallels and meridians. It is not a call to the module under test.
    The ring samples each parallel so the geodesic chords stay inside the bound.
    """
    reference = _zone_area_m2(
        _QATAR_SOUTH_DEG, _QATAR_NORTH_DEG, _QATAR_WEST_DEG, _QATAR_EAST_DEG
    )
    ring = _parallel_rectangle(
        _QATAR_SOUTH_DEG,
        _QATAR_NORTH_DEG,
        _QATAR_WEST_DEG,
        _QATAR_EAST_DEG,
        _PARALLEL_SEGMENTS,
    )
    measured = _area((ring,))
    assert measured == pytest.approx(reference, abs=_ZONE_BOUND_M2)
    assert reference > 1.0e9


def _domain(points: Sequence[tuple[float, float]], *, closed: bool) -> str | None:
    def call() -> None:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        geodesic._refuse_unsupported_domain(points, closed=closed)

    return _reason(call)


def test_domain_boundary_latitudes_and_longitudes_are_admitted() -> None:
    geodesic = _geodesic()
    rings = (
        ((80.0, -180.0), (0.0, -170.0), (-80.0, -160.0)),
        ((80.0, 180.0), (0.0, 170.0), (-80.0, 160.0)),
    )
    if geodesic is None:
        admitted = False
    else:
        for ring in rings:
            geodesic._refuse_unsupported_domain(ring, closed=True)
        admitted = True
    assert admitted is True


def test_latitude_above_the_domain_is_refused() -> None:
    points = ((81.0, 0.0), (0.0, 0.0), (0.0, 1.0))
    assert _domain(points, closed=True) == "geodesic_domain_unsupported"


def test_latitude_below_the_domain_is_refused() -> None:
    points = ((-81.0, 0.0), (0.0, 0.0), (0.0, 1.0))
    assert _domain(points, closed=True) == "geodesic_domain_unsupported"


def test_longitude_above_the_domain_is_refused() -> None:
    points = ((0.0, 180.1), (0.0, 180.0), (1.0, 179.0))
    assert _domain(points, closed=True) == "geodesic_domain_unsupported"


def test_non_finite_latitude_is_refused() -> None:
    points = ((math.nan, 0.0), (0.0, 1.0), (1.0, 1.0))
    assert _domain(points, closed=True) == "geodesic_domain_unsupported"


def test_non_finite_longitude_is_refused() -> None:
    points = ((0.0, math.inf), (0.0, 1.0), (1.0, 1.0))
    assert _domain(points, closed=True) == "geodesic_domain_unsupported"


def test_longitude_span_of_half_a_turn_is_refused() -> None:
    points = ((0.0, -90.0), (0.0, 90.0), (1.0, 0.0))
    assert _domain(points, closed=True) == "geodesic_domain_unsupported"


def test_closing_edge_span_is_refused() -> None:
    points = ((0.0, 179.9), (1.0, 0.0), (1.0, -179.9))
    assert _domain(points, closed=True) == "geodesic_domain_unsupported"


def test_longitude_span_just_inside_the_domain_is_admitted() -> None:
    geodesic = _geodesic()
    points = ((0.0, -89.9), (0.0, 90.0), (1.0, 0.0))
    if geodesic is None:
        admitted = False
    else:
        geodesic._refuse_unsupported_domain(points, closed=True)
        admitted = True
    assert admitted is True


def test_floats_keeps_latitude_then_longitude() -> None:
    geodesic = _geodesic()
    converted = () if geodesic is None else geodesic._floats(((25, 51), (25.5, 51.5)))
    assert converted == ((25.0, 51.0), (25.5, 51.5))


def test_sphere_ring_rejects_too_few_vertices() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.sphere_ring(0.0, 0.0, 1.0, 2)

    assert _reason(call) == "circle_ring_invalid"


def test_sphere_ring_rejects_a_non_int_vertex_count() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.sphere_ring(0.0, 0.0, 1.0, 3.0)  # type: ignore[arg-type]

    assert _reason(call) == "circle_ring_invalid"


def test_circle_ring_rejects_a_non_float_latitude() -> None:
    def call() -> object:
        geodesic = _geodesic()
        if geodesic is None:
            raise ImportError
        return geodesic.circle_ring(1, 0.0, 1.0)  # type: ignore[arg-type]

    assert _reason(call) == "circle_ring_invalid"
