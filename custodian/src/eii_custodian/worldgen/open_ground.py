"""SYN-37: plant-free cells from frame outlines, without file access.

Buildings are nonempty mappings with a footprint ``record_key`` and ``geometry``:
pass the chosen footprint, or, until selection, EVERY candidate footprint. No
building is chosen here. Grid rows retain their integer H3 keys and geometries;
landmarks are the reviewed gazetteer rows and districts are frame Boundaries.

Area contact uses the frame's straight longitude-latitude outlines, with zero
area for edge contact. Distance follows those same outlines on the WGS 84 ellipsoid. Each
edge is a continuous linear interpolation in longitude-latitude. Adaptive
midpoint balls bound its entire ellipsoidal image using the path-length bound
R * (abs(delta_lat) + abs(delta_lon)), in radians, where R = a / (1 - f)
bounds both principal radii of curvature everywhere on WGS 84. Triangle inequalities prune
only pairs whose lower bound exceeds the cutoff. A remaining uncertainty of
at most 0.5 metre, including a micrometre roundoff cushion, excludes the cell.
Thus the approximation errs only toward exclusion, by at most that bound.
Unsupported geographic domains refuse instead of returning a smaller set.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Any

from shapely.geometry.base import BaseGeometry

import h3
from eii_core.calc.shape_overlap import _parts
from eii_core.geodesic import _GEODESIC, _refuse_unsupported_domain
from eii_custodian.publicdata.frame.geometry import Boundary, index
from eii_custodian.worldgen.employment.constants import (
    MEDIAN_DIVISOR,
    OPEN_GROUND_DISTANCE_M,
    OPEN_GROUND_ERROR_M,
    OPEN_GROUND_LANDMARKS,
    OPEN_GROUND_RESOLUTIONS,
    OPEN_GROUND_ROUNDOFF_M,
)
from eii_custodian.worldgen.sealed import refuse

_RADIUS_BOUND_M = float(_GEODESIC.a / (1 - _GEODESIC.f))

type Point = tuple[float, float]
type Edge = tuple[Point, Point]


def _rings(geometry: BaseGeometry) -> tuple[tuple[Point, ...], ...]:
    return tuple(
        tuple((lat, lon) for lon, lat in ring)
        for polygon in _parts(geometry.__geo_interface__)
        for ring in polygon
    )


def _checked_outline(geometry: BaseGeometry) -> BaseGeometry:
    if (
        not isinstance(geometry, BaseGeometry)
        or geometry.geom_type not in {"Polygon", "MultiPolygon"}
        or geometry.is_empty
        or not geometry.is_valid
    ):
        refuse()
    for ring in _rings(geometry):
        _refuse_unsupported_domain(ring, closed=True)
    return geometry


def _within_distance(distance_m: float) -> bool:
    return distance_m <= OPEN_GROUND_DISTANCE_M


def _ball(edge: Edge) -> tuple[Point, float]:
    start, end = edge
    centre = tuple((a + b) / MEDIAN_DIVISOR for a, b in zip(start, end, strict=True))
    radius_m = _RADIUS_BOUND_M * math.radians(
        sum(abs(a - b) for a, b in zip(start, end, strict=True)) / MEDIAN_DIVISOR
    )
    return (centre[0], centre[1]), radius_m


def _near_edges(left: Edge, right: Edge) -> bool:
    pending = [(left, right)]
    while pending:
        first, second = pending.pop()
        a, radius_a = _ball(first)
        b, radius_b = _ball(second)
        distance_m = float(_GEODESIC.Inverse(*a, *b)["s12"])
        uncertainty_m = radius_a + radius_b + OPEN_GROUND_ROUNDOFF_M
        if not _within_distance(max(0, distance_m - uncertainty_m)):
            continue
        if _within_distance(distance_m) or uncertainty_m <= OPEN_GROUND_ERROR_M:
            return True
        if radius_a >= radius_b:
            pending.extend((((first[0], a), second), ((a, first[1]), second)))
        else:
            pending.extend(((first, (second[0], b)), (first, (b, second[1]))))
    return False


def _near_outlines(left: BaseGeometry, right: BaseGeometry) -> bool:
    # Intersecting filled polygons have zero separation, including containment.
    if left.intersects(right):
        return True
    return any(
        _near_edges(first, second)
        for a in _rings(left)
        for b in _rings(right)
        for first in pairwise(a)
        for second in pairwise(b)
    )


def _landmark_outlines(
    districts: Sequence[Boundary], landmarks: Sequence[Mapping[str, Any]]
) -> tuple[BaseGeometry, ...]:
    by_key = index(list(districts))
    for geometry in by_key.values():
        _checked_outline(geometry)
    found: set[str] = set()
    members: set[str] = set()
    outlines = []
    for row in landmarks:
        key = row["place_key"]
        if key not in OPEN_GROUND_LANDMARKS or key in found:
            refuse()
        found.add(key)
        selected = row["members"]
        if type(selected) is not list or not selected:
            refuse()
        for member in selected:
            if member not in by_key or member in members:
                refuse()
            members.add(member)
            outlines.append(by_key[member])
    if found != set(OPEN_GROUND_LANDMARKS):
        refuse()
    return tuple(outlines)


def _grid_outlines(grid: Sequence[Mapping[str, Any]]) -> dict[str, BaseGeometry]:
    if not grid:
        refuse()
    outlines = {}
    for row in grid:
        raw, resolution = row["cell"], row["resolution"]
        if type(raw) is not int or type(resolution) is not int:
            refuse()
        cell = h3.int_to_str(raw)
        # Decode the full index: resolution bits alone do not prove a cell.
        h3.cell_to_boundary(cell)
        if (
            resolution not in OPEN_GROUND_RESOLUTIONS
            or h3.get_resolution(cell) != resolution
            or cell in outlines
        ):
            refuse()
        outlines[cell] = _checked_outline(row["geometry"])
    return outlines


def excluded_cells(
    grid: Sequence[Mapping[str, Any]],
    districts: Sequence[Boundary],
    landmarks: Sequence[Mapping[str, Any]],
    buildings: Sequence[Mapping[str, Any]],
) -> frozenset[str]:
    """Return a nonempty proper subset; every malformed input refuses closed."""
    failed = False
    result: frozenset[str] = frozenset()
    try:
        outlines = _grid_outlines(grid)
        areas = _landmark_outlines(districts, landmarks)
        if not buildings:
            refuse()
        candidates = []
        for row in buildings:
            if type(row["record_key"]) is not str or not row["record_key"]:
                refuse()
            candidates.append(_checked_outline(row["geometry"]))
        result = frozenset(
            cell
            for cell, outline in outlines.items()
            if any(outline.intersection(area).area > 0 for area in areas)
            or any(_near_outlines(outline, building) for building in candidates)
        )
        if not result or len(result) == len(outlines):
            refuse()
    except Exception:
        failed = True
    if failed:
        refuse()
    return result
