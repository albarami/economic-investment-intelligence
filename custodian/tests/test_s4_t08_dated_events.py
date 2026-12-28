"""Invented S4-T08 producer cases for pub_dated_event; no live source values."""

from __future__ import annotations

import hashlib
import html
import json
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from custodian.tests.test_production_adapters import context
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_reports import draw_tables, observed_periods
from eii_custodian.publicdata.assembly_sources import PACK_IDENTITIES
from eii_custodian.publicdata.fetch.page_records import (
    PageError,
    fetch_page,
    load_declaration,
    selected_page,
    validate_claim,
)
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    publish_snapshot,
    read_snapshot,
)
from eii_custodian.publicdata.fetch.transport import Response

V_KEY = "events_visit_qatar"
Q_KEY = "events_qncc"
V_STAMP = "2040-05-03T08:00:00Z"
Q_STAMP = "2040-05-07T09:00:00Z"
V_LATER = "2040-05-09T10:00:00Z"
COLUMNS = (
    "source_key",
    "title",
    "location",
    "start",
    "end",
    "page_sha256",
    "as_of",
    "retrieved_utc",
    "source_period_first",
    "source_period_last",
)
MAX_BYTES = 65536


def _need():
    from eii_custodian.publicdata.dated_events import (
        EVENT_TABLES,
        dated_event_rows,
        emit_table,
    )

    return dated_event_rows, EVENT_TABLES, emit_table


def _schema(kind="string", **kwargs):
    return dict(kind=kind, nullable=False, optional=False, **kwargs)


def _v_record(**changes):
    row = {
        "summary": "SYN summary",
        "description": "SYN description",
        "name": "SYN Ember 91",
        "uuid": "SYN-uuid-v",
        "path": "/syn-ember",
        "title": "SYN Ember 91",
        "color": "SYN-blue",
        "location": "SYN Reed",
        "icsUrl": "https://visitqatar.com/syn.ics",
        "contentFragmentType": "SYN-event",
        "category": ["SYN-cat"],
        "categories": ["SYN-cat"],
        "startDate": {
            "day": "01",
            "monthAndYear": "June 2040",
            "iso": "2040-06-01T16:00:00+03:00",
        },
        "endDate": {
            "day": "01",
            "monthAndYear": "June 2040",
            "iso": "2040-06-01T18:00:00+03:00",
        },
        "image": {
            "src": "/syn.png",
            "srcset": "/syn.png",
            "imagePath": "/syn.png",
            "alt": "SYN",
        },
        "linkToDetailPage": {
            "path": "/syn-ember",
            "url": "https://visitqatar.com/syn-ember",
            "target": "_self",
            "sanitizedLabel": "SYN",
            "openNewTab": False,
            "onlyMobile": False,
            "active": True,
            "sectionActive": False,
            "empty": False,
        },
        "linkToDirections": {
            "url": "https://visitqatar.com/syn-dir",
            "target": "_self",
            "sanitizedLabel": "SYN",
            "openNewTab": False,
            "onlyMobile": False,
            "active": True,
            "sectionActive": False,
            "empty": False,
        },
        "soldOut": False,
        "free": True,
    }
    row.update(changes)
    return row


def _q_record(**changes):
    row = {
        "id": "SYN-q-1",
        "title": "SYN Orbit 82",
        "location": {"name": "SYN Kite"},
        "scheduling": {"config": {"startDate": "2040-06-02", "endDate": "2040-06-04"}},
    }
    row.update(changes)
    return row


def _q_schema():
    return _schema(
        "object",
        fields={
            "id": _schema(),
            "title": _schema(),
            "location": _schema("object", fields={"name": _schema()}),
            "scheduling": _schema(
                "object",
                fields={
                    "config": _schema(
                        "object",
                        fields={"startDate": _schema(), "endDate": _schema()},
                    )
                },
            ),
        },
    )


def _active_decl(source: str) -> dict:
    row = deepcopy(load_declaration(source))
    row["hold"] = None
    row["max_bytes"] = MAX_BYTES
    if source == Q_KEY:
        row["shape"]["record_schema"] = _q_schema()
    return row


def _entry(source: str, *, active: bool = True, terms: bool = True):
    row = next(item for item in load_registry() if item.key == source)
    if not active:
        return row
    return replace(
        row,
        skip_reason="",
        release_tables=("pub_dated_event",),
        terms_url=row.terms_url if terms else "",
    )


def _v_html(records: list[dict] | None = None) -> bytes:
    payload = json.dumps(records if records is not None else [_v_record()])
    one = (
        '<vq-event-listing :events="'
        + html.escape(payload, quote=True)
        + '"></vq-event-listing>'
    )
    return (one + one).encode()


def _q_html(records: list[dict] | None = None) -> bytes:
    obj = {
        "appsWarmupData": {
            "140603ad-af8d-84a5-2c80-a0f60cb47351": {
                "widgetcomp-ldh3ilu2": {
                    "events": {
                        "events": records if records is not None else [_q_record()],
                        "hasMore": False,
                    }
                }
            }
        }
    }
    return (
        '<script id="wix-warmup-data" type="application/json">'
        + json.dumps(obj)
        + "</script>"
    ).encode()


def _transport(pages: dict[str, bytes]):
    def send(url: str) -> Response:
        body = pages[url]
        return Response(url, body, (), body_sha256=sha256_hex(body))

    return send


def _pages(entry, calendar: bytes, terms: bytes | None) -> dict[str, bytes]:
    pages = {entry.url: calendar}
    if entry.terms_url:
        pages[entry.terms_url] = (
            terms or b"<html>SYN terms " + entry.key.encode() + b"</html>"
        )
    return pages


def _publish(cache: Path, entry, declaration, calendar: bytes, stamp: str, terms=None):
    return fetch_page(
        entry,
        _transport(_pages(entry, calendar, terms)),
        cache,
        lambda: stamp,
        lambda _: None,
        declaration=declaration,
    )


def _pin(cache: Path, mapping: dict[str, str]) -> None:
    (cache / "snapshot_pins.json").write_text(json.dumps(mapping), encoding="utf-8")


def _pair(cache: Path, entry) -> tuple[str, str]:
    parsed = selected_page(cache, entry)
    identity = parsed.receipt_path.name.removesuffix(".meta.json")
    return identity, parsed.sha256


def _html_hash(cache: Path, key: str) -> str:
    parsed = json.loads(selected_page(cache, _entry(key)).body)
    identity = parsed["inputs"][0]["identity"]
    body = read_snapshot(cache / key / "inputs" / "input-0", identity).body
    return hashlib.sha256(body).hexdigest()


