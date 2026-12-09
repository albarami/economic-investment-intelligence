"""Decision 0168: offline transport, run-local absence and no stale credit."""

import json
from dataclasses import replace

import pytest
from custodian.tests import test_landmark_http_diagnostics as diagnostics
from custodian.tests import test_publicdata_heights as heights_tests
from custodian.tests.building_fixture import bind_height_table
from custodian.tests.fixtures.heights import invented
from custodian.tests.test_citation_page_not_served import _assembly
from custodian.tests.test_production_adapters import context

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_reports import gather_audit
from eii_custodian.publicdata.fetch import checks, page_records, transport
from eii_custodian.publicdata.fetch.build import run_build
from eii_custodian.publicdata.fetch.snapshots import read_snapshot, reviewed_selections
from eii_custodian.publicdata.heights import landmarks
from eii_custodian.publicdata.heights.model import HeightError

SOURCE = "landmark_nabk_mast_climber_rental_qatar"
CAVEAT = "citation_page_not_served"


def entry_pair(monkeypatch, *, source=SOURCE, kind="public_page"):
    first = replace(
        diagnostics._entry(monkeypatch),
        source_id=source,
        key=source + "/page-syn",
        kind=kind,
        caveat_keys=(CAVEAT,),
    )
    second = replace(
        first,
        source_id="syn_after",
        key="syn_after/page-syn",
        url="https://syn.example.invalid/two",
    )
    declaration = page_records.load_declaration(first.key)
    monkeypatch.setattr(
        page_records,
        "load_declaration",
        lambda key: dict(
            declaration,
            url=first.url if key == first.key else second.url,
            reviewed_urls=[first.url if key == first.key else second.url],
        ),
    )
    return first, second


def opener(monkeypatch, entry, status):
    """Reuse the urllib fixtures, with a successful second invented page."""
    failed_seen = diagnostics._opener(monkeypatch, status)
    failed = transport.urllib.request.build_opener()
    good_seen = diagnostics._opener(monkeypatch, 200)
    good = transport.urllib.request.build_opener()

    class Opener:
        def open(self, request, timeout):
            selected = failed if request.full_url == entry.url else good
            return selected.open(request, timeout)

    monkeypatch.setattr(transport.urllib.request, "build_opener", lambda *_: Opener())
    return failed_seen, good_seen


def fetch(cache, entries, *, stamp=diagnostics.STAMP):
    return run_build(
        entries,
        transport.open_https,
        cache,
        lambda: stamp,
        lambda _: None,
        _fetch_only=True,
    )


@pytest.mark.parametrize("status", [504, 500, 502])
def test_deferred_page_continues(tmp_path, monkeypatch, status):
    """Behaviour A1/A2/P1/P2/P3/P9: real transport, exact log, next fetch."""
    first, second = entry_pair(monkeypatch)
    failed_seen, good_seen = opener(monkeypatch, first, status)
    cache = tmp_path / "cache"
    outcome = fetch(cache, (first, second))
    assert outcome.lines[0] == (
        f"UNAVAILABLE {first.key} http_status observed={status} "
        "coverage=NO_DATA refetch=after_go_live"
    )
    assert outcome.failure is None
    assert outcome.unavailable == (first.key,)
    assert len(failed_seen) == transport.ATTEMPT_LIMIT
    assert good_seen == [second.url]
    assert first.key not in outcome.manifests
    assert second.key in outcome.manifests
    assert not (cache / first.key).exists()
    assert json.loads((cache / "build-log.json").read_text())["lines"] == list(
        outcome.lines
    )
    _assembly(tmp_path, outcome).fetch_archive()


