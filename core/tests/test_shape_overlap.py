"""Planar overlap measured as WGS 84 geodesic area.

A contact gives zero intersection and keeps the geography. A geography
of zero geodesic area is refused with ``polygon_area_empty``.
"""

from __future__ import annotations

import math
from decimal import Context, Decimal, Inexact, localcontext
from fractions import Fraction
from unittest.mock import patch

import pytest
from geodesic_cases import refusal, zone_area_m2
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry.base import BaseGeometry

import eii_core.calc.shape_overlap as overlap
import eii_core.geodesic as geodesic
from eii_core.calc.apportion import Lineage, Row, apportion
from eii_core.shapes import EARTH_RADIUS_M

_SQUARE_KM_M2 = Decimal(10) ** 6


def _lineage(source: str) -> Lineage:
    return Lineage(
        source,
        "invented publisher",
        "invented page",
        "fixture-only",
        "2026-12-16",
        "ab" * 32,
        "invented_method",
        "fixture-v1",
    )


def _rect(
    south: float, north: float, west: float, east: float
) -> tuple[tuple[float, float], ...]:
    return (
        (south, west),
        (south, east),
        (north, east),
        (north, west),
    )


def _geography(
    code: str, rings: tuple[tuple[tuple[float, float], ...], ...], lineage: Lineage
) -> overlap.Geography:
    return overlap.Geography(code, (overlap.PolygonShape(rings),), lineage)


def test_worked_example_apportions_to_275() -> None:
    """Document 07's area fixture, through real polygons and ``apportion``."""
    g1_width = _degree_width(25.0, 25.1, 100 * 10**6)
    g2_width = _degree_width(25.2, 25.25, 20 * 10**6)
    g1_west, g1_east = 51.0, 51.0 + g1_width
    g2_east = g1_east + g2_width
    shape = overlap.PolygonShape(
        (
            _rect(
                25.0,
                25.25,
                g1_east - 0.125 * g1_width,
                g1_east + 0.25 * g2_width,
            ),
        )
    )
    boundary = _lineage("invented_boundary")
    rows = overlap.shape_overlap(
        shape,
        (
            overlap.Geography(
                "G1",
                (overlap.PolygonShape((_rect(25.0, 25.1, g1_west, g1_east),)),),
                boundary,
            ),
            overlap.Geography(
                "G2",
                (overlap.PolygonShape((_rect(25.2, 25.25, g1_east, g2_east),)),),
                boundary,
            ),
        ),
    )
    counts = {"G1": Decimal(1000), "G2": Decimal(600)}
    apportioned = apportion(
        tuple(
            Row(
                item.code,
                "official",
                "pub_building_permits",
                "building_permits",
                counts[item.code],
                item.area_m2,
                item.intersection_m2,
                _lineage("invented_count"),
                item.geometry_lineage,
            )
            for item in rows
        ),
        "invented_shape",
    )
    value = apportioned.value
    weights = tuple(item.weight for item in apportioned.contributions)
    assert abs(rows[0].area_m2 - Decimal(100) * _SQUARE_KM_M2) / (
        Decimal(100) * _SQUARE_KM_M2
    ) < Decimal("0.01")
    assert abs(rows[1].area_m2 - Decimal(20) * _SQUARE_KM_M2) / (
        Decimal(20) * _SQUARE_KM_M2
    ) < Decimal("0.01")
    assert value == 275
    assert len(weights) == 2
    assert abs(weights[0] - Decimal("0.125")) < Decimal("0.001")
    assert abs(weights[1] - Decimal("0.25")) < Decimal("0.001")


def _degree_width(south: float, north: float, area_m2: float) -> float:
    """Longitude degrees whose meridian-parallel zone has ``area_m2``."""
    per_degree = zone_area_m2(south, north, 0.0, 1.0)
    return area_m2 / per_degree


