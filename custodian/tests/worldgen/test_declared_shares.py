"""Pre-draw declarations against the invented producers and the unchanged fit."""

from collections import Counter
from dataclasses import fields, replace
from fractions import Fraction as F
from inspect import signature

import pytest
from custodian.tests.test_calibration_fit import (
    cell,
    declaration,
    gender_spec,
    plan_for,
)
from custodian.tests.test_calibration_fit_guards import evaluate
from custodian.tests.worldgen import test_homes_classes as homes
from custodian.tests.worldgen import test_month_spells as months
from custodian.tests.worldgen.test_employment_gender import invented_gender
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import declared_shares as declared
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import derive_spells, flow_table
from eii_custodian.worldgen.employment.stock import ABSENT_GENDER_STATE
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.residence.classes import draw_classes
from eii_custodian.worldgen.residence.months import stale_movers


def _pairs(family, counts):
    return tuple(
        (count, spec.n - count)
        for spec, count in zip(family.cells, counts, strict=True)
    )


def _check_exact(plan, family, counts):
    assert fit.declaration_gap(family.declaration) is None
    assert family.declaration.mechanism == "deterministic_allocation"
    assert family.declaration.rounding == "half_even"
    assert plan.family_size == 0
    observations = _pairs(family, counts)
    # The fit keeps a coverage gap for the whole family if any month is outside.
    gap = any(not spec.eligible for spec in family.cells)
    assert fit.share_outcome(plan, family.check_id, observations) == (
        "UNSUPPORTED_COVERAGE" if gap else "PASS"
    )
    for index, spec in enumerate(family.cells):
        actual = observations[index]
        result = fit._cell_outcome(family.declaration, spec, actual, plan.family_size)
        if not spec.eligible:
            assert result == "UNSUPPORTED_COVERAGE"
            continue
        assert result == "PASS"
        for step in (-1, 1):
            wrong = (actual[0] + step, actual[1] - step)
            planted = (*observations[:index], wrong, *observations[index + 1 :])
            expected = "FIT_UNDEFINED" if min(wrong) < 0 else "FIT_EXACT_MISMATCH"
            assert fit.share_outcome(plan, family.check_id, planted) == expected


def _out_of_tolerance(plan, family, counts):
    values = _pairs(family, counts)
    summary = evaluate(plan, fit.FitInputs(shares=((family.check_id, values),)))
    assert [(r.check_id, r.passed) for r in summary.checks] == [
        (family.check_id, False)
    ]
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_OUT_OF_TOLERANCE$"):
        fit.require_fit_acceptance(summary)


def test_t1_monthly_flows():
    # The first stock of a hundred gives two and a half starts, rounded to two.
    # Two openings tie that rate in February. The later openings add 39 jobs.
    # Three starts take the next stock to a hundred and forty. The final
    # December starts four by rate and adds one to reach the required stock.
    rates = months.rates("0.025", "0.02", "0")
    table = flow_table(142, {2: 2, 22: 41}, rates)
    starts = declared.declare_joiners(table, rates)
    ends = declared.declare_leavers(table, rates)
    plan = fit.prepare_fit(fit.load_roster(), (starts, ends))
    assert (starts.check_id, ends.check_id) == ("JOINERS", "LEAVERS")
    assert table.starts_above_rate == ((22, 39),)
    assert table.added_in_december == 1
    assert tuple(f.stock for f in table.flows) == (100,) * 21 + (139, 140, 142)
    previous = (100,) * 22 + (139, 140)
    for family, target, omitted in (
        (starts, F(1, 40), {1, 22, 24}),
        (ends, F(1, 50), {24}),
    ):
        assert family.cells == tuple(
            cell(n, target, eligible=i not in omitted)
            for i, n in enumerate(previous, 1)
        )
    for reason in (
        "first January",
        "openings",
        "starts_above_rate",
        "added_in_december",
    ):
        assert reason in starts.declaration.eligibility
    assert "first January" in ends.declaration.denominator
    assert "final December" in ends.declaration.eligibility
    joined = tuple(f.starts for f in table.flows)
    left = tuple(f.ends for f in table.flows)
    assert joined == (0,) + (2,) * 20 + (41, 3, 5)
    assert left == (2,) * 22 + (3, 0)
    _check_exact(plan, starts, joined)
    _check_exact(plan, ends, left)
    # Half up in February, then current stock instead of prior stock in
    # November (starts) and October (ends). Hold every other count fixed.
    _out_of_tolerance(plan, starts, (0, 3, *joined[2:]))
    _out_of_tolerance(plan, starts, (*joined[:22], 4, 5))
    _out_of_tolerance(plan, ends, (*left[:21], 3, 3, 0))

    # A final December made by the rate stays in. Starts of the first
    # January and ends of the final December are outside even without openings.
    plain = flow_table(100, {}, rates)
    assert declared.declare_joiners(plain, rates).cells[-1].eligible
    assert not declared.declare_leavers(plain, rates).cells[-1].eligible


