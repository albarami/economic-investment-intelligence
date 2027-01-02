"""One invented producer run reaches the real fit, without accepting a world."""

import json
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path

import pytest
from custodian.tests.worldgen.test_fit_inputs import (
    _complete_run,
    _pay_check,
    _selection,
    _unmapped_check,
)
from custodian.tests.worldgen.test_invented_run import (
    again,
    files,
    inputs_of,
    nothing_left,
)
from custodian.tests.worldgen.test_sealed_world_fidelity import history
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import fidelity, invented_fit, invented_run
from eii_custodian.worldgen import fit_inputs as assembling
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.values import CalibrationError
from eii_custodian.worldgen.family_declarations import declare_public_mean
from eii_custodian.worldgen.invented_fit import InventedFit
from eii_custodian.worldgen.invented_run import run_invented
from eii_custodian.worldgen.residence.check_declarations import declare_home_checks
from eii_custodian.worldgen.sealed import SealedWorldError
from eii_custodian.worldgen.wages.check_declarations import declare_pay_checks

DONOR_STOCK = None
DONOR_PAY = None


@pytest.fixture(scope="module")
def ready(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        yield inputs_of(tmp_path_factory.mktemp("fit-run"), patch)


@pytest.fixture(scope="module")
def config(ready, tmp_path_factory):
    root = tmp_path_factory.mktemp("fit-specs") / "repo"
    _, head = history(root)
    pay = ready.pay
    # The producer fixture declares an invented estimator, deliberately not an
    # admitted fit method. Reuse the fit fixture's existing declarations only;
    # retain every producer value, including its below-floor spread target.
    declarations = _complete_run()
    pairs = (_pay_check(), _unmapped_check())
    checks = tuple(
        replace(
            pair,
            private=replace(
                pair.private,
                chain=replace(pair.private.chain, sha256=pay["further"].salary.sha256),
            ),
        )
        for pair in pairs
    )
    # The fit-input fixture's private "mean" is not the public monthly measure.
    # Keep that pair out of this second fixture: its public anchor judges the
    # actual pay reference, while the census pair exercises unmatched reporting.
    selection = _selection(checks[1:])
    selection = replace(selection, anchors=(checks[0].public,))
    means = tuple(map(declare_public_mean, declarations["admissions"]))
    return InventedFit(
        root=root,
        frozen=fidelity.prepare_fidelity(
            root,
            head,
            ("spec.yaml",),
            pay_checks=declare_pay_checks(),
            home_checks=declare_home_checks(),
            public_means=means,
        ),
        grant=pay["grant"],
        needed_mounts=pay["needed_mounts"],
        needed_role=pay["needed_role"],
        selection=selection,
        further=pay["further"],
        pay_format=pay["pay_format"],
        spec=declarations["spec"],
        admissions=declarations["admissions"],
        declared=pay["declared"],
        pay_map=pay["pay_map"],
    )


def test_r1_the_plan_stands_once_and_is_not_copied_field_by_field():
    held = {field.name for field in fields(InventedFit)}
    assert "frozen" in held
    assert held.isdisjoint(field.name for field in fields(fit.FitPlan))


def test_r1_handed_configuration_is_frozen_and_opaque(config):
    with pytest.raises(FrozenInstanceError):
        config.grant = None
    assert config.root.as_posix() not in repr(config)
    assert config.needed_role not in repr(config)
    assert all(field.name not in repr(config) for field in fields(config))


@pytest.mark.parametrize("grant", [None, SandboxGrant(frozenset({"other"}), "other")])
def test_r1_no_grant_is_created(ready, config, tmp_path, grant):
    inputs = again(ready, tmp_path, fit=replace(config, grant=grant))
    with pytest.raises(fit.CalibrationFitError, match=r"^sandbox_refused$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_r2_refused_declarations_precede_every_producer(
    ready, config, tmp_path, monkeypatch
):
    plan = replace(config.frozen.plan, public_means=())
    changed = replace(config, frozen=replace(config.frozen, plan=plan))
    inputs = again(ready, tmp_path, fit=changed)
    called = []
    real = invented_run.build_december_stock

    def observed(*args, **kwargs):
        called.append(True)
        return real(*args, **kwargs)

    monkeypatch.setattr(invented_run, "build_december_stock", observed)
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        run_invented(inputs)
    assert called == []
    assert nothing_left(inputs)


def watch_run(monkeypatch):
    made, assembled, summaries = {}, [], []
    active = []

    def watching(name, original):
        def observed(*args, **kwargs):
            result = original(*args, **kwargs)
            made[name] = result
            return result

        return observed

    for name in ("build_december_stock", "build_reference", "_homes_and_pay"):
        monkeypatch.setattr(
            invented_run, name, watching(name, getattr(invented_run, name))
        )
    real_evaluate, real_inputs = fidelity.evaluate_fidelity, assembling.fit_inputs

    def evaluate(*args, **kwargs):
        active.append(True)
        try:
            result = real_evaluate(*args, **kwargs)
            summaries.append(result)
            return result
        finally:
            active.pop()

    def candidate(*args, **kwargs):
        assert active == [True], "fit_inputs must run inside evaluate_fidelity"
        assert kwargs["stock"] is made["build_december_stock"], "stock of this run"
        assert kwargs["pay"] is made["build_reference"], "pay of this run"
        _homes, employers, policy, *_rest = made["_homes_and_pay"]
        assert kwargs["employers"] is employers, "employers of this run"
        assert kwargs["policy"] is policy, "policy of this run"
        result = real_inputs(*args, **kwargs)
        assembled.append((kwargs, result))
        return result

    monkeypatch.setattr(fidelity, "evaluate_fidelity", evaluate)
    monkeypatch.setattr(assembling, "fit_inputs", candidate)
    return made, assembled, summaries


def test_r3_candidates_use_the_objects_of_this_run(
    ready, config, tmp_path, monkeypatch
):
    global DONOR_STOCK, DONOR_PAY
    made, assembled, summaries = watch_run(monkeypatch)
    # A second real run supplies the exchange plants; no file is read back.
    run_invented(again(ready, tmp_path / "donor", seed="SYN-418"))
    DONOR_STOCK = made["build_december_stock"]
    DONOR_PAY = made["build_reference"]
    made.clear()
    inputs = again(ready, tmp_path / "subject", fit=config)
    run_invented(inputs)
    assert len(assembled) == len(summaries) == 1
    kwargs, evidence = assembled[0]
    assert kwargs["register"] is inputs.registers
    assert evidence.pay is not None
    assert evidence.pay.stock is made["build_december_stock"]
    assert evidence.pay.pay is made["build_reference"]
    assert DONOR_STOCK.sidecar != evidence.pay.stock.sidecar
    assert DONOR_PAY.reference != evidence.pay.pay.reference


def test_r4_missing_parts_are_gaps(ready, config, tmp_path, monkeypatch):
    _made, assembled, summaries = watch_run(monkeypatch)
    run_invented(again(ready, tmp_path, fit=config))
    kwargs, candidate = assembled[0]
    assert kwargs.get("people") is None
    assert candidate.people is None
    assert candidate.movement == ()
    assert candidate.attached is None
    summary = summaries[0]
    assert {r.check_id for r in summary.gaps} >= {
        "F1",
        "F2",
        "F3",
        "F19",
        "F20",
        "F21",
        "H1",
        "H2",
        "X1",
        "MOVEMENT_AGE",
    }
    assert not {r.check_id for r in summary.checks} & {"F1", "F2", "H1", "H2"}


@pytest.fixture(scope="module")
def finished(ready, config, tmp_path_factory):
    inputs = again(ready, tmp_path_factory.mktemp("finished-fit"), fit=config)
    return inputs, run_invented(inputs)


def test_r5_unmatched_checks_are_named_only(finished, config):
    _inputs, result = finished
    assert result.record["fit"]["unmatched_checks"] == [
        {"consumer": consumer, "measure": measure}
        for consumer, measure in assembling.unmatched_checks(config.selection)
    ]
    assert result.record["fit"]["unmatched_checks"] == [
        {"consumer": "census", "measure": "establishments"}
    ]


def test_r6_record_contains_only_outcome_names_and_invented_standing(finished):
    inputs, result = finished
    record = json.loads((inputs.destination / invented_run.RECORD).read_bytes())
    assert record == dict(result.record)
    assert record["steps_not_called"] == ["december_homes", "movement", "vehicle_trips"]
    report = json.loads((inputs.destination / "fit.json").read_bytes())
    assert record["fit"] == {
        "standing": "The fit ran on invented inputs. No acceptance rests on it.",
        "passed": [r["check_id"] for r in report["checks"] if r["passed"]],
        "failed": [r["check_id"] for r in report["checks"] if not r["passed"]],
        "gap": [r["check_id"] for r in report["gaps"]],
        "unmatched_checks": [{"consumer": "census", "measure": "establishments"}],
    }
    assert b"3000" not in (inputs.destination / invented_run.RECORD).read_bytes()


def test_r6_without_fit_keeps_the_original_record_bytes(ready, tmp_path):
    inputs = again(ready, tmp_path)
    result = run_invented(inputs)
    record = dict(result.record)
    assert set(record) == {
        "homes",
        "standing",
        "steps_not_called",
        "register",
        "seed",
        "feeds",
    }
    assert record["standing"] == (
        "Invented inputs alone. This is not the world build, and no box, fit or release"
        " rests on it."
    )
    assert record["steps_not_called"] == [
        "december_homes",
        "movement",
        "vehicle_trips",
        "calibration_fit",
        "fidelity_report",
    ]
    assert (inputs.destination / invented_run.RECORD).read_bytes() == (
        json.dumps(record, sort_keys=True, indent=1) + "\n"
    ).encode()
    assert not (inputs.destination / "fit.json").exists()


def test_r7_exact_failure_removes_even_written_reports(
    ready, config, tmp_path, monkeypatch
):
    real = assembling.fit_inputs

    def wrong_exact(*args, **kwargs):
        candidate = real(*args, **kwargs)
        entry = next(e for e in fit.load_roster() if e.check_id == "F6")
        from fractions import Fraction

        return replace(
            candidate,
            fixed=(
                fit.FixedEvidence(
                    "F6", (Fraction(1),), (Fraction(0),), declaration=entry
                ),
            ),
        )

    monkeypatch.setattr(assembling, "fit_inputs", wrong_exact)
    inputs = again(ready, tmp_path, fit=config)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_EXACT_MISMATCH$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_r7_refused_fit_removes_scratch(ready, config, tmp_path):
    inputs = again(ready, tmp_path, fit=replace(config, grant=None))
    with pytest.raises(fit.CalibrationFitError, match=r"^sandbox_refused$"):
        run_invented(inputs)
    assert nothing_left(inputs)


@pytest.mark.parametrize("stage", ["verify", "candidate", "evaluate", "producer"])
def test_r8_errors_have_no_value_cause_or_context(
    ready, config, tmp_path, monkeypatch, stage
):
    def broken(*args, **kwargs):
        raise ValueError("SYN-private-cell /invented/private/path 7182.37")

    target, name = {
        "verify": (invented_run, "verify_fidelity"),
        "candidate": (assembling, "fit_inputs"),
        "evaluate": (fidelity, "evaluate_fidelity"),
        "producer": (invented_run, "build_reference"),
    }[stage]
    monkeypatch.setattr(target, name, broken)
    inputs = again(ready, tmp_path, fit=config)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as caught:
        run_invented(inputs)
    error = caught.value
    assert error.args == ("FIT_INPUT",)
    assert error.__cause__ is None
    assert error.__context__ is None
    assert "7182.37" not in repr(error)
    assert nothing_left(inputs)


def test_r8_reports_and_reprs_disclose_no_inputs(finished, config):
    inputs, result = finished
    body = b"".join(
        (inputs.destination / name).read_bytes()
        for name in (
            "run_record.json",
            "fit.json",
            "fit.fidelity.json",
            "fit.proof.txt",
        )
    )
    for token in (
        str(config.root),
        str(inputs.destination),
        config.further.salary.sha256,
        config.further.nationality.sha256,
        "3141",
        "2718",
    ):
        assert token.encode() not in body
        assert token not in repr(config) + repr(inputs) + repr(result)


@pytest.mark.parametrize(
    "error,code",
    [
        (fit.CalibrationFitError("FIT_EXACT_MISMATCH"), "FIT_EXACT_MISMATCH"),
        (SealedWorldError("SPEC_CHANGED"), "SPEC_CHANGED"),
        (CalibrationError("sandbox_refused"), "sandbox_refused"),
        (CalibrationError("SYN-private-cell/path"), "FIT_INPUT"),
    ],
)
def test_r8_closed_errors_are_rebuilt_without_their_private_chain(error, code):
    def broken():
        try:
            raise ValueError("SYN-private-cell/path")
        except ValueError as private:
            raise error from private

    with pytest.raises((fit.CalibrationFitError, SealedWorldError)) as caught:
        invented_fit.quiet_fit(broken)
    assert caught.value.args == (code,)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_r8_error_subclass_cannot_supply_private_error_text():
    class BrokenError(fit.CalibrationFitError):
        def __getattribute__(self, name):
            if name == "args":
                raise ValueError("SYN-private-error-text")
            return super().__getattribute__(name)

    def broken():
        raise BrokenError("FIT_EXACT_MISMATCH")

    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as caught:
        invented_fit.quiet_fit(broken)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize("field", ["consumer", "measure"])
def test_r8_unmatched_name_cannot_carry_a_private_cell(ready, config, tmp_path, field):
    pair = config.selection.checks[-1]
    pair = replace(
        pair, public=replace(pair.public, **{field: "SYN-private-cell/path"})
    )
    selection = replace(config.selection, checks=(pair,))
    inputs = again(ready, tmp_path, fit=replace(config, selection=selection))
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def summary_of(finished):
    inputs, _result = finished
    report = json.loads((inputs.destination / "fit.json").read_bytes())
    return fit.FitSummary(
        tuple(fit.FitCheckRow(**row) for row in report["checks"]),
        tuple(fit.FitGapRow(**row) for row in report["gaps"]),
    )


@pytest.mark.parametrize(
    "field,allowed", [("consumer", "census"), ("measure", "establishments")]
)
def test_r8_string_subclass_cannot_smuggle_a_value(finished, config, field, allowed):
    class Spoof(str):
        def __hash__(self):
            return hash(allowed)

        def __eq__(self, other):
            return other == allowed

    pair = config.selection.checks[0]
    pair = replace(
        pair, public=replace(pair.public, **{field: Spoof("SYN-private-cell/path")})
    )
    selection = replace(config.selection, checks=(pair,))
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        invented_fit._record(summary_of(finished), selection)


@example("census", "establishments")
@example("size", "establishments")
@example("employment.stock._groups", "nationality_share")
@example("pay", "monthly_average_wage")
@settings(deadline=None)
@given(st.text(), st.text())
def test_r8_only_producer_names_can_be_serialized(finished, config, consumer, measure):
    pair = config.selection.checks[0]
    pair = replace(
        pair, public=replace(pair.public, consumer=consumer, measure=measure)
    )
    selection = replace(config.selection, checks=(pair,))
    summary = summary_of(finished)
    if (consumer, measure) in {
        ("census", "establishments"),
        ("size", "establishments"),
        ("employment.stock._groups", "nationality_share"),
        ("pay", "monthly_average_wage"),
    }:
        record = invented_fit._record(summary, selection)
        assert set(record) == {
            "standing",
            "passed",
            "failed",
            "gap",
            "unmatched_checks",
        }
        assert record["unmatched_checks"] == (
            [] if consumer == "pay" else [{"consumer": consumer, "measure": measure}]
        )
    else:
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
            invented_fit._record(summary, selection)


def test_r9_finished_invented_fit_is_never_acceptance(
    ready, config, tmp_path, monkeypatch
):
    _made, _assembled, summaries = watch_run(monkeypatch)
    run_invented(again(ready, tmp_path, fit=config))
    with pytest.raises(
        fidelity.FidelityError, match=r"^SCORECARD_REQUIRED_CHECK_MISSING$"
    ):
        fidelity.require_fidelity_acceptance(summaries[0])
    assert "require_fidelity_acceptance" not in (
        Path(invented_fit.__file__).read_text()
        + Path(invented_run.__file__).read_text()
    )


def test_r10_same_seed_repeats_all_bytes(ready, config, finished, tmp_path):
    first, _result = finished
    second = again(ready, tmp_path, fit=config)
    run_invented(second)
    names = sorted(p.relative_to(first.destination) for p in files(first.destination))
    assert names == sorted(
        p.relative_to(second.destination) for p in files(second.destination)
    )
    assert "fit.fidelity.json" in [str(name) for name in names]
    for name in names:
        assert (first.destination / name).read_bytes() == (
            second.destination / name
        ).read_bytes(), name


def test_pay_average_outcome_and_target_digest_come_from_this_run(
    ready, config, tmp_path, monkeypatch
):
    original_inputs = assembling.fit_inputs
    _made, assembled, summaries = watch_run(monkeypatch)
    result = run_invented(again(ready, tmp_path / "good", fit=config))
    evidence = assembled[0][1].pay
    assert evidence is not None
    outcomes = fit.pay_outcomes(evidence)
    assert outcomes["MEANS"] not in fit.GAPS
    assert any(r.check_id == "MEANS" for r in summaries[0].checks), outcomes
    assert next(r.passed for r in summaries[0].checks if r.check_id == "MEANS") is (
        outcomes["MEANS"] == "PASS"
    )
    assert "MEANS" in result.record["fit"]["passed"]
    # Change one final reference amount, retaining every target, declaration
    # and input digest. The real fit must remeasure it and write a failure.
    first, *others = evidence.pay.reference
    changed_pay = replace(
        evidence.pay,
        reference=({**first, "reference_net_qar": "1000000"}, *others),
    )
    changed = replace(assembled[0][1], pay=replace(evidence, pay=changed_pay))
    changed_report = tmp_path / "changed-mean.json"
    fidelity.evaluate_fidelity(
        config.root,
        config.frozen,
        lambda _undeclared: changed,
        changed_report,
        grant=config.grant,
        needed_mounts=config.needed_mounts,
        needed_role=config.needed_role,
    )
    written = json.loads(changed_report.read_bytes())
    assert (
        next(r["passed"] for r in written["checks"] if r["check_id"] == "MEANS")
        is False
    )
    real = invented_run.build_reference

    def changed_target(*args, **kwargs):
        pay = real(*args, **kwargs)
        hashes = {**pay.metadata["input_hashes"], "targets": "c" * 64}
        return replace(pay, metadata={**pay.metadata, "input_hashes": hashes})

    monkeypatch.setattr(invented_run, "build_reference", changed_target)
    # Restore the observer so that the altered real producer result is the one
    # seen by both the run and the identity assertion above.
    monkeypatch.setattr(assembling, "fit_inputs", original_inputs)
    inputs = again(ready, tmp_path / "changed", fit=config)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_incompatible_private_mean_remains_a_gap(ready, config, tmp_path):
    pair = _pay_check()
    pair = replace(
        pair,
        private=replace(
            pair.private,
            chain=replace(pair.private.chain, sha256=config.further.salary.sha256),
        ),
    )
    selection = replace(config.selection, checks=(*config.selection.checks, pair))
    result = run_invented(
        again(ready, tmp_path, fit=replace(config, selection=selection))
    )
    assert "MEANS" in result.record["fit"]["gap"]
    assert "MEANS" not in result.record["fit"]["passed"]


def test_undeclared_means_are_never_read_and_the_spread_still_is(
    ready, config, tmp_path, monkeypatch
):
    pair = _pay_check()
    chain = replace(pair.private.chain, sha256=config.further.salary.sha256)
    pair = replace(pair, private=replace(pair.private, chain=chain))
    checks = (*config.selection.checks, pair)
    undeclared = replace(
        config,
        frozen=fidelity.prepare_fidelity(
            config.root,
            config.frozen.specifications.run_commit,
            ("spec.yaml",),
            pay_checks=config.frozen.plan.pay_checks,
            home_checks=config.frozen.plan.home_checks,
        ),
        selection=replace(config.selection, checks=checks),
    )
    seen = []
    real = fidelity.handed_families
    monkeypatch.setattr(
        fidelity, "handed_families", lambda given: seen.append(given) or real(given)
    )
    result = run_invented(again(ready, tmp_path, fit=undeclared))
    (given,) = seen
    assert given.pay.admissions == ()
    assert given.matches == ()
    assert "MEANS" in result.record["fit"]["gap"]
    assert "SPREAD" in result.record["fit"]["passed"] + result.record["fit"]["failed"]


def test_without_the_pay_check_declaration_no_pay_check_is_judged(
    ready, config, tmp_path
):
    plan = config.frozen.plan
    undeclared = replace(
        config,
        frozen=fidelity.prepare_fidelity(
            config.root,
            config.frozen.specifications.run_commit,
            ("spec.yaml",),
            public_means=plan.public_means,
        ),
    )
    record = run_invented(again(ready, tmp_path, fit=undeclared)).record["fit"]
    assert {"SPREAD", "MEANS"} <= set(record["gap"])
    assert not {"SPREAD", "MEANS"} & {*record["passed"], *record["failed"]}
