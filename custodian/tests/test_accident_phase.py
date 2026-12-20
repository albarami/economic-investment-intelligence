"""ACQ38 B5/B6. Invented selected inputs, real readers and independent review."""

from __future__ import annotations

import json
import shutil
import sys
from copy import deepcopy
from dataclasses import replace
from datetime import date
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import pytest
from custodian.tests.test_accident_producer import (
    ZONE_REFUSALS,
    _expected,
    _refusal_rows,
    _zone_missing,
    selected_phase,
)
from hypothesis import given
from hypothesis import strategies as st
from public_assembly_fixture import approve, dump, inputs

from eii_core.manifest import canonical_json
from eii_custodian.publicdata import assembly_reports as reports
from eii_custodian.publicdata import completeness
from eii_custodian.publicdata.accident_producer import build_accident_zones
from eii_custodian.publicdata.accident_start import (
    AccidentStartRefused,
    accident_start_check,
)
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_io import read_object, record_encoder
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.release import assembly, producer, spec_draft

_PHASE = "accident_zones"
_FILE = "assembly/accident_zones.json"
_TABLE = "pub_accident_zone"
_LEGACY = (
    "reviewed_selections",
    "frame",
    "spine_graph",
    "gis_property_singles",
    "fsq",
    "series_stage",
    "additions",
    "busyness",
    "artefacts",
    "routing",
)
_ORDER = (*_LEGACY, _PHASE)


@pytest.fixture
def selected(tmp_path, monkeypatch):
    """Independent positive scope, with a second table that survives an omission."""
    cache = tmp_path / "cache"
    spec = inputs(cache)
    state, snapshot = selected_phase(tmp_path, monkeypatch, zoned_only=True)
    base = "INVENTED-source"
    other = json.loads((cache / "assembly/gis_property_singles.json").read_bytes())
    state.receipts[base] = other["source_chain"][base]
    state.table_sources["zone"] = {base}
    state.record("frame", {"tables": {"zone": state.tables["zone"]}})
    listing = {
        base: {
            "format": "sidecar",
            "receipt": spec["sources"][base]["receipt"]["path"],
            "body": spec["sources"][base]["body"]["path"],
        },
        "accident": {
            "format": "sidecar",
            "receipt": snapshot.receipt_path.relative_to(cache).as_posix(),
            "body": snapshot.path.relative_to(cache).as_posix(),
        },
    }
    return cache, spec["scalars"], listing


def _reviewed_spec(selected):
    """Supply the required order explicitly to isolate later checks on U."""
    cache, scalars, listing = selected
    with patch.object(spec_draft, "PHASES", _ORDER):
        spec = spec_draft.draft(cache, listing)
    assert spec.pop("omitted_empty_tables") == []
    assert spec.pop("unresolved_columns") == []
    spec["scalars"] = scalars
    (item,) = [table for table in spec["tables"] if table["name"] == _TABLE]
    assert item["phase"] == _PHASE and item["source_keys"] == ["accident"]
    columns = {col["name"]: col for col in item["columns"]}
    assert columns["accident_count"]["nullable"] and columns["zone_code"]["nullable"]
    columns["as_of"]["logical_type"] = "date"
    item["columns"] = [
        columns[key]
        for key in (
            "source_zone",
            "period",
            "zone_code",
            "accident_count",
            "coverage_key",
            "as_of",
            "source_id",
        )
    ]
    dump(cache / producer.SPEC, spec)
    return spec


def _envelope(selected):
    cache, _, _ = selected
    _reviewed_spec(selected)
    with patch.object(producer, "PHASES", _ORDER):
        candidate = approve(cache)
        document = producer.produce(cache)
    assert document == candidate == assembly.read_assembly(cache)
    phase = json.loads((cache / _FILE).read_bytes())
    assert document["files"][_FILE] == sha256_hex((cache / _FILE).read_bytes())
    assert phase["years"] == ["2031", "2032"]
    (table,) = [item for item in document["tables"] if item["name"] == _TABLE]
    assert table["rows"] == phase["tables"][_TABLE]
    assert accident_start_check(cache)["state"] == "start_allowed"
    return document


