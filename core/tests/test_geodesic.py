"""WGS 84 polygon areas and the spherical circle ring."""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise
from unittest.mock import patch

import pytest
from geodesic_cases import refusal, zone_area_m2

import eii_core.geodesic as geodesic
from eii_core.shapes import EARTH_RADIUS_M, great_circle_m, within_radius

_QATAR_SOUTH_DEG = 25.0
_QATAR_NORTH_DEG = 25.5
_QATAR_WEST_DEG = 51.0
_QATAR_EAST_DEG = 51.5
_PARALLEL_SEGMENTS = 256
# Chord-versus-parallel excess at this span is far below a fixed-scale planar error.
_ZONE_BOUND_M2 = 200.0


def _parallel_rectangle(
    south: float, north: float, west: float, east: float, segments: int
) -> tuple[tuple[float, float], ...]:
    """Latitude-longitude ring. North and south edges sample the parallel."""
    step = (east - west) / segments
    south_edge = tuple((south, west + step * index) for index in range(segments + 1))
    north_edge = tuple((north, east - step * index) for index in range(segments + 1))
    return south_edge + north_edge


def test_circle_ring_meets_the_stated_bounds() -> None:
    centre = (25.3, 51.5)
    for radius in (250.0, 500.0, 1000.0):
        ring = geodesic.circle_ring(centre[0], centre[1], radius)
        assert len(ring) == 721 and ring[0] == ring[-1]
        for latitude, longitude in ring[:-1]:
            assert abs(great_circle_m(centre, (latitude, longitude)) - radius) <= 0.001
        sag = radius * (1 - math.cos(math.pi / 720))
        for start, end in pairwise(ring):
            mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            assert within_radius(centre, mid, radius)
            gap = radius - great_circle_m(centre, mid)
            assert 0 <= gap <= sag + 0.001
        fine = geodesic.sphere_ring(centre[0], centre[1], radius, 1440)
        coarse = geodesic.polygon_area_m2((ring,))
        reference = geodesic.polygon_area_m2((fine,))
        assert abs(coarse - reference) / reference <= 1e-4
    assert within_radius(centre, centre, 250.0)


def test_nudged_circle_vertex_is_outside() -> None:
    centre = (25.3, 51.5)
    outside = geodesic.circle_ring(*centre, 250.0)[0]
    nudged = (outside[0] + 0.01, outside[1])
    assert great_circle_m(centre, nudged) > 250.0
    assert not within_radius(centre, nudged, 250.0)


def test_circle_just_short_of_the_antipode_is_admitted() -> None:
    radius = math.nextafter(math.pi * EARTH_RADIUS_M, 0.0)
    ring = geodesic.circle_ring(0.0, 0.0, radius)
    assert len(ring) == 721 and ring[0] == ring[-1]


@pytest.mark.parametrize(
    "radius",
    [
        math.pi * EARTH_RADIUS_M,
        math.nextafter(math.pi * EARTH_RADIUS_M, math.inf),
        math.tau * EARTH_RADIUS_M + 250.0,
    ],
    ids=["at", "above", "wrapped"],
)
def test_antipodal_radius_is_refused_before_destination(radius: float) -> None:
    with patch.object(
        geodesic, "_destination", wraps=geodesic._destination
    ) as destination:
        reason = refusal(lambda: geodesic.circle_ring(0.0, 0.0, radius))
    assert reason == "circle_ring_invalid"
    destination.assert_not_called()


def test_circle_ring_rejects_a_non_positive_radius() -> None:
    def call() -> object:
        return geodesic.circle_ring(0.0, 0.0, 0.0)

    assert refusal(call) == "circle_ring_invalid"


def test_circle_ring_rejects_a_non_float_radius() -> None:
    def call() -> object:
        return geodesic.circle_ring(0.0, 0.0, 1)  # type: ignore[arg-type]

    assert refusal(call) == "circle_ring_invalid"


def test_circle_ring_rejects_a_non_finite_radius() -> None:
    def call() -> object:
        return geodesic.circle_ring(0.0, 0.0, math.nan)

    assert refusal(call) == "circle_ring_invalid"


def test_polygon_area_rejects_no_rings() -> None:
    def call() -> object:
        return geodesic.polygon_area_m2(())

    assert refusal(call) == "polygon_area_empty"


def test_polygon_area_rejects_a_short_ring() -> None:
    def call() -> object:
        return geodesic.polygon_area_m2((((0.0, 0.0), (1.0, 1.0)),))

    assert refusal(call) == "polygon_area_empty"


