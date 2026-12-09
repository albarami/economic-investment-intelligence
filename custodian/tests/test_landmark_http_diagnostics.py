"""Offline HTTP diagnostics and the required-height boundary; invented inputs only."""

import json
import shutil
from dataclasses import replace
from io import BytesIO
from urllib.error import HTTPError

import pytest
import yaml
from custodian.tests import test_publicdata_heights as heights_tests
from custodian.tests import test_s2_t29_pages as pages
from custodian.tests.fixtures.heights import invented
from custodian.tests.test_citation_page_not_served import _assembly, _invented

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.fetch import page_records, registry, transport
from eii_custodian.publicdata.fetch.build import run_build
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.publicdata.heights import landmarks
from eii_custodian.publicdata.heights.model import HeightError

STAMP = "2026-11-24T04:00:00Z"


def _entry(monkeypatch, *, landmark=True, version=2):
    entry = registry._entry(_invented(monkeypatch))
    declaration = page_records.load_declaration(entry.key)
    if not landmark:
        entry = replace(entry, source_id="syn_citation", key="syn_citation/page-syn")
    if version == 1:
        entry = replace(
            entry, columns=(("syn_name", "string"), ("syn_count", "integer"))
        )
        declaration = dict(
            pages.review(entry), url=entry.url, reviewed_urls=[entry.url]
        )
    monkeypatch.setattr(page_records, "load_declaration", lambda *_args: declaration)
    return entry


def _opener(monkeypatch, status, *, body=heights_tests._PAGE_BODY):
    """Patch only the urllib boundary; open_https and its classifiers stay real."""
    seen = []

    class Opener:
        def open(self, request, timeout):
            url = request.full_url
            assert url.startswith("https://syn.example.invalid/")
            assert timeout == transport.HTTP_TIMEOUT_S
            seen.append(url)
            if status >= 400:
                raise HTTPError(url, status, "SYN upstream text", {}, None)
            response = BytesIO(body)
            response.status = status
            response.headers = {}
            response.geturl = lambda: url
            return response

    monkeypatch.setattr(
        transport.urllib.request, "build_opener", lambda *_args: Opener()
    )
    return seen


def _fetch(cache, entry, *, stamp=STAMP):
    after = replace(entry, key="syn_after", source_id="syn_after", kind="citation_only")
    return run_build(
        (entry, after),
        transport.open_https,
        cache,
        lambda: stamp,
        lambda _seconds: None,
        _fetch_only=True,
    )


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("landmark", [True, False], ids=["landmark", "other-page"])
@pytest.mark.parametrize("status", [403, 404, 418, 429, 500, 502, 503, 504])
def test_http_fail_line_keeps_status(tmp_path, monkeypatch, version, landmark, status):
    """Behaviour: the base drops the status for both declaration versions."""
    entry = _entry(monkeypatch, landmark=landmark, version=version)
    _opener(monkeypatch, status)
    outcome = _fetch(tmp_path / "cache", entry)
    assert outcome.lines == (
        f"FAIL {entry.key} http_status expected=http success observed={status}",
    )
    assert outcome.failure.expected == "http success"
    assert outcome.failure.observed == str(status)


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("landmark", [True, False], ids=["landmark", "other-page"])
@pytest.mark.parametrize("status", [404, 500, 502, 503, 504])
def test_terminal_capture_and_assembly_unchanged(
    tmp_path, monkeypatch, version, landmark, status
):
    """Coverage-only: diagnostics never grants continuation or a new capture."""
    entry = _entry(monkeypatch, landmark=landmark, version=version)
    seen = _opener(monkeypatch, status)
    cache = tmp_path / "cache"
    outcome = _fetch(cache, entry)
    assert seen and set(seen) == {entry.url}
    assert outcome.failure.check == "http_status"
    assert len(outcome.lines) == 1
    assert outcome.lines[0].startswith(f"FAIL {entry.key} http_status")
    assert entry.key not in outcome.manifests
    assert "syn_after" not in outcome.manifests
    failures = cache / entry.key / "failures"
    if status == 503 and version == 2:
        indexes = list((failures / "index").glob("*.json"))
        assert len(indexes) == 1
        snapshot = read_snapshot(failures, indexes[0].stem)
        assert json.loads(snapshot.body) == {
            "source_id": entry.source_id,
            "attempted_utc": STAMP,
            "reason": "http_status",
            "coverage": "NO_DATA",
        }
    else:
        assert not failures.exists()
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        _assembly(tmp_path, outcome).fetch_archive()


def test_non_success_response_keeps_status(tmp_path, monkeypatch):
    """Behaviour: even a non-200 response returned normally keeps its status."""
    entry = _entry(monkeypatch)
    _opener(monkeypatch, 201)
    outcome = _fetch(tmp_path / "cache", entry)
    assert outcome.lines == (
        f"FAIL {entry.key} http_status expected=http success observed=201",
    )


def test_non_http_failure_has_no_status(tmp_path, monkeypatch):
    """Coverage-only: an obstacle must not inherit the successful HTTP status."""
    entry = _entry(monkeypatch)
    _opener(monkeypatch, 200, body=b"<p>robot check</p>")
    outcome = _fetch(tmp_path / "cache", entry)
    assert outcome.lines == (f"FAIL {entry.key} unavailable",)


