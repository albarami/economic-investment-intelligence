"""Invented all-resident margins. Nothing here is a fit decision."""

import decimal
import json
import subprocess
import sys
from collections import Counter
from dataclasses import FrozenInstanceError, astuple, fields, replace
from decimal import ROUND_UP, localcontext
from fractions import Fraction
from random import Random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence import people
from eii_custodian.worldgen.residence.margins import housing_capacities
from eii_custodian.worldgen.residence.people import (
    PeopleError,
    PeopleInputs,
    comparisons,
    people_table,
)

FAMILY, LABOUR, INSTITUTION = HOMES = (
    "family_housing",
    "labour_accommodation",
    "institution",
)
GROUPS = (*"0123456789", "unmapped")
SECTORS = ("private", "other")
WORK = "employed"
REST = "not_employed_or_student"


def _homes(family, labour, institution):
    return dict(zip(HOMES, (family, labour, institution), strict=True))


def _example():
    # Reverse both sets of codes so input order loses both ties.
    zones = {z: "B" if z > "c" else "A" for z in "fedcba"}
    residents = {"B": 6, "A": 10}
    census = {"A": _homes(3, 2, 0), "B": _homes(2, 2, 2)}
    occupations = [(2, 2), (2, 0), (0, 2), (3, 1), (0, 2), (0, 0)]
    sectors = [(2, 2), (2, 0), (0, 2), (1, 3), (2, 0), (0, 0)]
    return PeopleInputs(
        zones=zones,
        population_2020=dict.fromkeys(zones, 4),
        electricity_2021=dict.fromkeys(zones, 1),
        electricity_2025=dict.fromkeys(zones, 1),
        exponent="0.5",
        residents=residents,
        employed={"B": 4, "A": 6},
        capacities=housing_capacities(residents, census, "0"),
        labour_weights=dict(zip("abcdef", [0, 1, 1, 0, 0, 2], strict=True)),
        occupations_2020={
            z: dict.fromkeys(GROUPS, 0) | {"1": a, "2": b}
            for z, (a, b) in zip("abcdef", occupations, strict=True)
        },
        sectors_2020={
            z: {"private": a, "other": b}
            for z, (a, b) in zip("abcdef", sectors, strict=True)
        },
        covered={"B": 1, "A": 2},
    )


def test_t1_worked_table():
    # A: 4:4:4 scaled to 10 gives 10/3 each, so a,b,c get 4,3,3.
    # Homes (6,4,0) split (4,0,0), (1,2,0), (1,2,0).
    # Work weights 4,3/2,3/2 -> 24/7,9/7,9/7 -> 4,1,1.
    # a has 2+2 in each margin, hence one in every joint job cell.
    # b and c each have one job (in labour) and two outside employment.
    # B: 4:4:4 scaled to 6 gives 2,2,2. Homes (2,2,2) split
    # (1,0,1), (1,0,1), (0,2,0). Work 2:1:0 scaled to 4 would
    # put 8/3 in d. Fix d at 2 and give e the other 2. In d the ties
    # 3/2,1/2 and 1/2,3/2 give occupations 2,0 and sectors 1,1.
    table = people_table(_example())
    assert [astuple(c) for c in table.counts] == [
        ("a", FAMILY, WORK, "1", "private", 1),
        ("a", FAMILY, WORK, "1", "other", 1),
        ("a", FAMILY, WORK, "2", "private", 1),
        ("a", FAMILY, WORK, "2", "other", 1),
        ("b", FAMILY, REST, None, None, 1),
        ("b", LABOUR, WORK, "1", "private", 1),
        ("b", LABOUR, REST, None, None, 1),
        ("c", FAMILY, REST, None, None, 1),
        ("c", LABOUR, WORK, "2", "other", 1),
        ("c", LABOUR, REST, None, None, 1),
        ("d", FAMILY, WORK, "1", "private", 1),
        ("d", INSTITUTION, WORK, "1", "other", 1),
        ("e", FAMILY, WORK, "2", "private", 1),
        ("e", INSTITUTION, WORK, "2", "private", 1),
        ("f", LABOUR, REST, None, None, 2),
    ]
    assert [astuple(c) for c in table.coverage] == [("A", 2, 4), ("B", 1, 3)]


