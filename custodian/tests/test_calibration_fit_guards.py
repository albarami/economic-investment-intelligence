"""S4-T12 gaps, lineage, value-free output and control identity on invented data."""

import json
import shutil
from dataclasses import fields, is_dataclass, replace
from fractions import Fraction as F
from itertools import permutations
from pathlib import Path

import pytest
from custodian.tests.test_calibration_fit import cell, declaration, plan_for
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration import fit, fit_report
from eii_custodian.worldgen.wages.check_declarations import declare_pay_checks

ROSTER = "custodian/worldgen/calibration_fit_roster.yaml"
CONTROLS = (
    "core/src/eii_core/calc/exact.py",
    "custodian/src/eii_custodian/privacy/rules.toml",
    "custodian/src/eii_custodian/privacy/rules_config.py",
    "custodian/src/eii_custodian/worldgen/employment/allocation.py",
    "custodian/src/eii_custodian/worldgen/employment/stock.py",
    "custodian/src/eii_custodian/worldgen/calibration/table.py",
    "custodian/src/eii_custodian/worldgen/wages/levels.py",
    "custodian/src/eii_custodian/worldgen/wages/reference.py",
    "custodian/src/eii_custodian/mobility/finalize.py",
    "custodian/src/eii_custodian/mobility/panel.py",
    "custodian/src/eii_custodian/mobility/visitors.py",
    "custodian/src/eii_custodian/mobility/declarations.py",
    "custodian/src/eii_custodian/mobility/cache_admission.py",
)
CHECKS = (
    *(f"F{i}" for i in range(1, 17)),
    "SIZE",
    "CENSUS",
    "NATIONALITY",
    "EMPLOYMENT_GENDER",
    "SPREAD",
    "MEANS",
    "F19",
    "F20",
    "F21",
    "MOVEMENT_AGE",
    "MOVEMENT_GENDER",
    "MOVEMENT_NATIONALITY",
    "INTERNATIONAL_VISITORS",
    "JOINERS",
    "LEAVERS",
    "ACCOMMODATION",
    "STALENESS",
    "UNKNOWN_HOUSING",
    "OTHER_CORRELATIONS",
    "H1",
    "H2",
    "H3",
    "X1",
)
OPEN = {
    "F19": "MISSING_TOLERANCE",
    "F21": "MISSING_TOLERANCE",
    "X1": "MISSING_TOLERANCE",
    "INTERNATIONAL_VISITORS": "MISSING_METHOD",
    "OTHER_CORRELATIONS": "MISSING_METHOD",
    "EMPLOYMENT_GENDER": "NOT_DRAWN",
}


def evaluate(plan, inputs):
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    return fit.evaluate_fit(
        plan, inputs, grant=grant, needed_mounts=grant.mounts, needed_role=grant.role
    )


@pytest.mark.parametrize("check", CHECKS)
def test_each_missing_declaration_is_a_gap(check):
    roster = fit.load_roster()
    assert tuple(e.check_id for e in roster) == CHECKS
    entries = {e.check_id: e for e in roster}
    expected = OPEN.get(check, "MISSING_DECLARATIONS")
    assert entries[check].gap == expected
    # An independent exact control must still run. Withhold just the named
    # declaration, leaving matching numbers that would tempt a false pass.
    control = "F9" if check == "F6" else "F6"
    evidence = (
        fit.FixedEvidence(control, (F(0),), (F(0),), declaration=entries[control]),
        fit.FixedEvidence(check, (F(0),), (F(0),), declaration=entries[check]),
    )
    declared = declare_pay_checks()
    summary = evaluate(
        fit.prepare_fit(roster, pay_checks=declared),
        fit.FitInputs(
            fixed=(evidence[0], replace(evidence[1], declaration=None)),
            pay_checks=declared,
        ),
    )
    assert summary.checks == (
        fit.FitCheckRow(control, entries[control].tolerance_ref, True),
    )
    assert [row.gap_reason for row in summary.gaps if row.check_id == check] == [
        expected
    ]
    assert not summary.complete
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REQUIRED_CHECK_MISSING$"):
        fit.require_fit_acceptance(summary)


def test_without_any_evidence_the_whole_roster_is_withheld():
    plan = fit.prepare_fit(fit.load_roster())
    summary = evaluate(plan, fit.FitInputs())
    assert not summary.complete and not summary.checks
    assert summary.gaps == tuple(
        fit.FitGapRow(name, OPEN.get(name, "MISSING_DECLARATIONS")) for name in CHECKS
    )


@pytest.mark.parametrize(
    "check", ["F3", "F19", "F21", "X1", "INTERNATIONAL_VISITORS", "OTHER_CORRELATIONS"]
)
def test_ready_made_target_cannot_fill_an_open_check(check):
    plan = fit.prepare_fit(fit.load_roster())
    entry = next(row for row in plan.roster if row.check_id == check)
    evidence = fit.FixedEvidence(check, (F(1),), (F(1),), declaration=entry)
    summary = evaluate(plan, fit.FitInputs(fixed=(evidence,)))
    assert fit.FitGapRow(check, entry.gap) in summary.gaps
    assert not summary.checks
    forged = replace(
        summary,
        checks=(fit.FitCheckRow(check, entry.tolerance_ref, True),),
        gaps=tuple(row for row in summary.gaps if row.check_id != check),
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.report_document(forged)


def test_missing_nationality_method_is_a_gap_without_observation_access():
    family = fit.ShareFamily("NATIONALITY", None, (cell(),))
    plan = fit.prepare_fit(fit.load_roster(), (family,))
    result = evaluate(plan, fit.FitInputs(shares=(("NATIONALITY", None),)))
    assert fit.FitGapRow("NATIONALITY", "MISSING_METHOD") in result.gaps
    assert not result.checks and not result.complete


def test_one_pinned_roster_read_before_observations(tmp_path, monkeypatch):
    root = fit.repository_root()
    path = tmp_path / ROSTER
    path.parent.mkdir(parents=True)
    shutil.copyfile(root / ROSTER, path)
    for name in CONTROLS:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, tmp_path / name)
    monkeypatch.setattr(fit, "repository_root", lambda: tmp_path)
    events = []
    original = Path.read_bytes

    def read(file):
        if file.name == path.name:
            events.append("roster")
        return original(file)

    class Observations:
        def __iter__(self):
            events.append("observations")
            return iter(())

    monkeypatch.setattr(Path, "read_bytes", read)
    summary = evaluate(
        fit.prepare_fit(fit.load_roster()), fit.FitInputs(fixed=Observations())
    )
    fit_report.report_document(summary)
    assert events == ["roster", "observations"]


