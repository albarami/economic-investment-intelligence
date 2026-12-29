"""Invented one-month counts. No employment or residence identifiers."""

import json
import subprocess
import sys
from collections import Counter
from dataclasses import astuple, fields, replace
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.residence.people import Coverage, PeopleTable, ResidentCount
from eii_custodian.worldgen.zone_stock import (
    StockError,
    StockInputs,
    StockResult,
    WorkerCells,
    WorkerCount,
    balances,
    count_workers,
    zone_stock,
)

FAMILY, LABOUR, INST = HOMES = ("family_housing", "labour_accommodation", "institution")
OFFICE, SHIFT, OUTDOOR = WORK = ("office_worker", "shift_worker", "outdoor_worker")
A, B, C = ZONES = ("north", "south", "west")
ACTIVITIES = {
    ("1", "J"): OFFICE,
    ("1", "F"): OUTDOOR,
    ("2", "J"): SHIFT,
    ("4", "M"): OFFICE,
    ("7", "F"): OUTDOOR,
    ("8", "F"): OUTDOOR,
}


def _job(zone, housing, occupation, n, sector="private"):
    return ResidentCount(zone, housing, "employed", occupation, sector, n)


def _rest(zone, housing, n):
    return ResidentCount(zone, housing, "not_employed_or_student", None, None, n)


def _example():
    counts = (
        _job(A, FAMILY, "1", 9),
        _job(A, FAMILY, "2", 2),
        _job(A, FAMILY, "0", 3, "other"),
        _rest(A, FAMILY, 7),
        _job(A, INST, "2", 3),
        _rest(A, INST, 4),
        _job(A, LABOUR, "8", 6),
        _rest(A, LABOUR, 1),
        _job(B, FAMILY, "1", 2),
        _rest(B, FAMILY, 8),
        _job(B, LABOUR, "2", 5),
        _job(B, LABOUR, "1", 3, "other"),
        _job(C, INST, "4", 6),
        _rest(C, LABOUR, 2),
    )
    return StockInputs(
        zones=ZONES,
        table=PeopleTable(counts, None),
        workers=(
            WorkerCount(A, FAMILY, C, "1", "J", 5),
            WorkerCount(A, FAMILY, B, "2", "J", 2),
            WorkerCount(A, FAMILY, None, "1", "J", 2),
            WorkerCount(A, INST, A, "2", "J", 1),
            WorkerCount(A, LABOUR, B, "8", "F", 4),
            WorkerCount(A, LABOUR, B, "7", "F", 2),
            WorkerCount(B, FAMILY, A, "1", "F", 2),
            WorkerCount(B, LABOUR, A, "2", "J", 3),
            WorkerCount(B, LABOUR, None, "2", "J", 1),
            WorkerCount(C, INST, B, "4", "M", 6),
        ),
        visitors={A: 11, B: 13, C: 17},
        activities=ACTIVITIES.copy(),
    )


def _rows(rows):
    return [astuple(row) for row in rows]


