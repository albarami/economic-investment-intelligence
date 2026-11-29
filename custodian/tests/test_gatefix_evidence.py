"""Gate readers over invented receipts and manifests only."""

import ast
import inspect

import pytest
from custodian.tests.fixtures.heights import invented
from custodian.tests.method_pin_gather_fixtures import stage_method_pin_gather_build
from custodian.tests.test_source_completeness import entry, receipt

from eii_core.calc.building_heights import fallback_errors, height_counts
from eii_custodian.publicdata import assembly_reports as a
from eii_custodian.publicdata import completeness as c
from eii_custodian.publicdata import gate_report as g
from eii_custodian.publicdata.heights.manifest import METHOD_ID, manifest_block
from eii_custodian.publicdata.heights.model import load_rules
from eii_custodian.publicdata.heights.read import read_sources


def with_periods(function, *args, periods):
    kwargs = (
        {"observed_periods": periods}
        if "observed_periods" in inspect.signature(function).parameters
        else {}
    )
    return function(*args, **kwargs)


def release_case():
    row = entry("invented-release")
    bounds = ("2026-11-28", "2026-11-28")
    stored = {**receipt(row), "period_first": bounds[0], "period_last": bounds[1]}
    return row, bounds, stored


@pytest.mark.parametrize("different", [False, True])
def test_confirmation_release_period(different):
    row, bounds, stored = release_case()
    if different:
        stored["period_first"] = "2026-11-27"
    evidence = g.ConfirmationEvidence(
        "S2-T15",
        (row.key,),
        ("invented review",),
        dict.fromkeys(g.CONFIRMATION_CHECKS["S2-T15"], True),
        receipt_sha256={row.key: stored["sha256"]},
    )
    records = with_periods(
        g.confirmations, [evidence], [row], {row.key: stored}, periods={row.key: bounds}
    )
    assert next(record for record in records if record["task"] == "S2-T15")[
        "state"
    ] == ("pending" if different else "recorded")


@pytest.mark.parametrize("different", [False, True])
@pytest.mark.parametrize("reader", ["receipt_valid", "in_use"])
def test_direct_release_period(reader, different):
    row, bounds, stored = release_case()
    if different:
        stored["period_first"] = "2026-11-27"
    argument = stored if reader == "receipt_valid" else {row.key: stored}
    periods = bounds if reader == "receipt_valid" else {row.key: bounds}
    assert with_periods(getattr(c, reader), row, argument, periods=periods) is (
        not different
    )


@pytest.mark.parametrize("reader", ["receipt_valid", "in_use"])
def test_registry_period_unchanged(reader):
    row = entry(period_first="2026-11-20", period_last="2026-11-21")
    stored = receipt(row)
    argument = stored if reader == "receipt_valid" else {row.key: stored}
    for periods in (None, {}, {row.key: ("2026-11-28", "2026-11-28")}):
        direct = (
            periods.get(row.key)
            if isinstance(periods, dict) and reader == "receipt_valid"
            else periods
        )
        assert with_periods(
            getattr(c, reader), row, argument, periods=direct
        ) == getattr(c, reader)(row, argument)


def test_gather_period_object_shared(tmp_path, monkeypatch):
    build, *_ = stage_method_pin_gather_build(tmp_path)
    periods = {"invented-release": ("2026-11-28", "2026-11-28")}
    calls = []
    seen = {}

    def derive(build):
        calls.append(build)
        return periods

    original_check = c.check
    original_confirmations = g.confirmations

    def check(**kwargs):
        seen["check"] = kwargs.get("observed_periods")
        return original_check(**kwargs)

    def confirmations(*args, **kwargs):
        seen["confirmations"] = kwargs.get("observed_periods")
        return original_confirmations(*args, **kwargs)

    monkeypatch.setattr(a, "observed_periods", derive)
    monkeypatch.setattr(c, "check", check)
    monkeypatch.setattr(g, "confirmations", confirmations)
    a.gather_audit(build)
    assert len(calls) == 1
    assert seen["check"] is periods
    assert seen["confirmations"] is periods


def heights_condition(manifest, rules):
    if hasattr(a, "heights_manifest_matches"):
        return a.heights_manifest_matches(manifest, rules)
    # Exercise the base reader's actual expression before extraction, unchanged.
    tree = ast.parse(inspect.getsource(a.gather_audit))
    expression = next(
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "checked_heights"
            for target in node.targets
        )
        and isinstance(node.value, ast.BoolOp)
    )
    return eval(
        compile(ast.Expression(expression), "<base heights reader>", "eval"),
        {"manifest": manifest, "rules": rules, "METHOD_ID": METHOD_ID},
    )


@pytest.mark.parametrize(
    "order", ["writer", "changed", "list", "method", "storey", "errors"]
)
def test_heights_writer_order(order, tmp_path):
    rules = load_rules(invented.rules_file(tmp_path / "rules.yaml"))
    manifest = manifest_block(
        rules,
        read_sources(tmp_path / "cache", (), rules, bounds=None),
        height_counts([], []),
        fallback_errors([]),
        [],
    )
    if order == "changed":
        manifest["order"] = "changed precedence"
    if order == "list":
        manifest["order"] = list(rules.order)
    if order == "method":
        manifest["method"] = "invented wrong method"
    if order == "storey":
        manifest["storey_height_m"] = {**manifest["storey_height_m"], "value": "5"}
    if order == "errors":
        manifest["errors"] = []
    assert heights_condition(manifest, rules) is (order == "writer")