@pytest.mark.parametrize("count", [1, 2], ids=["single", "multipart"])
def test_areas_ignore_decimal_context(count: int) -> None:
    islands = (
        _rect(25.0, 25.2, 51.0, 51.1),
        _rect(25.3, 25.3001, 51.0, 51.1),
    )[:count]
    boundary = overlap.Geography(
        "G1", tuple(overlap.PolygonShape((ring,)) for ring in islands), _lineage("b")
    )
    shape = overlap.PolygonShape((_rect(24.0, 26.0, 50.0, 51.05),))
    clipped = tuple(_rect(ring[0][0], ring[2][0], 51.0, 51.05) for ring in islands)
    expected = overlap.shape_overlap(shape, (boundary,))
    with localcontext(Context(prec=1, traps=[Inexact])):
        try:
            actual = overlap.shape_overlap(shape, (boundary,))
        except Inexact:
            pytest.fail("area accumulation used the caller's Decimal precision")
    assert actual == expected
    (row,) = actual
    for result, rings in ((row.area_m2, islands), (row.intersection_m2, clipped)):
        assert isinstance(result, Decimal)
        assert Fraction(result) == sum(
            Fraction(geodesic.polygon_area_m2((r,))) for r in rings
        )


def test_malformed_drawn_hole_is_refused() -> None:
    shell = _rect(0.0, 1.0, 0.0, 1.0)
    outside = _rect(2.0, 2.5, 0.25, 0.75)
    shape = overlap.PolygonShape((shell, outside))
    assert refusal(lambda: overlap.shape_overlap(shape, ())) == "shape_invalid"


def test_self_crossing_hole_is_checked_before_overlay() -> None:
    bowtie = ((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0))
    shape = overlap.PolygonShape((_rect(-1.0, 2.0, -1.0, 2.0), bowtie))
    with patch.object(
        BaseGeometry, "difference", autospec=True, side_effect=lambda p, h: p
    ) as difference:
        reason = refusal(lambda: overlap.shape_overlap(shape, ()))
    assert not difference.called
    assert reason == "shape_invalid"


@pytest.mark.parametrize(
    "shell,hole",
    [
        (_rect(0.0, 0.7, 0.0, 0.7), _rect(79.0, 80.0, 0.0, 1.0)),
        (_rect(79.0, 80.0, 0.0, 1.0), _rect(0.0, 0.99, 0.0, 0.99)),
    ],
    ids=["outside", "upside-down"],
)
def test_malformed_geography_hole_is_refused_before_measurement(shell, hole) -> None:
    tall = overlap.PolygonShape((_rect(0.0, 80.0, 0.0, 1.0),))
    geography = _geography("G1", (shell, hole), _lineage("b"))
    with patch.object(
        overlap, "polygon_area_m2", wraps=geodesic.polygon_area_m2
    ) as measure:
        reason = refusal(lambda: overlap.shape_overlap(tall, (geography,)))
    assert reason == "polygon_area_empty"
    assert not measure.called


def test_all_boundaries_are_checked_before_intersection() -> None:
    shape = overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),))
    valid = _geography("G1", shape.rings, _lineage("b"))
    invalid = _geography("G2", (*shape.rings, _rect(2.0, 2.1, 0.0, 0.1)), _lineage("b"))
    with patch.object(
        BaseGeometry,
        "intersection",
        autospec=True,
        side_effect=BaseGeometry.intersection,
    ) as intersect:
        reason = refusal(lambda: overlap.shape_overlap(shape, (valid, invalid)))
    assert not intersect.called
    assert reason == "polygon_area_empty"


@pytest.mark.parametrize("south", [0.0, 0.5], ids=["duplicate", "partial"])
def test_overlapping_islands_are_refused(south: float) -> None:
    first = overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),))
    second = overlap.PolygonShape((_rect(south, south + 1, 0.0, 1.0),))
    shape = overlap.MultiPolygonShape((first, second))
    assert refusal(lambda: overlap.shape_overlap(shape, ())) == "shape_invalid"


def test_overlapping_geography_parts_are_refused() -> None:
    island = overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),))
    geography = overlap.Geography("G1", (island, island), _lineage("b"))
    assert (
        refusal(lambda: overlap.shape_overlap(island, (geography,)))
        == "polygon_area_empty"
    )


