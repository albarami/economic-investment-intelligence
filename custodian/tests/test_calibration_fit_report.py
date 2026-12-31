"""The value-free report is a closed projection, never a raw-object serializer."""

from dataclasses import replace
from pathlib import Path

import pytest

from eii_custodian.worldgen.calibration import fit, fit_report
from eii_custodian.worldgen.wages.check_declarations import declare_pay_checks


def safe():
    p = fit.prepare_fit(fit.load_roster())
    return fit.evaluate_fit(
        p,
        fit.FitInputs(),
        grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
        needed_mounts=frozenset({"invented"}),
        needed_role="invented",
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("target", 4500),
        ("residual", "0.073"),
        ("label", "invented_cell"),
        ("count", 9),
        ("raw", {"nested": 4500}),
    ],
)
def test_unknown_and_nested_values_refused_atomically(tmp_path, field, value, capsys):
    document = fit_report.report_document(safe())
    document["gaps"][0][field] = value
    path = tmp_path / "fit.json"
    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"
    ) as caught:
        fit_report.write_fit_report(path, document)
    assert caught.value.args == ("FIT_REPORT_VALUE_LEAK",)
    assert not path.exists()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("field", ["check_id", "gap_reason"])
@pytest.mark.parametrize(
    "value",
    ["4500", "0.073", 4500, {"nested": 4500}],
    ids=["integer_text", "decimal_text", "integer", "nested"],
)
def test_gap_fields_are_closed(tmp_path, field, value):
    document = fit_report.report_document(safe())
    document["gaps"][0][field] = value
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.write_fit_report(tmp_path / "fit.json", document)


def test_pass_tolerance_reference_and_boolean_are_closed(tmp_path):
    entry = fit.load_roster()[0]
    for row in (
        {"check_id": entry.check_id, "tolerance_ref": "4500", "passed": True},
        {"check_id": entry.check_id, "tolerance_ref": entry.tolerance_ref, "passed": 1},
    ):
        with pytest.raises(fit.CalibrationFitError, match="FIT_REPORT_VALUE_LEAK"):
            fit_report.write_fit_report(
                tmp_path / "fit.json", {"checks": [row], "gaps": []}
            )


def test_raw_repr_never_called_and_error_never_embeds_unknown_code(tmp_path):
    class Secret:
        def __repr__(self):
            raise AssertionError("repr forbidden")

    with pytest.raises(fit.CalibrationFitError, match="FIT_REPORT_VALUE_LEAK"):
        fit_report.write_fit_report(tmp_path / "fit.json", Secret())
    for value in ("4500", "0.073", Secret()):
        assert fit.CalibrationFitError(value).args == ("FIT_INPUT",)


def test_identical_safe_bytes_and_complete_roster_required(tmp_path):
    summary = safe()
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    fit_report.write_fit_report(first, summary)
    fit_report.write_fit_report(second, summary)
    assert first.read_bytes() == second.read_bytes()
    doc = fit_report.report_document(summary)
    assert set(doc) == {"checks", "gaps"}
    assert all(set(row) == {"check_id", "gap_reason"} for row in doc["gaps"])
    with pytest.raises(fit.CalibrationFitError, match="FIT_REPORT_VALUE_LEAK"):
        fit_report.write_fit_report(
            tmp_path / "incomplete.json", replace(summary, gaps=summary.gaps[1:])
        )


def test_failed_rows_written_before_gate_refuses(tmp_path):
    summary = safe()
    entry = fit.load_roster()[0]
    failed = replace(
        summary,
        checks=(fit.FitCheckRow(entry.check_id, entry.tolerance_ref, False),),
        gaps=tuple(g for g in summary.gaps if g.check_id != entry.check_id),
    )
    destination = tmp_path / "failed.json"
    fit_report.write_fit_report(destination, failed)
    assert b'"passed":false' in destination.read_bytes()
    with pytest.raises(fit.CalibrationFitError, match="FIT_OUT_OF_TOLERANCE"):
        fit.require_fit_acceptance(failed)


def test_existing_report_survives_bad_replacement(tmp_path: Path):
    path = tmp_path / "fit.json"
    fit_report.write_fit_report(path, safe())
    before = path.read_bytes()
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.write_fit_report(
            path, {"gaps": [{"gap_reason": "4500"}], "checks": []}
        )
    assert path.read_bytes() == before