def test_t2_worked():
    # North family 21 = 5 office + 2 shift + 7 resting + 2 unlocated
    # + 3 other + (11 private - 9 recorded). Institution 7 = 1 + 4 + 2.
    # North labour 7 = 4 + 2 fixed outdoors + 1 resting. South family
    # 10 = 2 outdoors + 8 resting. South labour 8 = 3 fixed + 1 unlocated
    # + 3 other + (5 private - 4 recorded). West 8 = 6 office + 2 labour rest.
    data = _example()
    result = zone_stock(data)
    assert _rows(result.stocks) == [
        # Home office, shift, outdoor, resting, students, unused, visitors,
        # then the three job margins. North's resting count is 7 + 4.
        (A, 5, 3, 0, 11, 0, 0, 11, 0, 1, 2),
        (B, 0, 0, 2, 8, 0, 0, 13, 6, 2, 0),
        (C, 6, 0, 0, 0, 0, 0, 17, 5, 0, 0),
    ]
    assert _rows(result.labour) == [(A, B, OUTDOOR, 6), (B, A, SHIFT, 3)]
    assert _rows(result.institutions) == [(A, 5), (B, 0), (C, 6)]
    # Decision 0298 item 1: the sector other is handed to the cube, not left over.
    assert _rows(result.remainder) == [
        (A, FAMILY, "no_work_zone", 2),
        (A, FAMILY, "private_without_record", 2),
        (A, INST, "private_without_record", 2),
        (A, LABOUR, "labour_not_working", 1),
        (B, LABOUR, "no_work_zone", 1),
        (B, LABOUR, "private_without_record", 1),
        (C, LABOUR, "labour_not_working", 2),
    ]
    assert _rows(result.home_zone) == [(A, FAMILY, 3), (B, LABOUR, 3)]
    assert all(type(row.people) is int for row in result.home_zone)
    assert _rows(result.occupations) == [
        (A, "1", 7, 9),
        (A, "2", 3, 5),
        (A, "7", 2, 0),
        (A, "8", 4, 6),
        (B, "1", 2, 2),
        (B, "2", 4, 5),
        (C, "4", 6, 6),
    ]
    assert result.gaps == ("student_split_missing", "nationality_margin_missing")
    pairs = balances(result, data.table)
    assert _rows(pairs) == [
        (A, FAMILY, 21, 21),
        (A, LABOUR, 7, 7),
        (A, INST, 7, 7),
        (B, FAMILY, 10, 10),
        (B, LABOUR, 8, 8),
        (B, INST, 0, 0),
        (C, FAMILY, 0, 0),
        (C, LABOUR, 2, 2),
        (C, INST, 6, 6),
    ]
    for group in (*astuple(result)[:-2], _rows(pairs)):
        for row in group:
            for value in row:
                if type(value) is not str:
                    assert type(value) is Decimal and value.as_tuple().exponent == 0


def test_t2_cells_are_counted_once_and_only_by_zone_and_codes():
    zones = {10: A, 11: A, 20: B}
    first = WorkerCells(10, FAMILY, 20, "1", "J")
    rows = (
        first,
        replace(first, home_cell=11),
        replace(first, job_cell=None),
        replace(first, occupation="2"),
        replace(first, housing=INST),
        replace(first, section="F"),
        WorkerCells(20, LABOUR, 10, "8", "F"),
    )
    counts = count_workers(iter(rows), zones)
    assert counts == (
        WorkerCount(A, FAMILY, None, "1", "J", 1),
        WorkerCount(A, FAMILY, B, "1", "F", 1),
        WorkerCount(A, FAMILY, B, "1", "J", 2),
        WorkerCount(A, FAMILY, B, "2", "J", 1),
        WorkerCount(A, INST, B, "1", "J", 1),
        WorkerCount(B, LABOUR, A, "8", "F", 1),
    )
    assert count_workers(reversed(rows), zones) == counts
    assert [f.name for f in fields(first)] == [
        "home_cell",
        "housing",
        "job_cell",
        "occupation",
        "section",
    ]
    assert [f.name for f in fields(WorkerCount)] == [
        "home_zone",
        "housing",
        "job_zone",
        "occupation",
        "section",
        "people",
    ]
    data = _example()
    result = zone_stock(data)
    assert result.home_zone
    for obj in (
        first,
        *result.home_zone,
        *counts,
        data,
        result,
        *result.remainder,
        *result.institutions,
        *result.occupations,
        *balances(result, data.table),
    ):
        assert str(obj) == repr(obj) == ""
        assert not hasattr(obj, "__dict__")


def test_t2_exact_even_under_low_precision():
    data = _example()
    huge = 10**40 + 7
    counts = (*data.table.counts, _job(A, FAMILY, "9", huge))
    data = replace(
        data, table=PeopleTable(counts, None), visitors={A: 10**12 - 1, B: 0, C: 0}
    )
    with localcontext() as ctx:
        ctx.prec = 1
        result = zone_stock(data)
        assert result.stocks[0].visitors == 10**12 - 1
        assert result.stocks[0].family_not_working == 11
        # Decision 0298 item 1: one row fewer before this one in the remainder.
        assert _rows(result.remainder)[1] == (
            A,
            FAMILY,
            "private_without_record",
            huge + 2,
        )
        assert _rows(balances(result, data.table))[0] == (
            A,
            FAMILY,
            huge + 21,
            huge + 21,
        )


