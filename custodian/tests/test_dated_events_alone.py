"""Invented independent-calendar cases; no page or archive is fetched."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests import test_s4_t08_dated_events as carried
from custodian.tests.repository_root import repository_root
from custodian.tests.test_production_adapters import context
from hypothesis import given
from hypothesis import strategies as st
from public_assembly_fixture import dump, inputs

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_io import read_object
from eii_custodian.publicdata.assembly_reports import observed_periods

V_KEY, Q_KEY = carried.V_KEY, carried.Q_KEY
TABLE = "pub_dated_event"


@pytest.mark.parametrize("keys", [(), (V_KEY,), (Q_KEY,), (V_KEY, Q_KEY)])
def test_T2_calendar_states(tmp_path, monkeypatch, keys):
    _, _, v, q = carried._ready(tmp_path, monkeypatch)
    # Deliberately reverse input order: publisher order belongs to the contract.
    entries = tuple(
        e if e.key in keys else carried._entry(e.key, active=False) for e in (q, v)
    )
    build = carried._emit(tmp_path, entries)
    if not keys:
        assert TABLE not in build.tables
        assert not build.table_sources
        assert not build.source_tables
        return
    assert [row["source_key"] for row in build.tables[TABLE]] == list(keys)
    assert build.table_sources[TABLE] == set(keys)
    assert build.source_tables == {key: [TABLE] for key in keys}
    phase = read_object(tmp_path, "assembly/reviewed_selections.json")
    assert phase["table_sources"][TABLE] == sorted(keys)
    assert set(phase["source_chain"]) == set(keys)
    assert phase["dated_event_sources"] == list(keys)
    assert phase["dated_event_method"] == "dated_event_rows@v1"
    assert phase["dated_event_writer"] == "page_acquire.fetch@v2"
    assert set(observed_periods(build)) == set(keys)
    for key in keys:
        assert all(
            row["page_sha256"] == carried._html_hash(tmp_path, key)
            for row in build.tables[TABLE]
            if row["source_key"] == key
        )


def _single(cache, monkeypatch, held_state):
    declarations = {
        V_KEY: carried._active_decl(V_KEY),
        Q_KEY: carried._active_decl(Q_KEY),
    }
    v = carried._entry(V_KEY)
    snap = carried._publish(
        cache, v, declarations[V_KEY], carried._v_html(), carried.V_STAMP
    )
    pins = {V_KEY: snap.sha256}
    if held_state == "good":
        q = carried._entry(Q_KEY)
        snap = carried._publish(
            cache, q, declarations[Q_KEY], carried._q_html(), carried.Q_STAMP
        )
        pins[Q_KEY] = snap.sha256
    elif held_state == "broken":
        folder = cache / Q_KEY
        folder.mkdir()
        (folder / "SYN-broken.meta.json").write_text("broken")
        pins[Q_KEY] = "b" * 64
    carried._pin(cache, pins)
    reads = []

    def declaration(key, path=None):
        reads.append(key)
        assert key != Q_KEY, "held calendar declaration read"
        return declarations[key]

    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_declaration", declaration
    )
    for name in ("open", "read_bytes", "read_text", "stat", "lstat", "iterdir"):
        original = getattr(Path, name)

        def guarded(path, *args, _original=original, **kwargs):
            assert not path.is_relative_to(cache / Q_KEY), "held calendar folder read"
            return _original(path, *args, **kwargs)

        monkeypatch.setattr(Path, name, guarded)
    carried._emit(cache, (v, carried._entry(Q_KEY, active=False)))
    assert reads and set(reads) == {V_KEY}
    phase = read_object(cache, "assembly/reviewed_selections.json")
    assert phase["table_sources"][TABLE] == [V_KEY]
    assert set(phase["source_chain"]) == {V_KEY}
    assert phase["dated_event_sources"] == [V_KEY]
    # The input selection inventory may contain an unused held pin. Compare
    # every output field; only that independent input inventory is omitted.
    phase.pop("selected")
    return json.dumps(phase, sort_keys=True).encode()


@pytest.mark.parametrize("state", ["missing", "broken", "good"])
def test_T3_held_calendar_is_unread(tmp_path, monkeypatch, state):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    with monkeypatch.context() as patch:
        expected = _single(first, patch, "missing")
    with monkeypatch.context() as patch:
        actual = _single(second, patch, state)
    assert actual == expected


@pytest.mark.parametrize(
    "fault", ["source", "table", "third-active", "third-held", "duplicate"]
)
def test_T4_declaration_refused(tmp_path, fault):
    from eii_custodian.publicdata.dated_events import check_event_sources

    entry = carried._entry(V_KEY)
    entries = (entry,)
    if fault == "source":
        entries = (replace(entry, source_id=Q_KEY),)
    elif fault == "table":
        entries = (replace(entry, release_tables=()),)
    elif fault.startswith("third"):
        entries = (
            entry,
            replace(
                entry,
                key="SYN-third",
                skip_reason="held" if fault.endswith("held") else "",
            ),
        )
    elif fault == "duplicate":
        entries = (entry, entry)
    build = context(tmp_path, entries)
    with pytest.raises(AssemblyError, match=r"^assembly_event_sources_invalid$"):
        check_event_sources(build)
    assert TABLE not in build.tables


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("reverse", "event_end_before_start"),
        ("mixed", "event_end_invalid"),
        ("missing", "event_start_invalid"),
    ],
)
def test_T5_bad_dates_are_screened(tmp_path, monkeypatch, fault, reason):
    record = carried._v_record()
    if fault == "reverse":
        record["endDate"]["iso"] = "2040-06-01T15:59:00+03:00"
    elif fault == "mixed":
        record["endDate"]["iso"] = "2040-06-01"
    _, _, v, q = carried._ready(tmp_path, monkeypatch, v_html=carried._v_html([record]))
    if fault == "missing":
        carried._rewrite(tmp_path, v, lambda payload: payload["rows"][0].pop("start"))
    build = context(tmp_path, (v, q))
    build.reviewed_selections()
    from eii_custodian.publicdata.dated_events import emit_table

    with pytest.raises((ValueError, TypeError, LookupError, AttributeError)) as caught:
        emit_table(build)
    assert caught.type is AssemblyError
    assert str(caught.value) == reason
    assert "SYN Ember" not in str(caught.value)
    assert "SYN Reed" not in str(caught.value)
    assert TABLE not in build.tables


def _assert_no_event_reader(paths):
    for path in paths:
        if TABLE.encode() in path.read_bytes():
            raise AssertionError("dated_event_visitor_reader")


def test_T6_no_visitor_reader():
    for root in (Path("product"), Path("web")):
        # Tracked source files only; installed assets and ignored data are excluded.
        import subprocess

        paths = subprocess.run(
            ["git", "ls-files", str(root)], check=True, capture_output=True, text=True
        ).stdout.splitlines()
        _assert_no_event_reader(Path(name) for name in paths)


def test_T6_planted_visitor_reader(tmp_path):
    reader = tmp_path / "SYN-reader.py"
    reader.write_text('TABLE = "pub_dated_event"\n')
    with pytest.raises(AssertionError, match=r"^dated_event_visitor_reader$"):
        _assert_no_event_reader((reader,))


BASE_CALENDAR_BYTES = {
    "events_visit_qatar": "  - key: events_visit_qatar\n    source_id: events_visit_qatar\n    refetch:\n      value: daily\n      family: event_pages\n      evidence: decision 0045 item 4; decision 0046 item 8\n    slug: ''\n    kind: public_page\n    title_en: Events calendar\n    publisher: Visit Qatar\n    licence_id: publisher terms; owner decision 0026\n    licence_basis: owner_decision\n    decision_record: '0026'\n    fetch_host: visitqatar.com\n    url: https://visitqatar.com/calendar\n    terms_url: https://visitqatar.com/intl-en/legal/terms-and-conditions\n    terms_words: reproduce any Content from our Website(s) without our express written permission, which we may withhold\n      or grant (on terms acceptable to us), in our absolute discretion;\n    terms_read_on: '2026-11-17'\n    landing_url: https://visitqatar.com/calendar\n    nightly_live_fetch: false\n    public_splits: []\n    commit_allowed: false\n    release_tables: []\n    caveat_keys: [event_list_not_complete]\n    columns:\n    - name: title\n      type: string\n    - name: location\n      type: string\n    - name: start\n      type: string\n    - name: end\n      type: string\n    - name: path\n      type: string\n    row_count_min: null\n    row_count_max: null\n    reconciliation: none\n    skip_reason: event_copy_unselected\n    extension: html\n\n",
    "events_qncc": "  - key: events_qncc\n    source_id: events_qncc\n    refetch:\n      value: daily\n      family: event_pages\n      evidence: decision 0045 item 4; decision 0046 item 8\n    slug: ''\n    kind: public_page\n    title_en: Events calendar\n    publisher: Qatar National Convention Centre\n    licence_id: publisher terms; owner decision 0026\n    licence_basis: owner_decision\n    decision_record: '0026'\n    fetch_host: www.qncc.qa\n    url: https://www.qncc.qa/whats-on\n    terms_url: https://www.qncc.qa/privacy-policy\n    terms_words: Permission is granted to temporarily download one copy of the materials (information or software)\n      on Qatar National Convention Centre's website for personal, non-commercial transitory viewing only.\n    terms_read_on: '2026-11-17'\n    landing_url: https://www.qncc.qa/whats-on\n    nightly_live_fetch: false\n    public_splits: []\n    commit_allowed: false\n    release_tables: []\n    caveat_keys: [qncc_schema_evidence_pending]\n    columns:\n    - name: id\n      type: string\n    - name: title\n      type: string\n    - name: location\n      type: string\n    - name: start\n      type: string\n    - name: end\n      type: string\n    row_count_min: null\n    row_count_max: null\n    reconciliation: none\n    skip_reason: schema_evidence_pending\n    extension: html\n\n",
}


@pytest.mark.parametrize("key", [V_KEY, Q_KEY])
def test_T6_registry_fields_and_bytes(key):
    import re

    from yaml import safe_load

    text = Path("custodian/publicdata/sources.yaml").read_text()
    actual = re.search(
        r"^  - key: " + key + r"\n.*?(?=^  - key: |\Z)", text, re.M | re.S
    ).group()
    expected = BASE_CALENDAR_BYTES[key]
    if key == V_KEY:
        expected = expected.replace(
            "release_tables: []", "release_tables: [pub_dated_event]"
        )
    assert actual == expected
    a, e = safe_load(actual)[0], safe_load(expected)[0]
    assert a.keys() == e.keys()
    for field in e:
        assert a[field] == e[field], field


@pytest.mark.parametrize(
    "stamp",
    ["2040-W23-5", "2040-06-01T16:00:00,5"],
    ids=["week-date", "comma-fraction"],
)
def test_T1_stamp_boundary(stamp):
    from eii_custodian.publicdata.dated_events import _event_instant

    with pytest.raises(ValueError, match=r"^$"):
        _event_instant(stamp)


def test_T1_calendar_declaration_url(tmp_path, monkeypatch):
    from eii_custodian.publicdata.dated_events import _event_calendar

    _, declarations, entry, _ = carried._ready(tmp_path, monkeypatch)
    payload = json.loads(carried.selected_page(tmp_path, entry).body)
    declarations[V_KEY]["url"] = "https://visitqatar.com/syn-other"
    with carried._refusal(carried.PageError, "receipt_missing"):
        _event_calendar(tmp_path, entry, declarations[V_KEY], payload)


def test_T1_decoder_translation(tmp_path, monkeypatch):
    from eii_custodian.publicdata import dated_events
    from eii_custodian.publicdata.fetch import page_schema
    from eii_custodian.publicdata.fetch.page_html import ShapeError

    _, _, entry, _ = carried._ready(tmp_path, monkeypatch)
    expected = carried._pair(tmp_path, entry)

    def malformed(_body):
        raise ShapeError("schema_missing")

    monkeypatch.setattr(page_schema, "json_body", malformed)
    with carried._refusal(carried.PageError, "schema_missing"):
        dated_events.dated_event_rows(tmp_path, entry, expected=expected)


ROOT = repository_root(Path(__file__))
DOCUMENT = ROOT / "docs" / "03_DATA_CONTRACTS.md"
STAMP_BODY = (
    "[0-9]{4}-[0-9]{2}-[0-9]{2}"
    "(T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]+)?(Z)?([+-][0-9]{2}:[0-9]{2})?)?"
)
STAMP_PATTERN = "^" + STAMP_BODY + "$"
PERIOD_PAIR = "event_period_pair"


def _event_columns() -> dict[str, dict]:
    from eii_custodian.conformance.release_parse import parse_release_contract

    reading = parse_release_contract(DOCUMENT.read_text(encoding="utf-8"))
    return {column["name"]: column for column in reading[TABLE]["columns"]}


def _stamp_forms() -> tuple[str, ...]:
    return (
        "2040-06-02",
        "2040-06-01T16:00:00",
        "2040-06-01T16:00:00+03:00",
        "2040-06-01T16:00:00Z",
        "2040-06-01T16:00:00.5",
        "2040-06-01T16:00:00.5Z",
        "2040-06-01T16:00:00.5+03:00",
    )


def test_b3_t1_contract_period_columns_and_stamp_pattern():
    columns = _event_columns()
    assert "source_period" not in columns
    for name in ("source_period_first", "source_period_last"):
        assert name in columns
        assert columns[name]["logical"] == "string"
    assert columns["start"]["pattern"] == STAMP_PATTERN
    assert columns["end"]["pattern"] == STAMP_PATTERN


@pytest.mark.parametrize("stamp", _stamp_forms())
def test_b3_t2_pattern_admits_published_stamp(stamp):
    pattern = _event_columns()["start"]["pattern"]
    assert re.fullmatch(pattern, stamp) is not None


@pytest.mark.parametrize(
    "stamp",
    ["2040-W23-5", "2040-06-01 ", "2040-06", ""],
    ids=["week-date", "day-blank", "month-alone", "empty"],
)
def test_b3_t2_pattern_refuses_unpublished_stamp(stamp):
    pattern = _event_columns()["start"]["pattern"]
    assert re.fullmatch(pattern, stamp) is None


@given(
    stamp=st.sampled_from(_stamp_forms()),
)
def test_b3_t2_pattern_admits_event_stamp_forms(stamp):
    from eii_custodian.publicdata.dated_events import _EVENT_STAMP

    assert _EVENT_STAMP.fullmatch(stamp) is not None
    pattern = _event_columns()["start"]["pattern"]
    assert re.fullmatch(pattern, stamp) is not None


def _prepare_complete_row(cache: Path, monkeypatch, key: str) -> tuple[dict, dict]:
    from eii_custodian.conformance.release_parse import parse_release_contract
    from eii_custodian.release import producer

    _, _, v, q = carried._ready(cache, monkeypatch)
    if key == V_KEY:
        entry, held = v, carried._entry(Q_KEY, active=False)
        entries = (entry, held)
    else:
        entry, held = q, carried._entry(V_KEY, active=False)
        entries = (held, entry)
    build = carried._emit(cache, entries)
    row = next(item for item in build.tables[TABLE] if item["source_key"] == key)
    declaration = parse_release_contract(DOCUMENT.read_text(encoding="utf-8"))[TABLE]
    snap = carried.selected_page(cache, entry)
    spec = inputs(cache)
    spec["sources"] = {
        key: dict(
            format="sidecar",
            receipt=dict(
                path=snap.receipt_path.relative_to(cache).as_posix(),
                sha256=hashlib.sha256(snap.receipt_path.read_bytes()).hexdigest(),
            ),
            body=dict(
                path=snap.path.relative_to(cache).as_posix(),
                sha256=snap.sha256,
            ),
        )
    }
    spec["tables"] = [
        dict(
            name=TABLE,
            phase="reviewed_selections",
            columns=[
                dict(
                    name=column["name"],
                    logical_type=column["logical"],
                    nullable=column["null"] != "never",
                )
                for column in declaration["columns"]
                if column["name"] != "source_id"
            ],
            source_keys=[key],
        )
    ]
    dump(cache / producer.SPEC, spec)
    monkeypatch.setattr(producer, "PHASES", ("reviewed_selections",))
    document = producer.prepare(cache)
    prepared = next(
        table["rows"][0] for table in document["tables"] if table["name"] == TABLE
    )
    return row, prepared


@pytest.mark.parametrize("key", [V_KEY, Q_KEY], ids=["timestamp", "day"])
def test_b3_t3_complete_row_passes_prepare(tmp_path, monkeypatch, key):
    row, prepared = _prepare_complete_row(tmp_path, monkeypatch, key)
    for name, value in row.items():
        assert prepared[name] == value


def _rewrite_period(cache, entry, *, first=..., last=...):
    parsed = carried.selected_page(cache, entry)
    payload = json.loads(parsed.body)
    side_first = parsed.sidecar.get("period_first")
    side_last = parsed.sidecar.get("period_last")
    if first is not ...:
        payload["period_first"] = first
        side_first = first
    if last is not ...:
        payload["period_last"] = last
        side_last = last
    body = json.dumps(payload, sort_keys=True).encode()
    side = dict(
        parsed.sidecar,
        sha256=carried.sha256_hex(body),
        bytes=len(body),
        inputs=payload["inputs"],
        period_first=side_first,
        period_last=side_last,
    )
    published = carried.publish_snapshot(cache / entry.key, "json", body, side)
    pins = json.loads((cache / "snapshot_pins.json").read_text(encoding="utf-8"))
    pins[entry.key] = published.sha256
    carried._pin(cache, pins)


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("first-missing", PERIOD_PAIR),
        ("last-missing", PERIOD_PAIR),
        ("receipt-label", "receipt_missing"),
    ],
)
def test_b3_t4_half_pair_or_wrong_label_refuses(tmp_path, monkeypatch, fault, reason):
    dated, _, v_entry, _ = carried._ready(tmp_path, monkeypatch)
    parsed = carried.selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    title = payload["rows"][0]["title"]
    first = payload["period_first"]
    last = payload["period_last"]
    if fault == "first-missing":
        _rewrite_period(tmp_path, v_entry, first=None)
    elif fault == "last-missing":
        _rewrite_period(tmp_path, v_entry, last=None)
    else:
        carried._rewrite_selected_side(
            tmp_path, v_entry, lambda side: side.update(period_first="2040-01-01")
        )
    with pytest.raises(carried.PageError, match=rf"^{reason}$") as caught:
        dated(tmp_path, v_entry, expected=carried._pair(tmp_path, v_entry))
    text = str(caught.value)
    assert text == reason
    assert first not in text
    assert last not in text
    assert title not in text
    assert "2040-01-01" not in text


def test_b3_t5_period_labels_keep_their_order(tmp_path, monkeypatch):
    dated, _, v_entry, _ = carried._ready(tmp_path, monkeypatch)
    parsed = carried.selected_page(tmp_path, v_entry)
    payload = json.loads(parsed.body)
    first, last = payload["period_first"], payload["period_last"]
    assert first != last
    row = dated(tmp_path, v_entry, expected=carried._pair(tmp_path, v_entry))[0]
    assert "source_period" not in row
    assert row["source_period_first"] == first
    assert row["source_period_last"] == last


def test_b3_t6_impossible_day_still_refused(tmp_path, monkeypatch):
    dated, _, _, q_entry = carried._ready(tmp_path, monkeypatch)
    carried._rewrite(
        tmp_path,
        q_entry,
        lambda payload: payload["rows"][0].update(start="2040-02-30"),
    )
    with carried._refusal(carried.PageError, "event_start_invalid"):
        dated(tmp_path, q_entry, expected=carried._pair(tmp_path, q_entry))
    pattern = _event_columns()["start"]["pattern"]
    assert re.fullmatch(pattern, "2040-02-30") is not None
