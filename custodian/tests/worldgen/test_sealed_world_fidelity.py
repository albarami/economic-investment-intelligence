"""Pre-run Git evidence and existing value-free fit integration."""

from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.sealed_world_helpers import SCHEMA_PATH, git
from custodian.tests.worldgen.sealed_world_helpers import history as sealed_history
from custodian.tests.worldgen.test_fit_exact_targets import MA, ROWS, _evidence, _row

from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.history import freeze_specs, verify_specs
from eii_custodian.worldgen.residence.check_declarations import declare_home_checks
from eii_custodian.worldgen.sealed import SealedWorldError


def history(root):
    repo = repository_root(Path(__file__))
    extra = {
        name: (repo / name).read_bytes()
        for name in fidelity.SPEC_PATHS
        if name != SCHEMA_PATH
    }
    return sealed_history(root, {**extra, "spec.yaml": b"tolerance: invented-only\n"})


def test_tolerances_precede_candidate_and_cannot_change(tmp_path):
    root = tmp_path / "repo"
    prior, head = history(root)
    frozen = freeze_specs(root, head, ("spec.yaml",))
    assert frozen.files[0].introduced_commit == prior
    verify_specs(root, frozen)
    (root / "spec.yaml").write_text("tolerance: late\n")
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        verify_specs(root, frozen)
    git(root, "add", "spec.yaml")
    git(root, "commit", "-qm", "test: late tolerance")
    with pytest.raises(SealedWorldError, match=r"^SPEC_NOT_BEFORE_RUN$"):
        freeze_specs(root, git(root, "rev-parse", "HEAD"), ("spec.yaml",))


def test_dirty_tracked_tree_cannot_claim_committed_code_identity(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    (root / "code.py").write_text("# invented uncommitted code\n")
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        freeze_specs(root, head, ("spec.yaml",))


def test_fidelity_missing_and_boundary_are_never_false_passes(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    homes = declare_home_checks()
    frozen = fidelity.prepare_fidelity(root, head, ("spec.yaml",), home_checks=homes)
    called = []

    def candidate():
        called.append("candidate")
        return fit.FitInputs(
            home_checks=homes,
            fixed=(
                fit.FixedEvidence(
                    "F7",
                    (F(52, 100),),
                    (F(1, 2),),
                    denominator=1000,
                    declaration=next(
                        e for e in frozen.plan.roster if e.check_id == "F7"
                    ),
                ),
            ),
        )

    result = fidelity.evaluate_fidelity(
        root,
        frozen,
        lambda _undeclared: candidate(),
        tmp_path / "fit.json",
        grant=SandboxGrant(frozenset({"invented"}), "test"),
        needed_mounts=frozenset({"invented"}),
        needed_role="test",
    )
    assert called == ["candidate"]
    assert next(r for r in result.checks if r.check_id == "F7").passed
    assert {r.check_id for r in result.gaps} >= {"F19", "F21", "X1"}
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REQUIRED_CHECK_MISSING$"):
        fit.require_fit_acceptance(result)
    page = fidelity.proof_page(result)
    assert "F17: withdrawn" in page and "F18: withdrawn" in page
    assert "H4_ASSIGNMENT_MISSING" in page and "H5_REVIEW_NOT_RECORDED" in page
    import json

    machine = json.loads((tmp_path / "fit.fidelity.json").read_bytes())
    assert machine["scorecard"]["plausibility"][0]["counts_toward_claim"] is False
    assert machine["scorecard"]["withdrawn"] == ["F17", "F18", "H6"]
    assert "0.52" not in page and "1000" not in page
    machine_body = (tmp_path / "fit.fidelity.json").read_text()
    assert (
        "0.52" not in machine_body
        and "52/100" not in machine_body
        and "1000" not in machine_body
    )
    bad = replace(candidate().fixed[0], observed=(F(521, 1000),))
    result = fidelity.evaluate_fidelity(
        root,
        frozen,
        lambda _undeclared: fit.FitInputs(fixed=(bad,), home_checks=homes),
        tmp_path / "outside.json",
        grant=SandboxGrant(frozenset({"invented"}), "test"),
        needed_mounts=frozenset({"invented"}),
        needed_role="test",
    )
    assert not next(r for r in result.checks if r.check_id == "F7").passed


def test_late_spec_stops_before_candidate(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ("spec.yaml",))
    (root / "spec.yaml").write_text("late")
    called = []
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        fidelity.evaluate_fidelity(
            root,
            frozen,
            lambda _undeclared: called.append(1) or fit.FitInputs(),
            tmp_path / "out",
            grant=SandboxGrant(frozenset({"invented"}), "test"),
            needed_mounts=frozenset({"invented"}),
            needed_role="test",
        )
    assert not called


def test_report_omission_and_private_leak_refused():
    summary = fit.FitSummary((), ())
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fidelity.proof_page(summary)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fidelity.proof_page({"checks": [], "gaps": [], "target": "private"})


def test_required_specification_is_frozen_even_when_caller_omits_it(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ("spec.yaml",))
    assert set(fidelity.SPEC_PATHS) <= {
        entry.name for entry in frozen.specifications.files
    }
    (root / fidelity.SPEC_PATHS[0]).write_text("late")
    called = []
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        fidelity.evaluate_fidelity(
            root,
            frozen,
            lambda _undeclared: called.append(1),
            tmp_path / "out",
            grant=None,
            needed_mounts=frozenset(),
            needed_role="",
        )
    assert not called


def test_failed_exact_result_stops_construction_after_safe_report(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    homes = declare_home_checks()
    frozen = fidelity.prepare_fidelity(root, head, ("spec.yaml",), home_checks=homes)
    rows = (_row(MA, "residents", 10), *ROWS[1:])
    evidence = _evidence(population_rows=rows)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_EXACT_MISMATCH$"):
        fidelity.evaluate_fidelity(
            root,
            frozen,
            lambda _undeclared: fit.FitInputs(people=evidence, home_checks=homes),
            tmp_path / "exact.json",
            grant=SandboxGrant(frozenset({"invented"}), "test"),
            needed_mounts=frozenset({"invented"}),
            needed_role="test",
        )
    body = (tmp_path / "exact.json").read_text()
    assert '"passed":false' in body
    assert "observed" not in body and "target" not in body


def test_producer_cannot_change_specification_after_candidate_access(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    declaration = fit.ShareDeclaration(
        numerator="invented category",
        denominator="invented all",
        target_population="invented workers",
        unit="workers",
        weights="equal",
        conditional_independence="invented independent",
        eligibility="fixed",
        mechanism="iid_equal_weight",
        categories=("qatari", "non_qatari"),
    )
    family = fit.ShareFamily(
        "NATIONALITY", declaration, (fit.ShareCellSpec(10, (F(1, 2), F(1, 2))),)
    )
    frozen = fidelity.prepare_fidelity(root, head, ("spec.yaml",), (family,))

    def candidate(_undeclared):
        object.__setattr__(declaration, "eligibility", "observed-dependent")
        return fit.FitInputs()

    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        fidelity.evaluate_fidelity(
            root,
            frozen,
            candidate,
            tmp_path / "out.json",
            grant=SandboxGrant(frozenset({"invented"}), "test"),
            needed_mounts=frozenset({"invented"}),
            needed_role="test",
        )
    assert not (tmp_path / "out.json").exists()
