"""The prepared outline and the sorted simple test give the plain answers.

The measure is the plain form: ``point_in_ring`` and ``point_in_polygon`` as they
stand in the module, and the plain form of ``ring_is_simple``, kept here since
decision 0223. Every ring is invented; nothing here is a place.
"""

from __future__ import annotations

import itertools
import math
import tracemalloc
from collections.abc import Callable, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

import h3
from eii_core import shapes
from eii_core.grid import cell_centre, cells_in_polygon
from eii_core.shapes import (
    Point,
    Polygon,
    exact_point,
    point_in_land,
    point_in_polygon,
    point_in_ring,
    polygon_inside_land,
    ring_is_simple,
)

type Corner = tuple[object, object]
type Corners = tuple[Corner, ...]

# (latitude, longitude). A corner twice in a row makes an edge of no length.
SQUARE: Corners = ((0, 0), (0, 4), (4, 4), (4, 0))
DIAMOND: Corners = ((-4, 0), (0, 4), (4, 0), (0, -4))
CORNER_TWICE: Corners = ((0, 0), (0, 0), (0, 3), (3, 3))
CORNER_TWICE_AT_THE_END: Corners = ((0, 0), (0, 3), (3, 3), (0, 0), (0, 0))
BOW_TIE: Corners = ((0, 0), (4, 4), (0, 4), (4, 0))
STEPS: Corners = ((0, 0), (0, 4), (2, 4), (2, 2), (4, 2), (4, 0))
SLIVER: Corners = ((0, 0), (0, 4), (Fraction(1, 1000), 4))
NEEDLE: Corners = ((0, 0), (4, Fraction(1, 1000)), (4, 0))
MEMBERSHIP_RINGS = (
    SQUARE,
    DIAMOND,
    CORNER_TWICE,
    CORNER_TWICE_AT_THE_END,
    BOW_TIE,
    STEPS,
    SLIVER,
    NEEDLE,
)

# Not simple: a crossing; a corner on another edge whose box it only touches;
# two boxes that meet in one point; a fold-back; level edges on one line.
TOUCH_BY_BOX: Corners = ((0, 0), (0, 4), (2, 4), (0, 2), (2, 0))
CORNERS_MEET: Corners = ((0, 0), (0, 2), (1, 1), (2, 2), (2, 0), (1, 1))
FOLD_BACK: Corners = ((0, 0), (0, 2), (0, 1), (1, 1))
LEVEL_OVERLAP: Corners = ((0, 0), (0, 3), (1, 3), (1, 2), (0, 2), (0, 1), (2, 1))
CROSSED_BY_THE_HIGHEST: Corners = ((0, 0), (3, 3), (3, 0), (2, 3))
SIMPLE_VERDICTS = (
    (SQUARE, True),
    (DIAMOND, True),
    (STEPS, True),
    (SLIVER, True),
    (BOW_TIE, False),
    (TOUCH_BY_BOX, False),
    (CORNERS_MEET, False),
    (FOLD_BACK, False),
    (LEVEL_OVERLAP, False),
    (CROSSED_BY_THE_HIGHEST, False),
)


def _prepared(rings: Polygon) -> Callable[[Point], bool]:
    """The prepared form under test. The unchanged code has none."""
    form = getattr(shapes, "PreparedPolygon", None)
    assert form is not None, "eii_core.shapes has no prepared outline"
    answer: Callable[[Point], bool] = form(rings).holds
    return answer


def _exact(corners: Corners) -> tuple[Point, ...]:
    return tuple(exact_point(*corner) for corner in corners)


def _items(rings: Sequence[Sequence[Point]]) -> list[Point]:
    """Whole points around the ring, every corner and the middle of every edge."""
    found = [exact_point(lat, lon) for lat in range(-5, 6) for lon in range(-5, 6)]
    for ring in rings:
        found.extend(ring)
        for start, end in itertools.pairwise((*ring, ring[0])):
            found.append(((start[0] + end[0]) / 2, (start[1] + end[1]) / 2))
    return found


