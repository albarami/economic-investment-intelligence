"""Closed source geometry bounds, orientation and exact vertex preservation."""

import json
import re
from copy import deepcopy
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from source_geometry_support import zone_ring

from eii_core.calc import source_geometry
from eii_core.calc.source_geometry import validate_source_geometry

OUTER = [[0.123456789, 0], [3, 0], [3, 3], [0, 3], [0.123456789, 0]]
HOLE = [[1, 1], [1, 2], [2, 2], [2, 1], [1, 1]]
ISLAND = [[4, 0], [5, 0], [5, 1], [4, 1], [4, 0]]


@pytest.mark.parametrize(
    "case",
    json.loads(Path("web/tests/fixtures/source-orientation.json").read_text()),
    ids=lambda case: case["name"],
)
def test_shared_binary_orientation(case):
    geometry = deepcopy(case["geometry"])
    if case["accepted"]:
        assert validate_source_geometry(geometry) is geometry
    else:
        with pytest.raises(ValueError, match="source_geometry_invalid"):
            validate_source_geometry(geometry)
    assert geometry == case["geometry"]


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Point", "coordinates": [1, 2]},
        {"type": "LineString", "coordinates": [[1, 2], [3, 4]]},
        {"type": "Polygon", "coordinates": [OUTER, HOLE]},
        {"type": "MultiPolygon", "coordinates": [[OUTER, HOLE], [ISLAND]]},
    ],
)
def test_geometry_is_unchanged(geometry):
    before = deepcopy(geometry)
    assert validate_source_geometry(geometry) == before
    assert geometry == before


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Polygon", "coordinates": [OUTER[:-1]]},
        {"type": "Polygon", "coordinates": [list(reversed(OUTER))]},
        {"type": "Polygon", "coordinates": [OUTER, list(reversed(HOLE))]},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": [HOLE, OUTER]},
        {"type": "Polygon", "coordinates": [OUTER] + [HOLE] * 1024},
        {"type": "MultiPolygon", "coordinates": [[OUTER]] * 1025},
        {"type": "LineString", "coordinates": [[1, 2]] * 131073},
        {
            "type": "MultiPolygon",
            "coordinates": [[zone_ring(65536)], [zone_ring(65537)]],
        },
        {"type": "Point", "coordinates": [1, 2, 3]},
        {"type": "Point", "coordinates": [True, 2]},
        {"type": "Point", "coordinates": [float("nan"), 2]},
        {"type": "Point", "coordinates": [181, 2]},
        {"type": "Point", "coordinates": [1, 91]},
        {"type": "Point", "coordinates": [1, 2], "extra": True},
        {"type": "GeometryCollection", "coordinates": []},
        {"type": "MultiPolygon", "coordinates": [[[[[1, 2]]]]]},
    ],
)
def test_geometry_refusals(geometry):
    with pytest.raises(ValueError, match="source_geometry_invalid"):
        validate_source_geometry(geometry)


@pytest.mark.parametrize("sizes", [(5000,), (3400,) * 5])
def test_large_zone_geometry_is_preserved(sizes):
    geometry = {
        "type": "MultiPolygon",
        "coordinates": [[zone_ring(size)] for size in sizes],
    }
    before = deepcopy(geometry)
    assert validate_source_geometry(geometry) is geometry
    assert geometry == before


@pytest.mark.parametrize("limit", ["parts", "rings", "vertices", "positions"])
@pytest.mark.parametrize("excess", [0, 1])
def test_closed_limits_are_inclusive(limit, excess, monkeypatch):
    if limit == "parts":
        geometry = {"type": "MultiPolygon", "coordinates": [[OUTER]] * (1024 + excess)}
    elif limit == "rings":
        geometry = {
            "type": "Polygon",
            "coordinates": [OUTER] + [HOLE] * (1023 + excess),
        }
    elif limit == "vertices":
        # Isolate the per-path guard from the equal whole-geometry budget.
        monkeypatch.setattr(source_geometry, "POSITION_LIMIT", 131073)
        geometry = {"type": "Polygon", "coordinates": [zone_ring(131072 + excess)]}
    else:
        geometry = {
            "type": "MultiPolygon",
            "coordinates": [[zone_ring(65536)], [zone_ring(65536 + excess)]],
        }
    if excess:
        with pytest.raises(ValueError, match=r"^source_geometry_invalid$"):
            validate_source_geometry(geometry)
    else:
        try:
            assert validate_source_geometry(geometry) is geometry
        except ValueError as error:
            raise AssertionError(f"inclusive {limit} limit refused") from error


