"""Pay-check declarations of the fit; invented inputs only."""

from __future__ import annotations

from dataclasses import astuple, fields, replace
from fractions import Fraction as F
from pathlib import Path

import pytest
from custodian.tests.worldgen.test_sealed_world_fidelity import history

from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen import fit_inputs as assembling
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.sealed import canonical, sha256
from eii_custodian.worldgen.wages.check_declarations import (
    VERSION,
    PayCheckDeclaration,
    declare_pay_checks,
)

GRANT = SandboxGrant(frozenset({"invented"}), "invented")
PAY_IDS = ("F9", "F10", "F11", "F12", "F13", "SPREAD", "MEANS")
PLACEHOLDERS = frozenset(
    {
        "declared_final_universe",
        "declared_units",
        "producer_declared_permitted_grain",
        "producer_declared_source_period",
    }
)
RECORD_FIELDS = tuple(field.name for field in fields(PayCheckDeclaration))
FORBIDDEN_AMOUNTS = (
    "31579",
    "31,579",
    "1000",
    "1,000",
    "800",
    "10%",
    "15%",
    "within 10",
    "within 15",
)


def _evaluate(plan: fit.FitPlan, inputs: fit.FitInputs) -> fit.FitSummary:
    return fit.evaluate_fit(
        plan,
        inputs,
        grant=GRANT,
        needed_mounts=GRANT.mounts,
        needed_role=GRANT.role,
    )


def _entry(check_id: str) -> fit.CheckEntry:
    return next(row for row in fit.load_roster() if row.check_id == check_id)


def _f9_failing() -> fit.FixedEvidence:
    return fit.FixedEvidence("F9", (F(1),), (F(0),), declaration=_entry("F9"))


def test_declare_pay_checks_returns_the_seven_in_closed_order() -> None:
    declared = declare_pay_checks()
    assert type(declared) is tuple
    assert tuple(item.check_id for item in declared) == PAY_IDS
    assert all(type(item) is PayCheckDeclaration for item in declared)
    assert all(item.version == VERSION for item in declared)
    for item in declared:
        for name in RECORD_FIELDS:
            value = getattr(item, name)
            assert type(value) is str and value.strip() == value and value


def test_a_changed_sentence_needs_a_new_version() -> None:
    """Every word of the seven is held here, so none changes unseen."""
    words = canonical([list(astuple(row)) for row in declare_pay_checks()])
    assert (VERSION, sha256(words)) == (
        "s4t03.paychecks.v1",
        "d4b5282ea4870a7501959787bb2e83c82645d698c4c3fb9bbd8492a94c620ae6",
    )


def test_each_unit_fits_its_numerator_and_denominator() -> None:
    by_id = {item.check_id: item for item in declare_pay_checks()}
    assert by_id["F11"].units == "QAR/month"
    assert by_id["F13"].units == "QAR/year"
    assert by_id["F11"].units != by_id["F13"].units
    assert "month" in by_id["F11"].numerator or "monthly" in by_id["F11"].numerator
    assert "annual" in by_id["F13"].numerator or "year" in by_id["F13"].numerator
    assert by_id["SPREAD"].units == "QAR/month"
    assert by_id["MEANS"].units == "QAR/month"
    assert "record" in by_id["F9"].units
    assert "record" in by_id["F10"].units
    assert "order" in by_id["F12"].units
    assert (
        "level" not in by_id["F12"].comparison or "no level" in by_id["F12"].comparison
    )


def test_f13_is_annual_and_f11_is_monthly() -> None:
    by_id = {item.check_id: item for item in declare_pay_checks()}
    assert "QAR/year" == by_id["F13"].units
    assert "QAR/month" == by_id["F11"].units
    assert "annual" in by_id["F13"].comparison
    assert "monthly" in by_id["F11"].comparison
    assert "never" in by_id["F13"].comparison or "not" in by_id["F13"].eligibility


def test_a_mean_says_over_whom_and_from_which_month() -> None:
    by_id = {item.check_id: item for item in declare_pay_checks()}
    for check_id in ("F11", "F13", "MEANS"):
        text = " ".join(
            (
                by_id[check_id].population,
                by_id[check_id].eligibility,
                by_id[check_id].denominator,
            )
        )
        assert "covered" in text
        assert "leave open whether a month without pay counts" in text
        assert "without pay is out" not in text
        assert "outside" in text
    assert "2025" in by_id["F11"].period or "2025" in by_id["F11"].eligibility
    assert by_id["F11"].population == "covered_private"
    assert "all workers" not in by_id["F11"].population


def test_f12_is_an_order_of_means_and_no_level() -> None:
    item = next(row for row in declare_pay_checks() if row.check_id == "F12")
    assert "order" in item.comparison
    assert "no level" in item.comparison
    assert "order" in item.units