def _plain_ring_is_simple(points: Sequence[Corner]) -> bool:
    """The form of ``ring_is_simple`` before decision 0223: every pair of edges."""
    if len(points) == 0:
        return False
    vertices = [exact_point(point[0], point[1]) for point in points]
    if vertices[0] == vertices[-1]:
        vertices = vertices[:-1]
    count = len(vertices)
    if count < 3:
        return False
    for index in range(count):
        if shapes._adjacent_overlap(
            vertices[index],
            vertices[(index + 1) % count],
            vertices[(index + 2) % count],
        ):
            return False
    for left in range(count):
        for right in range(left + 1, count):
            if shapes._cycle_adjacent(left, right, count):
                continue
            if shapes._edges_share_point(
                vertices[left],
                vertices[(left + 1) % count],
                vertices[right],
                vertices[(right + 1) % count],
            ):
                return False
    return True


_WHOLE = st.integers(-4, 4)
_GRID_RINGS = st.lists(st.tuples(_WHOLE, _WHOLE), min_size=1, max_size=9)
_DIRECTIONS = tuple(
    (
        Decimal(str(round(math.sin(2 * math.pi * step / 16), 3))),
        Decimal(str(round(math.cos(2 * math.pi * step / 16), 3))),
    )
    for step in range(16)
)
# Star shapes: one corner in each direction, some pulled in, so most are simple.
_STAR_RINGS = st.lists(st.integers(1, 5), min_size=16, max_size=16).map(
    lambda reach: [
        (lat * far, lon * far)
        for far, (lat, lon) in zip(reach, _DIRECTIONS, strict=True)
    ]
)
_THIN = st.integers(1, 1000).map(lambda part: Fraction(1, part))
_SLIVER_RINGS = st.tuples(_WHOLE, _WHOLE, _THIN).map(
    lambda at: [(at[0], at[1]), (at[0], at[1] + 5), (at[0] + at[2], at[1] + 5)]
)
_RINGS = st.one_of(_GRID_RINGS, _STAR_RINGS, _SLIVER_RINGS).map(tuple)


@given(corners=_RINGS)
@example(corners=SQUARE)
@example(corners=DIAMOND)
@example(corners=CORNER_TWICE)
@example(corners=CORNER_TWICE_AT_THE_END)
@example(corners=BOW_TIE)
@example(corners=STEPS)
@example(corners=SLIVER)
@example(corners=NEEDLE)
def test_a_prepared_ring_gives_the_plain_answers(corners: Corners) -> None:
    ring = _exact(corners)
    holds = _prepared((ring,))
    for item in _items((ring,)):
        assert holds(item) is point_in_ring(item, ring), (corners, item)


@given(outer=_RINGS, holes=st.lists(_RINGS, max_size=2))
@example(outer=SQUARE, holes=[((1, 1), (1, 3), (3, 3), (3, 1))])
@example(outer=SQUARE, holes=[((1, 1), (1, 1), (1, 3), (3, 3))])
@example(outer=CORNER_TWICE, holes=[DIAMOND])
def test_a_prepared_polygon_gives_the_plain_answers(
    outer: Corners, holes: list[Corners]
) -> None:
    rings = tuple(_exact(corners) for corners in (outer, *holes))
    holds = _prepared(rings)
    for item in _items(rings):
        assert holds(item) is point_in_polygon(item, rings), (outer, holes, item)


def test_the_named_rings_have_items_inside_and_outside() -> None:
    """Both answers occur, so the comparisons above are not empty."""
    for corners in MEMBERSHIP_RINGS:
        ring = _exact(corners)
        answers = {point_in_ring(item, ring) for item in _items((ring,))}
        # An edge of no length holds every point in the plain form.
        expected = {True} if len(set(ring)) < len(ring) else {True, False}
        assert answers == expected, corners


