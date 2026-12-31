"""Exact polygons and circles. No database access and no third-party import.

The canonical ring keeps the area spike's rule: drop a repeated closing vertex,
require three vertices and a nonzero area, reverse a clockwise ring, and close
it. A ring is then rotated so its lexicographically smallest vertex is first.
The spike does not rotate; the rotation is what makes a different start vertex
the same form.

A point on an edge or a vertex is inside the shape. A point on an edge that two
municipalities share is inside the land area. An inner ring is a hole and is not
land: a point strictly inside it is outside that polygon.

A circle is the closed disk of one great-circle function. A point whose distance
equals the cut-off is inside. The comparison is ``<=`` and it is the only one.

A ring is simple when no two non-adjacent edges share a point and adjacent
edges share only their common vertex. ``ring_is_simple`` decides that on these
exact rationals. ``canonical_ring`` does not, so the hash of a valid ring stays.

``PreparedPolygon`` is one outline sorted once and asked for many points. It
gives the answers of ``point_in_polygon``, which stays the measure. So does
``PreparedLand`` for ``point_in_land`` and ``polygon_inside_land``.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import struct
from bisect import bisect_left
from collections.abc import Callable, Iterator, Sequence
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction
from functools import cached_property, lru_cache
from threading import Lock

type Point = tuple[Fraction, Fraction]
type Ring = tuple[Point, ...]
type Polygon = tuple[Ring, ...]
type _Edge = tuple[Point, Point]
type _Box = tuple[Fraction, Fraction, Fraction, Fraction]
# Start latitude, start longitude, end latitude, end longitude: whole numbers,
# each the corner times the common denominator of its ring.
type _WholeEdge = tuple[int, int, int, int]

GEOMETRY_REFUSED = "geometry text refused"
SIX_PLACES = Decimal("0.000001")
# IUGG mean radius. The circle test uses this constant inside one function.
EARTH_RADIUS_M = 6371008.8

_LAT = 0
_LON = 1

_OUTSIDE = 0
_INSIDE = 1
_ON_EDGE = 2


class GeometryTextError(ValueError):
    """The geometry text was refused. The message carries no coordinate."""


def exact_point(latitude: object, longitude: object) -> Point:
    """Convert a coordinate pair exactly once. A float becomes its rational."""
    return (_exact(latitude), _exact(longitude))


def reduce_six(value: object) -> Decimal:
    """Reduce to six decimal places, half even.

    A float is converted with ``Decimal.from_float`` (the exact decimal of the
    binary value) and only then quantised. Half even is the project's six-place
    rule for an exact decimal. A tie at the seventh place keeps the even digit.
    """
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(GEOMETRY_REFUSED)
        number = Decimal.from_float(value)
    elif type(value) is Decimal:
        number = value
    elif type(value) is int and not isinstance(value, bool):
        number = Decimal(value)
    elif type(value) is Fraction:
        number = Decimal(value.numerator) / Decimal(value.denominator)
    else:
        raise TypeError(GEOMETRY_REFUSED)
    if not number.is_finite():
        raise ValueError(GEOMETRY_REFUSED)
    return number.quantize(SIX_PLACES, rounding=ROUND_HALF_EVEN)


def canonical_ring(points: Sequence[tuple[object, object]]) -> Ring:
    """Return the canonical ring. See the module note for the spike rule."""
    ring = [exact_point(lat, lon) for lat, lon in points]
    while len(ring) > 1 and ring[-1] == ring[0]:
        ring.pop()
    if len(ring) < 3:
        raise ValueError("A polygon requires three vertices")
    area = _shoelace(ring)
    if area == 0:
        raise ValueError("A polygon requires nonzero area")
    if area < 0:
        ring = ring[:1] + list(reversed(ring[1:]))
    start = min(range(len(ring)), key=lambda index: ring[index])
    rotated = ring[start:] + ring[:start]
    return (*rotated, rotated[0])


def ring_is_simple(points: Sequence[tuple[object, object]]) -> bool:
    """True when the ring is a simple polygon on exact rational coordinates.

    No two non-adjacent edges share any point. Two adjacent edges share only
    their common vertex: a fold-back, a repeated non-consecutive vertex, or a
    vertex on a non-adjacent edge is not simple. Orientation and on-segment
    tests use the exact rationals. There is no float, tolerance or sample.
    ``canonical_ring`` does not call this, so a caller chooses the refusal and
    ``ring_sha256`` of an already valid ring does not change. Only edges whose
    boxes share a point are compared, since no other two edges can meet.
    """
    if len(points) == 0:
        return False
    vertices = [exact_point(point[0], point[1]) for point in points]
    if vertices[0] == vertices[-1]:
        vertices = vertices[:-1]
    count = len(vertices)
    if count < 3:
        return False
    for index in range(count):
        if _adjacent_overlap(
            vertices[index],
            vertices[(index + 1) % count],
            vertices[(index + 2) % count],
        ):
            return False
    edges = list(itertools.pairwise((*vertices, vertices[0])))
    return not any(
        _edges_share_point(*edges[left], *edges[right])
        for left, right in _box_pairs(edges)
        if not _cycle_adjacent(left, right, count)
    )


def ring_sha256(points: Sequence[tuple[object, object]]) -> str:
    """SHA-256 of the canonical ring text. One changed coordinate changes it."""
    ring = canonical_ring(points)
    body = ";".join(
        f"{lat.numerator}/{lat.denominator},{lon.numerator}/{lon.denominator}"
        for lat, lon in ring
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def representative_point(points: Sequence[tuple[object, object]]) -> Point:
    """A vertex of the canonical ring. It lies on the shape, so it is inside."""
    ring = canonical_ring(points)
    return ring[0]


def point_in_ring(point: Point, ring: Sequence[Point]) -> bool:
    """Even-odd test. A point on an edge or a vertex is inside."""
    closed = _closed(_as_ring(ring))
    point = _as_point(point)
    if _on_boundary(point, closed):
        return True
    return _ray_inside(point, closed)


def point_in_polygon(point: Point, rings: Polygon) -> bool:
    """Inside the outer ring and not strictly inside a hole."""
    rings = tuple(_as_ring(ring) for ring in rings)
    point = _as_point(point)
    if not point_in_ring(point, rings[0]):
        return False
    return all(not _strictly_inside(point, hole) for hole in rings[1:])


class PreparedPolygon:
    """The answers of ``point_in_polygon`` for many points and one polygon.

    A ring is a polygon of one ring, and then the answers are those of
    ``point_in_ring``. Every comparison is exact.
    """

    def __init__(self, rings: Polygon) -> None:
        self._rings = tuple(_PreparedRing(ring) for ring in rings)

    @staticmethod
    def kept(rings: tuple[tuple[tuple[float, float], ...], ...]) -> PreparedPolygon:
        """The form of an outline of the release, made once for the process.

        The corners are floats that the caller checked. Callers that ask at the
        same moment wait for one making. No point is kept.
        """
        with _MAKING:
            return _kept_polygon(rings)

    @property
    def boxed(self) -> bool:
        """Whether every held point lies in the box of the outer ring.

        A caller of many points may then leave out the points outside that box
        before it makes them exact. A ring with an edge of no length has no box:
        ``point_in_ring`` finds every point on such an edge.
        """
        return not self._rings[0].plain

    def holds(self, point: Point) -> bool:
        """Inside the outer ring and not strictly inside a hole."""
        point = _as_point(point)
        if not self._rings[0].holds(point):
            return False
        return not any(hole.strictly_holds(point) for hole in self._rings[1:])

    def on_boundary(self, point: Point) -> bool:
        """The answer of ``point_on_polygon_boundary``: an edge of any ring."""
        point = _as_point(point)
        return any(ring.on_edge(point) for ring in self._rings)


_MAKING = Lock()


@lru_cache(maxsize=512)
def _kept_polygon(
    rings: tuple[tuple[tuple[float, float], ...], ...],
) -> PreparedPolygon:
    """One release holds some three hundred long outlines, and they never change."""
    return PreparedPolygon(
        tuple(tuple(exact_point(lat, lon) for lat, lon in ring) for ring in rings)
    )


class _PreparedRing:
    """A closed ring whose edges are sorted by the latitudes that they reach.

    Place ``2 * i`` is corner latitude ``i`` and place ``2 * i + 1`` the band from
    it to the next one. An edge covers one run of places. The run is split over
    the halvings of all places, so an edge is kept at most twice for each halving,
    and one place meets exactly the edges that cover it. An edge that does not
    reach the latitude of a point can neither hold it nor cross its ray.

    The search and the decision compare whole numbers: the corners times one
    common denominator, and the point times it and its own denominators. Each
    product is exact, so each sign is the sign of the fractions.
    """

    def __init__(self, ring: Sequence[Point]) -> None:
        self._closed = _closed(_as_ring(ring))
        self._scale = math.lcm(*(part.denominator for part in _parts(self._closed)))
        longitudes = [self._whole(corner[_LON])[0] for corner in self._closed]
        self._west = min(longitudes, default=0)
        self._east = max(longitudes, default=0)
        latitudes = [self._whole(corner[_LAT])[0] for corner in self._closed]
        corners = itertools.pairwise(zip(latitudes, longitudes, strict=True))
        edges = [(*start, *end) for start, end in corners]
        # The plain form finds every point on an edge of no length.
        self.plain = any(edge[:2] == edge[2:] for edge in edges)
        self._latitudes = sorted(set(latitudes))
        self._places = 2 * len(self._latitudes)
        self._covering: dict[int, list[_WholeEdge]] = {}
        rank = {latitude: index for index, latitude in enumerate(self._latitudes)}
        ranks = itertools.pairwise(rank[latitude] for latitude in latitudes)
        for edge, reached in zip(edges, ranks, strict=True):
            self._cover(edge, 2 * min(reached), 2 * max(reached) + 1)

    def _cover(self, edge: _WholeEdge, first: int, end: int) -> None:
        """Keep the edge at the largest halves that make up its run of places."""
        low, high = first + self._places, end + self._places
        while low < high:
            if low % 2:
                self._covering.setdefault(low, []).append(edge)
                low += 1
            if high % 2:
                high -= 1
                self._covering.setdefault(high, []).append(edge)
            low, high = low // 2, high // 2

    def _covered(self, place: int) -> Sequence[_WholeEdge]:
        """Every edge that covers the place, each once."""
        found: list[_WholeEdge] = []
        half = place + self._places
        while half:
            found.extend(self._covering.get(half, ()))
            half //= 2
        return found

    def holds(self, point: Point) -> bool:
        """The answer of ``point_in_ring``."""
        if self.plain:
            return point_in_ring(point, self._closed)
        return self._side(point) != _OUTSIDE

    def strictly_holds(self, point: Point) -> bool:
        """The answer of ``_strictly_inside``."""
        if self.plain:
            return _strictly_inside(point, self._closed)
        return self._side(point) == _INSIDE

    def on_edge(self, point: Point) -> bool:
        """The answer of ``_on_boundary``."""
        if self.plain:
            return _on_boundary(point, self._closed)
        return self._side(point) == _ON_EDGE

    def _whole(self, part: Fraction) -> tuple[int, int]:
        """The scaled number rounded down, and what is left: zero when exact."""
        return divmod(part.numerator * self._scale, part.denominator)

    def _side(self, point: Point) -> int:
        """On an edge, inside by the ray towards the east, or outside.

        The answers of ``_on_segment`` and ``_ray_inside`` for each edge at the
        latitude of the point. A whole corner lies beyond the point exactly when
        it lies beyond the point rounded down, or up from the other side. An
        edge wholly west of the point neither holds it nor meets its ray; one
        wholly east meets the ray when it reaches over the latitude. Only an
        edge over the longitude of the point needs the product, and its sign is
        both the side of the point and the side of the crossing.
        """
        rise, run = point[_LAT].denominator, point[_LON].denominator
        north = point[_LAT].numerator * self._scale
        east = point[_LON].numerator * self._scale
        below, left = divmod(north, rise)
        west, east_left = divmod(east, run)
        above, beyond = below + (left > 0), west + (east_left > 0)
        inside = False
        for start_lat, start_lon, end_lat, end_lon in self._reached(
            below, left, west, east_left
        ):
            if start_lon < beyond and end_lon < beyond:
                continue
            crosses = (start_lat > below) != (end_lat > below)
            if start_lon > west and end_lon > west:
                inside ^= crosses
                continue
            cross = (end_lon - start_lon) * (north - start_lat * rise) * run - (
                end_lat - start_lat
            ) * (east - start_lon * run) * rise
            if cross == 0 and (
                (start_lat <= below and end_lat >= above)
                or (end_lat <= below and start_lat >= above)
            ):
                return _ON_EDGE
            if crosses and (cross > 0) == (end_lat > start_lat):
                inside = not inside
        return _INSIDE if inside else _OUTSIDE

    def _reached(
        self, below: int, left: int, west: int, east_left: int
    ) -> Sequence[_WholeEdge]:
        """The edges at the latitude of the point; none outside the ring's box.

        The point is given as its scaled latitude and longitude rounded down,
        each with what is left. A whole corner is at or above the number exactly
        when it is at or above the number rounded up, so nothing is lost by the
        whole numbers.
        """
        index = bisect_left(self._latitudes, below + (left > 0))
        if index == len(self._latitudes):
            return ()
        if west < self._west or west + (east_left > 0) > self._east:
            return ()
        if left == 0 and self._latitudes[index] == below:
            return self._covered(2 * index)
        return self._covered(2 * index - 1) if index > 0 else ()


class PreparedLand:
    """The answers of ``point_in_land`` and ``polygon_inside_land`` for one land.

    The land is sorted once, and a ring meets only the land edges near it.
    """

    def __init__(self, municipalities: Sequence[Polygon]) -> None:
        self._land = tuple(municipalities)
        self._polygons = tuple(PreparedPolygon(polygon) for polygon in self._land)

    def holds(self, point: Point) -> bool:
        """The answer of ``point_in_land``."""
        return any(polygon.holds(point) for polygon in self._polygons)

    def holds_ring(self, ring: Sequence[Point]) -> bool:
        """The answer of ``polygon_inside_land``, by the same three tests."""
        closed = _closed(_as_ring(ring))
        if not all(self.holds(corner) for corner in closed[:-1]):
            return False
        if not closed:
            return True
        # An edge that meets no side can neither cross one nor end on one.
        hull = _box(*closed)
        near = [item for item in self._boxed_edges if _boxes_meet(item[0], hull)]
        for start, end in itertools.pairwise(closed):
            around = _box(start, end)
            edges = [edge for box, edge in near if _boxes_meet(box, around)]
            if not _pieces_inside(start, end, edges, self.holds):
                return False
        # A border whose middle lies outside the ring leaves no gap inside it.
        prepared = PreparedPolygon((closed,))
        return not any(
            prepared.holds(middle) and _complement_inside(*edge, closed)
            for middle, edge in self._borders
        )

    @cached_property
    def _boxed_edges(self) -> tuple[tuple[_Box, _Edge], ...]:
        return tuple((_box(*edge), edge) for edge in _edges(self._land))

    @cached_property
    def _borders(self) -> tuple[tuple[Point, _Edge], ...]:
        """Each border of the union with its middle."""
        half = Fraction(1, 2)
        return tuple((_lerp(*edge, half), edge) for edge in _boundary(self._land))


def point_on_polygon_boundary(point: Point, rings: Polygon) -> bool:
    """True on an edge or a corner of any ring. Exact; no tolerance.

    A hole ring is a ring of the polygon. The test reuses ``_on_boundary``.
    """
    point = _as_point(point)
    for ring in rings:
        if _on_boundary(point, _closed(_as_ring(ring))):
            return True
    return False


def point_in_land(point: Point, municipalities: Sequence[Polygon]) -> bool:
    """Inside the union of the municipality polygons. Shared edges count."""
    return any(point_in_polygon(point, polygon) for polygon in municipalities)


def polygon_inside_land(ring: Sequence[Point], land: Sequence[Polygon]) -> bool:
    """True only when no part of the ring lies outside the union.

    Vertices, every piece of every edge, and the interior are tested. A ring
    that surrounds a gap or a hole of the union is not inside. The test is
    exact: no edge may cross a land boundary, no hole of the land may lie
    inside the ring, and the interior must lie on land. A point on the
    boundary of the union is inside.
    """
    closed = _closed(_as_ring(ring))
    unique = closed[:-1]
    for vertex in unique:
        if not point_in_land(vertex, land):
            return False
    for start, end in itertools.pairwise(closed):
        if not _segment_inside(start, end, land):
            return False
    for edge in _boundary(land):
        if _complement_inside(edge[0], edge[1], closed):
            return False
    return True


def great_circle_m(start: tuple[float, float], end: tuple[float, float]) -> float:
    """Great-circle distance in metres. Both arguments are latitude, longitude."""
    lat1, lon1 = math.radians(start[0]), math.radians(start[1])
    lat2, lon2 = math.radians(end[0]), math.radians(end[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    haversine = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    bounded = min(1.0, haversine)
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(bounded))


def within_radius(
    centre: tuple[float, float], point: tuple[float, float], radius_m: float
) -> bool:
    """Closed disk. A point at a distance equal to the cut-off is inside."""
    return great_circle_m(centre, point) <= radius_m


def decode_geometry(text: str) -> tuple[Polygon, ...]:
    """Decode upper-case little-endian ISO WKB hex with no spatial reference.

    A polygon (type 3) and a multipolygon (type 6) are admitted. Coordinates are
    IEEE-754 doubles converted once to rationals. X is longitude and y is
    latitude. The first ring is the outer ring; later rings are holes.
    """
    if (
        len(text) < 2
        or len(text) % 2 != 0
        or any(character in "abcdef" for character in text)
        or any(character not in "0123456789ABCDEF" for character in text)
    ):
        raise GeometryTextError(GEOMETRY_REFUSED)
    try:
        blob = bytes.fromhex(text)
    except ValueError:
        raise GeometryTextError(GEOMETRY_REFUSED) from None
    polygons, offset = _parse_value(blob, 0, allow_multi=True)
    if offset != len(blob):
        raise GeometryTextError(GEOMETRY_REFUSED)
    return polygons


def _exact(value: object) -> Fraction:
    if type(value) is Fraction:
        return value
    if type(value) is Decimal:
        if not value.is_finite():
            raise ValueError(GEOMETRY_REFUSED)
        return Fraction(value)
    if type(value) is str:
        try:
            number = Decimal(value)
        except ArithmeticError:
            raise ValueError(GEOMETRY_REFUSED) from None
        if not number.is_finite():
            raise ValueError(GEOMETRY_REFUSED)
        return Fraction(number)
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(GEOMETRY_REFUSED)
        return Fraction(value)
    if type(value) is int and not isinstance(value, bool):
        return Fraction(value)
    raise TypeError(GEOMETRY_REFUSED)


def _shoelace(ring: Sequence[Point]) -> Fraction:
    total = Fraction(0)
    wrapped = (*ring[1:], ring[0])
    for start, end in zip(ring, wrapped, strict=False):
        total += start[_LON] * end[_LAT] - end[_LON] * start[_LAT]
    return total


def _as_point(point: Point) -> Point:
    if type(point[0]) is Fraction and type(point[1]) is Fraction:
        return point
    return exact_point(point[0], point[1])


def _as_ring(ring: Sequence[Point]) -> Ring:
    return tuple(_as_point(point) for point in ring)


def _closed(ring: Sequence[Point]) -> Ring:
    if len(ring) == 0:
        return ()
    if ring[0] == ring[-1]:
        return tuple(ring)
    return (*ring, ring[0])


def once_in_a_row[Corner](corners: Sequence[Corner]) -> tuple[Corner, ...]:
    """Keep one of each corner that stands twice or more in a row."""
    kept: list[Corner] = []
    for corner in corners:
        if not kept or kept[-1] != corner:
            kept.append(corner)
    return tuple(kept)


def different_corner_count[Corner](ring: Sequence[Corner]) -> int:
    """How many corners the ring has, a closing repeat counted once."""
    body = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
    return len(set(body))


def _parts(points: Sequence[Point]) -> Iterator[Fraction]:
    for point in points:
        yield point[_LAT]
        yield point[_LON]


def _box(*points: Point) -> _Box:
    """The closed box of the points: south, north, west, east."""
    latitudes = [point[_LAT] for point in points]
    longitudes = [point[_LON] for point in points]
    return min(latitudes), max(latitudes), min(longitudes), max(longitudes)


def _boxes_meet(one: _Box, other: _Box) -> bool:
    """True when two closed boxes share a point; touching is sharing."""
    return (
        one[0] <= other[1]
        and other[0] <= one[1]
        and one[2] <= other[3]
        and other[2] <= one[3]
    )


def _box_pairs(edges: Sequence[_Edge]) -> Iterator[tuple[int, int]]:
    """Each pair of edges, lower number first, whose closed boxes share a point.

    The boxes are sorted by their least latitude, so the search from one box ends
    at the first box that starts above it.
    """
    boxes = [(_box(*edge), number) for number, edge in enumerate(edges)]
    boxes.sort(key=lambda item: item[0][0])
    for index, (box, number) in enumerate(boxes):
        for place in range(index + 1, len(boxes)):
            other_box, other = boxes[place]
            if other_box[0] > box[1]:
                break
            if _boxes_meet(box, other_box):
                yield (number, other) if number < other else (other, number)


def _cycle_adjacent(left: int, right: int, count: int) -> bool:
    return right == left + 1 or (left == 0 and right == count - 1)


def _adjacent_overlap(start: Point, end: Point, far: Point) -> bool:
    """True when adjacent edges share more than their common vertex."""
    if start == end or end == far:
        return True
    if _on_segment(far, start, end):
        return True
    return _on_segment(start, end, far)


def _orient(start: Point, end: Point, point: Point) -> Fraction:
    return _cross(
        end[_LON] - start[_LON],
        end[_LAT] - start[_LAT],
        point[_LON] - start[_LON],
        point[_LAT] - start[_LAT],
    )


def _edges_share_point(left: Point, right: Point, near: Point, far: Point) -> bool:
    """True when two segments share any point, including an endpoint."""
    if (
        _on_segment(near, left, right)
        or _on_segment(far, left, right)
        or _on_segment(left, near, far)
        or _on_segment(right, near, far)
    ):
        return True
    side_left = _orient(left, right, near)
    side_right = _orient(left, right, far)
    side_near = _orient(near, far, left)
    side_far = _orient(near, far, right)
    if side_left == 0 or side_right == 0 or side_near == 0 or side_far == 0:
        return False
    if (side_left > 0) == (side_right > 0):
        return False
    return (side_near > 0) != (side_far > 0)


def _on_segment(point: Point, start: Point, end: Point) -> bool:
    cross = (end[_LON] - start[_LON]) * (point[_LAT] - start[_LAT]) - (
        end[_LAT] - start[_LAT]
    ) * (point[_LON] - start[_LON])
    if cross != 0:
        return False
    dot = (point[_LON] - start[_LON]) * (end[_LON] - start[_LON]) + (
        point[_LAT] - start[_LAT]
    ) * (end[_LAT] - start[_LAT])
    if dot < 0:
        return False
    length = (end[_LON] - start[_LON]) ** 2 + (end[_LAT] - start[_LAT]) ** 2
    return dot <= length


def _on_boundary(point: Point, closed: Sequence[Point]) -> bool:
    return any(
        _on_segment(point, start, end) for start, end in itertools.pairwise(closed)
    )


def _ray_inside(point: Point, closed: Sequence[Point]) -> bool:
    inside = False
    latitude = point[_LAT]
    longitude = point[_LON]
    for start, end in itertools.pairwise(closed):
        if (start[_LAT] > latitude) == (end[_LAT] > latitude):
            continue
        numerator = (start[_LON] - longitude) * (end[_LAT] - start[_LAT]) + (
            latitude - start[_LAT]
        ) * (end[_LON] - start[_LON])
        denominator = end[_LAT] - start[_LAT]
        if numerator == 0 or (numerator > 0) == (denominator > 0):
            inside = not inside
    return inside


def _strictly_inside(point: Point, ring: Sequence[Point]) -> bool:
    closed = _closed(ring)
    if _on_boundary(point, closed):
        return False
    return _ray_inside(point, closed)


def _cross(
    left_x: Fraction, left_y: Fraction, right_x: Fraction, right_y: Fraction
) -> Fraction:
    return left_x * right_y - left_y * right_x


def _segment_t(start: Point, end: Point, other: Point, far: Point) -> Fraction | None:
    dx = end[_LON] - start[_LON]
    dy = end[_LAT] - start[_LAT]
    sx = far[_LON] - other[_LON]
    sy = far[_LAT] - other[_LAT]
    denom = _cross(dx, dy, sx, sy)
    if denom == 0:
        return None
    qx = other[_LON] - start[_LON]
    qy = other[_LAT] - start[_LAT]
    tee = _cross(qx, qy, sx, sy) / denom
    you = _cross(qx, qy, dx, dy) / denom
    if tee < 0 or tee > 1 or you < 0 or you > 1:
        return None
    return tee


def _vertex_t(start: Point, end: Point, vertex: Point) -> Fraction | None:
    if not _on_segment(vertex, start, end):
        return None
    dx = end[_LON] - start[_LON]
    dy = end[_LAT] - start[_LAT]
    if dx == 0 and dy == 0:
        return None
    if abs(dx) >= abs(dy):
        return (vertex[_LON] - start[_LON]) / dx
    return (vertex[_LAT] - start[_LAT]) / dy


def _lerp(start: Point, end: Point, tee: Fraction) -> Point:
    return (
        start[_LAT] + tee * (end[_LAT] - start[_LAT]),
        start[_LON] + tee * (end[_LON] - start[_LON]),
    )


def _edges(land: Sequence[Polygon]) -> tuple[tuple[Point, Point], ...]:
    found: list[tuple[Point, Point]] = []
    for polygon in land:
        for ring in polygon:
            closed = _closed(ring)
            found.extend(itertools.pairwise(closed))
    return tuple(found)


def _segment_inside(start: Point, end: Point, land: Sequence[Polygon]) -> bool:
    return _pieces_inside(
        start, end, _edges(land), lambda point: point_in_land(point, land)
    )


def _pieces_inside(
    start: Point,
    end: Point,
    edges: Sequence[_Edge],
    on_land: Callable[[Point], bool],
) -> bool:
    """Cut the segment where an edge meets it and ask for each piece's middle."""
    if start == end:
        return on_land(start)
    marks = [Fraction(0), Fraction(1)]
    for edge_start, edge_end in edges:
        tee = _segment_t(start, end, edge_start, edge_end)
        if tee is not None:
            marks.append(tee)
        for vertex in (edge_start, edge_end):
            projected = _vertex_t(start, end, vertex)
            if projected is not None:
                marks.append(projected)
    ordered = sorted(set(marks))
    for left, right in itertools.pairwise(ordered):
        if left == right:
            continue
        if not on_land(_lerp(start, end, (left + right) / 2)):
            return False
    return True