@st.composite
def _worlds(draw):
    zones = ZONES[: draw(st.integers(1, 3))]
    size = st.integers(0, 500)
    cells = []
    workers = []
    for zone in zones:
        for kind in HOMES:
            records = draw(
                st.lists(
                    st.tuples(
                        st.sampled_from((*zones, None)),
                        st.sampled_from(tuple(ACTIVITIES)),
                        size,
                    ),
                    max_size=5,
                )
            )
            private = draw(size)
            for destination, (occupation, section), n in records:
                workers.append(
                    WorkerCount(zone, kind, destination, occupation, section, n)
                )
                private += n
            other, resting = draw(size), draw(size)
            if private:
                cells.append(
                    _job(zone, kind, draw(st.sampled_from(("1", "8"))), private)
                )
            if other:
                cells.append(_job(zone, kind, "0", other, "other"))
            if resting:
                cells.append(_rest(zone, kind, resting))
    return StockInputs(
        zones=zones,
        workers=tuple(workers),
        table=PeopleTable(tuple(cells), None),
        visitors={z: draw(size) for z in zones},
        activities=ACTIVITIES.copy(),
    )


@given(_worlds())
def test_t3_recount(data):
    result = zone_stock(data)
    delivered, left, private, recorded = Counter(), Counter(), Counter(), Counter()
    kept = Counter()
    residents, jobs, fixed, origins, resting = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    for row in data.table.counts:
        home = row.zone, row.housing
        residents[home] += row.people
        if row.sector == "private":
            private[home] += row.people
        elif row.sector == "other":
            # Decision 0298 item 1: the sector other is handed to the cube.
            kept[home] += row.people
        elif row.housing == LABOUR:
            left[*home, "labour_not_working"] += row.people
        else:
            delivered[home] += row.people
            resting[row.zone] += row.people
    for worker in data.workers:
        home = worker.home_zone, worker.housing
        recorded[home] += worker.people
        activity = ACTIVITIES[worker.occupation, worker.section]
        if worker.job_zone is None:
            left[*home, "no_work_zone"] += worker.people
        else:
            delivered[home] += worker.people
            if worker.housing == LABOUR:
                fixed[worker.home_zone, worker.job_zone, activity] += worker.people
            else:
                origins[worker.home_zone, activity] += worker.people
                jobs[worker.job_zone, activity] += worker.people
    for home in residents:
        left[*home, "private_without_record"] = private[home] - recorded[home]
    assert sorted(_rows(result.remainder)) == sorted(
        (*k, v) for k, v in left.items() if v
    )
    assert sorted(_rows(result.home_zone)) == sorted(
        (*k, v) for k, v in kept.items() if v
    )
    assert sorted(_rows(result.labour)) == sorted(
        (*k, v) for k, v in fixed.items() if v
    )
    assert [s.zone for s in result.stocks] == sorted(data.zones)
    assert _rows(result.institutions) == [
        (z, delivered[z, INST]) for z in sorted(data.zones)
    ]
    for s in result.stocks:
        assert s.visitors == data.visitors[s.zone]
        assert s.family_student == s.labour_outdoor_home == 0
        assert s.family_not_working == resting[s.zone]
        for name, activity in zip(("office", "shift", "outdoor"), WORK, strict=True):
            assert getattr(s, "family_" + name) == origins[s.zone, activity]
            assert getattr(s, "jobs_" + name) == jobs[s.zone, activity]
    for name in ("office", "shift", "outdoor"):
        assert sum(getattr(s, "family_" + name) for s in result.stocks) == sum(
            getattr(s, "jobs_" + name) for s in result.stocks
        )
    for row in result.remainder:
        delivered[row.zone, row.housing] += row.people
    for row in result.home_zone:
        delivered[row.home_zone, row.housing] += row.people
    expected = []
    for z in sorted(data.zones):
        for kind in HOMES:
            assert delivered[z, kind] == residents[z, kind]
            expected.append((z, kind, residents[z, kind], residents[z, kind]))
    assert _rows(balances(result, data.table)) == expected