@pytest.mark.parametrize("fault", ["missing", "changed"])
def test_roster_bytes_must_verify_before_parsing(tmp_path, monkeypatch, fault):
    path = tmp_path / ROSTER
    if fault == "changed":
        path.parent.mkdir(parents=True)
        path.write_bytes((fit.repository_root() / ROSTER).read_bytes() + b" ")
    monkeypatch.setattr(fit, "repository_root", lambda: tmp_path)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.load_roster()


def test_drawn_values_never_appear_in_reports_objects_or_errors(
    tmp_path, capsys, caplog
):
    roster = fit.load_roster()
    declared = declare_pay_checks()
    plan = fit.prepare_fit(roster, pay_checks=declared)
    entry = next(row for row in roster if row.check_id == "F11")
    destination = tmp_path / "fit.json"

    def project(value):
        evidence = fit.FixedEvidence("F11", (value,), (value,), declaration=entry)
        summary = evaluate(plan, fit.FitInputs(fixed=(evidence,), pay_checks=declared))
        assert summary.checks == (fit.FitCheckRow("F11", entry.tolerance_ref, True),)
        fit_report.write_fit_report(destination, summary)
        return fit_report.report_document(summary), destination.read_bytes()

    expected = project(F(1))

    @settings(deadline=None)
    @given(st.integers(min_value=100000, max_value=999999))
    def check(whole):
        value = F(whole * 100 + 37, 100)
        doc, body = project(value)
        assert (doc, body) == expected
        assert json.loads(body) == doc
        secret = str(value)
        for cls in vars(fit).values():
            if (
                isinstance(cls, type)
                and cls.__module__ == fit.__name__
                and is_dataclass(cls)
            ):
                item = cls(**{f.name: secret for f in fields(cls)})
                assert secret not in repr(item) and secret not in str(item)
        for plant in (whole, value, secret, f"{whole}.37", f"{float(value):.8e}"):
            doc["checks"][0]["target"] = plant
            with pytest.raises(
                fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"
            ) as error:
                fit_report.write_fit_report(destination, doc)
            assert error.value.args == ("FIT_REPORT_VALUE_LEAK",)
            assert str(plant) not in repr(error.value)
            assert fit.CalibrationFitError(plant).args == ("FIT_INPUT",)
            assert destination.read_bytes() == body
        assert capsys.readouterr() == ("", "")
        assert not caplog.records

    check()


@pytest.mark.parametrize("name", CONTROLS)
def test_one_byte_control_drift_precedes_observations(tmp_path, monkeypatch, name):
    assert set(fit.CONTROL_DIGESTS) == set(CONTROLS)
    plan = fit.prepare_fit(fit.load_roster())
    root = fit.repository_root()
    path = tmp_path / name
    path.parent.mkdir(parents=True)
    shutil.copyfile(root / name, path)
    body = path.read_bytes()
    original = Path.read_bytes

    def read(file):
        return original(path if file == root / name else file)

    class Poison:
        def __iter__(self):
            raise AssertionError("observations accessed before control verification")

    monkeypatch.setattr(Path, "read_bytes", read)
    fit.verify_controls()
    path.write_bytes(bytes([body[0] ^ 1]) + body[1:])
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_CONTROL_CHANGED$"):
        evaluate(plan, fit.FitInputs(fixed=Poison()))


def test_public_mean_is_the_denominator_even_at_asymmetric_boundary():
    public = public_anchor()
    private = replace(private_anchor(public), value=F(111))
    assert fit.matched_outcome(public, private, "MEANS") == fit.OUT
    assert (
        fit.matched_outcome(public, replace(private, value=F(90)), "MEANS") == fit.PASS
    )
    assert fit.matched_outcome(private, public, "MEANS") == "FIT_SOURCE_PRIORITY"


@pytest.mark.parametrize("fault", ["unknown", "symlink", "missing"])
def test_control_path_closed(tmp_path, monkeypatch, fault):
    name = CONTROLS[0]
    monkeypatch.setattr(fit, "repository_root", lambda: tmp_path)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_CONTROL_CHANGED$"):
        if fault == "unknown":
            (tmp_path / "unexpected").write_bytes(b"syn")
            fit.control_bytes("unexpected")
        elif fault == "symlink":
            path = tmp_path / name
            path.parent.mkdir(parents=True)
            (tmp_path / "other").write_bytes(b"syn")
            path.symlink_to(tmp_path / "other")
            fit.control_bytes(name)
        else:
            fit.verify_controls()


