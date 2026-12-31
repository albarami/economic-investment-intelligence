"""MTH-127 invented point reads: distances, coverage, ties, refusals."""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_core import shapes
from eii_core.calc import point_reads
from eii_core.calc.point_reads import (
    PointFeature,
    PointRead,
    SourceRef,
    ZoneFeature,
    ZoneMultiple,
    centres_within_reach,
    electricity_multiple_of_zone,
    nearest_health_centre,
    nearest_planned_rail_station,
    zone_of_point,
)
from eii_core.shapes import EARTH_RADIUS_M

ORIGIN = (0.0, 0.0)
# Latitudes whose spherical distances from ORIGIN sit on a half metre.
LAT_72_5 = 0.00065200726370029
LAT_73_5 = 0.0006610004673375353
LAT_100_5 = 0.0009038169655431606
LAT_101_5 = 0.0009128101691804061


def _src(period: str | None = None) -> SourceRef:
    return SourceRef("gis_invented", "2026-01-15", period)


def _pt(
    key: str,
    lat: object,
    lon: object,
    *,
    kind: str | None = "centre",
    period: str | None = None,
    source: SourceRef | None = None,
) -> PointFeature:
    return PointFeature(
        key, None, None, lat, lon, source if source is not None else _src(period), kind
    )


def _zone(key: str, rings: object, *, period: str | None = "2024") -> ZoneFeature:
    return ZoneFeature(key, None, None, rings, _src(period))


def _chord_arc_m(start: tuple[float, float], end: tuple[float, float]) -> float:
    """Independent spherical distance: cartesian chord, then the arc."""
    lat1, lon1 = math.radians(start[0]), math.radians(start[1])
    lat2, lon2 = math.radians(end[0]), math.radians(end[1])
    x1 = math.cos(lat1) * math.cos(lon1)
    y1 = math.cos(lat1) * math.sin(lon1)
    z1 = math.sin(lat1)
    x2 = math.cos(lat2) * math.cos(lon2)
    y2 = math.cos(lat2) * math.sin(lon2)
    z2 = math.sin(lat2)
    chord = math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2 + (z1 - z2) ** 2)
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, chord / 2.0))


def _shown(distance_m: float) -> int:
    return int(
        Decimal.from_float(distance_m).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)
    )


def _assert_meta(result: PointRead, *, unit: str | None, period: str | None) -> None:
    assert result.method_id == "MTH-127"
    assert result.method_version == "MTH-127-v1"
    assert result.unit == unit
    assert result.period == period
    keys = [
        (item.source_id, item.retrieval_date, item.period) for item in result.sources
    ]
    assert keys == sorted(set(keys))


SQUARE_W = (((-0.02, -0.02), (-0.02, 0.0), (0.02, 0.0), (0.02, -0.02)),)
SQUARE_E = (((-0.02, 0.0), (-0.02, 0.02), (0.02, 0.02), (0.02, 0.0)),)
HOLED = (
    ((-0.03, -0.03), (-0.03, 0.03), (0.03, 0.03), (0.03, -0.03)),
    ((-0.01, -0.01), (-0.01, 0.01), (0.01, 0.01), (0.01, -0.01)),
)


def test_nearest_health_centre_ordinary_matches_chord() -> None:
    query = (40.0, 20.0)
    rows = [_pt("inv-hc-b", 40.04, 20.08), _pt("inv-hc-a", 40.02, 20.04)]
    result = nearest_health_centre(query, rows)
    expected = _chord_arc_m(query, (40.02, 20.04))
    swapped = _chord_arc_m((20.0, 40.0), (20.04, 40.02))
    assert abs(expected - swapped) > 1.0
    assert result.state == "ok"
    assert result.keys == ("inv-hc-a",)
    assert result.distance_m_unrounded == pytest.approx(expected, abs=0.001)
    assert result.distance_m == _shown(result.distance_m_unrounded)
    assert result.unit == "metres"
    assert result.distance_kind == "straight_line_on_sphere"
    assert result.period == "period_not_published"
    _assert_meta(result, unit="metres", period="period_not_published")
    assert result.sources == (_src(),)


def test_centres_within_reach_ordinary_matches_chord() -> None:
    rows = [
        _pt("inv-hc-c", 0.0, 0.02),
        _pt("inv-hc-a", 0.0, 0.01),
        _pt("inv-hc-b", 0.01, 0.0),
    ]
    result = centres_within_reach(ORIGIN, rows, 1500)
    assert result.state == "ok"
    assert result.value == 2
    assert result.unit == "count"
    keys = tuple(item[0] for item in result.items)
    assert keys == ("inv-hc-a", "inv-hc-b")
    for key, lat, lon, unrounded, shown in (
        ("inv-hc-a", 0.0, 0.01, result.items[0][1], result.items[0][2]),
        ("inv-hc-b", 0.01, 0.0, result.items[1][1], result.items[1][2]),
    ):
        expected = _chord_arc_m(ORIGIN, (lat, lon))
        assert unrounded == pytest.approx(expected, abs=0.001)
        assert shown == _shown(unrounded)
        assert key in keys
    assert len(result.sources) == 1
    _assert_meta(result, unit="count", period="period_not_published")


def test_nearest_rail_ordinary_matches_chord() -> None:
    rows = [
        _pt("inv-st-b", 0.0, 0.02, kind="planned_station", period="2024"),
        _pt("inv-st-a", 0.0, 0.01, kind="planned_station", period="2024"),
    ]
    result = nearest_planned_rail_station(ORIGIN, rows)
    expected = _chord_arc_m(ORIGIN, (0.0, 0.01))
    assert result.keys == ("inv-st-a",)
    assert result.distance_m_unrounded == pytest.approx(expected, abs=0.001)
    assert result.period == "2024"
    _assert_meta(result, unit="metres", period="2024")


def test_zone_of_point_ordinary() -> None:
    rows = [_zone("inv-zone-w", SQUARE_W), _zone("inv-zone-e", SQUARE_E)]
    result = zone_of_point((-0.01, -0.01), rows)
    assert result.state == "ok"
    assert result.keys == ("inv-zone-w",)
    assert result.shared_edge is False
    assert result.value == ("inv-zone-w",)
    _assert_meta(result, unit=None, period="2024")


def test_electricity_multiple_passes_through() -> None:
    row = ZoneMultiple(
        "inv-zone-w", Decimal("3.34"), 2021, 2025, None, _src("2021/2025")
    )
    result = electricity_multiple_of_zone(row)
    assert result.state == "ok"
    assert result.value == Decimal("3.34")
    assert result.unit == "ratio"
    assert result.year_before == 2021
    assert result.year_after == 2025
    assert result.period == "2021/2025"
    _assert_meta(result, unit="ratio", period="2021/2025")


def test_electricity_absent_gives_recorded_reason() -> None:
    row = ZoneMultiple(
        "inv-zone-w", None, None, None, "no_denominator", _src("2021/2025")
    )
    result = electricity_multiple_of_zone(row)
    assert result.state == "no_multiple"
    assert result.reason == "no_denominator"
    assert result.value is None
    assert result.unit is None


def test_tie_of_two_returns_both_keys_in_order() -> None:
    rows = [_pt("inv-hc-b", 0.01, 0.0), _pt("inv-hc-a", 0.0, 0.01)]
    result = nearest_health_centre(ORIGIN, rows)
    assert result.keys == ("inv-hc-a", "inv-hc-b")
    rail = nearest_planned_rail_station(
        ORIGIN,
        [
            _pt("inv-st-b", 0.01, 0.0, kind="planned_station"),
            _pt("inv-st-a", 0.0, 0.01, kind="planned_station"),
        ],
    )
    assert rail.keys == ("inv-st-a", "inv-st-b")


