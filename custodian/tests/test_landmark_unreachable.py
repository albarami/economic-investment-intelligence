"""Decision 0168 r6: observed class, bounded attempts and no stale credit."""

import ast
import inspect
import json
from dataclasses import replace
from urllib.error import URLError

import pytest
from custodian.tests import test_landmark_deferral as base

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_reports import gather_audit
from eii_custodian.publicdata.fetch import checks, transport
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.publicdata.heights import landmarks
from eii_custodian.publicdata.heights.model import HeightError


def fault_opener(monkeypatch, entry, fault):
    """Keep open_https real; only the urllib opener supplies invented failures."""
    good_seen = base.diagnostics._opener(monkeypatch, 200)
    good = transport.urllib.request.build_opener()
    seen = []

    class Opener:
        def open(self, request, timeout):
            if request.full_url != entry.url:
                return good.open(request, timeout)
            assert request.full_url == "https://syn.example.invalid/one"
            assert timeout == transport.HTTP_TIMEOUT_S
            seen.append(request.full_url)
            if fault == "urlerror":
                raise URLError("SYN connection unavailable")
            if fault == "oserror":
                raise OSError("SYN connection unavailable")
            assert fault == "blocked_host"
            response = good.open(request, timeout)
            good_seen.pop()
            response.geturl = lambda: "https://syn-unreviewed.invalid/redirect"
            return response

    monkeypatch.setattr(transport.urllib.request, "build_opener", lambda *_: Opener())
    return seen, good_seen


def failure_payload(cache, entry):
    directory = cache / entry.key / "failures"
    indexes = list((directory / "index").glob("*.json"))
    assert len(indexes) == 1
    return json.loads(read_snapshot(directory, indexes[0].stem).body)


def class_in_existing_workflow(monkeypatch, fault):
    """Reuse b1 workflows and their fixtures with a different urllib failure."""
    original = base.opener

    def select(patch, entry, status):
        return (
            fault_opener(patch, entry, fault)
            if status == 504
            else original(patch, entry, status)
        )

    monkeypatch.setattr(base, "opener", select)


@pytest.mark.parametrize("fault", ["urlerror", "oserror"])
def test_class_continues(tmp_path, monkeypatch, fault):
    """Behaviour U1/Q0/Q7/Q9: both real transport exception branches."""
    first, second = base.entry_pair(monkeypatch)
    seen, good_seen = fault_opener(monkeypatch, first, fault)
    cache = tmp_path / "cache"
    outcome = base.fetch(cache, (first, second))
    assert len(seen) == transport.ATTEMPT_LIMIT == 4
    assert outcome.lines[0] == (
        f"UNAVAILABLE {first.key} unreachable coverage=NO_DATA refetch=after_go_live"
    )
    assert outcome.failure is None
    assert outcome.unavailable == (first.key,)
    assert outcome.unavailable_reasons == {first.key: "unreachable"}
    assert good_seen == [second.url]
    assert first.key not in outcome.manifests
    assert second.key in outcome.manifests
    assert failure_payload(cache, first) == {
        "source_id": first.source_id,
        "attempted_utc": base.diagnostics.STAMP,
        "reason": "unreachable",
        "coverage": "NO_DATA",
    }
    assert set(base.tree_bytes(cache / first.key)) == {
        path
        for path in base.tree_bytes(cache / first.key)
        if path.parts[0] == "failures"
    }
    assert json.loads((cache / "build-log.json").read_text())["lines"] == list(
        outcome.lines
    )
    base._assembly(tmp_path, outcome).fetch_archive()