@pytest.mark.parametrize(
    "ring",
    [(), ((1, 1),), ((1, 1), (1, 1)), ((0, 0), (2, 2))],
    ids=["empty", "one_corner", "one_corner_twice", "one_edge"],
)
def test_a_ring_without_a_surface_gives_the_plain_answers(ring: Corners) -> None:
    exact = _exact(ring)
    holds = _prepared((exact,))
    for item in _exact(((1, 1), (0, 0), (3, 3), (0, 1))):
        assert holds(item) is point_in_ring(item, exact), item


def test_a_prepared_polygon_converts_as_the_plain_form_does() -> None:
    corners = ((0, 0), (0, Decimal("0.5")), (0.5, 0.5))
    holds = _prepared((corners,))  # type: ignore[arg-type]
    for item in ((0, 0.25), (Decimal("0.25"), "0.25"), (1, 1)):
        plain = point_in_polygon(item, (corners,))  # type: ignore[arg-type]
        assert holds(item) is plain  # type: ignore[arg-type]


@given(corners=_RINGS)
@example(corners=CORNER_TWICE)
@example(corners=TOUCH_BY_BOX)
@example(corners=CORNERS_MEET)
@example(corners=LEVEL_OVERLAP)
@example(corners=CROSSED_BY_THE_HIGHEST)
def test_the_simple_test_gives_the_plain_answer(corners: Corners) -> None:
    assert ring_is_simple(corners) is _plain_ring_is_simple(corners)


@pytest.mark.parametrize(("corners", "verdict"), SIMPLE_VERDICTS)
def test_the_named_rings_are_simple_or_not(corners: Corners, verdict: bool) -> None:
    """Every start corner and both directions, because the sorted order differs."""
    assert _plain_ring_is_simple(corners) is verdict
    for start in range(len(corners)):
        turned = (*corners[start:], *corners[:start])
        assert ring_is_simple(turned) is verdict
        assert ring_is_simple(tuple(reversed(turned))) is verdict


_MIDDLE = h3.latlng_to_cell(0.0, 0.0, 9)
_COARSE = h3.cell_to_parent(_MIDDLE, 8)
FRAME = (
    *((h3.str_to_int(cell), 9) for cell in h3.grid_disk(_MIDDLE, 4)),
    *((h3.str_to_int(cell), 8) for cell in h3.grid_disk(_COARSE, 2)),
)


def _plain_cells(polygon: Polygon) -> tuple[int, ...]:
    inside = {
        cell
        for cell, _resolution in FRAME
        if point_in_polygon(exact_point(*cell_centre(cell)), polygon)
    }
    return tuple(sorted(inside))


def _through_centres(corners: Corners) -> tuple[Point, ...]:
    """Corners on exact cell centres, so centres fall on corners and level lines."""
    return tuple(
        exact_point(*cell_centre(FRAME[(7 * int(str(a)) + int(str(b))) % 61][0]))
        for a, b in corners
    )


@given(corners=_GRID_RINGS.map(tuple))
@example(corners=SQUARE)
def test_the_same_cells_are_selected(corners: Corners) -> None:
    ring = _through_centres(corners)
    assert cells_in_polygon((ring,), FRAME) == _plain_cells((ring,))


def test_cells_of_both_resolutions_are_inside_and_outside() -> None:
    side = Decimal("0.008")
    square = _exact(((-side, -side), (-side, side), (side, side), (side, -side)))
    chosen = cells_in_polygon((square,), FRAME)
    assert chosen == _plain_cells((square,))
    for resolution in (8, 9):
        stored = {cell for cell, held in FRAME if held == resolution}
        assert stored & set(chosen) and stored - set(chosen)


CORNERS = 1100
ITEMS = 5000


def _round_ring() -> tuple[Point, ...]:
    """A convex ring whose four outermost corners lie on the two axes."""
    return tuple(
        exact_point(
            Decimal(str(round(0.05 * math.sin(turn), 9))),
            Decimal(str(round(0.05 * math.cos(turn), 9))),
        )
        for turn in (2 * math.pi * step / CORNERS for step in range(CORNERS))
    )


