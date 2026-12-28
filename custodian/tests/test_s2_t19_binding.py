"""Run-bound T19 evidence: invented receipts, unchanged registration and registry."""

import copy
import hashlib
import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import receipt
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata import assembly_reports as a
from eii_custodian.publicdata import gate_report as g
from eii_custodian.publicdata.completeness import in_use
from eii_custodian.publicdata.confirm_s2_t13 import load_confirmation
from eii_custodian.publicdata.fetch.own_run import OWN_RUN_CAVEAT, OWN_RUN_REASON
from eii_custodian.publicdata.fetch.registry import load_registry

REVIEW = Path("custodian/publicdata/review")
REGISTRATIONS = json.loads((REVIEW / "s2_t19_confirmation.yaml").read_text())["sources"]
ENTRIES = load_registry()
CONFIRMATION = load_confirmation(REVIEW / "s2_t13_confirmation.yaml")
SKIPS = ("gis_imagery_history",)
KEY = REGISTRATIONS[0]["key"]


def inputs(tender_receipt=False):
    rows = copy.deepcopy(REGISTRATIONS)
    entries = tuple(e for e in ENTRIES if e.key in {r["key"] for r in rows})
    receipts = {}
    for e in entries:
        if e.key in SKIPS or (e.key == "tenders_pub" and not tender_receipt):
            continue
        r = receipt(e)
        r["sha256"] = (
            "CITATION_ONLY"
            if e.kind == "citation_only"
            else hashlib.sha256(("SYN body " + e.key).encode()).hexdigest()
        )
        if "published_label" in e.period_field:
            r.update(
                period_first=None, period_last=None, coverage_note="distinct labels 2"
            )
        receipts[e.key] = r
    return rows, entries, receipts, CONFIRMATION