def _citation(monkeypatch, tmp_path, entry, digest):
    """Reuse the verified hand-list fixture, changing only its cited page."""
    _cache, _entry_row, _digest, rows, _verify = heights_tests._cited_page(
        tmp_path, monkeypatch
    )
    row = replace(
        rows[0],
        building_id="SYN-B-0004",
        citation=replace(
            rows[0].citation,
            page_url=entry.url,
            publisher=entry.publisher,
            licence_basis=entry.licence_basis,
            retrieved_on="2026-11-14",
            page_sha256=digest,
        ),
    )
    monkeypatch.setattr(landmarks, "_registry_by_url", lambda: {entry.url: entry})
    return (row,)


@pytest.mark.parametrize("warm", [True, False], ids=["warm", "cold"])
def test_unavailable_height_diagnostics(tmp_path, monkeypatch, warm):
    """Diagnostics: proposed continuation still credits an old pinned page.

    Only the hypothetical fetch outcome is supplied at the assembly seam;
    no assembly or height check is patched. This is the value-loss decision
    required by the brief, not permission to continue a production fetch.
    """
    root = tmp_path / "height"
    out_dir, _lines = heights_tests._card_setup(root)
    cache = root / "data/public_cache"
    entry = _entry(monkeypatch)
    _opener(monkeypatch, 200)
    good = _fetch(cache, entry, stamp="2026-11-14T00:00:00Z")
    assert good.failure is None
    envelope = read_snapshot(cache / entry.key, good.manifests[entry.key])
    digest = json.loads(envelope.body)["inputs"][0]["sha256"]
    rows = _citation(monkeypatch, tmp_path / "citation", entry, digest)
    landmarks.verify_landmark_receipts(cache, rows)
    before = {
        p.relative_to(cache): p.read_bytes()
        for p in (cache / entry.key).rglob("*")
        if p.is_file()
    }
    _opener(monkeypatch, 504)
    failed = _fetch(cache, entry)
    assert failed.failure.check == "http_status"
    assert entry.key not in failed.manifests
    page_records.record_failure(cache, entry, STAMP, "http_status")
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        _assembly(tmp_path / "terminal", failed).fetch_archive()
    unavailable = replace(
        failed, failure=None, lines=(f"UNAVAILABLE {entry.key} http_status=504",)
    )
    _assembly(tmp_path, unavailable).fetch_archive()
    assert all((cache / path).read_bytes() == body for path, body in before.items())
    assert entry.key not in unavailable.manifests
    landmarks.verify_landmark_receipts(cache, rows)  # The old receipt still passes.
    review = cache / "review/landmark_heights.yaml"
    review.parent.mkdir(exist_ok=True)
    review.write_text(
        yaml.safe_dump({"version": 1, "entries": [landmarks.landmark_record(rows[0])]})
    )

    def build_heights():
        heights_tests.fixture_heights(
            cache,
            (
                invented.entry("bldg_3dglobfp", extension="zip"),
                invented.entry("bldg_wsf3d", extension="tif"),
            ),
            root / "data/assets/buildings/buildings.geojson",
            out_dir,
            [],
            root / "rules.yaml",
        )

    if not warm:
        shutil.rmtree(cache / entry.key / "inputs")
        with pytest.raises(HeightError) as error:
            build_heights()
        assert (error.value.name, error.value.detail) == (
            "landmark_heights_citation",
            "page_snapshot",
        )
        assert not (out_dir / "heights.json").exists()
        assert not (out_dir / "manifest.heights.json").exists()
        return
    build_heights()
    result = next(
        row
        for row in heights_tests._rows(out_dir)
        if row["building_id"] == rows[0].building_id
    )
    assert result["height_source"] == "recorded"
    assert result["height_m"] == str(rows[0].height_m)


def test_failure_record_alone_refuses_citation(tmp_path, monkeypatch):
    """Coverage-only: an absence record cannot replace a missing raw page."""
    entry = _entry(monkeypatch)
    rows = _citation(monkeypatch, tmp_path / "citation", entry, "a" * 64)
    cache = tmp_path / "cache"
    page_records.record_failure(cache, entry, STAMP, "http_status")
    with pytest.raises(HeightError) as error:
        landmarks.verify_landmark_receipts(cache, rows)
    assert (error.value.name, error.value.detail) == (
        "landmark_heights_citation",
        "page_snapshot",
    )


def test_other_kind_http_failure_stays_terminal(tmp_path, monkeypatch):
    """Coverage-only: a file never enters a page failure-record route."""
    entry = replace(_entry(monkeypatch), kind="https_file", extension="html")
    _opener(monkeypatch, 504)
    cache = tmp_path / "cache"
    outcome = _fetch(cache, entry)
    assert outcome.failure.check == "http_status"
    assert outcome.lines[-1].startswith(f"FAIL {entry.key} ")
    assert "syn_after" not in outcome.manifests
    assert not (cache / entry.key / "failures").exists()
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        _assembly(tmp_path, outcome).fetch_archive()


def test_legacy_scoped_capture_failure_keeps_status(tmp_path, monkeypatch):
    """Behaviour: the legacy eligible-capture absence also carries the status."""
    from eii_custodian.publicdata.fetch.page_requests import page_requests

    entry = _entry(monkeypatch, version=1)
    _opener(monkeypatch, 503)
    cache = tmp_path / "cache"
    with page_requests((entry.url,), {}):
        outcome = _fetch(cache, entry)
    assert outcome.lines == (
        f"FAIL {entry.key} http_status expected=http success observed=503",
    )
    assert len(list((cache / entry.key / "failures/index").glob("*.json"))) == 1