def _signed_area(ring: Sequence[Point]) -> Fraction:
    return _shoelace(list(_closed(ring)[:-1]))


def _reversed_closed(ring: Sequence[Point]) -> Ring:
    body = list(_closed(ring)[:-1])
    flipped = [body[0], *reversed(body[1:])]
    return (*flipped, flipped[0])


def _as_ccw(ring: Sequence[Point]) -> Ring:
    closed = _closed(ring)
    if _signed_area(closed) < 0:
        return _reversed_closed(closed)
    return closed


def _as_cw(ring: Sequence[Point]) -> Ring:
    closed = _as_ccw(ring)
    return _reversed_closed(closed)


def _boundary(land: Sequence[Polygon]) -> tuple[tuple[Point, Point], ...]:
    counts: dict[tuple[Point, Point], int] = {}
    for polygon in land:
        oriented = (_as_ccw(polygon[0]), *(_as_cw(hole) for hole in polygon[1:]))
        for ring in oriented:
            for start, end in itertools.pairwise(ring):
                if start == end:
                    continue
                counts[(start, end)] = counts.get((start, end), 0) + 1
    kept: list[tuple[Point, Point]] = []
    for edge, count in counts.items():
        if count > counts.get((edge[1], edge[0]), 0):
            kept.append(edge)
    return tuple(kept)