def test_bad_metadata_types():
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit.check_source_policy(None)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit.compatibility_gap(fit.Compatibility(mapping=1))
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_UNDEFINED$"):
        fit.tests_in_cell(1)
    with pytest.raises(fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"):
        fit.employment_gender_family(True)


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("duplicate", "FIT_SPEC_MISSING"),
        ("unknown", "FIT_SPEC_MISSING"),
        ("gender", "PUBLIC_SEX_JOIN_FORBIDDEN"),
        ("empty", "FIT_UNDEFINED"),
        ("sum", "FIT_SPEC_MISSING"),
        ("movement", "FIT_SPEC_MISSING"),
        ("hourly", "FIT_SPEC_MISSING"),
    ],
)
def test_unbound_plan(fault, reason):
    family = fit.ShareFamily("JOINERS", declaration(), (cell(),))
    changes = {
        "duplicate": {"shares": (family, family)},
        "unknown": {"shares": (replace(family, check_id="other"),)},
        "gender": {"shares": (replace(family, check_id="EMPLOYMENT_GENDER"),)},
        "empty": {"shares": (replace(family, cells=()),)},
        "sum": {"shares": (replace(family, cells=(cell(targets=(F(1), F(1))),)),)},
        "movement": {"movement": (None,)},
        "hourly": {"hourly_shape_weather": True},
    }
    with pytest.raises(fit.CalibrationFitError, match=f"^{reason}$"):
        fit.prepare_fit(fit.load_roster(), **changes[fault])


def test_conditional_cell_guards():
    spec = cell(10, F(1, 2))
    decl = declaration()
    observed = (5, 5)
    assert (
        fit._cell_outcome(decl, replace(spec, eligible=False), observed, 1)
        == "UNSUPPORTED_COVERAGE"
    )
    assert fit._cell_outcome(decl, spec, (4, 5), 1) == "FIT_UNDEFINED"
    exact = declaration(mechanism="deterministic_allocation", rounding="half_even")
    triple = replace(spec, targets=(F(1, 2), F(1, 5), F(3, 10)))
    assert fit._cell_outcome(exact, triple, (5, 2, 3), 1) == "MISSING_METHOD"
    weighted = declaration(mechanism="weighted_independent")
    units = ((2, spec.targets),) * 5
    cluster = replace(spec, units=units, weighted_computable=True)
    assert (
        fit._cell_outcome(weighted, replace(cluster, units=units[1:]), observed, 1)
        == "MISSING_DECLARATIONS"
    )
    wrong = replace(cluster, targets=(F(2, 5), F(3, 5)))
    assert fit._cell_outcome(weighted, wrong, observed, 1) == "MISSING_METHOD"
    finite = declaration(mechanism="without_replacement")
    pool = replace(spec, population=20, marked=(11, 9))
    assert fit._cell_outcome(finite, pool, observed, 1) == "MISSING_DECLARATIONS"


