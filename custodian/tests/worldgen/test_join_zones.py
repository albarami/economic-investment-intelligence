"""Cross the real resident, placement, centre, routing, activity and stock programs."""

import json
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256

import pytest
from custodian.tests.worldgen import join_zones as j
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.inputs import _costs
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.travel_times import zone_centres
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.worker_activities import read_worker_activities
from eii_custodian.worldgen.zone_stock import balances, zone_stock


def housing_totals(rows):
    totals = Counter()
    for row in rows:
        totals[row.zone, row.housing] += row.people
    return totals


def assert_housing(rows):
    # 240=120+96+24, 160=96+48+16; country=400.
    assert housing_totals(rows) == {
        (j.ZONE_A, j.FAMILY): 120,
        (j.ZONE_A, j.LABOUR): 96,
        (j.ZONE_A, j.INSTITUTION): 24,
        (j.ZONE_B, j.FAMILY): 96,
        (j.ZONE_B, j.LABOUR): 48,
        (j.ZONE_B, j.INSTITUTION): 16,
    }


def assert_costs(costs):
    # Seconds / 60: 120/60, 420/60, 660/60, 180/60 minutes, in that direction.
    assert {(c.origin_zone, c.destination_zone): c.minutes for c in costs} == {
        (j.ZONE_A, j.ZONE_A): Decimal(2),
        (j.ZONE_A, j.ZONE_B): Decimal(7),
        (j.ZONE_B, j.ZONE_A): Decimal(11),
        (j.ZONE_B, j.ZONE_B): Decimal(3),
    }


def assert_cell_sums(cells):
    # The centres must carry all 240 + 160 placed persons, not prior weights.
    assert {z: sum(c.people for c in cells if c.zone == z) for z in j.ZONES} == {
        j.ZONE_A: 240,
        j.ZONE_B: 160,
    }


def test_case1_whole_crossing(tmp_path):
    run = j.crossing(tmp_path)
    assert_housing(run.table.counts)
    assert_housing(run.placement.counts)
    assert housing_totals(run.placement.counts) == housing_totals(run.table.counts)
    # 120+80=200 unique invented worker rows; reserved within 400, never appended.
    rows = j.workers()
    assert len(rows) == len({token for token, _ in rows}) == 200
    actual = {(r.zone, r.housing, r.cell): r.people for r in run.placement.counts}
    assert all(actual[key] >= n for key, n in j.worker_homes(rows).items())
    assert_cell_sums(run.cells)
    # A: family (20+15,40+45), labour (12+24,36+24), institution (4+3,8+9).
    # Cell persons: 35+36+7=78; 85+60+17=162; B:48+24+8=80 each.
    assert {c.cell: c.people for c in run.cells} == {
        101: 78,
        103: 162,
        102: 80,
        104: 80,
    }
    # A x=(200000*78+200400*162)/240=200270; y similarly=300540 metres.
    assert [(c.zone, c.x_m, c.y_m) for c in zone_centres(run.cells)] == [
        (j.ZONE_A, Fraction(200270), Fraction(300540)),
        (j.ZONE_B, Fraction(202200), Fraction(302400)),
    ]
    assert run.travel.centres == zone_centres(run.cells)
    assert run.request.costs is run.travel.costs
    assert_costs(run.request.costs)
    # The two guest stocks (one per invented municipality) are not residents.
    assert tuple(s.visitors for s in run.request.stocks) == (1, 1)
    assert (
        tuple(replace(s, visitors=Decimal(0)) for s in run.request.stocks)
        == run.stocks.stocks
    )
    assert run.request.labour is run.stocks.labour
    assert_routing_identity(run)
    assert_resident_balance(run)