@pytest.mark.parametrize("reader", ["draft", "producer"])
def test_effective_phase_order(selected, reader):
    cache, _, listing = selected
    assert producer.PHASES == _LEGACY
    _reviewed_spec(selected)
    module = spec_draft if reader == "draft" else producer
    refusal = None
    with patch.object(module, "_phase", wraps=module._phase) as seen:
        try:
            if reader == "draft":
                spec_draft._document(cache, listing)
            else:
                producer.prepare(cache)
        except ValueError as error:
            refusal = str(error)
    order = tuple(call.args[1] for call in seen.call_args_list)
    assert (order[: len(_ORDER)], order.count(_PHASE), refusal) == (_ORDER, 1, None)


def test_versioned_accident_transform(selected):
    candidate = _envelope(selected)
    lineage = next(t for t in candidate["tables"] if t["name"] == "fact_lineage")
    edges = [row for row in lineage["rows"] if row["table_name"] == _TABLE]
    assert [row["transform"] for row in edges] == [
        "eii_custodian.publicdata.accident_producer.build_accident_zones@2"
    ]


def test_accident_phase_version_one_is_refused(selected):
    cache, _, _ = selected
    _reviewed_spec(selected)
    path = cache / _FILE
    phase = json.loads(path.read_bytes())
    phase["method_version"] = "1"
    dump(path, phase)
    with (
        patch.object(producer, "PHASES", _ORDER),
        pytest.raises(ValueError, match=r"^producer_chain_incomplete$"),
    ):
        producer.prepare(cache)


@pytest.mark.parametrize("reader", ["draft", "producer"])
def test_both_discovery_paths_require_owner(selected, reader):
    cache, _, listing = selected
    module = spec_draft if reader == "draft" else producer
    _reviewed_spec(selected)
    with (
        patch.object(module, "PHASES", _LEGACY),
        pytest.raises(ValueError, match=r"^phase_owner_missing$"),
    ):
        if reader == "draft":
            spec_draft._document(cache, listing)
        else:
            producer.prepare(cache)


@pytest.mark.parametrize("reader", ["draft", "producer"])
@pytest.mark.parametrize(
    ("plant", "reason"),
    [
        ("file", "phase_output_missing"),
        ("table", "phase_table_missing"),
        ("empty", "phase_table_empty"),
    ],
)
def test_required_phase_reader(selected, reader, plant, reason):
    cache, _, _ = selected
    path = cache / _FILE
    phase = json.loads(path.read_bytes())
    if plant == "file":
        path.unlink()
    else:
        if plant == "table":
            del phase["tables"][_TABLE]
        else:
            phase["tables"][_TABLE] = []
        dump(path, phase)
    assert accident_start_check(cache)["state"] == "start_allowed"
    with pytest.raises(ValueError, match=f"^{reason}$"):
        if reader == "draft":
            spec_draft._phase(cache, _PHASE, {})
        else:
            producer._phase(cache, _PHASE, {}, {})


@pytest.mark.parametrize(
    ("plant", "reason"),
    [
        ("spec", "producer_chain_incomplete"),
        ("owner", "producer_schema_refused"),
        ("both", "phase_output_missing"),
    ],
)
def test_spec_cannot_drop_or_reassign_accident(selected, plant, reason):
    cache, _, _ = selected
    spec = _reviewed_spec(selected)
    item = next(t for t in spec["tables"] if t["name"] == _TABLE)
    if plant == "owner":
        item["phase"] = "frame"
    else:
        spec["tables"].remove(item)
    if plant == "both":
        (cache / _FILE).unlink()
    dump(cache / producer.SPEC, spec)
    with (
        patch.object(producer, "PHASES", _ORDER),
        pytest.raises(ValueError, match=f"^{reason}$"),
    ):
        producer.prepare(cache)
    assert not (cache / "assembly/release_candidate.json").exists()


def _review_omission(cache, document, plant, direct):
    if direct:
        (cache / producer.SPEC).unlink()
        del document["files"][producer.SPEC]
    tables = document["tables"]
    item = next(t for t in tables if t["name"] == _TABLE)
    if plant == "table":
        tables.remove(item)
    elif plant == "listing":
        del document["files"][_FILE]
        assert (cache / _FILE).is_file()
    elif plant == "shape":
        document["tables"] = {}
    elif plant == "duplicate":
        tables.append(item)
    review = json.loads((cache / producer.APPROVAL).read_bytes())
    review["input_sha256"] = sha256_hex(canonical_json(document).encode())
    dump(cache / "assembly/release_review.json", review)
    dump(cache / "assembly/release.json", document)
    assert assembly.read_assembly(cache) == document