def test_direct_call_missing_binding():
    from custodian.tests.test_calibration_fit import gender_spec

    plan = plan_for()
    assert fit.share_outcome(plan, "LEAVERS", ()) == "MISSING_DECLARATIONS"
    assert fit.share_outcome(plan, "EMPLOYMENT_GENDER", ()) == "NOT_DRAWN"
    gender = replace(plan.shares[0], check_id="EMPLOYMENT_GENDER")
    raw = replace(plan, shares=(gender,))
    assert (
        fit.share_outcome(raw, "EMPLOYMENT_GENDER", ()) == "PUBLIC_SEX_JOIN_FORBIDDEN"
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"):
        evaluate(raw, fit.FitInputs())
    spec = gender_spec((cell(),), declaration())
    assert (
        fit.employment_gender_family(replace(spec, state=True))
        == "MISSING_DECLARATIONS"
    )
    missing = replace(plan, employment_gender=replace(spec, period=""))
    assert fit.share_outcome(missing, "EMPLOYMENT_GENDER", ()) == "MISSING_DECLARATIONS"


@pytest.mark.parametrize("failed", [fit.OUT, "FIT_EXACT_MISMATCH"])
@pytest.mark.parametrize("gap", sorted(fit.GAPS))
@pytest.mark.parametrize(
    "refusal", sorted(fit.REFUSALS - {fit.OUT, "FIT_EXACT_MISMATCH"})
)
def test_a_refusal_then_a_failure_then_a_gap_lead_in_every_order(refusal, failed, gap):
    """A value that may not be judged is never told as a value that failed."""
    for order in permutations((refusal, failed, gap, fit.PASS)):
        assert fit.aggregate_outcomes(order) == refusal
    for order in permutations((failed, gap, fit.PASS)):
        assert fit.aggregate_outcomes(order) == failed
    for order in permutations((gap, fit.PASS)):
        assert fit.aggregate_outcomes(order) == gap


@pytest.mark.parametrize("bound", [False, True])
@pytest.mark.parametrize("failed_first", [False, True])
def test_a_failed_mean_never_hides_a_mean_that_may_not_be_judged(
    tmp_path, bound, failed_first
):
    """The sources are read by name, so the name decides which mean comes first."""
    from custodian.tests.test_calibration_fit import pay_evidence

    from eii_custodian.worldgen.wages.levels import MeanAdmission

    names = ("wage_a", "wage_b") if failed_first else ("wage_b", "wage_a")
    admissions = tuple(
        MeanAdmission(
            name, "1", "net", "covered_private", "2025-12", "occupation", ("1",), True
        )
        for name in names
    )
    far, private = (
        replace(
            public_anchor(),
            value=F(30000),
            source_id=name,
            chain=replace(public_anchor().chain, source_id=name),
        )
        for name in names
    )
    private = replace(private, origin="private_missing_detail")
    evidence = replace(pay_evidence(tmp_path), admissions=admissions)
    alone = replace(
        evidence,
        admissions=admissions[:1],
        selection=fit.Selection((far,), (), "not_drawn"),
    )
    assert fit.pay_outcomes(alone)["MEANS"] == fit.OUT
    both = replace(evidence, selection=fit.Selection((far, private), (), "not_drawn"))
    assert fit.pay_outcomes(both)["MEANS"] == "FIT_SOURCE_PRIORITY"
    declared = declare_pay_checks() if bound else None
    plan = fit.prepare_fit(fit.load_roster(), pay_checks=declared)
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SOURCE_PRIORITY$"):
        fit.evaluate_fit(
            plan,
            fit.FitInputs(pay=both, pay_checks=declared),
            grant=grant,
            needed_mounts=grant.mounts,
            needed_role=grant.role,
        )


def test_empty_and_invalid_strata():
    assert fit.aggregate_outcomes(()) == "FIT_UNDEFINED"
    assert fit.aggregate_outcomes(("unknown",)) == "FIT_INPUT"
    assert fit.aggregate_outcomes((fit.PASS, "MISSING_METHOD")) == "MISSING_METHOD"
    assert fit.aggregate_outcomes(("MISSING_METHOD", fit.OUT)) == fit.OUT
    assert fit.spread_check((), ((F(1), F(1)),), F(1)) == "FIT_UNDEFINED"
    assert fit.spread_check((F(1),), ((F(1), F(1)),), F(0)) == "PAY_FIT_SPEC_MISSING"
    rows = ((F(1), F(0)),) * 3
    assert fit.shape_check((F(1), F(1)), rows, F(0)) == "FIT_UNDEFINED"
    assert fit.shape_check(rows[0], rows, F(1)) == "FIT_SPEC_MISSING"
    assert fit.unknown_housing_check(F(2), F(0)) == "FIT_UNDEFINED"


@pytest.mark.parametrize(
    "check,observed,target,code",
    [
        ("F1", (), (), "FIT_UNDEFINED"),
        ("UNKNOWN_HOUSING", (F(1), F(0)), (F(1), F(0)), "FIT_SPEC_MISSING"),
        ("F12", (F(1),), (F(1),), "FIT_EXACT_MISMATCH"),
        ("F12", (F(1),) * 9, tuple(map(F, range(9))), "FIT_EXACT_MISMATCH"),
        ("F11", (F(1),), (F(0),), "FIT_UNDEFINED"),
        ("H2", (F(1), F(1)), (F(1), F(2)), "FIT_UNDEFINED"),
        ("H1", (F(2), F(1)), (F(1), F(2)), "FIT_OUT_OF_TOLERANCE"),
        ("other", (F(1),), (F(1),), "FIT_SPEC_MISSING"),
    ],
)
def test_bad_fixed_input(check, observed, target, code):
    assert fit.fixed_outcome(check, observed, target) == code


def test_movement_admission():
    from custodian.tests.mobility_fixtures import chain
    from custodian.tests.test_mobility_declarations import context

    from eii_custodian.mobility.declarations import declare_movement_age_split

    d = declare_movement_age_split(chain(), context())
    observed = d.expected()
    assert fit.movement_outcome(None, observed) == "FIT_RECORD_JOIN_FORBIDDEN"
    for field, value, gap in (
        ("numerator", "", "MISSING_DECLARATIONS"),
        ("name", "other", "MISSING_METHOD"),
        ("rule", "other", "MISSING_METHOD"),
        ("source", None, "MISSING_DECLARATIONS"),
    ):
        assert fit.movement_outcome(replace(d, **{field: value}), observed) == gap


def test_international_source_binding():
    from custodian.tests.test_mobility_declarations import (
        arrivals_chain,
        context,
        international_mechanism,
    )

    from eii_custodian.mobility.declarations import declare_international_visitors
    from eii_custodian.mobility.inputs import admit_arrivals_anchor

    mechanism = international_mechanism()
    d = declare_international_visitors(
        admit_arrivals_anchor(arrivals_chain()),
        replace(context(), period="2026-01"),
        mechanism,
    )
    observed = d.expected()
    for item in (
        replace(d, source=replace(d.source, publisher="")),
        replace(d, international_mechanism=replace(mechanism, source_choice=())),
        replace(d, source_period="other"),
    ):
        assert fit.movement_outcome(item, observed) == "MISSING_DECLARATIONS"


def test_hourly_admission():
    from eii_custodian.mobility.cache_admission import HourlyShapeWeatherDeclaration

    d = HourlyShapeWeatherDeclaration(
        "busy_besttime",
        "syn",
        "syn",
        "syn",
        "syn",
        "a" * 64,
        "syn",
        (("syn", "weekday", True),),
        None,
    )
    assert fit.hourly_outcome(None, "syn") == "MISSING_DECLARATIONS"
    assert fit.hourly_outcome(replace(d, name="other"), "syn") == "FIT_SPEC_MISSING"
    assert fit.hourly_outcome(replace(d, licence=""), "syn") == "MISSING_DECLARATIONS"
    assert (
        fit.hourly_outcome(replace(d, production_tolerance_gap=""), "syn")
        == "FIT_SPEC_MISSING"
    )
    plan = fit.prepare_fit(fit.load_roster(), hourly_shape_weather=d)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        evaluate(plan, fit.FitInputs())


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("wrong_type", "FIT_INPUT"),
        ("fixed", "FIT_SPEC_MISSING"),
        ("shares", "FIT_SPEC_MISSING"),
        ("matches", "FIT_SPEC_MISSING"),
        ("movement", "FIT_SPEC_MISSING"),
        ("invalid", "FIT_UNDEFINED"),
        ("malformed", "FIT_INPUT"),
    ],
)
def test_evaluator_refuses_bad_evidence(fault, reason):
    from custodian.tests.mobility_fixtures import chain
    from custodian.tests.test_mobility_declarations import context

    from eii_custodian.mobility.declarations import declare_movement_age_split

    roster = fit.load_roster()
    d = replace(declare_movement_age_split(chain(), context()), name="other")
    plan = fit.prepare_fit(roster, movement=(d,) if fault == "movement" else ())
    inputs = {
        "wrong_type": None,
        "fixed": fit.FitInputs(fixed=(fit.FixedEvidence("other", (), ()),)),
        "shares": fit.FitInputs(shares=(("other", ()),)),
        "matches": fit.FitInputs(matches=((None, None, "other", fit.SourcePolicy()),)),
        "movement": fit.FitInputs(movement=((d, ()),)),
        "invalid": fit.FitInputs(
            fixed=(fit.FixedEvidence("F6", (), (), declaration=roster[5]),)
        ),
        "malformed": fit.FitInputs(fixed=(None,)),
    }
    with pytest.raises(fit.CalibrationFitError, match=f"^{reason}$"):
        evaluate(plan, inputs[fault])