def test_t2_homes_include_unknown():
    parameters = homes._parameters("0.2", {"1": "0.45", "2": "0.55"})
    family = declared.declare_accommodation(parameters, {"2": 10, "1": 10})
    assert family.check_id == "ACCOMMODATION"
    assert "unknown" in family.declaration.denominator
    assert family.cells == (cell(10, F(9, 20)), cell(10, F(11, 20)))
    plan = plan_for(family.check_id, family.cells, family.declaration)
    persons = homes._persons(10, ("1", "2"))
    counts = homes._counts(persons, draw_classes(persons, parameters, "SYN-homes"))
    assert counts["1", "unknown"] + counts["2", "unknown"] == 4
    labour = tuple(counts[g, "labour_accommodation"] for g in ("1", "2"))
    assert labour == (4, 6)  # Four and a half rounds down, five and a half up.
    _check_exact(plan, family, labour)
    known_only = tuple(
        (counts[g, "labour_accommodation"], counts[g, "family_housing"])
        for g in ("1", "2")
    )
    assert fit.share_outcome(plan, family.check_id, known_only) == "FIT_UNDEFINED"
    wrong = tuple(
        round(sum(pair) * c.targets[0])
        for pair, c in zip(known_only, family.cells, strict=True)
    )
    _out_of_tolerance(plan, family, wrong)
    with pytest.raises(WorldRefusal, match=r"^homes_class_infeasible$"):
        draw_classes(
            persons, replace(parameters, residence_not_measured="1"), "SYN-homes"
        )