@pytest.mark.parametrize(
    "source,kind,status",
    [("landmark_syn_other", "public_page", 504)]
    + [(SOURCE, "public_page", s) for s in (503, 404, 501)]
    + [(SOURCE, "https_file", 504), (SOURCE, "awards_intake", 504)],
)
def test_terminal_boundary(tmp_path, monkeypatch, source, kind, status):
    """Coverage-only A3/A4/A5/P0/P4/P5: no scope expansion."""
    first, second = entry_pair(monkeypatch, source=source, kind=kind)
    # The awards parser requires its own declaration; this input exercises
    # the shared PageError boundary without changing the transport function.
    if kind == "awards_intake":
        from eii_custodian.publicdata.fetch import awards

        monkeypatch.setattr(awards, "fetch_awards", page_records.fetch_page)
    failed_seen, good_seen = opener(monkeypatch, first, status)
    cache = tmp_path / "cache"
    outcome = fetch(cache, (first, second))
    assert outcome.failure is not None
    assert outcome.failure.check == "http_status"
    expected_line = (
        f"FAIL {first.key} {first.url} http_status expected=http success observed=http status"
        if kind == "https_file"
        else f"FAIL {first.key} http_status expected=http success observed={status}"
    )
    assert outcome.lines[-1] == expected_line
    assert len(failed_seen) == transport.ATTEMPT_LIMIT
    assert good_seen == []
    assert second.key not in outcome.manifests
    failures = cache / first.key / "failures"
    if status == 503:
        indexes = list((failures / "index").glob("*.json"))
        assert len(indexes) == 1
        assert json.loads(read_snapshot(failures, indexes[0].stem).body) == {
            "source_id": first.source_id,
            "attempted_utc": diagnostics.STAMP,
            "reason": "http_status",
            "coverage": "NO_DATA",
        }
    else:
        assert not failures.exists()
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        _assembly(tmp_path, outcome).fetch_archive()


def selected_build(tmp_path, monkeypatch, *, warm):
    from eii_custodian.publicdata.fetch import forecast_series

    # This invented two-page inventory has no forecast source; keep its
    # unrelated tracked forecast declarations outside the audit fixture.
    monkeypatch.setattr(forecast_series, "load_forecast_series", lambda *_: ())
    first, second = entry_pair(monkeypatch)
    cache = tmp_path / "cache"
    pins = {}
    if warm:
        opener(monkeypatch, first, 200)
        good = fetch(cache, (first, second), stamp="2026-11-14T00:00:00Z")
        pins.update(good.manifests)
    opener(monkeypatch, first, 504)
    outcome = fetch(cache, (first, second))
    pins.update(outcome.manifests)
    (cache / "snapshot_pins.json").write_text(json.dumps(pins))
    build = _assembly(tmp_path, outcome)
    build.cache, build.entries = cache, (first, second)
    return first, second, build, outcome


@pytest.mark.parametrize("warm", [True, False], ids=["warm", "cold"])
def test_coverage_through_assembly(tmp_path, monkeypatch, warm):
    """Behaviour A5/P10: current absence survives the production audit seam."""
    first, second, build, outcome = selected_build(tmp_path, monkeypatch, warm=warm)
    build.fetch_archive()
    build.reviewed_selections()
    audit = gather_audit(build)
    assert {
        "id": first.key,
        "state": "NO_DATA",
        "reason": "http_status",
        "caveat": CAVEAT,
    } in audit["completeness"]
    assert first.key not in {row["key"] for row in audit["t29"]}
    assert second.key in {row["key"] for row in audit["t29"]}
    assert first.key not in build.receipts
    assert first.key not in outcome.manifests


