"""Decision 0135 readers and release copies, on invented rows and caches only.

Every receipt-licence reader accepts a listed key's private format through one
rule, refuses the marker or registry_licence_id on any other key, and every
release copy keeps the licence value the base revision releases for the same
registry row. New production names are imported inside the tests, so this
module still collects where they are absent.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

# The fc_register lineage case needs the same invented pin boundary.
from custodian.tests.test_fc_register import (
    invented_pin_context as invented_pin_context,
)
from custodian.tests.test_source_completeness import entry

from eii_custodian.publicdata import completeness as c
from eii_custodian.publicdata.fetch.receipts import sha256_hex, sidecar_for
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    publish_snapshot,
    read_snapshot,
)
from eii_custodian.publicdata.frame.build import read_cached
from eii_custodian.publicdata.frame.checks import FrameError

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
BODY = b'[{"invented": 1}]'
STAMP = "2026-11-17T00:00:00Z"


def _row(key: str, **changes: Any):
    source = key.split("/", 1)[0]
    return entry(key, source_id=source, licence_id=f"Invented licence {key}", **changes)


def _side(row, body: bytes = BODY) -> dict[str, object]:
    return sidecar_for(
        row,
        digest=sha256_hex(body),
        nbytes=len(body),
        fetch_url=row.url,
        fetch_host=row.fetch_host,
        retrieved_utc=STAMP,
        publisher=row.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="b" * 64,
    )


def _private(row) -> dict[str, object]:
    """A private-format receipt for any key, built without the writer's filter."""
    side = _side(row)
    side["licence_id"] = MARKER
    side["registry_licence_id"] = row.licence_id
    return side


def _original(row, body: bytes = BODY) -> dict[str, object]:
    side = _side(row, body)
    side.pop("registry_licence_id", None)
    side["licence_id"] = row.licence_id
    return side


def _publish(cache: Path, row, side: dict[str, object], body: bytes = BODY) -> str:
    snapshot = publish_snapshot(cache / row.key, row.extension, body, side)
    pins = cache / "snapshot_pins.json"
    selected = json.loads(pins.read_text()) if pins.exists() else {}
    selected[row.key] = snapshot.sha256
    pins.write_text(json.dumps(selected))
    return snapshot.sha256


# t1 (behaviour): read_cached reads a private-format receipt end to end.
@pytest.mark.parametrize("key", LISTED_KEYS)
def test_t1_read_cached_reads_listed_private_receipt(tmp_path: Path, key: str) -> None:
    row = _row(key)
    side = _side(row)
    assert side["licence_id"] == MARKER
    identity = _publish(tmp_path, row, side)
    payload, receipt = read_cached(tmp_path, row, digest=identity)
    assert payload == [{"invented": 1}]
    assert receipt["registry_licence_id"] == row.licence_id


# t5 (coverage-only): GUARD read_cached; the marker on a twelfth key is refused.
def test_t5_read_cached_refuses_marker_on_twelfth_key(tmp_path: Path) -> None:
    row = _row(TWELFTH_KEY)
    identity = _publish(tmp_path, row, _private(row))
    with pytest.raises(FrameError) as caught:
        read_cached(tmp_path, row, digest=identity)
    assert str(caught.value) == f"{TWELFTH_KEY}: receipt licence_id mismatch"


def test_read_cached_refuses_registry_field_on_unlisted_key(tmp_path: Path) -> None:
    row = _row(TWELFTH_KEY)
    side = _original(row)
    side["registry_licence_id"] = row.licence_id
    identity = _publish(tmp_path, row, side)
    with pytest.raises(FrameError) as caught:
        read_cached(tmp_path, row, digest=identity)
    assert str(caught.value) == f"{TWELFTH_KEY}: receipt registry_licence_id mismatch"


@pytest.mark.parametrize(
    "observed", ["Invented drifted licence", "", None], ids=["wrong", "empty", "none"]
)
def test_read_cached_refuses_listed_marker_without_matching_registry_field(
    tmp_path: Path, observed: object
) -> None:
    row = _row("gis_rail")
    side = _private(row)
    if observed is None:
        side.pop("registry_licence_id")
    else:
        side["registry_licence_id"] = observed
    identity = _publish(tmp_path, row, side)
    with pytest.raises(FrameError) as caught:
        read_cached(tmp_path, row, digest=identity)
    assert str(caught.value) == "gis_rail: receipt registry_licence_id mismatch"