def test_tie_of_three_returns_all_keys_in_order() -> None:
    rows = [
        _pt("inv-hc-c", -0.01, 0.0),
        _pt("inv-hc-a", 0.0, 0.01),
        _pt("inv-hc-b", 0.01, 0.0),
    ]
    result = nearest_health_centre(ORIGIN, rows)
    assert result.keys == ("inv-hc-a", "inv-hc-b", "inv-hc-c")


def test_point_exactly_on_a_centre_distance_zero() -> None:
    rows = [_pt("inv-hc-a", 0.0, 0.0), _pt("inv-hc-b", 0.0, 0.01)]
    result = nearest_health_centre(ORIGIN, rows)
    assert result.keys == ("inv-hc-a",)
    assert result.distance_m_unrounded == 0.0
    assert result.distance_m == 0


def test_centre_exactly_at_reach_is_inside_and_just_beyond_is_out() -> None:
    edge = _pt("inv-hc-edge", 0.00899320363724538, 0.0)
    beyond = _pt("inv-hc-beyond", 0.008993203637254374, 0.0)
    assert _chord_arc_m(ORIGIN, (0.00899320363724538, 0.0)) == pytest.approx(
        1000.0, abs=1e-9
    )
    assert _chord_arc_m(ORIGIN, (0.008993203637254374, 0.0)) > 1000.0
    at_edge = centres_within_reach(ORIGIN, [edge], 1000)
    assert at_edge.value == 1
    assert at_edge.items[0][0] == "inv-hc-edge"
    past = centres_within_reach(ORIGIN, [beyond], 1000)
    assert past.state == "ok"
    assert past.value == 0


def test_rounding_half_even_both_ways() -> None:
    even = nearest_health_centre(ORIGIN, [_pt("inv-hc-e", LAT_72_5, 0.0)])
    odd = nearest_health_centre(ORIGIN, [_pt("inv-hc-o", LAT_73_5, 0.0)])
    assert even.distance_m_unrounded == pytest.approx(72.5, abs=1e-9)
    assert even.distance_m == 72
    assert odd.distance_m_unrounded == pytest.approx(73.5, abs=1e-9)
    assert odd.distance_m == 74
    even2 = nearest_health_centre(ORIGIN, [_pt("inv-hc-e2", LAT_100_5, 0.0)])
    odd2 = nearest_health_centre(ORIGIN, [_pt("inv-hc-o2", LAT_101_5, 0.0)])
    assert even2.distance_m == 100
    assert odd2.distance_m == 102


def test_nearer_unrounded_wins_when_shown_metres_tie() -> None:
    nearer = _pt("inv-hc-n", 0.0, 0.01)
    farther = _pt("inv-hc-f", 0.0, 0.0100002)
    result = nearest_health_centre(ORIGIN, [farther, nearer])
    assert result.keys == ("inv-hc-n",)
    assert result.distance_m == _shown(result.distance_m_unrounded)
    other = nearest_health_centre(ORIGIN, [farther])
    assert result.distance_m == other.distance_m
    assert result.distance_m_unrounded < other.distance_m_unrounded


def test_zone_on_edge_corner_shared_hole_and_none() -> None:
    west = _zone("inv-zone-w", SQUARE_W)
    east = _zone("inv-zone-e", SQUARE_E)
    hole = _zone("inv-zone-h", HOLED)
    on_edge = zone_of_point((0.0, -0.02), [west])
    assert on_edge.keys == ("inv-zone-w",)
    on_corner = zone_of_point((-0.02, -0.02), [west])
    assert on_corner.keys == ("inv-zone-w",)
    shared = zone_of_point((0.0, 0.0), [east, west])
    assert shared.keys == ("inv-zone-e", "inv-zone-w")
    assert shared.shared_edge is True
    in_hole = zone_of_point((0.0, 0.0), [hole])
    assert in_hole.state == "no_zone"
    assert in_hole.value is None
    none = zone_of_point((0.05, 0.05), [west, east])
    assert none.state == "no_zone"
    assert none.reason == "no_zone"


def test_empty_rows_are_no_coverage_not_zero() -> None:
    nearest = nearest_health_centre(ORIGIN, [])
    within = centres_within_reach(ORIGIN, [], 500)
    rail = nearest_planned_rail_station(ORIGIN, [])
    zones = zone_of_point(ORIGIN, [])
    for result in (nearest, within, rail, zones):
        assert result.state == "no_coverage"
        assert result.reason == "rows_empty"
        assert result.value is None
        assert result.distance_m is None
    inside_none = centres_within_reach(ORIGIN, [_pt("inv-hc-far", 0.0, 0.05)], 100)
    assert inside_none.state == "ok"
    assert inside_none.value == 0
    assert inside_none.items == ()


def test_count_sources_are_every_row_looked_at() -> None:
    rows = [
        _pt("inv-hc-in", 0.0, 0.001, source=SourceRef("src-in", "2026-01-15", None)),
        _pt("inv-hc-out", 0.0, 0.05, source=SourceRef("src-out", "2026-01-16", None)),
    ]
    result = centres_within_reach(ORIGIN, rows, 500)
    assert result.value == 1
    assert result.sources == (
        SourceRef("src-in", "2026-01-15", None),
        SourceRef("src-out", "2026-01-16", None),
    )


@pytest.mark.parametrize(
    "mutate,reason",
    [
        pytest.param(
            lambda row: _pt(
                row.key,
                row.latitude,
                row.longitude,
                source=SourceRef("", "2026-01-15", None),
            ),
            "source_missing",
            id="source-id-empty",
        ),
        pytest.param(
            lambda row: _pt(
                row.key,
                row.latitude,
                row.longitude,
                source=SourceRef("gis_invented", "", None),
            ),
            "source_missing",
            id="retrieval-empty",
        ),
        pytest.param(
            lambda row: _pt(row.key, 91.0, row.longitude),
            "position_invalid",
            id="lat-range",
        ),
        pytest.param(
            lambda row: _pt(row.key, row.latitude, 181.0),
            "position_invalid",
            id="lon-range",
        ),
        pytest.param(
            lambda row: _pt(row.key, float("nan"), row.longitude),
            "position_invalid",
            id="lat-nan",
        ),
        pytest.param(
            lambda row: _pt(row.key, float("inf"), row.longitude),
            "position_invalid",
            id="lat-inf",
        ),
        pytest.param(
            lambda row: _pt(row.key, "0", row.longitude),
            "position_invalid",
            id="lat-text",
        ),
        pytest.param(
            lambda row: _pt(row.key, True, row.longitude),
            "position_invalid",
            id="lat-bool",
        ),
    ],
)
def test_health_refusals_change_one_input(mutate, reason) -> None:
    good = _pt("inv-hc-a", 0.0, 0.01)
    with pytest.raises(ValueError, match=reason) as err:
        nearest_health_centre(ORIGIN, [mutate(good)])
    assert str(err.value) == reason
    with pytest.raises(ValueError, match=reason):
        centres_within_reach(ORIGIN, [mutate(good)], 500)


def test_duplicate_key_refuses() -> None:
    rows = [_pt("inv-hc-a", 0.0, 0.01), _pt("inv-hc-a", 0.0, 0.02)]
    with pytest.raises(ValueError, match="feature_key_duplicate") as err:
        nearest_health_centre(ORIGIN, rows)
    assert str(err.value) == "feature_key_duplicate"


