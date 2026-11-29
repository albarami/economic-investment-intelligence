"""Receipt identities select verified bodies; invented caches only."""

import ast
import inspect
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest
from custodian.tests.test_method_pin_supply import supplied_build
from custodian.tests.test_private_use_readers import BODY, _row, _side
from custodian.tests.test_production_adapters import context
from custodian.tests.test_pub67 import FRAME, build, selected_fixture
from custodian.tests.test_s2_t29_pages import BODY as PAGE_BODY
from custodian.tests.test_s2_t29_pages import STAMP, page_entry, review
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata import assembly_reports
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.fetch.page_records import fetch_page, selected_page
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    publish_snapshot,
    read_snapshot,
)
from eii_custodian.publicdata.fetch.transport import Response
from eii_custodian.publicdata.method_pin_rows import collect_pin_rows, source_lineage
from eii_custodian.publicdata.review.cache_fixture import select_fixture
from eii_custodian.publicdata.series import parse, support


def reissue(cache, entry, held):
    """Use the reissuer's canonical receipt hash as publish_snapshot identity."""
    side = dict(held.sidecar, publisher="SYN reissued publisher")
    encoded = (json.dumps(side, sort_keys=True, ensure_ascii=True) + "\n").encode()
    identity = sha256_hex(encoded)
    issued = publish_snapshot(
        cache / entry.key,
        held.path.name.split(".", 1)[1],
        held.body,
        side,
        identity=identity,
    )
    assert issued.sha256 == held.sha256 != identity
    assert sha256_hex(issued.receipt_path.read_bytes()) == identity
    select_fixture(cache, entry.key, identity)
    return identity, issued


@pytest.mark.parametrize("reader", [parse.selected_body, parse.selected_source])
def test_series_reissued_receipt(tmp_path, reader):
    entry = _row("SYN-series")
    held = publish_snapshot(tmp_path / entry.key, entry.extension, BODY, _side(entry))
    identity, issued = reissue(tmp_path, entry, held)
    payload, receipt = reader(tmp_path, entry, identity)
    assert payload == (BODY if reader is parse.selected_body else [{"invented": 1}])
    assert receipt == issued.sidecar


def test_figures_reissued_receipt(tmp_path):
    entries, selected = selected_fixture(tmp_path)
    original = build(tmp_path, entries, selected)
    entry = next(e for e in entries if e.key == "lic_active")
    selected[entry.key], issued = reissue(
        tmp_path, entry, read_snapshot(tmp_path / entry.key, selected[entry.key])
    )
    result = build(tmp_path, entries, selected)
    assert result["selected"][entry.key] == selected[entry.key]
    assert result["checks"] == original["checks"]
    assert issued.sha256 != selected[entry.key]


def test_pin_rows_reissued_receipt(tmp_path):
    state, config = supplied_build(tmp_path)
    original = collect_pin_rows(state, config)
    entry = next(e for e in state.entries if e.source_id == "places_ovt")
    held = read_snapshot(state.cache / entry.key, state.selected[entry.key])
    identity, issued = reissue(state.cache, entry, held)
    state.reviewed_selections()
    assert state.selected[entry.key] == identity
    rows = collect_pin_rows(state, config)
    expected = json.loads(json.dumps(original))
    for row in expected:
        for ref in row["source_lineage"]:
            if ref["source_id"] == entry.source_id:
                ref["publisher"] = issued.sidecar["publisher"]
    assert rows == expected
    pin = next(row for row in rows if row["pin_id"] == "c6.release_sha256")
    assert pin["values"] == {"value": held.sha256}
    assert pin["source_lineage"][0]["sha256"] == held.sha256


def page_evidence(state):
    """Execute the actual T29 loop alone, leaving unrelated audit inputs out."""
    tree = ast.parse(inspect.getsource(assembly_reports.gather_audit))
    ast.increment_lineno(
        tree, inspect.getsourcelines(assembly_reports.gather_audit)[1] - 1
    )
    body = tree.body[0].body
    start = next(
        i
        for i, node in enumerate(body)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "t29" for t in node.targets)
    )
    module = ast.Module(body=body[start : start + 2], type_ignores=[])
    namespace = {
        "build": state,
        "selected_page": selected_page,
        "AssemblyError": AssemblyError,
    }
    exec(compile(module, inspect.getfile(assembly_reports), "exec"), namespace)
    return namespace["t29"]


