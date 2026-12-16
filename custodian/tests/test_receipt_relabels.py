"""Closed receipt relabels; all cached bytes and receipt faults are invented."""

import importlib
import json
import time
from dataclasses import asdict, replace
from functools import cache
from unittest.mock import patch

import pytest
from custodian.tests.snapshot_fixture import update_receipt
from custodian.tests.test_private_use_readers import _original, _publish
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.errors import DeadlineExceeded, FlakyFailure

from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.publicdata.frame.build import read_cached
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.review.cache_fixture import write_cached

COMMIT = "8c4ff6ea295225e9973cea5e81818d2aa36eb24d"


def api():
    return importlib.import_module("eii_custodian.publicdata.fetch.relabels")


@cache
def entry(key="gis_rail"):
    return next(row for row in load_registry() if row.key == key)


def row():
    return dict(
        key="gis_rail",
        source_id="gis_rail",
        field="licence_id",
        before="",
        after="not_stated",
        commit=COMMIT,
        record="0130",
    )


def write_original(cache, source, body):
    digest = _publish(cache, source, _original(source, body), body)
    return read_snapshot(cache / source.key, digest).path


def load(tmp_path, document):
    path = tmp_path / "relabels.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return api().load_receipt_relabels(path, entries=(entry(),))


@pytest.mark.parametrize(
    "key",
    [
        "gis_rail",
        "gis_phcc",
        "gis_poi_comm",
        "gis_landmarks",
        "gis_land_price",
        "price_ext/producer-price-index-ppi",
    ],
)
def test_frame_reads_reviewed_relabel_without_rewriting_snapshot(tmp_path, key):
    source = entry(key)
    path = write_original(tmp_path, replace(source, licence_id=""), b"[]")
    original = read_snapshot(tmp_path / key, path.stem)
    receipt_bytes = original.receipt_path.read_bytes()
    payload, receipt = read_cached(tmp_path, source, digest=path.stem)
    assert payload == []
    assert receipt["licence_id"] == source.licence_id
    assert receipt["receipt_relabels"] == [
        {**row(), "key": key, "source_id": source.source_id, "after": source.licence_id}
    ]
    assert original.receipt_path.read_bytes() == receipt_bytes
    assert read_snapshot(tmp_path / key, path.stem).sidecar["licence_id"] == ""


@pytest.mark.parametrize(
    "field,value",
    [
        ("licence_id", "SYN-wrong"),
        ("licence_basis", "SYN-wrong"),
        ("source_id", "SYN-wrong"),
        ("key", "SYN-wrong"),
    ],
)
def test_identity_mismatch_keeps_exact_frame_reason(tmp_path, field, value):
    source = entry()
    path = write_original(tmp_path, source, b"[]")
    update_receipt(tmp_path, source.key, path.stem, {field: value})
    with pytest.raises(FrameError) as caught:
        read_cached(tmp_path, source, digest=path.stem)
    assert str(caught.value) == f"gis_rail: receipt {field} mismatch"


def test_unlisted_key_still_refuses_empty_licence(tmp_path):
    source = entry("util_elec")
    path = write_cached(tmp_path, replace(source, licence_id=""), b"[]")
    with pytest.raises(FrameError) as caught:
        read_cached(tmp_path, source, digest=path.stem)
    assert str(caught.value) == "util_elec: receipt licence_id mismatch"


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("after", "SYN-wrong", "receipt_relabel_after"),
        ("field", "publisher", "receipt_relabel_field"),
        ("field", "source_id", "receipt_relabel_field"),
        ("field", "key", "receipt_relabel_field"),
        ("key", "SYN-unknown", "receipt_relabel_key"),
        ("source_id", "SYN-wrong", "receipt_relabel_source"),
        ("commit", "SYN-invalid", "receipt_relabel_commit"),
        ("record", "SYN-invalid", "receipt_relabel_record"),
        ("before", None, "receipt_relabel_value_type"),
    ],
)
def test_table_one_input_refusals(tmp_path, field, value, reason):
    changed = {**row(), field: value}
    with pytest.raises(api().ReceiptRelabelError) as caught:
        load(tmp_path, [changed])
    assert str(caught.value) == reason