@pytest.mark.parametrize("bad", [math.nan, -1.0], ids=["nonfinite", "negative"])
def test_polygonal_measurement_failure_is_not_contact(bad: float) -> None:
    shape = overlap.PolygonShape((_rect(0.1, 0.9, 0.1, 0.9),))
    geography = _geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b"))
    # Only the intersection measurement fails. The denominator is positive.
    with patch.object(geodesic, "_ring_area_m2", side_effect=[100.0, bad]) as measure:
        reason = refusal(lambda: overlap.shape_overlap(shape, (geography,)))
    assert measure.call_count == 2
    assert reason == "polygon_area_empty"


def test_contact_beside_an_island_preserves_only_polygon_area() -> None:
    island = overlap.PolygonShape((_rect(0.2, 0.8, 0.2, 0.8),))
    contact = overlap.PolygonShape((_rect(0.0, 1.0, 1.0, 2.0),))
    geography = _geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b"))
    shape = overlap.MultiPolygonShape((island, contact))
    (row,) = overlap.shape_overlap(shape, (geography,))
    assert row.intersection_m2 == Decimal.from_float(
        geodesic.polygon_area_m2(island.rings)
    )


@pytest.mark.parametrize(
    "rings", [(), (((0.0, 0.0), (1.0, 1.0)),)], ids=["empty", "short"]
)
def test_incomplete_geography_is_refused(rings) -> None:
    shape = overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),))
    geography = _geography("G1", rings, _lineage("b"))
    assert (
        refusal(lambda: overlap.shape_overlap(shape, (geography,)))
        == "polygon_area_empty"
    )


def test_shape_outside_every_geography_is_reported_as_zero() -> None:
    shape = overlap.PolygonShape((_rect(10.0, 11.0, 10.0, 11.0),))
    lineage = _lineage("invented_boundary")
    rows = overlap.shape_overlap(
        shape,
        (
            _geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), lineage),
            _geography("G2", (_rect(2.0, 3.0, 2.0, 3.0),), lineage),
        ),
    )
    assert len(rows) == 2
    assert rows[0].code == "G1" and rows[1].code == "G2"
    assert rows[0].intersection_m2 == Decimal(0)
    assert rows[1].intersection_m2 == Decimal(0)
    assert rows[0].area_m2 > 0 and rows[1].area_m2 > 0


def test_contact_only_overlap_is_zero_and_kept() -> None:
    """A shared edge has no area. The geography stays, with intersection zero."""
    shape = overlap.PolygonShape((_rect(0.0, 1.0, 1.0, 2.0),))
    lineage = _lineage("invented_boundary")
    rows = overlap.shape_overlap(
        shape,
        (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), lineage),),
    )
    assert len(rows) == 1
    assert rows[0].intersection_m2 == Decimal(0)
    assert rows[0].area_m2 > 0


def test_zero_area_geography_is_refused() -> None:
    def call() -> object:
        shape = overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),))
        collapsed = ((0.0, 0.0), (0.0, 1.0), (0.0, 2.0))
        return overlap.shape_overlap(
            shape,
            (_geography("G0", (collapsed,), _lineage("invented_boundary")),),
        )

    assert refusal(call) == "polygon_area_empty"