def public_anchor():
    chain = fit.SourceChain(
        "wage_occ", "syn", "syn", "syn", "syn", "a" * 64, "2025-12", "syn", "syn"
    )
    return fit.Anchor(
        "pay",
        "wage_occ",
        chain.period,
        "monthly_average_wage",
        "covered_private",
        "A",
        "1",
        "",
        F(100),
        "public",
        chain,
    )


def private_anchor(public):
    source = replace(public.chain, source_id="salary_spread", sha256="b" * 64)
    return replace(
        public,
        source_id=source.source_id,
        origin="private_missing_detail",
        chain=source,
    )


def test_public_private_compatibility_before_numbers():
    public = public_anchor()
    private = private_anchor(public)
    for field, value, gap in (
        ("population", "other", "MISMATCHED_POPULATION"),
        ("period", "other", "MISMATCHED_PERIOD"),
        ("class_label", "other", "INCOMPATIBLE_CLASS"),
        ("activity", "other", "UNCONFIRMED_MAPPING"),
        ("measure", "annual", "ANNUAL_AS_MONTHLY"),
        ("measure", "other", "MISSING_DECLARATIONS"),
        ("value", "invalid", "FIT_INPUT"),
    ):
        assert (
            fit.matched_outcome(public, replace(private, **{field: value}), "MEANS")
            == gap
        )
    assert fit.matched_outcome(None, private, "MEANS") == "FIT_INPUT"
    assert (
        fit.matched_outcome(replace(public, chain=None), private, "MEANS")
        == "MISSING_DECLARATIONS"
    )
    assert fit.matched_outcome(public, private, "SIZE") == "MISSING_DECLARATIONS"
    policy = fit.SourcePolicy(record_join=True)
    assert (
        fit.matched_outcome(public, private, "MEANS", policy=policy)
        == "FIT_RECORD_JOIN_FORBIDDEN"
    )


def test_rank_binding_and_compatibility():
    entry = next(e for e in fit.load_roster() if e.check_id == "F15")
    evidence = fit.RankEvidence(
        (F(1), F(2)), (F(1), F(2)), F(1), entry, True, source=public_anchor().chain
    )
    assert (
        fit.rank_outcome(replace(evidence, declaration=None)) == "MISSING_DECLARATIONS"
    )
    assert (
        fit.rank_outcome(
            replace(evidence, compatibility=fit.Compatibility(mapping=False))
        )
        == "UNCONFIRMED_MAPPING"
    )


def test_size_anchor_coverage():
    entry = next(e for e in fit.load_roster() if e.check_id == "SIZE")
    names = tuple("syn_" + k for k in "abcdefg")
    anchor = public_anchor()
    source = replace(anchor.chain, source_id="sec_hr_size")
    anchors = tuple(
        replace(
            anchor,
            consumer="size",
            source_id=source.source_id,
            measure="employees",
            class_label=name,
            group=name,
            chain=source,
            value=F(1000),
        )
        for name in names
    )
    evidence = fit.SizeEvidence(
        fit.Selection(anchors, (), "not_drawn"),
        tuple((a.class_label, a.value) for a in anchors),
        names,
        "employees",
        entry,
    )
    assert fit.size_outcome(evidence) == fit.PASS
    subset = replace(
        evidence,
        source_classes=names[:2],
        selection=replace(evidence.selection, anchors=anchors[:2]),
        world=evidence.world[:2],
    )
    assert fit.size_outcome(subset) == "FIT_PUBLIC_SIZE_REBANDING"
    for field, value, reason in (
        ("chain", None, "MISSING_DECLARATIONS"),
        ("source_id", "other", "MISSING_METHOD"),
        ("chain", replace(source, source_id="other"), "MISSING_DECLARATIONS"),
        ("period", "other", "MISMATCHED_PERIOD"),
        ("activity", "other", "MISSING_DECLARATIONS"),
        ("value", F(1, 2), "FIT_UNDEFINED"),
    ):
        first = replace(anchors[0], **{field: value})
        selection = replace(evidence.selection, anchors=(first, *anchors[1:]))
        assert fit.size_outcome(replace(evidence, selection=selection)) == reason
    assert (
        fit.size_outcome(
            replace(evidence, compatibility=fit.Compatibility(classes=False))
        )
        == "INCOMPATIBLE_CLASS"
    )