@pytest.mark.parametrize(
    "document,reason",
    [
        ([row(), row()], "receipt_relabel_duplicate"),
        ([{**row(), "extra": "SYN"}], "receipt_relabel_unknown_column"),
        (
            [{key: value for key, value in row().items() if key != "before"}],
            "receipt_relabel_missing_column",
        ),
        ({"rows": [row()]}, "receipt_relabel_root"),
        ([None], "receipt_relabel_row"),
    ],
)
def test_table_shape_refusals(tmp_path, document, reason):
    with pytest.raises(api().ReceiptRelabelError) as caught:
        load(tmp_path, document)
    assert str(caught.value) == reason


def test_duplicate_column_refused_before_json_overwrites_it(tmp_path):
    path = tmp_path / "relabels.json"
    path.write_text("[" + json.dumps(row())[:-1] + ', "before": ""}]')
    with pytest.raises(api().ReceiptRelabelError) as caught:
        api().load_receipt_relabels(path, entries=(entry(),))
    assert str(caught.value) == "receipt_relabel_duplicate_column"


@pytest.mark.parametrize("body", [b"[", b"\xff"])
def test_unreadable_table(tmp_path, body):
    path = tmp_path / "relabels.json"
    path.write_bytes(body)
    with pytest.raises(api().ReceiptRelabelError) as caught:
        api().load_receipt_relabels(path, entries=(entry(),))
    assert str(caught.value) == "receipt_relabel_unreadable"


def test_missing_table_refuses(tmp_path):
    with pytest.raises(api().ReceiptRelabelError) as caught:
        api().load_receipt_relabels(tmp_path / "missing.json", entries=(entry(),))
    assert str(caught.value) == "receipt_relabel_unreadable"


def test_table_exactly_matches_lead_reviewed_change():
    relabels = api().load_receipt_relabels()
    expected = {
        "gis_address",
        "gis_boundaries",
        "gis_context",
        "gis_imagery_history",
        "gis_land_price",
        "gis_landmarks",
        "gis_locator",
        "gis_parcels",
        "gis_phcc",
        "gis_poi_comm",
        "gis_rail",
        "gis_zoning",
        "price_ext/producer-price-index-ppi",
        "tenders_pub",
        "un_comtrade",
        "satellite_cdse_backup",
    }
    assert len(relabels) == len(expected)
    assert {item.key for item in relabels} == expected
    registry = {item.key: item for item in load_registry()}
    for item in relabels:
        assert asdict(item) == {
            **row(),
            "key": item.key,
            "source_id": registry[item.key].source_id,
            "after": registry[item.key].licence_id,
        }


def test_licence_basis_uses_the_same_closed_table(tmp_path, monkeypatch):
    source = entry()
    rows = load(
        tmp_path,
        [
            {
                **row(),
                "field": "licence_basis",
                "before": "pending",
                "after": source.licence_basis,
            }
        ],
    )
    monkeypatch.setattr(api(), "load_receipt_relabels", lambda: rows)
    receipt = dict(
        source_id=source.source_id,
        key=source.key,
        licence_id=source.licence_id,
        licence_basis="pending",
    )
    found = api().relabel_receipt(source, receipt)
    assert found["licence_basis"] == source.licence_basis
    assert found["receipt_relabels"] == [asdict(rows[0])]
    assert receipt["licence_basis"] == "pending"


@cache
def reviewed_rows():
    return api().load_receipt_relabels()


def assert_unreviewed_receipt_licence_refuses(source, rows, value):
    """Refuse one unreviewed licence with the exact mismatch text."""
    receipt = dict(
        source_id=source.source_id,
        key=source.key,
        licence_id=value,
        licence_basis=source.licence_basis,
    )
    with patch.object(api(), "load_receipt_relabels", return_value=rows):
        with pytest.raises(api().ReceiptRelabelError) as caught:
            api().relabel_receipt(source, receipt)
    assert str(caught.value) == "gis_rail: receipt licence_id mismatch"


