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