def test_pay_stock_keys_and_coverage(tmp_path):
    from custodian.tests.test_calibration_fit import pay_evidence

    e = pay_evidence(tmp_path)
    first, *rest = e.pay.reference
    pay = replace(e.pay, reference=({**first, "establishment_id": "SYN-other"}, *rest))
    assert fit.pay_outcomes(replace(e, pay=pay))["SPREAD"] == "FIT_EXACT_MISMATCH"
    stock = replace(e.stock, targets=e.stock.targets[1:])
    assert fit.pay_outcomes(replace(e, stock=stock))["SPREAD"] == "FIT_EXACT_MISMATCH"
    assert fit.pay_outcomes(replace(e, policy=None))["SPREAD"] == "FIT_INPUT"
    assert fit.pay_outcomes(replace(e, pay=None))["SPREAD"] == "FIT_INPUT"


def test_floor_declaration(tmp_path, monkeypatch):
    from custodian.tests.test_calibration_fit import pay_evidence

    e = pay_evidence(tmp_path)
    path = tmp_path / "custodian/worldgen/calibration_manifest.yaml"
    path.parent.mkdir(parents=True)
    monkeypatch.setattr(fit, "repository_root", lambda: tmp_path)
    floor = {"status": "ANCHORED", "unit": "QAR/month", "value": "1000"}
    for changes in ({"unit": "annual"}, {"value": "0"}):
        path.write_text(json.dumps({"wage.minimum": {**floor, **changes}}))
        assert fit.pay_outcomes(e) == {"SPREAD": "FIT_INPUT", "MEANS": "FIT_INPUT"}


def test_pay_mean_admission_and_public_origin(tmp_path):
    from custodian.tests.test_calibration_fit import pay_evidence

    from eii_custodian.worldgen.wages.levels import MeanAdmission

    e = pay_evidence(tmp_path)
    admission = MeanAdmission(
        "wage_occ", "1", "net", "covered_private", "2025-12", "occupation", ("1",), True
    )
    anchor = replace(public_anchor(), value=F(3000))
    e = replace(
        e, admissions=(admission,), selection=fit.Selection((anchor,), (), "not_drawn")
    )
    unconfirmed = replace(e, admissions=(replace(admission, confirmed=False),))
    assert fit.pay_outcomes(unconfirmed)["MEANS"] == "MISSING_DECLARATIONS"
    for item, reason in (
        (replace(anchor, origin="private_missing_detail"), "FIT_SOURCE_PRIORITY"),
        (replace(anchor, chain=None), "MISSING_DECLARATIONS"),
        (
            replace(anchor, chain=replace(anchor.chain, period="other")),
            "MISSING_DECLARATIONS",
        ),
    ):
        selection = replace(e.selection, anchors=(item,))
        assert fit.pay_outcomes(replace(e, selection=selection))["MEANS"] == reason


def test_report_requires_typed_complete_rows():
    plan = fit.prepare_fit(fit.load_roster())
    summary = evaluate(plan, fit.FitInputs())
    document = fit_report.report_document(summary)
    for invalid in (
        replace(summary, checks=[]),
        replace(summary, gaps=(None, *summary.gaps[1:])),
        {**document, "checks": ()},
        {**document, "gaps": [*document["gaps"], document["gaps"][0]]},
    ):
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
            fit_report.report_document(invalid)


def test_schema_is_an_independent_guard(monkeypatch):
    summary = evaluate(fit.prepare_fit(fit.load_roster()), fit.FitInputs())
    monkeypatch.setattr(fit_report, "document_errors", lambda schema, doc: ["invalid"])
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.report_document(summary)


def test_report_cannot_follow_link(tmp_path):
    destination = tmp_path / "report"
    destination.symlink_to(tmp_path / "other")
    summary = evaluate(fit.prepare_fit(fit.load_roster()), fit.FitInputs())
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit_report.write_fit_report(destination, summary)
    assert destination.is_symlink()


def test_failed_publication_scrubs_error_and_staging_file(tmp_path, monkeypatch):
    import os

    summary = evaluate(fit.prepare_fit(fit.load_roster()), fit.FitInputs())

    def refuse(*args):
        raise OSError("invented_path")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit_report.write_fit_report(tmp_path / "report", summary)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("side", ["public", "private"])
@pytest.mark.parametrize("fault", ["missing", "unbound", "period", "hash"])
def test_match_requires_both_chains(side, fault):
    public = public_anchor()
    private = private_anchor(public)
    anchor = public if side == "public" else private
    bad = {
        "missing": None,
        "unbound": replace(anchor.chain, source_id="other"),
        "period": replace(anchor.chain, period="other"),
        "hash": replace(anchor.chain, sha256="short"),
    }[fault]
    changed = replace(anchor, chain=bad)
    pair = (changed, private) if side == "public" else (public, changed)
    expected = "MISMATCHED_PERIOD" if fault == "period" else "MISSING_DECLARATIONS"
    assert fit.matched_outcome(*pair, "MEANS") == expected


def test_fixed_mean_cannot_bypass_source_admission():
    plan = fit.prepare_fit(fit.load_roster())
    entry = next(e for e in plan.roster if e.check_id == "MEANS")
    evidence = fit.FixedEvidence("MEANS", (F(1),), (F(1),), declaration=entry)
    summary = evaluate(plan, fit.FitInputs(fixed=(evidence,)))
    assert fit.FitGapRow("MEANS", "MISSING_DECLARATIONS") in summary.gaps
    assert not summary.checks