@pytest.mark.parametrize("direct", [False, True], ids=["helper", "no-spec"])
@pytest.mark.parametrize(
    ("plant", "reason"),
    [
        ("table", "phase_table_missing"),
        ("listing", "phase_output_missing"),
        ("shape", "phase_table_shape"),
        ("duplicate", "phase_table_shape"),
    ],
)
def test_selected_envelope_cannot_omit_table(selected, direct, plant, reason):
    cache, _, _ = selected
    document = _envelope(selected)
    _review_omission(cache, document, plant, direct)
    destination = cache.parent / "SYN-unpublished"
    observed = None
    with (
        patch.object(assembly, "decode", wraps=assembly.decode) as decode,
        patch.object(assembly, "write_public_only") as publish,
    ):
        try:
            if direct:
                assembly.build(cache, destination)
            else:
                assembly._block_accident_start(cache, document)
        except ValueError as error:
            observed = str(error)
    assert not destination.exists()
    assert (observed, decode.call_count, publish.call_count) == (reason, 0, 0)


def test_selected_envelope_control(selected):
    cache, _, _ = selected
    document = _envelope(selected)
    assembly._block_accident_start(cache, document)
    with (
        patch.object(assembly, "decode", wraps=assembly.decode) as decode,
        patch.object(assembly, "write_public_only", return_value="SYN") as write,
    ):
        assert assembly.build(cache, cache.parent / "SYN-output") == "SYN"
    assert decode.called and write.call_count == 1
    (table,) = [t for t in write.call_args.args[3] if t.name == _TABLE]
    assert [row["accident_count"] for row in table.rows] == [5, 4, 0, None]


def _pending(tmp_path, monkeypatch, *, reviewed=True, rows=None):
    """Invented dependencies of the full audit. Other sources remain pending."""
    from custodian.tests.singles_entries import _registry, bank_credit_entry
    from custodian.tests.test_accident_producer import _ready
    from custodian.tests.test_source_completeness import receipt

    from eii_custodian.publicdata import accident_start
    from eii_custodian.publicdata.assembly_intake import write_intake_evidence
    from eii_custodian.publicdata.fetch.build import BuildOutcome

    state, snapshot, cache = _ready(
        tmp_path,
        monkeypatch,
        rows=rows,
        active=True,
        completed=False,
        write_review=reviewed,
    )
    for name in (
        "s2_t13_confirmation.yaml",
        "s2_t19_confirmation.yaml",
        "places_fsq_policy.yaml",
    ):
        shutil.copyfile(Path("custodian/publicdata/review") / name, state.review / name)
    state.stamp = snapshot.sidecar["retrieved_utc"]
    spans = {k: list(v) for k, v in accident_start.load_partition_spans().items()}
    write_intake_evidence(
        cache, {"accident_spans": spans}, state.seed, state.stamp, awards_selected=False
    )
    state.fetcher = lambda: BuildOutcome((), None)
    state.fetch_archive()
    zones = state.tables.pop("zone")
    state.reviewed_selections()
    state.entries = _registry()
    frame = next(row for row in state.entries if row.key == "bnd_hdx")
    state.receipts[frame.key] = receipt(frame)
    for name in frame.release_tables:
        state.table(name, zones if name == "zone" else [], (frame.key,))
    state.record("frame", {"tables": state.tables.copy()})
    bank = bank_credit_entry()
    state.receipts[bank.key] = receipt(bank)
    rows = [{"period": "2031", "value": str(i)} for i in range(25)]
    state.table("pub_bank_credit", rows, (bank.key,))
    state.record("gis_property_singles", {"tables": {"pub_bank_credit": rows}})
    return state


def test_null_zone_preflight_reconciles_each_year(tmp_path, monkeypatch):
    phase = _module()
    assert phase is not None
    state = _pending(tmp_path, monkeypatch)
    pending = phase.preflight(state, phase.declaration(), reports.DRAW_PHASES)
    assert pending.rows == _expected(date(2031, 5, 6))
    assert pending.zone_missing == _zone_missing()