def test_read_cached_keeps_listed_original_format_and_its_exact_licence(
    tmp_path: Path,
) -> None:
    row = _row("gis_zoning")
    identity = _publish(tmp_path, row, _original(row))
    assert read_cached(tmp_path, row, digest=identity)[0] == [{"invented": 1}]
    drifted = replace(row, licence_id="not_stated")
    with pytest.raises(FrameError) as caught:
        read_cached(tmp_path, drifted, digest=identity)
    assert str(caught.value) == "gis_zoning: receipt licence_id mismatch"


def test_read_cached_other_fields_unchanged_for_private_format(tmp_path: Path) -> None:
    row = _row("gis_phcc")
    side = _private(row)
    side["licence_basis"] = "invented_other_basis"
    identity = _publish(tmp_path, row, side)
    with pytest.raises(FrameError) as caught:
        read_cached(tmp_path, row, digest=identity)
    assert str(caught.value) == "gis_phcc: receipt licence_basis mismatch"


# The rule and b1's validator (through receipt_disagreement) agree on every case.
def _cases() -> list[tuple[str, str, dict[str, object]]]:
    listed, outside = _row("gis_landmarks"), _row(TWELFTH_KEY)
    cases: list[tuple[str, str, dict[str, object]]] = []
    for name, row in (("listed", listed), ("outside", outside)):
        private = _private(row)
        original = _original(row)
        wrong_field = dict(private, registry_licence_id="Invented drifted licence")
        no_field = dict(private)
        no_field.pop("registry_licence_id")
        drifted = dict(original, licence_id="Invented drifted licence")
        field_only = dict(original, registry_licence_id=row.licence_id)
        wrong_field_only = dict(original, registry_licence_id="Invented other")
        drifted_field = dict(drifted, registry_licence_id=row.licence_id)
        empty_field = dict(private, registry_licence_id="")
        for label, side in (
            ("private", private),
            ("original", original),
            ("wrong_field", wrong_field),
            ("no_field", no_field),
            ("drifted", drifted),
            ("field_only", field_only),
            ("wrong_field_only", wrong_field_only),
            ("drifted_field", drifted_field),
            ("empty_field", empty_field),
        ):
            cases.append((name + ":" + label, row.key, side))
    return cases


EXPECTED_RULE = {
    "listed:private": "",
    "listed:original": "",
    "listed:wrong_field": "registry_licence_id",
    "listed:no_field": "registry_licence_id",
    "listed:drifted": "licence_id",
    "listed:field_only": "licence_id",
    "listed:wrong_field_only": "licence_id",
    "listed:drifted_field": "licence_id",
    "listed:empty_field": "registry_licence_id",
    "outside:private": "licence_id",
    "outside:original": "",
    "outside:wrong_field": "licence_id",
    "outside:no_field": "licence_id",
    "outside:drifted": "licence_id",
    "outside:field_only": "registry_licence_id",
    "outside:wrong_field_only": "registry_licence_id",
    "outside:drifted_field": "registry_licence_id",
    "outside:empty_field": "licence_id",
}


def test_rule_cases_are_closed_and_exact() -> None:
    from eii_custodian.publicdata.fetch.private_use import (
        receipt_licence_disagreement,
    )

    listed, outside = _row("gis_landmarks"), _row(TWELFTH_KEY)
    found = {
        label: receipt_licence_disagreement(listed if key == listed.key else outside, s)
        for label, key, s in _cases()
    }
    assert found == EXPECTED_RULE


def test_read_cached_and_receipt_disagreement_agree_on_every_case(
    tmp_path: Path,
) -> None:
    rows = {"gis_landmarks": _row("gis_landmarks"), TWELFTH_KEY: _row(TWELFTH_KEY)}
    for index, (label, key, side) in enumerate(_cases()):
        row = rows[key]
        cache = tmp_path / str(index)
        identity = _publish(cache, row, dict(side))
        try:
            read_cached(cache, row, digest=identity)
            reader = ""
        except FrameError as error:
            reader = str(error).removeprefix(f"{row.source_id}: receipt ")
            reader = reader.removesuffix(" mismatch")
        assert (label, reader) == (label, EXPECTED_RULE[label])
        assert (label, c.receipt_disagreement(row, dict(side))) == (label, reader)