@pytest.mark.parametrize(
    ("total", "census", "drift", "expected"),
    [
        (1000, (600, 300, 100), "5", (550, 350, 100)),
        (1000, (600, 300, 100), "-5", (650, 250, 100)),
        (5, (1, 1, 0), "0", (3, 2, 0)),
    ],
)
def test_t1_decision_0219(total, census, drift, expected):
    residents = {"A": total}
    inputs = replace(
        _example(),
        zones={"a": "A"},
        population_2020={"a": 1},
        exponent="0",
        residents=residents,
        employed={"A": 0},
        capacities=housing_capacities(residents, {"A": _homes(*census)}, drift),
        labour_weights={"a": Fraction(2, 3)},
        occupations_2020={"a": dict.fromkeys(GROUPS, 0)},
        sectors_2020={"a": dict.fromkeys(SECTORS, 0)},
        covered=None,
    )
    counts = people_table(inputs).counts
    assert (
        tuple(sum(c.people for c in counts if c.housing == h) for h in HOMES)
        == expected
    )


def test_t1_private_immutable_counts():
    data = _example()
    table = people_table(data)
    assert isinstance(table.counts, tuple) and isinstance(table.coverage, tuple)
    assert [f.name for f in fields(table)] == ["counts", "coverage"]
    assert [f.name for f in fields(table.counts[0])] == [
        "zone",
        "housing",
        "activity",
        "occupation",
        "sector",
        "people",
    ]
    for value in (
        data,
        table,
        *table.counts,
        *table.coverage,
        *comparisons(table, data),
    ):
        assert repr(value) == str(value) == ""
        assert not hasattr(value, "__dict__")
        with pytest.raises(FrozenInstanceError):
            setattr(value, fields(value)[0].name, None)
    data.covered["B"] = 0
    assert table.coverage[1].covered == 1


def _draw(rng, size, impossible):
    # A known integral growth factor keeps the F4 oracle entirely in integers.
    data = PeopleInputs(
        zones={},
        population_2020={},
        electricity_2021={},
        electricity_2025={},
        exponent="0.5",
        residents={},
        employed={},
        capacities={},
        labour_weights={},
        occupations_2020={},
        sectors_2020={},
    )
    targets = {}
    for i in range(size):
        m = f"M{i}"
        weights = {}
        for j in range(rng.randint(1, 12)):
            z = f"{m}Z{j}"
            data.zones[z] = m
            n = data.population_2020[z] = rng.randint(int(j == 0), 20)
            factor = rng.randint(1, 5)
            weights[z] = n * factor
            data.electricity_2021[z] = Fraction(3, 2) if n else 0
            data.electricity_2025[z] = data.electricity_2021[z] * factor**2
            data.labour_weights[z] = 0 if impossible and not i else rng.randrange(5)
            employed = rng.randint(0, n)
            jobs = data.occupations_2020[z] = dict.fromkeys(GROUPS, 0)
            for _ in range(employed):
                jobs[rng.choice(GROUPS)] += 1
            private = rng.randint(0, employed)
            data.sectors_2020[z] = {"private": private, "other": employed - private}
        denominator = sum(weights.values())
        total = data.residents[m] = rng.randint(1, 2 * denominator)
        parts = {z: divmod(total * w, denominator) for z, w in weights.items()}
        extra = total - sum(q for q, _ in parts.values())
        room = support = 0
        for rank, z in enumerate(sorted(parts, key=lambda z: (-parts[z][1], z))):
            targets[z] = parts[z][0] + int(rank < extra)
            if data.labour_weights[z]:
                room += targets[z]
            if sum(data.sectors_2020[z].values()):
                support += targets[z]
        data.employed[m] = rng.randint(0, support)
        labour = 1 if impossible and not i else rng.randint(0, room)
        family = rng.randint(0, total - labour)
        data.capacities[m] = _homes(family, labour, total - labour - family)
    return data, targets