def test_any_unreviewed_receipt_licence_refuses():
    source = entry()
    rows = reviewed_rows()

    @given(st.text().filter(lambda value: value not in {"", "not_stated"}))
    def check(value):
        assert_unreviewed_receipt_licence_refuses(source, rows, value)

    check()


_SLOW_FIRST_LOAD_SECONDS = 0.25


def _carries_deadline(error: BaseException) -> bool:
    """True when error is a deadline overrun or a flaky replay of one."""
    if isinstance(error, DeadlineExceeded):
        return True
    if isinstance(error, FlakyFailure):
        return any(_carries_deadline(item) for item in error.exceptions)
    return False


def _sleeps_on_first_call(real, seen: list[bool]):
    """Return a wrapper that sleeps once, then calls real."""

    def wrapped(*args, **kwargs):
        if not seen:
            seen.append(True)
            time.sleep(_SLOW_FIRST_LOAD_SECONDS)
        return real(*args, **kwargs)

    return wrapped


def test_slow_cached_loads_stay_outside_the_unreviewed_licence_deadline():
    """A slow first registry and relabel load must stay outside the deadline."""
    entry.cache_clear()
    reviewed_rows.cache_clear()
    registry_seen: list[bool] = []
    relabel_seen: list[bool] = []
    slow_registry = _sleeps_on_first_call(load_registry, registry_seen)
    slow_relabels = _sleeps_on_first_call(api().load_receipt_relabels, relabel_seen)
    this = importlib.import_module(__name__)
    caught: BaseException | None = None
    try:
        with (
            patch.object(this, "load_registry", slow_registry),
            patch.object(api(), "load_receipt_relabels", slow_relabels),
        ):
            try:
                test_any_unreviewed_receipt_licence_refuses()
            except (DeadlineExceeded, FlakyFailure) as error:
                caught = error
    finally:
        entry.cache_clear()
        reviewed_rows.cache_clear()
    if caught is not None and not _carries_deadline(caught):
        raise caught
    assert caught is None, caught


def test_matching_receipt_is_unchanged_and_copied():
    source = entry()
    receipt = dict(
        source_id=source.source_id,
        key=source.key,
        licence_id=source.licence_id,
        licence_basis=source.licence_basis,
    )
    found = api().relabel_receipt(source, receipt)
    assert found == receipt
    assert found is not receipt


def test_series_reader_relabels_and_preserves_its_refusal(tmp_path):
    from eii_custodian.publicdata.series.parse import selected_source

    source = entry("price_ext/producer-price-index-ppi")
    path = write_original(tmp_path, replace(source, licence_id=""), b"[]")
    _, receipt = selected_source(tmp_path, source, path.stem)
    assert receipt["licence_id"] == source.licence_id
    assert receipt["receipt_relabels"][0]["key"] == source.key
    update_receipt(tmp_path, source.key, path.stem, {"licence_id": "SYN-wrong"})
    with pytest.raises(ValueError) as caught:
        selected_source(tmp_path, source, path.stem)
    assert str(caught.value) == "selected receipt mismatch"


def test_completeness_accepts_only_reviewed_old_licence(tmp_path):
    from eii_custodian.publicdata.completeness import receipt_valid

    source = entry()
    path = write_original(tmp_path, replace(source, licence_id=""), b"[]")
    receipt = read_snapshot(tmp_path / source.key, path.stem).sidecar
    assert receipt_valid(source, receipt)
    assert not receipt_valid(source, {**receipt, "licence_id": "SYN-wrong"})


@pytest.mark.parametrize(
    "key", ["gis_rail", "gis_phcc", "gis_poi_comm", "gis_landmarks"]
)
def test_selected_layer_source_chain_has_registry_licence(tmp_path, key):
    from custodian.tests.test_production_adapters import context

    source = entry(key)
    write_original(tmp_path, replace(source, licence_id=""), b"[]")
    state = context(tmp_path, (source,))
    state.reviewed_selections()
    assert state.receipts[key]["licence_id"] == source.licence_id
    assert state.receipts[key]["receipt_relabels"][0]["key"] == key
    assert state.raw(source) == []
    state.record("gis_property_singles", {"tables": {}})
    record = json.loads((tmp_path / "assembly/gis_property_singles.json").read_text())
    assert record["source_chain"][key]["licence_id"] == source.licence_id


