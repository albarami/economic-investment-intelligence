"""S4-T12 joined-producer re-checks; invented admitted inputs only."""

import csv
import json
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from math import comb

import pytest
from custodian.tests.test_calibration_fit import declaration as share_declaration
from custodian.tests.test_calibration_further import _decl, _load, _world, _write
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record

from eii_custodian.conformance.models import GenderDeclaration
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender
from eii_custodian.worldgen.employment.stock import build_december_stock


def invented_gender(tmp_path):
    """The invented mix whose strata are exactly those the invented stock employs."""
    columns = (
        ("invented_occ", "occupation_group"),
        ("invented_act", "activity"),
        ("invented_cat", "category"),
        ("invented_weight", "whole"),
    )
    declaration = GenderDeclaration(
        confirmed=True,
        version="invented_v1",
        columns=columns,
        codes=("invented_g1", "invented_g2"),
        category_codes=(("invented_c1", "invented_g1"), ("invented_c2", "invented_g2")),
        occupations=(("1", "1"), ("2", "2"), ("3", "3")),
        activities=(("A", "A"),),
        weight_kind="whole",
        normalisation="count",
        null="",
        period="2026",
        population="invented_workers",
    )
    tmp_path.mkdir(exist_ok=True)
    spec = _decl("gender_mix", "invented_gender.csv", columns)
    spec.update(period="2026", population="invented_workers")
    _world(tmp_path, gender=spec)
    _write(
        tmp_path / "invented_gender.csv",
        tuple(n for n, _ in columns),
        tuple(
            (occ, "A", cat, weight)
            for occ in ("1", "2", "3")
            for cat, weight in (("invented_c1", "1"), ("invented_c2", "3"))
        ),
    )
    return _load(tmp_path).gender, declaration


def one_activity_inputs(tmp_path):
    """The invented stock with one worker in each occupation of one activity."""
    registers, table, *rest = stock_inputs(tmp_path)
    workforce = tuple(replace(c, activity="A", employees=1) for c in table.workforce)
    return registers, replace(table, workforce=workforce), *rest