def _check_counts(data, targets, table):
    residents, employed, zone, working = Counter(), Counter(), Counter(), Counter()
    homes, occupations, sectors = Counter(), Counter(), Counter()
    for c in table.counts:
        z, n = c.zone, c.people
        m = data.zones[z]
        assert type(n) is int and n > 0
        residents[m] += n
        zone[z] += n
        assert c.housing in HOMES
        homes[m, c.housing] += n
        if c.housing == LABOUR:
            assert data.labour_weights[z] > 0
        if c.activity == WORK:
            assert c.occupation in GROUPS and c.sector in SECTORS
            employed[m] += n
            working[z] += n
            occupations[z, c.occupation] += n
            sectors[z, c.sector] += n
        else:
            assert (c.activity, c.occupation, c.sector) == (REST, None, None)
    for m in data.residents:
        assert residents[m] == data.residents[m]
        assert employed[m] == data.employed[m]
        for h in HOMES:
            assert homes[m, h] == data.capacities[m][h]
    for z, target in targets.items():
        assert zone[z] == target
        assert working[z] <= target
        for observed, source in (
            (occupations, data.occupations_2020[z]),
            (sectors, data.sectors_2020[z]),
        ):
            assert sum(observed[z, k] for k in source) == working[z]
            base = sum(source.values())
            if base == 0:
                assert working[z] == 0
            else:
                for k, count in source.items():
                    assert abs(observed[z, k] * base - working[z] * count) < base


def test_t2_drawn_worlds():
    rng = Random(243)
    refused = 0
    worlds = 64
    for index in range(worlds):
        impossible = index % 9 == 0
        data, targets = _draw(rng, index % 8 + 1, impossible)
        try:
            table = people_table(data)
        except PeopleError as exc:
            assert impossible and str(exc) == "people_labour"
            refused += 1
        else:
            assert not impossible
            _check_counts(data, targets, table)
    assert refused == 8
    assert 2 * refused <= worlds


def test_t2_unequal_census_rates():
    d = _example()
    # Growth 1, 1/2, 1/4 takes 4, 6, 12 to 4, 3, 3. Rates 1, 1/3, 1/6
    # give weights 4, 1, 1/2. Five jobs at 40/11, 10/11, 5/11 round once.
    data = replace(
        d,
        population_2020=d.population_2020 | {"b": 6, "c": 12},
        electricity_2021=d.electricity_2021 | {"b": 4, "c": 16},
        employed=d.employed | {"A": 5},
    )
    cells = people_table(data).counts
    assert [
        sum(c.people for c in cells if c.zone == z and c.activity == WORK)
        for z in "abc"
    ] == [4, 1, 0]


def test_t2_proportional_housing_with_structural_zero():
    # For equally sized rows, the fitted labour odds must be in ratio
    # 1:4:0. 2/4, 4/2 and 0/6 give exactly six in labour.
    d = _example()
    data = replace(
        d,
        residents=d.residents | {"A": 18},
        capacities=d.capacities | {"A": _homes(6, 6, 6)},
        labour_weights=d.labour_weights | {"a": 1, "b": 4, "c": 0},
    )
    cells = people_table(data).counts
    assert [
        tuple(
            sum(c.people for c in cells if (c.zone, c.housing) == (z, h)) for h in HOMES
        )
        for z in "abc"
    ] == [(2, 2, 2), (1, 4, 1), (3, 0, 3)]


def test_t2_empty_municipality_and_zero_coverage():
    d = _example()
    data = replace(
        d,
        residents={"A": 0, "B": 6},
        employed={"A": 0, "B": 0},
        capacities=d.capacities | {"A": _homes(0, 0, 0)},
        covered={"A": 0, "B": 0},
    )
    table = people_table(data)
    assert all(c.zone in "def" and c.activity == REST for c in table.counts)
    pairs = _pairs(table, data)
    assert pairs["F1", "A", None] == (0, 0, None, None)
    assert pairs["F5", "B", None] == (0, 0, None, None)
    assert pairs["F7", "a", "1"] == (None, Fraction(1, 2), 0, None)
    assert pairs["F8", "d", "private"] == (None, Fraction(1, 4), 0, None)