def _complement_inside(start: Point, end: Point, closed: Sequence[Point]) -> bool:
    """True when the non-land side of a union boundary lies inside the ring.

    The midpoint is the exact halfway point. There is no search and no step
    limit. A shared boundary whose interior stays on the land side is not a
    contained gap.
    """
    mid = _lerp(start, end, Fraction(1, 2))
    if _on_boundary(mid, closed):
        return _interior_faces_complement(start, end, closed)
    return point_in_ring(mid, closed)


def _interior_faces_complement(
    start: Point, end: Point, closed: Sequence[Point]
) -> bool:
    land_lat = end[_LAT] - start[_LAT]
    land_lon = end[_LON] - start[_LON]
    ccw = _signed_area(closed) > 0
    mid = _lerp(start, end, Fraction(1, 2))
    for left, right in itertools.pairwise(closed):
        if not _on_segment(mid, left, right):
            continue
        edge_lat = right[_LAT] - left[_LAT]
        edge_lon = right[_LON] - left[_LON]
        if _cross(land_lon, land_lat, edge_lon, edge_lat) != 0:
            continue
        dot = land_lat * edge_lat + land_lon * edge_lon
        if dot == 0:
            continue
        interior_on_land = (dot > 0) == ccw
        return not interior_on_land
    return False


