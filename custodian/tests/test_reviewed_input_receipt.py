"""The locally reviewed place checks are a distinct Public input (PUB-53)."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from datetime import date
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_release_spec_draft import (
    PLACE_PART,
    inverse_declarations,
    promote,
    setup,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from public_assembly_fixture import dump

from eii_custodian.publicdata import assembly_adapters as adapters
from eii_custodian.publicdata.places.review import (
    ACCEPTED_SOURCES,
    VERIFIED_COLUMNS,
    load_verified_places,
)
from eii_custodian.release import place_review, producer
from eii_custodian.release.spec_draft import draft

FRAME = "assembly/frame.json"
TABLE = "pub_place_verification"
KEY = "verified_places"
PLACES = ["places_ovt", PLACE_PART]
LISTING = dict(
    format="sidecar",
    receipt="reviewed_config/verified_places.meta.json",
    body="reviewed_config/verified_places.csv",
)
BLOB = (
    "https://github.com/albarami/economic-investment-intelligence/blob/"
    "8461307b783c61e0275a31b86bb3add065a578c0/"
)
DECLARATION = dict(
    key=KEY,
    source_id=KEY,
    kind="reviewed_config",
    publisher="Economic Investment Intelligence (project review)",
    title_en="Economic Investment Intelligence place verification register (PUB-53/PUB-54)",
    fetch_url=BLOB + "custodian/publicdata/review/verified_places.csv",
    licence_id="All rights reserved",
    licence_basis="dataset",
    terms_url=BLOB + "LICENSE",
    terms_words=(
        "No permission is granted to use, copy, modify or distribute this repository "
        "or any part of it without prior written permission from the copyright holder."
    ),
    terms_read_on="2026-12-22",
    retrieved_utc="2026-12-11T06:21:52Z",
    sha256="bea9110aa6d371b442a1f964391909e561db1b481905f6126869c9de064256c1",
    commit_allowed=False,
)


def _rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        known = frozenset(row["place_id"] for row in csv.DictReader(handle))
    origin, rows = load_verified_places(path, None, known, date(2026, 12, 22))
    assert origin == "committed"
    return [asdict(row) for row in rows]


@pytest.fixture
def review(tmp_path):
    path = tmp_path / "INVENTED-review.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(VERIFIED_COLUMNS)
        for i, basis in enumerate(sorted(ACCEPTED_SOURCES)):
            writer.writerow(
                [
                    f"INVENTED-place-{i}",
                    "2026-01-01",
                    "INVENTED-role",
                    f"https://invented.invalid/{i}",
                    "verified_open",
                    basis,
                ]
            )
    receipt = dict(DECLARATION, sha256=sha256(path.read_bytes()).hexdigest())
    with patch.dict(vars(place_review), PLACE_REVIEW_PATH=path, PLACE_REVIEW=receipt):
        yield path, receipt


def _pair(cache, body, receipt):
    digest = dump(cache / LISTING["receipt"], receipt)
    (cache / LISTING["body"]).write_bytes(body)
    return dict(
        format="sidecar",
        receipt=dict(path=LISTING["receipt"], sha256=digest),
        body=dict(path=LISTING["body"], sha256=sha256(body).hexdigest()),
    )


def _frame(cache, review, *, held=False):
    """Same stored bases, two forms of the frame's source declarations."""
    path, receipt = review
    _, listing = setup(cache)
    base = listing["INVENTED-source"]
    template = json.loads((cache / base["receipt"]).read_bytes())
    chain = {}
    for key in PLACES:
        entry = dict(template, key=key, source_id="places_ovt")
        name = key + ".json"
        dump(cache / name, entry)
        listing[key] = dict(base, receipt=name)
        chain[key] = entry
    if not held:
        _pair(cache, path.read_bytes(), receipt)
        fields = (*producer._SOURCE_FIELDS, "terms_words", "terms_read_on")
        chain[KEY] = {field: receipt[field] for field in fields}
    direct = {TABLE: list(chain)}
    frame = dict(
        method="public-assembly.frame",
        method_version="1",
        tables={TABLE: _rows(path)},
        source_chain=chain,
        table_sources=direct,
        source_tables=inverse_declarations(direct, chain),
    )
    dump(cache / FRAME, frame)
    return frame, listing