def _expected_row(
    key: str, title: str, location: str, start: str, end: str, stamp: str, page: str
):
    return {
        "source_key": key,
        "title": title,
        "location": location,
        "start": start,
        "end": end,
        "page_sha256": page,
        "as_of": stamp[:10],
        "retrieved_utc": stamp,
        "source_period_first": start,
        "source_period_last": end,
    }


def _ready(
    cache: Path,
    monkeypatch,
    *,
    v_html=None,
    q_html=None,
    v_stamp=V_STAMP,
    q_stamp=Q_STAMP,
):
    dated_event_rows, _, _ = _need()
    decls = {V_KEY: _active_decl(V_KEY), Q_KEY: _active_decl(Q_KEY)}
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_declaration",
        lambda source, path=None: decls[source],
    )
    v_entry, q_entry = _entry(V_KEY), _entry(Q_KEY)
    v_snap = _publish(cache, v_entry, decls[V_KEY], v_html or _v_html(), v_stamp)
    q_snap = _publish(cache, q_entry, decls[Q_KEY], q_html or _q_html(), q_stamp)
    _pin(cache, {V_KEY: v_snap.sha256, Q_KEY: q_snap.sha256})
    return dated_event_rows, decls, v_entry, q_entry


def _rewrite(cache: Path, entry, mutate, *, raw: bytes | None = None) -> str:
    parsed = selected_page(cache, entry)
    payload = json.loads(parsed.body)
    mutate(payload)
    body = raw if raw is not None else json.dumps(payload, sort_keys=True).encode()
    side = dict(parsed.sidecar, sha256=sha256_hex(body), bytes=len(body))
    if raw is None:
        side["inputs"] = payload["inputs"]
    published = publish_snapshot(cache / entry.key, "json", body, side)
    pins = json.loads((cache / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[entry.key] = published.sha256
    _pin(cache, pins)
    identity = published.receipt_path.name.removesuffix(".meta.json")
    return identity, published.sha256


def _rewrite_receipt(folder: Path, identity: str, mutate) -> None:
    snap = read_snapshot(folder, identity)
    side = dict(snap.sidecar)
    mutate(side)
    receipt_body = (json.dumps(side, sort_keys=True, ensure_ascii=True) + "\n").encode()
    snap.receipt_path.write_bytes(receipt_body)
    index_path = folder / "index" / (identity + ".json")
    row = json.loads(index_path.read_text(encoding="utf-8"))
    row.update(side)
    row["receipt_sha256"] = hashlib.sha256(receipt_body).hexdigest()
    index_path.write_bytes(
        (json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n").encode()
    )


def _emit(tmp_path, entries):
    _, _, emit_table = _need()
    build = context(tmp_path, entries)
    build.reviewed_selections()
    emit_table(build)
    return build


def test_A01_selected_pair(tmp_path, monkeypatch):
    dated, _, v_entry, q_entry = _ready(tmp_path, monkeypatch)
    later = _publish(
        tmp_path,
        v_entry,
        _active_decl(V_KEY),
        _v_html([_v_record(title="SYN Late")]),
        V_LATER,
        terms=b"<html>SYN terms later</html>",
    )
    assert later.sha256 != _pair(tmp_path, v_entry)[0]
    rows = [
        *dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry)),
        *dated(tmp_path, q_entry, expected=_pair(tmp_path, q_entry)),
    ]
    hv, hq = _html_hash(tmp_path, V_KEY), _html_hash(tmp_path, Q_KEY)
    assert hv != hq
    assert [set(row) for row in rows] == [set(COLUMNS), set(COLUMNS)]
    assert rows == [
        _expected_row(
            V_KEY,
            "SYN Ember 91",
            "SYN Reed",
            "2040-06-01T16:00:00+03:00",
            "2040-06-01T18:00:00+03:00",
            V_STAMP,
            hv,
        ),
        _expected_row(
            Q_KEY, "SYN Orbit 82", "SYN Kite", "2040-06-02", "2040-06-04", Q_STAMP, hq
        ),
    ]


def test_A02_same_html(tmp_path, monkeypatch):
    dated, decls, v_entry, _ = _ready(tmp_path, monkeypatch)
    first = _html_hash(tmp_path, V_KEY)
    again = _publish(tmp_path, v_entry, decls[V_KEY], _v_html(), V_LATER)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[V_KEY] = again.sha256
    _pin(tmp_path, pins)
    rows = dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))
    assert rows
    row = rows[0]
    assert (row["page_sha256"], row["as_of"], row["retrieved_utc"]) == (
        first,
        "2040-05-09",
        V_LATER,
    )


def test_A03_no_pin(tmp_path, monkeypatch):
    dated, _, _, q_entry = _ready(tmp_path, monkeypatch)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    del pins[Q_KEY]
    _pin(tmp_path, pins)
    with pytest.raises(PageError, match=r"^snapshot_selection_invalid$"):
        dated(tmp_path, q_entry, expected=("missing", "missing"))


def test_A04_binding(tmp_path, monkeypatch):
    dated, _, v_entry, q_entry = _ready(tmp_path, monkeypatch)
    other = _pair(tmp_path, q_entry)[0]
    body = _pair(tmp_path, v_entry)[1]
    with pytest.raises(PageError, match=r"^snapshot_selection_invalid$"):
        dated(tmp_path, v_entry, expected=(other, body))


def test_A05_as_of(tmp_path, monkeypatch):
    dated, _, _, q_entry = _ready(tmp_path, monkeypatch)
    _rewrite(tmp_path, q_entry, lambda payload: payload.update(as_of="2040-05-08"))
    with pytest.raises(PageError, match=r"^snapshot_date_missing$"):
        dated(tmp_path, q_entry, expected=("x", "y"))