def page_state(tmp_path):
    entry = page_entry()
    held = fetch_page(
        entry,
        lambda url: Response(url, PAGE_BODY, ()),
        tmp_path,
        lambda: STAMP,
        lambda _: None,
        declaration=review(entry),
    )
    identity, issued = reissue(tmp_path, entry, held)
    state = context(tmp_path, (entry,))
    state.selected[entry.key] = identity
    return state, entry, issued


def test_page_evidence_reissued_receipt(tmp_path):
    state, entry, issued = page_state(tmp_path)
    assert page_evidence(state) == [{"key": entry.key, "sha256": issued.sha256}]


def test_page_evidence_changed_selection(tmp_path):
    state, entry, issued = page_state(tmp_path)
    state.selected[entry.key] = issued.sha256
    with pytest.raises(AssemblyError, match=r"^assembly_t29_refused$"):
        page_evidence(state)


def test_series_receipt_body_hash_guard(tmp_path, monkeypatch):
    entry = _row("SYN-series")
    snapshot = SimpleNamespace(body=BODY, sha256=sha256_hex(BODY), sidecar=_side(entry))
    snapshot.sidecar["sha256"] = "f" * 64
    monkeypatch.setattr(parse, "read_snapshot", lambda *_: snapshot)
    with pytest.raises(ValueError, match=r"^selected receipt mismatch$"):
        parse.selected_body(tmp_path, entry, snapshot.sha256)


def test_series_missing_index_guard(tmp_path):
    with pytest.raises(SnapshotError, match=r"^snapshot_index_invalid$"):
        parse.selected_body(tmp_path, _row("SYN-series"), "f" * 64)


def test_pin_receipt_body_hash_guard(tmp_path):
    state, _ = supplied_build(tmp_path)
    state.receipts["cus_imp_2019"]["sha256"] = "f" * 64
    with pytest.raises(AssemblyError, match=r"^pin_lineage_selection_mismatch$"):
        source_lineage(state, ("cus_imp_2019",), "C5.supplier_metrics@v1")


def test_pin_missing_read_guard(tmp_path):
    state, _ = supplied_build(tmp_path)
    state.selection_reads = {}
    with pytest.raises(AssemblyError, match=r"^pin_lineage_selection_mismatch$"):
        source_lineage(state, ("cus_imp_2019",), "C5.supplier_metrics@v1")


def test_support_boundary_reissued_receipt(tmp_path, monkeypatch):
    entries, selected = selected_fixture(tmp_path)
    entry = next(e for e in entries if e.key == "bnd_hdx")
    selected[entry.key], issued = reissue(
        tmp_path, entry, read_snapshot(tmp_path / entry.key, selected[entry.key])
    )

    # Isolate the frame comparison from the independently tested series guard.
    def verified(cache, row, identity):
        snapshot = read_snapshot(cache / row.key, identity)
        return snapshot.body, snapshot.sidecar

    monkeypatch.setattr(support, "selected_body", verified)
    _, provenance = support.load_support(
        tmp_path, entries, {k: selected[k] for k in support.SUPPORT_KEYS}, FRAME
    )
    upstream = provenance["frame"]["upstream"]
    assert (
        next(row for row in upstream if row["key"] == entry.key)["sha256"]
        == issued.sha256
    )


@settings(max_examples=12, deadline=None)
@given(body=st.binary(max_size=64))
def test_reissued_body_round_trip(body):
    with TemporaryDirectory() as folder:
        cache = Path(folder)
        entry = _row("SYN-generated")
        held = publish_snapshot(
            cache / entry.key, entry.extension, body, _side(entry, body)
        )
        identity, issued = reissue(cache, entry, held)
        observed, receipt = parse.selected_body(cache, entry, identity)
        assert observed == body
        assert receipt["sha256"] == issued.sha256 == sha256_hex(body)