def test_query_point_invalid_refuses() -> None:
    rows = [_pt("inv-hc-a", 0.0, 0.01)]
    with pytest.raises(ValueError, match="position_invalid") as err:
        nearest_health_centre((91.0, 0.0), rows)
    assert str(err.value) == "position_invalid"


def test_rail_kind_line_or_zone_refuses() -> None:
    station = _pt("inv-st-a", 0.0, 0.01, kind="planned_station")
    with pytest.raises(ValueError, match="feature_kind_invalid") as err:
        nearest_planned_rail_station(
            ORIGIN, [station, _pt("inv-ln-a", 0.0, 0.02, kind="line")]
        )
    assert str(err.value) == "feature_kind_invalid"
    with pytest.raises(ValueError, match="feature_kind_invalid"):
        nearest_planned_rail_station(
            ORIGIN,
            [station, _pt("inv-pz-a", 0.0, 0.02, kind="protection_zone")],
        )


def test_reach_must_be_positive_whole_metres() -> None:
    rows = [_pt("inv-hc-a", 0.0, 0.01)]
    for reach in (0, -1, 1.5, True, "10"):
        with pytest.raises(ValueError, match="reach_invalid") as err:
            centres_within_reach(ORIGIN, rows, reach)
        assert str(err.value) == "reach_invalid"


def test_document_07_worked_example() -> None:
    """Repeats the invented MTH-127 fixture of document 07, value by value."""
    rows = [
        _pt("inv-hc-b", 0.0, 0.02),
        _pt("inv-hc-a", 0.0, 0.01),
        _pt("inv-hc-c", 0.01, 0.0),
    ]
    nearest = nearest_health_centre(ORIGIN, rows)
    within = centres_within_reach(ORIGIN, rows, 1500)
    rail = nearest_planned_rail_station(
        ORIGIN,
        [
            _pt("inv-st-a", 0.0, 0.01, kind="planned_station", period="2024"),
            _pt("inv-st-b", 0.0, 0.02, kind="planned_station", period="2024"),
        ],
    )
    zone = zone_of_point((-0.01, -0.01), [_zone("inv-zone-w", SQUARE_W)])
    multiple = electricity_multiple_of_zone(
        ZoneMultiple("inv-zone-w", Decimal("3.34"), 2021, 2025, None, _src("2021/2025"))
    )
    empty = centres_within_reach(ORIGIN, [], 1500)
    none_inside = centres_within_reach(ORIGIN, rows, 100)
    assert nearest.keys == ("inv-hc-a", "inv-hc-c")
    assert nearest.distance_m == 1112
    assert nearest.distance_m_unrounded == pytest.approx(1111.9508023353292, abs=1e-9)
    assert within.value == 2
    assert tuple(item[0] for item in within.items) == ("inv-hc-a", "inv-hc-c")
    assert rail.keys == ("inv-st-a",)
    assert rail.distance_m == 1112
    assert zone.keys == ("inv-zone-w",)
    assert multiple.value == Decimal("3.34")
    assert empty.state == "no_coverage"
    assert none_inside.value == 0


@given(st.permutations(["inv-hc-a", "inv-hc-b", "inv-hc-c"]))
def test_input_row_order_changes_nothing(order: list[str]) -> None:
    placed = {
        "inv-hc-a": _pt("inv-hc-a", 0.0, 0.01),
        "inv-hc-b": _pt("inv-hc-b", 0.0, 0.02),
        "inv-hc-c": _pt("inv-hc-c", 0.01, 0.0),
    }
    rows = [placed[key] for key in order]
    nearest = nearest_health_centre(ORIGIN, rows)
    within = centres_within_reach(ORIGIN, rows, 1500)
    baseline_n = nearest_health_centre(ORIGIN, list(placed.values()))
    baseline_w = centres_within_reach(ORIGIN, list(placed.values()), 1500)
    assert nearest.keys == baseline_n.keys
    assert nearest.distance_m_unrounded == baseline_n.distance_m_unrounded
    assert within.value == baseline_w.value
    assert within.items == baseline_w.items
    assert within.sources == baseline_w.sources


def test_survivor_fields_bounds_and_refusals() -> None:
    query = (10.0, 20.0)
    rows = [_pt("inv-hc-a", 10.01, 20.02)]
    nearest = nearest_health_centre(query, rows)
    assert nearest.value == nearest.keys
    within = centres_within_reach(ORIGIN, [_pt("inv-hc-a", 0.0, 0.01)], 1500)
    assert within.distance_kind == "straight_line_on_sphere"
    empty = nearest_health_centre(ORIGIN, [])
    assert empty.method_id == "MTH-127"
    assert empty.method_version == "MTH-127-v1"
    assert empty.period == "period_not_published"
    assert empty.sources == ()
    none = zone_of_point((0.05, 0.05), [_zone("inv-zone-w", SQUARE_W)])
    assert none.method_id == "MTH-127"
    assert none.method_version == "MTH-127-v1"
    assert none.period == "2024"
    assert none.sources == (_src("2024"),)
    absent = electricity_multiple_of_zone(
        ZoneMultiple(
            "inv-zone-w", None, None, None, "no_denominator", _src("2021/2025")
        )
    )
    assert absent.method_id == "MTH-127"
    assert absent.method_version == "MTH-127-v1"
    assert absent.period == "2021/2025"
    assert absent.sources == (_src("2021/2025"),)
    ints = nearest_health_centre((0, 0), [_pt("inv-hc-i", 0, 0)])
    assert ints.distance_m == 0
    edge = nearest_health_centre((-90.0, -180.0), [_pt("inv-hc-p", -90.0, -180.0)])
    assert edge.keys == ("inv-hc-p",)
    north = nearest_health_centre((90.0, 180.0), [_pt("inv-hc-n", 90.0, 180.0)])
    assert north.keys == ("inv-hc-n",)
    one = centres_within_reach(ORIGIN, [_pt("inv-hc-z", 0.0, 0.0)], 1)
    assert one.value == 1
    far = (((0.10, 0.20), (0.10, 0.22), (0.12, 0.22), (0.12, 0.20)),)
    held = zone_of_point((0.11, 0.21), [_zone("inv-zone-f", far)])
    assert held.keys == ("inv-zone-f",)
    ordered = centres_within_reach(
        ORIGIN,
        [
            _pt(
                "inv-hc-z", 0.0, 0.001, source=SourceRef("src-z", "2026-01-15", "2024")
            ),
            _pt(
                "inv-hc-a", 0.0, 0.002, source=SourceRef("src-a", "2026-01-16", "2024")
            ),
        ],
        500,
    )
    assert [item.source_id for item in ordered.sources] == ["src-a", "src-z"]
    dated = centres_within_reach(
        ORIGIN,
        [
            _pt(
                "inv-hc-d2",
                0.0,
                0.001,
                source=SourceRef("src-a", "2026-01-16", "2024"),
            ),
            _pt(
                "inv-hc-d1",
                0.0,
                0.002,
                source=SourceRef("src-a", "2026-01-15", "2024"),
            ),
        ],
        500,
    )
    assert [item.retrieval_date for item in dated.sources] == [
        "2026-01-15",
        "2026-01-16",
    ]
    with localcontext() as ctx:
        ctx.rounding = ROUND_HALF_UP
        half = nearest_health_centre(ORIGIN, [_pt("inv-hc-e", LAT_72_5, 0.0)])
        assert half.distance_m == 72
    with pytest.raises(ValueError, match="position_invalid") as err:
        nearest_health_centre([0.0, 0.0], rows)  # type: ignore[arg-type]
    assert str(err.value) == "position_invalid"
    with pytest.raises(ValueError, match="feature_key_duplicate") as dup:
        zone_of_point(
            ORIGIN, [_zone("inv-zone-w", SQUARE_W), _zone("inv-zone-w", SQUARE_E)]
        )
    assert str(dup.value) == "feature_key_duplicate"
    with pytest.raises(ValueError, match="position_invalid") as bad:
        zone_of_point(ORIGIN, [_zone("inv-zone-w", list(SQUARE_W))])
    assert str(bad.value) == "position_invalid"
    triangle = (((-0.02, -0.02), (-0.02, 0.0), (0.02, -0.01)),)
    tri = zone_of_point((-0.01, -0.015), [_zone("inv-zone-t", triangle)])
    assert tri.keys == ("inv-zone-t",)
    with pytest.raises(ValueError, match="position_invalid") as short:
        zone_of_point(
            ORIGIN,
            [_zone("inv-zone-w", (((-0.02, -0.02), (0.02, 0.0)),))],
        )
    assert str(short.value) == "position_invalid"
    with pytest.raises(ValueError, match="position_invalid") as ring_list:
        zone_of_point(
            ORIGIN,
            [_zone("inv-zone-w", (list(SQUARE_W[0]),))],
        )
    assert str(ring_list.value) == "position_invalid"
    with pytest.raises(ValueError, match="position_invalid") as vertex:
        zone_of_point(
            ORIGIN,
            [_zone("inv-zone-w", (((-0.02, -0.02), (-0.02, 0.0), [0.02, 0.0]),))],
        )
    assert str(vertex.value) == "position_invalid"


