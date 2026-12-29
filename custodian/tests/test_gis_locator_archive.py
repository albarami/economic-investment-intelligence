"""Locator archive scope and sign-in refusals, using invented bytes only."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from urllib.parse import urlsplit

from eii_custodian.publicdata.fetch.allowlist import approve, host_of
from eii_custodian.publicdata.fetch.build import run_build
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.report import terms_host_line
from eii_custodian.publicdata.fetch.transport import Response

STAMP = "2026-12-01T00:00:00Z"
BODY = b'{"SYN": "locator", "capabilities": "Geocode"}'


def _env(code, message):
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def _key(key):
    return next(row for row in load_registry() if row.key == key)


def _control():
    return next(
        r
        for r in load_registry()
        if r.kind == "https_file"
        and r.extension == "json"
        and not r.skip_reason
        and r.row_count_min is None
        and r.row_count_max is None
        and not r.columns
        and r.key != "gis_locator"
        and "/rest/services/" not in r.url
    )


def _run(tmp_path, body=BODY, *, row=None, hops=()):
    row = row or _key("gis_locator")
    requests = []

    def transport(url):
        requests.append(url)
        return Response(hops[-1] if hops else url, body, tuple(hops), status=200)

    outcome = run_build(
        (row,), transport, tmp_path, lambda: STAMP, lambda _: None, _fetch_only=True
    )
    stored = [p for p in tmp_path.rglob("*.json") if p.read_bytes() == body]
    return row, requests, outcome, stored


def test_row_is_ordinary_json_file():
    row = _key("gis_locator")
    assert row.kind == "https_file" and row.extension == "json"
    assert "/rest/services/" in urlsplit(row.url).path
    assert approve(row.url).ok and approve(row.terms_url).reason == "host_refused"


def test_store_one_request_and_exact_terms_reason(tmp_path):
    row, requests, outcome, stored = _run(tmp_path)
    assert outcome.failure is None
    assert requests == [row.url]
    digest = hashlib.sha256(BODY).hexdigest()
    assert tmp_path / row.key / STAMP[:10] / f"{digest}.json" in stored
    assert (
        terms_host_line(row.key, host_of(row.terms_url), row.terms_url) in outcome.lines
    )
    reasons = [a.get("terms_unread_reason") for a in outcome.terms_attempts]
    assert reasons == ["host_not_allow_listed"]


def _refused(tmp_path, body):
    row, requests, outcome, stored = _run(tmp_path, body)
    assert outcome.failure is not None and outcome.failure.check == "unavailable"
    assert stored == []
    assert not any(path.is_file() for path in (tmp_path / row.key).rglob("*"))
    assert requests == [row.url]


def test_envelope_499(tmp_path):
    _refused(tmp_path, _env(499, "Token Required"))


def test_envelope_498(tmp_path):
    _refused(tmp_path, _env(498, "Invalid token."))


def test_envelope_sign_in_space(tmp_path):
    _refused(tmp_path, _env(403, "Please sign in"))


def test_envelope_signin(tmp_path):
    _refused(tmp_path, _env(400, "SignIn needed"))


def test_envelope_hyphenated_sign_in(tmp_path):
    _refused(tmp_path, _env(400, "Please sign-in"))


def test_whole_token_near_miss_not_refused(tmp_path):
    body = _env(400, "Too many sign-ins today")
    _, requests, outcome, stored = _run(tmp_path, body)
    assert outcome.failure is None and len(stored) >= 1 and len(requests) == 1


def test_scope_control_non_rest_services_row_unchanged(tmp_path):
    body = _env(400, "Please sign-in")
    _, _, outcome, stored = _run(tmp_path, body, row=_control())
    assert outcome.failure is None and len(stored) >= 1


def test_scope_control_redirect_to_rest_services_unchanged(tmp_path):
    body = _env(400, "Please sign-in")
    row = _control()
    declared = urlsplit(row.url)
    redirect = declared._replace(path="/rest/services/SYN/control").geturl()
    assert "/rest/services/" not in declared.path
    assert urlsplit(redirect).netloc == declared.netloc
    assert urlsplit(redirect).scheme == declared.scheme
    assert host_of(redirect) == host_of(row.url)
    assert approve(row.url).ok and approve(row.terms_url).ok
    assert approve(redirect).ok
    assert row.terms_url == row.url
    _, requests, outcome, stored = _run(tmp_path, body, row=row, hops=(redirect,))
    assert outcome.failure is None
    digest = hashlib.sha256(body).hexdigest()
    archive = tmp_path / row.key / STAMP[:10] / f"{digest}.json"
    assert archive in stored
    assert archive.read_bytes() == body
    assert requests == [row.url, row.terms_url]
    assert redirect not in requests


def test_redirect_to_terms_url_refused(tmp_path):
    row = _key("gis_locator")
    _, requests, outcome, stored = _run(tmp_path, hops=(row.terms_url,))
    assert outcome.failure is not None and outcome.failure.check == "blocked_host"
    assert requests == [row.url]
    assert stored == []
    assert not any(path.is_file() for path in (tmp_path / row.key).rglob("*"))


def test_paged_row_hyphenated_envelope_keeps_short_total(tmp_path):
    body = _env(400, "Please sign-in")
    _, requests, outcome, stored = _run(tmp_path, body, row=_key("gis_address"))
    assert outcome.failure is not None and outcome.failure.check == "short_total"
    assert len(requests) == 2 and stored == []


def test_paged_rows_sharing_terms_url_keep_kind():
    row = _key("gis_locator")
    same = [
        r for r in load_registry() if r.terms_url == row.terms_url and r.key != row.key
    ]
    # Fourteen with the row of the health service areas (gis_phcc_areas).
    assert len(same) == 14 and {r.kind for r in same} == {"paged_layer"}


def test_leading_boundary_near_miss_not_refused(tmp_path):
    body = _env(400, "Please resign-in")
    row, requests, outcome, stored = _run(tmp_path, body)
    assert outcome.failure is None and stored
    assert requests == [row.url]


def test_extension_control_not_refused(tmp_path):
    row = replace(_key("gis_locator"), extension="bin")
    _, requests, outcome, _ = _run(tmp_path, _env(400, "Please sign-in"), row=row)
    assert outcome.failure is None
    assert requests == [row.url]