def test_page_and_server_limits_match():
    page = Path("web/src/stage/layers/source-geometry.ts").read_text()
    assert re.findall(r"rings\.length > (\d+)", page) == [
        str(source_geometry.RING_LIMIT)
    ]
    assert re.findall(r"geometry\.coordinates\.length <= (\d+)", page) == [
        str(source_geometry.PART_LIMIT)
    ]
    assert [n.replace("_", "") for n in re.findall(r"count <= ([\d_]+)", page)] == [
        str(source_geometry.POSITION_LIMIT)
    ]
    assert [
        n.replace("_", "") for n in re.findall(r"points\.length <= ([\d_]+)", page)
    ] == [str(source_geometry.VERTEX_LIMIT)]


@pytest.mark.parametrize(
    "geometry",
    [
        pytest.param(None, id="object-type"),
        pytest.param({"coordinates": [1, 2]}, id="missing-member"),
        pytest.param({"type": "Point", "coordinates": (1, 2)}, id="position-type"),
        pytest.param({"type": "Point", "coordinates": [1]}, id="position-length"),
        pytest.param({"type": "Point", "coordinates": ["1", 2]}, id="number-type"),
        pytest.param({"type": "Point", "coordinates": [1, False]}, id="boolean"),
        pytest.param(
            {"type": "Point", "coordinates": [1, float("inf")]}, id="infinite"
        ),
        pytest.param({"type": "Point", "coordinates": [-181, 2]}, id="longitude-low"),
        pytest.param({"type": "Point", "coordinates": [1, -91]}, id="latitude-low"),
        pytest.param({"type": "LineString", "coordinates": ()}, id="path-type"),
        pytest.param(
            {"type": "LineString", "coordinates": [[1, 2]]}, id="line-minimum"
        ),
        pytest.param(
            {"type": "Polygon", "coordinates": [OUTER[:3]]}, id="ring-minimum"
        ),
        pytest.param({"type": "Polygon", "coordinates": ()}, id="polygon-type"),
        pytest.param(
            {"type": "Polygon", "coordinates": [[[0, 0]] * 4]}, id="zero-area"
        ),
        pytest.param({"type": "MultiPolygon", "coordinates": ()}, id="parts-type"),
        pytest.param({"type": "MultiPolygon", "coordinates": []}, id="parts-minimum"),
    ],
)
def test_geometry_refusal_branches(geometry):
    with pytest.raises(ValueError, match=r"^source_geometry_invalid$"):
        validate_source_geometry(geometry)


@given(
    st.lists(
        st.tuples(
            st.floats(min_value=-180, max_value=180),
            st.floats(min_value=-90, max_value=90),
        ).map(list),
        min_size=2,
        max_size=100,
    )
)
def test_generated_geometry_preserves_source_positions(points):
    geometry = {"type": "LineString", "coordinates": points}
    before = deepcopy(geometry)
    assert validate_source_geometry(geometry) is geometry
    assert geometry == before


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "LineString", "coordinates": [[1, 2]] * 4096},
        {"type": "LineString", "coordinates": [[1, 2]] * 4097},
        {"type": "MultiPolygon", "coordinates": [[OUTER] + [HOLE] * 63] * 64},
    ],
)
def test_former_small_budget_geometries_are_preserved(geometry):
    before = deepcopy(geometry)
    assert validate_source_geometry(geometry) is geometry
    assert geometry == before


_EXACT_FIXTURE = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "web/tests/fixtures/source-geometry-exact.json"
    ).read_text()
)


@pytest.mark.parametrize("case", _EXACT_FIXTURE["cases"], ids=lambda case: case["name"])
def test_shared_exact_orientation(case):
    geometry = deepcopy(case["geometry"])
    before = deepcopy(geometry)
    ring = (
        geometry["coordinates"][0][0]
        if geometry["type"] == "MultiPolygon"
        else geometry["coordinates"][0]
    )
    area = sum(
        Fraction(a[0]) * Fraction(b[1]) - Fraction(b[0]) * Fraction(a[1])
        for a, b in pairwise(ring)
    )
    assert (area > 0) - (area < 0) == case["sign"]
    assert case["accepted"] == (case["sign"] > 0)
    if case["accepted"]:
        assert validate_source_geometry(geometry) is geometry
    else:
        with pytest.raises(ValueError, match=r"^source_geometry_invalid$"):
            validate_source_geometry(geometry)
    assert geometry == before


@pytest.mark.parametrize("case", _EXACT_FIXTURE["cases"], ids=lambda case: case["name"])
def test_shared_exact_hole_orientation(case):
    source = case["geometry"]
    ring = (
        source["coordinates"][0][0]
        if source["type"] == "MultiPolygon"
        else source["coordinates"][0]
    )
    geometry = {"type": "Polygon", "coordinates": [OUTER, ring]}
    before = deepcopy(geometry)
    if case["sign"] < 0:
        assert validate_source_geometry(geometry) is geometry
    else:
        with pytest.raises(ValueError, match=r"^source_geometry_invalid$"):
            validate_source_geometry(geometry)
    assert geometry == before