def test_spread_says_basic_and_net_apart_the_group_and_the_ratio() -> None:
    item = next(row for row in declare_pay_checks() if row.check_id == "SPREAD")
    text = " ".join(
        (
            item.numerator,
            item.denominator,
            item.population,
            item.eligibility,
            item.comparison,
        )
    )
    assert "basic" in text and "net" in text
    assert "apart" in text
    assert "occupation" in text and "activity" in text and "band" in text
    assert "divided" in text or "ratio" in text or "/" in item.comparison


def test_no_declaration_holds_a_pay_amount_target_or_tolerance_number() -> None:
    blob = " ".join(
        getattr(item, name) for item in declare_pay_checks() for name in RECORD_FIELDS
    )
    for token in FORBIDDEN_AMOUNTS:
        assert token not in blob
    roster = {row.check_id: row for row in fit.load_roster()}
    for item in declare_pay_checks():
        assert item.tolerance_ref == roster[item.check_id].tolerance_ref


def test_roster_fields_match_where_the_roster_names_a_real_value() -> None:
    roster = {row.check_id: row for row in fit.load_roster()}
    for item in declare_pay_checks():
        entry = roster[item.check_id]
        assert item.check_id == entry.check_id
        assert item.method == entry.method
        assert item.tolerance_ref == entry.tolerance_ref
        for name in ("population", "period", "units", "estimator"):
            roster_value = getattr(entry, name)
            if roster_value not in PLACEHOLDERS:
                assert getattr(item, name) == roster_value


def test_each_denominator_fits_what_the_roster_divides_by() -> None:
    """The roster names three real denominators; each is said in words here."""
    roster = {row.check_id: row.denominator for row in fit.load_roster()}
    by_id = {item.check_id: item for item in declare_pay_checks()}
    assert roster["F11"] == "covered_worker_months"
    assert by_id["F11"].denominator == "covered worker-months of those same months"
    # The roster names the groups that are judged; the declaration keeps them as
    # the population and names the owner's value as what the ratio divides by.
    assert roster["SPREAD"] == (
        "nonempty_occupation_actual_activity_world_band_basic_net"
    )
    assert by_id["SPREAD"].population == (
        "covered jobs of each nonempty spread group of occupation group, "
        "actual activity and world band"
    )
    assert "basic and net apart" in by_id["SPREAD"].eligibility
    assert by_id["SPREAD"].denominator.startswith("the declared value of the owner")
    # So too for the means: the workers of the source, and its published mean.
    assert roster["MEANS"] == "source_own_covered_workers"
    assert by_id["MEANS"].population == (
        "covered workers of the admitted Public mean's own population"
    )
    assert by_id["MEANS"].denominator.startswith("the admitted Public monthly mean")


def test_a_blank_field_is_refused_by_the_record() -> None:
    item = declare_pay_checks()[0]
    for name in RECORD_FIELDS:
        with pytest.raises(Exception, match=r"FIT_SPEC_MISSING"):
            replace(item, **{name: ""})
        with pytest.raises(Exception, match=r"FIT_SPEC_MISSING"):
            replace(item, **{name: " "})


