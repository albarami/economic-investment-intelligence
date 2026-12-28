"""Invented cells and outlines only; no held frame or building is read."""

from __future__ import annotations

import copy
import math
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.sealed_world_helpers import scenario
from custodian.tests.worldgen.test_sealed_world_scenario import admit, assert_closed
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import MultiPolygon, Polygon, box

import h3
from eii_core.shapes import EARTH_RADIUS_M, great_circle_m
from eii_custodian.publicdata.frame.geometry import Boundary
from eii_custodian.publicdata.places.review import (
    load_flagship_candidates,
    load_showcase_gazetteer,
)
from eii_custodian.worldgen.open_ground import excluded_cells
from eii_custodian.worldgen.sealed import SealedWorldError

ROOT = repository_root(Path(__file__))


def fixture():
    grid = [
        dict(
            cell=h3.str_to_int(h3.latlng_to_cell(0, i / 10, 9)),
            resolution=9,
            geometry=box(i / 10, 0, i / 10 + 0.002, 0.002),
        )
        for i in range(8)
    ]
    districts = [
        Boundary(f"syn-d-{i}", "", "", "", row["geometry"])
        for i, row in enumerate(grid[:4])
    ]
    landmarks = [
        dict(place_key=f"landmark:{i}", members=[d.key])
        for i, d in enumerate(districts)
    ]
    buildings = [dict(record_key="syn-building-a", geometry=grid[4]["geometry"])]
    return grid, districts, landmarks, buildings


def cells(grid, indexes):
    return frozenset(h3.int_to_str(grid[i]["cell"]) for i in indexes)


def test_t1_handwritten_set():
    args = fixture()
    assert excluded_cells(*args) == cells(args[0], [0, 1, 2, 3, 4])


@pytest.mark.parametrize("width", [0.001, 0.0009])
def test_t2_area_overlap_and_contact(width):
    grid, districts, landmarks, buildings = fixture()
    # Half of cell zero (and slightly less), without its interior centre; touching cell one only at an edge.
    districts[0] = Boundary("syn-d-0", "", "", "", box(0, 0, width, 0.002))
    districts[1] = Boundary("syn-d-1", "", "", "", box(0.09, 0, 0.1, 0.002))
    # One whole cell and an area smaller than its cell.
    districts[3] = Boundary("syn-d-3", "", "", "", box(0.3001, 0.0001, 0.3002, 0.0002))
    result = excluded_cells(grid, districts, landmarks, buildings)
    assert result == cells(grid, [0, 2, 3, 4])


def distance_fixture(gap_m):
    from geographiclib.geodesic import Geodesic

    args = list(fixture())
    args[0][5]["geometry"] = box(-0.02, -0.00001, 0, 0.00001)
    longitude = Geodesic.WGS84.Direct(0, 0, 90, gap_m)["lon2"]
    args[3] = [
        dict(
            record_key="syn-building-a",
            geometry=box(longitude, -0.00001, longitude + 0.00001, 0.00001),
        )
    ]
    return args


@pytest.mark.parametrize("gap,excluded", [(999, True), (1001, False)])
def test_t3_outline_distance(gap, excluded):
    args = distance_fixture(gap)
    assert (h3.int_to_str(args[0][5]["cell"]) in excluded_cells(*args)) is excluded
    assert great_circle_m((0, -0.01), (0, math.degrees(gap / EARTH_RADIUS_M))) > 1000


def test_t3_building_inside_cell():
    args = list(fixture())
    args[3] = [
        dict(record_key="syn-building-a", geometry=box(0.4001, 0.0001, 0.4002, 0.0002))
    ]
    assert excluded_cells(*args) == cells(args[0], [0, 1, 2, 3, 4])


def test_t3_inclusive_comparison():
    from eii_custodian.worldgen.open_ground import _within_distance

    assert _within_distance(1000)
    assert not _within_distance(1000.00001)


def test_t4_candidates_union():
    args = list(fixture())
    second = dict(record_key="syn-building-b", geometry=args[0][6]["geometry"])
    first = excluded_cells(*args)
    args[3] = [second]
    other = excluded_cells(*args)
    args[3] = [fixture()[3][0], second]
    assert excluded_cells(*args) == first | other == cells(args[0], [0, 1, 2, 3, 4, 6])
    assert first < first | other and other < first | other