def test_remaining_refusals_change_one_input() -> None:
    """Each remaining refusal branch, one changed input, specific reason."""
    good = _pt("inv-hc-a", 0.0, 0.01)
    with pytest.raises(ValueError, match="source_missing") as zone_src:
        zone_of_point(
            ORIGIN,
            [
                ZoneFeature(
                    "inv-zone-w",
                    None,
                    None,
                    SQUARE_W,
                    SourceRef("", "2026-01-15", "2024"),
                )
            ],
        )
    assert str(zone_src.value) == "source_missing"
    with pytest.raises(ValueError, match="source_missing") as zone_date:
        zone_of_point(
            ORIGIN,
            [
                ZoneFeature(
                    "inv-zone-w",
                    None,
                    None,
                    SQUARE_W,
                    SourceRef("gis_invented", "", "2024"),
                )
            ],
        )
    assert str(zone_date.value) == "source_missing"
    with pytest.raises(ValueError, match="source_missing") as mult_src:
        electricity_multiple_of_zone(
            ZoneMultiple(
                "inv-zone-w",
                Decimal("3.34"),
                2021,
                2025,
                None,
                SourceRef("", "2026-01-15", "2021/2025"),
            )
        )
    assert str(mult_src.value) == "source_missing"
    with pytest.raises(ValueError, match="source_missing") as rail_src:
        nearest_planned_rail_station(
            ORIGIN,
            [
                _pt(
                    "inv-st-a",
                    0.0,
                    0.01,
                    kind="planned_station",
                    source=SourceRef("", "2026-01-15", "2024"),
                )
            ],
        )
    assert str(rail_src.value) == "source_missing"
    with pytest.raises(ValueError, match="feature_key_duplicate") as rail_dup:
        nearest_planned_rail_station(
            ORIGIN,
            [
                _pt("inv-st-a", 0.0, 0.01, kind="planned_station"),
                _pt("inv-st-a", 0.0, 0.02, kind="planned_station"),
            ],
        )
    assert str(rail_dup.value) == "feature_key_duplicate"
    with pytest.raises(ValueError, match="position_invalid") as lon:
        nearest_health_centre((0.0, 181.0), [good])
    assert str(lon.value) == "position_invalid"
    with pytest.raises(ValueError, match="position_invalid") as short_q:
        nearest_health_centre((0.0,), [good])  # type: ignore[arg-type]
    assert str(short_q.value) == "position_invalid"
    with pytest.raises(ValueError, match="position_invalid") as empty_rings:
        zone_of_point(ORIGIN, [_zone("inv-zone-w", ())])
    assert str(empty_rings.value) == "position_invalid"
    with pytest.raises(ValueError, match="source_missing") as typed:
        nearest_health_centre(
            ORIGIN,
            [
                _pt(
                    "inv-hc-a",
                    0.0,
                    0.01,
                    source=SourceRef(1, "2026-01-15", None),  # type: ignore[arg-type]
                )
            ],
        )
    assert str(typed.value) == "source_missing"


SQUARE_IN = (((-0.01, -0.01), (-0.01, 0.01), (0.01, 0.01), (0.01, -0.01)),)
SQUARE_OVER_W = (((-0.02, -0.02), (-0.02, 0.01), (0.02, 0.01), (0.02, -0.02)),)
SQUARE_OVER_E = (((-0.02, -0.01), (-0.02, 0.02), (0.02, 0.02), (0.02, -0.01)),)
SQUARE_OUTER = (((-0.03, -0.03), (-0.03, 0.03), (0.03, 0.03), (0.03, -0.03)),)
FILL_HOLE = (((-0.01, -0.01), (-0.01, 0.01), (0.01, 0.01), (0.01, -0.01)),)
PART_B = (((0.10, 0.10), (0.10, 0.12), (0.12, 0.12), (0.12, 0.10)),)


def test_catchment_numeric_point_refuses_both_health_reads() -> None:
    catchment = _pt("inv-hc-catch", 0.0, 0.01, kind="catchment")
    centre = _pt("inv-hc-a", 0.0, 0.02)
    with pytest.raises(ValueError, match="feature_kind_invalid") as alone_n:
        nearest_health_centre(ORIGIN, [catchment])
    assert str(alone_n.value) == "feature_kind_invalid"
    with pytest.raises(ValueError, match="feature_kind_invalid") as beside_n:
        nearest_health_centre(ORIGIN, [centre, catchment])
    assert str(beside_n.value) == "feature_kind_invalid"
    with pytest.raises(ValueError, match="feature_kind_invalid") as alone_r:
        centres_within_reach(ORIGIN, [catchment], 1500)
    assert str(alone_r.value) == "feature_kind_invalid"
    with pytest.raises(ValueError, match="feature_kind_invalid") as beside_r:
        centres_within_reach(ORIGIN, [centre, catchment], 1500)
    assert str(beside_r.value) == "feature_kind_invalid"


def test_health_row_without_kind_refuses_both_health_reads() -> None:
    bare = _pt("inv-hc-bare", 0.0, 0.01, kind=None)
    with pytest.raises(ValueError, match="feature_kind_invalid") as nearest:
        nearest_health_centre(ORIGIN, [bare])
    assert str(nearest.value) == "feature_kind_invalid"
    with pytest.raises(ValueError, match="feature_kind_invalid") as reach:
        centres_within_reach(ORIGIN, [bare], 1500)
    assert str(reach.value) == "feature_kind_invalid"


def test_interior_overlap_is_not_a_shared_edge() -> None:
    rows = [_zone("inv-zone-ow", SQUARE_OVER_W), _zone("inv-zone-oe", SQUARE_OVER_E)]
    result = zone_of_point((0.0, 0.0), rows)
    assert result.keys == ("inv-zone-oe", "inv-zone-ow")
    assert result.shared_edge is False


def test_zone_inside_another_is_not_a_shared_edge() -> None:
    rows = [_zone("inv-zone-out", SQUARE_OUTER), _zone("inv-zone-in", SQUARE_IN)]
    result = zone_of_point((0.0, 0.0), rows)
    assert result.keys == ("inv-zone-in", "inv-zone-out")
    assert result.shared_edge is False


