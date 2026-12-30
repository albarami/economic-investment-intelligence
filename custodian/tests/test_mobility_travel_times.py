"""Invented cells and verbose matrix answers for the movement generator."""

from dataclasses import replace
from decimal import ROUND_UP, Decimal, localcontext
from fractions import Fraction
from itertools import permutations
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_B,
    CELL_C,
    FLOW_C,
    ZONE_A,
    ZONE_B,
    ZONE_C,
    sharp_request,
    two_zone_request,
    write_events,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st
from rasterio.warp import transform

from eii_custodian.mobility.cube import gravity
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import MobilityRefusal, TravelCost
from eii_custodian.mobility.travel_times import (
    MatrixAnswer,
    PopulationCell,
    RoutingSource,
    build_travel_times,
    matrix_question,
    within_zone_cost,
    zone_centres,
)

SOURCE = RoutingSource("pyvalhalla", "3.9.1", "a" * 64, "auto-free-flow-v1", "b" * 64)


def _cell(key, zone, x, y, people):
    return PopulationCell(key, zone, Decimal(x), Decimal(y), Decimal(people))


CELLS = (
    _cell(103, ZONE_C, 208000, 308000, 0),
    _cell(104, ZONE_A, 200100, 300200, 3),
    _cell(102, ZONE_B, 202000, 302000, 2),
    _cell(101, ZONE_A, 199700, 299400, 1),
    _cell(107, ZONE_B, 201000, 301000, 0),
    _cell(106, ZONE_C, 206000, 304000, 0),
    _cell(105, ZONE_B, 205000, 303500, 1),
)
SECONDS = ((0, 60, 482), (421, 30, 90), (120, 546, 45))


def _answer(times=SECONDS, unit="seconds"):
    rows = [
        [
            {"from_index": i, "to_index": j, "time": value, "distance": 2.75}
            for j, value in enumerate(row)
        ]
        for i, row in enumerate(times)
    ]
    return MatrixAnswer(unit, {"units": "kilometers", "sources_to_targets": rows})


def _build(*, cells=CELLS, source=SOURCE, size=3, matrix=None):
    return build_travel_times(
        cells,
        source=source,
        block_size=size,
        matrix=matrix if matrix is not None else lambda question: _answer(),
    )


def test_t2_centres_question_and_minutes_by_hand():
    questions = []

    def matrix(question):
        questions.append(question)
        return _answer()

    result = _build(matrix=matrix)
    centres = result.centres
    assert [(c.zone, c.x_m, c.y_m) for c in centres] == [
        (ZONE_A, 200000, 300000),
        (ZONE_B, 203000, 302500),
        (ZONE_C, 207000, 306000),
    ]
    assert result.unweighted_zones == (ZONE_C,)
    points = [{"lon": c.lon, "lat": c.lat} for c in centres]
    # Independently project the actual routing points back to the hand-worked grid.
    x, y = transform(
        "EPSG:4326", "EPSG:2932", [c.lon for c in centres], [c.lat for c in centres]
    )
    assert x == pytest.approx([200000, 203000, 207000], abs=0.001)
    assert y == pytest.approx([300000, 302500, 306000], abs=0.001)
    assert questions == [
        {
            "sources": points,
            "targets": points,
            "costing": "auto",
            "costing_options": {"auto": {"speed_types": []}},
            "units": "kilometers",
            "verbose": True,
        }
    ]
    assert matrix_question(centres, centres) == questions[0]
    assert result.costs == (
        TravelCost(ZONE_A, ZONE_A, Decimal("0.000000")),
        TravelCost(ZONE_A, ZONE_B, Decimal("1.000000")),
        TravelCost(ZONE_A, ZONE_C, Decimal("8.033333")),
        TravelCost(ZONE_B, ZONE_A, Decimal("7.016667")),
        TravelCost(ZONE_B, ZONE_B, Decimal("0.500000")),
        TravelCost(ZONE_B, ZONE_C, Decimal("1.500000")),
        TravelCost(ZONE_C, ZONE_A, Decimal("2.000000")),
        TravelCost(ZONE_C, ZONE_B, Decimal("9.100000")),
        TravelCost(ZONE_C, ZONE_C, Decimal("0.750000")),
    )
    assert within_zone_cost(ZONE_B, Decimal("0.5")) == result.costs[4]