def test_A06_missing_as_of(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def drop(payload):
        payload.pop("as_of")

    _rewrite(tmp_path, v_entry, drop)
    with pytest.raises(PageError, match=r"^snapshot_date_missing$"):
        dated(tmp_path, v_entry, expected=("x", "y"))


def test_A07_tamper(tmp_path, monkeypatch):
    dated, _, _, q_entry = _ready(tmp_path, monkeypatch)
    parsed = json.loads(selected_page(tmp_path, q_entry).body)
    folder = tmp_path / Q_KEY / "inputs" / "input-0"
    snap = read_snapshot(folder, parsed["inputs"][0]["identity"])
    expected = _pair(tmp_path, q_entry)
    snap.path.write_bytes(bytes([snap.body[0] ^ 1]) + snap.body[1:])
    with pytest.raises(SnapshotError, match="snapshot_hash_mismatch"):
        dated(tmp_path, q_entry, expected=expected)


def test_A08_receipt(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite(
        tmp_path,
        v_entry,
        lambda payload: payload.update(retrieved_utc="2040-05-03T09:00:00Z"),
    )
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_A09_role(tmp_path, monkeypatch):
    dated, decls, _, _ = _ready(tmp_path, monkeypatch)
    q_entry = _entry(Q_KEY, terms=False)
    snap = _publish(tmp_path, q_entry, decls[Q_KEY], _q_html(), Q_STAMP)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[Q_KEY] = snap.sha256
    _pin(tmp_path, pins)
    terms = next(item.terms_url for item in load_registry() if item.key == Q_KEY)

    def retarget(payload):
        payload["inputs"][0]["url"] = terms

    _rewrite(tmp_path, q_entry, retarget)
    folder = tmp_path / Q_KEY / "inputs" / "input-0"
    parsed = json.loads(selected_page(tmp_path, q_entry).body)
    _rewrite_receipt(
        folder,
        parsed["inputs"][0]["identity"],
        lambda side: side.update(fetch_url=terms),
    )
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, q_entry, expected=_pair(tmp_path, q_entry))


def test_A10_shape(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    parsed = selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    encoded = json.dumps(payload, sort_keys=True)
    duplicated = encoded.replace(
        '"rows": ',
        '"rows": ' + json.dumps(payload["rows"]) + ', "rows": ',
        1,
    )
    _rewrite(tmp_path, v_entry, lambda payload: None, raw=duplicated.encode())
    with pytest.raises(PageError, match=r"^schema_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


@pytest.mark.parametrize(
    "start",
    [None, "", 7, "2040-Q2", "2040-02-31", "OMIT"],
)
def test_A11_start(tmp_path, monkeypatch, start):
    dated, _, _, q_entry = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        if start == "OMIT":
            payload["rows"][0].pop("start", None)
        else:
            payload["rows"][0]["start"] = start

    _rewrite(tmp_path, q_entry, mutate)
    with pytest.raises(PageError, match=r"^event_start_invalid$"):
        dated(tmp_path, q_entry, expected=_pair(tmp_path, q_entry))


@pytest.mark.parametrize("end", ["2040-06-02", "SYN-invalid"])
def test_A12_end(tmp_path, monkeypatch, end):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite(tmp_path, v_entry, lambda payload: payload["rows"][0].update(end=end))
    with pytest.raises(PageError, match=r"^event_end_invalid$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_A13_reverse(tmp_path, monkeypatch):
    dated, decls, v_entry, _ = _ready(tmp_path, monkeypatch)
    record = _v_record()
    record["endDate"]["iso"] = "2040-06-01T15:59:00+03:00"
    snap = _publish(tmp_path, v_entry, decls[V_KEY], _v_html([record]), V_STAMP)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[V_KEY] = snap.sha256
    _pin(tmp_path, pins)
    with pytest.raises(PageError, match=r"^event_end_before_start$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


@settings(deadline=None)
@given(
    start=st.dates(min_value=date(2040, 1, 1), max_value=date(2040, 12, 29)),
    span=st.integers(min_value=0, max_value=2),
)
def test_A14_boundaries(tmp_path_factory, start, span):
    dated, _, _ = _need()
    tmp_path = tmp_path_factory.mktemp("a14")
    monkeypatch = pytest.MonkeyPatch()
    try:
        end = start + timedelta(days=span)
        record = _q_record()
        record["scheduling"]["config"]["startDate"] = start.isoformat()
        record["scheduling"]["config"]["endDate"] = end.isoformat()
        dated_rows, decls, _, q_entry = _ready(
            tmp_path, monkeypatch, q_html=_q_html([record])
        )
        produced = dated_rows(tmp_path, q_entry, expected=_pair(tmp_path, q_entry))
        assert produced
        row = produced[0]
        assert row["start"] == start.isoformat() and row["end"] == end.isoformat()
        leap = _q_record()
        leap["scheduling"]["config"]["startDate"] = "2040-02-29"
        leap["scheduling"]["config"]["endDate"] = "2040-02-29"
        snap = _publish(tmp_path, q_entry, decls[Q_KEY], _q_html([leap]), Q_STAMP)
        pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
        pins[Q_KEY] = snap.sha256
        _pin(tmp_path, pins)
        leap_rows = dated(tmp_path, q_entry, expected=_pair(tmp_path, q_entry))
        assert leap_rows
        leap_row = leap_rows[0]
        assert leap_row["start"] == "2040-02-29"
        assert leap_row["end"] == "2040-02-29"
    finally:
        monkeypatch.undo()


def test_A15_replay(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def rename(payload):
        payload["rows"][0]["title"] = "SYN Other"

    _rewrite(tmp_path, v_entry, rename)
    with pytest.raises(PageError, match=r"^event_rows_mismatch$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_A16_period(tmp_path, monkeypatch):
    dated, _, _, q_entry = _ready(tmp_path, monkeypatch)

    def bounds(payload):
        payload["period_last"] = "2040-06-05"

    parsed = selected_page(tmp_path, q_entry)
    payload = json.loads(parsed.body)
    bounds(payload)
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(
        parsed.sidecar,
        sha256=sha256_hex(body),
        bytes=len(body),
        period_last="2040-06-05",
    )
    published = publish_snapshot(tmp_path / q_entry.key, "json", body, side)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[Q_KEY] = published.sha256
    _pin(tmp_path, pins)
    with pytest.raises(PageError, match=r"^event_period_mismatch$"):
        dated(tmp_path, q_entry, expected=_pair(tmp_path, q_entry))


def test_A17_holds(tmp_path, monkeypatch):
    dated, decls, v_entry, q_entry = _ready(tmp_path, monkeypatch)
    monkeypatch.undo()
    held_v = _active_decl(V_KEY)
    held_v["hold"] = "acquisition_bound_unconfirmed"
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_declaration",
        lambda source, path=None: (
            held_v if source == V_KEY else load_declaration(source)
        ),
    )
    with pytest.raises(PageError, match=r"^acquisition_bound_unconfirmed$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))
    with pytest.raises(PageError, match=r"^schema_evidence_pending$"):
        dated(tmp_path, q_entry, expected=_pair(tmp_path, q_entry))
    assert decls[V_KEY]["hold"] is None


def test_A18_claims(tmp_path, monkeypatch):
    dated, _, v_entry, q_entry = _ready(tmp_path, monkeypatch)
    with pytest.raises(PageError, match=r"^unsupported_source_claim$"):
        validate_claim(V_KEY, "complete_events")
    with pytest.raises(PageError, match=r"^unsupported_source_claim$"):
        validate_claim(Q_KEY, "close_N4")
    rows = [
        *dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry)),
        *dated(tmp_path, q_entry, expected=_pair(tmp_path, q_entry)),
    ]
    assert [row["source_key"] for row in rows] == [V_KEY, Q_KEY]


def test_A19_registry():
    _, tables, _ = _need()
    rows = {row.key: row for row in load_registry()}
    assert rows[V_KEY].release_tables == ("pub_dated_event",)
    assert rows[Q_KEY].release_tables == ()
    assert PACK_IDENTITIES[V_KEY] == ()
    assert PACK_IDENTITIES[Q_KEY] == ()
    assert tables[V_KEY] == ("pub_dated_event",)
    from custodian.tests.test_citation_page_not_served import (
        test_only_this_row_changes_and_only_by_the_word_and_its_note,
    )

    test_only_this_row_changes_and_only_by_the_word_and_its_note()


def test_A20_inactive(tmp_path, monkeypatch):
    _need()
    decls = {V_KEY: _active_decl(V_KEY), Q_KEY: _active_decl(Q_KEY)}
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_declaration",
        lambda source, path=None: decls[source],
    )
    v_entry, q_entry = _entry(V_KEY), _entry(Q_KEY)
    v_snap = _publish(tmp_path, v_entry, decls[V_KEY], _v_html(), V_STAMP)
    q_snap = _publish(tmp_path, q_entry, decls[Q_KEY], _q_html(), Q_STAMP)
    _pin(tmp_path, {V_KEY: v_snap.sha256, Q_KEY: q_snap.sha256})
    held = (_entry(V_KEY, active=False), _entry(Q_KEY, active=False))
    build = _emit(tmp_path, held)
    assert "pub_dated_event" not in build.tables
    assert V_KEY not in build.source_tables and Q_KEY not in build.source_tables
    assert held[0].skip_reason == "event_copy_unselected"
    assert held[1].skip_reason == "schema_evidence_pending"


def test_A21_partial(tmp_path, monkeypatch):
    _, _, emit_table = _need()
    decls = {V_KEY: _active_decl(V_KEY), Q_KEY: _active_decl(Q_KEY)}
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_declaration",
        lambda source, path=None: decls[source],
    )
    v_entry = _entry(V_KEY)
    q_held = _entry(Q_KEY, active=False)
    v_snap = _publish(tmp_path, v_entry, decls[V_KEY], _v_html(), V_STAMP)
    q_snap = _publish(tmp_path, _entry(Q_KEY), decls[Q_KEY], _q_html(), Q_STAMP)
    _pin(tmp_path, {V_KEY: v_snap.sha256, Q_KEY: q_snap.sha256})
    build = context(tmp_path, (v_entry, q_held))
    build.reviewed_selections()
    emit_table(build)
    assert [row["source_key"] for row in build.tables["pub_dated_event"]] == [V_KEY]
    assert build.table_sources["pub_dated_event"] == {V_KEY}
    assert Q_KEY not in build.source_tables


def test_A22_assembly(tmp_path, monkeypatch):
    _ready(tmp_path, monkeypatch)
    entries = (_entry(V_KEY), _entry(Q_KEY))
    build = _emit(tmp_path, entries)
    rows = build.tables["pub_dated_event"]
    assert len(rows) == 2
    assert {row["source_key"] for row in rows} == {V_KEY, Q_KEY}
    assert build.table_sources["pub_dated_event"] == {V_KEY, Q_KEY}
    assert build.source_tables[V_KEY] == ["pub_dated_event"]
    assert build.source_tables[Q_KEY] == ["pub_dated_event"]
    stored = json.loads(
        (tmp_path / "assembly" / "reviewed_selections.json").read_text(encoding="utf-8")
    )
    assert "pub_dated_event" in stored["tables"]
    assert stored["tables"]["pub_dated_event"] == rows
    assert stored["dated_event_method"] == "dated_event_rows@v1"
    assert stored["dated_event_writer"] == "page_acquire.fetch@v2"


def test_A23_observed(tmp_path, monkeypatch):
    first = _v_record()
    second = _v_record()
    second["title"] = "SYN Ember 92"
    second["endDate"]["iso"] = "2040-06-03T18:00:00+03:00"
    _ready(tmp_path, monkeypatch, v_html=_v_html([first, second]))
    build = _emit(tmp_path, (_entry(V_KEY), _entry(Q_KEY)))
    periods = observed_periods(build)
    assert V_KEY in periods and Q_KEY in periods
    assert periods[V_KEY] == (
        "2040-06-01T16:00:00+03:00",
        "2040-06-03T18:00:00+03:00",
    )
    assert periods[Q_KEY] == ("2040-06-02", "2040-06-04")


def test_A24_opaque(tmp_path, monkeypatch):
    record = _q_record()
    record["location"]["name"] = "73"
    _ready(tmp_path, monkeypatch, q_html=_q_html([record]))
    build = _emit(tmp_path, (_entry(V_KEY), _entry(Q_KEY)))
    figures = draw_tables(build)["pub_dated_event"]()
    assert list(figures) == []
    q_row = next(
        row for row in build.tables["pub_dated_event"] if row["source_key"] == Q_KEY
    )
    assert q_row["location"] == "73"


def test_A25_empty(tmp_path, monkeypatch):
    _ready(tmp_path, monkeypatch, v_html=_v_html([]), q_html=_q_html([]))
    build = _emit(tmp_path, (_entry(V_KEY), _entry(Q_KEY)))
    assert build.tables["pub_dated_event"] == []
    assert build.table_sources["pub_dated_event"] == {V_KEY, Q_KEY}


def test_A26_pinned_history(tmp_path, monkeypatch):
    dated, decls, v_entry, _ = _ready(tmp_path, monkeypatch)
    earlier = selected_page(tmp_path, v_entry).sha256
    _publish(
        tmp_path,
        v_entry,
        decls[V_KEY],
        _v_html([_v_record(title="SYN Late")]),
        V_LATER,
    )
    rows = dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))
    assert rows
    assert selected_page(tmp_path, v_entry).sha256 == earlier
    assert rows[0]["title"] == "SYN Ember 91"


def test_A27_immutable(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    parsed = selected_page(tmp_path, v_entry)
    identity = parsed.receipt_path.name.removesuffix(".meta.json")
    changed = parsed.body + b" "
    side = dict(parsed.sidecar, sha256=sha256_hex(changed), bytes=len(changed))
    with pytest.raises(SnapshotError, match="snapshot_conflict"):
        publish_snapshot(
            tmp_path / V_KEY,
            "json",
            changed,
            side,
            identity=identity,
        )
    assert read_snapshot(tmp_path / V_KEY, identity).body == parsed.body
    rows = dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))
    assert rows
    assert rows[0]["title"] == "SYN Ember 91"