def test_edge_of_one_zone_inside_another_is_not_a_shared_edge() -> None:
    rows = [_zone("inv-zone-out", SQUARE_OUTER), _zone("inv-zone-in", SQUARE_IN)]
    result = zone_of_point((0.0, -0.01), rows)
    assert result.keys == ("inv-zone-in", "inv-zone-out")
    assert result.shared_edge is False


def test_shared_corner_is_a_shared_edge() -> None:
    west = _zone("inv-zone-w", SQUARE_W)
    east = _zone("inv-zone-e", SQUARE_E)
    result = zone_of_point((0.02, 0.0), [east, west])
    assert result.keys == ("inv-zone-e", "inv-zone-w")
    assert result.shared_edge is True


def test_hole_edge_filled_by_another_zone_is_a_shared_edge() -> None:
    hole = _zone("inv-zone-h", HOLED)
    fill = _zone("inv-zone-f", FILL_HOLE)
    result = zone_of_point((0.0, -0.01), [hole, fill])
    assert result.keys == ("inv-zone-f", "inv-zone-h")
    assert result.shared_edge is True


def test_present_multiple_missing_one_year_refuses() -> None:
    before = ZoneMultiple(
        "inv-zone-w", Decimal("3.34"), None, 2025, None, _src("2021/2025")
    )
    after = ZoneMultiple(
        "inv-zone-w", Decimal("3.34"), 2021, None, None, _src("2021/2025")
    )
    with pytest.raises(ValueError, match="multiple_years_missing") as missing_before:
        electricity_multiple_of_zone(before)
    assert str(missing_before.value) == "multiple_years_missing"
    with pytest.raises(ValueError, match="multiple_years_missing") as missing_after:
        electricity_multiple_of_zone(after)
    assert str(missing_after.value) == "multiple_years_missing"


def test_present_multiple_missing_both_years_refuses() -> None:
    row = ZoneMultiple(
        "inv-zone-w", Decimal("3.34"), None, None, None, _src("2021/2025")
    )
    with pytest.raises(ValueError, match="multiple_years_missing") as err:
        electricity_multiple_of_zone(row)
    assert str(err.value) == "multiple_years_missing"


def test_absent_multiple_null_empty_or_blank_reason_refuses() -> None:
    for reason in (None, "", "   "):
        row = ZoneMultiple("inv-zone-w", None, None, None, reason, _src("2021/2025"))
        with pytest.raises(ValueError, match="multiple_reason_missing") as err:
            electricity_multiple_of_zone(row)
        assert str(err.value) == "multiple_reason_missing"


def test_mixed_published_periods_refuse() -> None:
    two_years = [
        _pt(
            "inv-hc-d2",
            0.0,
            0.001,
            source=SourceRef("src-a", "2026-01-16", "2024"),
        ),
        _pt(
            "inv-hc-d1",
            0.0,
            0.002,
            source=SourceRef("src-a", "2026-01-15", "2025"),
        ),
    ]
    null_beside = [
        _pt(
            "inv-hc-m2",
            0.0,
            0.002,
            source=SourceRef("src-a", "2026-01-15", "2024"),
        ),
        _pt(
            "inv-hc-m1",
            0.0,
            0.001,
            source=SourceRef("src-a", "2026-01-15", None),
        ),
    ]
    with pytest.raises(ValueError, match="period_ambiguous") as years:
        centres_within_reach(ORIGIN, two_years, 500)
    assert str(years.value) == "period_ambiguous"
    with pytest.raises(ValueError, match="period_ambiguous") as mixed:
        centres_within_reach(ORIGIN, null_beside, 500)
    assert str(mixed.value) == "period_ambiguous"
    assert [
        item.period
        for item in sorted(
            (row.source for row in null_beside),
            key=lambda item: (item.source_id, item.retrieval_date, item.period or ""),
        )
    ] == [None, "2024"]


def test_all_null_periods_are_not_published() -> None:
    rows = [
        _pt("inv-hc-a", 0.0, 0.01, source=SourceRef("src-a", "2026-01-15", None)),
        _pt("inv-hc-b", 0.0, 0.02, source=SourceRef("src-b", "2026-01-16", None)),
    ]
    result = centres_within_reach(ORIGIN, rows, 1500)
    assert result.period == "period_not_published"


def test_nested_zone_parts_refuse() -> None:
    nested = (SQUARE_W, PART_B)
    with pytest.raises(ValueError, match="position_invalid") as err:
        zone_of_point(ORIGIN, [_zone("inv-zone-m", nested)])
    assert str(err.value) == "position_invalid"


# A zone of several parts: ``rings`` holds its parts, each an outer ring with
# its holes. The parts are axis-aligned boxes, so a test can say by plain
# comparison where a point lies.
def _box(south: float, west: float, north: float, east: float) -> tuple[object, ...]:
    return ((south, west), (south, east), (north, east), (north, west))


def _multipart(point: tuple[object, object], rows: object) -> PointRead | None:
    """The adapter's read, or None while core has no adapter."""
    read = getattr(point_reads, "multipart_zone_of_point", None)
    return None if read is None else read(point, rows)


RING_AND_ISLAND = (
    (_box(0.0, 0.0, 1.0, 1.0), _box(0.25, 0.25, 0.75, 0.75)),
    (_box(0.375, 0.375, 0.625, 0.625),),
)
CORNER_PARTS = ((_box(2.0, 0.0, 2.5, 0.5),), (_box(2.5, 0.5, 3.0, 1.0),))


@pytest.mark.parametrize(
    ("point", "state", "keys"),
    [
        pytest.param((0.5, 0.125), "ok", ("inv-zone-m",), id="ring"),
        pytest.param((0.5, 0.3125), "no_zone", (), id="hole"),
        pytest.param((0.25, 0.5), "ok", ("inv-zone-m",), id="edge of the hole"),
        pytest.param((0.5, 0.5), "ok", ("inv-zone-m",), id="island"),
        pytest.param((0.375, 0.5), "ok", ("inv-zone-m",), id="edge of the island"),
        pytest.param((1.5, 0.5), "no_zone", (), id="outside"),
    ],
)
def test_multipart_holes_are_out_and_islands_are_in(point, state, keys) -> None:
    result = _multipart(point, [_zone("inv-zone-m", RING_AND_ISLAND)])
    assert result is not None and (result.state, result.keys) == (state, keys)
    assert result.shared_edge is False
    assert result.reason == (None if keys else "no_zone")
    assert result.value == (keys or None)
    _assert_meta(result, unit=None, period="2024")
    assert result.sources == (_src("2024"),)


def test_multipart_corner_of_two_own_parts_is_one_holder() -> None:
    corner = (2.5, 0.5)
    alone = _multipart(corner, [_zone("inv-zone-m", CORNER_PARTS)])
    assert alone is not None and alone.keys == ("inv-zone-m",)
    assert alone.shared_edge is False
    neighbour = _zone("inv-zone-a", ((_box(2.0, 0.5, 2.5, 1.0),),))
    both = _multipart(corner, [_zone("inv-zone-m", CORNER_PARTS), neighbour])
    assert both.keys == ("inv-zone-a", "inv-zone-m")
    assert both.shared_edge is True


def test_multipart_later_part_shares_an_edge_with_another_zone() -> None:
    rows = [
        _zone("inv-zone-m", ((_box(5.0, 5.0, 6.0, 6.0),), (_box(0.0, 0.0, 1.0, 1.0),))),
        _zone("inv-zone-e", ((_box(0.0, 1.0, 1.0, 2.0),),)),
    ]
    result = _multipart((0.5, 1.0), rows)
    assert result is not None and result.keys == ("inv-zone-e", "inv-zone-m")
    assert result.shared_edge is True