def _invalid(case):
    d = _example()
    if case == "unsupported":
        # A zero census zone alone, with no 2020 workers, cannot supply one resident.
        return PeopleInputs(
            zones={"f": "B"},
            population_2020={"f": 0},
            electricity_2021={},
            electricity_2025={},
            exponent="0",
            residents={"B": 1},
            employed={"B": 0},
            capacities={"B": _homes(1, 0, 0)},
            labour_weights={"f": 0},
            occupations_2020={"f": d.occupations_2020["f"]},
            sectors_2020={"f": d.sectors_2020["f"]},
        )
    if case == "wrong_record":
        return {"SYN-invalid": 1}
    field, key, value = {
        "empty": ("zones", None, {}),
        "bad_code": ("zones", "a", []),
        "blank": ("zones", "b", " "),
        "no_nesting": ("occupations_2020", "a", None),
        "extra_zone": ("population_2020", "foreign", 1),
        "missing_zone": ("labour_weights", None, {"b": 1}),
        "missing_municipality": ("employed", None, {"A": 6}),
        "extra_municipality": ("covered", "foreign", 0),
        "wrong_map": ("zones", "a", "foreign"),
        "class": ("capacities", "B", _homes(2, 2, 2) | {"unknown": 0}),
        "sector": ("sectors_2020", "a", {"private": 2, "foreign": 2}),
        "group": ("occupations_2020", "a", d.occupations_2020["a"] | {"foreign": 0}),
        "bool": ("employed", "A", True),
        "machine": ("electricity_2021", "a", 1.0),
        "negative": ("labour_weights", "a", Fraction(-1, 3)),
        "fractional": ("population_2020", "f", Fraction(1, 2)),
        "nontext": ("exponent", None, 0),
        "nondecimal": ("exponent", None, "SYN-invalid"),
        "too_large": ("exponent", None, "1.01"),
        "below_zero": ("exponent", None, "-0.5"),
        "missing_year": ("electricity_2025", None, {}),
        "no_base": ("electricity_2021", "a", 0),
        "no_end": ("electricity_2025", "a", 0),
        "underflow": ("electricity_2025", "a", Fraction(1, 10**100)),
        "overflow": ("electricity_2025", "a", 10**200),
        "disagree": ("sectors_2020", "a", {"private": 2, "other": 1}),
        "excess_2020": ("population_2020", "a", 3),
        "wrong_sum": ("capacities", "B", _homes(2, 2, 3)),
        "no_room": ("labour_weights", "b", 0),
        "no_workers": ("employed", "B", 5),
        "excess_2025": ("employed", "A", 11),
        "nonprivate": ("covered", "A", 4),
    }[case]
    change = value if key is None else getattr(d, field) | {key: value}
    return replace(d, **{field: change})


def _refusal(data, expected):
    try:
        people_table(data)
    except Exception as error:
        assert type(error) is PeopleError
        assert isinstance(error, WorldRefusal)
        assert error.args == (expected,)
        assert str(error) == expected
        assert repr(error) == f"PeopleError({expected!r})"
        assert error.__cause__ is error.__context__ is None
        assert not vars(error)
    else:
        pytest.fail(f"missing refusal {expected}")


CASES = {
    "people_shape": "wrong_record empty bad_code blank",
    "people_keys": (
        "no_nesting extra_zone missing_zone missing_municipality extra_municipality "
        "wrong_map class sector group missing_year"
    ),
    "people_number": "bool machine negative fractional",
    "people_exponent": "nontext nondecimal too_large below_zero",
    "people_electricity": "no_base no_end",
    "people_power": "underflow overflow",
    "people_census": "disagree excess_2020",
    "people_population": "unsupported",
    "people_capacity": "wrong_sum",
    "people_labour": "no_room",
    "people_employed": "no_workers excess_2025",
    "people_covered": "nonprivate",
}


@pytest.mark.parametrize(
    ("code", "case"),
    [(k, c) for k, cases in CASES.items() for c in cases.split()],
)
def test_t3_refusals(code, case):
    _refusal(_invalid(case), code)