def test_null_only_year_dispatches_with_source_years(tmp_path, monkeypatch):
    rows = [
        {"accident_year": "2031", "zone": 51, "total": 2},
        {"accident_year": "2031", "zone": None, "total": 7},
        {"accident_year": "2032", "zone": None, "total": 8},
        {"accident_year": "2032", "zone": None, "total": 9},
    ]
    state = _pending(tmp_path, monkeypatch, rows=rows)
    state.final_audit()
    record = read_object(state.cache, _FILE)
    audit = read_object(state.cache, "assembly/final_audit.json")
    proof = audit["derived_phases"][_PHASE]
    expected_missing = {
        "2031": {"read": 2, "passed": 1, "null": 1},
        "2032": {"read": 2, "passed": 0, "null": 2},
    }
    assert record["years"] == proof["years"] == ["2031", "2032"]
    assert record["zone_missing"] == proof["zone_missing"] == expected_missing
    assert (
        json.loads(record_encoder().encode(state.tables[_TABLE]))
        == record["tables"][_TABLE]
    )
    assert [row["period"] for row in state.tables[_TABLE]] == ["2031"]
    from eii_custodian.publicdata.accident_producer import binding_agrees

    binding_agrees(state.cache, proof)


@pytest.mark.parametrize(("case", "reason"), ZONE_REFUSALS)
def test_zone_and_null_zone_refusals_reach_preflight(
    tmp_path, monkeypatch, case, reason
):
    phase = _module()
    assert phase is not None
    state = _pending(tmp_path, monkeypatch)
    monkeypatch.setattr(
        phase,
        "validate_pages",
        lambda *_: (_refusal_rows(case), ["2031", "2032"]),
    )
    from eii_custodian.publicdata.accidents import AccidentRefusal

    with pytest.raises(AccidentRefusal, match="^" + reason + "$"):
        phase.preflight(state, phase.declaration(), reports.DRAW_PHASES)
    assert _TABLE not in state.tables


def _module():
    name = "eii_custodian.publicdata.accident_phase"
    return import_module(name) if find_spec(name) else None


def _audit_calls(state):
    """Count calls to the real function, including a second empty invocation."""
    events = []
    previous = sys.getprofile()

    def observe(frame, event, arg):
        if event == "call":
            if frame.f_code is build_accident_zones.__code__:
                events.append("producer")
            if frame.f_code is state.record.__func__.__code__:
                events.append(frame.f_locals["phase"])
            if frame.f_code is completeness.check.__code__:
                events.append(("base", deepcopy(frame.f_locals["outputs"])))

    try:
        sys.setprofile(observe)
        result = state.final_audit()
    finally:
        sys.setprofile(previous)
    assert set(result) == {"assembly/final_audit.json"}
    return events


def test_late_audit_once(tmp_path, monkeypatch):
    state = _pending(tmp_path, monkeypatch)
    entry = next(e for e in state.entries if e.key == "accident")
    receipt = deepcopy(state.receipts["accident"])
    assert entry.release_tables == () and receipt["release_tables"] == []
    before = state.files.copy()
    base = deepcopy(state.source_tables)
    events = _audit_calls(state)
    assert events.count("producer") == 1
    assert events[0] == ("base", base)
    assert [e for e in events if isinstance(e, str)] == [
        "producer",
        _PHASE,
        "final_audit",
    ]
    assert all(e == ("base", base) for e in events if isinstance(e, tuple))
    assert state.source_tables == {**base, "accident": [_TABLE]}
    assert state.table_sources[_TABLE] == {"accident"}
    assert state.receipts["accident"] == receipt
    assert entry.release_tables == ()
    assert state.files.keys() - before.keys() == {_FILE, "assembly/final_audit.json"}
    assert all(state.files[name] == digest for name, digest in before.items())
    assert state.tables[_TABLE] == _expected(date(2031, 5, 6))
    audit = read_object(state.cache, "assembly/final_audit.json")
    assert [r for r in audit["completeness"] if r["id"] == "accident"] == [
        {"id": "accident", "state": "in use", "reason": ""}
    ]
    assert set(audit["derived_phases"]) == {_PHASE}
    proof = audit["derived_phases"][_PHASE]
    assert proof["executions"] == 1 and proof["output"] == _FILE
    assert proof["output_sha256"] == sha256_hex((state.cache / _FILE).read_bytes())
    assert proof["descriptor_sha256"] == sha256_hex(
        canonical_json(proof["descriptor"]).encode()
    )
    assert proof["input_sha256"] == sha256_hex(canonical_json(proof["inputs"]).encode())
    assert proof["rows_sha256"] == sha256_hex(
        canonical_json(read_object(state.cache, _FILE)["tables"][_TABLE]).encode()
    )
    assert proof["row_count"] == 4 and proof["years"] == ["2031", "2032"]
    assert proof["identity"] == state.selected["accident"]
    assert proof["sha256"] == receipt["sha256"]
    assert proof["retrieved_utc"] == receipt["retrieved_utc"]
    assert proof["zone_missing"] == _zone_missing()
    assert read_object(state.cache, _FILE)["zone_missing"] == proof["zone_missing"]
    assert proof["schema"] == proof["descriptor"]["schema"]
    for name, prop in (
        ("snapshot_pins.json", "pins_sha256"),
        ("assembly/frame.json", "frame_sha256"),
        ("assembly/reviewed_selections.json", "selections_sha256"),
        ("assembly/intake_evidence.json", "intake_sha256"),
        ("accident/index/" + proof["identity"] + ".json", "index_sha256"),
    ):
        assert proof["inputs"][prop] == sha256_hex((state.cache / name).read_bytes())
    state.draw()
    assert len(state.reports()) == 7
    # The other sources are incomplete. The phase grants no gate credit.
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        reports.require_complete(audit)