def test_swapped_latitude_is_refused() -> None:
    """A longitude stored in the latitude place is out of the latitude domain."""

    def call() -> object:
        swapped = ((100.0, 25.0), (100.0, 26.0), (101.0, 25.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((swapped,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "geodesic_domain_unsupported"


def test_latitude_longitude_pair_in_order_is_admitted() -> None:
    ring = ((25.0, 100.0), (26.0, 100.0), (26.0, 101.0), (25.0, 101.0))
    rows = overlap.shape_overlap(
        overlap.PolygonShape((ring,)),
        (_geography("G1", (ring,), _lineage("b")),),
    )
    assert len(rows) == 1
    assert rows[0].intersection_m2 > 0


def test_asymmetric_overlap_keeps_latitude_then_longitude() -> None:
    """Plant P11 fails this test when the longitude-latitude swap is removed."""
    expected = geodesic.polygon_area_m2((_rect(25.05, 25.15, 51.2, 51.25),))
    shape = overlap.PolygonShape((_rect(25.05, 25.15, 51.2, 51.25),))
    geography = _geography(
        "G1", (_rect(25.0, 25.2, 51.0, 51.6),), _lineage("invented_boundary")
    )
    rows = overlap.shape_overlap(shape, (geography,))
    measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_multipart_shape_islands_are_both_measured() -> None:
    island_a = _rect(0.2, 0.4, 0.2, 0.4)
    island_b = _rect(0.6, 0.8, 0.6, 0.8)
    expected = geodesic.polygon_area_m2((island_a,)) + geodesic.polygon_area_m2(
        (island_b,)
    )
    shape = overlap.MultiPolygonShape(
        (overlap.PolygonShape((island_a,)), overlap.PolygonShape((island_b,)))
    )
    rows = overlap.shape_overlap(
        shape,
        (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
    )
    measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_shape_hole_is_excluded() -> None:
    exterior = _rect(0.5, 2.5, 0.5, 2.5)
    hole = _rect(1.0, 1.5, 1.0, 1.5)
    expected = geodesic.polygon_area_m2((exterior, hole))
    shape = overlap.PolygonShape((exterior, hole))
    rows = overlap.shape_overlap(
        shape,
        (_geography("G1", (_rect(0.0, 3.0, 0.0, 3.0),), _lineage("b")),),
    )
    measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_shape_containing_a_geography_takes_the_whole_geography() -> None:
    contained = _rect(1.0, 2.0, 1.0, 2.0)
    expected = geodesic.polygon_area_m2((contained,))
    rows = overlap.shape_overlap(
        overlap.PolygonShape((_rect(0.0, 4.0, 0.0, 4.0),)),
        (_geography("G1", (contained,), _lineage("b")),),
    )
    measured = float(rows[0].intersection_m2)
    assert float(rows[0].area_m2) == pytest.approx(expected, rel=1e-9)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_geography_containing_the_shape_takes_the_whole_shape() -> None:
    inner = _rect(1.0, 2.0, 1.0, 2.0)
    expected = geodesic.polygon_area_m2((inner,))
    rows = overlap.shape_overlap(
        overlap.PolygonShape((inner,)),
        (_geography("G1", (_rect(0.0, 4.0, 0.0, 4.0),), _lineage("b")),),
    )
    measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_circle_inside_a_geography_uses_the_ring() -> None:
    expected = geodesic.polygon_area_m2((geodesic.circle_ring(25.3, 51.5, 250.0),))
    circle = overlap.Circle(25.3, 51.5, 250.0)
    box = _rect(25.2, 25.4, 51.4, 51.6)
    rows = overlap.shape_overlap(circle, (_geography("G1", (box,), _lineage("b")),))
    measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-4)


def test_large_intersection_is_the_geodesic_half() -> None:
    """Plant P9 fails this test when only the intersection area is planar."""
    half = _rect(25.0, 25.5, 51.0, 51.25)
    full = _rect(25.0, 25.5, 51.0, 51.5)
    rows = overlap.shape_overlap(
        overlap.PolygonShape((half,)),
        (_geography("G1", (full,), _lineage("b")),),
    )
    measured = float(rows[0].intersection_m2)
    assert float(rows[0].area_m2) == pytest.approx(
        geodesic.polygon_area_m2((full,)), rel=1e-6
    )
    assert measured == pytest.approx(geodesic.polygon_area_m2((half,)), rel=1e-6)
    assert geodesic.polygon_area_m2((full,)) > 1.0e9


def test_concave_overlap_keeps_the_intersection() -> None:
    expected_ring = (
        (0.0, 0.0),
        (2.0, 0.0),
        (2.0, 1.0),
        (1.0, 1.0),
        (1.0, 2.0),
        (0.0, 2.0),
    )
    subject = _rect(0.0, 2.0, 0.0, 2.0)
    concave = (
        (-1.0, -1.0),
        (3.0, -1.0),
        (3.0, 1.0),
        (1.0, 1.0),
        (1.0, 3.0),
        (-1.0, 3.0),
    )
    rows = overlap.shape_overlap(
        overlap.PolygonShape((subject,)),
        (_geography("G1", (concave,), _lineage("b")),),
    )
    measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(
        geodesic.polygon_area_m2((expected_ring,)), rel=1e-9
    )


def test_hole_in_the_geography_removes_that_area() -> None:
    outer = _rect(0.0, 1.0, 0.0, 1.0)
    hole = _rect(0.4, 0.6, 0.4, 0.6)
    inside = _rect(0.45, 0.55, 0.45, 0.55)
    straddling = ((0.35, 0.4), (0.35, 0.6), (0.45, 0.6), (0.45, 0.4))
    piece = ((0.4, 0.4), (0.4, 0.6), (0.45, 0.6), (0.45, 0.4))
    geography = _geography("G1", (outer, hole), _lineage("b"))
    inside_rows = overlap.shape_overlap(overlap.PolygonShape((inside,)), (geography,))
    partial_rows = overlap.shape_overlap(
        overlap.PolygonShape((straddling,)), (geography,)
    )
    inside_area = float(inside_rows[0].intersection_m2)
    straddling_area = float(partial_rows[0].intersection_m2)
    assert inside_area == 0.0
    assert straddling_area == pytest.approx(
        geodesic.polygon_area_m2((straddling,)) - geodesic.polygon_area_m2((piece,)),
        rel=1e-9,
    )


def test_rectangle_overlap_is_the_contained_half() -> None:
    half = _rect(0.0, 0.02, 0.0, 0.01)
    rows = overlap.shape_overlap(
        overlap.PolygonShape((_rect(0.0, 0.02, 0.0, 0.02),)),
        (_geography("G1", (half,), _lineage("b")),),
    )
    measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(geodesic.polygon_area_m2((half,)), rel=1e-6)


def test_empty_shape_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            overlap.PolygonShape(()),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "shape_empty"


def test_short_shape_ring_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            overlap.PolygonShape((((0.0, 0.0), (1.0, 1.0)),)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "shape_empty"


def test_self_intersecting_shape_is_refused() -> None:
    def call() -> object:
        bowtie = ((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((bowtie,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "shape_invalid"


def test_bowtie_is_refused_without_geographies() -> None:
    bowtie = ((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0))
    shape = overlap.PolygonShape((bowtie,))
    assert refusal(lambda: overlap.shape_overlap(shape, ())) == "shape_invalid"


@pytest.mark.parametrize(
    "point",
    [
        (0.0,),
        (0.0, 0.0, 1.0),
        ("x", 0.0),
        (0.0, 10**400),
        (False, 0.0),
        None,
        (Decimal("sNaN"), 0.0),
        ("0", 0.0),
    ],
    ids=[
        "short",
        "long",
        "text",
        "huge",
        "boolean",
        "missing",
        "signalling",
        "numeric-text",
    ],
)
def test_malformed_shape_coordinate_is_refused(point) -> None:
    shape = overlap.PolygonShape(((point, (0.0, 1.0), (1.0, 1.0)),))
    assert (
        refusal(lambda: overlap.shape_overlap(shape, ()))
        == "geodesic_domain_unsupported"
    )


@given(
    invalid=st.one_of(st.booleans(), st.text(), st.integers(min_value=10**400)),
    axis=st.integers(min_value=0, max_value=1),
)
def test_invalid_geography_ordinate_has_one_domain_reason(invalid, axis) -> None:
    ring = _rect(0.0, 1.0, 0.0, 1.0)
    point = (invalid, 0.0) if axis == 0 else (0.0, invalid)
    geography = _geography("G1", ((point, *ring[1:]),), _lineage("b"))
    shape = overlap.PolygonShape((ring,))
    assert (
        refusal(lambda: overlap.shape_overlap(shape, (geography,)))
        == "geodesic_domain_unsupported"
    )


def test_circle_centre_conversion_overflow_is_refused() -> None:
    circle = overlap.Circle(10**400, 0.0, 250.0)
    assert (
        refusal(lambda: overlap.shape_overlap(circle, ()))
        == "geodesic_domain_unsupported"
    )


def test_wrapped_circle_radius_is_refused() -> None:
    radius = math.tau * EARTH_RADIUS_M + 250.0
    circle = overlap.Circle(25.3, 51.5, radius)
    assert refusal(lambda: overlap.shape_overlap(circle, ())) == "circle_ring_invalid"


@pytest.mark.parametrize(
    "subject, boundary",
    [
        (((81.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)), _rect(0.0, 2.0, 0.0, 2.0)),
        (_rect(0.0, 1.0, 0.0, 1.0), ((0.0, 0.0), (0.0, 2.0), (81.0, 2.0), (2.0, 0.0))),
        (_rect(0.0, 1.0, 0.0, 1.0), _rect(0.0, 1.0, 179.9, 180.1)),
        (_rect(0.0, 1.0, -90.0, 90.0), _rect(0.0, 2.0, 0.0, 2.0)),
        (((0.0, 100.0), (1.0, -79.9), (0.0, -100.0)), _rect(0.0, 2.0, 0.0, 2.0)),
    ],
    ids=["polar-shape", "polar-geography", "crossing", "half-world", "closing-edge"],
)
def test_public_overlap_domain_refusals(subject, boundary) -> None:
    valid = overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),))
    geography = _geography("G1", (_rect(0.0, 2.0, 0.0, 2.0),), _lineage("b"))
    assert overlap.shape_overlap(valid, (geography,))[0].intersection_m2 > 0
    shape = overlap.PolygonShape((subject,))
    target = _geography("G1", (boundary,), geography.lineage)
    assert (
        refusal(lambda: overlap.shape_overlap(shape, (target,)))
        == "geodesic_domain_unsupported"
    )


def test_non_finite_shape_coordinate_is_refused() -> None:
    def call() -> object:
        ring = ((math.nan, 0.0), (0.0, 1.0), (1.0, 1.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((ring,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "geodesic_domain_unsupported"


def test_shape_latitude_above_the_domain_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 81.0, 0.0, 1.0),)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "geodesic_domain_unsupported"


def test_geography_longitude_above_the_domain_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),)),
            (_geography("G1", (_rect(0.0, 1.0, 179.0, 180.1),), _lineage("b")),),
        )

    assert refusal(call) == "geodesic_domain_unsupported"


def test_shape_longitude_span_is_refused() -> None:
    def call() -> object:
        span = ((0.0, -90.0), (0.0, 90.0), (1.0, 0.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((span,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "geodesic_domain_unsupported"


def test_circle_radius_outside_its_domain_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            overlap.Circle(0.0, 0.0, 0.0),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "circle_ring_invalid"


def test_circle_radius_that_leaves_the_domain_is_refused() -> None:
    def call() -> object:
        radius = EARTH_RADIUS_M * math.radians(81.0)
        return overlap.shape_overlap(
            overlap.Circle(0.0, 0.0, radius),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "geodesic_domain_unsupported"


def test_lineage_is_the_same_object() -> None:
    lineage = _lineage("invented_boundary")
    rows = overlap.shape_overlap(
        overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),)),
        (_geography("G1", (_rect(0.0, 2.0, 0.0, 2.0),), lineage),),
    )
    same = rows[0].geometry_lineage is lineage
    assert same is True


def test_empty_multipolygon_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            overlap.MultiPolygonShape(()),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "shape_empty"


def test_geography_with_no_parts_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),)),
            (overlap.Geography("G1", (), _lineage("b")),),
        )

    assert refusal(call) == "polygon_area_empty"


def test_unrecognised_shape_is_refused() -> None:
    def call() -> object:
        return overlap.shape_overlap(
            object(),  # type: ignore[arg-type]
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert refusal(call) == "shape_invalid"