def test_an_item_meets_only_the_edges_at_its_latitude(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Work counted, not time.

    A level line meets a convex ring in two points at most, or along one edge.
    Each point lies on two edges at most, so four edges stand at the latitude of
    an item. Each is asked once for the edge and once for the ray: eight tests.
    """
    bound = 8 * ITEMS
    tests = 0
    on_segment, ray_inside = shapes._on_segment, shapes._ray_inside

    def count(edges: int) -> None:
        nonlocal tests
        tests += edges
        assert tests <= bound, "more edge tests than the edges at the latitude"

    def counted_segment(point: Point, start: Point, end: Point) -> bool:
        count(1)
        return on_segment(point, start, end)

    def counted_ray(point: Point, closed: Sequence[Point]) -> bool:
        count(len(closed) - 1)
        return ray_inside(point, closed)

    monkeypatch.setattr(shapes, "_on_segment", counted_segment)
    monkeypatch.setattr(shapes, "_ray_inside", counted_ray)
    frame = tuple(
        (h3.str_to_int(cell), 9) for cell in sorted(h3.grid_disk(_MIDDLE, 41))[:ITEMS]
    )
    assert len(frame) == ITEMS
    chosen = cells_in_polygon((_round_ring(),), frame)
    assert 0 < len(chosen) < ITEMS
    assert tests >= len(chosen)


def test_the_prepared_form_of_a_jagged_ring_stays_small() -> None:
    """Memory, not time: the edges are not kept again for each corner they pass.

    Every upright edge of this comb passes the latitude of every corner, so one
    entry for each such pair is 1.2 million entries, over nine million bytes of
    references alone. Split over halves of the corners, an edge has at most two
    entries for each of twelve halvings: 26,400 entries in all.
    """
    comb = tuple(
        exact_point((step if step % 2 else 5000 + step), step)
        for step in range(CORNERS)
    )
    tracemalloc.start()
    try:
        holds = _prepared((comb,))
        kept, _peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert kept < 4_000_000
    for item in _exact(((3000, 5), (3000, 500), (0, 0), (5000, 0), (5001, 2))):
        assert holds(item) is point_in_ring(item, comb), item


def test_only_edges_whose_boxes_meet_are_compared(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Work counted, not time.

    Between two outermost corners the ring only rises or only falls, so boxes of
    edges that are not neighbours lie apart. One pair for each edge is therefore
    a wide bound; the plain form compares about 603,000 pairs.
    """
    pairs = 0
    share_point = shapes._edges_share_point

    def counted(left: Point, right: Point, near: Point, far: Point) -> bool:
        nonlocal pairs
        pairs += 1
        assert pairs <= CORNERS, "more pairs of edges than boxes that meet"
        return share_point(left, right, near, far)

    monkeypatch.setattr(shapes, "_edges_share_point", counted)
    assert ring_is_simple(_round_ring()) is True


def _prepared_land(land: Sequence[Polygon]) -> Any:
    form = getattr(shapes, "PreparedLand", None)
    assert form is not None, "eii_core.shapes has no prepared land"
    return form(land)


def _box(south: object, west: object, north: object, east: object) -> tuple[Point, ...]:
    corners = ((south, west), (south, east), (north, east), (north, west))
    return _exact((*corners, corners[0]))


# Two squares with a shared border, a square that only touches at a corner, and
# one with a hole. Between them stands a gap of the union.
LAND: tuple[Polygon, ...] = (
    (_box(-4, -4, 0, 0),),
    (_box(-4, 0, 0, 4),),
    (_box(0, 0, 4, 4), _box(1, 1, 2, 2)),
)
# Eight squares around an open middle, which belongs to no polygon.
RING_OF_LAND: tuple[Polygon, ...] = tuple(
    (_box(lat, lon, lat + 2, lon + 2),)
    for lat in (-3, -1, 1)
    for lon in (-3, -1, 1)
    if (lat, lon) != (-1, -1)
)
# Two squares that touch one upright line, with a gap between them on that line.
GAP_ON_A_LINE: tuple[Polygon, ...] = ((_box(0, 0, 3, 3),), (_box(4, 1, 5, 4),))
# (ring, land, answer): across a shared border; over a hole; around the hole;
# around the open middle; along the outer border; through one touching corner;
# along a border with a gap.
LAND_VERDICTS = (
    (((-3, -2), (-3, 2), (-1, 0)), LAND, True),
    (((1, 1), (1, 3), (3, 3), (3, 1)), LAND, False),
    (((0, 0), (0, 4), (4, 4), (4, 0)), LAND, False),
    (((-2, -2), (-2, 2), (2, 2), (2, -2)), RING_OF_LAND, False),
    (((-3, -3), (-3, 3), (-2, 3), (-2, -3)), RING_OF_LAND, True),
    (((-4, -4), (-4, 4), (0, 4), (0, -4)), LAND, True),
    (((-1, -1), (-1, 1), (1, Fraction(1, 2)), (1, 0)), LAND, False),
    (((0, 2), (0, 4), (4, 4), (4, 3), (2, 2)), LAND, True),
    (((4, 3), (0, 3)), GAP_ON_A_LINE, False),
)


@given(corners=_RINGS, land=st.sampled_from((LAND, RING_OF_LAND, ())))
@example(corners=((-3, -2), (-3, 2), (-1, 0)), land=LAND)
@example(corners=((-2, -2), (-2, 2), (2, 2), (2, -2)), land=RING_OF_LAND)
@example(corners=(), land=LAND)
def test_the_prepared_land_gives_the_plain_answers(
    corners: Corners, land: tuple[Polygon, ...]
) -> None:
    ring = _exact(corners)
    prepared = _prepared_land(land)
    assert prepared.holds_ring(ring) is polygon_inside_land(ring, land)
    for item in (*ring, *_exact(((0, 0), (1, 1), (0, 4), (5, 5), (-1, 0)))):
        assert prepared.holds(item) is point_in_land(item, land)


@pytest.mark.parametrize(
    ("corners", "land", "verdict"), LAND_VERDICTS, ids=range(len(LAND_VERDICTS))
)
def test_the_named_rings_lie_on_the_land_or_not(
    corners: Corners, land: tuple[Polygon, ...], verdict: bool
) -> None:
    ring = _exact(corners)
    assert polygon_inside_land(ring, land) is verdict
    assert _prepared_land(land).holds_ring(ring) is verdict


def test_a_drawn_ring_meets_only_the_land_edges_near_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Work counted, not time.

    A small square stands in the middle of a wide convex land. No land edge has a
    box that meets a side of the square, so no crossing is computed at all. The
    plain form computes one for each side and each of the 1,100 land edges.
    """
    crossings = 0
    crossing = shapes._segment_t

    def counted(start: Point, end: Point, other: Point, far: Point) -> Fraction | None:
        nonlocal crossings
        crossings += 1
        return crossing(start, end, other, far)

    monkeypatch.setattr(shapes, "_segment_t", counted)
    side = Decimal("0.001")
    square = _box(-side, -side, side, side)
    land = ((_round_ring(),),)
    assert _prepared_land(land).holds_ring(square) is True
    assert crossings == 0
    assert polygon_inside_land(square, land) is True
    assert crossings == 4 * CORNERS


@given(outer=_GRID_RINGS.map(tuple), hole=_GRID_RINGS.map(tuple))
@example(outer=SQUARE, hole=((1, 1), (1, 2), (2, 2)))
@example(outer=((0, 0), (0, 0), (2, 0)), hole=SQUARE)
@example(outer=SQUARE, hole=((1, 1), (1, 1), (2, 1)))
def test_the_boundary_is_that_of_the_plain_test(outer: Corners, hole: Corners) -> None:
    """An edge or a corner of any ring, also of a ring with an edge of no length."""
    rings = (_exact(outer), _exact(hole))
    prepared = shapes.PreparedPolygon(rings)
    for point in _items(rings):
        assert prepared.on_boundary(point) is shapes.point_on_polygon_boundary(
            point, rings
        )
