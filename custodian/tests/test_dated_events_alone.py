"""Invented independent-calendar cases; no page or archive is fetched."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests import test_s4_t08_dated_events as carried
from custodian.tests.test_production_adapters import context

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