@pytest.mark.parametrize("reviewed", [True, False])
def test_draw_reaches_accident(tmp_path, monkeypatch, reviewed):
    state = _pending(tmp_path, monkeypatch, reviewed=reviewed)
    state.final_audit()
    readers = reports.draw_tables(state)
    assert _TABLE in readers
    figures = readers[_TABLE]()
    assert [(f.figure_id, f.kind, f.value) for f in figures] == (
        [
            (f"{_TABLE}:{i}:accident_count", "count", str(v))
            for i, v in enumerate((5, 4, 0))
        ]
        if reviewed
        else []
    )
    assert all(f.source_id == "accident" for f in figures)
    assert not any(item["table"] == _TABLE for item in state.draw_exclusions)


@pytest.mark.parametrize(
    "figure,kind", [("PUB-72", "mismatch"), ("PUB-71", "unrecorded")]
)
def test_regression_precedes_accident(tmp_path, monkeypatch, figure, kind):
    from custodian.tests.test_assembly_section10 import _plant

    state = _pending(tmp_path, monkeypatch)
    _plant(state.cache, figure, kind)
    with pytest.raises(AssemblyError, match=r"^assembly_regression_refused$"):
        state.final_audit()
    assert _TABLE not in state.tables and not (state.cache / _FILE).exists()
    assert not (state.cache / "assembly/final_audit.json").exists()
    (state.cache / "series/regression" / (figure + ".json")).unlink()
    assert _audit_calls(state).count("producer") == 1
    assert figure in state.audit["regressions"]["missing"]


def test_phase_required_before_call(tmp_path, monkeypatch):
    phase = _module()
    assert phase is not None and len(phase.POST_FETCH_PHASES) == 1
    (row,) = phase.POST_FETCH_PHASES
    assert row.dispatch is build_accident_zones
    assert (row.version, row.parent, row.name, row.required) == (
        "v1",
        "final_audit",
        _PHASE,
        True,
    )
    assert (row.key, row.source_id, row.kind) == (
        "accident",
        "accident",
        "portal_dataset",
    )
    assert row.output == _FILE and row.source_keys == ("accident",)
    assert row.derived_release_tables == (_TABLE,)
    assert (row.method, row.method_version) == ("public-assembly.accident_zones", "2")
    assert [(c.name, c.logical_type, c.nullable) for c in row.schema] == [
        ("source_zone", "string", False),
        ("period", "string", False),
        ("zone_code", "string", True),
        ("accident_count", "int", True),
        ("coverage_key", "string", False),
        ("as_of", "date", False),
        ("source_id", "string", False),
    ]
    state = _pending(tmp_path, monkeypatch)
    for plan in (
        (),
        (row, row),
        (replace(row, output="assembly/frame.json"),),
        (replace(row, dispatch=state.record),),
        (replace(row, inputs=row.inputs[1:]),),
        (replace(row, parent="draw"),),
        (replace(row, version="v2"),),
        (replace(row, schema=row.schema[:-1]),),
        (replace(row, required=False),),
        (replace(row, derived_release_tables=()),),
    ):
        with patch.object(phase, "POST_FETCH_PHASES", plan):
            with pytest.raises(AssemblyError, match=r"^phase_manifest_invalid$"):
                state.final_audit()
        assert _TABLE not in state.tables and not (state.cache / _FILE).exists()