def test_different_internal_values_with_equal_outcomes_have_identical_safe_bytes(
    tmp_path,
):
    from fractions import Fraction

    roster = fit.load_roster()
    declared = declare_pay_checks()
    entry = next(e for e in roster if e.check_id == "F11")
    plan = fit.prepare_fit(roster, pay_checks=declared)
    reports = []
    for value in (Fraction(5000), Fraction(6000)):
        inputs = fit.FitInputs(
            fixed=(fit.FixedEvidence("F11", (value,), (value,), declaration=entry),),
            pay_checks=declared,
        )
        summary = fit.evaluate_fit(
            plan,
            inputs,
            grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
            needed_mounts=frozenset({"invented"}),
            needed_role="invented",
        )
        reports.append(fit_report.report_document(summary))
    assert reports[0] == reports[1]


@pytest.mark.parametrize(
    "check_id",
    ["CENSUS", "F19", "F21", "X1", "INTERNATIONAL_VISITORS", "OTHER_CORRELATIONS"],
)
def test_open_values_cannot_be_encoded_as_report_passes(tmp_path, check_id):
    summary = safe()
    entry = next(e for e in fit.load_roster() if e.check_id == check_id)
    forged = replace(
        summary,
        checks=(fit.FitCheckRow(check_id, entry.tolerance_ref, True),),
        gaps=tuple(g for g in summary.gaps if g.check_id != check_id),
    )
    with pytest.raises(fit.CalibrationFitError, match="FIT_REPORT_VALUE_LEAK"):
        fit_report.write_fit_report(tmp_path / "fit.json", forged)


def test_publish_and_cleanup_errors_have_closed_args(tmp_path, monkeypatch, capsys):
    import os

    def fail_publish(*args, **kwargs):
        raise OSError("4500")

    def fail_cleanup(*args, **kwargs):
        raise OSError("0.073")

    monkeypatch.setattr(os, "replace", fail_publish)
    monkeypatch.setattr(Path, "unlink", fail_cleanup)
    with pytest.raises(fit.CalibrationFitError, match="FIT_INPUT") as caught:
        fit_report.write_fit_report(tmp_path / "fit.json", safe())
    assert caught.value.args == ("FIT_INPUT",)
    assert capsys.readouterr() == ("", "")


def test_check_row_schema_refuses_null_tolerance():
    import json

    from eii_custodian.conformance.schema_check import document_errors

    schema = json.loads(
        (
            fit.repository_root() / "custodian/worldgen/calibration_fit.schema.json"
        ).read_bytes()
    )
    assert document_errors(
        schema,
        {
            "checks": [{"check_id": "CENSUS", "tolerance_ref": None, "passed": True}],
            "gaps": [],
        },
    )


@pytest.mark.parametrize("empty", [None, ""])
def test_any_empty_roster_reference_refuses_a_check_row(monkeypatch, empty):
    summary = safe()
    roster = fit.load_roster()
    first = replace(roster[0], tolerance_ref=empty)
    monkeypatch.setattr(fit_report, "load_roster", lambda: (first, *roster[1:]))
    forged = replace(
        summary,
        checks=(fit.FitCheckRow(first.check_id, empty, True),),
        gaps=tuple(g for g in summary.gaps if g.check_id != first.check_id),
    )
    with pytest.raises(fit.CalibrationFitError, match="FIT_REPORT_VALUE_LEAK"):
        fit_report.report_document(forged)


@pytest.mark.parametrize("empty", [None, ""])
def test_code_guard_refuses_empty_reference_without_schema(monkeypatch, empty):
    roster = fit.load_roster()
    swapped = tuple(
        replace(e, tolerance_ref=empty) if e.check_id == "CENSUS" else e for e in roster
    )
    monkeypatch.setattr(fit_report, "load_roster", lambda: swapped)
    monkeypatch.setattr(fit_report, "document_errors", lambda schema, doc: [])
    summary = safe()
    forged = replace(
        summary,
        checks=(fit.FitCheckRow("CENSUS", empty, True),),
        gaps=tuple(g for g in summary.gaps if g.check_id != "CENSUS"),
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.report_document(forged)