def test_t3_empty_handover_does_not_erase_the_target():
    empty = StockResult((), (), (), (), ())
    table = PeopleTable((_rest(A, FAMILY, 3),), None)
    assert _rows(balances(empty, table)) == [
        (A, FAMILY, 0, 3),
        (A, LABOUR, 0, 0),
        (A, INST, 0, 0),
    ]


def test_t3_balance_reads_the_finished_rows():
    data = _example()
    result = zone_stock(data)
    damaged = replace(
        result,
        stocks=(
            replace(result.stocks[0], family_office=Decimal(4)),
            *result.stocks[1:],
        ),
        labour=result.labour[1:],
        remainder=result.remainder[:-1],
    )
    pairs = _rows(balances(damaged, data.table))
    assert pairs[0] == (A, FAMILY, 20, 21)
    assert pairs[1] == (A, LABOUR, 1, 7)
    assert pairs[7] == (C, LABOUR, 0, 2)
    changed = replace(data.table, counts=data.table.counts[1:])
    assert _rows(balances(result, changed))[0] == (A, FAMILY, 21, 12)


def test_t4_every_activity_in_every_half_hour(tmp_path):
    from custodian.tests.mobility_fixtures import ZONE_A, one_zone_request

    from eii_custodian.mobility import build_presence

    request = one_zone_request(tmp_path)
    workers = (
        WorkerCount(ZONE_A, FAMILY, ZONE_A, "1", "J", 1000),
        WorkerCount(ZONE_A, INST, ZONE_A, "2", "J", 2000),
        WorkerCount(ZONE_A, FAMILY, ZONE_A, "8", "F", 4000),
        WorkerCount(ZONE_A, LABOUR, ZONE_A, "1", "J", 350),
        WorkerCount(ZONE_A, LABOUR, ZONE_A, "2", "J", 500),
        WorkerCount(ZONE_A, LABOUR, ZONE_A, "8", "F", 750),
        WorkerCount(ZONE_A, FAMILY, None, "8", "F", 50),
    )
    cells = (
        _job(ZONE_A, FAMILY, "1", 1000),
        _job(ZONE_A, FAMILY, "8", 4100),
        _job(ZONE_A, INST, "2", 2000),
        _job(ZONE_A, LABOUR, "1", 350),
        _job(ZONE_A, LABOUR, "2", 500),
        _job(ZONE_A, LABOUR, "8", 750),
        _job(ZONE_A, FAMILY, "0", 300, "other"),
        _rest(ZONE_A, LABOUR, 120),
        _rest(ZONE_A, FAMILY, 1600),
        _rest(ZONE_A, INST, 400),
    )
    result = zone_stock(
        StockInputs(
            zones=(ZONE_A,),
            table=PeopleTable(cells, None),
            workers=workers,
            visitors={ZONE_A: 3000},
            activities=ACTIVITIES.copy(),
        )
    )
    cube = build_presence(replace(request, stocks=result.stocks, labour=result.labour))
    observed = Counter()
    for row in cube.half_hours:
        observed[row.day_type, row.season, row.slot, row.activity] += Fraction(
            row.people
        )
    profiles = {
        ("weekday", "regular"),
        ("friday", "regular"),
        ("saturday", "regular"),
        ("weekday", "summer"),
        ("friday", "summer"),
        ("saturday", "summer"),
        ("weekday", "ramadan"),
        ("saturday", "ramadan"),
        ("national_day", "regular"),
        ("match_day", "regular"),
    }
    assert {(day, season) for day, season, _, _ in observed} == profiles
    assert {a for *_, a in observed} == {*WORK, "resident_not_working", "visitor"}
    assert all(0 <= slot < 48 for _, _, slot, _ in observed)
    for day, season in profiles:
        # Only the family and institution flows take the fixture's 10% absence.
        # The fixture's visitor month weights give a flat daily level.
        present = Fraction(9, 10) if season == "summer" else 1
        expected = {
            OFFICE: 1000 * present + 350,
            SHIFT: 2000 * present + 500,
            OUTDOOR: 4000 * present + 750,
            "resident_not_working": 2000 * present,
            "student": 0,
            "visitor": 3000,
        }
        for slot in range(48):
            for activity, people in expected.items():
                assert observed[day, season, slot, activity] == people
    assert result.stocks[0].labour_outdoor_home == 0