# Each other reader site accepts a listed private receipt and keeps its own
# refusal of the marker on an unlisted key.
def _grids(cache: Path, row, identity: str) -> None:
    from eii_custodian.publicdata.grids.build import cached_bytes

    cached_bytes(cache, row)


def _heights(cache: Path, row, identity: str) -> None:
    from eii_custodian.publicdata.heights.read import _verified_body

    assert _verified_body(cache, row) is not None


def _buildings(cache: Path, row, identity: str) -> None:
    from eii_custodian.publicdata.building_inputs import pinned

    pinned(cache, (row,), {row.key: identity}, row.key)


def _additions(cache: Path, row, identity: str) -> None:
    from eii_custodian.publicdata.additions.build import _cached_export

    _cached_export(cache, row, identity)


def _series(cache: Path, row, identity: str) -> None:
    from eii_custodian.publicdata.series.parse import selected_body

    selected_body(cache, row, identity)


READERS = {
    "grids": (_grids, "{source}: receipt licence_id mismatch"),
    "heights": (_heights, "cache_receipt_mismatch"),
    "buildings": (_buildings, "building_part_receipt_mismatch"),
    "additions": (_additions, "selected_input_refused"),
    "series": (_series, "selected receipt mismatch"),
}


def _reader_row(key: str):
    return _row(key, decision_record="0026")


@pytest.mark.parametrize("reader", sorted(READERS))
def test_reader_sites_accept_listed_private_receipt(
    tmp_path: Path, reader: str
) -> None:
    call, _ = READERS[reader]
    row = _reader_row("price_ext/producer-price-index-ppi")
    side = _side(row)
    assert side["licence_id"] == MARKER
    call(tmp_path, row, _publish(tmp_path, row, side))


@pytest.mark.parametrize("reader", sorted(READERS))
def test_reader_sites_refuse_marker_on_unlisted_key(
    tmp_path: Path, reader: str
) -> None:
    call, message = READERS[reader]
    row = _reader_row("invented_twelfth/part")
    identity = _publish(tmp_path, row, _private(row))
    with pytest.raises(Exception) as caught:
        call(tmp_path, row, identity)
    assert str(caught.value) == message.format(source=row.source_id)


@pytest.mark.parametrize(
    "key,make,expected",
    [
        ("gis_parcels", "listed_private", "https://example.org/terms"),
        ("gis_parcels", "listed_original", "https://example.org/terms"),
        ("gis_parcels", "listed_wrong_field", ""),
        (TWELFTH_KEY, "outside_marker", ""),
        (TWELFTH_KEY, "outside_original", "https://example.org/terms"),
    ],
)
def test_investment_terms_reader_uses_the_rule(
    monkeypatch: pytest.MonkeyPatch, key: str, make: str, expected: str
) -> None:
    from eii_custodian.publicdata import investment_evidence

    row = _reader_row(key)
    side = {
        "listed_private": _side,
        "listed_original": _original,
        "listed_wrong_field": lambda r: dict(
            _side(r), registry_licence_id="Invented drifted licence"
        ),
        "outside_marker": _private,
        "outside_original": _original,
    }[make](row)
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.registry.load_registry", lambda: (row,)
    )
    assert investment_evidence._registry_terms_url(side) == expected


# t6 (coverage-only): GUARD completeness.receipt_disagreement; each plant alone.
def test_t6_listed_private_receipt_plants_are_each_refused(tmp_path: Path) -> None:
    row = _row("gis_address")
    side = _side(row)
    assert c.receipt_disagreement(row, side) == ""
    for name, value, reason in (
        ("registry_licence_id", "Invented drifted licence", "registry_licence_id"),
        ("period_first", "2024-06", "period_first"),
        ("release_tables", ["invented_other_table"], "release_tables"),
    ):
        planted = dict(side)
        planted[name] = value
        assert (name, c.receipt_disagreement(row, planted)) == (name, reason)
    identity = _publish(tmp_path, row, side)
    snapshot = read_snapshot(tmp_path / row.key, identity)
    snapshot.path.write_bytes(b"X" + snapshot.path.read_bytes()[1:])
    with pytest.raises(SnapshotError) as caught:
        read_snapshot(tmp_path / row.key, identity)
    assert str(caught.value) == "snapshot_hash_mismatch"