def _release(cache, review, *, held):
    frame, listing = _frame(cache, review, held=held)
    original = (cache / FRAME).read_bytes()
    phase = producer._phase(cache, "frame", {})
    if KEY in phase["source_chain"]:
        listing[KEY] = LISTING
    spec = draft(cache, listing)
    candidate = promote(cache)
    tables = {t["name"]: t["rows"] for t in candidate["tables"]}
    assert all(row["source_id"] == KEY for row in tables[TABLE])
    assert tables[TABLE] == [dict(row, source_id=KEY) for row in frame["tables"][TABLE]]
    assert spec["sources"][KEY]["body"]["sha256"] == review[1]["sha256"]
    assert (cache / FRAME).read_bytes() == original
    assert candidate["files"][FRAME] == sha256(original).hexdigest()
    assert phase["table_sources"][TABLE] == [*PLACES, KEY]
    assert phase["source_tables"][KEY] == [TABLE]
    assert phase["source_chain"][KEY]["sha256"] == review[1]["sha256"]
    sources = {row["source_id"]: row for row in tables["source_registry"]}
    assert sources[KEY]["kind"] == "reviewed_config"
    assert sources[KEY]["sha256"] == review[1]["sha256"]
    assert {
        row["source_id"] for row in tables["fact_lineage"] if row["table_name"] == TABLE
    } == {*PLACES, KEY}
    return tables, phase


def test_r1_review_is_the_row_source(tmp_path, review):
    _release(tmp_path, review, held=False)


@pytest.mark.parametrize(
    "basis", ["INVENTED-unknown", "", None, []], ids=["r2", "r3", "null", "list"]
)
def test_r2_r3_reject_bad_basis(tmp_path, review, basis):
    frame, _ = _frame(tmp_path, review)
    frame["tables"][TABLE][0]["source_id"] = basis
    dump(tmp_path / FRAME, frame)
    with pytest.raises(ValueError, match=r"^lineage_inputs_incomplete$"):
        producer._phase(tmp_path, "frame", {})


@pytest.mark.parametrize(
    "fault", ["missing", "direct", "inverse", "changed", "duplicate"]
)
def test_r4_no_repair_of_incomplete_review_binding(tmp_path, review, fault):
    frame, _ = _frame(tmp_path, review)
    if fault == "missing":
        del frame["source_chain"][KEY]
    elif fault == "direct":
        frame["table_sources"][TABLE].remove(KEY)
    elif fault == "inverse":
        frame["source_tables"][KEY].remove(TABLE)
    elif fault == "changed":
        frame["source_chain"][KEY]["terms_words"] = "INVENTED-other"
    else:
        frame["table_sources"][TABLE].append(KEY)
    dump(tmp_path / FRAME, frame)
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer._phase(tmp_path, "frame", {})


@pytest.mark.parametrize("fault", ["direct", "inverse", "missing_source", "duplicate"])
def test_r4_only_complete_legacy_bindings_may_be_extended(tmp_path, review, fault):
    frame, _ = _frame(tmp_path, review, held=True)
    if fault == "direct":
        frame["table_sources"][TABLE].remove(PLACE_PART)
    elif fault == "inverse":
        frame["source_tables"][PLACE_PART].remove(TABLE)
    elif fault == "missing_source":
        del frame["source_chain"][PLACE_PART]
    else:
        frame["source_tables"][PLACE_PART].append(TABLE)
    dump(tmp_path / FRAME, frame)
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer._phase(tmp_path, "frame", {})


def test_r5_explicit_other_table_key_cannot_supply_the_review(tmp_path, review):
    frame, _ = _frame(tmp_path, review)
    frame["tables"][TABLE][0]["source_key"] = PLACES[0]
    dump(tmp_path / FRAME, frame)
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$") as caught:
        producer._phase(tmp_path, "frame", {})
    assert caught.traceback[-1].name == "_source_key"


def _record(cache, rows):
    build = context(cache)
    build.receipts = {key: {"source_id": "places_ovt"} for key in PLACES}
    build.table(TABLE, rows, PLACES)
    build.record("frame", {"tables": build.tables})
    # Local review inputs never become undeclared fetch inventory.
    assert set(build.receipts) == set(build.source_tables) == set(PLACES)
    return json.loads((cache / FRAME).read_bytes())


def test_r6_assembly_pin_and_receipt_body(tmp_path, review):
    path, receipt = review
    rows = _rows(path)
    body = path.read_bytes()
    path.write_bytes(body + b"\n")
    with pytest.raises(adapters.AssemblyError, match=r"^assembly_input_refused$"):
        _record(tmp_path, rows)
    assert not (tmp_path / FRAME).exists()
    assert not (tmp_path / LISTING["body"]).exists()
    ref = _pair(tmp_path, path.read_bytes(), receipt)
    with pytest.raises(ValueError, match=r"^producer_receipt_body_hash_mismatch$"):
        producer._source(tmp_path, KEY, ref, {})


def test_r6_held_also_requires_committed_pin(tmp_path, review):
    _frame(tmp_path, review, held=True)
    review[0].write_bytes(review[0].read_bytes() + b"\n")
    with pytest.raises(adapters.AssemblyError, match=r"^assembly_input_refused$"):
        producer._phase(tmp_path, "frame", {})


