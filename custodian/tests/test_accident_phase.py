"""ACQ38 B5/B6. Invented selected inputs, real readers and independent review."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from custodian.tests.test_accident_producer import selected_phase
from public_assembly_fixture import approve, dump, inputs

from eii_core.manifest import canonical_json
from eii_custodian.publicdata.accident_start import accident_start_check
from eii_custodian.publicdata.fetch.receipts import sha256_hex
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
    state, snapshot = selected_phase(tmp_path, monkeypatch)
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
        "eii_custodian.publicdata.accident_producer.build_accident_zones@1"
    ]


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
