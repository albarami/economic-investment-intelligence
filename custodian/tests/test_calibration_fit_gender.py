"""Private-table gender binding, invented declarations and admitted tables only."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction as F

import pytest
from custodian.tests.test_calibration_fit import declaration
from custodian.tests.test_calibration_selection import GRANT, REFERENCE, _further
from custodian.tests.worldgen.further_support import handed_further

from eii_custodian.worldgen.calibration import fit, fit_report
from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import load_further


def admitted(tmp_path, target="0.3"):
    _further(tmp_path, period="2025-12", population="covered_private")
    path = tmp_path / "declared_format.json"
    payload = json.loads(path.read_text())
    payload["further_tables"].append(
        {
            "role": "gender_mix",
            "file": "invented_gender.csv",
            "period": "2025-12",
            "population": "covered_private",
            "columns": [
                {"name": name, "kind": kind}
                for name, kind in (
                    ("occ", "occupation_group"),
                    ("act", "activity"),
                    ("cat", "category"),
                    ("share", "share"),
                )
            ],
        }
    )
    path.write_text(json.dumps(payload))
    (tmp_path / "invented_gender.csv").write_text(
        f"occ,act,cat,share\n1,A,syn_alpha,{target}\n1,A,syn_beta,{1 - Decimal(target)}\n"
    )
    tables, declaration_bytes = handed_further(tmp_path)
    further = load_further(
        tables,
        read_declaration(declaration_bytes),
        REFERENCE,
        GRANT,
        needed_mounts=GRANT.mounts,
        needed_role=GRANT.role,
    )
    return further


def binding(further, **changes):
    args = dict(
        state=further.gender,
        declaration=declaration(target_population="covered_private"),
        cells=(fit.GenderFitCell("1", "A", 400),),
        categories=("syn_alpha", "syn_beta"),
        population="covered_private",
        period="2025-12",
    )
    args.update(changes)
    return fit.EmploymentGenderSpec(**args)


def evaluate(plan, further, observed=((120, 280),)):
    return fit.evaluate_fit(
        plan,
        fit.FitInputs(shares=(("EMPLOYMENT_GENDER", observed),), further=further),
        grant=GRANT,
        needed_mounts=GRANT.mounts,
        needed_role=GRANT.role,
    )


def test_private_table_constructs_targets_and_value_free_report(tmp_path, capsys):
    further = admitted(tmp_path)
    spec = binding(further)
    plan = fit.prepare_fit(fit.load_roster(), employment_gender=spec)
    assert plan.shares[0].cells[0].targets == (F(3, 10), F(7, 10))
    assert plan.family_size == 1
    good = evaluate(plan, further)
    assert next(r for r in good.checks if r.check_id == "EMPLOYMENT_GENDER").passed
    bad = evaluate(plan, further, ((200, 200),))
    assert not next(r for r in bad.checks if r.check_id == "EMPLOYMENT_GENDER").passed
    doc = fit_report.report_document(good)
    row = next(r for r in doc["checks"] if r["check_id"] == "EMPLOYMENT_GENDER")
    assert row == {
        "check_id": "EMPLOYMENT_GENDER",
        "tolerance_ref": "fit.gender_mix.tolerance",
        "passed": True,
    }
    body = json.dumps(doc)
    assert all(
        value not in body
        for value in (
            "syn_alpha",
            "syn_beta",
            "0.3",
            "120",
            "280",
            "invented_gender.csv",
            "targets",
        )
    )
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize(
    "plant",
    [
        "public",
        "record_join",
        "missing_mapping",
        "wrong_mapping",
        "population",
        "period",
        "missing_declaration",
    ],
)
def test_gender_binding_prohibitions_and_declaration_gaps(tmp_path, plant):
    further = admitted(tmp_path)
    changes = {
        "public": {"origin": "public"},
        "record_join": {"record_join": True},
        "missing_mapping": {"cells": ()},
        "wrong_mapping": {"cells": (fit.GenderFitCell("2", "A", 400),)},
        "population": {"population": "other_private"},
        "period": {"period": "2024-12"},
        "missing_declaration": {"declaration": None},
    }[plant]
    spec = binding(further, **changes)
    if plant in {"public", "record_join"}:
        with pytest.raises(
            fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"
        ):
            fit.prepare_fit(fit.load_roster(), employment_gender=spec)
    else:
        plan = fit.prepare_fit(fit.load_roster(), employment_gender=spec)
        summary = evaluate(plan, further)
        expected = {
            "missing_mapping": "MISSING_DECLARATIONS",
            "wrong_mapping": "UNCONFIRMED_MAPPING",
            "population": "MISMATCHED_POPULATION",
            "period": "MISMATCHED_PERIOD",
            "missing_declaration": "MISSING_METHOD",
        }[plant]
        assert (
            next(
                g for g in summary.gaps if g.check_id == "EMPLOYMENT_GENDER"
            ).gap_reason
            == expected
        )
        assert not any(r.check_id == "EMPLOYMENT_GENDER" for r in summary.checks)


def test_gender_table_absent_is_not_drawn_before_observation_access(tmp_path):
    further = _further(tmp_path)
    spec = binding(further)
    plan = fit.prepare_fit(fit.load_roster(), employment_gender=spec)

    class Poison:
        def __len__(self):
            raise AssertionError("gender observations read without table")

    summary = evaluate(plan, further, Poison())
    assert (
        next(g for g in summary.gaps if g.check_id == "EMPLOYMENT_GENDER").gap_reason
        == "NOT_DRAWN"
    )
    assert not plan.shares


def test_gender_table_cannot_drift_between_binding_and_evaluation(tmp_path):
    further = admitted(tmp_path)
    plan = fit.prepare_fit(fit.load_roster(), employment_gender=binding(further))
    altered = replace(further.gender.table, sha256="b" * 64)
    changed = replace(further, gender=replace(further.gender, table=altered))
    with pytest.raises(fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"):
        evaluate(plan, changed)


def test_direct_gender_call_cannot_replace_bound_table_targets(tmp_path):
    further = admitted(tmp_path)
    plan = fit.prepare_fit(fit.load_roster(), employment_gender=binding(further))
    family = plan.shares[0]
    forged = replace(
        family, cells=(replace(family.cells[0], targets=(F(1, 2), F(1, 2))),)
    )
    assert (
        fit.share_outcome(
            replace(plan, shares=(forged,)), "EMPLOYMENT_GENDER", ((200, 200),)
        )
        == "PUBLIC_SEX_JOIN_FORBIDDEN"
    )


@pytest.mark.parametrize(
    "plant",
    [
        "role",
        "columns",
        "extra_column",
        "duplicate_kind",
        "missing_category",
        "duplicate_category",
        "extra_category",
        "share_sum",
        "negative",
        "zero_total",
        "duplicate_mapping",
        "missing_period",
        "declaration_population",
        "invalid_state",
    ],
)
def test_private_gender_adapter_has_no_implicit_mapping_or_target(tmp_path, plant):
    further = admitted(tmp_path)
    spec = binding(further)
    table = further.gender.table
    expected = "MISSING_DECLARATIONS"
    if plant == "role":
        table = replace(table, role="public_sex")
    elif plant == "columns":
        table = replace(table, columns=table.columns[1:])
    elif plant == "extra_column":
        table = replace(table, rows=({**table.rows[0], "extra": "1"}, table.rows[1]))
    elif plant == "duplicate_kind":
        table = replace(table, columns=(*table.columns, table.columns[0]))
    elif plant == "missing_category":
        table = replace(table, rows=table.rows[:1])
    elif plant == "duplicate_category":
        table = replace(table, rows=(*table.rows, table.rows[0]))
    elif plant == "extra_category":
        table = replace(
            table, rows=({**table.rows[0], "cat": "syn_extra"}, table.rows[1])
        )
    elif plant == "share_sum":
        table = replace(table, rows=({**table.rows[0], "share": "0.4"}, table.rows[1]))
    elif plant in {"negative", "zero_total"}:
        table = replace(
            table,
            rows=tuple(
                {**r, "share": "-1" if plant == "negative" else "0"} for r in table.rows
            ),
        )
    elif plant == "duplicate_mapping":
        spec = replace(spec, cells=(*spec.cells, spec.cells[0]))
        expected = "UNCONFIRMED_MAPPING"
    elif plant == "missing_period":
        table = replace(table, period=None)
    elif plant == "declaration_population":
        spec = replace(
            spec,
            declaration=replace(spec.declaration, target_population="other_private"),
        )
        expected = "MISMATCHED_POPULATION"
    elif plant == "invalid_state":
        spec = replace(spec, state=replace(spec.state, status="unknown"))
    if plant != "invalid_state":
        spec = replace(spec, state=replace(spec.state, table=table))
    if plant == "role":
        with pytest.raises(
            fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"
        ):
            fit.prepare_fit(fit.load_roster(), employment_gender=spec)
    else:
        assert fit.employment_gender_family(spec) == expected


def test_gender_whole_counts_normalize_exactly_and_all_cells_are_bound(tmp_path):
    from eii_custodian.worldgen.calibration.values import ColumnDecl

    further = admitted(tmp_path)
    table = further.gender.table
    table = replace(
        table,
        columns=(*table.columns[:-1], ColumnDecl("share", "whole")),
        rows=tuple(
            {**r, "share": str(n)} for r, n in zip(table.rows, (1, 2), strict=True)
        ),
    )
    spec = replace(binding(further), state=replace(further.gender, table=table))
    family = fit.employment_gender_family(spec)
    assert family.cells[0].targets == (F(1, 3), F(2, 3))
    assert (
        fit.employment_gender_family(
            replace(spec, categories=("syn_alpha", "syn_alpha"))
        )
        == "MISSING_DECLARATIONS"
    )
    assert (
        fit.employment_gender_family(
            replace(spec, cells=(fit.GenderFitCell("1", "A", 0),))
        )
        == "MISSING_DECLARATIONS"
    )