def test_r6_changed_staged_pair_is_never_replaced(tmp_path, review):
    path, receipt = review
    _pair(tmp_path, path.read_bytes(), dict(receipt, publisher="INVENTED-changed"))
    saved = (tmp_path / LISTING["receipt"]).read_bytes()
    with pytest.raises(adapters.AssemblyError, match=r"^assembly_output_invalid$"):
        _record(tmp_path, _rows(path))
    assert (tmp_path / LISTING["receipt"]).read_bytes() == saved


def test_r7_committed_review_parity(tmp_path):
    path = Path("custodian/publicdata/review/verified_places.csv")
    rows = _rows(path)
    assert len(rows) == 35
    frame = _record(tmp_path, rows)
    assert frame["tables"][TABLE] == rows
    assert frame["table_sources"][TABLE] == [*PLACES, KEY]
    assert frame["source_tables"][KEY] == [TABLE]
    assert (tmp_path / LISTING["body"]).read_bytes() == path.read_bytes()
    assert json.loads((tmp_path / LISTING["receipt"]).read_bytes()) == DECLARATION
    released = producer._phase(tmp_path, "frame", {})["tables"][TABLE]
    assert len(released) == len(rows)
    assert all(
        after == dict(before, source_id=KEY)
        for before, after in zip(rows, released, strict=True)
    )


def test_r8_held_matches_fresh(tmp_path, review):
    held = _release(tmp_path / "held", review, held=True)
    assert held == _release(tmp_path / "fresh", review, held=False)


def test_r8_draft_from_held_direct_only_frame(tmp_path, review):
    frame, listing = _frame(tmp_path, review, held=True)
    del frame["source_tables"]
    digest = dump(tmp_path / FRAME, frame)
    draft(tmp_path, {**listing, KEY: LISTING})
    candidate = promote(tmp_path)
    assert candidate["files"][FRAME] == digest
    assert sha256((tmp_path / FRAME).read_bytes()).hexdigest() == digest


@pytest.mark.parametrize(
    "field",
    [
        "place_id",
        "check_date",
        "reviewer_role",
        "verification_link",
        "status",
        "source_id",
        "extra",
        "missing",
    ],
)
def test_r9_held_rows_must_match(tmp_path, review, field):
    frame, _ = _frame(tmp_path, review, held=True)
    rows = frame["tables"][TABLE]
    if field == "extra":
        rows.append(rows[0])
    elif field == "missing":
        rows.pop()
    elif field == "source_id":
        rows[0][field] = rows[1][field]
    else:
        rows[0][field] += "-INVENTED-change"
    dump(tmp_path / FRAME, frame)
    with pytest.raises(ValueError, match=r"^lineage_table_mismatch$"):
        producer._phase(tmp_path, "frame", {})
    assert not (tmp_path / LISTING["receipt"]).exists()


@pytest.mark.parametrize(
    "field", [*DECLARATION, "other_key", "extra", "missing", "integer_flag"]
)
def test_r10_review_declaration_is_exact(tmp_path, review, field):
    path, receipt = review
    key = KEY
    changed = dict(receipt)
    body = path.read_bytes()
    if field == "sha256":
        body += b"\n"  # Reseal the reference and receipt around the same wrong bytes.
    if field == "other_key":
        key = changed["key"] = "INVENTED-other"
    elif field == "missing":
        del changed["terms_url"]
    else:
        changed.update(
            {
                "kind": {"kind": "public_document"},
                "commit_allowed": {"commit_allowed": True},
                "integer_flag": {"commit_allowed": 0},
                "retrieved_utc": {"retrieved_utc": "2026-01-01T00:00:00Z"},
                "terms_read_on": {"terms_read_on": "2026-01-01"},
                "sha256": {"sha256": sha256(body).hexdigest()},
                "fetch_url": {"fetch_url": "https://invented.invalid/elsewhere"},
            }.get(field, {field: "INVENTED-change"})
        )
    ref = _pair(tmp_path, body, changed)
    with pytest.raises(ValueError, match=r"^source_link_mismatch$"):
        producer._source(tmp_path, key, ref, {})


# File-backed examples retain isolation but cannot bound shared-runner I/O time.
@settings(deadline=None)
@given(st.text(max_size=64).map("INVENTED-".__add__))
def test_r10_no_alternate_key_for_reviewed_config(tmp_path_factory, key):
    cache = tmp_path_factory.mktemp("INVENTED")
    body = b"INVENTED"
    receipt = dict(DECLARATION, key=key, source_id=key, sha256=sha256(body).hexdigest())
    ref = _pair(cache, body, receipt)
    with pytest.raises(ValueError, match=r"^source_link_mismatch$"):
        producer._source(cache, key, ref, {})