@pytest.mark.parametrize(
    ("unit", "value", "expected"),
    [
        ("seconds", 1, "0.016667"),
        ("seconds", Decimal("0.000030"), "0.000000"),
        ("seconds", Decimal("0.000090"), "0.000002"),
        ("seconds", Decimal("0.00003000000000000000000000000001"), "0.000001"),
        ("minutes", 2.125, "2.125000"),
        ("minutes", -0.0, "0.000000"),
        ("minutes", Decimal("0.1234565"), "0.123456"),
        ("minutes", Decimal("0.1234575"), "0.123458"),
    ],
)
def test_t2_round_once_independent_of_context(unit, value, expected):
    with localcontext() as ctx:
        ctx.prec = 3
        ctx.rounding = ROUND_UP
        result = _build(
            cells=CELLS[:1], matrix=lambda question: _answer([[value]], unit)
        )
    assert str(result.costs[0].minutes) == expected


@settings(deadline=None)
@given(st.integers(0, 10**12), st.sampled_from(["minutes", "seconds"]))
def test_t2_fraction_oracle(ticks, unit):
    amount = Decimal(ticks).scaleb(-8)
    exact = Fraction(amount) / (60 if unit == "seconds" else 1)
    result = _build(cells=CELLS[:1], matrix=lambda q: _answer([[amount]], unit))
    assert result.costs[0].minutes == round(exact, 6)


@settings(deadline=None)
@given(
    st.integers(1, 2000),
    st.integers(1, 2000),
    st.integers(0, 5000),
    st.integers(1, 5000),
    st.integers(1, 5000),
)
def test_t3_centre_in_box_moves_towards_gain_in_every_order(dx, dy, a, b, gain):
    left = _cell(1, ZONE_A, 200000, 300000, a)
    right = _cell(2, ZONE_A, 200000 + dx, 300000 + dy, b)
    middle = _cell(3, ZONE_A, "200000.1", "300000.1", "0.00000000000000000000000001")
    (centre,) = zone_centres((left, middle, right))
    assert left.x_m <= centre.x_m <= right.x_m
    assert left.y_m <= centre.y_m <= right.y_m
    for order in permutations((left, middle, right)):
        assert zone_centres(order) == (centre,)
    (moved,) = zone_centres((replace(left, people=Decimal(a + gain)), middle, right))
    assert left.x_m <= moved.x_m < centre.x_m
    assert left.y_m <= moved.y_m < centre.y_m
    x, y = Fraction(left.x_m), Fraction(left.y_m)
    assert (moved.x_m - x) * (centre.y_m - y) == (moved.y_m - y) * (centre.x_m - x)
    assert centre.x_m > left.x_m


@settings(deadline=None)
@given(st.integers(1, 9), st.integers(1, 12))
@example(5, 2)
@example(3, 1)
def test_t3_any_block_size_matches_one_block(count, size):
    cells = tuple(
        _cell(i, f"zone-{i}", 200000 + i, 300000 + i, i) for i in range(count)
    )
    centres = zone_centres(cells)
    index = {(c.lon, c.lat): i for i, c in enumerate(centres)}
    asked = []

    def positions(points):
        return tuple(index[p["lon"], p["lat"]] for p in points)

    def matrix(question):
        origins = positions(question["sources"])
        destinations = positions(question["targets"])
        asked.append((origins, destinations))
        return _answer([[100 * i + j for j in destinations] for i in origins])

    single = _build(cells=cells, size=count, matrix=matrix)
    assert len(single.costs) == count * count
    asked.clear()
    blocked = _build(cells=cells[::-1], size=size, matrix=matrix)
    chunks = [tuple(range(i, min(i + size, count))) for i in range(0, count, size)]
    assert asked == [(a, b) for a in chunks for b in chunks]
    assert blocked == single