@pytest.mark.parametrize(
    "fault",
    [
        "grid_empty",
        "grid_duplicate",
        "cell_text",
        "cell_bool",
        "cell_invalid",
        "resolution",
        "resolution_bool",
        "landmark_missing",
        "landmark_duplicate",
        "landmark_empty",
        "member_unknown",
        "member_duplicate",
        "district_duplicate",
        "empty_outline",
        "invalid_outline",
        "nonfinite_outline",
        "buildings_empty",
        "building_key",
        "result_empty",
        "result_all",
        "landmark_unknown",
        "members_type",
        "member_cross_duplicate",
        "point_outline",
        "z_outline",
        "domain_outline",
        "district_outline",
        "building_outline",
    ],
)
def test_t5_refusals(fault):
    args = list(copy.deepcopy(fixture()))
    grid, districts, landmarks, buildings = args
    if fault == "grid_empty":
        args[0] = []
    elif fault == "grid_duplicate":
        grid.append(grid[0])
    elif fault == "cell_text":
        grid[0]["cell"] = "SYN-private-key"
    elif fault == "cell_bool":
        grid[0]["cell"] = True
    elif fault == "cell_invalid":
        grid[0]["cell"] = 1
    elif fault == "resolution":
        grid[0]["resolution"] = 8
    elif fault == "resolution_bool":
        grid[0]["resolution"] = True
    elif fault == "landmark_missing":
        landmarks.pop()
    elif fault == "landmark_duplicate":
        landmarks.append(landmarks[0])
    elif fault == "landmark_empty":
        landmarks[0]["members"] = []
    elif fault == "member_unknown":
        landmarks[0]["members"] = ["SYN-private-key"]
    elif fault == "member_duplicate":
        landmarks[0]["members"] *= 2
    elif fault == "district_duplicate":
        districts.append(districts[0])
    elif fault == "empty_outline":
        grid[0]["geometry"] = Polygon()
    elif fault == "invalid_outline":
        grid[0]["geometry"] = Polygon([(0, 0), (1, 1), (0, 1), (1, 0)])
    elif fault == "nonfinite_outline":
        buildings[0]["geometry"] = Polygon([(0, 0), (math.inf, 1), (1, 0)])
    elif fault == "buildings_empty":
        args[3] = []
    elif fault == "building_key":
        buildings[0]["record_key"] = None
    elif fault == "result_empty":
        args[0] = grid[6:]
    elif fault == "result_all":
        args[0] = grid[:4]
    elif fault == "landmark_unknown":
        landmarks[0]["place_key"] = "SYN-private-key"
    elif fault == "members_type":
        landmarks[0]["members"] = "SYN-private-key"
    elif fault == "member_cross_duplicate":
        landmarks[1]["members"] = landmarks[0]["members"]
    elif fault == "point_outline":
        grid[0]["geometry"] = grid[0]["geometry"].centroid
    elif fault == "z_outline":
        grid[0]["geometry"] = Polygon([(0, 0, 1), (1, 0, 1), (0, 1, 1)])
    elif fault == "domain_outline":
        grid[0]["geometry"] = box(0, 81, 1, 82)
    elif fault == "district_outline":
        districts[0] = Boundary("syn-d-0", "", "", "", Polygon())
    elif fault == "building_outline":
        buildings[0]["geometry"] = Polygon()
    with pytest.raises(SealedWorldError) as caught:
        excluded_cells(*args)
    assert_closed(caught.value, "WORLD_INPUT")
    assert "SYN-private-key" not in str(caught.value)


def test_t6_committed_shapes():
    review = ROOT / "custodian/publicdata/review"
    _, landmarks = load_showcase_gazetteer(review / "showcase_gazetteer.yaml", None)
    _, candidates = load_flagship_candidates(review / "flagship_candidates.yaml", None)
    assert {row["place_key"] for row in landmarks} == {
        f"landmark:{i}" for i in range(4)
    }
    assert all(row["members"] for row in landmarks)
    assert candidates and all(
        isinstance(row["record_key"], str) and row["record_key"] for row in candidates
    )
    args = list(fixture())
    args[1] = [
        Boundary(member, "", "", "", args[0][i]["geometry"])
        for i, row in enumerate(landmarks)
        for member in row["members"]
    ]
    args[2] = landmarks
    args[3] = [
        dict(record_key=row["record_key"], geometry=args[0][4]["geometry"])
        for row in candidates
    ]
    assert excluded_cells(*args) == cells(args[0], [0, 1, 2, 3, 4])


@pytest.mark.parametrize("index", range(5))
def test_t7_plants_refuse(index):
    args = fixture()
    excluded = excluded_cells(*args)
    document = scenario()
    document["plants"][0]["cell"] = h3.int_to_str(args[0][index]["cell"])
    frame = cells(args[0], range(8)) | frozenset(
        {"syn-cell-a", "syn-cell-c", "syn-cell-d"}
    )
    with pytest.raises(SealedWorldError) as caught:
        admit(document, frame_cells=frame, excluded_cells=excluded)
    assert_closed(caught.value, "SCENARIO_EXCLUDED_CELL")


def test_t7_empty_set_refuses():
    with pytest.raises(SealedWorldError) as caught:
        admit(excluded_cells=frozenset())
    assert_closed(caught.value, "SCENARIO_SHAPE")