def admitted_gender(directory, *, period_column):
    state, declaration = invented_gender(directory)
    if not period_column:
        return state, declaration
    # A declared period column is admitted by both S4-T11 and S4-T13. Keep it
    # in the original hashed table; do not normalize it away for the fit.
    declaration = replace(
        declaration, columns=(*declaration.columns, ("invented_period", "period"))
    )
    path = directory / "declared_format.json"
    document = json.loads(path.read_text())
    gender = next(t for t in document["further_tables"] if t["role"] == "gender_mix")
    gender["columns"].append({"name": "invented_period", "kind": "period"})
    path.write_text(json.dumps(document))
    with (directory / "invented_gender.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, [name for name, _ in declaration.columns])
        writer.writeheader()
        writer.writerows(
            {**row, "invented_period": declaration.period} for row in state.table.rows
        )
    return _load(directory).gender, declaration


@pytest.mark.parametrize("period_column", [False, True], ids=["metadata", "column"])
def test_producer_admitted_shape_freezes_complete_gender_denominators(
    tmp_path, period_column
):
    state, declaration = admitted_gender(
        tmp_path / "gender", period_column=period_column
    )
    prepared = prepare_gender(state, declaration)
    assert prepared.status == "drawn"
    args = one_activity_inputs(tmp_path)
    absent = build_december_stock(
        *args,
        seed="SYN-joined-fit",
        destination=tmp_path / "absent",
        input_record=stock_record(args[1]),
    )
    assert all(row["gender"] == "" for row in absent.stock)
    assert absent.sidecar["gender"]["status"] == "not_drawn"
    # Denominators come from the complete pre-draw stock structure, never from
    # observed gender counts. This specimen has one activity, so no record join
    # is needed to aggregate the eventual worker numerators.
    assert {row["activity"] for row in absent.targets} == {"A"}
    denominators = Counter((row["occupation_group"], "A") for row in absent.stock)
    assert denominators == Counter(
        (row["occupation_group"], row["activity"]) for row in absent.targets
    )
    cells = tuple(
        fit.GenderFitCell(source_occ, source_act, denominators[draw_occ, draw_act])
        for source_occ, draw_occ in declaration.occupations
        for source_act, draw_act in declaration.activities
        if denominators[draw_occ, draw_act] > 0
    )
    spec = fit.EmploymentGenderSpec(
        state,
        share_declaration(target_population=declaration.population),
        cells,
        tuple(source for source, _ in declaration.category_codes),
        declaration.population,
        declaration.period,
    )
    # Exercise the adapter directly so a shape failure is not concealed by the
    # separately known control-pin mismatch. No control check is replaced.
    family = fit.employment_gender_family(spec)
    assert type(family) is fit.ShareFamily, (
        "producer-admitted shape lost its fit family"
    )
    assert tuple(c.n for c in family.cells) == tuple(c.n for c in cells)
    assert all(c.targets == (Fraction(1, 4), Fraction(3, 4)) for c in family.cells)
    assert fit.fit_family_size((family,)) == len(cells)

    drawn = build_december_stock(
        *args,
        seed="SYN-joined-fit",
        destination=tmp_path / "drawn",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
    )
    assert [{k: v for k, v in row.items() if k != "gender"} for row in drawn.stock] == [
        {k: v for k, v in row.items() if k != "gender"} for row in absent.stock
    ]
    assert drawn.targets == absent.targets
    assert drawn.sidecar["counts"] == absent.sidecar["counts"]
    assert drawn.sidecar["continuation"] == absent.sidecar["continuation"]
    assert all(row["gender"] in declaration.codes for row in drawn.stock)
    source_codes = dict(declaration.category_codes)
    occupation_codes = dict(declaration.occupations)
    observed = tuple(
        tuple(
            sum(
                row["occupation_group"] == occupation_codes[cell.occupation]
                and row["gender"] == source_codes[category]
                for row in drawn.stock
            )
            for category in spec.categories
        )
        for cell in cells
    )
    assert tuple(sum(values) for values in observed) == tuple(c.n for c in family.cells)


def test_joined_gender_draw_uses_confirmed_code_weights(tmp_path):
    state, declaration = invented_gender(tmp_path)
    prepared = prepare_gender(state, declaration)

    class Draw:
        def __init__(self, value):
            self.value = value

        def randrange(self, total):
            assert total == 4
            return self.value

    # Exhaust the equiprobable integer outcomes, rather than estimating a law
    # from a sampled frequency. Each worker gets one separate RNG call.
    assert Counter(draw_gender(prepared, "1", "A", Draw(i)) for i in range(4)) == {
        "invented_g1": 1,
        "invented_g2": 3,
    }


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("second_period", "MISMATCHED_PERIOD"),
        ("metadata_disagreement", "MISMATCHED_PERIOD"),
        ("metadata_absent", "MISSING_DECLARATIONS"),
        ("missing_value", "MISSING_DECLARATIONS"),
        ("empty_value", "MISSING_DECLARATIONS"),
        ("non_text_value", "MISSING_DECLARATIONS"),
        ("bound_period", "MISMATCHED_PERIOD"),
    ],
)
def test_declared_gender_period_plants_precede_weight_access(tmp_path, plant, reason):
    state, declaration = admitted_gender(tmp_path, period_column=True)
    rows = [dict(row) for row in state.table.rows]
    if plant == "second_period":
        rows[-1]["invented_period"] = "2025"
    elif plant == "metadata_disagreement":
        for row in rows:
            row["invented_period"] = "2025"
    elif plant == "missing_value":
        rows[-1].pop("invented_period")
    elif plant == "empty_value":
        rows[-1]["invented_period"] = ""
    elif plant == "non_text_value":
        rows[-1]["invented_period"] = None
    # Invalid calibration weights must not conceal the period's closed gap.
    for row in rows:
        row["invented_weight"] = "invented_unread_weight"
    table = replace(
        state.table,
        rows=tuple(rows),
        period=None if plant == "metadata_absent" else state.table.period,
    )
    spec = fit.EmploymentGenderSpec(
        replace(state, table=table),
        share_declaration(target_population=declaration.population),
        tuple(fit.GenderFitCell(occ, "A", 100) for occ in ("1", "2", "3")),
        tuple(source for source, _ in declaration.category_codes),
        declaration.population,
        "2025" if plant == "bound_period" else declaration.period,
    )
    assert fit.employment_gender_family(spec) == reason


