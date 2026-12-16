"""Planar overlap measured as WGS 84 geodesic area.

Behaviour tests: the base has no overlap module. Each assertion compares the
absent result with the required area, count or reason. Contact-only overlap is
reported with intersection area zero and is not dropped. A geography of zero
geodesic area is refused with ``polygon_area_empty``; this module does not
return C18's ``NO_DATA``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from decimal import Decimal

import pytest

from eii_core.calc.apportion import Lineage, Row, apportion
from eii_core.shapes import EARTH_RADIUS_M

_SQUARE_KM_M2 = Decimal(10) ** 6


def _module():
    try:
        import eii_core.calc.shape_overlap as overlap
    except ImportError:
        return None
    return overlap


def _geodesic():
    try:
        import eii_core.geodesic as geodesic
    except ImportError:
        return None
    return geodesic


def _area(rings: Sequence[Sequence[tuple[float, float]]]) -> float:
    geodesic = _geodesic()
    if geodesic is None:
        return float("nan")
    return geodesic.polygon_area_m2(rings)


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


def _rows(shape: object, geographies: tuple[object, ...]) -> tuple[object, ...]:
    overlap = _module()
    if overlap is None:
        return ()
    return overlap.shape_overlap(shape, geographies)


def _polygon(rings: tuple[tuple[tuple[float, float], ...], ...]) -> object:
    overlap = _module()
    if overlap is None:
        raise ImportError
    return overlap.PolygonShape(rings)


def _geography(
    code: str, rings: tuple[tuple[tuple[float, float], ...], ...], lineage: Lineage
) -> object:
    overlap = _module()
    if overlap is None:
        raise ImportError
    return overlap.Geography(code, (overlap.PolygonShape(rings),), lineage)


def _geography_parts(
    code: str,
    parts: tuple[tuple[tuple[float, float], ...], ...],
    lineage: Lineage,
) -> object:
    overlap = _module()
    if overlap is None:
        raise ImportError
    polygons = tuple(overlap.PolygonShape((ring,)) for ring in parts)
    return overlap.Geography(code, polygons, lineage)


def test_worked_example_apportions_to_275() -> None:
    """Document 07's area fixture, through real polygons and ``apportion``."""
    overlap = _module()
    value = None
    weights: tuple[Decimal, ...] = ()
    if overlap is not None:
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
    per_degree = _zone_m2(south, north, 0.0, 1.0)
    return area_m2 / per_degree


def _zone_m2(south: float, north: float, west: float, east: float) -> float:
    flattening = 1.0 / 298.257223563
    eccentricity_sq = flattening * (2.0 - flattening)
    eccentricity = math.sqrt(eccentricity_sq)

    def primitive(latitude_deg: float) -> float:
        sine = math.sin(math.radians(latitude_deg))
        return sine / (2.0 * (1.0 - eccentricity_sq * sine * sine)) + math.atanh(
            eccentricity * sine
        ) / (2.0 * eccentricity)

    equatorial = 6378137.0
    return (
        math.radians(east - west)
        * equatorial
        * equatorial
        * (1.0 - eccentricity_sq)
        * (primitive(north) - primitive(south))
    )


def test_shape_outside_every_geography_is_reported_as_zero() -> None:
    overlap = _module()
    rows: tuple[object, ...] = ()
    if overlap is not None:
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
    assert rows[0].code == "G1" and rows[1].code == "G2"  # type: ignore[attr-defined]
    assert rows[0].intersection_m2 == Decimal(0)  # type: ignore[attr-defined]
    assert rows[1].intersection_m2 == Decimal(0)  # type: ignore[attr-defined]
    assert rows[0].area_m2 > 0 and rows[1].area_m2 > 0  # type: ignore[attr-defined]


def test_contact_only_overlap_is_zero_and_kept() -> None:
    """A shared edge has no area. The geography stays, with intersection zero."""
    overlap = _module()
    rows: tuple[object, ...] = ()
    if overlap is not None:
        shape = overlap.PolygonShape((_rect(0.0, 1.0, 1.0, 2.0),))
        lineage = _lineage("invented_boundary")
        rows = overlap.shape_overlap(
            shape,
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), lineage),),
        )
    assert len(rows) == 1
    assert rows[0].intersection_m2 == Decimal(0)  # type: ignore[attr-defined]
    assert rows[0].area_m2 > 0  # type: ignore[attr-defined]


def test_zero_area_geography_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        shape = overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),))
        collapsed = ((0.0, 0.0), (0.0, 1.0), (0.0, 2.0))
        return overlap.shape_overlap(
            shape,
            (_geography("G0", (collapsed,), _lineage("invented_boundary")),),
        )

    assert _reason(call) == "polygon_area_empty"