@settings(max_examples=12, deadline=None)
@given(
    gap=st.floats(min_value=995, max_value=1005, allow_nan=False, allow_infinity=False)
)
def test_t8_distance_independent_samples(gap):
    from geographiclib.geodesic import Geodesic

    from eii_custodian.worldgen.open_ground import _near_outlines

    # Short drawn rectangles: a dense independent Cartesian point count bounds
    # the unsampled minimum by less than half a metre.
    degrees_m = math.degrees(1 / EARTH_RADIUS_M)
    left = box(-degrees_m, -degrees_m, 0, degrees_m)
    right = box(gap * degrees_m, -degrees_m, (gap + 1) * degrees_m, degrees_m)
    points = [
        [p.boundary.interpolate(i / 40, normalized=True) for i in range(40)]
        for p in (left, right)
    ]
    sampled = min(
        Geodesic.WGS84.Inverse(a.y, a.x, b.y, b.x)["s12"]
        for a in points[0]
        for b in points[1]
    )
    answer = _near_outlines(left, right)
    if sampled <= 1000:
        assert answer
    if sampled > 1001:
        assert not answer


@settings(max_examples=12, deadline=None)
@given(order=st.permutations(tuple(range(8))))
def test_t8_order_invariant(order):
    grid, districts, landmarks, buildings = fixture()
    buildings.append(dict(record_key="syn-building-b", geometry=grid[6]["geometry"]))
    expected = excluded_cells(grid, districts, landmarks, buildings)
    assert (
        excluded_cells(
            [grid[i] for i in order],
            list(reversed(districts)),
            list(reversed(landmarks)),
            list(reversed(buildings)),
        )
        == expected
    )


@pytest.mark.parametrize("gap,expected", [(999, True), (1001, False)])
def test_t3_ellipsoidal_north_distance(gap, expected):
    from geographiclib.geodesic import Geodesic

    args = list(fixture())
    latitude = Geodesic.WGS84.Direct(0, 0, 0, gap)["lat2"]
    args[0][5]["geometry"] = box(-0.00001, -0.02, 0.00001, 0)
    args[3] = [
        dict(
            record_key="syn-building-a",
            geometry=box(-0.00001, latitude, 0.00001, latitude + 0.00001),
        )
    ]
    assert (h3.int_to_str(args[0][5]["cell"]) in excluded_cells(*args)) is expected


def test_t10_area_separated_parts():
    grid, districts, landmarks, buildings = fixture()
    # Part one covers cell zero; part two covers cell six, far from it.
    districts[0] = Boundary(
        "syn-d-0",
        "",
        "",
        "",
        MultiPolygon([grid[0]["geometry"], grid[6]["geometry"]]),
    )
    assert excluded_cells(grid, districts, landmarks, buildings) == cells(
        grid, [0, 1, 2, 3, 4, 6]
    )


def hole_fixture():
    grid, districts, landmarks, buildings = fixture()
    # The outer area covers cells zero through three. The large hole contains
    # cell zero wholly, and its eastern rim touches cell one's western edge.
    # Cells two and three remain filled area; cell four is the building.
    outline = Polygon(
        box(-0.02, -0.02, 0.32, 0.02).exterior.coords,
        [box(-0.01, -0.01, 0.1, 0.01).exterior.coords],
    )
    districts[0] = Boundary("syn-d-0", "", "", "", outline)
    # Move the second landmark's old cell-one area onto the filled east side.
    districts[1] = Boundary("syn-d-1", "", "", "", grid[2]["geometry"])
    return grid, districts, landmarks, buildings


def area_copy(outline):
    """Identity seam for the hole-filling plant; production helpers stay intact."""
    return outline


def test_t10_cell_wholly_in_hole():
    grid, districts, landmarks, buildings = hole_fixture()
    first = districts[0]
    districts[0] = Boundary(first.key, "", "", "", area_copy(first.geometry))
    assert excluded_cells(grid, districts, landmarks, buildings) == cells(
        grid, [1, 2, 3, 4]
    )
    assert cells(grid, [0]).isdisjoint(
        excluded_cells(grid, districts, landmarks, buildings)
    )


def test_t10_cell_only_touches_hole_rim():
    grid, districts, landmarks, buildings = hole_fixture()
    # Put cell one inside the hole with just its eastern edge on the hole rim.
    grid[1]["geometry"] = box(0.098, 0, 0.1, 0.002)
    assert excluded_cells(grid, districts, landmarks, buildings) == cells(
        grid, [2, 3, 4]
    )


def test_t10_building_separated_parts():
    grid, districts, landmarks, buildings = fixture()
    buildings[0]["geometry"] = MultiPolygon([grid[4]["geometry"], grid[6]["geometry"]])
    assert excluded_cells(grid, districts, landmarks, buildings) == cells(
        grid, [0, 1, 2, 3, 4, 6]
    )