def test_t3_error_vocabulary():
    assert str(PeopleError("SYN-invalid")) == "people_shape"
    assert str(PeopleError(["SYN-invalid"])) == "people_shape"
    assert people.REFUSALS == frozenset(CASES)


@given(
    st.sampled_from(["population_2020", "labour_weights", "electricity_2025"]),
    st.one_of(
        st.booleans(), st.floats(), st.text(), st.none(), st.lists(st.integers())
    ),
)
def test_t3_drawn_types(field, value):
    d = _example()
    _refusal(replace(d, **{field: getattr(d, field) | {"b": value}}), "people_number")


def _reverse(value):
    if isinstance(value, dict):
        return {k: _reverse(value[k]) for k in reversed(value)}
    return value


def _bytes(data):
    table = people_table(data)
    return json.dumps(
        [astuple(table), [astuple(x) for x in comparisons(table, data)]],
        default=str,
        separators=(",", ":"),
    ).encode()


def test_t4_order_and_hash_seeds():
    data = _example()
    expected = _bytes(data)
    assert (
        _bytes(
            PeopleInputs(
                **{f.name: _reverse(getattr(data, f.name)) for f in fields(data)}
            )
        )
        == expected
    )
    for seed in ("17", "83"):
        result = subprocess.check_output(
            [sys.executable, "-P", __file__],
            env={"PYTHONHASHSEED": seed, "PYTHONPATH": "custodian/src:core/src"},
        )
        assert result == expected


@pytest.mark.parametrize(
    ("exponent", "targets"),
    [
        ("0", (4, 3, 3)),  # equal thirds
        ("0.5", (2, 3, 5)),  # 10 times (1,2,3)/6
        ("1", (1, 3, 6)),  # 10 times (1,4,9)/14
    ],
)
def test_t5_power(exponent, targets):
    d = _example()
    data = replace(
        d,
        exponent=exponent,
        electricity_2021=d.electricity_2021 if exponent != "0" else None,
        electricity_2025=d.electricity_2025 | {"b": 4, "c": 9}
        if exponent != "0"
        else None,
    )
    with localcontext() as context:
        context.prec = 1
        context.rounding = ROUND_UP
        cells = people_table(data).counts
    assert tuple(sum(c.people for c in cells if c.zone == z) for z in "abc") == targets


def test_t5_precision_and_fractional_exponent():
    # 16^(1/4) = 2. At 28 places the tiny positive increment on c
    # disappears, leaving b and c tied for the last seat.
    d = _example()
    data = replace(
        d,
        exponent="0.25",
        residents=d.residents | {"A": 11},
        capacities=d.capacities | {"A": _homes(7, 4, 0)},
        electricity_2025=d.electricity_2025 | {"b": 16, "c": 16 + Fraction(1, 10**30)},
    )
    # 11 times (1,2,2)/5 = 2.2,4.4,4.4.
    cells = people_table(data).counts
    assert tuple(sum(c.people for c in cells if c.zone == z) for z in "abc") == (
        2,
        5,
        4,
    )


def test_t5_rounding_is_fixed_for_the_whole_process(monkeypatch):
    # A changed default of the process must not reach the factor.
    monkeypatch.setattr(decimal.DefaultContext, "rounding", ROUND_UP)
    d = _example()
    data = replace(d, electricity_2025=d.electricity_2025 | {"b": 2})
    # The square root of two is 1.4142135623730950488016887242 0969...
    assert people._growth(data, "b", decimal.Decimal("0.5")) == Fraction(
        "1.4142135623730950488016887242"
    )


def test_t2_labour_split_by_hand():
    # n * w / (n + w) by zone: 18/9 = 2, 48/16 = 3 and 100/25 = 4, nine in all.
    rows, weights = (6, 12, 20), tuple(map(Fraction, (3, 4, 5)))
    for factor in (1, Fraction(1, 7), 1000):
        fitted = people._labour(rows, tuple(factor * w for w in weights), 9)
        assert sum(fitted) == 9
        for got, by_hand in zip(fitted, (2, 3, 4), strict=True):
            assert abs(got - by_hand) < Fraction(1, 10**6)