def test_t3_december_gender(tmp_path):
    state, codebook = invented_gender(tmp_path)
    prepared = prepare_gender(state, codebook)
    # The world fixture cycles through four groups in runs of seven.
    # Alternating activities split each run four to three, then three to four.
    cells = tuple(
        fit.GenderFitCell(str(group), activity, n)
        for group, sizes in enumerate(((16, 12), (12, 16), (16, 12), (12, 16)))
        for activity, n in zip(("A", "B"), sizes, strict=True)
    )
    spec = fit.EmploymentGenderSpec(
        state, None, cells, ("c1", "c2"), codebook.population, codebook.period
    )
    family = declared.declare_employment_gender(spec)
    assert family.check_id == "EMPLOYMENT_GENDER"
    assert fit.declaration_gap(family.declaration) is None
    assert family.declaration.mechanism == "iid_equal_weight"
    assert family.declaration.weights == "equal"
    assert "December" in family.declaration.denominator
    assert "mover" in family.declaration.eligibility
    assert family.cells == tuple(cell(c.n, F(1, 4)) for c in cells)
    plan = fit.prepare_fit(
        fit.load_roster(),
        employment_gender=replace(spec, declaration=family.declaration),
    )
    assert plan.shares == (family,)
    assert plan.family_size == 8
    absent = replace(spec, state=ABSENT_GENDER_STATE)
    assert declared.declare_employment_gender(absent) == "NOT_DRAWN"

    stock, companies = months.world(112, late=0, employers=4)
    companies = {
        key: replace(company, section="AB"[i % 2])
        for i, (key, company) in enumerate(companies.items())
    }

    def stratum(row):
        return row["occupation_group"], companies[row["establishment_id"]].section

    rng = stream(months.SEED, "gender")
    rows = tuple(
        dict(row, gender=draw_gender(prepared, *stratum(row), rng))
        for row in stock.stock
    )
    december = replace(
        stock, stock=rows, sidecar=dict(stock.sidecar, gender=prepared.metadata())
    )
    walk = derive_spells(
        december,
        companies,
        months.DEFAULT,
        months.GROUPS,
        seed=months.SEED,
        gender=prepared,
    )
    moves = months.transitions(walk)
    assert moves and all(a.row["gender"] == b.row["gender"] for a, b in moves)
    assert any(b.last is None for _, b in moves)
    assert len(walk.spells) > len(rows) == sum(c.n for c in family.cells) == 112
    counts = Counter((*stratum(row), row["gender"]) for row in rows)

    def outcome():
        observed = tuple(
            tuple(counts[c.occupation, c.activity, code] for code in codebook.codes)
            for c in cells
        )
        return fit.share_outcome(plan, family.check_id, observed)

    assert outcome() == "PASS"
    mover = next(b.row for _, b in moves if b.last is None)
    counts[*stratum(mover), mover["gender"]] += 1
    assert outcome() == "FIT_UNDEFINED"


def test_t4_one_mix_cannot_declare_an_activity_target():
    for public in (None, {}, {"A": F(1, 2)}, {"A": F(1, 4), "B": F(3, 4)}):
        assert declared.declare_nationality(public) == "MISMATCHED_POPULATION"


@settings(deadline=None)
@example(25, F(1, 10), 3)
@example(5, F(1, 10), 3)
@given(
    movers=st.integers(1, 300),
    share=st.fractions(0, 1, max_denominator=1000),
    others=st.integers(1, 40),
)
def test_t7_the_stale_homes_follow_their_declaration(movers, share, others):
    """The movers are fixed before the draw; who never moved is no part of them."""
    parameters = replace(homes._parameters(), address_staleness=str(share))
    moved = [f"SYN-mover-{n}" for n in range(movers)]
    family = declared.declare_staleness(parameters, moved)
    assert family.check_id == "STALENESS"
    assert family.cells == (cell(movers, share),)
    assert "changed employer" in family.declaration.denominator
    plan = fit.prepare_fit(fit.load_roster(), (family,))
    kept = len(stale_movers(moved, parameters, "SYN-homes"))
    _check_exact(plan, family, (kept,))
    everybody = ((kept, movers + others - kept),)
    assert fit.share_outcome(plan, "STALENESS", everybody) == "FIT_UNDEFINED"


def test_t7_without_movers_nothing_is_declared():
    """December alone has nobody who moved, so the check stays its named gap."""
    with pytest.raises(fit.CalibrationFitError):
        declared.declare_staleness(homes._parameters(), [])


@pytest.mark.parametrize("moved", ["SYN-mover", ["SYN-a", "SYN-a"]])
def test_t7_a_mover_counts_once(moved):
    with pytest.raises(WorldRefusal, match=r"^homes_month_type$"):
        declared.declare_staleness(homes._parameters(), moved)