# t4 (behaviour): every changed release copy keeps the base licence value.
# The base writes licence_id equal to the registry row's licence_id, so the base
# value for a row is row.licence_id; an unlisted key keeps its receipt value.
def _release_cases(tmp_path: Path):
    listed = _row("gis_land_price", slug="invented_slug")
    outside = _row("invented_outside_one", slug="invented_slug")
    return (
        ("listed", listed, _side(listed), listed.licence_id),
        ("outside", outside, _side(outside), outside.licence_id),
    )


def _released_values(tmp_path: Path, row, side: dict[str, object]) -> list[object]:
    from eii_custodian.publicdata import (
        building_inputs,
        investment_evidence,
        method_pin_rows,
        method_pin_supplier,
    )
    from eii_custodian.publicdata.assembly_adapters import Production
    from eii_custodian.publicdata.series import figures, section10

    cache = tmp_path / "cache"
    side = dict(side, terms_url="https://example.org/terms")
    identity = _publish(cache, row, side)
    snapshot = read_snapshot(cache / row.key, identity)
    receipt = dict(snapshot.sidecar)
    found: list[object] = []
    build = SimpleNamespace(
        receipts={row.key: receipt}, entries=(row,), selected={row.key: identity}
    )
    build.selection_reads = {row.key: (identity, snapshot.sha256)}
    found.append(method_pin_supplier._source_chain(build, row.key).licence)  # type: ignore[arg-type]
    found.append(section10._source(row, receipt).licence)
    found.append(section10._chain(row, receipt)["licence_id"])
    source = "sec_hr_ind"
    envelope = figures._envelope([source], {source: receipt})
    found.append(envelope["source_chain"][0]["licence_id"])  # type: ignore[index]
    found.append(building_inputs.fingerprint(snapshot, identity)["licence_id"])
    found.append(
        investment_evidence._snapshot_envelope(snapshot, "invented", "1").licence_id
    )
    found.append(
        investment_evidence._receipt_lineage(snapshot, "invented", "1")["licence_id"]
    )
    rows = method_pin_rows.source_lineage(build, (row.key,), "invented.method")  # type: ignore[arg-type]
    found.append(rows[0]["licence_id"])
    holder = SimpleNamespace(
        cache=cache, receipts={row.key: receipt}, held_phases={}, files={}
    )
    Production.record(holder, "invented", {"invented": True})  # type: ignore[arg-type]
    record = json.loads((cache / "assembly/invented.json").read_text())
    found.append(record["source_chain"][row.key]["licence_id"])
    return found


@pytest.mark.parametrize("case", ["listed", "outside"])
def test_t4_release_copies_keep_the_base_licence_value(
    tmp_path: Path, case: str
) -> None:
    for label, row, side, expected in _release_cases(tmp_path):
        if label != case:
            continue
        assert (side["licence_id"] == MARKER) == (label == "listed")
        assert _released_values(tmp_path, row, side) == [expected] * 9


def test_t4_pub64_chain_keeps_the_base_licence_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from custodian.tests.test_series_exact_regressions import pub64_rows

    from eii_custodian.publicdata.series import figures

    seen: dict[str, str] = {}
    original = figures.SourceChain

    def recording(**fields: Any):
        seen[str(fields["lineage_ref"]).split(":", 1)[0]] = fields["licence"]
        return original(**fields)

    monkeypatch.setattr(figures, "SourceChain", recording)
    receipts = {}
    expected = {}
    for index, source in enumerate(sorted(figures.R1_SOURCES)):
        key = "gis_rail" if index == 0 else source
        row = _row(key)
        side = dict(_side(row), source_id=source, slug="invented_slug")
        receipts[source] = side
        expected[source] = row.licence_id
    assert receipts[sorted(figures.R1_SOURCES)[0]]["licence_id"] == MARKER
    figures._pub64_checks(pub64_rows(), receipts)
    assert seen == expected


def test_t4_fc_register_lineage_keeps_the_receipt_licence(tmp_path: Path) -> None:
    from custodian.tests.test_fc_register import row as fc_row
    from custodian.tests.test_fc_register_inventory import selected

    from eii_custodian.publicdata.fc_register.names import contribution

    selected(tmp_path)
    found = contribution(tmp_path, fc_row())
    assert found.lineage["licence_id"] == fc_row().licence_id