def _refusal(reason, build):
    error = None
    try:
        build()
    except Exception as caught:
        error = caught
    assert type(error) is MobilityRefusal
    assert error.reason == reason
    assert error.args == (reason,)
    assert str(error) == reason
    assert repr(error) == f"MobilityRefusal('{reason}')"
    assert error.__cause__ is error.__context__ is None


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda a: a.payload, "matrix_answer"),
        (lambda a: replace(a, time_unit=None), "matrix_unit"),
        (lambda a: replace(a, time_unit="milliseconds"), "matrix_unit"),
        (lambda a: replace(a, time_unit=["seconds"]), "matrix_unit"),
        (lambda a: replace(a, payload=[]), "matrix_payload"),
    ],
    ids=["bare", "missing_unit", "wrong_unit", "unit_list", "bad_payload"],
)
def test_t4_envelope(change, reason):
    answer = change(_answer())
    _refusal(reason, lambda: _build(matrix=lambda question: answer))


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("distance_unit", "matrix_payload"),
        ("missing_rows", "matrix_rows"),
        ("rows_object", "matrix_rows"),
        ("few_rows", "matrix_rows"),
        ("many_rows", "matrix_rows"),
        ("row_object", "matrix_columns"),
        ("few_columns", "matrix_columns"),
        ("many_columns", "matrix_columns"),
        ("entry", "matrix_entry"),
        ("null_entry", "matrix_unreachable"),
    ],
)
def test_t4_shape(change, reason):
    answer = _answer()
    body = answer.payload
    rows = body["sources_to_targets"]
    match change:
        case "distance_unit":
            body["units"] = "miles"
        case "missing_rows":
            del body["sources_to_targets"]
        case "rows_object":
            body["sources_to_targets"] = {}
        case "few_rows":
            rows.pop()
        case "many_rows":
            rows.append(rows[0])
        case "row_object":
            rows[0] = {}
        case "few_columns":
            rows[0].pop()
        case "many_columns":
            rows[0].append(rows[0][1])
        case "entry":
            rows[0][1] = ZONE_A
        case "null_entry":
            rows[0][1] = None
        case _:
            pytest.fail("unknown corruption")
    _refusal(reason, lambda: _build(matrix=lambda question: answer))


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("time", None, "matrix_unreachable"),
        ("distance", None, "matrix_unreachable"),
        ("time", ..., "matrix_entry"),
        ("from_index", ..., "matrix_pair"),
        ("to_index", ..., "matrix_pair"),
        ("from_index", 3, "matrix_pair"),
        ("to_index", 3, "matrix_pair"),
        ("to_index", -1, "matrix_pair"),
        ("from_index", False, "matrix_pair"),
        ("to_index", True, "matrix_pair"),
        ("from_index", 1, "matrix_pair"),
        ("to_index", 0, "matrix_duplicate"),
    ],
)
def test_t4_pair(field, value, reason):
    answer = _answer()
    entry = answer.payload["sources_to_targets"][0][1]
    if value is ...:
        del entry[field]
    else:
        entry[field] = value
    _refusal(reason, lambda: _build(matrix=lambda question: answer))


@pytest.mark.parametrize(
    "value",
    [
        -1,
        -1e-8,
        True,
        "482",
        [],
        float("nan"),
        float("inf"),
        Decimal("sNaN"),
        Decimal("-Infinity"),
        Decimal("1e999999999"),
        10**100,
        Decimal("59999999999999.99999"),
    ],
)
def test_t4_bad_number_even_on_diagonal(value):
    answer = _answer()
    answer.payload["sources_to_targets"][2][2]["time"] = value
    _refusal("matrix_time", lambda: _build(matrix=lambda question: answer))


def test_t4_source_type():
    class OtherSource(RoutingSource):
        pass

    source = OtherSource(
        SOURCE.engine,
        SOURCE.version,
        SOURCE.road_sha256,
        SOURCE.profile,
        SOURCE.population_sha256,
    )
    _refusal("person_row", lambda: _build(source=source))


def test_t4_distance_unit_type():
    class OtherUnit(str):
        pass

    answer = _answer()
    answer.payload["units"] = OtherUnit("kilometers")
    _refusal("matrix_payload", lambda: _build(matrix=lambda question: answer))


def test_t4_columns_use_explicit_target_indices():
    answer = _answer()
    for row in answer.payload["sources_to_targets"]:
        row.reverse()
    assert _build(matrix=lambda question: answer) == _build()


def test_t4_foreign_index_in_short_last_block():
    def matrix(question):
        targets = question["targets"]
        answer = _answer([[15] * len(targets) for _ in question["sources"]])
        if len(targets) == 1:
            answer.payload["sources_to_targets"][0][0]["to_index"] = 1
        return answer

    _refusal("matrix_pair", lambda: _build(size=2, matrix=matrix))


def test_t4_engine_failure_is_closed():
    def broken(question):
        raise RuntimeError(f"{ZONE_B} 482 {question}")

    _refusal("matrix_engine", lambda: _build(matrix=broken))


@pytest.mark.parametrize("fault", ["exception", "nonfinite", "outside"])
def test_t4_projection_failure_is_closed(monkeypatch, fault):
    def broken(*args):
        if fault == "exception":
            raise ValueError(f"{ZONE_A} 482 {args}")
        return [float("nan") if fault == "nonfinite" else 181.0] * 3, [25.0] * 3

    monkeypatch.setattr("rasterio.warp.transform", broken)
    _refusal("centre_projection", _build)