@settings(deadline=None)
@example(100, F(1, 40), F(1, 40), F(1, 8))
@example(1, F(0), F(0), F(1))
@given(
    size=st.integers(1, 400),
    joiner=st.fractions(0, F(3, 100), max_denominator=1000),
    leaver=st.fractions(0, F(3, 100), max_denominator=1000),
    share=st.fractions(0, 1, max_denominator=1000),
)
def test_t5_exact_draws(size, joiner, leaver, share):
    rates = months.rates(str(joiner), str(leaver), "0")
    table = flow_table(size, {}, rates)
    parameters = homes._parameters(shares={"unmapped": str(share)})
    starts = declared.declare_joiners(table, rates)
    ends = declared.declare_leavers(table, rates)
    housed = declared.declare_accommodation(parameters, {"unmapped": size})
    plan = fit.prepare_fit(fit.load_roster(), (starts, ends, housed))
    assert tuple(c.eligible for c in starts.cells) == (
        (False,) + (True,) * 22 + (not table.added_in_december,)
    )
    assert tuple(c.eligible for c in ends.cells) == (True,) * 23 + (False,)
    assert housed.cells == (cell(size, share),)
    _check_exact(plan, starts, tuple(f.starts for f in table.flows))
    _check_exact(plan, ends, tuple(f.ends for f in table.flows))
    persons = homes._persons(size, ("unmapped",))
    counts = homes._counts(persons, draw_classes(persons, parameters, "SYN-drawn"))
    _check_exact(plan, housed, (counts["unmapped", "labour_accommodation"],))


def test_t6_before_counts_and_value_free(capsys):
    rates = months.rates("1/43", "1/57", "0")
    table = flow_table(137, {}, rates)
    parameters = homes._parameters(shares={"1": "37/83"})
    sizes = {"1": 137}
    spec = gender_spec((cell(137, F(17, 50)), cell(113, F(7, 10))), declaration())
    starts = declared.declare_joiners(table, rates)
    ends = declared.declare_leavers(table, rates)
    gender = declared.declare_employment_gender(spec)
    housed = declared.declare_accommodation(parameters, sizes)
    assert gender.cells == (cell(137, F(17, 50)), cell(113, F(7, 10)))
    for function, args in (
        (declared.declare_joiners, (table, rates)),
        (declared.declare_leavers, (table, rates)),
        (declared.declare_accommodation, (parameters, sizes)),
        (declared.declare_employment_gender, (spec,)),
        (declared.declare_nationality, (None,)),
    ):
        assert len(signature(function).parameters) == len(args)
        with pytest.raises(TypeError, match="unexpected keyword argument 'observed'"):
            function(*args, observed=((11, 126),))
    # Even the producer's planned counts cannot set a target or eligibility.
    changed = replace(
        table, flows=tuple(replace(f, starts=-1, ends=-1) for f in table.flows)
    )
    assert declared.declare_joiners(changed, rates) == starts
    assert declared.declare_leavers(changed, rates) == ends
    for family in (starts, ends, gender, housed):
        for item in (family, family.declaration, *family.cells):
            assert str(item) == repr(item) == object.__repr__(item)
        for field in fields(family.declaration):
            value = getattr(family.declaration, field.name)
            if isinstance(value, str):
                assert not any(char.isdigit() for char in value)
    # SpellWalk has the same flow attributes but also holds the observed spells.
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        declared.declare_joiners(months.walk_for(), rates)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REQUIRED_CHECK_MISSING$"):
        declared.declare_leavers(replace(table, flows=table.flows[:-1]), rates)
    # An injected share cannot legalise a foreign group. A listed group
    # must also have a share in the handed parameters.
    foreign = homes._parameters(shares={"SYN-foreign": "37/83"})
    with pytest.raises(WorldRefusal, match=r"^homes_group_unknown$"):
        declared.declare_accommodation(foreign, {"SYN-foreign": 137})
    with pytest.raises(WorldRefusal, match=r"^homes_group_unknown$"):
        declared.declare_accommodation(parameters, {"2": 137})
    with pytest.raises(WorldRefusal, match=r"^homes_group_unknown$"):
        declared.declare_accommodation(parameters, {"SYN-foreign": 137})
    with pytest.raises(WorldRefusal, match=r"^homes_share_invalid$"):
        declared.declare_accommodation(homes._parameters(shares={"1": "83/37"}), sizes)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_UNDEFINED$"):
        declared.declare_accommodation(parameters, {"1": 0})
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        declared.declare_joiners(table, replace(rates, joiner=F(43, 1)))
    assert capsys.readouterr() == ("", "")