@given(st.text(max_size=96))
def test_output_is_closed(suffix):
    phase = _module()
    assert phase is not None
    (row,) = phase.POST_FETCH_PHASES
    plan = (replace(row, output=_FILE + suffix),)
    with patch.object(phase, "POST_FETCH_PHASES", plan):
        if suffix:
            with pytest.raises(AssemblyError, match=r"^phase_manifest_invalid$"):
                phase.declaration()
        else:
            assert phase.declaration() == row


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("source", "phase_source_invalid"),
        ("fetch", "phase_dependency_missing"),
        ("intake", "phase_dependency_missing"),
        ("frame", "phase_dependency_missing"),
        ("pin", "accident_selection_missing"),
        ("read", "accident_binding_disagreement"),
        ("retrieval", "accident_binding_disagreement"),
        ("before", "source_completeness: output tables"),
        ("receipt", "source_receipt_missing: field=release_tables"),
        ("owner", "phase_owner_invalid"),
        ("stale", "phase_output_exists"),
        ("draw", "phase_draw_missing"),
        ("release", "phase_release_missing"),
        ("catalogue", "phase_catalogue_invalid"),
    ],
)
def test_required_inputs(tmp_path, monkeypatch, plant, reason):
    phase = _module()
    assert phase is not None
    state = _pending(tmp_path, monkeypatch)
    if plant == "source":
        state.entries = tuple(e for e in state.entries if e.key != "accident")
    elif plant == "fetch":
        state.fetched = None
    elif plant == "intake":
        (state.cache / "assembly/intake_evidence.json").unlink()
    elif plant == "frame":
        state.tables["zone"] = [{"zone_code": "INVENTED-other"}]
    elif plant == "pin":
        (state.cache / "snapshot_pins.json").unlink()
    elif plant == "read":
        state.selection_reads["accident"] = (state.selected["accident"], "b" * 64)
    elif plant == "retrieval":
        state.receipts["accident"]["retrieved_utc"] = "2031-05-07T07:08:09Z"
    elif plant == "before":
        state.source_tables["accident"] = ["pub_bank_credit"]
    elif plant == "receipt":
        state.receipts["accident"]["release_tables"] = [_TABLE]
    elif plant == "owner":
        state.table_sources[_TABLE] = {"bnd_hdx"}
    elif plant == "stale":
        (state.cache / _FILE).write_text("{}")
    elif plant == "draw":
        monkeypatch.setattr(reports, "DRAW_PHASES", reports.DRAW_PHASES[:-1])
    elif plant == "release":
        monkeypatch.setattr(spec_draft, "_effective_phases", lambda *_: _LEGACY)
    elif plant == "catalogue":
        monkeypatch.setattr(phase, "by_name", lambda name: None)
    with pytest.raises(AssemblyError, match=f"^{reason}$"):
        state.final_audit()
    assert _TABLE not in state.tables
    assert not (state.cache / "assembly/final_audit.json").exists()