@pytest.mark.parametrize("period_column", [False, True])
@pytest.mark.parametrize("measure", ["whole", "share"])
def test_confirmed_source_mappings_and_separate_worker_stream(
    tmp_path, monkeypatch, period_column, measure
):
    from eii_custodian.worldgen.employment import stock

    state, declaration = admitted_gender(
        tmp_path / "gender", period_column=period_column
    )
    occupations = {"1": "2", "2": "3", "3": "1"}
    categories = {source: "syn_" + source for source, _ in declaration.category_codes}
    declaration = replace(
        declaration,
        occupations=tuple(
            (occupations[source], code) for source, code in declaration.occupations
        ),
        activities=(("B", "A"),),
        category_codes=tuple(
            (categories[source], code) for source, code in declaration.category_codes
        ),
        columns=tuple(
            (name, measure if kind == "whole" else kind)
            for name, kind in declaration.columns
        ),
        weight_kind=measure,
        normalisation="unit" if measure == "share" else "count",
    )
    rows = tuple(
        {
            **row,
            "invented_occ": occupations[row["invented_occ"]],
            "invented_act": "B",
            "invented_cat": categories[row["invented_cat"]],
            "invented_weight": str(Fraction(row["invented_weight"]) / 4)
            if measure == "share"
            else row["invented_weight"],
        }
        for row in state.table.rows
    )
    # Persist and re-admit decimal shares, retaining the original table shape.
    rows = tuple(
        {
            **row,
            "invented_weight": {"1/4": "0.25", "3/4": "0.75"}.get(
                row["invented_weight"], row["invented_weight"]
            ),
        }
        for row in rows
    )
    path = tmp_path / "gender/declared_format.json"
    document = json.loads(path.read_text())
    table = next(t for t in document["further_tables"] if t["role"] == "gender_mix")
    table["columns"] = [
        {"name": name, "kind": kind} for name, kind in declaration.columns
    ]
    path.write_text(json.dumps(document))
    with (tmp_path / "gender/invented_gender.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, [name for name, _ in declaration.columns])
        writer.writeheader()
        writer.writerows(rows)
    state = _load(tmp_path / "gender").gender
    prepared = prepare_gender(state, declaration)
    assert prepared.status == "drawn"
    args = one_activity_inputs(tmp_path)
    absent = stock.build_december_stock(
        *args,
        seed="SYN-joined-fit",
        destination=tmp_path / "absent",
        input_record=stock_record(args[1]),
    )
    streams = {}
    draws = []
    real_stream, real_draw = stock.stream, stock.draw_gender

    def record_stream(seed, name):
        rng = real_stream(seed, name)
        streams[name] = rng
        return rng

    def record_draw(prepared, occupation, activity, rng):
        assert rng is streams["gender"] and rng is not streams["nationality"]
        draws.append((occupation, activity))
        return real_draw(prepared, occupation, activity, rng)

    monkeypatch.setattr(stock, "stream", record_stream)
    monkeypatch.setattr(stock, "draw_gender", record_draw)
    drawn = stock.build_december_stock(
        *args,
        seed="SYN-joined-fit",
        destination=tmp_path / "drawn",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
    )
    assert Counter(draws) == Counter(
        (r["occupation_group"], r["activity"]) for r in absent.targets
    )
    assert [{k: v for k, v in r.items() if k != "gender"} for r in drawn.stock] == [
        {k: v for k, v in r.items() if k != "gender"} for r in absent.stock
    ]
    assert drawn.targets == absent.targets
    assert drawn.sidecar["counts"] == absent.sidecar["counts"]
    assert drawn.sidecar["continuation"] == absent.sidecar["continuation"]
    denominators = Counter(
        (r["occupation_group"], r["activity"]) for r in absent.targets
    )
    spec = fit.EmploymentGenderSpec(
        state,
        share_declaration(target_population=declaration.population),
        tuple(
            fit.GenderFitCell(source, "B", denominators[code, "A"])
            for source, code in declaration.occupations
        ),
        tuple(source for source, _ in declaration.category_codes),
        declaration.population,
        declaration.period,
    )
    family = fit.employment_gender_family(spec)
    assert type(family) is fit.ShareFamily
    assert len(family.cells) == 3 and all(c.n == 1 for c in family.cells)
    assert all(c.targets == (Fraction(1, 4), Fraction(3, 4)) for c in family.cells)
    assert all(row["gender"] in declaration.codes for row in drawn.stock)
    register_keys = {
        row["establishment_id"]: row["registration_number"] for row in absent.stock
    }
    stock.validate_stock(
        drawn.stock,
        register_keys,
        gender_declaration=declaration,
        gender_status="drawn",
    )
    for field in ("sex", "age", "place_key"):
        with pytest.raises(ValueError, match=r"^stock_schema$"):
            stock.validate_stock(
                ({**drawn.stock[0], field: "syn_forbidden"},),
                register_keys,
                gender_declaration=declaration,
                gender_status="drawn",
            )
    assert fit.fixed_outcome("F6", (Fraction(0),), (Fraction(0),)) == fit.PASS
    assert (
        fit.fixed_outcome("F6", (Fraction(1),), (Fraction(0),)) == "FIT_EXACT_MISMATCH"
    )
    for changes in ({"origin": "public"}, {"record_join": True}):
        with pytest.raises(
            fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"
        ):
            fit.employment_gender_family(replace(spec, **changes))


def joined_law_plan(tmp_path):
    """Direct numerical-law fixture; live control verification is never replaced."""
    state, declaration = admitted_gender(tmp_path, period_column=True)
    spec = fit.EmploymentGenderSpec(
        state,
        share_declaration(target_population=declaration.population),
        tuple(
            fit.GenderFitCell(occ, "A", n)
            for occ, n in zip(("1", "2", "3"), (40, 50, 60), strict=True)
        ),
        tuple(source for source, _ in declaration.category_codes),
        declaration.population,
        declaration.period,
    )
    gender = fit.employment_gender_family(spec)
    assert type(gender) is fit.ShareFamily
    target = (Fraction(1, 4), Fraction(3, 4))
    families = []
    for name in fit.DRAWN_FAMILIES:
        if name == "EMPLOYMENT_GENDER":
            continue
        method = "iid_equal_weight"
        cell = fit.ShareCellSpec(40, target)
        if name == "NATIONALITY":
            method = "without_replacement"
            cell = replace(cell, population=80, marked=(20, 60))
        elif name == "MOVEMENT_AGE":
            cell = replace(
                cell, targets=(Fraction(1, 4), Fraction(1, 4), Fraction(1, 2))
            )
        elif name in {"MOVEMENT_GENDER", "LEAVERS", "ACCOMMODATION"}:
            method = "weighted_independent"
            cell = replace(cell, units=((2, target),) * 20, weighted_computable=True)
        elif name == "STALENESS":
            method = "deterministic_allocation"
        families.append(
            fit.ShareFamily(
                name, share_declaration(mechanism=method, rounding="half_even"), (cell,)
            )
        )
    # prepare_fit appends the privately bound gender family after the declared
    # non-gender families; use the same declaration order in this unit fixture.
    families = (*families, gender)
    assert fit.fit_family_size(families) == 11
    return fit.FitPlan(fit.load_roster(), families, 11, employment_gender=spec)


def independent_acceptance(cell, method, category, cutoff):
    n, t = cell.n, cell.targets[category]
    if method == "without_replacement":
        marked, population = cell.marked[category], cell.population
        pmf = {
            k: Fraction(
                comb(marked, k) * comb(population - marked, n - k), comb(population, n)
            )
            for k in range(max(0, n - population + marked), min(marked, n) + 1)
        }
    elif method == "weighted_independent":
        # The declared fixture has twenty independent, two-trip units.
        pmf = {
            2 * k: Fraction(comb(20, k)) * t**k * (1 - t) ** (20 - k) for k in range(21)
        }
    else:
        pmf = {
            k: Fraction(comb(n, k)) * t**k * (1 - t) ** (n - k) for k in range(n + 1)
        }
    return {
        k
        for k, mass in pmf.items()
        if mass > 0
        and sum(p for v, p in pmf.items() if v <= k) >= cutoff
        and sum(p for v, p in pmf.items() if v >= k) >= cutoff
    }


def test_complete_joined_family_and_all_affected_exact_limits(tmp_path):
    plan = joined_law_plan(tmp_path)
    cutoff = Fraction(1, 440)
    assert fit.tail_level(plan.family_size) == cutoff
    without_gender = tuple(f for f in plan.shares if f.check_id != "EMPLOYMENT_GENDER")
    assert fit.fit_family_size(without_gender) == 8
    # Eligibility and exact allocation do not acquire stochastic tests.
    ineligible = replace(
        plan.shares[0], cells=(replace(plan.shares[0].cells[0], eligible=False),)
    )
    assert fit.fit_family_size((ineligible,)) == 0
    for family in plan.shares:
        method = family.declaration.mechanism
        baseline = [tuple(round(c.n * t) for t in c.targets) for c in family.cells]
        for index, cell in enumerate(family.cells):
            if method == "deterministic_allocation":
                assert (
                    fit.share_outcome(plan, family.check_id, tuple(baseline))
                    == fit.PASS
                )
                assert (
                    fit.share_outcome(plan, family.check_id, ((11, 29),))
                    == "FIT_EXACT_MISMATCH"
                )
                continue
            accepted = [
                independent_acceptance(cell, method, i, cutoff)
                for i in range(len(cell.targets))
            ]
            if method == "iid_equal_weight":
                for i, target in enumerate(cell.targets):
                    assert fit.binomial_limits(cell.n, target, cutoff) == (
                        min(accepted[i]),
                        max(accepted[i]),
                    )
            for first in range(cell.n + 1):
                seconds = (
                    range(cell.n - first + 1)
                    if len(cell.targets) == 3
                    else (cell.n - first,)
                )
                for second in seconds:
                    values = (
                        (first, second, cell.n - first - second)
                        if len(cell.targets) == 3
                        else (first, second)
                    )
                    expected = (
                        fit.PASS
                        if all(
                            v in allowed
                            for v, allowed in zip(values, accepted, strict=True)
                        )
                        else fit.OUT
                    )
                    observed = list(baseline)
                    observed[index] = values
                    assert (
                        fit.share_outcome(plan, family.check_id, tuple(observed))
                        == expected
                    )
            if method == "weighted_independent":
                wrong = replace(
                    family,
                    declaration=replace(
                        family.declaration, mechanism="iid_equal_weight"
                    ),
                )
                forged = replace(
                    plan, shares=tuple(wrong if f is family else f for f in plan.shares)
                )
                assert (
                    fit.share_outcome(forged, family.check_id, tuple(baseline))
                    == "MISSING_METHOD"
                )
    gender = next(f for f in plan.shares if f.check_id == "EMPLOYMENT_GENDER")
    uniform = tuple((c.n // 2, c.n - c.n // 2) for c in gender.cells)
    assert fit.share_outcome(plan, "EMPLOYMENT_GENDER", uniform) == fit.OUT


def test_final_pay_membership_medians_and_spread_ignore_authorised_gender(tmp_path):
    from decimal import Decimal

    from custodian.tests.test_calibration_fit import pay_evidence

    from eii_custodian.worldgen.wages.coverage import (
        classify_coverage,
        spread_memberships,
    )

    directory = tmp_path / "pay"
    directory.mkdir()
    evidence = pay_evidence(directory)
    state, declaration = admitted_gender(tmp_path / "gender", period_column=True)
    directory = tmp_path / "drawn"
    directory.mkdir()
    args = list(stock_inputs(directory))
    args[1] = replace(
        args[1],
        workforce=(
            replace(args[1].workforce[0], employees=4, salary_level_qar=Decimal(3000)),
        ),
        declared_format=evidence.declared,
    )
    drawn = build_december_stock(
        *args,
        seed="SYN-stock",
        destination=directory / "stock",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
    )
    assert drawn.targets == evidence.stock.targets
    assert [{k: v for k, v in r.items() if k != "gender"} for r in drawn.stock] == [
        {k: v for k, v in r.items() if k != "gender"} for r in evidence.stock.stock
    ]
    assert spread_memberships(drawn.stock, evidence.employers) == spread_memberships(
        evidence.stock.stock, evidence.employers
    )
    assert (
        classify_coverage(drawn.stock, evidence.employers, evidence.policy)
        == evidence.pay.coverage
    )
    e = replace(evidence, stock=drawn)
    assert (
        fit.pay_outcomes(e)
        == fit.pay_outcomes(evidence)
        == {"SPREAD": fit.OUT, "MEANS": "MISSING_DECLARATIONS"}
    )
    # A constant invented series and final reference form a clean fit control.
    salary = replace(
        e.further.salary,
        rows=tuple({**r, "pay": "3000"} for r in e.further.salary.rows),
    )
    rows = tuple(
        {**r, "reference_net_qar": "3000", "reference_basic_qar": "3000"}
        for r in e.pay.reference
    )
    e = replace(
        e, further=replace(e.further, salary=salary), pay=replace(e.pay, reference=rows)
    )
    assert fit.pay_outcomes(e)["SPREAD"] == fit.PASS
    for plant in (
        rows[:-1],
        (*rows, rows[0]),
        ({**rows[0], "establishment_id": "SYN-other"}, *rows[1:]),
        tuple({**r, "reference_net_qar": "3001"} for r in rows),
    ):
        assert (
            fit.pay_outcomes(replace(e, pay=replace(e.pay, reference=plant)))["SPREAD"]
            == "FIT_EXACT_MISMATCH"
        )
    # Retain the exact net median while moving both tails outside q/2.
    changed = tuple(
        {**r, "reference_basic_qar": value, "reference_net_qar": value}
        for r, value in zip(rows, ("2000", "3000", "3000", "4000"), strict=True)
    )
    assert (
        fit.pay_outcomes(replace(e, pay=replace(e.pay, reference=changed)))["SPREAD"]
        == fit.OUT
    )
    assert e.pay.spread_status == e.pay.mean_status == "pending S4-T12"


def test_joined_live_plan_freezes_the_complete_family_before_observations(tmp_path):
    unit_plan = joined_law_plan(tmp_path)
    raw = tuple(f for f in unit_plan.shares if f.check_id != "EMPLOYMENT_GENDER")
    # This is the normal live entry, including the unmodified control verifier.
    plan = fit.prepare_fit(
        fit.load_roster(), raw, employment_gender=unit_plan.employment_gender
    )
    assert plan == unit_plan and plan.family_size == 11
    observations = tuple(
        (
            family.check_id,
            tuple(tuple(round(c.n * t) for t in c.targets) for c in family.cells),
        )
        for family in plan.shares
    )
    grant = fit.SandboxGrant(frozenset({"invented"}), "test")
    summary = fit.evaluate_fit(
        plan,
        fit.FitInputs(shares=observations, further=_load(tmp_path)),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    # No draw is declared here, so the nationality counts prove nothing.
    assert {row.check_id for row in summary.checks} == (
        set(fit.DRAWN_FAMILIES) - {"NATIONALITY"}
    )
    assert ("NATIONALITY", "MISSING_DECLARATIONS") in {
        (gap.check_id, gap.gap_reason) for gap in summary.gaps
    }
    assert all(row.passed for row in summary.checks)
    assert not summary.complete  # Missing fixed checks and open methods stay gaps.


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("second_period", "MISMATCHED_PERIOD"),
        ("metadata_disagreement", "MISMATCHED_PERIOD"),
        ("metadata_absent", "MISSING_DECLARATIONS"),
    ],
)
def test_live_period_gaps_never_access_gender_observations(tmp_path, plant, reason):
    unit_plan = joined_law_plan(tmp_path)
    spec = unit_plan.employment_gender
    rows = tuple(
        {
            **row,
            "invented_period": "2025"
            if plant == "metadata_disagreement"
            or (plant == "second_period" and index == 0)
            else "2026",
        }
        for index, row in enumerate(spec.state.table.rows)
    )
    state = replace(
        spec.state,
        table=replace(
            spec.state.table,
            rows=rows,
            period=None if plant == "metadata_absent" else "2026",
        ),
    )
    plan = fit.prepare_fit(
        fit.load_roster(), employment_gender=replace(spec, state=state)
    )
    assert not plan.shares and plan.family_size == 0

    class Poison:
        def __len__(self):
            raise AssertionError("gender observations read after a period gap")

        def __iter__(self):
            raise AssertionError("gender observations read after a period gap")

    grant = fit.SandboxGrant(frozenset({"invented"}), "test")
    summary = fit.evaluate_fit(
        plan,
        fit.FitInputs(
            shares=(("EMPLOYMENT_GENDER", Poison()),),
            further=replace(_load(tmp_path), gender=state),
        ),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    assert (
        next(
            row.gap_reason
            for row in summary.gaps
            if row.check_id == "EMPLOYMENT_GENDER"
        )
        == reason
    )
    assert not any(row.check_id == "EMPLOYMENT_GENDER" for row in summary.checks)


@pytest.mark.parametrize(
    "path",
    [
        "custodian/src/eii_custodian/worldgen/employment/stock.py",
        "custodian/src/eii_custodian/mobility/finalize.py",
    ],
)
def test_joined_producer_one_byte_append_keeps_control_refusal(path):
    fit.verify_controls()  # Positive control prevents an unrelated mismatch hiding this plant.
    reached = []

    def read(name):
        reached.append(name)
        return fit.control_bytes(name) + (b"\n" if name == path else b"")

    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_CONTROL_CHANGED$"
    ) as caught:
        fit.verify_controls(read_bytes=read)
    assert caught.value.args == ("FIT_CONTROL_CHANGED",)
    assert reached[-1] == path