def test_t2_labour_split_has_one_scale_for_all_zones():
    """The fit is v = n * s * w / (n + s * w) with one s for every zone.

    Turned round, s = v * n / ((n - v) * w). It may not depend on the zone.
    """
    random = Random(5)
    for _ in range(40):
        rows = tuple(random.randint(1, 5000) for _ in range(random.randint(2, 6)))
        weights = tuple(Fraction(random.randint(1, 900)) for _ in rows)
        wanted = random.randint(1, sum(rows) - 1)
        fitted = people._labour(rows, weights, wanted)
        assert sum(fitted) == wanted
        assert all(0 < v < n for v, n in zip(fitted, rows, strict=True))
        scales = [
            v * n / ((n - v) * w) for v, n, w in zip(fitted, rows, weights, strict=True)
        ]
        assert max(scales) - min(scales) < max(scales) / 10**6


def test_t2_the_first_step_by_hand(monkeypatch):
    """Eighteen people, six of them in labour housing, two equal weights.

    The scale starts at 18 * 6 / 12 = 9, so each zone has 9 / 2. One step gives
    6 * 4.5 / 10.5 = 18/7 and 12 * 4.5 / 16.5 = 36/11, together 450/77. The rest,
    12/77, is 1/78 of the free room: 18/7 + 24/7/78 and 36/11 + 96/11/78.
    """
    monkeypatch.setattr(people, "PEOPLE_BALANCING_STEPS", 1)
    fitted = people._labour((6, 12), (Fraction(1), Fraction(1)), 6)
    assert fitted == (Fraction(34, 13), Fraction(44, 13))


def test_t2_a_zone_without_people_has_no_weight(monkeypatch):
    seen = []
    real = people._labour
    monkeypatch.setattr(people, "_labour", lambda *a: (seen.append(a[1]), real(*a))[1])
    d = _example()
    # Zone b had nobody in 2020, so it gets nobody. Its handed weight is 1.
    empty = replace(
        d,
        population_2020=d.population_2020 | {"b": 0},
        occupations_2020=d.occupations_2020 | {"b": dict.fromkeys(GROUPS, 0)},
        sectors_2020=d.sectors_2020 | {"b": dict.fromkeys(SECTORS, 0)},
    )
    cells = people_table(empty).counts
    assert not [c for c in cells if c.zone == "b"]
    assert seen[0] == (0, 0, 1)


def test_t2_an_excess_is_cut_in_proportion(monkeypatch):
    # A whole-numbered scale s stops the fit above the four workers. A common
    # cut keeps the ratio of the two zones that the fit has at that s.
    monkeypatch.setattr(people, "PEOPLE_SCALE_DENOMINATOR", 1)
    fitted = people._labour((29, 28), (Fraction(1), Fraction(29)), 4)
    assert sum(fitted) == 4
    raw = [Fraction(29 * s, 29 * 30 + s) for s in range(1, 9)]
    other = [Fraction(28 * 29 * s, 28 * 30 + 29 * s) for s in range(1, 9)]
    assert fitted[0] / fitted[1] in {a / b for a, b in zip(raw, other, strict=True)}


def _pairs(table, data):
    return {
        (p.check, p.area, p.category): (p.observed, p.target, p.employed, p.gap)
        for p in comparisons(table, data)
    }


def test_t6_order_and_values():
    d = _example()
    table = people_table(d)
    pairs = _pairs(table, d)
    expected = {}
    for check, values in (("F1", [10, 6]), ("F2", [6, 4])):
        for m, n in zip("AB", values, strict=True):
            expected[check, m, None] = (n, n, None, None)
    for m in "AB":
        for kind in HOMES:
            n = d.capacities[m][kind]
            expected["F3", m, kind] = (n, n, None, None)
    for z, n in zip("abcdef", (4, 3, 3, 2, 2, 2), strict=True):
        expected["F4", z, None] = (n, n, None, None)
    for m, n in (("A", 6), ("B", 4)):
        expected["F5", m, None] = (n, n, None, None)
    for z, n, first in zip(
        "abcdef", (4, 1, 1, 2, 2, 0), (2, 1, 0, 2, 0, 0), strict=True
    ):
        for k in GROUPS:
            count = {"1": first, "2": n - first}.get(k, 0)
            base = d.occupations_2020[z]
            expected["F7", z, k] = (
                Fraction(count, n) if n else None,
                Fraction(base[k], sum(base.values())) if n else None,
                n,
                None,
            )
    for z, n, private in zip(
        "abcdef", (4, 1, 1, 2, 2, 0), (2, 1, 0, 1, 2, 0), strict=True
    ):
        base = d.sectors_2020[z]
        expected["F8", z, "private"] = (
            Fraction(private, n) if n else None,
            Fraction(base["private"], sum(base.values())) if n else None,
            n,
            None,
        )
    assert list(pairs.items()) == list(expected.items())
    assert len(pairs) == len(comparisons(table, d))