def test_drawn_gender_requires_its_own_chain(tmp_path):
    from custodian.tests.test_calibration_fit_gender import admitted, binding

    further = admitted(tmp_path)
    spec = binding(further)
    assert type(fit.employment_gender_family(spec)) is fit.ShareFamily
    for chain in ((), (replace(further.gender.chain[0], sha256="c" * 64),)):
        changed = replace(spec, state=replace(further.gender, chain=chain))
        assert fit.employment_gender_family(changed) == "MISSING_DECLARATIONS"


def test_malformed_public_chain_cannot_certify_a_rank():
    entry = next(e for e in fit.load_roster() if e.check_id == "F15")
    evidence = fit.RankEvidence(
        (F(1), F(2)),
        (F(1), F(2)),
        F(1),
        entry,
        True,
        source=replace(public_anchor().chain, sha256="short"),
    )
    assert fit.rank_outcome(evidence) == "MISSING_DECLARATIONS"


def test_missing_schema_cannot_disclose_path(tmp_path, monkeypatch):
    summary = evaluate(fit.prepare_fit(fit.load_roster()), fit.FitInputs())
    monkeypatch.setattr(fit_report, "repository_root", lambda: tmp_path)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit_report.report_document(summary)


def test_non_text_keys_cannot_enter_a_safe_projection():
    class Alias(str):
        def __hash__(self):
            return hash("check_id")

        def __eq__(self, other):
            return other == "check_id"

    plan = fit.prepare_fit(fit.load_roster())
    doc = fit_report.report_document(evaluate(plan, fit.FitInputs()))
    row = doc["gaps"][0]
    row[Alias("invented_value")] = row.pop("check_id")
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.report_document(doc)


def test_movement_hash_must_match_payload():
    from custodian.tests.mobility_fixtures import chain
    from custodian.tests.test_mobility_declarations import context

    from eii_custodian.mobility.declarations import declare_movement_age_split

    d = declare_movement_age_split(chain(), context())
    changed = replace(d, source=replace(d.source, payload=d.source.payload + b" "))
    assert fit.movement_outcome(changed, d.expected()) == "FIT_INPUT"


def test_drawn_gender_without_observations(tmp_path):
    from custodian.tests.test_calibration_fit_gender import admitted, binding

    further = admitted(tmp_path)
    roster = fit.load_roster()
    inputs = fit.FitInputs(further=further)
    bound = fit.prepare_fit(roster, employment_gender=binding(further))
    assert (
        fit.FitGapRow("EMPLOYMENT_GENDER", "MISSING_INPUT")
        in evaluate(bound, inputs).gaps
    )
    unbound = fit.prepare_fit(roster)
    assert (
        fit.FitGapRow("EMPLOYMENT_GENDER", "MISSING_DECLARATIONS")
        in evaluate(unbound, inputs).gaps
    )


def test_replaced_roster_cannot_reuse_previous_verification(tmp_path, monkeypatch):
    path = tmp_path / ROSTER
    path.parent.mkdir(parents=True)
    shutil.copyfile(fit.repository_root() / ROSTER, path)
    monkeypatch.setattr(fit, "repository_root", lambda: tmp_path)
    assert fit.load_roster()
    other = path.with_suffix(".replacement")
    other.write_bytes(path.read_bytes() + b" ")
    other.replace(path)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.load_roster()


def test_error_on_missing_control_has_no_path(tmp_path, monkeypatch):
    monkeypatch.setattr(fit, "repository_root", lambda: tmp_path)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_CONTROL_CHANGED$"):
        fit.control_bytes(CONTROLS[0])


def test_control_read_failure_has_no_path():
    def failed_read(name):
        raise OSError(name)

    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_CONTROL_CHANGED$"):
        fit.verify_controls(read_bytes=failed_read)


def test_report_check_fields_even_with_full_roster():
    plan = fit.prepare_fit(fit.load_roster())
    evidence = fit.FixedEvidence("F6", (F(0),), (F(0),), declaration=plan.roster[5])
    doc = fit_report.report_document(evaluate(plan, fit.FitInputs(fixed=(evidence,))))
    for key, value in (("passed", 1), ("tolerance_ref", plan.roster[1].tolerance_ref)):
        forged = {**doc, "checks": [{**doc["checks"][0], key: value}]}
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
            fit_report.report_document(forged)


def test_spread_missing_declaration_stays_a_gap(tmp_path):
    from custodian.tests.test_calibration_fit import pay_evidence

    e = replace(pay_evidence(tmp_path), spec=None)
    plan = fit.prepare_fit(fit.load_roster())
    summary = evaluate(plan, fit.FitInputs(pay=e))
    assert fit.FitGapRow("SPREAD", "MISSING_DECLARATIONS") in summary.gaps
    assert fit.FitGapRow("MEANS", "MISSING_DECLARATIONS") in summary.gaps
    assert not summary.complete and not summary.checks


def test_source_floor_is_checked_even_inside_half_quantum(tmp_path):
    from custodian.tests.test_calibration_fit import pay_evidence

    e = pay_evidence(tmp_path)
    rows = tuple(
        {**r, "reference_net_qar": "3000", "reference_basic_qar": "1000"}
        for r in e.pay.reference
    )
    salary = replace(
        e.further.salary,
        rows=tuple(
            {**r, "pay": "1000" if r["basis"] == "basic" else "3000"}
            for r in e.further.salary.rows
        ),
    )
    e = replace(
        e, pay=replace(e.pay, reference=rows), further=replace(e.further, salary=salary)
    )
    assert fit.pay_outcomes(e)["SPREAD"] == fit.PASS
    rows = tuple(
        {**r, "pay": "999.999"} if r["basis"] == "basic" and r["pct"] == "p10" else r
        for r in salary.rows
    )
    changed = replace(e.further, salary=replace(salary, rows=rows))
    assert fit.pay_outcomes(replace(e, further=changed))["SPREAD"] == fit.OUT