@pytest.mark.parametrize(
    "source,kind,fault",
    [
        ("landmark_syn_other", "public_page", "urlerror"),
        ("landmark_syn_other", "public_page", "oserror"),
        (base.SOURCE, "public_page", "blocked_host"),
        (base.SOURCE, "https_file", "urlerror"),
        (base.SOURCE, "awards_intake", "urlerror"),
    ],
)
def test_class_boundary(tmp_path, monkeypatch, source, kind, fault):
    """Coverage-only U2/U3: each negative changes one scoped input."""
    first, second = base.entry_pair(monkeypatch, source=source, kind=kind)
    if kind == "awards_intake":
        from eii_custodian.publicdata.fetch import awards

        monkeypatch.setattr(awards, "fetch_awards", base.page_records.fetch_page)
    seen, good_seen = fault_opener(monkeypatch, first, fault)
    cache = tmp_path / "cache"
    outcome = base.fetch(cache, (first, second))
    reason = "blocked_host" if fault == "blocked_host" else "unreachable"
    if kind == "public_page":
        assert len(seen) == (1 if fault == "blocked_host" else transport.ATTEMPT_LIMIT)
    assert outcome.failure is not None
    assert outcome.failure.check == reason
    if kind == "https_file":
        assert outcome.lines[0] == (
            f"FAIL {first.key} {first.url} unreachable expected=reachable host observed=unreachable"
        )
        assert outcome.lines[-1] == f"RETRY {first.key} pass=2 result=unreachable"
        assert len(seen) == 2 * transport.ATTEMPT_LIMIT
        assert good_seen == [second.url]
        assert second.key not in outcome.manifests
    else:
        assert outcome.lines == (f"FAIL {first.key} {reason}",)
    if kind != "https_file":
        assert good_seen == []
        assert second.key not in outcome.manifests
    assert outcome.unavailable == ()
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        base._assembly(tmp_path, outcome).fetch_archive()


@pytest.mark.parametrize("fault", ["urlerror", "oserror"])
def test_base_capture_record(tmp_path, monkeypatch, fault):
    """Coverage-only: the existing capture failure is retained verbatim."""
    first, second = base.entry_pair(monkeypatch)
    seen, _ = fault_opener(monkeypatch, first, fault)
    cache = tmp_path / "cache"
    base.fetch(cache, (first, second))
    assert len(seen) == transport.ATTEMPT_LIMIT == 4
    assert failure_payload(cache, first) == {
        "source_id": first.source_id,
        "attempted_utc": base.diagnostics.STAMP,
        "reason": "unreachable",
        "coverage": "NO_DATA",
    }
    rows = base.diagnostics._citation(
        monkeypatch, tmp_path / "citation", first, "a" * 64
    )
    with pytest.raises(HeightError) as error:
        landmarks.verify_landmark_receipts(cache, rows)
    assert (error.value.name, error.value.detail) == (
        "landmark_heights_citation",
        "page_snapshot",
    )
    print("base capture: opener calls=4; payload=", failure_payload(cache, first))


@pytest.mark.parametrize("warm", [True, False], ids=["warm", "cold"])
def test_class_coverage(tmp_path, monkeypatch, warm):
    """Behaviour U5/Q8: run-local observed reason through the assembly seam."""
    class_in_existing_workflow(monkeypatch, "urlerror")
    first, second, build, outcome = base.selected_build(
        tmp_path, monkeypatch, warm=warm
    )
    build.fetch_archive()
    build.reviewed_selections()
    audit = gather_audit(build)
    assert {
        "id": first.key,
        "state": "NO_DATA",
        "reason": "unreachable",
        "caveat": base.CAVEAT,
    } in audit["completeness"]
    assert first.key not in {row["key"] for row in audit["t29"]}
    assert second.key in {row["key"] for row in audit["t29"]}
    assert first.key not in build.receipts
    assert first.key not in outcome.manifests


def test_class_warm_cache(tmp_path, monkeypatch):
    """Behaviour U6: retain all old bytes; only the capture failure is added."""
    first, second = base.entry_pair(monkeypatch)
    cache = tmp_path / "cache"
    base.opener(monkeypatch, first, 200)
    good = base.fetch(cache, (first, second), stamp="2026-11-14T00:00:00Z")
    pin = cache / "snapshot_pins.json"
    pin.write_text(json.dumps(good.manifests))
    before, pinned = base.tree_bytes(cache / first.key), pin.read_bytes()
    fault_opener(monkeypatch, first, "urlerror")
    outcome = base.fetch(cache, (first, second))
    build = base._assembly(tmp_path, outcome)
    build.cache, build.entries = cache, (first, second)
    build.fetch_archive()
    build.reviewed_selections()
    after = base.tree_bytes(cache / first.key)
    assert {key: after[key] for key in before} == before
    assert pin.read_bytes() == pinned
    assert all(path.parts[0] == "failures" for path in after.keys() - before.keys())
    assert failure_payload(cache, first)["reason"] == "unreachable"
    assert first.key not in build.selected
    assert first.key not in build.selection_reads
    assert first.key not in build.receipts
    assert first.key not in outcome.manifests
    from eii_custodian.publicdata.fetch import forecast_series

    monkeypatch.setattr(forecast_series, "load_forecast_series", lambda *_: ())
    assert first.key not in {row["key"] for row in gather_audit(build)["t29"]}