@pytest.mark.parametrize(
    ("change", "checks"),
    [
        ({"zone": "b"}, {"F4", "F7", "F8"}),
        ({"zone": "d"}, {"F1", "F2", "F3", "F4", "F5", "F7", "F8"}),
        ({"housing": LABOUR}, {"F3"}),
        ({"occupation": "2"}, {"F7"}),
        ({"sector": "other"}, {"F8"}),
    ],
)
def test_t6_move_one(change, checks):
    d = _example()
    table = people_table(d)
    first, *rest = table.counts
    assert first.people == 1
    moved = replace(table, counts=(replace(first, **change), *rest))
    before, after = _pairs(table, d), _pairs(moved, d)
    assert before.keys() == after.keys()
    assert {k[0] for k in before if before[k] != after[k]} == checks
    # F5's right-hand side alone is also a recount of employed people.
    assert all(before[k][1] == after[k][1] for k in before if k[0] != "F5")
    assert {k[0] for k in before if before[k][0] != after[k][0]} == checks - {"F5"}


def test_t6_coverage_and_gap():
    d = _example()
    table = people_table(d)
    a, b = table.coverage
    changed = replace(table, coverage=(replace(a, not_measured=3), b))
    assert _pairs(changed, d)["F5", "A", None] == (5, 6, None, None)
    changed = replace(table, coverage=(a, replace(b, covered=0)))
    assert _pairs(changed, d)["F5", "B", None] == (3, 4, None, None)
    absent = replace(d, covered=None)
    gap = people_table(absent)
    assert gap.coverage is None
    assert _pairs(gap, absent)["F5", "A", None] == (None, 6, None, "covered_missing")
    assert _pairs(gap, absent)["F5", "B", None] == (None, 4, None, "covered_missing")


def test_t8_exact_before_rounding_and_unchanged_after(monkeypatch):
    rounded = []
    original = people.controlled_round

    def record(matrix, rows, columns):
        assert all(type(n) is Fraction and n >= 0 for row in matrix for n in row)
        assert tuple(map(sum, matrix)) == rows
        assert tuple(map(sum, zip(*matrix, strict=True))) == columns
        result = original(matrix, rows, columns)
        rounded.append((rows, columns, result))
        return result

    monkeypatch.setattr(people, "controlled_round", record)
    d = _example()
    cells = people_table(d).counts
    # Strongly skewed weights leave a remainder after finite IPF steps.
    # Exactness at the rounding boundary must hold there too.
    skew = replace(d, labour_weights=d.labour_weights | {"a": 10**30, "b": 7})
    assert people_table(skew).counts
    # Compare the actual rounded housing rows and the joint job split of a
    # to what reaches the table. A later repair can hide from final sums.
    for zones, totals, margins in (
        ("abc", (4, 3, 3), (6, 4, 0)),
        ("def", (2, 2, 2), (2, 2, 2)),
    ):
        housed = tuple(
            tuple(
                sum(c.people for c in cells if (c.zone, c.housing) == (z, h))
                for h in HOMES
            )
            for z in zones
        )
        assert (totals, margins, housed) in rounded
    assert ((2, 2), (2, 2), ((1, 1), (1, 1))) in rounded
    assert ((1, 2, 0), (1, 2), ((0, 1), (1, 1), (0, 0))) in rounded


if __name__ == "__main__":
    sys.stdout.buffer.write(_bytes(_example()))