@pytest.mark.parametrize("size", [True, 0, -1, 1.5])
def test_t4_block_size(size):
    _refusal("matrix_block", lambda: _build(size=size))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("engine", "foreign"),
        ("version", "3.9.2"),
        ("profile", "auto-live-v1"),
        ("profile", "auto-free-flow-v1-extra"),
        ("road_sha256", "a" * 63),
        ("population_sha256", "g" * 64),
    ],
)
def test_t4_source(field, value):
    _refusal("routing_source", lambda: _build(source=replace(SOURCE, **{field: value})))


@pytest.mark.parametrize(
    ("cells", "reason"),
    [
        ((), "missing_cells"),
        (list(CELLS), "input_shape"),
        ((object(),), "person_row"),
        ((*CELLS, CELLS[0]), "repeated_row"),
        ((replace(CELLS[0], people=Decimal(-1)), *CELLS[1:]), "negative_count"),
        ((replace(CELLS[0], people=False), *CELLS[1:]), "negative_count"),
        ((replace(CELLS[0], x_m=Decimal("NaN")), *CELLS[1:]), "negative_count"),
        ((replace(CELLS[0], zone=""), *CELLS[1:]), "input_shape"),
    ],
)
def test_t4_cell_admission(cells, reason):
    _refusal(reason, lambda: _build(cells=cells))


def test_t5_directed_gravity(tmp_path: Path):
    request = sharp_request(tmp_path)
    costs = admit_inputs(replace(request, costs=_build().costs)).costs
    assert costs[ZONE_A, ZONE_B] == Decimal(1)
    assert costs[ZONE_B, ZONE_A] == Decimal("7.016667")
    # Equal margins and a short clockwise cycle allow directed flows to differ.
    margins = {zone: Decimal(4000) for zone in (ZONE_A, ZONE_B, ZONE_C)}
    trips = gravity(margins, margins, costs, request.calibration.work_beta)
    assert trips[ZONE_A, ZONE_B] > trips[ZONE_B, ZONE_A]
    assert trips[ZONE_B, ZONE_C] > trips[ZONE_C, ZONE_B]
    assert trips[ZONE_C, ZONE_A] > trips[ZONE_A, ZONE_C]


def test_t6_model_door_including_event_only_zone(tmp_path: Path):
    request = two_zone_request(tmp_path)
    event = replace(request.frame[1], cell=CELL_C, flow_cell=FLOW_C, zone=ZONE_C)
    request = replace(request, frame=(*request.frame, event), costs=_build().costs)

    write_events(
        request.events_path,
        {"national_day": [CELL_C], "match_day": [CELL_B], "ramadan_day": [CELL_B]},
    )
    assert admit_inputs(request).costs == {
        (c.origin_zone, c.destination_zone): c.minutes for c in request.costs
    }
    for pair in ((ZONE_A, ZONE_C), (ZONE_A, ZONE_A), (ZONE_B, ZONE_A)):
        kept = tuple(
            c for c in request.costs if (c.origin_zone, c.destination_zone) != pair
        )
        assert len(kept) == len(request.costs) - 1
        _refusal(
            "missing_cost", lambda kept=kept: admit_inputs(replace(request, costs=kept))
        )


def test_t7_binding_and_printed_form():
    result = _build()
    assert result == _build()
    assert result.sha256 == _build(cells=CELLS[::-1]).sha256
    assert len(bytes.fromhex(result.sha256)) == 32
    assert result.source == SOURCE
    for source in (
        replace(SOURCE, road_sha256="c" * 64),
        replace(SOURCE, profile="auto-free-flow-v2"),
        replace(SOURCE, population_sha256="d" * 64),
    ):
        changed = _build(source=source)
        assert changed.costs == result.costs
        assert changed.source == source
        assert changed.sha256 != result.sha256
    changed_cells = (replace(CELLS[0], people=Decimal(1)), *CELLS[1:])
    assert _build(cells=changed_cells).sha256 != result.sha256
    other = _answer()
    other.payload["sources_to_targets"][2][1]["time"] = 540
    assert _build(matrix=lambda question: other).sha256 != result.sha256
    for value in (result, *result.centres, *CELLS, SOURCE, other):
        for shown in (str(value), repr(value)):
            assert shown == f"{type(value).__name__}()"
            assert ZONE_A not in shown and ZONE_C not in shown
            assert "200000" not in shown and "8.033333" not in shown
            assert "sources_to_targets" not in shown