def gathered(tmp_path, monkeypatch, rows, entries, receipts, confirmation):
    """Capture the actual consumer evidence, including on the unchanged base."""
    from eii_custodian.publicdata import confirm_s2_t13
    from eii_custodian.publicdata.fetch import registry

    other_entries = tuple(
        e for e in ENTRIES if e.key not in {r["key"] for r in REGISTRATIONS}
    )
    build = context(tmp_path, entries + other_entries)
    build.receipts = receipts
    original_read = registry.read_yaml
    original_confirmations = g.confirmations
    captured = []

    def read(path):
        if Path(path).name == "s2_t19_confirmation.yaml":
            return {"sources": rows}
        return original_read(path)

    def capture(evidence, *args, **kwargs):
        captured.extend(e for e in evidence if e.task == "S2-T19")
        return original_confirmations(evidence, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(registry, "read_yaml", read)
        patch.setattr(confirm_s2_t13, "load_confirmation", lambda path: confirmation)
        patch.setattr(g, "confirmations", capture)
        try:
            a.gather_audit(build)
        except a.AssemblyError as exc:
            if str(exc) != "assembly_confirmation_invalid":
                raise
            return g.ConfirmationEvidence(
                "S2-T19",
                tuple(r["key"] for r in rows),
                ("s2_t19_confirmation.yaml",),
                {"confirmed": False},
            )
    return captured[0]


def produce(tmp_path, monkeypatch, args, run_receipts=None):
    """Before the new seam exists, assert on the old consumer, never an import."""
    rows, entries, receipts, confirmation = args
    if importlib.util.find_spec("eii_custodian.publicdata.confirm_s2_t19") is None:
        return gathered(tmp_path, monkeypatch, *args)
    from eii_custodian.publicdata.confirm_s2_t19 import bind

    bindings = bind(rows, entries, receipts, confirmation)
    return a.t19_evidence(bindings, receipts if run_receipts is None else run_receipts)


def state(evidence, entries, receipts):
    return next(
        row["state"]
        for row in g.confirmations([evidence], entries, receipts)
        if row["task"] == evidence.task
    )


@pytest.mark.parametrize(
    "tender_receipt,bound,pending", [(False, 74, 1), (True, 75, 0)]
)
def test_contract(tmp_path, monkeypatch, tender_receipt, bound, pending):
    args = inputs(tender_receipt)
    rows, entries, receipts, confirmation = args
    evidence = produce(tmp_path, monkeypatch, args)
    assert evidence.checks["confirmed"] is True
    assert evidence.details["counts"] == {
        "receipt_bound": bound,
        "skip_field": 1,
        "own_run_pending": pending,
        "refused": 0,
    }
    # Two of the bound rows are the household spending datasets, each with its receipt.
    spending = [
        "survey_ext/average-monthly-household-expenditure-and-consumption-by-groups-of-"
        f"goods-and-services-and-{end}"
        for end in ("consumption-quintiles", "household-size")
    ]
    held = evidence.receipt_sha256
    assert sorted(k for k in held if "household-expenditure" in k) == spending
    assert evidence.source_keys == tuple(row["key"] for row in rows)
    assert evidence.receipt_sha256 == {k: r["sha256"] for k, r in receipts.items()}
    assert evidence.details["keys"]["skip_field"] == list(SKIPS)
    assert evidence.details["keys"]["own_run_pending"] == (
        [] if tender_receipt else ["tenders_pub"]
    )
    assert evidence.details["keys"]["refused"] == []
    registered = {r["key"]: r for r in rows}
    by_key = {e.key: e for e in entries}
    for key in SKIPS:
        assert evidence.absence_reasons[key] == by_key[key].skip_reason
        assert evidence.details["skip_reasons"][key] == {
            "registered": registered[key]["skip_reason"],
            "registry": by_key[key].skip_reason,
        }
    if pending:
        assert evidence.absence_reasons["tenders_pub"] == OWN_RUN_REASON
        assert evidence.details["own_run_caveat"] == OWN_RUN_CAVEAT
    assert all(in_use(by_key[k], receipts) for k in receipts)
    assert state(evidence, entries, receipts) == "recorded"
    assert gathered(tmp_path, monkeypatch, *args) == evidence
    # A single refusal among the full registration must fail the consumer too.
    invalid = copy.deepcopy(receipts)
    invalid.pop(KEY)
    refused = produce(tmp_path, monkeypatch, (rows, entries, invalid, confirmation))
    assert refused.checks["confirmed"] is False
    assert refused.details["counts"]["refused"] == 1
    assert state(refused, entries, invalid) == "pending"


CASES = (
    "receipt_missing",
    "receipt_key_mismatch",
    "receipt_hash_missing",
    "receipt_time_missing",
    "skip_has_receipt",
    "skip_registration_outcome",
    "review_ref_missing",
    "registry_key_missing",
    "duplicate_key",
    "own_run_not_pending",
    "registration_outcome_invalid",
    "skip_key_not_permitted",
    "skip_reason_missing",
)


def changed(case):
    rows, entries, receipts, confirmation = inputs()
    key = KEY
    if case == "receipt_missing":
        receipts.pop(key)
    elif case == "receipt_key_mismatch":
        other = next(k for k in receipts if k != key)
        receipts[key] = receipts[other].copy()
    elif case == "receipt_hash_missing":
        receipts[key]["sha256"] = None
    elif case == "receipt_time_missing":
        receipts[key].pop("retrieved_utc")
    elif case == "skip_has_receipt":
        key = SKIPS[0]
        receipts[key] = receipt(next(e for e in entries if e.key == key))
    elif case == "skip_registration_outcome":
        key = SKIPS[0]
        next(r for r in rows if r["key"] == key)["outcome"] = "registered_not_fetched"
    elif case == "review_ref_missing":
        rows[0]["review_ref"] = ""
    elif case == "registry_key_missing":
        entries = tuple(e for e in entries if e.key != key)
    elif case == "duplicate_key":
        rows.append(rows[0].copy())
    elif case == "own_run_not_pending":
        key = "tenders_pub"
        confirmation = replace(
            confirmation, tender=replace(confirmation.tender, publisher="SYN other")
        )
    elif case == "registration_outcome_invalid":
        rows[0]["outcome"] = "fetched"
    elif case == "skip_key_not_permitted":
        rows[0]["outcome"] = "absent"
        entries = tuple(
            replace(e, skip_reason="SYN gap") if e.key == key else e for e in entries
        )
        receipts.pop(key)
    elif case == "skip_reason_missing":
        key = SKIPS[0]
        entries = tuple(
            replace(e, skip_reason="") if e.key == key else e for e in entries
        )
    return (rows, entries, receipts, confirmation), key


@pytest.mark.parametrize("case", CASES)
def test_refusal(tmp_path, monkeypatch, case):
    args, key = changed(case)
    evidence = produce(tmp_path, monkeypatch, args)
    assert evidence.details.get("refusals", {}).get(key) == case
    assert evidence.checks["confirmed"] is False
    assert state(evidence, args[1], args[2]) == "pending"


@pytest.mark.parametrize(
    "field,value", [("sha256", "d" * 64), ("retrieved_utc", "2026-11-19T00:00:00Z")]
)
def test_stale(tmp_path, monkeypatch, field, value):
    args = inputs()
    run = copy.deepcopy(args[2])
    run[KEY][field] = value
    evidence = produce(tmp_path, monkeypatch, args, run)
    assert KEY in evidence.details.get("stale_keys", [])
    assert evidence.checks["confirmed"] is False
    assert state(evidence, args[1], run) == "pending"


@pytest.mark.parametrize(
    "task,key,expected",
    [
        ("S2-T19", "tenders_pub", "recorded"),
        ("S2-T19", KEY, "pending"),
        ("S2-T15", "tenders_pub", "pending"),
    ],
)
def test_gate_own_run(task, key, expected):
    row = next(e for e in ENTRIES if e.key == key)
    evidence = g.ConfirmationEvidence(
        task,
        (key,),
        ("SYN review",),
        {check: True for check in g.CONFIRMATION_CHECKS[task]},
        absence_reasons={key: OWN_RUN_REASON},
    )
    assert state(evidence, (row,), {}) == expected


@settings(deadline=None)
@given(st.text(min_size=1).filter(lambda key: key != KEY))
def test_receipt_identity_is_never_inferred(key):
    from eii_custodian.publicdata.confirm_s2_t19 import bind

    rows, entries, receipts, confirmation = inputs()
    receipts[KEY]["key"] = key
    binding = bind(rows, entries, receipts, confirmation)
    assert (
        next(row for row in binding if row.key == KEY).reason == "receipt_key_mismatch"
    )
