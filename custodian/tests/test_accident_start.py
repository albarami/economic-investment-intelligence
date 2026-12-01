"""Invented immutable receipts prove the accident consumer's blocking handoff."""

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata import accident_start as start
from eii_custodian.publicdata.assembly_io import write_record
from eii_custodian.publicdata.fetch import registry
from eii_custodian.publicdata.fetch.resume import RUN_NAME
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.publicdata.gate_report import CONFIRMATION_TASKS

SPANS = {2031: [100, 140], 2032: [200, 260]}
STAMP = "2031-05-06T07:08:09Z"


def _requests():
    return [
        {
            "url": "https://example.invalid/meta",
            "sha256": "a" * 64,
            "bytes": 9,
            "row_count": 5,
        },
        {
            "url": "https://example.invalid/plan",
            "sha256": "b" * 64,
            "bytes": 9,
            "row_count": 2,
        },
        {
            "url": "https://example.invalid/export?where=year%28accident_year%29%3D2031",
            "sha256": "c" * 64,
            "bytes": 120,
            "row_count": 2,
        },
        {
            "url": "https://example.invalid/export?where=year%28accident_year%29%3D2032",
            "sha256": "d" * 64,
            "bytes": 230,
            "row_count": 3,
        },
    ]


def _audit():
    return {
        "completeness": [{"id": "accident", "state": "in use", "reason": ""}],
        "terms": [{"own_words_state": "recorded"}],
        "oi03": {"state": "recorded"},
        "confirmations": [
            {"task": task, "state": "recorded"} for task in CONFIRMATION_TASKS
        ],
        "regressions": {"missing": [], "mismatch": ""},
    }


def _build(tmp_path, monkeypatch, case="good", size=120):
    monkeypatch.setattr(
        registry,
        "read_yaml",
        lambda _path: {"accident_spans": {} if case == "spans" else SPANS},
    )
    requests = _requests()
    requests[2]["bytes"] = size
    side = {
        "source_id": "accident",
        "key": "accident",
        "retrieved_utc": STAMP,
        "source_modified": "",
        "requests": requests,
    }
    rows = [{"accident_year": "invented"}] * 5
    if case == "source":
        side["key"] = "invented"
    elif case == "field":
        del requests[0]["bytes"]
    elif case == "wrong_year":
        requests[2]["url"] = (
            "https://example.invalid/export?where=year(accident_year)=2030"
        )
    elif case == "duplicate_year":
        requests[3]["url"] = requests[2]["url"]
    elif case == "missing_year":
        requests.pop()
    elif case == "above":
        requests[2]["bytes"] = 141
    elif case == "below":
        requests[2]["bytes"] = 99
    elif case == "hash":
        requests[2]["sha256"] = "malformed"
    elif case == "repeated_hash":
        requests[3]["sha256"] = requests[2]["sha256"]
    elif case == "row_count":
        requests[2]["row_count"] = 0
    elif case == "body_count":
        rows.pop()
    elif case == "plan":
        requests[1]["row_count"] = 3
    elif case == "meta":
        requests[0]["row_count"] = 6
    if case == "url_shape":
        requests[2]["url"] = "https://example.invalid/export?where=invented"
    elif case == "requests_short":
        side["requests"] = requests[:2]
    cache = tmp_path / "cache"
    snapshot = publish_snapshot(
        cache / "accident",
        "json",
        b"invalid" if case == "body_invalid" else json.dumps(rows).encode(),
        side,
    )
    if case != "selection":
        write_record(cache, "snapshot_pins.json", {"accident": snapshot.sha256})
    if case == "selection_invalid":
        write_record(cache, "snapshot_pins.json", {"accident": "invalid"})
    if case == "tamper":
        snapshot.path.chmod(0o644)
        snapshot.path.write_bytes(snapshot.path.read_bytes() + b" ")
    if case != "binding_missing":
        write_record(
            cache,
            "assembly/reviewed_selections.json",
            {
                "selected": {
                    "accident": "e" * 64 if case == "binding_other" else snapshot.sha256
                }
            },
        )
    if case != "audit_missing":
        audit = _audit()
        if case == "audit_refused":
            audit["regressions"]["mismatch"] = "invented"
        write_record(cache, "assembly/final_audit.json", audit)
    if case == "binding_shape":
        write_record(cache, "assembly/reviewed_selections.json", [])
    elif case == "audit_shape":
        write_record(cache, "assembly/final_audit.json", [])
    write_record(cache, RUN_NAME, {"state": "complete"})
    return cache, snapshot