def _mutate_record(record, plant):
    if plant == "table":
        record["tables"].pop(_TABLE)
    elif plant == "empty":
        record["tables"][_TABLE] = []
    elif plant == "extra-table":
        record["tables"]["invented"] = []
    elif plant == "owner":
        record["table_sources"][_TABLE] = ["bnd_hdx"]
    elif plant == "chain":
        record["source_chain"]["accident"]["retrieved_utc"] = "2032-01-01T00:00:00Z"
    elif plant == "zone_missing":
        record["zone_missing"]["2031"]["null"] = 0
    elif plant == "zone_missing_bool":
        record["zone_missing"]["2031"]["null"] = True
    elif plant == "zone_missing_float":
        record["zone_missing"]["2031"]["null"] = 1.0
    elif plant in {"identity", "sha256", "years", "method", "method_version", "state"}:
        record[plant] = ["2031"] if plant == "years" else "b" * 64
    else:
        row = record["tables"][_TABLE][0]
        row[plant] = {
            "accident_count": 6,
            "as_of": date(2031, 5, 7),
            "source_id": "invented",
            "period": "2032",
        }[plant]


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("no-result", "phase_output_missing"),
        ("no-file", "phase_output_missing"),
        ("extra", "phase_output_set"),
        ("extra-file", "phase_output_set"),
        ("disk", "assembly_output_invalid"),
        ("held", "assembly_draw_held_rows_changed"),
        ("table", "phase_table_missing"),
        ("empty", "phase_table_empty"),
        ("extra-table", "phase_owner_invalid"),
        ("owner", "phase_owner_invalid"),
        ("another-owner", "phase_owner_invalid"),
        ("chain", "phase_rows_disagree"),
        ("zone_missing", "phase_rows_disagree"),
        ("zone_missing_bool", "phase_rows_disagree"),
        ("zone_missing_float", "phase_rows_disagree"),
        ("method", "phase_rows_disagree"),
        ("method_version", "phase_rows_disagree"),
        ("state", "phase_rows_disagree"),
        ("identity", "accident_binding_disagreement"),
        ("sha256", "accident_binding_disagreement"),
        ("years", "accident_binding_disagreement"),
        ("period", "phase_rows_disagree"),
        ("source_id", "phase_rows_disagree"),
        ("as_of", "phase_rows_disagree"),
        ("accident_count", "phase_rows_disagree"),
        ("previous", "phase_evidence_changed"),
    ],
)
def test_phase_output_exact(tmp_path, monkeypatch, plant, reason):
    phase = _module()
    assert phase is not None
    state = _pending(tmp_path, monkeypatch)
    record = state.record

    def changed(name, value):
        if name != _PHASE:
            return record(name, value)
        if plant in {
            "table",
            "empty",
            "extra-table",
            "owner",
            "chain",
            "zone_missing",
            "zone_missing_bool",
            "zone_missing_float",
            "method",
            "method_version",
            "state",
            "identity",
            "sha256",
            "years",
            "period",
            "source_id",
            "as_of",
            "accident_count",
        }:
            # Mutate before hashing so disk and held bytes still agree.
            from eii_custodian.publicdata import assembly_adapters as adapters

            write = adapters.write_record

            def changed_write(root, path, data):
                _mutate_record(data, plant)
                return write(root, path, data)

            with patch.object(adapters, "write_record", changed_write):
                return record(name, value)
        result = record(name, value)
        path = state.cache / _FILE
        if plant == "no-result":
            return {}
        if plant == "no-file":
            path.unlink()
        if plant == "extra":
            result["assembly/unowned.json"] = "a" * 64
        if plant == "extra-file":
            (path.parent / "unowned.json").write_text("{}")
        if plant == "disk":
            path.write_bytes(path.read_bytes() + b" ")
        if plant == "held":
            state.held_phases[_FILE].data["tables"][_TABLE][0]["period"] = "2032"
        if plant == "another-owner":
            state.source_tables["bnd_hdx"].append(_TABLE)
        if plant == "previous":
            state.receipts["bnd_hdx"]["sha256"] = "f" * 64
        return result

    monkeypatch.setattr(state, "record", changed)
    with pytest.raises(AssemblyError, match=f"^{reason}$"):
        state.final_audit()
    assert not (state.cache / "assembly/final_audit.json").exists()


@pytest.mark.parametrize("missing", ["phase", "descriptor_sha256", "file", "table"])
def test_draw_requires_proof(tmp_path, monkeypatch, missing):
    state = _pending(tmp_path, monkeypatch)
    state.final_audit()
    assert "derived_phases" in state.audit
    proof = state.audit["derived_phases"]
    if missing == "phase":
        del proof[_PHASE]
    elif missing == "descriptor_sha256":
        del proof[_PHASE][missing]
    elif missing == "file":
        (state.cache / _FILE).unlink()
    else:
        del state.tables[_TABLE]
    with pytest.raises(AssemblyError, match=r"^phase_draw_missing$"):
        reports.draw_tables(state)


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("row_count", "accident_partition_count"),
        ("slice", "accident_partition_year"),
        ("page", "accident_partition_span"),
        ("plan", "accident_plan_changed"),
        ("digest", "accident_partition_hash"),
        ("url", "accident_receipt_invalid"),
    ],
)
def test_selected_pages(tmp_path, monkeypatch, plant, reason):
    phase = _module()
    assert phase is not None
    state = _pending(tmp_path, monkeypatch)
    identity = state.selected["accident"]
    body = read_snapshot(state.cache / "accident", identity).body
    side = state.receipts["accident"]
    requests = side["requests"]
    if plant == "row_count":
        side["row_count"] += 1
    elif plant == "slice":
        requests[2:] = reversed(requests[2:])
    elif plant == "page":
        requests[2]["bytes"] = 0
    elif plant == "plan":
        requests[1]["row_count"] += 1
    elif plant == "digest":
        requests[3]["sha256"] = requests[2]["sha256"]
    else:
        requests[0]["url"] = "https://example.invalid/other"
    with pytest.raises((AssemblyError, AccidentStartRefused), match=f"^{reason}$"):
        phase.validate_pages(
            next(e for e in state.entries if e.key == "accident"),
            side,
            body,
            phase.start.load_partition_spans(),
        )