def test_multipart_overlap_is_not_a_shared_edge() -> None:
    far = (_box(5.0, 5.0, 6.0, 6.0),)
    rows = [
        _zone("inv-zone-m", (far, (_box(0.0, 0.0, 1.0, 1.0),))),
        _zone("inv-zone-o", ((_box(0.5, 0.5, 1.5, 1.5),),)),
    ]
    inside = _multipart((0.75, 0.75), rows)
    assert inside is not None and inside.keys == ("inv-zone-m", "inv-zone-o")
    assert inside.shared_edge is False
    edge_of_one = _multipart((0.75, 1.0), rows)
    assert edge_of_one.keys == ("inv-zone-m", "inv-zone-o")
    assert edge_of_one.shared_edge is False


def test_multipart_inside_one_overlapping_part_is_not_on_the_edge() -> None:
    """The first part has the point on its edge, the second has it inside."""
    overlapping = ((_box(0.0, 0.0, 1.0, 1.0),), (_box(0.0, 0.5, 1.0, 1.5),))
    rows = [
        _zone("inv-zone-m", overlapping),
        _zone("inv-zone-n", ((_box(0.0, 1.0, 1.0, 2.0),),)),
    ]
    result = _multipart((0.5, 1.0), rows)
    assert result is not None and result.keys == ("inv-zone-m", "inv-zone-n")
    assert result.shared_edge is False


def test_multipart_no_zone_and_no_rows_stay_two_states() -> None:
    first = SourceRef("src-a", "2026-01-15", None)
    second = SourceRef("src-b", "2026-02-16", None)
    rows = [
        ZoneFeature("inv-zone-b", None, None, CORNER_PARTS, second),
        ZoneFeature("inv-zone-a", None, None, RING_AND_ISLAND, first),
    ]
    missed = _multipart((9.0, 9.0), rows)
    assert missed is not None and (missed.state, missed.reason) == (
        "no_zone",
        "no_zone",
    )
    assert missed.sources == (first, second)
    empty = _multipart((9.0, 9.0), [])
    assert (empty.state, empty.reason) == ("no_coverage", "rows_empty")
    assert empty.sources == ()
    held = _multipart((0.5, 0.125), rows)
    assert held.keys == ("inv-zone-a",) and held.sources == (first,)


@pytest.mark.parametrize(
    "parts",
    [
        pytest.param((), id="no part"),
        pytest.param([(_box(0.0, 0.0, 1.0, 1.0),)], id="a list"),
        pytest.param(None, id="null"),
        pytest.param((_box(0.0, 0.0, 1.0, 1.0),), id="one polygon, not in a part"),
        pytest.param(((_box(0.0, 0.0, 1.0, 1.0),), ()), id="empty later part"),
        pytest.param(
            ((_box(0.0, 0.0, 1.0, 1.0),), (((5.0, 5.0), (5.0, 6.0), (6.0, "6")),)),
            id="broken later part",
        ),
    ],
)
def test_multipart_broken_parts_refuse(parts) -> None:
    good = _zone("inv-zone-g", ((_box(0.0, 0.0, 1.0, 1.0),),))
    told = None
    try:
        _multipart((0.5, 0.5), [good, _zone("inv-zone-m", parts)])
    except Exception as error:
        told = (type(error), str(error))
    # Another exception is a wrong answer here, not an error of the test.
    assert told == (ValueError, "position_invalid")


def test_multipart_keeps_the_row_refusals() -> None:
    parts = RING_AND_ISLAND
    twice = [_zone("inv-zone-m", parts), _zone("inv-zone-m", CORNER_PARTS)]
    with pytest.raises(ValueError, match="feature_key_duplicate"):
        _multipart((0.5, 0.125), twice)
    unsourced = ZoneFeature(
        "inv-zone-m", None, None, parts, SourceRef("gis_invented", "", "2024")
    )
    with pytest.raises(ValueError, match="source_missing"):
        _multipart((0.5, 0.125), [unsourced])
    mixed = [
        _zone("inv-zone-m", parts),
        _zone("inv-zone-n", ((_box(0.0, 0.0, 1.0, 1.0),),), period="2025"),
    ]
    with pytest.raises(ValueError, match="period_ambiguous"):
        _multipart((0.5, 0.125), mixed)
    with pytest.raises(ValueError, match="position_invalid"):
        _multipart((0.5, "0.125"), [_zone("inv-zone-m", parts)])


# Boxes on a grid of whole degrees and points on its half degrees: corners,
# edges and insides all come up often.
_BOXES = st.tuples(
    st.integers(0, 3), st.integers(0, 3), st.integers(1, 3), st.integers(1, 3)
).map(lambda b: (b[0], b[1], b[0] + b[2], b[1] + b[3]))
_ZONES = st.lists(st.lists(_BOXES, min_size=1, max_size=3), min_size=1, max_size=4)
_HALVES = st.integers(-1, 13).map(lambda n: n / 2)


@given(_ZONES, _HALVES, _HALVES, st.randoms(use_true_random=False))
def test_multipart_agrees_with_plain_box_arithmetic(zones, lat, lon, rng) -> None:
    """The oracle compares numbers only; it uses none of core's geometry."""
    held, on_edge = [], 0
    for index, boxes in enumerate(zones):
        if any(s <= lat <= n and w <= lon <= e for s, w, n, e in boxes):
            held.append(f"inv-zone-{index}")
            on_edge += not any(s < lat < n and w < lon < e for s, w, n, e in boxes)
    rows = [
        _zone(
            f"inv-zone-{index}",
            tuple((_box(*box),) for box in rng.sample(boxes, len(boxes))),
        )
        for index, boxes in enumerate(zones)
    ]
    rng.shuffle(rows)
    result = _multipart((lat, lon), rows)
    assert result is not None and result.keys == tuple(held)
    assert result.shared_edge is (on_edge >= 2)
    assert result.state == ("ok" if held else "no_zone")


def test_an_outline_elsewhere_is_checked_and_its_edges_are_never_measured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    measured: list[object] = []
    real = point_reads._prepared

    def counted(rings):
        measured.append(rings)
        return real(rings)

    monkeypatch.setattr(point_reads, "_prepared", counted)
    near, far = (_box(0, 0, 2, 2),), (_box(10, 10, 12, 12),)
    rows = [_zone("inv-zone-near", near), _zone("inv-zone-far", far)]
    assert zone_of_point((1.0, 1.0), rows).keys == ("inv-zone-near",)
    assert len(measured) == 1
    broken = (((10.0, 10.0), (12.0, 10.0), (12.0, 200.0)),)
    for rings in (broken, (list(far[0]),), ([*far[0]],)):
        with pytest.raises(ValueError, match="position_invalid"):
            zone_of_point((1.0, 1.0), [rows[0], _zone("inv-zone-far", rings)])


@given(st.lists(_BOXES, min_size=1, max_size=4), _HALVES, _HALVES)
def test_multipart_of_one_part_is_the_single_read(boxes, lat, lon) -> None:
    single = [_zone(f"inv-zone-{i}", (_box(*box),)) for i, box in enumerate(boxes)]
    wrapped = [_zone(row.key, (row.rings,)) for row in single]
    assert _multipart((lat, lon), wrapped) == zone_of_point((lat, lon), single)


def _long_box(south: float, west: float, corners: int) -> tuple:
    """A box of two degrees whose southern edge carries further corners."""
    steps = corners - 3
    return (
        *((south, west + 2 * step / steps) for step in range(steps)),
        (south, west + 2.0),
        (south + 2.0, west + 2.0),
        (south + 2.0, west),
    )