def test_roster_parser_failure_is_closed(tmp_path, monkeypatch):
    import yaml

    path = tmp_path / ROSTER
    path.parent.mkdir(parents=True)
    shutil.copyfile(fit.repository_root() / ROSTER, path)
    monkeypatch.setattr(fit, "repository_root", lambda: tmp_path)

    def refuse(body):
        raise yaml.YAMLError("invented")

    monkeypatch.setattr(yaml, "safe_load", refuse)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.load_roster()


@pytest.mark.parametrize(
    "name",
    [
        "NATIONALITY",
        "EMPLOYMENT_GENDER",
        "MOVEMENT_AGE",
        "MOVEMENT_GENDER",
        "JOINERS",
        "LEAVERS",
        "ACCOMMODATION",
        "STALENESS",
    ],
)
def test_each_producer_declaration_is_required(name, tmp_path):
    from custodian.tests.test_calibration_fit_gender import admitted, binding

    roster = fit.load_roster()
    further = None
    if name == "EMPLOYMENT_GENDER":
        further = admitted(tmp_path)
        spec = binding(
            further,
            declaration=declaration(
                target_population="covered_private", numerator=None
            ),
        )
        plan = fit.prepare_fit(roster, employment_gender=spec)
    else:
        plan = plan_for(name, decl=declaration(numerator=None))
    summary = evaluate(
        plan, fit.FitInputs(further=further, shares=((name, ((120, 280),)),))
    )
    assert fit.FitGapRow(name, "MISSING_DECLARATIONS") in summary.gaps
    assert not summary.complete and not summary.checks


def test_invalid_check_type_is_a_closed_refusal():
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(fit.load_roster(), (None,))


def test_missing_method_precedes_family_dispatch():
    assert fit.declaration_gap(declaration(mechanism=None)) == "MISSING_METHOD"


def test_only_exact_input_types_are_read():
    class OtherInputs(fit.FitInputs):
        pass

    class OtherPolicy(fit.SourcePolicy):
        pass

    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        evaluate(fit.prepare_fit(fit.load_roster()), OtherInputs())
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit.check_source_policy(OtherPolicy())


def test_gender_table_fields_precede_weight_access(tmp_path):
    from custodian.tests.test_calibration_fit_gender import admitted, binding

    from eii_custodian.worldgen.calibration.values import ColumnDecl

    spec = binding(admitted(tmp_path))
    table = spec.state.table

    def check(**changes):
        state = replace(spec.state, table=replace(table, **changes))
        return fit.employment_gender_family(replace(spec, state=state))

    assert check(population="another") == "MISMATCHED_POPULATION"
    assert (
        check(
            columns=(*table.columns, ColumnDecl("extra", "unexpected")),
            rows=tuple({**row, "extra": "syn"} for row in table.rows),
        )
        == "MISSING_DECLARATIONS"
    )

    class SecondRow(dict):
        def __getitem__(self, key):
            raise AssertionError("read past invalid share")

    assert (
        check(rows=({**table.rows[0], "share": "-1"}, SecondRow(table.rows[1])))
        == "MISSING_DECLARATIONS"
    )


def test_unbound_drawn_state_does_not_supply_a_target(tmp_path):
    from custodian.tests.test_calibration_fit_gender import admitted

    inputs = fit.FitInputs(
        further=admitted(tmp_path), shares=(("EMPLOYMENT_GENDER", ((120, 280),)),)
    )
    summary = evaluate(fit.prepare_fit(fit.load_roster()), inputs)
    assert fit.FitGapRow("EMPLOYMENT_GENDER", "MISSING_DECLARATIONS") in summary.gaps


def test_a_mismatched_mean_that_nobody_declared_is_a_gap_and_no_failure():
    """A failed match of a declared mean stands in test_family_declarations.py."""
    public = public_anchor()
    private = replace(private_anchor(public), value=F(111))
    declared = declare_pay_checks()
    inputs = fit.FitInputs(
        matches=((public, private, "MEANS", fit.SourcePolicy()),),
        pay_checks=declared,
    )
    summary = evaluate(fit.prepare_fit(fit.load_roster(), pay_checks=declared), inputs)
    assert fit.matched_outcome(public, private, "MEANS") == fit.OUT
    assert summary.checks == ()
    assert fit.FitGapRow("MEANS", "MISSING_DECLARATIONS") in summary.gaps


@pytest.mark.parametrize(
    "observed,passed",
    [(F(110), True), (F(90), True), (F(1101, 10), False), (F(899, 10), False)],
    ids=["upper_boundary", "lower_boundary", "above_upper", "below_lower"],
)
def test_f11_uses_its_own_mean_band(observed, passed):
    roster = fit.load_roster()
    entry = next(row for row in roster if row.check_id == "F11")
    declared = declare_pay_checks()
    evidence = fit.FixedEvidence("F11", (observed,), (F(100),), declaration=entry)
    summary = evaluate(
        fit.prepare_fit(roster, pay_checks=declared),
        fit.FitInputs(fixed=(evidence,), pay_checks=declared),
    )
    assert summary.checks == (fit.FitCheckRow("F11", entry.tolerance_ref, passed),)
