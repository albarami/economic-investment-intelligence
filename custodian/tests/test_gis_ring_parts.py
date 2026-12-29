"""Invented source squares exercise the flat ring list, cuts and WKB handoff."""

import json
from collections import Counter
from itertools import pairwise

import pytest
from custodian.tests.test_gis_layers import _point
from hypothesis import given
from hypothesis import strategies as st
from shapely import from_wkb

from eii_core.calc.source_geometry import validate_source_geometry
from eii_custodian.publicdata.gis import layers


def square(x, y, width):
    return [[x, y], [x, y + width], [x + width, y + width], [x + width, y], [x, y]]


def outline(rings):
    return {"rings": rings, "spatialReference": {"wkid": 4326}}


def build(rings):
    return layers.geometry_shape(outline(rings), "polygon")


FIRST = square(0, 0, 2)
SECOND = square(5, 0, 8)
HOLE = square(6, 1, 6)[::-1]
ISLAND = square(7, 2, 4)
INNER = square(8, 3, 2)[::-1]
BESIDE = [[HOLE, FIRST, SECOND], [FIRST, HOLE, SECOND], [FIRST, SECOND, HOLE]]
NESTED = [INNER, SECOND, HOLE, ISLAND]


def test_two_parts():
    result = build([FIRST, SECOND])
    assert result.geom_type == "MultiPolygon"
    assert [part.area for part in result.geoms] == [4, 64]
    assert all(not part.interiors for part in result.geoms)
    assert result.area == 68


@pytest.mark.parametrize("rings", BESIDE)
def test_hole_belongs_to_second_part(rings):
    result = build(rings)
    assert result.geom_type == "MultiPolygon"
    first, second = result.geoms
    assert not first.interiors
    assert len(second.interiors) == 1
    assert list(second.interiors[0].coords) == list(map(tuple, reversed(HOLE)))


def test_island_receives_inner_hole():
    result = build(NESTED)
    assert result.geom_type == "MultiPolygon"
    assert [part.area for part in result.geoms] == [64 - 36, 16 - 4]


@pytest.mark.parametrize("rings", [[SECOND], [SECOND, HOLE]])
def test_one_part_contract_direction(rings):
    result = build(rings)
    assert result.geom_type == "Polygon"
    assert result.exterior.is_ccw
    assert len(result.interiors) == len(rings) - 1
    assert all(not hole.is_ccw for hole in result.interiors)


@pytest.mark.parametrize(
    "rings",
    [
        [FIRST[::-1]],
        [FIRST, HOLE],
        [FIRST, [[5, 0], [5, 1], [5, 2], [5, 0]]],
        [FIRST[:-1]],
        [FIRST, [[5, 0], [5, 1], [5, 0]]],
    ],
    ids=["no-shell", "uncovered", "zero-area", "unclosed", "short"],
)
def test_unusable_outline_refused(rings):
    with pytest.raises(layers.LayerError, match=r"^geometry$"):
        build(rings)


def output_rings(result):
    parts = result.geoms if result.geom_type == "MultiPolygon" else [result]
    return [ring.coords for part in parts for ring in (part.exterior, *part.interiors)]


@given(st.integers(min_value=-80, max_value=60))
def test_exact_positions(offset):
    x = offset + 0.123456789
    rings = [square(x, 0, 4), square(x + 1, 1, 2)[::-1], square(x + 6, 2, 1)]
    before = sorted(tuple(point) for ring in rings for point in ring)
    after = sorted(point for ring in output_rings(build(rings)) for point in ring)
    assert after == before


def accepted(wkb):
    geometry = json.loads(json.dumps(from_wkb(wkb).__geo_interface__))
    try:
        assert validate_source_geometry(geometry) is geometry
    except ValueError as error:
        raise AssertionError(f"server refused the source outline: {error}") from error


@pytest.mark.parametrize(
    "rings", [[FIRST, SECOND], *BESIDE, NESTED, [SECOND], [SECOND, HOLE]]
)
def test_server_accepts_wkb(rings):
    accepted(layers.geometry_wkb(outline(rings), "polygon"))


def sides(rings):
    return Counter(
        tuple(sorted((tuple(a), tuple(b)))) for ring in rings for a, b in pairwise(ring)
    )


TOUCH = [[0, 4], [1, 3], [2, 4], [1, 5], [0, 4]]
TANGENT = [[0, 0], *TOUCH, [0, 8], [8, 8], [8, 0], [0, 0]]
NEXT = square(2, 2, 1)
TWO = FIRST[:2] + NEXT + FIRST[3:]
THREE = FIRST[:2] + NEXT[:2] + square(3, 3, 1) + NEXT[3:] + FIRST[3:]
# Only the shared corner repeats. The other vertices are less than 1e-6 apart.
NEAR_WIDTH = 2**-21
NEAR = FIRST[:2] + square(2, 2, NEAR_WIDTH) + FIRST[3:]


@pytest.mark.parametrize(
    ("rings", "areas", "holes"),
    [
        ([TANGENT], [62], [1]),
        ([TWO], [4, 1], [0, 0]),
        ([square(-1, -1, 6), TWO[::-1]], [31], [2]),
        ([THREE], [4, 1, 1], [0, 0, 0]),
        ([NEAR], [4, NEAR_WIDTH**2], [0, 0]),
    ],
    ids=["tangent", "two-parts", "two-holes", "two-cuts", "near-vertices"],
)
def test_cut_preserves_sides_and_parts(rings, areas, holes):
    result = build(rings)
    parts = result.geoms if result.geom_type == "MultiPolygon" else [result]
    assert [len(part.interiors) for part in parts] == holes
    assert [part.area for part in parts] == areas
    assert sides(output_rings(result)) == sides(rings)
    accepted(result.wkb)


def test_outline_tables():
    parcel = {
        "attributes": {"PIN": "SYN-PARCEL", "SHAPE.AREA": 68},
        "geometry": outline([FIRST, SECOND]),
    }
    feature = {"attributes": {"ZONING": "SYN"}, "geometry": parcel["geometry"]}
    layer = {"layer_name": "SYN", "features": [feature]}
    rows = [
        layers.parcel_rows([parcel]),
        layers.zoning_rows([layer]),
        layers.rail_rows([{**layer, "layer_id": 1}]),
        layers.health_rows(
            [{**layer, "geometry": "polygon", "service_path": "/SYN/AREAS"}],
            {"gis_phcc_areas": "/SYN/AREAS"},
        ).rows,
    ]
    kinds = [from_wkb(row["geometry"]).geom_type for (row,) in rows]
    assert kinds == ["MultiPolygon"] * 4
    for (row,) in rows:
        accepted(row["geometry"])


def test_address_in_second_part():
    parcel = {"attributes": {"PIN": "SYN-PARCEL"}, "geometry": outline([FIRST, SECOND])}
    address = {"attributes": {"PIN": "SYN-PARCEL"}, "geometry": _point(7, 4)}
    assert layers.address_parcel_share([address], [parcel]).inside == 1