def _refused(code, function, *args):
    error = None
    try:
        function(*args)
    except StockError as exc:
        error = exc
    assert error is not None, code
    assert type(error) is StockError
    assert error.args == (code,)
    assert str(error) == code and repr(error) == f"StockError('{code}')"
    assert error.__cause__ is None and error.__context__ is None


def _worker(data, **changes):
    return replace(
        data, workers=(replace(data.workers[0], **changes), *data.workers[1:])
    )


def _resident(data, **changes):
    rows = data.table.counts
    return replace(
        data, table=PeopleTable((replace(rows[0], **changes), *rows[1:]), None)
    )


@pytest.mark.parametrize(
    ("name", "reason", "change"),
    [
        ("shape", "stock_shape", lambda d: replace(d, workers=list(d.workers))),
        ("table", "stock_shape", lambda d: replace(d, table=d.table.counts)),
        (
            "activity_list",
            "stock_shape",
            lambda d: replace(d, activities=list(ACTIVITIES.items())),
        ),
        ("empty", "stock_zones", lambda d: replace(d, zones=())),
        ("repeated_zone", "stock_zones", lambda d: replace(d, zones=(*ZONES, A))),
        ("blank", "stock_zones", lambda d: replace(d, zones=(A, B, " "))),
        (
            "missing_visitors",
            "stock_visitors",
            lambda d: replace(d, visitors={A: 1, B: 2}),
        ),
        (
            "extra_visitors",
            "stock_visitors",
            lambda d: replace(d, visitors=d.visitors | {"away": 1}),
        ),
        ("float", "stock_number", lambda d: _worker(d, people=5.0)),
        ("decimal", "stock_number", lambda d: _resident(d, people=Decimal(9))),
        (
            "truth",
            "stock_number",
            lambda d: replace(d, visitors=d.visitors | {A: True}),
        ),
        ("negative", "stock_number", lambda d: _worker(d, people=-1)),
        ("negative_table", "stock_number", lambda d: _resident(d, people=-1)),
        (
            "negative_visitors",
            "stock_number",
            lambda d: replace(d, visitors=d.visitors | {A: -1}),
        ),
        (
            "limit",
            "stock_limit",
            lambda d: replace(d, visitors=d.visitors | {A: 10**12}),
        ),
        ("table_zone", "stock_zone", lambda d: _resident(d, zone="outside")),
        ("home", "stock_zone", lambda d: _worker(d, home_zone="outside")),
        ("job", "stock_zone", lambda d: _worker(d, job_zone="outside")),
        ("housing", "stock_housing", lambda d: _worker(d, housing="unknown")),
        ("table_housing", "stock_housing", lambda d: _resident(d, housing="unknown")),
        (
            "worker_shape",
            "stock_worker",
            lambda d: replace(d, workers=(astuple(d.workers[0]),)),
        ),
        ("group", "stock_codes", lambda d: _worker(d, occupation="0")),
        ("section", "stock_codes", lambda d: _worker(d, section="JJ")),
        ("after_u", "stock_codes", lambda d: _worker(d, section="V")),
        ("before_a", "stock_codes", lambda d: _worker(d, section="@")),
        (
            "unseen_key",
            "stock_codes",
            lambda d: replace(d, activities=ACTIVITIES | {("7", "Z"): SHIFT}),
        ),
        (
            "bad_key",
            "stock_map",
            lambda d: replace(d, activities=ACTIVITIES | {"8F": SHIFT}),
        ),
        (
            "segment",
            "stock_map",
            lambda d: replace(d, activities=ACTIVITIES | {("2", "J"): "student"}),
        ),
        ("missing", "stock_pair", lambda d: _worker(d, section="A")),
        (
            "resident_shape",
            "stock_resident",
            lambda d: replace(d, table=PeopleTable(((),), None)),
        ),
        ("status", "stock_resident", lambda d: _resident(d, activity="student")),
        ("sector", "stock_resident", lambda d: _resident(d, sector="foreign")),
        ("group_table", "stock_resident", lambda d: _resident(d, occupation=None)),
        (
            "not_working",
            "stock_resident",
            lambda d: _resident(d, activity="not_employed_or_student"),
        ),
        (
            "repeat",
            "stock_repeat",
            lambda d: replace(d, table=PeopleTable(d.table.counts * 2, None)),
        ),
        # The excess is local to north family. The zone has room elsewhere.
        # Omitting two records without a job zone would hide it.
        ("over", "stock_over_table", lambda d: _worker(d, people=8)),
    ],
    ids=lambda value: value if isinstance(value, str) else None,
)
def test_t5_refusal(name, reason, change):
    _refused(reason, zone_stock, change(_example()))


