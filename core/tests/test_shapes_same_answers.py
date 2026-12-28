"""The whole-number forms give the answers of the fraction forms of the base.

The pattern is ``shapes_base_pattern``: the module as it stood before the
whole-number decision of the prepared ring, byte for byte. The old form of the
cell selection stands below, bound to that pattern. Every ring, point and cell
is invented; nothing here is a place.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from core.tests import shapes_base_pattern as old
from hypothesis import given, settings
from hypothesis import strategies as st

import h3
from eii_core import grid
from eii_core import shapes as new

F = Fraction
D = Decimal
HAIR = F(1, 10**40)
MANY = D("1." + "3" * 40)
REFUSALS = (ArithmeticError, AttributeError, LookupError, TypeError, ValueError)

# (latitude, longitude). The awkward rings of the order, each by its name.
NAMED_RINGS: dict[str, Any] = {
    "square": ((0, 0), (0, 4), (4, 4), (4, 0)),
    "square_closed": ((0, 0), (0, 4), (4, 4), (4, 0), (0, 0)),
    "clockwise": ((0, 0), (4, 0), (4, 4), (0, 4)),
    "fold": ((0, 0), (4, 4), (0, 4), (4, 0)),
    "fold_back": ((0, 0), (0, 4), (0, 2), (3, 2)),
    "double_corner": ((0, 0), (0, 0), (0, 3), (3, 3)),
    "double_corner_at_the_end": ((0, 0), (0, 3), (3, 3), (0, 0), (0, 0)),
    "corner_twice_not_in_a_row": ((0, 0), (0, 4), (4, 4), (0, 4), (4, 0)),
    "corner_on_an_edge": ((0, 0), (0, 4), (4, 4), (0, 2), (4, 0)),
    "touching_edges": ((0, 0), (0, 6), (3, 6), (0, 4), (0, 2), (3, 0)),
    "touching_in_one_point": ((0, 0), (0, 2), (2, 2), (2, 4), (4, 4), (4, 2), (2, 2)),
    "level_edges_on_one_line": ((0, 0), (0, 2), (0, 4), (3, 4)),
    "upright_edges": ((0, 0), (0, 3), (2, 3), (5, 3), (5, 0), (2, 0)),
    "steps": ((0, 0), (0, 4), (2, 4), (2, 2), (4, 2), (4, 0)),
    "no_area": ((0, 0), (1, 1), (2, 2)),
    "two_corners": ((0, 0), (1, 1)),
    "one_corner": ((0, 0),),
    "empty": (),
    "thirds_and_sevenths": (
        (F(1, 3), F(1, 7)),
        (F(1, 3), F(22, 7)),
        (F(10, 3), F(22, 7)),
        (F(10, 3), F(1, 7)),
    ),
    "a_denominator_for_each_corner": ((0, 0), (0, 1), (F(1, 2), F(1, 2))),
    "halves_after_a_whole_corner": ((1, 1), (1, F(7, 2)), (F(5, 2), F(7, 2)), (2, 1)),
    "decimal_float_text_fraction": (
        (D("0.5"), 0.25),
        ("1.5", F(1, 4)),
        (D("1.50"), "2.75"),
        (0.5, D("2.75")),
    ),
    "floats_that_no_decimal_holds": ((0.1, 0.2), (0.1, 0.7), (0.1 + 0.2, 0.7)),
    "very_many_digits": ((0, 0), (0, MANY), (MANY, MANY), (MANY, D("0." + "7" * 40))),
    "negative_and_zero": ((-4, -4), (-4, 0), (0, 0), (0, -4)),
    "negative_text": (("-1.25", "-3"), ("-1.25", "0"), ("0", "-0.0"), ("-0", "-3")),
    "long_whole_numbers": ((0, 0), (0, 10**30), (10**30, 10**30)),
    "sliver": ((0, 0), (0, 4), (F(1, 1000), 4)),
    "six_decimals": (
        (D("10.250001"), D("20.250001")),
        (D("10.250001"), D("20.259999")),
        (D("10.259999"), D("20.255000")),
        (D("10.254000"), D("20.253000")),
    ),
}
# Named for the plants: what each must still tell apart.
NOT_SIMPLE = (
    "fold",
    "fold_back",
    "double_corner",
    "double_corner_at_the_end",
    "corner_twice_not_in_a_row",
    "corner_on_an_edge",
    "touching_edges",
    "touching_in_one_point",
    "no_area",
    "two_corners",
    "one_corner",
    "empty",
)

WHOLE = st.integers(-6, 6)
HALVES = st.integers(-12, 12).map(lambda number: F(number, 2))
ODD = st.builds(F, st.integers(-40, 40), st.sampled_from((3, 7, 9, 16, 1000)))
SIX = st.integers(-5_000_000, 5_000_000).map(lambda number: D(number).scaleb(-6))
FLOATS = st.floats(-5, 5, allow_nan=False, allow_infinity=False)
TEXT = st.integers(-5_000, 5_000).map(lambda number: str(D(number).scaleb(-3)))
NUMBER = st.one_of(WHOLE, WHOLE, HALVES, ODD, SIX, FLOATS, TEXT)
CORNER = st.tuples(NUMBER, NUMBER)
SMALL = st.tuples(st.one_of(WHOLE, HALVES), st.one_of(WHOLE, HALVES))
RINGS = st.one_of(
    st.lists(SMALL, min_size=0, max_size=9),
    st.lists(CORNER, min_size=0, max_size=9),
)
POINTS = st.lists(st.one_of(SMALL, CORNER), min_size=1, max_size=12)


def outcome(call: Callable[..., object], *asked: object) -> tuple[str, object, str]:
    """The value, or the class and the closed reason of the refusal."""
    try:
        return ("value", call(*asked), "")
    except REFUSALS as error:
        return ("refusal", type(error).__name__, str(error))


def exact_ring(ring: Sequence[tuple[object, object]]) -> tuple[old.Point, ...]:
    return tuple(old.exact_point(lat, lon) for lat, lon in ring)


def beside(ring: Sequence[old.Point]) -> list[old.Point]:
    """Every corner, places on every edge, and one last digit beside each."""
    found: list[old.Point] = list(ring)
    closed = old._closed(tuple(ring))
    for start, end in itertools.pairwise(closed):
        for part in (F(1, 2), F(1, 3), F(7, 8)):
            found.append(old._lerp(start, end, part))
    hairs: list[old.Point] = []
    for lat, lon in found:
        hairs.extend(
            (
                (lat + HAIR, lon),
                (lat - HAIR, lon),
                (lat, lon + HAIR),
                (lat, lon - HAIR),
                (lat + F(1, 10**6), lon - F(1, 10**6)),
            )
        )
    for lat, lon in found[:6]:
        up = math.nextafter(float(lat), math.inf)
        down = math.nextafter(float(lon), -math.inf)
        hairs.extend(((F(up), F(float(lon))), (F(float(lat)), F(down))))
    lats = [lat for lat, _ in ring] or [F(0)]
    lons = [lon for _, lon in ring] or [F(0)]
    middle = ((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2)
    far = (max(lats) + 9, max(lons) + 9)
    return [*found, *hairs, middle, far, (min(lats) - HAIR, min(lons))]


def same_ring_answers(ring: Any) -> None:
    for name in ("ring_is_simple", "canonical_ring", "ring_sha256"):
        was = outcome(getattr(old, name), ring)
        assert outcome(getattr(new, name), ring) == was, (name, ring)
    was = outcome(old.representative_point, ring)
    assert outcome(new.representative_point, ring) == was, ring


def same_point_answers(rings: tuple[Any, ...], points: Sequence[Any]) -> None:
    """``point_in_ring``, ``PreparedPolygon.holds`` and ``on_boundary``, old and new."""
    was_made = outcome(old.PreparedPolygon, rings)
    now_made = outcome(new.PreparedPolygon, rings)
    assert now_made[0] == was_made[0], rings
    if was_made[0] == "refusal":
        assert now_made == was_made, rings
        return
    was_polygon: Any = was_made[1]
    now_polygon: Any = now_made[1]
    assert now_polygon.boxed is was_polygon.boxed, rings
    for point in points:
        for name in ("holds", "on_boundary"):
            was = outcome(getattr(was_polygon, name), point)
            now = outcome(getattr(now_polygon, name), point)
            assert now == was, (name, rings, point)
        for name in ("point_in_polygon", "point_on_polygon_boundary"):
            was = outcome(getattr(old, name), point, rings)
            now = outcome(getattr(new, name), point, rings)
            assert now == was, (name, rings, point)
        was = outcome(old.point_in_ring, point, rings[0])
        now = outcome(new.point_in_ring, point, rings[0])
        assert now == was, ("point_in_ring", rings, point)
        # The prepared form gives the answers of the plain measure of the base.
        plain = outcome(old.point_in_polygon, point, rings)
        assert outcome(now_polygon.holds, point) == plain, (rings, point)


# T1 ------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(NAMED_RINGS))
def test_t1_a_named_ring_keeps_its_simple_answer_and_its_canonical_form(
    name: str,
) -> None:
    ring = NAMED_RINGS[name]
    same_ring_answers(ring)
    same_ring_answers(list(reversed(ring)))
    simple = outcome(new.ring_is_simple, ring)
    assert simple == ("value", name not in NOT_SIMPLE, ""), name


@settings(deadline=None, max_examples=400)
@given(ring=RINGS)
def test_t1_a_drawn_ring_keeps_its_simple_answer_and_its_canonical_form(
    ring: list[tuple[object, object]],
) -> None:
    same_ring_answers(ring)
    same_ring_answers(tuple(ring))


# T2 ------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(NAMED_RINGS))
def test_t2_a_named_ring_holds_the_same_points_on_corners_edges_and_a_hair_beside(
    name: str,
) -> None:
    ring = exact_ring(NAMED_RINGS[name])
    hole = exact_ring(((1, 1), (1, 2), (2, 2), (2, 1)))
    points = beside(ring)
    same_point_answers((ring,), points)
    same_point_answers((ring, hole), [*points, *beside(hole)])
    same_point_answers((tuple(reversed(ring)),), points)


def test_t2_a_point_on_an_edge_is_inside_and_a_hair_beside_it_is_not() -> None:
    """The answers themselves, so that a plant in both forms would still be red."""
    square = exact_ring(NAMED_RINGS["square"])
    polygon = new.PreparedPolygon((square,))
    edge, corner = (F(0), F(2)), (F(4), F(4))
    assert polygon.holds(edge) and polygon.on_boundary(edge)
    assert polygon.holds(corner) and polygon.on_boundary(corner)
    assert not polygon.holds((F(0) - HAIR, F(2)))
    assert polygon.holds((F(0) + HAIR, F(2)))
    assert not polygon.on_boundary((F(0) + HAIR, F(2)))
    assert not polygon.holds((F(4) + HAIR, F(4)))
    sixths = new.PreparedPolygon((exact_ring(NAMED_RINGS["six_decimals"]),))
    on_edge = (D("10.250001"), D("20.255000"))
    assert sixths.holds(on_edge) and sixths.on_boundary(on_edge)
    assert not sixths.holds((D("10.2500009999999"), D("20.255000")))
    assert not sixths.on_boundary((D("10.2500010000001"), D("20.255000")))


@settings(deadline=None, max_examples=400)
@given(ring=RINGS, hole=st.lists(SMALL, min_size=0, max_size=5), points=POINTS)
def test_t2_a_drawn_ring_holds_the_same_drawn_points(
    ring: list[tuple[object, object]],
    hole: list[tuple[object, object]],
    points: list[tuple[object, object]],
) -> None:
    exact = exact_ring(ring)
    asked = [*points, *beside(exact)[:60]]
    same_point_answers((exact,), asked)
    same_point_answers((exact, exact_ring(hole)), asked)


@settings(deadline=None, max_examples=60)
@given(
    first=st.lists(SMALL, min_size=3, max_size=6),
    second=st.lists(SMALL, min_size=3, max_size=6),
    ring=st.lists(SMALL, min_size=1, max_size=6),
    points=POINTS,
)
def test_t2_a_drawn_land_holds_the_same_points_and_rings(
    first: list[tuple[object, object]],
    second: list[tuple[object, object]],
    ring: list[tuple[object, object]],
    points: list[tuple[object, object]],
) -> None:
    land = ((exact_ring(first),), (exact_ring(second),))
    was_land, now_land = old.PreparedLand(land), new.PreparedLand(land)
    for point in (*points, *exact_ring(first), *exact_ring(second)):
        exact = old.exact_point(*point)
        assert now_land.holds(exact) is was_land.holds(exact), (land, point)
        assert now_land.holds(exact) is old.point_in_land(exact, land), (land, point)
    asked = exact_ring(ring)
    was = outcome(was_land.holds_ring, asked)
    assert outcome(now_land.holds_ring, asked) == was, (land, ring)


# T3 ------------------------------------------------------------------------

_ORIGIN = h3.latlng_to_cell(10.25, 20.25, 9)


def _both_resolutions() -> tuple[tuple[int, int], ...]:
    """Cells of resolution 9 around an invented spot, some as their parent of 8."""
    chosen: dict[int, int] = {}
    for text in h3.grid_disk(_ORIGIN, 7):
        chosen[h3.str_to_int(text)] = 9
    coarse = sorted(h3.grid_disk(h3.cell_to_parent(_ORIGIN, 8), 3))[::2]
    for parent in coarse:
        for child in h3.cell_to_children(parent, 9):
            chosen.pop(h3.str_to_int(child), None)
        chosen[h3.str_to_int(parent)] = 8
    return tuple(sorted(chosen.items()))


FRAME = _both_resolutions()
COARSE = tuple(cell for cell, resolution in FRAME if resolution == 8)
CENTRES = tuple(grid.cell_centre(cell) for cell, _ in FRAME)
ON_CENTRES = (3, len(FRAME) // 5, len(FRAME) // 2, len(FRAME) - 4, len(FRAME) // 3)


def old_cells_in_polygon(polygon: Any, frame: grid.Frame) -> tuple[int, ...]:
    """``cells_in_polygon`` of the base, bound to the prepared form of the base."""
    prepared = old.PreparedPolygon(polygon)
    south = west = -math.inf
    north = east = math.inf
    if prepared.boxed:
        latitudes = [float(corner[0]) for corner in polygon[0]]
        longitudes = [float(corner[1]) for corner in polygon[0]]
        south = math.nextafter(min(latitudes), -math.inf)
        north = math.nextafter(max(latitudes), math.inf)
        west = math.nextafter(min(longitudes), -math.inf)
        east = math.nextafter(max(longitudes), math.inf)
    return old_selected(
        lambda centre: (
            south <= centre[0] <= north
            and west <= centre[1] <= east
            and prepared.holds((F(centre[0]), F(centre[1])))
        ),
        frame,
    )


def old_selected(
    holds: Callable[[tuple[float, float]], bool], frame: grid.Frame
) -> tuple[int, ...]:
    chosen: list[int] = []
    for cell, _resolution in frame:
        centre = grid.cell_centre(cell)
        if holds(centre):
            chosen.append(cell)
    return tuple(sorted(set(chosen)))


def _around(reach: float, corners: int, turn: float = 0.0) -> tuple[old.Point, ...]:
    return tuple(
        old.exact_point(
            D(
                str(
                    round(
                        10.25 + reach * math.sin(turn + 2 * math.pi * step / corners), 6
                    )
                )
            ),
            D(
                str(
                    round(
                        20.25 + reach * math.cos(turn + 2 * math.pi * step / corners), 6
                    )
                )
            ),
        )
        for step in range(corners)
    )


def _through_centres(numbers: Sequence[int]) -> tuple[old.Point, ...]:
    """A ring whose corners are centres of cells: each lies on the outline."""
    return tuple(new.exact_point(*CENTRES[number]) for number in numbers)


NAMED_POLYGONS: dict[str, tuple[tuple[old.Point, ...], ...]] = {
    "wide": (_around(0.05, 40),),
    "narrow": (_around(0.004, 7, 0.3),),
    "with_a_hole": (_around(0.03, 30), _around(0.01, 9)),
    "corners_on_centres": (_through_centres(ON_CENTRES),),
    "an_edge_of_no_length": ((*_around(0.02, 9), _around(0.02, 9)[-1]),),
    "beside_everything": (exact_ring(((50, 50), (50, 51), (51, 51))),),
}


@pytest.mark.parametrize("name", sorted(NAMED_POLYGONS))
def test_t3_a_named_polygon_selects_the_same_cells_of_both_resolutions(
    name: str,
) -> None:
    polygon = NAMED_POLYGONS[name]
    was = old_cells_in_polygon(polygon, FRAME)
    assert grid.cells_in_polygon(polygon, FRAME) == was, name
    assert grid.cells_in_polygon(polygon, tuple(reversed(FRAME))) == was, name


def test_t3_the_wide_polygon_selects_cells_of_the_coarser_resolution() -> None:
    chosen = grid.cells_in_polygon(NAMED_POLYGONS["wide"], FRAME)
    assert COARSE and set(COARSE) <= set(chosen)
    assert len(chosen) == len(FRAME)
    on_centres = grid.cells_in_polygon(NAMED_POLYGONS["corners_on_centres"], FRAME)
    assert {FRAME[number][0] for number in ON_CENTRES} <= set(on_centres)


@settings(deadline=None, max_examples=60)
@given(
    reach=st.integers(1, 60),
    corners=st.integers(3, 24),
    turn=st.integers(0, 12),
    centres=st.lists(st.integers(0, len(FRAME) - 1), min_size=0, max_size=4),
)
def test_t3_a_drawn_polygon_selects_the_same_cells_of_both_resolutions(
    reach: int, corners: int, turn: int, centres: list[int]
) -> None:
    ring = (*_around(reach / 1000, corners, turn / 2), *_through_centres(centres))
    was = outcome(old_cells_in_polygon, (ring,), FRAME)
    assert outcome(grid.cells_in_polygon, (ring,), FRAME) == was, ring


# T6 ------------------------------------------------------------------------

# Each carries the digits 4242 where a coordinate stands, and nothing else does.
REFUSED_NUMBERS: tuple[Any, ...] = (
    math.nan,
    math.inf,
    -math.inf,
    D("NaN"),
    D("sNaN"),
    D("Infinity"),
    "42.42x",
    "4242,5",
    "",
    True,
    None,
    b"42.42",
    [42.42],
    (42, 42),
    complex(42, 42),
    {"lat": 4242},
)
CLOSED_REASONS = {
    new.GEOMETRY_REFUSED,
    "A polygon requires three vertices",
    "A polygon requires nonzero area",
}


def _closed_refusal(result: tuple[str, object, str], asked: object) -> None:
    kind, name, message = result
    assert kind == "refusal", asked
    assert name in {"TypeError", "ValueError"}, asked
    assert message in CLOSED_REASONS, asked
    assert "42" not in message, asked


@pytest.mark.parametrize("number", REFUSED_NUMBERS, ids=repr)
def test_t6_a_refused_number_is_refused_as_before_and_names_no_coordinate(
    number: Any,
) -> None:
    square = NAMED_RINGS["square"]
    exact = exact_ring(square)
    was_polygon = old.PreparedPolygon((exact,))
    now_polygon = new.PreparedPolygon((exact,))
    for corner in ((number, 1), (1, number)):
        ring = (*square[:2], corner, *square[2:])
        for name in ("canonical_ring", "ring_is_simple", "ring_sha256"):
            was = outcome(getattr(old, name), ring)
            now = outcome(getattr(new, name), ring)
            assert now == was, (name, corner)
            _closed_refusal(now, (name, corner))
        was = outcome(old.exact_point, *corner)
        now = outcome(new.exact_point, *corner)
        assert now == was, corner
        _closed_refusal(now, corner)
        for name in ("holds", "on_boundary"):
            was = outcome(getattr(was_polygon, name), corner)
            now = outcome(getattr(now_polygon, name), corner)
            assert now == was, (name, corner)
            _closed_refusal(now, (name, corner))
        was = outcome(old.point_in_ring, corner, exact)
        now = outcome(new.point_in_ring, corner, exact)
        assert now == was, corner
        _closed_refusal(now, corner)


@pytest.mark.parametrize(
    "ring",
    [
        5,
        None,
        "ab",
        ((0, 0), (0, 4), 7),
        ((0, 0), (0, 4), (4,)),
        ((0, 0), (0, 4, 4), (4, 4)),
    ],
    ids=repr,
)
def test_t6_a_ring_of_another_form_is_refused_as_before(ring: Any) -> None:
    for name in ("canonical_ring", "ring_is_simple", "ring_sha256"):
        was = outcome(getattr(old, name), ring)
        now = outcome(getattr(new, name), ring)
        assert now == was, (name, ring)
    was = outcome(old.PreparedPolygon, (ring,))
    now = outcome(new.PreparedPolygon, (ring,))
    assert now[0] == was[0] and (now[0] == "value" or now == was), ring


def test_t6_the_two_refusals_of_the_canonical_ring_keep_class_and_reason() -> None:
    with pytest.raises(ValueError, match=r"\AA polygon requires three vertices\Z"):
        new.canonical_ring(NAMED_RINGS["two_corners"])
    with pytest.raises(ValueError, match=r"\AA polygon requires nonzero area\Z"):
        new.canonical_ring(NAMED_RINGS["no_area"])
    with pytest.raises(ValueError, match=r"\Ageometry text refused\Z"):
        new.PreparedPolygon((exact_ring(NAMED_RINGS["square"]),)).holds((math.nan, 1))
    with pytest.raises(TypeError, match=r"\Ageometry text refused\Z"):
        new.PreparedPolygon((exact_ring(NAMED_RINGS["square"]),)).holds((None, 1))


# T7 ------------------------------------------------------------------------

CORNERS = 1100


def _outline() -> tuple[old.Point, ...]:
    """An outline of 1,100 corners on a circle; no three lie on one level line."""
    return tuple(
        old.exact_point(
            D(str(round(0.05 * math.sin(turn), 9))),
            D(str(round(0.05 * math.cos(turn), 9))),
        )
        for turn in (2 * math.pi * step / CORNERS + 0.001 for step in range(CORNERS))
    )


def test_t7_a_point_meets_only_the_edges_at_its_latitude(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Work counted, not time: the edges that the exact decision is handed.

    A level line meets a convex outline in two places at most, and each place
    lies on two edges at most: four edges for a point, whatever the number of
    corners. A search that hands over every edge counts 1,100 for each point.
    """
    outline = _outline()
    assert len(set(outline)) == CORNERS
    handed = 0
    reached = new._PreparedRing._reached

    def counted(ring: Any, *asked: Any) -> Any:
        nonlocal handed
        edges = reached(ring, *asked)
        handed += len(edges)
        return edges

    monkeypatch.setattr(new._PreparedRing, "_reached", counted)
    polygon = new.PreparedPolygon((outline,))
    inside = [(lat / 2, lon / 2) for lat, lon in outline[::5]]
    asked = [*outline, *inside]
    for point in outline:
        assert polygon.holds(point) and polygon.on_boundary(point)
    for point in inside:
        assert polygon.holds(point) and not polygon.on_boundary(point)
    calls = 2 * len(asked)
    assert calls <= handed <= 4 * calls, (handed, calls)
    assert handed < CORNERS * len(asked) // 100
