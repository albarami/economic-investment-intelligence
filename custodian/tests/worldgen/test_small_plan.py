"""Invented target plans; worked counts are independent of the allocator."""

from collections import Counter
from copy import deepcopy
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from custodian.tests.worldgen.test_people_table import _example, _homes
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen import small_plan as planner
from eii_custodian.worldgen.calibration.values import (
    CalibrationTable,
    CompanyCell,
    DeclaredFormat,
    WorkforceCell,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import (
    _band,
    _bands,
    build_december_stock,
    validate_stock,
)
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.people import people_table


def _table(counts=(8001, 7999, 8000), minimum=1):
    return CalibrationTable(
        companies=(CompanyCell("A", "national", "s01_09", 2, 1),),
        workforce=tuple(
            WorkforceCell(str(i), "A", "s01_09", n, Decimal(14), i)
            for i, n in enumerate(counts, 1)
        ),
        sha256={"companies.csv": "b" * 64, "workforce.csv": "c" * 64},
        declared_format=DeclaredFormat(1, minimum, Decimal(7), "a" * 64),
        sections=("A", "B"),
    )


def _people():
    # Existing people fixture supplies every weight and setting. Only targets
    # grow here: 1000+600 residents and 600+400 employed, with matching homes.
    return replace(
        _example(),
        residents={"B": 600, "A": 1000},
        employed={"B": 400, "A": 600},
        capacities={"B": _homes(200, 200, 200), "A": _homes(600, 400, 0)},
    )


def _counts(plan):
    return {c.row: c.employees for c in plan.table.workforce}


def _refusal(table, people, factor, code):
    # Also prove caller exception state cannot disclose its sentinel.
    try:
        raise ValueError("SYN-sentinel-name-7654321")
    except ValueError:
        with pytest.raises(Exception) as caught:
            planner.small_plan(table, people, factor)
    error = caught.value
    assert type(error) is WorldRefusal
    assert error.args == (code,)
    assert str(error) == code
    assert error.__cause__ is error.__context__ is None
    assert not vars(error)
    assert "SYN-sentinel" not in repr(error)
    return error


def test_1_jobs_and_half_up():
    # 24000/100=240. Shares 80.01,79.99,80 give 80,80,80;
    # rounding each cell would instead fail on 8050,8050,7900 below.
    plan = planner.small_plan(_table(), _people(), Fraction(1, 100))
    assert _counts(plan) == {1: 80, 2: 80, 3: 80}
    # 80.5,80.5,79: one remainder, first key wins -> 81,80,79.
    plan = planner.small_plan(_table((8050, 8050, 7900)), _people(), Fraction(1, 100))
    assert _counts(plan) == {1: 81, 2: 80, 3: 79}
    # 250/100=2.5 rounds up once, so a single cell gets 3.
    plan = planner.small_plan(_table((250,)), _people(), Fraction(1, 100))
    assert _counts(plan) == {1: 3}


def test_2_minimum_and_lost_cells():
    # 200+400+400+0 ->10; exact 2,4,4,0, minimum3 removes row1;
    # remaining positive mass 4:4 ->5:5. Original zero is never reported.
    plan = planner.small_plan(
        _table((200, 400, 400, 0), 3), _people(), Fraction(1, 100)
    )
    assert _counts(plan) == {2: 5, 3: 5}
    assert plan.lost_rows == (1,)
    _refusal(_table((200, 200), 3), _people(), Fraction(1, 100), "SMALL_CAPACITY")


def test_3_ties_use_keys_not_input_order():
    # 500/100=5; two shares 2.5; occupation1 wins over occupation2.
    table = _table((250, 250))
    for workforce in (table.workforce, tuple(reversed(table.workforce))):
        plan = planner.small_plan(
            replace(table, workforce=workforce), _people(), Fraction(1, 100)
        )
        assert _counts(plan) == {1: 3, 2: 2}
        assert tuple(c.row for c in plan.table.workforce) == tuple(
            c.row for c in workforce
        )


def test_4_preserves_every_non_target_field():
    table = _table()
    plan = planner.small_plan(table, _people(), Fraction(1, 100))
    for old, new in zip(table.workforce, plan.table.workforce, strict=True):
        for field in fields(old):
            if field.name != "employees":
                assert getattr(new, field.name) is getattr(old, field.name)
    for name in ("companies", "sha256", "declared_format", "sections"):
        assert getattr(plan.table, name) is getattr(table, name)
    with pytest.raises(FrozenInstanceError):
        plan.table = table


def test_5_residents_housing_and_employed():
    # 1600/100=16 split 10:6. A homes6:4:0; B2:2:2.
    plan = planner.small_plan(_table(), _people(), Fraction(1, 100))
    assert plan.people.residents == {"A": 10, "B": 6}
    assert plan.people.employed == {"A": 6, "B": 4}
    assert plan.people.capacities == {"A": _homes(6, 4, 0), "B": _homes(2, 2, 2)}
    # Seven residents at half ->4, A4:B3 ->16/7:12/7 ->2:2.
    # A capacities2:1:1 ->1,.5,.5; labour wins the KINDS tie.
    # Independent capacity scaling would yield1,1,1: three instead of two.
    data = replace(
        _people(),
        residents={"B": 3, "A": 4},
        employed={"B": 1, "A": 1},
        capacities={"B": _homes(1, 1, 1), "A": _homes(2, 1, 1)},
    )
    small = planner.small_plan(_table(), data, Fraction(1, 2)).people
    assert small.residents == {"A": 2, "B": 2}
    assert small.capacities == {"A": _homes(1, 1, 0), "B": _homes(1, 1, 0)}
    assert small.employed == {"A": 1, "B": 0}
    for key, total in small.residents.items():
        assert sum(small.capacities[key].values()) == total
    # Original rates are valid: residents A1:B1 -> at half 1:0;
    # employed A0:B1 -> at half 0:1, exceeding B's new zero residents.
    bounded = replace(
        data,
        residents={"A": 1, "B": 1},
        employed={"A": 0, "B": 1},
        capacities={"A": _homes(1, 0, 0), "B": _homes(1, 0, 0)},
    )
    _refusal(_table(), bounded, Fraction(1, 2), "SMALL_CAPACITY")


def test_6_one_is_identity_without_allocators(monkeypatch):
    table, people = _table(), _people()

    def forbidden(*args, **kwargs):
        pytest.fail("identity called an allocator")

    for name in ("small_total", "split_cells", "split_whole"):
        monkeypatch.setattr(planner, name, forbidden, raising=False)
    plan = planner.small_plan(table, people, Fraction(1))
    assert plan.table is table and plan.people is people
    assert plan.lost_rows == ()


@pytest.mark.parametrize(
    "factor", [0.01, True, "1/100", Fraction(0), Fraction(-1), Fraction(2), 1]
)
def test_6_invalid_factors(factor):
    _refusal(_table(), _people(), factor, "RECORD_SCALE")


def test_7_weights_settings_coverage_and_inputs():
    table, people = _table(), _people()
    before = deepcopy((table, people))
    plan = planner.small_plan(table, people, Fraction(1, 100))
    for field in fields(people):
        if field.name not in ("residents", "employed", "capacities", "covered"):
            assert getattr(plan.people, field.name) is getattr(people, field.name)
    assert plan.people.covered is None
    assert (table, people) == before
    zero = replace(people, employed={"A": 0, "B": 0})
    assert planner.small_plan(table, zero, Fraction(1, 100)).people.employed == {
        "A": 0,
        "B": 0,
    }


def test_8_existing_consumers(tmp_path):
    registers, table, parameters, mapping, groups, lineage = stock_inputs(tmp_path)
    # Full invented stock 30+30+10=70, at 1/10 ->3+3+1=7.
    table = replace(
        table,
        workforce=tuple(
            replace(c, employees=c.employees * 10) for c in table.workforce
        ),
    )
    plan = planner.small_plan(table, _people(), Fraction(1, 10))
    result = build_december_stock(
        registers,
        plan.table,
        parameters,
        mapping,
        groups,
        lineage,
        seed="SYN-small-plan",
        destination=tmp_path / "out",
        input_record=stock_record(plan.table),
    )
    assert len(result.stock) == 7
    assert Counter(row["occupation_group"] for row in result.stock) == {
        "1": 3,
        "2": 3,
        "3": 1,
    }
    validate_stock(
        result.stock,
        {r["establishment_id"]: r["registration_number"] for r in result.stock},
    )
    counts = Counter(r["establishment_id"] for r in result.stock)
    targets = {r["person_id"]: r for r in result.targets}
    for row in result.stock:
        assert targets[row["person_id"]]["size_band"] == _band(
            counts[row["establishment_id"]], _bands(mapping)
        )
    residents, employed = Counter(), Counter()
    for row in people_table(plan.people).counts:
        municipality = plan.people.zones[row.zone]
        residents[municipality] += row.people
        if row.activity == "employed":
            employed[municipality] += row.people
    assert residents == {"A": 100, "B": 60}
    assert employed == {"A": 60, "B": 40}


def test_9_silent_result_and_duplicate():
    table = _table((7654321,))
    cell = replace(table.workforce[0], activity="SYN-sentinel-name")
    table = replace(table, workforce=(cell,))
    # Every people margin and weight also carries the invented sentinels.
    # Keys are renamed consistently; no source is opened and no row is drawn.
    data = _people()
    suffix = "-SYN-sentinel-name-7654321"

    people = replace(
        data,
        zones={z + suffix: m + suffix for z, m in data.zones.items()},
        population_2020=dict.fromkeys((z + suffix for z in data.zones), 7654321),
        electricity_2021=dict.fromkeys((z + suffix for z in data.zones), 7654321),
        electricity_2025=dict.fromkeys((z + suffix for z in data.zones), 7654321),
        exponent="0.7654321",
        residents=dict.fromkeys((m + suffix for m in data.residents), 7654321),
        employed=dict.fromkeys((m + suffix for m in data.employed), 7654321),
        capacities={m + suffix: _homes(7654321, 0, 0) for m in data.capacities},
        labour_weights=dict.fromkeys((z + suffix for z in data.zones), 7654321),
        occupations_2020={
            z + suffix: dict.fromkeys(v, 0) | {"1": 7654321}
            for z, v in data.occupations_2020.items()
        },
        sectors_2020={
            z + suffix: {"private": 7654321, "other": 0} for z in data.sectors_2020
        },
        covered=dict.fromkeys((m + suffix for m in data.residents), 7654321),
    )
    plan = planner.small_plan(table, people, Fraction(1, 100))
    assert repr(plan) == str(plan) == "SmallPlan()"
    duplicate = replace(table, workforce=(cell, replace(cell, row=2)))
    _refusal(duplicate, people, Fraction(1, 100), "SMALL_SHAPE")


@pytest.mark.parametrize(
    "case",
    [
        "map",
        "key",
        "jobs",
        "residents",
        "employed",
        "homes",
        "cell_key",
        "salary",
        "municipalities",
        "homes_total",
        "kinds",
    ],
)
def test_shape_refusals(case):
    table, people = _table(), _people()
    if case == "map":
        people = replace(people, residents=[])
    elif case == "key":
        people = replace(people, residents={1: 1000, "B": 600})
    elif case == "jobs":
        table = replace(table, workforce=(replace(table.workforce[0], employees=True),))
    elif case == "residents":
        people = replace(people, residents={"A": -1, "B": 600})
    elif case == "employed":
        people = replace(people, employed={"A": "SYN-sentinel-name-7654321", "B": 400})
    elif case == "homes":
        people = replace(
            people, capacities=people.capacities | {"A": _homes(0.5, 400, 0)}
        )
    elif case == "homes_total":
        # 999 homes for 1000 residents: a wrong full world is not made to fit.
        people = replace(
            people, capacities=people.capacities | {"A": _homes(599, 400, 0)}
        )
    elif case == "cell_key":
        table = replace(
            table, workforce=(replace(table.workforce[0], activity=7654321),)
        )
    elif case == "salary":
        table = replace(
            table,
            workforce=(replace(table.workforce[0], salary_level_qar=Decimal("NaN")),),
        )
    elif case == "municipalities":
        people = replace(people, capacities={"A": people.capacities["A"]})
    else:
        people = replace(
            people, capacities=people.capacities | {"A": {"family_housing": 1000}}
        )
    _refusal(table, people, Fraction(1, 100), "SMALL_SHAPE")


@pytest.mark.parametrize("target", ["jobs", "residents", "employed"])
def test_required_empty(target):
    table, people = _table(), _people()
    if target == "jobs":
        table = _table((1,))
    elif target == "residents":
        people = replace(people, residents={"A": 1, "B": 0})
    else:
        people = replace(people, employed={"A": 1, "B": 0})
    _refusal(table, people, Fraction(1, 100), "SMALL_EMPTY")


@given(st.lists(st.integers(min_value=100, max_value=10000), min_size=1, max_size=8))
def test_generated_conservation_and_order(counts):
    table, people = _table(counts), _people()
    plan = planner.small_plan(table, people, Fraction(1, 100))
    reverse = planner.small_plan(
        replace(table, workforce=table.workforce[::-1]),
        replace(
            people,
            residents=dict(reversed(list(people.residents.items()))),
            employed=dict(reversed(list(people.employed.items()))),
            capacities={
                k: dict(reversed(list(v.items()))) for k, v in people.capacities.items()
            },
        ),
        Fraction(1, 100),
    )
    assert _counts(plan) == _counts(reverse)
    assert plan.people == reverse.people
    # Independent integer check: a half-open interval of width one person.
    total = sum(c.employees for c in plan.table.workforce)
    assert -50 < 100 * total - sum(counts) <= 50
    assert all(c.employees > 0 for c in plan.table.workforce)
    assert all(tuple(plan.people.capacities[m]) == KINDS for m in plan.people.residents)
