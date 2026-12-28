"""S4-T12 joined-producer re-checks; invented admitted inputs only."""

import csv
import json
from dataclasses import replace
from fractions import Fraction
from math import comb

import pytest
from custodian.tests.test_calibration_fit import declaration as share_declaration
from custodian.tests.test_calibration_further import _load
from custodian.tests.test_calibration_selection import _further

from eii_custodian.worldgen.calibration import fit


def admitted_gender(directory):
    """S4-T11 table with the declared period in each row, before any draw."""
    categories = ("syn_alpha", "syn_beta")
    _further(directory, period="2026", population="covered_private")
    columns = (
        ("invented_occ", "occupation_group"),
        ("invented_act", "activity"),
        ("invented_cat", "category"),
        ("invented_weight", "whole"),
        ("invented_period", "period"),
    )
    path = directory / "declared_format.json"
    document = json.loads(path.read_text())
    document["further_tables"].append(
        {
            "role": "gender_mix",
            "file": "invented_gender.csv",
            "population": "covered_private",
            "period": "2026",
            "columns": [{"name": name, "kind": kind} for name, kind in columns],
        }
    )
    path.write_text(json.dumps(document))
    with (directory / "invented_gender.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([name for name, _ in columns])
        for occupation in ("1", "2", "3"):
            for category, weight in zip(categories, (1, 3), strict=True):
                writer.writerow([occupation, "A", category, weight, "2026"])
    return _load(directory).gender, categories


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
    state, categories = admitted_gender(tmp_path)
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
        share_declaration(target_population="covered_private"),
        tuple(fit.GenderFitCell(occ, "A", 100) for occ in ("1", "2", "3")),
        categories,
        "covered_private",
        "2025" if plant == "bound_period" else "2026",
    )
    assert fit.employment_gender_family(spec) == reason


def joined_law_plan(tmp_path):
    """Direct numerical-law fixture; live control verification is never replaced."""
    state, categories = admitted_gender(tmp_path)
    spec = fit.EmploymentGenderSpec(
        state,
        share_declaration(target_population="covered_private"),
        tuple(
            fit.GenderFitCell(occ, "A", n)
            for occ, n in zip(("1", "2", "3"), (40, 50, 60), strict=True)
        ),
        categories,
        "covered_private",
        "2026",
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
    assert {row.check_id for row in summary.checks} == set(fit.DRAWN_FAMILIES)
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