def _count_makings(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """The corners of every ring that is made exact from here on."""
    made: list[int] = []
    real = shapes._PreparedRing

    def counted(ring):
        made.append(len(ring))
        return real(ring)

    monkeypatch.setattr(shapes, "_PreparedRing", counted)
    shapes._kept_polygon.cache_clear()
    return made


def test_a_long_outline_is_made_once_and_small_ones_never_push_it_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = _count_makings(monkeypatch)
    long = [_zone("inv-zone-long", ((_long_box(0.0, 0.0, 256),),))]
    points = ((1.0, 1.0), (0.0, 1.0), (2.0, 2.0), (3.0, 1.0))
    before = [_multipart(point, long) for point in points]
    assert [read.keys for read in before] == [("inv-zone-long",)] * 3 + [()]
    assert made == [256]
    small = [_box(10 + n / 100, 0, 10 + n / 100 + 0.005, 1) for n in range(600)]
    for n, box in enumerate(small):
        middle = (box[0][0] + 0.002, 0.5)
        assert _multipart(middle, [_zone(f"inv-{n}", ((box,),))]).state == "ok"
    assert made == [256] + [len(small[0])] * 600
    assert [_multipart(point, long) for point in points] == before
    assert made.count(256) == 1
    kept = shapes._kept_polygon.cache_info()
    assert (kept.currsize, kept.maxsize) == (1, 512)


def test_an_outline_under_the_length_is_not_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = _count_makings(monkeypatch)
    row = _zone("inv-zone-a", ((_long_box(0.0, 0.0, 255),),))
    assert {_multipart((1.0, 1.0), [row]).keys for _ in range(2)} == {("inv-zone-a",)}
    assert made == [255, 255]
    assert shapes._kept_polygon.cache_info().currsize == 0


def test_a_long_outline_is_made_before_the_first_point(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = _count_makings(monkeypatch)
    rings = (_long_box(0.0, 0.0, 300),)
    point_reads.check_outline(rings)
    point_reads.check_outline((_long_box(5.0, 5.0, 100),))
    assert made == [300]
    assert _multipart((1.0, 1.0), [_zone("inv-zone-a", (rings,))]).state == "ok"
    assert made == [300]


def test_points_at_the_same_moment_wait_for_one_making(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = _count_makings(monkeypatch)
    counted = shapes._PreparedRing

    def slow(ring):
        time.sleep(0.05)
        return counted(ring)

    monkeypatch.setattr(shapes, "_PreparedRing", slow)
    row = _zone("inv-zone-a", ((_long_box(0.0, 0.0, 400),),))
    start = threading.Barrier(4)

    def ask(_: int) -> tuple[str, ...]:
        start.wait()
        return _multipart((1.0, 1.0), [row]).keys

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(ask, range(4))) == [("inv-zone-a",)] * 4
    assert made == [400]


def test_a_kept_outline_answers_as_the_plain_test_with_its_hole() -> None:
    """Unequal sides and a hole, so neither the order of a corner nor a ring is lost."""
    outer = tuple((lat, lon + 40.0) for lat, lon in _long_box(10.0, 0.0, 300))
    hole = _box(10.5, 40.25, 11.0, 41.5)
    rings = (outer, hole)
    exact = tuple(tuple(shapes.exact_point(*corner) for corner in r) for r in rings)
    row = [_zone("inv-zone-a", (rings,))]
    answers = []
    for step in range(9 * 9):
        point = (9.75 + 0.25 * (step // 9), 39.75 + 0.25 * (step % 9))
        held = shapes.point_in_polygon(shapes.exact_point(*point), exact)
        assert _multipart(point, row).keys == (("inv-zone-a",) if held else ())
        answers.append(held)
    assert _multipart((10.75, 41.0), row).state == "no_zone"
    assert True in answers and False in answers


# Invented outlines: equal corners in a row. Rings are (latitude, longitude).
_DOUBLED_TRIANGLE = (((0.0, 0.0), (2.0, 0.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)),)
_CLEAN_TRIANGLE = (((0.0, 0.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)),)
_SQUARE = ((0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0), (0.0, 0.0))
_HOLE = ((1.0, 1.0), (1.0, 3.0), (3.0, 3.0), (3.0, 1.0), (1.0, 1.0))
_HOLE_DOUBLED = ((1.0, 1.0), (1.0, 3.0), (1.0, 3.0), (3.0, 3.0), (3.0, 1.0), (1.0, 1.0))
_TWO_CORNERS = (((0.0, 0.0), (0.0, 0.0), (2.0, 2.0), (0.0, 0.0)),)
_HOLE_TWO_CORNERS = ((1.0, 1.0), (1.0, 1.0), (3.0, 3.0), (1.0, 1.0))


def _held(point: tuple[float, float], rings: object) -> tuple[str, ...]:
    return zone_of_point(point, [_zone("inv-zone-a", rings)]).keys


def test_a_doubled_corner_keeps_the_triangle_answers() -> None:
    """T1: a corner twice in a row gives the answers of the clean triangle."""
    assert _held((1.5, 1.5), _DOUBLED_TRIANGLE) == ()
    assert _held((0.5, 0.5), _DOUBLED_TRIANGLE) == ("inv-zone-a",)
    on_edge = zone_of_point((1.0, 1.0), [_zone("inv-zone-a", _DOUBLED_TRIANGLE)])
    assert on_edge.keys == ("inv-zone-a",)
    assert _held((1.5, 1.5), _CLEAN_TRIANGLE) == ()
    assert _held((0.5, 0.5), _CLEAN_TRIANGLE) == ("inv-zone-a",)
    assert _held((1.0, 1.0), _CLEAN_TRIANGLE) == ("inv-zone-a",)


def test_a_hole_with_a_doubled_corner_stays_a_hole() -> None:
    """T2: the hole is out, its edge is in, the ground around it is in."""
    rings = (_SQUARE, _HOLE_DOUBLED)
    clean = (_SQUARE, _HOLE)
    for outline in (rings, clean):
        assert _held((2.0, 2.0), outline) == ()
        assert _held((1.0, 2.0), outline) == ("inv-zone-a",)
        assert _held((0.5, 0.5), outline) == ("inv-zone-a",)
    parts = (
        (_box(10.0, 10.0, 11.0, 11.0),),
        rings,
    )
    row = [_zone("inv-zone-a", parts)]
    assert _multipart((2.0, 2.0), row).keys == ()
    assert _multipart((1.0, 2.0), row).keys == ("inv-zone-a",)
    assert _multipart((0.5, 0.5), row).keys == ("inv-zone-a",)


def test_a_corner_three_times_and_doubled_at_the_close() -> None:
    """T3: three equal corners, and a doubled close, match the clean outline."""
    thrice = (((0.0, 0.0), (2.0, 0.0), (2.0, 0.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)),)
    closed_twice = ((*_SQUARE, (0.0, 0.0)),)
    assert _held((1.5, 1.5), thrice) == _held((1.5, 1.5), _CLEAN_TRIANGLE) == ()
    assert _held((0.5, 0.5), thrice) == _held((0.5, 0.5), _CLEAN_TRIANGLE)
    assert _held((5.0, 5.0), closed_twice) == _held((5.0, 5.0), (_SQUARE,)) == ()
    assert _held((2.0, 2.0), closed_twice) == _held((2.0, 2.0), (_SQUARE,))


def test_an_outline_closed_twice_is_the_clean_outline() -> None:
    """The close stands twice in a row: in a triangle, whose box is wider, and a hole."""
    triangle = ((*_CLEAN_TRIANGLE[0], _CLEAN_TRIANGLE[0][-1]),)
    assert _held((1.5, 1.5), triangle) == _held((1.5, 1.5), _CLEAN_TRIANGLE) == ()
    assert _held((0.5, 0.5), triangle) == ("inv-zone-a",)
    hole = (_SQUARE, (*_HOLE, _HOLE[-1]))
    assert _held((2.0, 2.0), hole) == _held((2.0, 2.0), (_SQUARE, _HOLE)) == ()
    assert _held((0.5, 0.5), hole) == ("inv-zone-a",)


def test_a_doubled_corner_keeps_overlap_and_a_shared_edge() -> None:
    """T4: overlap keeps both keys; a genuine shared edge stays shared."""
    left = (((0.0, 0.0), (0.0, 2.0), (2.0, 2.0), (2.0, 2.0), (2.0, 0.0), (0.0, 0.0)),)
    right = (((0.0, 1.0), (0.0, 3.0), (2.0, 3.0), (2.0, 1.0), (0.0, 1.0)),)
    overlap = zone_of_point(
        (1.0, 1.5),
        [_zone("inv-zone-a", left), _zone("inv-zone-b", right)],
    )
    assert overlap.keys == ("inv-zone-a", "inv-zone-b")
    assert overlap.shared_edge is False
    triangle = _DOUBLED_TRIANGLE
    neighbour = (((1.2, 1.2), (1.2, 1.8), (1.8, 1.8), (1.8, 1.2), (1.2, 1.2)),)
    boxed = zone_of_point(
        (1.5, 1.5),
        [_zone("inv-zone-a", triangle), _zone("inv-zone-b", neighbour)],
    )
    assert boxed.keys == ("inv-zone-b",)
    assert boxed.shared_edge is False
    east = (((0.0, 2.0), (0.0, 4.0), (2.0, 4.0), (2.0, 2.0), (0.0, 2.0)),)
    shared = zone_of_point(
        (1.0, 2.0),
        [_zone("inv-zone-a", left), _zone("inv-zone-c", east)],
    )
    assert shared.keys == ("inv-zone-a", "inv-zone-c")
    assert shared.shared_edge is True


def test_fewer_than_three_different_corners_refuse() -> None:
    """T5: two different corners, outer or hole, refuse position_invalid."""
    with pytest.raises(ValueError, match="position_invalid") as outer:
        zone_of_point((1.0, 1.0), [_zone("inv-zone-a", _TWO_CORNERS)])
    assert str(outer.value) == "position_invalid"
    with pytest.raises(ValueError, match="position_invalid") as hole:
        zone_of_point(
            (0.5, 0.5),
            [_zone("inv-zone-a", (_SQUARE, _HOLE_TWO_CORNERS))],
        )
    assert str(hole.value) == "position_invalid"
    with pytest.raises(ValueError, match="position_invalid") as checked:
        point_reads.check_outline(_TWO_CORNERS)
    assert str(checked.value) == "position_invalid"
    with pytest.raises(ValueError, match="position_invalid") as checked_hole:
        point_reads.check_outline((_SQUARE, _HOLE_TWO_CORNERS))
    assert str(checked_hole.value) == "position_invalid"


def _long_triangle(corners: int) -> tuple[tuple[float, float], ...]:
    """A triangle whose box holds (1.5, 1.5) and whose inside does not."""
    steps = corners - 3
    base = tuple((0.0, 2.0 * step / steps) for step in range(steps))
    return (*base, (0.0, 2.0), (2.0, 0.0), (0.0, 0.0))


def test_a_long_outline_with_a_doubled_corner_keeps_the_answer() -> None:
    """T6: the kept form of a long outline with a doubled corner."""
    long = _long_triangle(256)
    doubled = (long[0], long[0], *long[1:])
    assert len(doubled) >= 256
    rings = (doubled,)
    point_reads.check_outline(rings)
    assert _held((1.5, 1.5), rings) == ()
    assert _held((0.25, 0.25), rings) == ("inv-zone-a",)
    assert _held((1.5, 1.5), (long,)) == ()
    assert _held((3.0, 3.0), rings) == ()


def test_two_corners_taken_in_turn_are_no_outline() -> None:
    """Two corners in turn, none twice in a row: refused, outer and hole."""
    in_turn = ((1.0, 1.0), (3.0, 3.0), (1.0, 1.0), (3.0, 3.0), (1.0, 1.0))
    for rings in ((in_turn,), (in_turn[:-1],), (_SQUARE, in_turn)):
        with pytest.raises(ValueError, match="position_invalid"):
            point_reads.check_outline(rings)
        with pytest.raises(ValueError, match="position_invalid"):
            zone_of_point((0.5, 0.5), [_zone("inv-zone-a", rings)])


def _outline_corner(value: object, ring_index: int, vertex_index: int, axis: int):
    rings = [list(_box(-3.0, -3.0, 3.0, 3.0)), list(_box(-2.0, -2.0, 2.0, 2.0))]
    vertex = list(rings[ring_index][vertex_index])
    vertex[axis] = value
    rings[ring_index][vertex_index] = tuple(vertex)
    return tuple(tuple(ring) for ring in rings)


def _assert_outline_corner(rings, accepted: bool) -> None:
    if accepted:
        assert point_reads.check_outline(rings) is None
        assert (
            zone_of_point((50.0, 50.0), [_zone("inv-types", rings)]).state == "no_zone"
        )
    else:
        with pytest.raises(ValueError, match=r"^position_invalid$"):
            point_reads.check_outline(rings)
        with pytest.raises(ValueError, match=r"^position_invalid$"):
            zone_of_point((50.0, 50.0), [_zone("inv-types", rings)])


def _assert_outline_type_order(number, order, ring_index, vertex_index, axis) -> None:
    values = (True, False, int(number), Decimal(str(number)), number)
    point_reads._checked_once.cache_clear()
    try:
        for index in order:
            value = values[index]
            rings = _outline_corner(value, ring_index, vertex_index, axis)
            _assert_outline_corner(rings, index in (2, 4))
    finally:
        point_reads._checked_once.cache_clear()


@pytest.mark.parametrize("number", [0.0, 1.0])
@pytest.mark.parametrize(
    "order", [(a, b) for a in range(5) for b in range(5) if a != b]
)
@pytest.mark.parametrize("ring_index,vertex_index", [(0, 0), (0, -1), (1, 0), (1, -1)])
@pytest.mark.parametrize("axis", [0, 1])
def test_outline_corner_types_do_not_depend_on_previous_answers(
    number, order, ring_index, vertex_index, axis
) -> None:
    _assert_outline_type_order(number, order, ring_index, vertex_index, axis)


@given(
    st.sampled_from([0.0, 1.0]),
    st.permutations(range(5)),
    st.integers(0, 1),
    st.integers(0, 3),
    st.integers(0, 1),
)
def test_outline_corner_types_in_generated_orders(
    number, order, ring_index, vertex_index, axis
) -> None:
    _assert_outline_type_order(number, order, ring_index, vertex_index, axis)


def test_an_outline_checks_its_coordinates_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []
    real = point_reads._coord

    def counted(value, low, high):
        calls.append(value)
        return real(value, low, high)

    monkeypatch.setattr(point_reads, "_coord", counted)
    rings = (_long_box(0.0, 0.0, 300),)
    point_reads._checked_once.cache_clear()
    try:
        point_reads.check_outline(rings)
        assert len(calls) == 600
        point_reads.check_outline(rings)
        assert len(calls) == 600
    finally:
        point_reads._checked_once.cache_clear()