def test_swapped_latitude_is_refused() -> None:
    """A longitude stored in the latitude place is out of the latitude domain."""

    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        swapped = ((100.0, 25.0), (100.0, 26.0), (101.0, 25.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((swapped,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "geodesic_domain_unsupported"


def test_latitude_longitude_pair_in_order_is_admitted() -> None:
    overlap = _module()
    rows: tuple[object, ...] = ()
    if overlap is not None:
        ring = ((25.0, 100.0), (26.0, 100.0), (26.0, 101.0), (25.0, 101.0))
        rows = overlap.shape_overlap(
            overlap.PolygonShape((ring,)),
            (_geography("G1", (ring,), _lineage("b")),),
        )
    assert len(rows) == 1
    assert rows[0].intersection_m2 > 0  # type: ignore[attr-defined]


def test_asymmetric_overlap_keeps_latitude_then_longitude() -> None:
    """Plant P11 fails this test when the longitude-latitude swap is removed."""
    overlap = _module()
    measured = None
    expected = _area((_rect(25.05, 25.15, 51.2, 51.25),))
    if overlap is not None:
        shape = overlap.PolygonShape((_rect(25.05, 25.15, 51.2, 51.25),))
        geography = _geography(
            "G1", (_rect(25.0, 25.2, 51.0, 51.6),), _lineage("invented_boundary")
        )
        rows = overlap.shape_overlap(shape, (geography,))
        measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_multipart_shape_islands_are_both_measured() -> None:
    overlap = _module()
    measured = None
    island_a = _rect(0.2, 0.4, 0.2, 0.4)
    island_b = _rect(0.6, 0.8, 0.6, 0.8)
    expected = _area((island_a,)) + _area((island_b,))
    if overlap is not None:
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
    overlap = _module()
    measured = None
    exterior = _rect(0.5, 2.5, 0.5, 2.5)
    hole = _rect(1.0, 1.5, 1.0, 1.5)
    expected = _area((exterior, hole))
    if overlap is not None:
        shape = overlap.PolygonShape((exterior, hole))
        rows = overlap.shape_overlap(
            shape,
            (_geography("G1", (_rect(0.0, 3.0, 0.0, 3.0),), _lineage("b")),),
        )
        measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_shape_containing_a_geography_takes_the_whole_geography() -> None:
    overlap = _module()
    measured = None
    contained = _rect(1.0, 2.0, 1.0, 2.0)
    expected = _area((contained,))
    if overlap is not None:
        rows = overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 4.0, 0.0, 4.0),)),
            (_geography("G1", (contained,), _lineage("b")),),
        )
        measured = float(rows[0].intersection_m2)
        assert float(rows[0].area_m2) == pytest.approx(expected, rel=1e-9)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_geography_containing_the_shape_takes_the_whole_shape() -> None:
    overlap = _module()
    measured = None
    inner = _rect(1.0, 2.0, 1.0, 2.0)
    expected = _area((inner,))
    if overlap is not None:
        rows = overlap.shape_overlap(
            overlap.PolygonShape((inner,)),
            (_geography("G1", (_rect(0.0, 4.0, 0.0, 4.0),), _lineage("b")),),
        )
        measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-6)


def test_circle_inside_a_geography_uses_the_ring() -> None:
    overlap = _module()
    geodesic = _geodesic()
    measured = None
    expected = float("nan")
    if geodesic is not None:
        expected = geodesic.polygon_area_m2((geodesic.circle_ring(25.3, 51.5, 250.0),))
    if overlap is not None:
        circle = overlap.Circle(25.3, 51.5, 250.0)
        box = _rect(25.2, 25.4, 51.4, 51.6)
        rows = overlap.shape_overlap(circle, (_geography("G1", (box,), _lineage("b")),))
        measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(expected, rel=1e-4)


def test_large_intersection_is_the_geodesic_half() -> None:
    """Plant P9 fails this test when only the intersection area is planar."""
    overlap = _module()
    half = _rect(25.0, 25.5, 51.0, 51.25)
    full = _rect(25.0, 25.5, 51.0, 51.5)
    measured = None
    if overlap is not None:
        rows = overlap.shape_overlap(
            overlap.PolygonShape((half,)),
            (_geography("G1", (full,), _lineage("b")),),
        )
        measured = float(rows[0].intersection_m2)
        assert float(rows[0].area_m2) == pytest.approx(_area((full,)), rel=1e-6)
    assert measured == pytest.approx(_area((half,)), rel=1e-6)
    assert _area((full,)) > 1.0e9