def test_t5_unlocated_pair():
    data = _example()
    workers = (
        *data.workers[:2],
        replace(data.workers[2], section="K"),
        *data.workers[3:],
    )
    _refused("stock_pair", zone_stock, replace(data, workers=workers))


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        ({"home_cell": 3}, "stock_cell"),
        ({"job_cell": 3}, "stock_cell"),
        ({"home_cell": True}, "stock_cell"),
        ({"job_cell": 2.0}, "stock_cell"),
        ({"housing": "unknown"}, "stock_housing"),
        ({"occupation": "invalid"}, "stock_codes"),
        ({"section": "AA"}, "stock_codes"),
        ({"section": "V"}, "stock_codes"),
        ({"section": "@"}, "stock_codes"),
    ],
)
def test_t5_cell(row, reason):
    worker = WorkerCells(1, FAMILY, 2, "1", "F")
    _refused(reason, count_workers, [replace(worker, **row)], {1: A, 2: B})


@pytest.mark.parametrize("zones", [{True: A}, {1: " "}, {1: A, -1: A}, [(1, A)]])
def test_t5_frame(zones):
    _refused(
        "stock_frame", count_workers, [WorkerCells(1, INST, None, "2", "J")], zones
    )


def test_t5_extra_field():
    _refused("stock_cells", count_workers, [(1, FAMILY, 1, "1", "J", "extra")], {1: A})


def test_t5_stream():
    def broken():
        yield WorkerCells(1, FAMILY, 1, "1", "J")
        raise ValueError("outside")

    _refused("stock_stream", count_workers, broken(), {1: A})


def test_t5_no_extended_rows():
    class ExtraWorker(WorkerCount):
        extra = "outside"

    data = _example()
    worker = ExtraWorker(*astuple(data.workers[0]))
    _refused(
        "stock_worker", zone_stock, replace(data, workers=(worker, *data.workers[1:]))
    )


def test_t5_no_extended_cell():
    class ExtraCell(WorkerCells):
        extra = "outside"

    _refused("stock_cells", count_workers, [ExtraCell(1, FAMILY, 1, "1", "J")], {1: A})


def test_t2_coverage_is_never_a_source_of_workers():
    data = _example()
    good = Coverage("muni", 1, 38)
    with_coverage = replace(data, table=replace(data.table, coverage=(good,)))
    assert zone_stock(with_coverage) == zone_stock(data)


def test_t5_coverage():
    data = _example()
    wrong = replace(data.table, coverage=(Coverage("muni", False, 38),))
    _refused("stock_coverage", zone_stock, replace(data, table=wrong))


def test_t5_unrecognised_refusal():
    assert str(StockError("outside")) == "stock_shape"


def _serial(data):
    result = zone_stock(data)
    return json.dumps(
        (astuple(result), _rows(balances(result, data.table))), default=str
    ).encode()


def test_t6_order_and_hash_seed():
    data = _example()
    expected = _serial(data)
    reversed_data = StockInputs(
        zones=data.zones[::-1],
        table=PeopleTable(data.table.counts[::-1], None),
        workers=data.workers[::-1],
        visitors=dict(reversed(data.visitors.items())),
        activities=dict(reversed(data.activities.items())),
    )
    assert _serial(reversed_data) == expected
    for seed in ("37", "91"):
        actual = subprocess.check_output(
            [sys.executable, "-P", __file__],
            env={"PYTHONPATH": "core/src:custodian/src", "PYTHONHASHSEED": seed},
        )
        assert actual == expected


if __name__ == "__main__":
    sys.stdout.buffer.write(_serial(_example()))