def test_A28_wrong_source(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    wrong = replace(v_entry, source_id=Q_KEY)
    with pytest.raises(PageError, match=r"^schema_missing$"):
        dated(tmp_path, wrong, expected=_pair(tmp_path, v_entry))


def test_C1_dated_event_transform_positive():
    from eii_custodian.release.producer import dated_event_transform

    data = {
        "dated_event_method": "dated_event_rows@v1",
        "dated_event_writer": "page_acquire.fetch@v2",
    }
    assert dated_event_transform(data) == (
        "eii_custodian.publicdata.dated_events.dated_event_rows@v1"
    )


def test_C1_wrong_method_refused():
    from eii_custodian.release.producer import dated_event_transform

    data = {
        "dated_event_method": "dated_event_rows@v0",
        "dated_event_writer": "page_acquire.fetch@v2",
    }
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        dated_event_transform(data)


def test_N_envelope_version(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite(tmp_path, v_entry, lambda payload: payload.update(completeness="complete"))
    with pytest.raises(PageError, match=r"^schema_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_sidecar_retrieved(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    parsed = selected_page(tmp_path, v_entry)
    identity = parsed.receipt_path.name.removesuffix(".meta.json")
    _rewrite_receipt(
        tmp_path / V_KEY,
        identity,
        lambda side: side.update(retrieved_utc="2040-05-03T09:00:00Z"),
    )
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_calendar_key(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        payload["inputs"][0]["key"] = "inputs/input-9"

    parsed = selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    mutate(payload)
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(parsed.sidecar, sha256=sha256_hex(body), bytes=len(body))
    side["inputs"] = payload["inputs"]
    published = publish_snapshot(tmp_path / v_entry.key, "json", body, side)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[V_KEY] = published.sha256
    _pin(tmp_path, pins)
    expected = (
        published.sha256,
        published.sha256,
    )
    identity = published.receipt_path.name.removesuffix(".meta.json")
    expected = (identity, published.sha256)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_stale_period(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    stale = replace(v_entry, period_last="2040-12-31")
    with pytest.raises(PageError, match=r"^stale_period$"):
        dated(tmp_path, stale, expected=_pair(tmp_path, v_entry))


def test_N_row_count(tmp_path, monkeypatch):
    dated, decls, v_entry, _ = _ready(tmp_path, monkeypatch)
    decls[V_KEY]["bounds_basis"] = "observed"
    bounded = replace(v_entry, row_count_min=2, row_count_max=2)
    with pytest.raises(PageError, match=r"^row_count$"):
        dated(tmp_path, bounded, expected=_pair(tmp_path, v_entry))


def test_N_lineage_missing(tmp_path, monkeypatch):
    _, _, emit_table = _need()
    _ready(tmp_path, monkeypatch)
    build = context(tmp_path, (_entry(V_KEY), _entry(Q_KEY)))
    build.reviewed_selections()
    build.selection_reads.clear()
    with pytest.raises(AssemblyError, match=r"^assembly_lineage_missing$"):
        emit_table(build)


def test_N_wrong_writer_refused():
    from eii_custodian.release.producer import dated_event_transform

    data = {
        "dated_event_method": "dated_event_rows@v1",
        "dated_event_writer": "page_acquire.fetch@v1",
    }
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        dated_event_transform(data)


def test_N_parse_licence(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, v_entry)
    parsed = json.loads(selected_page(tmp_path, v_entry).body)
    folder = tmp_path / V_KEY / "inputs" / "input-0"
    identity = parsed["inputs"][0]["identity"]
    _rewrite_receipt(folder, identity, lambda side: side.pop("licence_basis"))
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_inputs_missing(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def drop(payload):
        payload["inputs"] = []

    parsed = selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    drop(payload)
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(parsed.sidecar, sha256=sha256_hex(body), bytes=len(body), inputs=[])
    published = publish_snapshot(tmp_path / v_entry.key, "json", body, side)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[V_KEY] = published.sha256
    _pin(tmp_path, pins)
    identity = published.receipt_path.name.removesuffix(".meta.json")
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=(identity, published.sha256))


def _rewrite_selected_side(cache, entry, mutate):
    parsed = selected_page(cache, entry)
    identity = parsed.receipt_path.name.removesuffix(".meta.json")
    _rewrite_receipt(cache / entry.key, identity, mutate)


def test_N_provenance(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite(tmp_path, v_entry, lambda payload: payload.update(provenance="Synthetic"))
    with pytest.raises(PageError, match=r"^schema_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_rows_not_list(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite(tmp_path, v_entry, lambda payload: payload.update(rows={"n": 1}))
    with pytest.raises(PageError, match=r"^schema_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_row_not_dict(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite(tmp_path, v_entry, lambda payload: payload.update(rows=["SYN"]))
    with pytest.raises(PageError, match=r"^schema_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_sidecar_source(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite_selected_side(tmp_path, v_entry, lambda side: side.update(source_id=Q_KEY))
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_sidecar_method(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite_selected_side(
        tmp_path, v_entry, lambda side: side.update(method="page_acquire.fetch@v1")
    )
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_sidecar_period_first(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite_selected_side(
        tmp_path, v_entry, lambda side: side.update(period_first="2040-01-01")
    )
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_sidecar_period_last(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    _rewrite_selected_side(
        tmp_path, v_entry, lambda side: side.update(period_last="2040-12-31")
    )
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_calendar_extension(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        payload["inputs"][0]["extension"] = "json"

    parsed = selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    mutate(payload)
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(parsed.sidecar, sha256=sha256_hex(body), bytes=len(body))
    side["inputs"] = payload["inputs"]
    published = publish_snapshot(tmp_path / v_entry.key, "json", body, side)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[V_KEY] = published.sha256
    _pin(tmp_path, pins)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_calendar_representation(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        payload["inputs"][0]["representation"] = "raw"

    parsed = selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    mutate(payload)
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(parsed.sidecar, sha256=sha256_hex(body), bytes=len(body))
    side["inputs"] = payload["inputs"]
    published = publish_snapshot(tmp_path / v_entry.key, "json", body, side)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[V_KEY] = published.sha256
    _pin(tmp_path, pins)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_calendar_url(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        payload["inputs"][0]["url"] = "https://visitqatar.com/syn-other"

    parsed = selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    mutate(payload)
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(parsed.sidecar, sha256=sha256_hex(body), bytes=len(body))
    side["inputs"] = payload["inputs"]
    published = publish_snapshot(tmp_path / v_entry.key, "json", body, side)
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[V_KEY] = published.sha256
    _pin(tmp_path, pins)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=_pair(tmp_path, v_entry))


def test_N_row_count_max(tmp_path, monkeypatch):
    dated, decls, v_entry, _ = _ready(tmp_path, monkeypatch)
    decls[V_KEY]["bounds_basis"] = "observed"
    bounded = replace(v_entry, row_count_min=0, row_count_max=0)
    with pytest.raises(PageError, match=r"^row_count$"):
        dated(tmp_path, bounded, expected=_pair(tmp_path, v_entry))


def test_N_pair_declared(tmp_path, monkeypatch):
    _, _, emit_table = _need()
    _ready(tmp_path, monkeypatch)
    v_entry = replace(_entry(V_KEY), release_tables=())
    q_entry = _entry(Q_KEY)
    build = context(tmp_path, (v_entry, q_entry))
    build.reviewed_selections()
    with pytest.raises(AssemblyError, match=r"^assembly_event_sources_invalid$"):
        emit_table(build)


def test_C1_missing_method_refused():
    from eii_custodian.release.producer import dated_event_transform

    data = {"dated_event_writer": "page_acquire.fetch@v2"}
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        dated_event_transform(data)


def _republish_inputs(cache, entry, mutate):
    parsed = selected_page(cache, entry)
    payload = json.loads(parsed.body)
    mutate(payload)
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(parsed.sidecar, sha256=sha256_hex(body), bytes=len(body))
    side["inputs"] = payload["inputs"]
    published = publish_snapshot(cache / entry.key, "json", body, side)
    pins = json.loads((cache / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[entry.key] = published.sha256
    _pin(cache, pins)
    identity = published.receipt_path.name.removesuffix(".meta.json")
    published_pair = (identity, published.sha256)
    return published_pair


def test_N_sidecar_as_of(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, v_entry)
    _rewrite_selected_side(
        tmp_path, v_entry, lambda side: side.update(as_of="2040-05-04")
    )
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_terms_url(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        if len(payload["inputs"]) < 2:
            raise AssertionError("terms input missing")
        payload["inputs"][1]["url"] = "https://visitqatar.com/syn-terms-other"

    expected = _republish_inputs(tmp_path, v_entry, mutate)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_raw_key(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    parsed = json.loads(selected_page(tmp_path, v_entry).body)
    folder = tmp_path / V_KEY / "inputs" / "input-0"
    identity = parsed["inputs"][0]["identity"]
    expected = _pair(tmp_path, v_entry)
    _rewrite_receipt(folder, identity, lambda side: side.update(key=Q_KEY))
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_raw_representation(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    parsed = json.loads(selected_page(tmp_path, v_entry).body)
    folder = tmp_path / V_KEY / "inputs" / "input-0"
    identity = parsed["inputs"][0]["identity"]
    _rewrite_receipt(
        folder, identity, lambda side: side.update(representation="original")
    )
    expected = _pair(tmp_path, v_entry)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_raw_fetch_url(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    parsed = json.loads(selected_page(tmp_path, v_entry).body)
    folder = tmp_path / V_KEY / "inputs" / "input-0"
    identity = parsed["inputs"][0]["identity"]
    _rewrite_receipt(
        folder,
        identity,
        lambda side: side.update(fetch_url="https://visitqatar.com/syn-other"),
    )
    expected = _pair(tmp_path, v_entry)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_calendar_source(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, v_entry)
    parsed = json.loads(selected_page(tmp_path, v_entry).body)
    folder = tmp_path / V_KEY / "inputs" / "input-0"
    identity = parsed["inputs"][0]["identity"]
    _rewrite_receipt(folder, identity, lambda side: side.update(source_id=Q_KEY))
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_parse_source(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, v_entry)
    parsed = json.loads(selected_page(tmp_path, v_entry).body)
    folder = tmp_path / V_KEY / "inputs" / "input-0"
    identity = parsed["inputs"][0]["identity"]
    _rewrite_receipt(folder, identity, lambda side: side.update(source_id=Q_KEY))
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_calendar_sha(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        payload["inputs"][0]["sha256"] = "0" * 64

    expected = _pair(tmp_path, v_entry)
    _republish_inputs(tmp_path, v_entry, mutate)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_missing_writer():
    from eii_custodian.release.producer import dated_event_transform

    data = {"dated_event_method": "dated_event_rows@v1"}
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        dated_event_transform(data)


def test_N_terms_key(tmp_path, monkeypatch):
    dated, _, v_entry, _ = _ready(tmp_path, monkeypatch)

    def mutate(payload):
        if len(payload["inputs"]) < 2:
            raise AssertionError("terms input missing")
        payload["inputs"][1]["key"] = "inputs/input-9"

    expected = _pair(tmp_path, v_entry)
    _republish_inputs(tmp_path, v_entry, mutate)
    with pytest.raises(PageError, match=r"^receipt_missing$"):
        dated(tmp_path, v_entry, expected=expected)


def test_N_emission_site():
    import inspect

    from eii_custodian.publicdata.assembly_reports import gather_audit

    source = inspect.getsource(gather_audit)
    assert "from .dated_events import emit_table" in source
    assert "emit_table(build)" in source


def test_N_emit_wrap(tmp_path, monkeypatch):
    _, _, emit_table = _need()
    _ready(tmp_path, monkeypatch)
    monkeypatch.undo()
    held_v = _active_decl(V_KEY)
    held_v["hold"] = "acquisition_bound_unconfirmed"
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_declaration",
        lambda source, path=None: (
            held_v if source == V_KEY else load_declaration(source)
        ),
    )
    build = context(tmp_path, (_entry(V_KEY), _entry(Q_KEY)))
    build.reviewed_selections()
    with pytest.raises(AssemblyError, match=r"^acquisition_bound_unconfirmed$"):
        emit_table(build)


@contextmanager
def _refusal(kind, reason):
    """Check the public exception even when removing a guard exposes a native error."""
    with pytest.raises((ValueError, LookupError, TypeError, AttributeError)) as caught:
        yield
    assert (caught.type, str(caught.value)) == (kind, reason)


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("start", "2040-06-31", "event_start_invalid"),
        ("end", "2040-06-31", "event_end_invalid"),
        ("end", "2040-06-01T18:00:00", "event_end_invalid"),
    ],
    ids=["start", "end", "naive-end"],
)
def test_N_date_refusal(tmp_path, monkeypatch, field, value, reason):
    dated, _, entry, _ = _ready(tmp_path, monkeypatch)
    expected = _rewrite(
        tmp_path, entry, lambda data: data["rows"][0].update({field: value})
    )
    with _refusal(PageError, reason):
        dated(tmp_path, entry, expected=expected)


def test_N_validate_entry(tmp_path, monkeypatch):
    dated, _, entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, entry)
    with _refusal(PageError, "commit_refused"):
        dated(tmp_path, replace(entry, commit_allowed=True), expected=expected)


@pytest.fixture
def calendar(tmp_path, monkeypatch):
    _, decls, entry, _ = _ready(tmp_path, monkeypatch)
    payload = json.loads(selected_page(tmp_path, entry).body)
    assert len(payload["inputs"]) == 2
    return tmp_path, entry, decls[V_KEY], payload


@pytest.mark.parametrize(
    "field",
    ["empty", "calendar-type", "calendar-key", "terms-type", "terms-key", "digest"],
)
def test_N_calendar_input(calendar, field):
    from eii_custodian.publicdata.dated_events import _event_calendar

    # Start at the calendar boundary. The generic selection reader also checks
    # input keys and hashes, and indexes the descriptors before checking types.
    inputs = calendar[3]["inputs"]
    match field:
        case "empty":
            inputs.clear()
        case "calendar-type":
            inputs[0] = "x"
        case "calendar-key":
            inputs[0]["key"] = "inputs/input-9"
        case "terms-type":
            inputs[1] = "terms"
        case "terms-key":
            inputs[1]["key"] = "inputs/input-9"
        case "digest":
            inputs[0]["sha256"] = inputs[1]["sha256"]
    with _refusal(PageError, "receipt_missing"):
        _event_calendar(*calendar)


def _copy_input(cache, entry, descriptor, new_key):
    folder = cache / entry.key
    raw = read_snapshot(folder / descriptor["key"], descriptor["identity"])
    copy = publish_snapshot(folder / new_key, "html", raw.body, raw.sidecar)
    assert copy.sha256 == descriptor["sha256"]
    return dict(descriptor, key=new_key)


def test_N_inputs_too_many(tmp_path, monkeypatch):
    dated, _, entry, _ = _ready(tmp_path, monkeypatch)

    def append(payload):
        inputs = payload["inputs"]
        inputs.append(_copy_input(tmp_path, entry, inputs[0], "inputs/input-2"))

    expected = _rewrite(tmp_path, entry, append)
    assert _pair(tmp_path, entry) == expected
    with _refusal(PageError, "receipt_missing"):
        dated(tmp_path, entry, expected=expected)


@pytest.mark.parametrize("field", ["empty", "digest"])
def test_N_input_overlap(tmp_path, monkeypatch, field):
    dated, _, entry, _ = _ready(tmp_path, monkeypatch)

    def change(payload):
        inputs = payload["inputs"]
        if field == "empty":
            inputs.clear()
        else:
            inputs[0]["sha256"] = inputs[1]["sha256"]

    expected = _rewrite(tmp_path, entry, change)
    with _refusal(PageError, "receipt_missing"):
        dated(tmp_path, entry, expected=expected)


@pytest.mark.parametrize("index", [0, 1], ids=["calendar", "terms"])
def test_N_input_key_overlap(tmp_path, monkeypatch, index):
    dated, _, entry, _ = _ready(tmp_path, monkeypatch)

    def change_key(payload):
        inputs = payload["inputs"]
        inputs[index] = _copy_input(tmp_path, entry, inputs[index], "inputs/input-9")

    expected = _rewrite(tmp_path, entry, change_key)
    with _refusal(PageError, "receipt_missing"):
        dated(tmp_path, entry, expected=expected)


@pytest.mark.parametrize("field", ["source_id", "licence_basis"])
@pytest.mark.parametrize("stage", ["calendar", "parse", "both"])
def test_N_raw_receipt(calendar, field, stage):
    from eii_custodian.publicdata.dated_events import (
        _event_calendar,
        _parse_event_snapshot,
    )

    cache, entry, declaration, payload = calendar

    def change(side):
        if field == "source_id":
            side[field] = Q_KEY
        else:
            del side[field]

    if stage == "parse":
        raw = _event_calendar(*calendar)
        change(raw.sidecar)
    else:
        folder = cache / entry.key / "inputs/input-0"
        _rewrite_receipt(folder, payload["inputs"][0]["identity"], change)
    with _refusal(PageError, "receipt_missing"):
        if stage != "parse":
            raw = _event_calendar(*calendar)
        if stage != "calendar":
            _parse_event_snapshot(raw, entry, declaration, payload)


def test_N_calendar_is_terms(calendar):
    from eii_custodian.publicdata.dated_events import _event_calendar

    cache, entry, declaration, payload = calendar
    # Terms are optional. With a single descriptor only the role check can refuse.
    payload["inputs"].pop()
    assert _event_calendar(*calendar).sha256 == payload["inputs"][0]["sha256"]
    with _refusal(PageError, "receipt_missing"):
        _event_calendar(
            cache, replace(entry, terms_url=entry.url), declaration, payload
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("envelope", []),
        ("version", 3),
        ("source_id", Q_KEY),
        ("method", "page_acquire.fetch@v1"),
        ("inputs", {"k": 1}),
    ],
    ids=["not-dict", "version", "source", "method", "inputs"],
)
def test_N_decoded_payload(tmp_path, monkeypatch, field, value):
    from eii_custodian.publicdata.fetch import page_schema

    dated, _, entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, entry)
    decode = page_schema.json_body

    def decoded(body):
        # Exercise the defensive checks on the decoder's result. Corrupting
        # these bytes on disk would fail in selected_page before this decode.
        payload = decode(body)
        if field == "envelope":
            return value
        payload[field] = value
        return payload

    monkeypatch.setattr(page_schema, "json_body", decoded)
    with _refusal(PageError, "schema_missing"):
        dated(tmp_path, entry, expected=expected)


def test_N_payload_version(tmp_path, monkeypatch):
    dated, _, entry, _ = _ready(tmp_path, monkeypatch)
    body = selected_page(tmp_path, entry).body
    # Selection uses float, while the strict second decode preserves decimals.
    changed = body.replace(b'"version": 2', b'"version": 2.0000000000000001')
    assert changed != body and json.loads(changed) == json.loads(body)
    expected = _rewrite(tmp_path, entry, lambda _: None, raw=changed)
    assert _pair(tmp_path, entry) == expected
    with _refusal(PageError, "schema_missing"):
        dated(tmp_path, entry, expected=expected)


@pytest.mark.parametrize("rows", [{}, [None], {"n": 1}], ids=["empty", "item", "both"])
def test_N_row_structure(tmp_path, monkeypatch, rows):
    dated, _, entry, _ = _ready(tmp_path, monkeypatch)
    expected = _rewrite(tmp_path, entry, lambda payload: payload.update(rows=rows))
    with _refusal(PageError, "schema_missing"):
        dated(tmp_path, entry, expected=expected)


def test_N_selected_as_of(tmp_path, monkeypatch):
    from eii_custodian.publicdata.fetch import page_records

    dated, _, entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, entry)

    def changed(cache, source):
        snapshot = selected_page(cache, source)
        snapshot.sidecar["as_of"] = "2040-05-04"
        return snapshot

    monkeypatch.setattr(page_records, "selected_page", changed)
    with _refusal(PageError, "receipt_missing"):
        dated(tmp_path, entry, expected=expected)


def test_N_replay_not_list(tmp_path, monkeypatch):
    from eii_custodian.publicdata.fetch import page_records

    dated, _, entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, entry)
    parse = page_records.parse_body

    def replay(*args):
        # A tuple has exactly the same JSON encoding as the correct row list.
        return tuple(parse(*args))

    monkeypatch.setattr(page_records, "parse_body", replay)
    with _refusal(PageError, "schema_missing"):
        dated(tmp_path, entry, expected=expected)


def test_N_period_translation(tmp_path, monkeypatch):
    dated, declarations, entry, _ = _ready(tmp_path, monkeypatch)
    expected = _pair(tmp_path, entry)
    # A declared text column passes schema validation and replay, but its
    # invented title cannot be parsed as a period.
    declarations[V_KEY]["period_fields"] = ["title"]
    with _refusal(PageError, "snapshot_date_missing"):
        dated(tmp_path, entry, expected=expected)


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("hold", "acquisition_bound_unconfirmed"),
        ("missing", "assembly_lineage_missing"),
        ("binding", "snapshot_selection_invalid"),
    ],
)
def test_N_emit_refusal(tmp_path, monkeypatch, fault, reason):
    _, _, emit_table = _need()
    _, declarations, v, q = _ready(tmp_path, monkeypatch)
    build = context(tmp_path, (v, q))
    build.reviewed_selections()
    if fault == "hold":
        declarations[V_KEY]["hold"] = reason
    elif fault == "missing":
        del build.selection_reads[Q_KEY]
    else:
        build.selection_reads[Q_KEY] = build.selection_reads[V_KEY]
    with _refusal(AssemblyError, reason):
        emit_table(build)
    assert "pub_dated_event" not in build.tables
    assert not build.source_tables


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("wrong-source", "assembly_event_sources_invalid"),
        ("missing", "assembly_lineage_missing"),
    ],
)
def test_N_audit_refusal(tmp_path, monkeypatch, fault, reason):
    from eii_custodian.publicdata import completeness
    from eii_custodian.publicdata.assembly_reports import gather_audit

    _, _, v, q = _ready(tmp_path, monkeypatch)
    build = context(tmp_path, (v, q))
    build.reviewed_selections()
    if fault == "missing":
        del build.selection_reads[V_KEY]
    else:
        build.entries = (replace(v, source_id=Q_KEY), q)

    def unexpected_inventory(*args):
        pytest.fail("gather_audit reached completeness before refusing the event input")

    monkeypatch.setattr(completeness, "pack_sources", unexpected_inventory)
    with _refusal(AssemblyError, reason):
        gather_audit(build)
    assert "pub_dated_event" not in build.tables
    assert not build.source_tables


def test_N_observed_bad_end(tmp_path, monkeypatch):
    from eii_custodian.publicdata.fetch.page_html import ShapeError

    _, _, v, q = _ready(tmp_path, monkeypatch)
    build = _emit(tmp_path, (v, q))
    build.tables["pub_dated_event"][0]["end"] = "SYN-invalid"
    with _refusal(ShapeError, "snapshot_date_missing"):
        observed_periods(build)


def test_N_location_only(tmp_path, monkeypatch):
    from eii_custodian.publicdata.assembly_io import read_object

    _, _, v, q = _ready(
        tmp_path, monkeypatch, v_html=_v_html([_v_record(location="73")])
    )
    build = _emit(tmp_path, (v, q))
    assert list(draw_tables(build)["pub_dated_event"]()) == []
    phase = read_object(tmp_path, "assembly/reviewed_selections.json")
    row = phase["tables"]["pub_dated_event"][0]
    row["syn_unclassified"] = row.pop("location")
    build.record("reviewed_selections", phase)
    with _refusal(AssemblyError, "assembly_draw_field_unknown"):
        draw_tables(build)


def test_C1_producer_uses_dated_event_transform(tmp_path):
    from custodian.tests.test_release_producer import as_table, change_phase

    from eii_custodian.release import producer

    as_table(
        tmp_path,
        "pub_dated_event",
        {"source_key": "INVENTED-source", "start": "2040-06-01", "title": "SYN Ember"},
        [
            dict(name=name, logical_type="string", nullable=False)
            for name in ("source_key", "start", "title")
        ],
    )
    change_phase(
        tmp_path,
        lambda phase: phase.update(
            dated_event_method="dated_event_rows@v1",
            dated_event_writer="page_acquire.fetch@v2",
        ),
    )
    document = producer.prepare(tmp_path)
    edges = next(
        table["rows"] for table in document["tables"] if table["name"] == "fact_lineage"
    )
    event_edges = [edge for edge in edges if edge["table_name"] == "pub_dated_event"]
    assert [edge["source_id"] for edge in event_edges] == ["INVENTED-source"]
    assert [edge["transform"] for edge in event_edges] == [
        "eii_custodian.publicdata.dated_events.dated_event_rows@v1"
    ]