def investment_state(tmp_path, monkeypatch):
    """Reuse the invented agency writer and select its original receipts."""
    from custodian.tests import test_investment_build as fixture

    entry = fixture._agency_entry()
    assert (
        fixture._run(tmp_path, monkeypatch, entry, fixture._agency_transport_bodies())
        == 0
    )
    pointer, manifest, _ = fixture._batch(tmp_path, entry.source_id)
    cache = tmp_path / "data/public_cache"
    raw = next(page["sha256"] for page in manifest["pages"] if page["url"] == entry.url)
    select_fixture(cache, entry.key, raw)
    select_fixture(cache, entry.key + "/evidence", pointer["manifest_sha256"])
    return context(cache, (entry,)), entry, raw


def comtrade_state(tmp_path):
    """Reuse the confirmed invented policy and the native manifest writer."""
    from custodian.tests.fixtures.comtrade.invented import invented_entry
    from custodian.tests.test_comtrade import _clock, _ok, _sleep

    from eii_custodian.publicdata.comtrade.fetch import fetch_source
    from eii_custodian.publicdata.fetch.transport import SlotSecrets

    entry = invented_entry()
    result = fetch_source(
        entry, tmp_path, _clock, _sleep, _ok, SlotSecrets("invented-header", "")
    )
    assert result.failure is None
    select_fixture(tmp_path, entry.key, result.digest)
    return context(tmp_path, (entry,)), entry, result.digest


def test_investment_native_reissued_receipt(tmp_path, monkeypatch):
    state, entry, raw = investment_state(tmp_path, monkeypatch)
    state.reviewed_selections()
    original = state.tables.copy()
    held = read_snapshot(state.cache / entry.key, raw)
    identity, issued = reissue(state.cache, entry, held)
    state = context(state.cache, (entry,))
    state.reviewed_selections()
    assert state.selected[entry.key] == identity
    assert state.tables == original
    assert state.receipts[entry.key]["sha256"] == issued.sha256 == raw
    assert {row["page_sha256"] for row in state.tables["pub_investqa_page"]}
    for row in state.tables["pub_investqa_page"]:
        page = read_snapshot(state.cache / entry.key, row["page_sha256"])
        assert row["page_sha256"] == sha256_hex(page.body)


def test_comtrade_native_reissued_receipt(tmp_path):
    from dataclasses import replace

    state, entry, identity = comtrade_state(tmp_path)
    state.reviewed_selections()
    original = state.tables.copy()
    held = read_snapshot(tmp_path / entry.key / "manifests", identity)
    manifest_entry = replace(entry, key=entry.key + "/manifests")
    reissued, issued = reissue(tmp_path, manifest_entry, held)
    (tmp_path / "snapshot_pins.json").write_text(json.dumps({entry.key: reissued}))
    from eii_custodian.publicdata.comtrade.policy import SafeRefusal

    state = context(tmp_path, (entry,))
    try:
        state.reviewed_selections()
    except SafeRefusal as error:
        assert error.check is None, str(error)
    assert state.selected[entry.key] == reissued
    assert state.tables == original
    assert state.receipts[entry.key]["sha256"] == issued.sha256 == identity


def test_investment_native_wrong_primary(tmp_path, monkeypatch):
    from eii_custodian.publicdata.assembly_native import read_investment

    state, entry, raw = investment_state(tmp_path, monkeypatch)
    held = read_snapshot(state.cache / entry.key, raw)
    body = held.body + b"<!-- SYN different raw page -->"
    side = dict(held.sidecar, sha256=sha256_hex(body), bytes=len(body))
    changed = publish_snapshot(state.cache / entry.key, "html", body, side)
    state.receipts[entry.key] = changed.sidecar
    selected = json.loads((state.cache / "snapshot_pins.json").read_bytes())
    with pytest.raises(AssemblyError, match=r"^assembly_investment_refused$"):
        read_investment(state, entry, changed.sha256, selected[entry.key + "/evidence"])


def test_comtrade_native_changed_body(tmp_path):
    from eii_custodian.publicdata.comtrade.policy import SafeRefusal

    state, entry, identity = comtrade_state(tmp_path)
    held = read_snapshot(tmp_path / entry.key / "manifests", identity)
    held.path.write_bytes(b" " * len(held.body))
    try:
        state.reviewed_selections()
    except SnapshotError as error:
        assert str(error) == "snapshot_hash_mismatch"
    except SafeRefusal as error:
        assert error.check == "snapshot_hash_mismatch"
    else:
        pytest.fail("snapshot_hash_mismatch not raised")