def test_the_whole_way_with_and_without_the_declarations(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    _, head = history(root)
    declared = declare_pay_checks()
    failing = _f9_failing()

    frozen_without = fidelity.prepare_fidelity(root, head, ())
    without = fidelity.evaluate_fidelity(
        root,
        frozen_without,
        lambda _undeclared: fit.FitInputs(fixed=(failing,)),
        tmp_path / "without.json",
        grant=GRANT,
        needed_mounts=GRANT.mounts,
        needed_role=GRANT.role,
    )
    assert fit.FitGapRow("F9", "MISSING_DECLARATIONS") in without.gaps
    assert all(row.check_id != "F9" for row in without.checks)

    frozen_with = fidelity.prepare_fidelity(root, head, (), pay_checks=declared)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_EXACT_MISMATCH$"):
        fidelity.evaluate_fidelity(
            root,
            frozen_with,
            lambda _undeclared: fit.FitInputs(fixed=(failing,), pay_checks=declared),
            tmp_path / "with.json",
            grant=GRANT,
            needed_mounts=GRANT.mounts,
            needed_role=GRANT.role,
        )


@pytest.mark.parametrize("check_id", PAY_IDS)
@pytest.mark.parametrize("field", RECORD_FIELDS)
def test_a_changed_word_refuses_and_changes_the_hash(
    tmp_path: Path, check_id: str, field: str
) -> None:
    root = tmp_path / "repo"
    _, head = history(root)
    declared = declare_pay_checks()
    frozen = fidelity.prepare_fidelity(root, head, (), pay_checks=declared)
    changed = tuple(
        replace(item, **{field: getattr(item, field) + "x"})
        if item.check_id == check_id
        else item
        for item in declared
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(fit.load_roster(), pay_checks=changed)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fidelity.prepare_fidelity(root, head, (), pay_checks=changed)
    altered_plan = replace(frozen.plan, pay_checks=changed)
    assert fidelity._declaration_hash(altered_plan) != frozen.declaration_sha256


def test_a_part_of_the_seven_refuses() -> None:
    declared = declare_pay_checks()
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(fit.load_roster(), pay_checks=declared[:-1])


def test_another_order_refuses() -> None:
    declared = declare_pay_checks()
    swapped = (declared[1], declared[0], *declared[2:])
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(fit.load_roster(), pay_checks=swapped)


def test_a_doubled_declaration_refuses() -> None:
    declared = declare_pay_checks()
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(fit.load_roster(), pay_checks=(*declared, declared[0]))


def test_another_type_refuses() -> None:
    declared = declare_pay_checks()
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(fit.load_roster(), pay_checks=list(declared))
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(fit.load_roster(), pay_checks=declared[0])


def test_inputs_and_plan_must_carry_the_same_declarations() -> None:
    declared = declare_pay_checks()
    plan = fit.prepare_fit(fit.load_roster(), pay_checks=declared)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _evaluate(plan, fit.FitInputs())
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _evaluate(
            fit.prepare_fit(fit.load_roster()), fit.FitInputs(pay_checks=declared)
        )
    changed = (replace(declared[0], method=declared[0].method + "x"), *declared[1:])
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _evaluate(plan, fit.FitInputs(pay_checks=changed))


def test_a_plan_without_declarations_does_not_judge_f9() -> None:
    plan = fit.prepare_fit(fit.load_roster())
    summary = _evaluate(plan, fit.FitInputs(fixed=(_f9_failing(),)))
    assert fit.FitGapRow("F9", "MISSING_DECLARATIONS") in summary.gaps
    assert all(row.check_id != "F9" for row in summary.checks)


@pytest.mark.parametrize("bound", (False, True))
@pytest.mark.parametrize("refusal_first", (False, True))
def test_a_refusal_beside_a_judgement_stands_without_declarations(
    bound: bool, refusal_first: bool
) -> None:
    from custodian.tests.test_calibration_fit_guards import (
        private_anchor,
        public_anchor,
    )

    public = public_anchor()
    good = (public, private_anchor(public), "MEANS", fit.SourcePolicy())
    joined = (*good[:3], fit.SourcePolicy(record_join=True))
    matches = (joined, good) if refusal_first else (good, joined)
    declared = declare_pay_checks() if bound else None
    plan = fit.prepare_fit(fit.load_roster(), pay_checks=declared)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_RECORD_JOIN_FORBIDDEN$"):
        _evaluate(plan, fit.FitInputs(matches=matches, pay_checks=declared))


@pytest.mark.parametrize("check_id", ("F9", "F10", "F11", "F12", "F13"))
@pytest.mark.parametrize("missed", (F(0), F(3)))
def test_no_fixed_pay_check_is_judged_without_declarations(
    check_id: str, missed: F
) -> None:
    target = F(0) if check_id in {"F9", "F10"} else F(2)
    evidence = fit.FixedEvidence(
        check_id, (target + missed,), (target,), declaration=_entry(check_id)
    )
    summary = _evaluate(
        fit.prepare_fit(fit.load_roster()), fit.FitInputs(fixed=(evidence,))
    )
    assert fit.FitGapRow(check_id, "MISSING_DECLARATIONS") in summary.gaps


def test_a_plan_without_declarations_does_not_judge_spread(tmp_path: Path) -> None:
    from custodian.tests.test_calibration_fit import pay_evidence

    evidence = pay_evidence(tmp_path)
    plan = fit.prepare_fit(fit.load_roster())
    summary = _evaluate(plan, fit.FitInputs(pay=evidence))
    assert fit.FitGapRow("SPREAD", "MISSING_DECLARATIONS") in summary.gaps
    assert all(row.check_id != "SPREAD" for row in summary.checks)
    judged = _evaluate(
        fit.prepare_fit(fit.load_roster(), pay_checks=declare_pay_checks()),
        fit.FitInputs(pay=evidence, pay_checks=declare_pay_checks()),
    )
    assert any(row.check_id == "SPREAD" for row in judged.checks)


def test_prepare_fit_takes_none_or_exactly_the_seven() -> None:
    assert fit.prepare_fit(fit.load_roster()).pay_checks is None
    declared = declare_pay_checks()
    plan = fit.prepare_fit(fit.load_roster(), pay_checks=declared)
    assert plan.pay_checks == declared


def test_fit_inputs_carries_the_declarations_or_refuses_another_type() -> None:
    declared = declare_pay_checks()
    carried = assembling.fit_inputs(pay_checks=declared)
    assert carried.pay_checks == declared
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        assembling.fit_inputs(pay_checks=list(declared))
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        assembling.fit_inputs(pay_checks=(declared[0], "invented"))