@pytest.mark.parametrize("warm", [True, False], ids=["warm", "cold"])
def test_class_height(tmp_path, monkeypatch, warm):
    """Behaviour U7: reuse b1 height proof with the real class fetch path."""
    class_in_existing_workflow(monkeypatch, "urlerror")
    original = base.fetch

    def fetch(cache, entries, *, stamp=base.diagnostics.STAMP):
        outcome = original(cache, entries, stamp=stamp)
        assert outcome.failure is None
        return outcome

    monkeypatch.setattr(base, "fetch", fetch)
    base.test_unavailable_height_refuses_before_snapshot(tmp_path, monkeypatch, warm)


def test_closed_class_deferral_list():
    """Behaviour U8/Q5/Q6: keep the complete b1 assertion and pin the sibling."""
    base.test_closed_deferral_list()
    expected = {base.SOURCE: frozenset({"unreachable"})}
    assert getattr(checks, "CITATION_CLASS_DEFERRALS", {}) == expected
    assignments = {
        node.targets[0].id: node.value
        for node in ast.parse(inspect.getsource(checks)).body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    literal = (
        ast.parse(
            '{"landmark_nabk_mast_climber_rental_qatar": frozenset({"unreachable"})}'
        )
        .body[0]
        .value
    )
    assert ast.dump(assignments["CITATION_CLASS_DEFERRALS"]) == ast.dump(literal)


def test_class_terms_never_deferred(tmp_path, monkeypatch):
    """Coverage-only: a terms failure keeps the existing unread-terms receipt."""
    first, _ = base.entry_pair(monkeypatch)
    first = replace(first, terms_url="https://syn.example.invalid/one")
    first = replace(first, url="https://syn.example.invalid/two")
    declaration = base.page_records.load_declaration(first.key)
    monkeypatch.setattr(
        base.page_records,
        "load_declaration",
        lambda _: dict(
            declaration,
            url=first.url,
            reviewed_urls=[first.url, first.terms_url],
        ),
    )
    fault_opener(monkeypatch, replace(first, url=first.terms_url), "urlerror")
    cache = tmp_path / "cache"
    outcome = base.fetch(cache, (first,))
    assert outcome.failure is None
    assert outcome.unavailable == ()
    snapshot = read_snapshot(cache / first.key, outcome.manifests[first.key])
    assert snapshot.sidecar["terms_unread"] == "unreachable"


def test_class_with_http_status_stays_terminal(tmp_path, monkeypatch):
    """Coverage-only: change only the error status at the PageError boundary."""
    first, second = base.entry_pair(monkeypatch)
    seen, good_seen = fault_opener(monkeypatch, first, "urlerror")
    original = base.page_records.fetch_page

    def conflicting_status(*args, **kwargs):
        try:
            return original(*args, **kwargs)
        except base.page_records.PageError as error:
            assert str(error) == "unreachable"
            assert error.http_status is None
            error.http_status = 503
            raise

    monkeypatch.setattr(base.page_records, "fetch_page", conflicting_status)
    outcome = base.fetch(tmp_path / "cache", (first, second))
    assert len(seen) == transport.ATTEMPT_LIMIT
    assert outcome.failure is not None
    assert outcome.failure.check == "unreachable"
    assert outcome.lines == (
        f"FAIL {first.key} unreachable expected=http success observed=503",
    )
    assert good_seen == []
    assert outcome.unavailable == ()
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        base._assembly(tmp_path, outcome).fetch_archive()
