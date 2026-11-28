"""Scoped personal-use receipt marker, on invented rows only.

The eleven keys and the marker literal are the closed contract. Production
imports of that contract stay after the assertions a base revision fails, so
this module still collects where the contract module is absent.
"""

from __future__ import annotations

import importlib.util
from hashlib import sha256
from pathlib import Path

import pytest
from custodian.tests.test_source_completeness import entry, receipt

from eii_custodian.publicdata import completeness as c
from eii_custodian.publicdata.fetch.receipts import sha256_hex, sidecar_for
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    publish_snapshot,
    read_snapshot,
)

MARKER = "private_personal_use_not_assessed"
LISTED_KEYS = (
    "gis_address",
    "gis_context",
    "gis_land_price",
    "gis_landmarks",
    "gis_locator",
    "gis_parcels",
    "gis_phcc",
    "gis_poi_comm",
    "gis_rail",
    "gis_zoning",
    "price_ext/producer-price-index-ppi",
)
TWELFTH_KEY = "invented_twelfth_source"
OUTSIDE_KEYS = (
    "invented_outside_one",
    "invented_outside_two",
    "invented_outside_three",
)
_BASE = "66c0ea75"
# SHA-256 of custodian/src/eii_custodian/publicdata/fetch/receipts.py at 66c0ea75 (5,340 bytes).
_BASE_SHA256 = "577b3710773af344a036b5c44c32d955167ad89ea5dd650b4b6618a1561fd7db"


def _row(key: str):
    return entry(key, licence_id=f"Invented licence {key}")


def _original(row):
    """The format main writes: registry licence, no registry_licence_id field."""
    evidence = receipt(row)
    evidence.pop("registry_licence_id", None)
    evidence["licence_id"] = row.licence_id
    return evidence


@pytest.mark.parametrize("key", LISTED_KEYS)
def test_t1_listed_key_receipt_carries_the_marker_and_validates(key: str) -> None:
    row = _row(key)
    evidence = receipt(row)
    assert evidence["licence_id"] == MARKER
    assert evidence["registry_licence_id"] == row.licence_id
    assert c.receipt_disagreement(row, evidence) == ""
    from eii_custodian.publicdata.fetch.private_use import (
        PRIVATE_USE_KEYS,
        PRIVATE_USE_MARKER,
    )

    assert PRIVATE_USE_MARKER == MARKER
    assert PRIVATE_USE_KEYS == frozenset(LISTED_KEYS)


@pytest.mark.parametrize("key", (TWELFTH_KEY, "gis_address_extra"))
def test_t2_marker_on_a_key_outside_the_list_is_refused(key: str) -> None:
    row = _row(key)
    evidence = receipt(row)
    evidence["licence_id"] = MARKER
    evidence["registry_licence_id"] = row.licence_id
    assert c.receipt_disagreement(row, evidence) == "licence_id"


def test_outside_key_registry_licence_id_is_refused() -> None:
    row = _row("invented_outside_field")
    evidence = receipt(row)
    evidence["registry_licence_id"] = row.licence_id
    assert c.receipt_disagreement(row, evidence) == "registry_licence_id"


@pytest.mark.parametrize(
    "observed",
    ["Invented drifted licence", "", 0],
    ids=["wrong_text", "empty", "wrong_type"],
)
def test_t3_listed_key_registry_licence_id_must_match_the_row(observed: object) -> None:
    row = _row("gis_landmarks")
    evidence = receipt(row)
    evidence["licence_id"] = MARKER
    evidence["registry_licence_id"] = observed
    assert c.receipt_disagreement(row, evidence) == "registry_licence_id"


def test_t3_listed_key_missing_registry_licence_id_is_refused() -> None:
    row = _row("gis_parcels")
    evidence = receipt(row)
    evidence["licence_id"] = MARKER
    evidence.pop("registry_licence_id", None)
    assert c.receipt_disagreement(row, evidence) == "registry_licence_id"


def test_t4_historical_receipt_validates_and_bare_marker_is_refused() -> None:
    row = _row("gis_zoning")
    historical = _original(row)
    assert "registry_licence_id" not in historical
    assert c.receipt_disagreement(row, historical) == ""
    bare = dict(historical)
    bare["licence_id"] = MARKER
    assert c.receipt_disagreement(row, bare) != ""


def test_t4_historical_drifted_licence_is_refused() -> None:
    row = _row("gis_rail")
    historical = _original(row)
    historical["licence_id"] = "Invented drifted licence"
    assert c.receipt_disagreement(row, historical) == "licence_id"


def test_t5_private_format_altered_period_first_is_refused() -> None:
    row = _row("gis_phcc")
    evidence = receipt(row)
    assert c.receipt_disagreement(row, evidence) == ""
    evidence["period_first"] = "2024-06"
    assert c.receipt_disagreement(row, evidence) == "period_first"


def test_t5_private_format_altered_release_tables_is_refused() -> None:
    row = _row("gis_poi_comm")
    evidence = receipt(row)
    assert c.receipt_disagreement(row, evidence) == ""
    evidence["release_tables"] = ["invented_other_table"]
    assert c.receipt_disagreement(row, evidence) == "release_tables"


def test_t5_snapshot_reader_refuses_listed_key_byte_mismatch(tmp_path: Path) -> None:
    """read_snapshot refuses when the held bytes hash differs from sha256.

    The check is snapshots.read_snapshot: actual != digest, reason
    snapshot_hash_mismatch. Snapshot.body repeats that comparison for a
    reference kept across a later write.
    """
    row = _row("gis_address")
    body = b"invented-snapshot-body"
    side = sidecar_for(
        row,
        digest=sha256_hex(body),
        nbytes=len(body),
        fetch_url=row.url,
        fetch_host=row.fetch_host,
        retrieved_utc="2026-11-17T00:00:00Z",
        publisher=row.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="b" * 64,
    )
    published = publish_snapshot(tmp_path, "json", body, side)
    assert read_snapshot(tmp_path, published.sha256).body == body
    published.path.write_bytes(b"invented-other-body")
    with pytest.raises(SnapshotError) as caught:
        read_snapshot(tmp_path, published.sha256)
    assert str(caught.value) == "snapshot_hash_mismatch"


def _base_sidecar(tmp_path: Path):
    """Load the verbatim base writer of 66c0ea75 from its committed pinned copy."""
    pinned = Path(__file__).with_name("pinned_base") / "fetch" / "receipts.py"
    assert pinned.is_file(), "pinned_base/fetch/receipts.py"
    raw = pinned.read_bytes()
    assert sha256(raw).hexdigest() == _BASE_SHA256, "pinned_base/fetch/receipts.py"
    path = tmp_path / "receipts_base.py"
    path.write_bytes(raw)
    spec = importlib.util.spec_from_file_location("receipts_base_66c0ea75", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("base_receipts_unloaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.sidecar_for


def test_t6_keys_outside_the_list_match_the_base_writer(tmp_path: Path) -> None:
    base_sidecar = _base_sidecar(tmp_path)
    for key in OUTSIDE_KEYS:
        row = _row(key)
        assert receipt(row) == _call(base_sidecar, row)
        assert c.receipt_disagreement(row, receipt(row)) == ""


def _call(fn, row):
    return fn(
        row,
        digest="a" * 64,
        nbytes=3,
        fetch_url=row.url,
        fetch_host=row.fetch_host,
        retrieved_utc="2026-11-17T00:00:00Z",
        publisher=row.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="b" * 64,
    )