@pytest.mark.parametrize("field", ["licence_id", "licence_basis"])
def test_selection_refuses_unreviewed_licence_difference(tmp_path, field):
    from custodian.tests.test_production_adapters import context

    from eii_custodian.publicdata.assembly import AssemblyError

    source = entry()
    path = write_cached(tmp_path, source, b"[]")
    update_receipt(tmp_path, source.key, path.stem, {field: "SYN-wrong"})
    with pytest.raises(AssemblyError) as caught:
        context(tmp_path, (source,)).reviewed_selections()
    assert str(caught.value) == "assembly_lineage_missing"


def test_native_manifest_source_chain_relabels_without_touching_child_proofs(tmp_path):
    from custodian.tests.fixtures.comtrade.invented import invented_entry
    from custodian.tests.test_comtrade import _clock, _ok, _sleep
    from custodian.tests.test_production_adapters import context

    from eii_custodian.publicdata.assembly import AssemblyError
    from eii_custodian.publicdata.comtrade.fetch import fetch_source
    from eii_custodian.publicdata.fetch.transport import SlotSecrets

    original = invented_entry()
    source = replace(original, licence_id=entry("un_comtrade").licence_id)
    result = fetch_source(
        original, tmp_path, _clock, _sleep, _ok, SlotSecrets("invented-header", "")
    )
    assert result.failure is None
    (tmp_path / "snapshot_pins.json").write_text(
        json.dumps({source.key: result.digest})
    )
    state = context(tmp_path, (source,))
    state.reviewed_selections()
    assert state.tables["pub_comtrade_trade"]
    assert state.receipts[source.key]["licence_id"] == source.licence_id
    assert state.receipts[source.key]["receipt_relabels"][0]["key"] == source.key
    update_receipt(
        tmp_path, source.key + "/manifests", result.digest, {"licence_id": "SYN-wrong"}
    )
    with pytest.raises(AssemblyError) as caught:
        context(tmp_path, (source,)).reviewed_selections()
    assert str(caught.value) == "assembly_lineage_missing"


@pytest.mark.parametrize(
    "changed",
    [
        {"key": "SYN-unlisted-key"},
        {"source_id": "SYN-other-source"},
        {"licence_id": "SYN-other-licence"},
    ],
)
def test_relabel_must_bind_the_supplied_entry_exactly(changed):
    source = replace(entry(), **changed)
    receipt = dict(
        source_id=source.source_id,
        key=source.key,
        licence_id="",
        licence_basis=source.licence_basis,
    )
    with pytest.raises(api().ReceiptRelabelError) as caught:
        api().relabel_receipt(source, receipt)
    assert str(caught.value) == f"{source.source_id}: receipt licence_id mismatch"


def test_a_licence_id_row_never_relabels_the_basis(tmp_path, monkeypatch):
    source = replace(entry(), licence_id=entry().licence_basis)
    path = tmp_path / "relabels.json"
    path.write_text(json.dumps([{**row(), "after": source.licence_id}]))
    rows = api().load_receipt_relabels(path, entries=(source,))
    monkeypatch.setattr(api(), "load_receipt_relabels", lambda: rows)
    receipt = dict(
        source_id=source.source_id,
        key=source.key,
        licence_id=source.licence_id,
        licence_basis="",
    )
    with pytest.raises(api().ReceiptRelabelError) as caught:
        api().relabel_receipt(source, receipt)
    assert str(caught.value) == "gis_rail: receipt licence_basis mismatch"


def test_obsolete_unconfirmed_after_is_refused(tmp_path):
    with pytest.raises(api().ReceiptRelabelError) as caught:
        load(tmp_path, [{**row(), "after": "unconfirmed"}])
    assert str(caught.value) == "receipt_relabel_after"
