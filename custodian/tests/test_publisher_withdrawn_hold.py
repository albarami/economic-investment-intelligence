"""Decision 0164: invented transports, selections and boundary review pins only."""

from __future__ import annotations

import inspect
import json
from dataclasses import replace
from unittest.mock import patch
from urllib.error import HTTPError

import pytest
from custodian.tests.test_publisher_hidden_rows import (
    BODY,
    CHECKED,
    OBSERVED,
    RETRIEVED,
    entry,
    failure,
    held_lines,
    inventory,
    pin,
    run,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.busyness.parse import FORECAST_URL
from eii_custodian.publicdata.fetch import build
from eii_custodian.publicdata.fetch.page_requests import page_requests
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.report import (
    evidence_line,
    held_line,
    selected_result,
)
from eii_custodian.publicdata.fetch.resume import RunRecord
from eii_custodian.publicdata.fetch.transport import (
    ATTEMPT_LIMIT,
    KeyedRequest,
    Response,
    TransportFault,
    open_https,
)


class Withdrawn:
    def __init__(self, key="bnd_hdx", *, status=404, fault="http", body=BODY):
        self.row = replace(
            entry(key),
            kind="https_file",
            url="https://www.data.gov.qa/syn-withdrawn.json",
            row_count_min=1,
            row_count_max=1,
        )
        self.status, self.fault, self.body = status, fault, body
        self.seen = []

    def __call__(self, url):
        self.seen.append(url)
        if url == self.row.url and self.status != 200:
            raise TransportFault(self.fault, url, self.status, http_code=self.status)
        return Response(url, self.body, (), status=200)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    review = tmp_path / "review"
    review.mkdir()
    monkeypatch.setattr(build, "_review_dir", lambda: review)
    fake = Withdrawn()
    snapshot = pin(cache, fake.row)
    path = review / "national_boundary_outside.json"
    path.write_text(
        json.dumps(
            dict(version=1, bnd_hdx_sha256=snapshot.sha256, outside_part_sha256=[])
        )
    )
    return cache, path, fake, snapshot


def withdrawn_lines(digest, key="bnd_hdx"):
    return [
        line.replace("publisher_rows_hidden", "publisher_withdrawn")
        for line in held_lines(digest, key)
    ]


def test_h1_reviewed_withdrawal_is_read_only_and_continues(setup):
    cache, review, fake, held = setup
    before, review_before = inventory(cache), review.read_bytes()
    outcome = run(cache, fake)
    assert outcome.failure is None
    expected = withdrawn_lines(held.sha256)
    expected += ["EVIDENCE bnd_hdx held_withdrawn reason=publisher_withdrawn"]
    for line in expected:
        assert outcome.lines.count(line) == 1
    for prefix in ("HELD bnd_hdx ", "COVERAGE bnd_hdx ", "EVIDENCE bnd_hdx "):
        assert sum(line.startswith(prefix) for line in outcome.lines) == 1
    assert not any(line.startswith("PASS bnd_hdx ") for line in outcome.lines)
    assert any(line.startswith("PASS syn_next ") for line in outcome.lines)
    assert "https://www.data.gov.qa/syn-next" in fake.seen
    after = inventory(cache)
    assert {k: v for k, v in after.items() if not k.startswith("syn_next/")} == before
    assert review.read_bytes() == review_before
    assert (
        build.fetch_entry(fake.row, fake, cache, lambda: OBSERVED, lambda _: None)
        is None
    )
    assert inventory(cache) == after
    assert review.read_bytes() == review_before


def test_h2_no_selection_refuses_even_with_verified_snapshot(setup):
    cache, _review, fake, _held = setup
    (cache / "snapshot_pins.json").write_text("{}")
    failure(run(cache, fake), "publisher_withdrawn_unpinned")
    assert "https://www.data.gov.qa/syn-next" not in fake.seen
    direct = build.fetch_entry(fake.row, fake, cache, lambda: OBSERVED, lambda _: None)
    assert direct is not None
    assert direct.check == "publisher_withdrawn_unpinned"


@pytest.mark.parametrize(
    "status,fault,check,observed",
    [
        (403, "http", "http_status", "403"),
        (410, "http", "http_status", "410"),
        (500, "http", "http_status", "500"),
        (503, "http", "http_status", "503"),
        (None, "unreachable", "unreachable", "unreachable"),
        (None, "transport", "http_status", "http status"),
    ],
)
def test_h3_other_faults_keep_base_refusals(setup, status, fault, check, observed):
    cache, _review, fake, _held = setup
    fake.status, fake.fault = status, fault
    outcome = run(cache, fake)
    assert outcome.failure is not None
    assert outcome.failure.check == check
    assert outcome.failure.observed == observed
    assert not any(line.startswith("HELD ") for line in outcome.lines)
    # The existing unreachable retry pass visits later rows before failing.
    assert ("https://www.data.gov.qa/syn-next" in fake.seen) == (fault == "unreachable")


def test_h4_review_pin_mismatch_fails_fast(setup):
    cache, review, fake, _held = setup
    doc = json.loads(review.read_bytes())
    doc["bnd_hdx_sha256"] = sha256_hex(b"syn-different-reviewed-body")
    review.write_text(json.dumps(doc))
    failure(run(cache, fake), "publisher_withdrawn_pin_mismatch")
    assert "https://www.data.gov.qa/syn-next" not in fake.seen


@pytest.mark.parametrize("part", ["body", "receipt"])
def test_h5_corrupt_snapshot_refuses(setup, part):
    cache, _review, fake, held = setup
    path = held.path if part == "body" else held.receipt_path
    path.write_bytes(b"syn-corrupted")
    failure(
        run(cache, fake),
        "publisher_withdrawn_snapshot_refused",
        "snapshot_hash_mismatch",
    )
    assert "https://www.data.gov.qa/syn-next" not in fake.seen


@pytest.mark.parametrize(
    "case",
    [
        "absent",
        "malformed",
        "extra",
        "version",
        "nonhex",
        "boolean_version",
        "pin_type",
        "list_type",
        "list_item",
        "duplicate_part",
        "nonobject",
        "duplicate_key",
    ],
)
def test_h6_review_shape_refuses(setup, case):
    cache, review, fake, _held = setup
    doc = json.loads(review.read_bytes())
    if case == "absent":
        review.unlink()
    elif case == "malformed":
        review.write_bytes(b"{")
    elif case == "nonobject":
        review.write_text("[]")
    elif case == "duplicate_key":
        review.write_text(
            review.read_text().replace('"version": 1', '"version": 1, "version": 1')
        )
    else:
        if case == "extra":
            doc["syn_extra"] = "syn"
        elif case == "version":
            doc["version"] = 2
        elif case == "nonhex":
            doc["bnd_hdx_sha256"] = "g" * 64
        elif case == "boolean_version":
            doc["version"] = True
        elif case == "pin_type":
            doc["bnd_hdx_sha256"] = None
        elif case == "list_type":
            doc["outside_part_sha256"] = "syn"
        elif case == "list_item":
            doc["outside_part_sha256"] = [None]
        elif case == "duplicate_part":
            doc["outside_part_sha256"] = ["syn-part", "syn-part"]
        review.write_text(json.dumps(doc))
    failure(run(cache, fake), "publisher_withdrawn_review_refused")
    assert "https://www.data.gov.qa/syn-next" not in fake.seen


@pytest.mark.parametrize("key", ["hotel_segment", "syn_other"])
def test_h7_other_keys_keep_404_refusal(setup, key):
    cache, _review, _fake, _held = setup
    fake = Withdrawn(key)
    failure(run(cache, fake), "http_status", "404")
    assert "https://www.data.gov.qa/syn-next" not in fake.seen


def test_h8_selected_result_accepts_dated_withdrawal(setup):
    cache, _review, fake, held = setup
    outcome = run(cache, fake)
    assert selected_result(outcome.lines, "bnd_hdx") == (
        held.sha256,
        dict(
            observed=OBSERVED,
            retrieved=RETRIEVED,
            last_checked=CHECKED,
            kept=held.sha256,
        ),
    )


@pytest.mark.parametrize(
    "case",
    [
        "wrong_key",
        "wrong_reason",
        "no_coverage",
        "duplicate",
        "different_hash",
        "both",
        "fresh_coverage",
        "bad_date",
    ],
)
def test_h8_selected_result_refuses_invalid_hold(setup, case):
    _cache, _review, _fake, held = setup
    key = "hotel_segment" if case == "wrong_key" else "bnd_hdx"
    lines = withdrawn_lines(held.sha256, key)
    if case == "wrong_reason":
        lines = held_lines(held.sha256, key)
    elif case == "no_coverage":
        lines = lines[:1]
    elif case == "duplicate":
        lines += lines[1:]
    elif case == "different_hash":
        lines[1] = lines[1].replace(held.sha256, sha256_hex(b"syn-other"))
    elif case == "both":
        lines += [f"PASS {key} sha256={held.sha256} host=www.data.gov.qa"]
    elif case == "fresh_coverage":
        lines[0] = f"PASS {key} sha256={held.sha256} host=www.data.gov.qa"
    elif case == "bad_date":
        lines[1] = lines[1].replace(OBSERVED, "syn-not-a-date")
    expected = (
        "snapshot_date_missing" if case == "bad_date" else "selected receipt missing"
    )
    with pytest.raises(ValueError, match=f"^{expected}$"):
        selected_result(lines, key)


def test_h9_held_line_closed_reason_and_default_bytes():
    digest = sha256_hex(b"syn-report")
    assert (
        held_line("hotel_segment", digest, "www.data.gov.qa") == held_lines(digest)[0]
    )
    assert "reason" in inspect.signature(held_line).parameters
    assert (
        held_line("bnd_hdx", digest, "www.data.gov.qa", reason="publisher_withdrawn")
        == withdrawn_lines(digest)[0]
    )
    with pytest.raises(ValueError, match=r"^unsafe_report$"):
        held_line("bnd_hdx", digest, "www.data.gov.qa", reason="other")


@pytest.mark.parametrize(
    "state,reason", [("held_withdrawn", "other"), ("other", "publisher_withdrawn")]
)
def test_h9_evidence_closed_vocabulary(state, reason):
    with pytest.raises(ValueError, match=r"^unsafe_report$"):
        evidence_line("bnd_hdx", state, reason, registry_keys=frozenset({"bnd_hdx"}))


def test_h9_withdrawn_evidence_is_admitted():
    assert (
        evidence_line(
            "bnd_hdx",
            "held_withdrawn",
            "publisher_withdrawn",
            registry_keys=frozenset({"bnd_hdx"}),
        )
        == "EVIDENCE bnd_hdx held_withdrawn reason=publisher_withdrawn"
    )


@pytest.mark.parametrize(
    "body,check,observed",
    [
        (BODY, None, None),
        (b"[]", "row_count", "0"),
        (b"{}", "row_count", "unreadable"),
        (json.dumps([{}] * 404).encode(), "row_count", "404"),
    ],
)
def test_h10_success_runs_existing_checks(setup, body, check, observed):
    cache, _review, fake, _held = setup
    fake.status, fake.body = 200, body
    outcome = run(cache, fake)
    if check is not None:
        failure(outcome, check, observed)
        assert "https://www.data.gov.qa/syn-next" not in fake.seen
    else:
        assert outcome.failure is None
        assert (
            outcome.lines.count(
                f"PASS bnd_hdx sha256={sha256_hex(body)} host=www.data.gov.qa"
            )
            == 1
        )
        assert "https://www.data.gov.qa/syn-next" in fake.seen
    assert not any(line.startswith("HELD ") for line in outcome.lines)


def test_h10_resume_never_records_held_as_fetched(setup, monkeypatch):
    cache, _review, fake, _held = setup
    row = dict(entries={"bnd_hdx": dict(completed=False)})
    record = RunRecord(cache, row, resuming=True)
    fetched = []
    monkeypatch.setattr(
        record, "fetched", lambda entry, state: fetched.append(entry.key)
    )
    for _ in range(2):
        record.fetch_lines.clear()
        outcome = build.run_build(
            (fake.row,),
            fake,
            cache,
            lambda: OBSERVED,
            lambda _: None,
            _fetch_only=True,
            _run=record,
        )
        assert outcome.failure is None
        assert sum(line.startswith("HELD bnd_hdx ") for line in outcome.lines) == 1
        assert row["entries"]["bnd_hdx"] == dict(completed=False)
    assert fetched == []
    assert fake.seen == [fake.row.url] * (2 * ATTEMPT_LIMIT)


@given(
    st.text().filter(
        lambda reason: reason not in {"publisher_rows_hidden", "publisher_withdrawn"}
    )
)
def test_h9_unlisted_reason_property(reason):
    assert "reason" in inspect.signature(held_line).parameters
    with pytest.raises(ValueError, match=r"^unsafe_report$"):
        held_line(
            "bnd_hdx", sha256_hex(b"syn-property"), "www.data.gov.qa", reason=reason
        )


class RealWithdrawn(Withdrawn):
    """Route only the invented withdrawn file through the production transport."""

    def __call__(self, url):
        if url == self.row.url:
            self.seen.append(url)
            return open_https(url)
        return super().__call__(url)


def test_r1_real_transport_404_holds_reviewed_snapshot(setup):
    cache, review, _fake, held = setup
    fake = RealWithdrawn()
    before, review_before = inventory(cache), review.read_bytes()
    with patch("urllib.request.build_opener") as opener:
        opener.return_value.open.side_effect = HTTPError(
            fake.row.url, 404, "x", {}, None
        )
        outcome = run(cache, fake)
    assert opener.return_value.open.call_count == ATTEMPT_LIMIT
    assert outcome.failure is None
    assert [
        line
        for line in outcome.lines
        if line.startswith(("HELD bnd_hdx ", "COVERAGE bnd_hdx ", "EVIDENCE bnd_hdx "))
    ] == [
        *withdrawn_lines(held.sha256),
        "EVIDENCE bnd_hdx held_withdrawn reason=publisher_withdrawn",
    ]
    assert not any(line.startswith("PASS bnd_hdx ") for line in outcome.lines)
    assert any(line.startswith("PASS syn_next ") for line in outcome.lines)
    assert "https://www.data.gov.qa/syn-next" in fake.seen
    assert {
        key: value
        for key, value in inventory(cache).items()
        if not key.startswith("syn_next/")
    } == before
    assert review.read_bytes() == review_before


def test_r2_real_transport_fault_carries_http_code():
    url = "https://www.data.gov.qa/syn-withdrawn.json"
    with patch("urllib.request.build_opener") as opener:
        opener.return_value.open.side_effect = HTTPError(url, 404, "x", {}, None)
        with pytest.raises(TransportFault) as plain:
            open_https(url)
        assert plain.value.kind == "http"
        assert plain.value.status is None
        assert plain.value.http_code == 404
        with page_requests((url,), {}):
            with pytest.raises(TransportFault) as page:
                open_https(url)
        assert page.value.kind == "http"
        assert page.value.status == 404
        assert page.value.http_code == 404
        assert opener.return_value.open.call_count == 2


@pytest.mark.parametrize("status", [403, 500])
def test_r3_real_transport_other_status_keeps_base_refusal(setup, status):
    cache, _review, _fake, _held = setup
    fake = RealWithdrawn(status=status)
    with patch("urllib.request.build_opener") as opener:
        opener.return_value.open.side_effect = HTTPError(
            fake.row.url, status, "x", {}, None
        )
        outcome = run(cache, fake)
    assert opener.return_value.open.call_count == ATTEMPT_LIMIT
    assert [line for line in outcome.lines if line.startswith("FAIL ")] == [
        f"FAIL bnd_hdx {fake.row.url} http_status expected=http success observed=http status"
    ]
    failure(outcome, "http_status", "http status")
    assert "https://www.data.gov.qa/syn-next" not in fake.seen


def test_r4_real_transport_404_outside_keys_keeps_base_line(setup):
    cache, _review, _fake, _held = setup
    fake = RealWithdrawn(key="syn_other")
    with patch("urllib.request.build_opener") as opener:
        opener.return_value.open.side_effect = HTTPError(
            fake.row.url, 404, "x", {}, None
        )
        outcome = run(cache, fake)
    assert opener.return_value.open.call_count == ATTEMPT_LIMIT
    assert [line for line in outcome.lines if line.startswith("FAIL ")] == [
        f"FAIL syn_other {fake.row.url} http_status expected=http success observed=http status"
    ]
    failure(outcome, "http_status", "http status")
    assert "https://www.data.gov.qa/syn-next" not in fake.seen


def test_r5_keyed_request_unchanged():
    request = KeyedRequest(
        FORECAST_URL,
        "POST",
        {"venue_id": "SYN-invented-venue"},
        {"BESTTIME_API_KEY_PRIVATE": "SYN-invented-private"},
    )
    with patch("urllib.request.build_opener") as opener:
        opener.return_value.open.side_effect = HTTPError(
            str(request), 404, "x", {}, None
        )
        with pytest.raises(TransportFault) as caught:
            open_https(request)
        opener.return_value.open.assert_called_once()
    assert caught.value.kind == "http"
    assert caught.value.status is None
    assert getattr(caught.value, "http_code", None) is None