def test_second_dispatch_refused(tmp_path, monkeypatch):
    phase = _module()
    assert phase is not None
    state = _pending(tmp_path, monkeypatch)
    calls = []
    dispatch = phase.dispatch

    def capture(*args):
        calls.append(args)
        return dispatch(*args)

    monkeypatch.setattr(phase, "dispatch", capture)
    state.final_audit()
    assert len(calls) == 1
    before = (state.cache / _FILE).read_bytes()
    with pytest.raises(AssemblyError, match=r"^phase_already_dispatched$"):
        dispatch(*calls[0])
    assert (state.cache / _FILE).read_bytes() == before


def test_draw_still_refuses_unknown_number(tmp_path, monkeypatch):
    state = _pending(tmp_path, monkeypatch)
    state.final_audit()
    assert _TABLE in state.tables
    original = reports._draw_row_sources

    def at_classifier(build, table, data):
        sources = original(build, table, data)
        if table == _TABLE:
            data["tables"][table][0]["new_count"] = 1
        return sources

    with (
        patch.object(reports, "_draw_row_sources", at_classifier),
        pytest.raises(AssemblyError, match=r"^assembly_draw_field_unknown$"),
    ):
        reports.draw_tables(state)


def test_persisted_selection_date_is_independent(tmp_path, monkeypatch):
    state = _pending(tmp_path, monkeypatch)
    path = "assembly/reviewed_selections.json"
    evidence = read_object(state.cache, path)
    evidence["source_chain"]["accident"]["retrieved_utc"] = "2031-05-07T07:08:09Z"
    state.files[path] = dump(state.cache / path, evidence)
    with pytest.raises(AssemblyError, match=r"^accident_binding_disagreement$"):
        state.final_audit()
    assert not (state.cache / _FILE).exists()


def test_rebound_descriptor_is_checked_at_draw(tmp_path, monkeypatch):
    state = _pending(tmp_path, monkeypatch)
    state.final_audit()
    proof = state.audit["derived_phases"][_PHASE]
    proof["descriptor_sha256"] = "d" * 64
    state.record("final_audit", state.audit)
    with pytest.raises(AssemblyError, match=r"^phase_draw_missing$"):
        reports.draw_tables(state)


def test_no_signals_cannot_cancel_full_scope(tmp_path):
    from custodian.tests.test_production_adapters import context

    from eii_custodian.publicdata.fetch.build import BuildOutcome

    state = context(tmp_path)
    state.fetcher = lambda: BuildOutcome((), None)
    state.stamp = state.clock()
    state.fetch_archive()
    with pytest.raises(AssemblyError, match=r"^phase_source_invalid$"):
        state.final_audit()
    assert not (tmp_path / "assembly/final_audit.json").exists()


def test_diagnostic_cannot_pass_without_phase():
    check = getattr(reports, "_require_failed_diagnostic", None)
    assert check is not None
    row = {"id": "accident", "state": "in use", "reason": ""}
    with pytest.raises(AssemblyError, match=r"^phase_dependency_missing$"):
        check([row])


def test_source_is_unique():
    phase = _module()
    assert phase is not None
    entry = next(e for e in phase.load_registry() if e.key == "accident")
    assert phase._source((entry,)) == entry
    with pytest.raises(AssemblyError, match=r"^phase_source_invalid$"):
        phase._source((entry, entry))


def test_pin_alone_activates_scope(tmp_path):
    from custodian.tests.test_production_adapters import context

    state = context(tmp_path)
    assert not reports._needs_phase(state)
    dump(state.cache / "snapshot_pins.json", {"accident": "d" * 64})
    assert reports._needs_phase(state)
    with pytest.raises(AssemblyError, match=r"^phase_source_invalid$"):
        state.final_audit()