def assert_routing_identity(run):
    # Cell order is numeric; persons and metre coordinates are worked above.
    # This expectation reads no value back from a producer.
    cells = [
        (101, j.ZONE_A, "200000", "300000", "78"),
        (102, j.ZONE_B, "202000", "302000", "80"),
        (103, j.ZONE_A, "200400", "300800", "162"),
        (104, j.ZONE_B, "202400", "302800", "80"),
    ]
    population_sha256 = sha256(
        json.dumps(cells, separators=(",", ":")).encode()
    ).hexdigest()
    identity = {
        "method": "mobility.travel_times.v1",
        "engine": "pyvalhalla",
        "version": "3.9.1",
        "road_sha256": sha256(b"SYN-roads").hexdigest(),
        "profile": "auto-free-flow-v1",
        "population_sha256": population_sha256,
        "cells": cells,
        "minutes": [
            (j.ZONE_A, j.ZONE_A, "2.000000"),
            (j.ZONE_A, j.ZONE_B, "7.000000"),
            (j.ZONE_B, j.ZONE_A, "11.000000"),
            (j.ZONE_B, j.ZONE_B, "3.000000"),
        ],
    }
    assert (
        run.travel.sha256
        == sha256(
            json.dumps(
                identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()
        ).hexdigest()
    )
    assert run.travel.source.population_sha256 == population_sha256


def assert_resident_balance(run):
    # Family+institution: A 120+24=144, B 96+16=112; labour placements48+24=72.
    # Excluded labour_not_working: A48 + B24 =72; no other remainder.
    assert [(r.zone, r.housing, r.reason, r.people) for r in run.stocks.remainder] == [
        (j.ZONE_A, j.LABOUR, "labour_not_working", Decimal(48)),
        (j.ZONE_B, j.LABOUR, "labour_not_working", Decimal(24)),
    ]
    included = sum(
        s.family_office
        + s.family_shift
        + s.family_outdoor
        + s.family_not_working
        + s.family_student
        + s.labour_outdoor_home
        for s in run.request.stocks
    )
    included += sum(p.count for p in run.request.labour)
    excluded = sum(r.people for r in run.stocks.remainder)
    assert (included, excluded, included + excluded) == (328, 72, 400)
    assert [
        (b.zone, b.housing, b.observed, b.expected)
        for b in balances(run.stocks, run.table)
    ] == [
        (z, h, Decimal(n), Decimal(n))
        for z, counts in ((j.ZONE_A, (120, 96, 24)), (j.ZONE_B, (96, 48, 16)))
        for h, n in zip(j.KINDS, counts, strict=True)
    ]


def test_case2_census_shares_by_zone():
    assert_housing(j.resident_table().counts)


def test_case3_workers_are_already_in_placed_totals():
    table, rows = j.resident_table(), j.workers()
    placement = j.placed(table, rows)
    assert_housing(placement.counts)


def test_case4_housing_overflow_refuses():
    table, rows = j.resident_table(), j.workers()
    # A institution holds24; 12 workers plus13=25 exceeds it by one.
    extra = tuple((f"SYN-extra-{i}", rows[-1][1]) for i in range(13))
    extra = tuple(
        (token, replace(r, home_cell=101, housing=j.INSTITUTION)) for token, r in extra
    )
    with pytest.raises(WorldRefusal, match=r"^placement_workers_exceed$"):
        j.placed(table, (*rows, *extra))


def test_case5_directions_reach_request(tmp_path):
    assert_costs(j.crossing(tmp_path).request.costs)


@pytest.mark.parametrize(
    "fault,word",
    [
        ("unit", "matrix_unit"),
        ("answer_pair", "matrix_columns"),
        ("request_pair", "missing_cost"),
    ],
)
def test_case6_incomplete_or_wrong_unit_refuses(tmp_path, fault, word):
    run = j.crossing(tmp_path)
    answer = j.matrix_answer()
    with pytest.raises(MobilityRefusal, match=f"^{word}$"):
        if fault == "unit":
            j.travel(run.cells, replace(answer, time_unit="hours"))
        elif fault == "answer_pair":
            answer.payload["sources_to_targets"][0].pop()
            j.travel(run.cells, answer)
        else:
            request = replace(run.request, costs=run.request.costs[:-1])
            _costs(request.costs, request.stocks, request.frame, {})


def test_case7_centres_use_placed_cells():
    table, rows = j.resident_table(), j.workers()
    assert_cell_sums(j.population_cells(j.placed(table, rows)))


def test_case8_other_activity_bytes_refuse_first_digest():
    body = j.activity_bytes()
    changed = body.replace(b"office_worker", b"outdoor_worker")
    assert j.activities(changed)["1", "A"] == "outdoor_worker"
    with pytest.raises(WorldRefusal, match=r"^activity_digest$"):
        read_worker_activities(
            changed, sha256(body).hexdigest(), j.ISIC, status="PROPOSED"
        )


def test_case8_read_activities_reach_stocks(tmp_path):
    table, rows = j.resident_table(), j.workers()
    mapping = j.activity_table(tmp_path)
    result = zone_stock(j.stock_inputs(table, rows, mapping))
    assert {(r.occupation, r.section) for _, r in rows} <= mapping.keys()
    # A 60 family+12 institutional office; B48+8 shift; labour48 office+24 shift.
    assert [(s.family_office, s.family_shift) for s in result.stocks] == [
        (72, 0),
        (0, 56),
    ]
    assert [(p.activity, p.count) for p in result.labour] == [
        ("office_worker", 48),
        ("shift_worker", 24),
    ]


def test_case9_one_worker_twice_is_red_in_sum():
    rows = j.workers()
    # count_workers has no identity: the caller's once-only input is checked here.
    assert len({token for token, _ in rows}) == len(rows) == 200
    assert (
        sum(
            r.people
            for r in j.stock_inputs(
                j.resident_table(), rows, j.activities(j.activity_bytes())
            ).workers
        )
        == 200
    )


def test_case10_two_runs_same_bytes(tmp_path):
    first, second = j.crossing(tmp_path), j.crossing(tmp_path)
    assert (
        j.serial(first.travel.centres),
        j.serial(first.travel.costs),
        j.serial(first.stocks.stocks),
    ) == (
        j.serial(second.travel.centres),
        j.serial(second.travel.costs),
        j.serial(second.stocks.stocks),
    )


@settings(deadline=None)
@given(st.permutations(tuple(j.OWNERS)), st.integers(min_value=1, max_value=9))
def test_placed_cells_conserve_under_order_and_weight_changes(order, weight):
    table, rows = j.resident_table(), j.workers()
    base = j.weights(tuple((j.OWNERS[c], c, weight if c == 101 else 1) for c in order))
    placed = j.place_residents(
        table, base, {j.ZONE_A: (101, 103), j.ZONE_B: (102, 104)}, j.worker_homes(rows)
    )
    assert_housing(placed.counts)
    assert_cell_sums(j.population_cells(placed))