def test_polygon_area_rejects_a_non_positive_net() -> None:
    outer = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0))

    def call() -> object:
        return geodesic.polygon_area_m2((outer, outer))

    assert refusal(call) == "polygon_area_empty"


def test_nonfinite_ring_measurement_is_refused() -> None:
    triangle = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0))
    with patch.object(geodesic.PolygonArea, "Compute", return_value=(3, 1.0, math.nan)):
        assert (
            refusal(lambda: geodesic.polygon_area_m2((triangle,)))
            == "polygon_area_empty"
        )


@pytest.mark.parametrize(
    "point",
    [(0.0,), (0.0, "x"), (10**400, 0.0)],
    ids=["short", "text", "huge"],
)
def test_malformed_point_is_refused_before_measurement(
    point: tuple[float, float],
) -> None:
    triangle = (point, (0.0, 1.0), (1.0, 1.0))
    assert (
        refusal(lambda: geodesic.polygon_area_m2((triangle,)))
        == "geodesic_domain_unsupported"
    )


def test_open_and_closed_rings_have_the_same_area() -> None:
    opened = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0))
    closed = (*opened, opened[0])
    assert geodesic.polygon_area_m2((opened,)) == pytest.approx(
        geodesic.polygon_area_m2((closed,))
    )


def test_hole_area_is_subtracted() -> None:
    """Plant P10 fails this test when a hole is left in the area."""
    outer = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))
    hole = ((0.2, 0.2), (0.2, 0.4), (0.4, 0.4), (0.4, 0.2), (0.2, 0.2))
    whole = geodesic.polygon_area_m2((outer,))
    opened = geodesic.polygon_area_m2((outer, hole))
    hole_area = geodesic.polygon_area_m2((hole,))
    assert opened < whole
    assert opened == pytest.approx(whole - hole_area, rel=1e-9)


def test_qatar_zone_area_matches_ellipsoidal_closed_form() -> None:
    """Plant P7 fails this test when the area is planar.

    The reference is the closed-form area of the WGS 84 zone bounded by the
    same parallels and meridians. It is not a call to the module under test.
    The ring samples each parallel so the geodesic chords stay inside the bound.
    """
    reference = zone_area_m2(
        _QATAR_SOUTH_DEG, _QATAR_NORTH_DEG, _QATAR_WEST_DEG, _QATAR_EAST_DEG
    )
    ring = _parallel_rectangle(
        _QATAR_SOUTH_DEG,
        _QATAR_NORTH_DEG,
        _QATAR_WEST_DEG,
        _QATAR_EAST_DEG,
        _PARALLEL_SEGMENTS,
    )
    measured = geodesic.polygon_area_m2((ring,))
    assert measured == pytest.approx(reference, abs=_ZONE_BOUND_M2)
    assert reference > 1.0e9


def _domain(points: Sequence[tuple[float, float]], *, closed: bool) -> str:
    def call() -> None:
        geodesic._refuse_unsupported_domain(points, closed=closed)

    return refusal(call)


def test_domain_boundary_latitudes_and_longitudes_are_admitted() -> None:
    rings = (
        ((80.0, -180.0), (0.0, -170.0), (-80.0, -160.0)),
        ((80.0, 180.0), (0.0, 170.0), (-80.0, 160.0)),
    )
    for ring in rings:
        assert _domain(ring, closed=True) == "accepted"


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
    points = ((0.0, -89.9), (0.0, 90.0), (1.0, 0.0))
    assert _domain(points, closed=True) == "accepted"


def test_floats_keeps_latitude_then_longitude() -> None:
    converted = geodesic._floats(((25, 51), (25.5, 51.5)))
    assert converted == ((25.0, 51.0), (25.5, 51.5))


def test_sphere_ring_rejects_too_few_vertices() -> None:
    def call() -> object:
        return geodesic.sphere_ring(0.0, 0.0, 1.0, 2)

    assert refusal(call) == "circle_ring_invalid"


def test_sphere_ring_rejects_a_non_int_vertex_count() -> None:
    def call() -> object:
        return geodesic.sphere_ring(0.0, 0.0, 1.0, 3.0)  # type: ignore[arg-type]

    assert refusal(call) == "circle_ring_invalid"


def test_circle_ring_rejects_a_non_float_latitude() -> None:
    def call() -> object:
        return geodesic.circle_ring(1, 0.0, 1.0)  # type: ignore[arg-type]

    assert refusal(call) == "circle_ring_invalid"