def _parse_value(
    blob: bytes, offset: int, *, allow_multi: bool
) -> tuple[tuple[Polygon, ...], int]:
    if offset >= len(blob) or blob[offset] != 1:
        raise GeometryTextError(GEOMETRY_REFUSED)
    if offset + 5 > len(blob):
        raise GeometryTextError(GEOMETRY_REFUSED)
    type_code = struct.unpack_from("<I", blob, offset + 1)[0]
    cursor = offset + 5
    if type_code == 3:
        polygon, cursor = _parse_polygon_body(blob, cursor)
        return (polygon,), cursor
    if type_code == 6 and allow_multi:
        return _parse_multi(blob, cursor)
    raise GeometryTextError(GEOMETRY_REFUSED)


def _parse_multi(blob: bytes, offset: int) -> tuple[tuple[Polygon, ...], int]:
    count, cursor = _u32(blob, offset)
    polygons: list[Polygon] = []
    for _ in range(count):
        parsed, cursor = _parse_value(blob, cursor, allow_multi=False)
        polygons.extend(parsed)
    return tuple(polygons), cursor


def _parse_polygon_body(blob: bytes, offset: int) -> tuple[Polygon, int]:
    count, cursor = _u32(blob, offset)
    if count < 1:
        raise GeometryTextError(GEOMETRY_REFUSED)
    rings: list[Ring] = []
    for _ in range(count):
        ring, cursor = _parse_ring(blob, cursor)
        rings.append(ring)
    return tuple(rings), cursor


