"""Closed publisher-hidden route, using invented responses and temporary snapshots."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from custodian.tests.test_publicdata_licence import _entry
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.allowlist import approve, host_of
from eii_custodian.publicdata.fetch.build import run_build
from eii_custodian.publicdata.fetch.kinds import _metadata_url, prepare
from eii_custodian.publicdata.fetch.receipts import sha256_hex, sidecar_for
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.publicdata.fetch.transport import Response, TransportFault

OBSERVED = "2024-04-07T03:00:00Z"
RETRIEVED = "2024-02-03T01:00:00Z"
CHECKED = "2024-03-05T02:00:00Z"
MODIFIED = "2024-04-06T04:00:00Z"
MEASURES = (
    "supply",
    "demand",
    "occupancy_rate",
    "average_daily_rate",
    "revenue_per_available_room",
    "sample_properties",
    "sample_rooms",
    "census_properties",
    "census_rooms",
)
BODY = json.dumps(
    [dict(segment="syn-class", date="2024-01", **dict.fromkeys(MEASURES, 17))]
).encode()


def entry(key="hotel_segment"):
    return replace(
        _entry(),
        key=key,
        source_id=key,
        slug="syn-hidden",
        url="https://www.data.gov.qa/api/explore/v2.1/catalog/datasets/syn-hidden/exports/json",
        columns=(
            ("segment", "string"),
            ("date", "string"),
            *((name, "number") for name in MEASURES),
        ),
        release_tables=("pub_hotel_monthly",),
    )


def metadata(flag=False):
    payload = {
        "has_records": True,
        "metas": {
            "default": {
                "publisher": "Planted publisher",
                "license": "CC BY",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "modified": MODIFIED,
                "records_count": 17,
                "data_processed": MODIFIED,
            }
        },
    }
    if flag != "absent":
        payload["data_visible"] = flag
    return json.dumps(payload).encode()


def pin(cache, row=None, *, changes=None, check=True):
    row = row or entry()
    side = sidecar_for(
        row,
        digest=sha256_hex(BODY),
        nbytes=len(BODY),
        fetch_url=row.url,
        fetch_host=row.fetch_host,
        retrieved_utc=RETRIEVED,
        publisher=row.publisher,
        source_modified="2024-02-01T00:00:00Z",
        row_count=1,
        terms_sha256="",
    )
    side.update(changes or {})
    snapshot = publish_snapshot(cache / row.key, "json", BODY, side)
    if check:
        publish_snapshot(
            cache / row.key, "json", BODY, dict(side, retrieved_utc=CHECKED)
        )
    if not check:
        for path in (cache / row.key / "checks").glob("*.json"):
            path.unlink()
    (cache / "snapshot_pins.json").write_text(json.dumps({row.key: snapshot.sha256}))
    return snapshot


def inventory(cache):
    """All immutable source files and the selection, excluding operational run logs."""
    return {
        p.relative_to(cache).as_posix(): p.read_bytes()
        for p in cache.rglob("*")
        if p.is_file() and p.name != "build-log.json"
    }


class Fake:
    def __init__(self, row=None, flag=False, body=b"[]", fault=None):
        self.row = row or entry()
        self.flag, self.body, self.fault = flag, body, fault
        self.seen = []

    def __call__(self, url):
        self.seen.append(url)
        if self.fault and self.fault[0] == url:
            raise TransportFault(self.fault[1], url, self.fault[2])
        body = metadata(self.flag) if url == _metadata_url(self.row.url) else self.body
        return Response(url, body, ())


def run(cache, fake, *, later=True):
    rows = (fake.row,)
    if later:
        rows += (
            replace(
                _entry(),
                key="syn_next",
                source_id="syn_next",
                kind="https_file",
                url="https://www.data.gov.qa/syn-next",
            ),
        )
    return run_build(
        rows, fake, cache, lambda: OBSERVED, lambda _: None, _fetch_only=True
    )


def failure(outcome, check, observed=None):
    assert outcome.failure is not None
    assert outcome.failure.check == check
    if observed is not None:
        assert outcome.failure.observed == observed
    assert not any(line.startswith("HELD ") for line in outcome.lines)
    assert not any(line.startswith("PASS syn_next ") for line in outcome.lines)


def test_t1_hidden_pinned_is_read_only_and_continues(tmp_path):
    held = pin(tmp_path)
    before = inventory(tmp_path)
    fake = Fake()
    outcome = run(tmp_path, fake)
    assert outcome.failure is None
    assert (
        f"HELD hotel_segment sha256={held.sha256} host=www.data.gov.qa reason=publisher_rows_hidden"
        in outcome.lines
    )
    assert not any(line.startswith("PASS hotel_segment ") for line in outcome.lines)
    assert any(line.startswith("PASS syn_next ") for line in outcome.lines)
    after = inventory(tmp_path)
    assert {k: v for k, v in after.items() if not k.startswith("syn_next/")} == before


def test_t2_hidden_unpinned_fails_fast(tmp_path):
    fake = Fake()
    failure(run(tmp_path, fake), "publisher_rows_hidden_unpinned")
    assert "https://www.data.gov.qa/syn-next" not in fake.seen


def test_t3_corrupt_snapshot_refused(tmp_path):
    held = pin(tmp_path)
    held.path.write_bytes(b"syn-corrupt")
    failure(
        run(tmp_path, Fake()),
        "publisher_rows_hidden_snapshot_refused",
        "snapshot_hash_mismatch",
    )


def test_t4_visible_empty_keeps_schema_failure(tmp_path):
    failure(run(tmp_path, Fake(flag=True)), "schema_missing", "missing")


@pytest.mark.parametrize("flag", ["absent", "false", 0, None, [], {}])
def test_t5_absent_or_nonboolean_keeps_schema_failure(tmp_path, flag):
    failure(run(tmp_path, Fake(flag=flag)), "schema_missing", "missing")


@pytest.mark.parametrize(
    "body,expected", [(BODY, None), (b'[{"segment":17}]', "schema_retyped")]
)
def test_t6_nonempty_export_runs_existing_checks(tmp_path, body, expected):
    outcome = run(tmp_path, Fake(body=body), later=False)
    if expected:
        failure(outcome, expected)
    else:
        assert outcome.failure is None
        assert any(line.startswith("PASS hotel_segment ") for line in outcome.lines)


def test_t7_other_key_keeps_schema_failure(tmp_path):
    failure(run(tmp_path, Fake(row=entry("syn_other"))), "schema_missing", "missing")


@pytest.mark.parametrize(
    "changes",
    [
        {"key": "syn_wrong"},
        {"source_id": "syn_wrong"},
        {"licence_basis": "owner_decision"},
        {"fetch_url": ""},
        {"switched_off": True},
        {"slug": "syn_wrong"},
        {"licence_id": "syn_wrong"},
        {"release_tables": []},
        {"publisher": ""},
    ],
)
def test_t8_receipt_entry_mismatch_refused(tmp_path, changes):
    pin(tmp_path, changes=changes)
    expected = (
        "incomplete receipt"
        if {"publisher", "fetch_url"}.intersection(changes)
        else "selected receipt mismatch"
    )
    failure(run(tmp_path, Fake()), "publisher_rows_hidden_snapshot_refused", expected)


def test_t9_only_row_catalogue_and_export(tmp_path):
    pin(tmp_path)
    fake = Fake()
    outcome = run(tmp_path, fake, later=False)
    assert outcome.failure is None
    assert fake.seen == [_metadata_url(fake.row.url), fake.row.url]
    assert all(
        host_of(url) == fake.row.fetch_host and approve(url).ok for url in fake.seen
    )


@pytest.mark.parametrize(
    "where,kind,status,check,seen",
    [
        ("export", "unreachable", None, "unreachable", "unreachable"),
        ("export", "http", 403, "http_status", "403"),
        ("catalogue", "http", 403, "http_status", "403"),
    ],
)
def test_t10_transport_failures_are_never_held(
    tmp_path, where, kind, status, check, seen
):
    pin(tmp_path)
    url = entry().url if where == "export" else _metadata_url(entry().url)
    fake = Fake(fault=(url, kind, status))
    failure(run(tmp_path, fake, later=False), check, seen)


@pytest.mark.parametrize("matching", [True, False])
def test_t12_three_dates_and_selected_check_identity(tmp_path, matching):
    held = pin(tmp_path, check=matching)
    publish_snapshot(
        tmp_path / "hotel_segment",
        "json",
        b"syn-other-body",
        {
            "source_id": "hotel_segment",
            "key": "hotel_segment",
            "retrieved_utc": "2024-04-01T00:00:00Z",
        },
    )
    outcome = run(tmp_path, Fake(), later=False)
    assert outcome.failure is None
    checked = CHECKED if matching else RETRIEVED
    assert (
        f"COVERAGE hotel_segment publisher_rows_hidden observed={OBSERVED} "
        f"retrieved={RETRIEVED} last_checked={checked} kept={held.sha256}"
    ) in outcome.lines


@pytest.mark.parametrize("body", [b"{}", b'{"results":[]}', b"null", b"invalid"])
def test_hidden_requires_literal_empty_list(tmp_path, body):
    failure(run(tmp_path, Fake(body=body)), "schema_missing", "missing")


@settings(deadline=None)
@given(st.one_of(st.integers(), st.text(), st.lists(st.booleans()), st.none()))
def test_nonboolean_visibility_never_activates_route(flag):
    fake = Fake(flag=flag)
    result = prepare(fake.row, fake, lambda _: None)
    assert result.failure is not None
    assert result.failure.check == "schema_missing"


def held_lines(digest, key="hotel_segment"):
    return [
        f"HELD {key} sha256={digest} host=www.data.gov.qa reason=publisher_rows_hidden",
        f"COVERAGE {key} publisher_rows_hidden observed={OBSERVED} retrieved={RETRIEVED} last_checked={CHECKED} kept={digest}",
    ]


def test_t11_finish_build_preserves_coverage_and_lineage(tmp_path):
    from eii_custodian.publicdata.series.figures import finish_build

    held = pin(tmp_path)
    lines = held_lines(held.sha256)
    assert finish_build((entry(),), tmp_path, lines) is None
    coverage = json.loads((tmp_path / "series/internal/coverage.json").read_text())
    assert coverage["hotel_segment.publisher_rows_hidden"] == {
        "observed": OBSERVED,
        "retrieved": RETRIEVED,
        "last_checked": CHECKED,
        "kept": held.sha256,
    }
    for path in (tmp_path / "series/display").glob("*.json"):
        assert OBSERVED not in path.read_text()


@pytest.mark.parametrize(
    "case", ["other", "both", "duplicate", "missing_coverage", "different_digest"]
)
def test_t11_held_selection_is_closed_and_unique(tmp_path, case):
    from eii_custodian.publicdata.series.figures import finish_build

    row = replace(entry(), key="syn_other") if case == "other" else entry()
    held = pin(tmp_path, row)
    lines = held_lines(held.sha256, row.key)
    if case == "both":
        lines += [f"PASS {row.key} sha256={held.sha256} host=www.data.gov.qa"]
    elif case == "duplicate":
        lines += lines[:1]
    elif case == "missing_coverage":
        lines = lines[:1]
    elif case == "different_digest":
        lines[1] = lines[1].replace(held.sha256, sha256_hex(b"syn-wrong"))
    failure = finish_build((row,), tmp_path, lines)
    assert failure is not None
    assert failure.check == "selected_receipt"
    assert lines[-1] == f"FAIL {row.key} selected receipt missing"


def test_t11_historical_evidence_is_never_fresh(tmp_path):
    from eii_custodian.publicdata.fetch.report import evidence_line
    from eii_custodian.publicdata.investment_contracts import (
        ExpectedInput,
        FetchAttempt,
        InvestmentFailure,
        ProjectEvidence,
    )
    from eii_custodian.publicdata.investment_evidence import (
        archive_fetch_attempts,
        audit_project_evidence,
    )

    held = pin(tmp_path)
    outcome = run(tmp_path, Fake(), later=False)
    assert (
        "EVIDENCE hotel_segment held_hidden reason=publisher_rows_hidden"
        in outcome.lines
    )
    assert (
        evidence_line(
            "hotel_segment",
            "held_hidden",
            "publisher_rows_hidden",
            registry_keys=frozenset({"hotel_segment"}),
        )
        in outcome.lines
    )
    assert not any(line.startswith("PASS hotel_segment ") for line in outcome.lines)
    assert sum(line.startswith("HELD hotel_segment ") for line in outcome.lines) == 1
    assert outcome.investment_attempts == ()
    expected = (ExpectedInput("hotel_segment", "hotel_segment", "project"),)
    attempts = (
        FetchAttempt(
            "hotel_segment",
            "hotel_segment",
            "held_hidden",
            held.sha256,
            "publisher_rows_hidden",
            closure_claimed=True,
        ),
    )
    audit = audit_project_evidence(expected, ProjectEvidence(()), attempts)
    assert isinstance(audit, InvestmentFailure)
    assert audit.check == "closure_without_evidence"
    archive = archive_fetch_attempts(
        tmp_path, expected, attempts, sidecars={}, retrieved_utc=OBSERVED
    )
    assert isinstance(archive, InvestmentFailure)
    assert archive.check == "closure_without_evidence"


def test_assembly_uses_pin_and_keeps_historical_coverage(tmp_path):
    from custodian.tests.test_production_adapters import context

    from eii_custodian.publicdata.series.figures import build_series

    held = pin(tmp_path)
    outcome = run(tmp_path, Fake(), later=False)
    assert outcome.failure is None
    publish_snapshot(
        tmp_path / "hotel_segment",
        "json",
        BODY + b" ",
        {
            **held.sidecar,
            "sha256": sha256_hex(BODY + b" "),
            "bytes": len(BODY) + 1,
            "retrieved_utc": OBSERVED,
        },
    )
    state = context(tmp_path, (entry(),))
    state.reviewed_selections()
    assert state.selected == {"hotel_segment": held.sha256}
    assert state.selection_reads["hotel_segment"] == (held.sha256, held.sha256)
    assert state.receipts["hotel_segment"]["retrieved_utc"] == RETRIEVED
    result = build_series(tmp_path, (entry(),), state.selected)
    assert (
        result["coverage"]["hotel_segment.publisher_rows_hidden"]["retrieved"]
        == RETRIEVED
    )


@pytest.mark.parametrize(
    "change", ["unpinned", "invalid_pins", "invalid_check", "receipt_removed"]
)
def test_hidden_snapshot_reader_refusals(tmp_path, change):
    held = pin(tmp_path)
    if change == "unpinned":
        (tmp_path / "snapshot_pins.json").write_text("{}")
        check, reason = "publisher_rows_hidden_unpinned", ""
    elif change == "invalid_pins":
        (tmp_path / "snapshot_pins.json").write_text('{"hotel_segment":"syn-invalid"}')
        check, reason = (
            "publisher_rows_hidden_snapshot_refused",
            "snapshot_selection_invalid",
        )
    elif change == "invalid_check":
        next((tmp_path / "hotel_segment/checks").glob("*.json")).write_bytes(b"{}")
        check, reason = (
            "publisher_rows_hidden_snapshot_refused",
            "snapshot_hash_mismatch",
        )
    else:
        held.receipt_path.unlink()
        check, reason = "publisher_rows_hidden_snapshot_refused", "snapshot_missing"
    failure(run(tmp_path, Fake()), check, reason)


@pytest.mark.parametrize(
    "field,value",
    [
        ("retrieved", OBSERVED),
        ("observed", "syn-invalid"),
        ("last_checked", "syn-invalid"),
        ("kept", "syn-invalid"),
    ],
)
def test_historical_coverage_refusals(tmp_path, field, value):
    from eii_custodian.publicdata.series.figures import finish_build

    held = pin(tmp_path)
    lines = held_lines(held.sha256)
    original = {
        "retrieved": RETRIEVED,
        "observed": OBSERVED,
        "last_checked": CHECKED,
        "kept": held.sha256,
    }[field]
    lines[1] = lines[1].replace(f"{field}={original}", f"{field}={value}")
    result = finish_build((entry(),), tmp_path, lines)
    assert result is not None
    if field == "retrieved":
        assert result.observed == "selected_input_refused"
    else:
        assert result.check == "selected_receipt"


@pytest.mark.parametrize(
    "label",
    ["publisher_rows_hiddenness", "xpublisher_rows_hidden", "publisher_rows_hiddenx"],
)
def test_hidden_label_near_misses_are_refused(tmp_path, label):
    from eii_custodian.publicdata.series.figures import finish_build

    held = pin(tmp_path)
    lines = [
        line.replace("publisher_rows_hidden", label) for line in held_lines(held.sha256)
    ]
    result = finish_build((entry(),), tmp_path, lines)
    assert result is not None
    assert result.check == "selected_receipt"


def test_nested_visibility_is_not_top_level_visibility(tmp_path):
    fake = Fake(flag="absent")
    original = json.loads(metadata("absent"))
    original["metas"]["default"]["data_visible"] = False

    def transport(url):
        fake.seen.append(url)
        return Response(
            url,
            json.dumps(original).encode()
            if url == _metadata_url(fake.row.url)
            else b"[]",
            (),
        )

    result = run_build(
        (fake.row,),
        transport,
        tmp_path,
        lambda: OBSERVED,
        lambda _: None,
        _fetch_only=True,
    )
    failure(result, "schema_missing", "missing")


def test_pass_with_historical_coverage_is_refused(tmp_path):
    from eii_custodian.publicdata.series.figures import finish_build

    held = pin(tmp_path)
    lines = held_lines(held.sha256)
    lines[0] = lines[0].replace("HELD ", "PASS ", 1)
    result = finish_build((entry(),), tmp_path, lines)
    assert result is not None
    assert result.check == "selected_receipt"
    assert lines[-1] == "FAIL hotel_segment selected receipt missing"


def test_snapshot_io_error_has_closed_reason(tmp_path, monkeypatch):
    from eii_custodian.publicdata.fetch import snapshots

    pin(tmp_path)

    def unavailable(*args, **kwargs):
        raise OSError("syn-upstream-diagnostic")

    monkeypatch.setattr(snapshots, "checked_times", unavailable)
    failure(
        run(tmp_path, Fake()),
        "publisher_rows_hidden_snapshot_refused",
        "snapshot_missing",
    )


def test_deferred_failure_then_successful_hidden_pair_continues(tmp_path):
    from eii_custodian.publicdata.fetch.transport import ATTEMPT_LIMIT

    held = pin(tmp_path)
    fake = Fake()
    faults = 0

    def transport(url):
        nonlocal faults
        if url == fake.row.url and faults < ATTEMPT_LIMIT:
            faults += 1
            raise TransportFault("unreachable", url)
        return fake(url)

    later = replace(
        _entry(),
        key="syn_next",
        source_id="syn_next",
        kind="https_file",
        url="https://www.data.gov.qa/syn-next",
    )
    outcome = run_build(
        (fake.row, later),
        transport,
        tmp_path,
        lambda: OBSERVED,
        lambda _: None,
        _fetch_only=True,
    )
    assert outcome.failure is None
    assert (
        f"HELD hotel_segment sha256={held.sha256} host=www.data.gov.qa reason=publisher_rows_hidden"
        in outcome.lines
    )
    assert "RETRY hotel_segment pass=2 result=ok" in outcome.lines
    assert any(line.startswith("PASS syn_next ") for line in outcome.lines)
    assert not any(line.startswith("PASS hotel_segment ") for line in outcome.lines)