def test_concave_overlap_keeps_the_intersection() -> None:
    overlap = _module()
    expected_ring = (
        (0.0, 0.0),
        (2.0, 0.0),
        (2.0, 1.0),
        (1.0, 1.0),
        (1.0, 2.0),
        (0.0, 2.0),
    )
    measured = None
    if overlap is not None:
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
    assert measured == pytest.approx(_area((expected_ring,)), rel=1e-9)


def test_hole_in_the_geography_removes_that_area() -> None:
    overlap = _module()
    outer = _rect(0.0, 1.0, 0.0, 1.0)
    hole = _rect(0.4, 0.6, 0.4, 0.6)
    inside = _rect(0.45, 0.55, 0.45, 0.55)
    straddling = ((0.35, 0.4), (0.35, 0.6), (0.45, 0.6), (0.45, 0.4))
    piece = ((0.4, 0.4), (0.4, 0.6), (0.45, 0.6), (0.45, 0.4))
    inside_area = None
    straddling_area = None
    if overlap is not None:
        geography = _geography("G1", (outer, hole), _lineage("b"))
        inside_rows = overlap.shape_overlap(
            overlap.PolygonShape((inside,)), (geography,)
        )
        partial_rows = overlap.shape_overlap(
            overlap.PolygonShape((straddling,)), (geography,)
        )
        inside_area = float(inside_rows[0].intersection_m2)
        straddling_area = float(partial_rows[0].intersection_m2)
    assert inside_area == 0.0
    assert straddling_area == pytest.approx(
        _area((straddling,)) - _area((piece,)), rel=1e-9
    )


def test_rectangle_overlap_is_the_contained_half() -> None:
    overlap = _module()
    half = _rect(0.0, 0.02, 0.0, 0.01)
    measured = None
    if overlap is not None:
        rows = overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 0.02, 0.0, 0.02),)),
            (_geography("G1", (half,), _lineage("b")),),
        )
        measured = float(rows[0].intersection_m2)
    assert measured == pytest.approx(_area((half,)), rel=1e-6)


def test_empty_shape_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            overlap.PolygonShape(()),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "shape_empty"


def test_short_shape_ring_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            overlap.PolygonShape((((0.0, 0.0), (1.0, 1.0)),)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "shape_empty"


def test_self_intersecting_shape_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        bowtie = ((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((bowtie,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "shape_invalid"


def test_non_finite_shape_coordinate_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        ring = ((math.nan, 0.0), (0.0, 1.0), (1.0, 1.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((ring,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "geodesic_domain_unsupported"


def test_shape_latitude_above_the_domain_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 81.0, 0.0, 1.0),)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "geodesic_domain_unsupported"


def test_geography_longitude_above_the_domain_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),)),
            (_geography("G1", (_rect(0.0, 1.0, 179.0, 180.1),), _lineage("b")),),
        )

    assert _reason(call) == "geodesic_domain_unsupported"


def test_shape_longitude_span_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        span = ((0.0, -90.0), (0.0, 90.0), (1.0, 0.0))
        return overlap.shape_overlap(
            overlap.PolygonShape((span,)),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "geodesic_domain_unsupported"


def test_circle_radius_outside_its_domain_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            overlap.Circle(0.0, 0.0, 0.0),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "circle_ring_invalid"


def test_circle_radius_that_leaves_the_domain_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        radius = EARTH_RADIUS_M * math.radians(81.0)
        return overlap.shape_overlap(
            overlap.Circle(0.0, 0.0, radius),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "geodesic_domain_unsupported"


def test_lineage_is_the_same_object() -> None:
    overlap = _module()
    lineage = _lineage("invented_boundary")
    same = False
    if overlap is not None:
        rows = overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),)),
            (_geography("G1", (_rect(0.0, 2.0, 0.0, 2.0),), lineage),),
        )
        same = rows[0].geometry_lineage is lineage
    assert same is True


def test_empty_multipolygon_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            overlap.MultiPolygonShape(()),
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "shape_empty"


def test_geography_with_no_parts_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            overlap.PolygonShape((_rect(0.0, 1.0, 0.0, 1.0),)),
            (overlap.Geography("G1", (), _lineage("b")),),
        )

    assert _reason(call) == "polygon_area_empty"


def test_unrecognised_shape_is_refused() -> None:
    def call() -> object:
        overlap = _module()
        if overlap is None:
            raise ImportError
        return overlap.shape_overlap(
            object(),  # type: ignore[arg-type]
            (_geography("G1", (_rect(0.0, 1.0, 0.0, 1.0),), _lineage("b")),),
        )

    assert _reason(call) == "shape_invalid"