def _parse_ring(blob: bytes, offset: int) -> tuple[Ring, int]:
    count, cursor = _u32(blob, offset)
    if count < 4:
        raise GeometryTextError(GEOMETRY_REFUSED)
    points: list[Point] = []
    for _ in range(count):
        point, cursor = _parse_point(blob, cursor)
        points.append(point)
    if points[0] != points[-1]:
        raise GeometryTextError(GEOMETRY_REFUSED)
    cleaned = once_in_a_row(points)
    if (
        len(cleaned) < 4
        or cleaned[0] != cleaned[-1]
        or different_corner_count(cleaned) < 3
    ):
        raise GeometryTextError(GEOMETRY_REFUSED)
    return cleaned, cursor


def _parse_point(blob: bytes, offset: int) -> tuple[Point, int]:
    if offset + 16 > len(blob):
        raise GeometryTextError(GEOMETRY_REFUSED)
    longitude = struct.unpack_from("<d", blob, offset)[0]
    latitude = struct.unpack_from("<d", blob, offset + 8)[0]
    if not math.isfinite(longitude) or not math.isfinite(latitude):
        raise GeometryTextError(GEOMETRY_REFUSED)
    return (Fraction(latitude), Fraction(longitude)), offset + 16


def _u32(blob: bytes, offset: int) -> tuple[int, int]:
    if offset + 4 > len(blob):
        raise GeometryTextError(GEOMETRY_REFUSED)
    return struct.unpack_from("<I", blob, offset)[0], offset + 4