def tree_bytes(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_warm_cache_is_unchanged_and_not_selected(tmp_path, monkeypatch):
    """Behaviour A6/P6: old page, receipt, retrieval date and pin keep bytes."""
    first, second = entry_pair(monkeypatch)
    cache = tmp_path / "cache"
    opener(monkeypatch, first, 200)
    good = fetch(cache, (first, second), stamp="2026-11-14T00:00:00Z")
    pin = cache / "snapshot_pins.json"
    pin.write_text(json.dumps(good.manifests))
    before, pinned = tree_bytes(cache / first.key), pin.read_bytes()
    opener(monkeypatch, first, 504)
    failed = fetch(cache, (first, second))
    build = _assembly(tmp_path, failed)
    build.cache, build.entries = cache, (first, second)
    build.fetch_archive()
    build.reviewed_selections()
    assert first.key not in build.selected
    assert first.key not in build.selection_reads
    assert first.key not in build.receipts
    assert first.key not in failed.manifests
    assert tree_bytes(cache / first.key) == before
    assert pin.read_bytes() == pinned
    from eii_custodian.publicdata.fetch import forecast_series

    monkeypatch.setattr(forecast_series, "load_forecast_series", lambda *_: ())
    assert first.key not in {row["key"] for row in gather_audit(build)["t29"]}


@pytest.mark.parametrize("warm", [True, False], ids=["warm", "cold"])
def test_unavailable_height_refuses_before_snapshot(tmp_path, monkeypatch, warm):
    """Behaviour A7/P7: the height adapter uses this run, before snapshot read."""
    root = tmp_path / "height"
    output, _ = heights_tests._card_setup(root)
    cache = root / "data/public_cache"
    first, second = entry_pair(monkeypatch)
    opener(monkeypatch, first, 200)
    good = fetch(cache, (first, second), stamp="2026-11-14T00:00:00Z")
    envelope = read_snapshot(cache / first.key, good.manifests[first.key])
    digest = json.loads(envelope.body)["inputs"][0]["sha256"]
    rows = diagnostics._citation(monkeypatch, tmp_path / "citation", first, digest)
    landmarks.verify_landmark_receipts(cache, rows)
    import yaml

    review = cache / "review/landmark_heights.yaml"
    review.parent.mkdir(exist_ok=True)
    review.write_text(
        yaml.safe_dump({"version": 1, "entries": [landmarks.landmark_record(rows[0])]})
    )
    if not warm:
        import shutil

        shutil.rmtree(cache / first.key / "inputs")
    opener(monkeypatch, first, 504)
    failed = fetch(cache, (first, second))
    building = root / "data/assets/buildings/buildings.geojson"
    entries = bind_height_table(
        cache,
        (
            invented.entry("bldg_3dglobfp", extension="zip"),
            invented.entry("bldg_wsf3d", extension="tif"),
        ),
        building,
    )
    build = context(cache, entries)
    build.fetched = failed
    build.selected = reviewed_selections(cache)
    from eii_custodian.publicdata.heights import step

    monkeypatch.setattr(step, "RULES_PATH", root / "rules.yaml")
    with pytest.raises(HeightError) as error:
        build.heights()
    assert (error.value.name, error.value.detail) == (
        "landmark_heights_citation",
        "page_unavailable",
    )
    assert not (output / "heights.json").exists()
    assert not (output / "manifest.heights.json").exists()


def test_failure_record_is_not_a_receipt(tmp_path, monkeypatch):
    """Coverage-only A7/P8: a key outside the list reaches page_snapshot."""
    first, _ = entry_pair(monkeypatch, source="landmark_syn_failure")
    rows = diagnostics._citation(monkeypatch, tmp_path / "citation", first, "a" * 64)
    cache = tmp_path / "cache"
    page_records.record_failure(cache, first, diagnostics.STAMP, "http_status")
    with pytest.raises(HeightError) as error:
        landmarks.verify_landmark_receipts(cache, rows)
    assert (error.value.name, error.value.detail) == (
        "landmark_heights_citation",
        "page_snapshot",
    )


def test_closed_deferral_list():
    """Behaviour A8/P11: extending this literal requires another decision."""
    assert getattr(checks, "CITATION_HTTP_DEFERRALS", {}) == {
        SOURCE: frozenset({500, 502, 504}),
    }


@pytest.mark.parametrize("status", sorted(set(range(400, 600)) - {500, 502, 503, 504}))
def test_every_other_http_failure_stays_terminal(tmp_path, monkeypatch, status):
    """Coverage-only: every other 4xx/5xx retains its existing route."""
    first, second = entry_pair(monkeypatch)
    opener(monkeypatch, first, status)
    outcome = fetch(tmp_path / "cache", (first, second))
    assert outcome.failure is not None
    assert outcome.failure.check == "http_status"
    assert outcome.lines == (
        f"FAIL {first.key} http_status expected=http success observed={status}",
    )
    assert second.key not in outcome.manifests


@pytest.mark.parametrize("status", [500, 502, 504])
def test_terms_request_never_enters_deferral(tmp_path, monkeypatch, status):
    """Coverage-only: a failed optional terms request keeps its unread record."""
    first, _ = entry_pair(monkeypatch)
    first = replace(first, terms_url="https://syn.example.invalid/terms")
    declaration = page_records.load_declaration(first.key)
    monkeypatch.setattr(
        page_records,
        "load_declaration",
        lambda _: dict(
            declaration,
            reviewed_urls=[first.url, first.terms_url],
        ),
    )
    failed_seen, good_seen = opener(
        monkeypatch, replace(first, url=first.terms_url), status
    )
    cache = tmp_path / "cache"
    outcome = fetch(cache, (first,))
    assert outcome.failure is None
    assert getattr(outcome, "unavailable", ()) == ()
    assert len(failed_seen) == transport.ATTEMPT_LIMIT
    assert good_seen == [first.url]
    assert outcome.lines[0].startswith(f"PASS {first.key} ")
    snapshot = read_snapshot(cache / first.key, outcome.manifests[first.key])
    assert snapshot.sidecar["terms_unread"] == "http_status"


def test_next_run_refetches_and_does_not_inherit_absence(tmp_path, monkeypatch):
    """Behaviour: availability belongs to a run, not the retained cache."""
    first, second = entry_pair(monkeypatch)
    cache = tmp_path / "cache"
    opener(monkeypatch, first, 504)
    unavailable = fetch(cache, (first, second))
    assert unavailable.failure is None
    assert unavailable.unavailable == (first.key,)
    opener(monkeypatch, first, 200)
    good = fetch(cache, (first, second))
    assert good.failure is None
    assert good.unavailable == ()
    assert first.key in good.manifests
    (cache / "snapshot_pins.json").write_text(json.dumps(good.manifests))
    build = _assembly(tmp_path, good)
    build.cache, build.entries = cache, (first, second)
    build.fetch_archive()
    build.reviewed_selections()
    assert first.key in build.selected
    assert first.key in build.receipts


def test_run_record_blocks_old_pin_even_with_fetch_refusal_waived(
    tmp_path, monkeypatch
):
    """Behaviour: reproduce the base's stale selection at its assembly seam."""
    first, second = entry_pair(monkeypatch)
    cache = tmp_path / "cache"
    opener(monkeypatch, first, 200)
    good = fetch(cache, (first, second), stamp="2026-11-14T00:00:00Z")
    (cache / "snapshot_pins.json").write_text(json.dumps(good.manifests))
    opener(monkeypatch, first, 504)
    failed = fetch(cache, (first, second))
    # The base has no deferral: waive only its fetch refusal, as in the
    # diagnostics fixture, to expose what selection does with the old pin.
    recorded = replace(
        failed,
        failure=None,
        lines=(
            f"UNAVAILABLE {first.key} http_status observed=504 "
            "coverage=NO_DATA refetch=after_go_live",
        ),
    )
    build = _assembly(tmp_path, recorded)
    build.cache, build.entries = cache, (first, second)
    build.fetch_archive()
    build.reviewed_selections()
    assert first.key not in build.selected
    assert first.key not in build.receipts


def test_scoped_non_http_obstacle_stays_terminal(tmp_path, monkeypatch):
    """Coverage-only: status membership and HTTP reason both exclude a wall."""
    first, _ = entry_pair(monkeypatch)
    diagnostics._opener(monkeypatch, 200, body=b"<p>robot check</p>")
    outcome = fetch(tmp_path / "cache", (first,))
    assert outcome.failure is not None
    assert outcome.failure.check == "unavailable"
    assert outcome.lines == (f"FAIL {first.key} unavailable",)