def test_control(tmp_path, monkeypatch):
    cache, snapshot = _build(tmp_path, monkeypatch)
    assert start.accident_start_check(cache) == {
        "identity": snapshot.sha256,
        "sha256": snapshot.sha256,
        "retrieved_utc": STAMP,
        "years": [2031, 2032],
        "state": "start_allowed",
    }


CASES = [
    ("selection_invalid", "accident_selection_missing"),
    ("body_invalid", "accident_partition_count"),
    ("binding_shape", "accident_assembly_unbound"),
    ("audit_shape", "accident_assembly_unsuccessful"),
    ("url_shape", "accident_partition_year"),
    ("requests_short", "accident_receipt_invalid"),
    ("spans", "accident_spans_unconfirmed"),
    ("selection", "accident_selection_missing"),
    ("tamper", "accident_receipt_invalid"),
    ("source", "accident_receipt_invalid"),
    ("field", "accident_receipt_invalid"),
    ("wrong_year", "accident_partition_year"),
    ("duplicate_year", "accident_partition_year"),
    ("missing_year", "accident_partition_year"),
    ("above", "accident_partition_span"),
    ("below", "accident_partition_span"),
    ("hash", "accident_partition_hash"),
    ("repeated_hash", "accident_partition_hash"),
    ("row_count", "accident_partition_count"),
    ("body_count", "accident_partition_count"),
    ("plan", "accident_plan_changed"),
    ("meta", "accident_partition_count"),
    ("binding_missing", "accident_assembly_unbound"),
    ("binding_other", "accident_assembly_unbound"),
    ("audit_missing", "accident_assembly_unsuccessful"),
    ("audit_refused", "accident_assembly_unsuccessful"),
]


@pytest.mark.parametrize("case,reason", CASES, ids=[case for case, _ in CASES])
def test_refused(tmp_path, monkeypatch, case, reason):
    cache, _ = _build(tmp_path, monkeypatch, case)
    with pytest.raises(start.AccidentStartRefused) as raised:
        start.accident_start_check(cache)
    assert str(raised.value) == reason


@settings(deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.integers(min_value=100, max_value=140))
def test_inclusive_span(tmp_path, monkeypatch, size):
    cache, _ = _build(tmp_path / str(size), monkeypatch, size=size)
    assert start.accident_start_check(cache)["state"] == "start_allowed"


@pytest.mark.parametrize(
    "case,reason",
    [
        ("skipped", "accident_assembly_unconsumed"),
        ("not_in_use", "accident_assembly_unconsumed"),
        ("absent", "accident_assembly_unconsumed"),
        ("duplicate", "accident_assembly_unconsumed"),
        ("run_missing", "accident_build_incomplete"),
        ("run_interrupted", "accident_build_incomplete"),
        ("run_shape", "accident_build_incomplete"),
    ],
)
def test_consumed_complete(tmp_path, monkeypatch, case, reason):
    cache, _ = _build(tmp_path, monkeypatch)
    audit = _audit()
    if case == "skipped":
        audit["completeness"][0]["state"] = "NO_DATA"
    elif case == "not_in_use":
        audit["completeness"][0]["state"] = "not yet read"
    elif case == "absent":
        audit["completeness"][0]["id"] = "invented"
    elif case == "duplicate":
        audit["completeness"] *= 2
    elif case == "run_missing":
        (cache / RUN_NAME).unlink()
    elif case == "run_interrupted":
        write_record(cache, RUN_NAME, {"state": "interrupted"})
    elif case == "run_shape":
        write_record(cache, RUN_NAME, [])
    write_record(cache, "assembly/final_audit.json", audit)
    with pytest.raises(start.AccidentStartRefused) as raised:
        start.accident_start_check(cache)
    assert str(raised.value) == reason
