"""Invented S2 outputs and receipts exercise the production envelope adapter."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from custodian.tests.test_frame_live_survivors import _build, _world
from hypothesis import example, given, settings
from hypothesis import strategies as st
from public_assembly_fixture import approve, dump, inputs

from eii_core.manifest import ColumnSpec, by_name
from eii_custodian.publicdata.fetch import private_use
from eii_custodian.publicdata.fetch.registry import PUBLIC_RECEIPT_KINDS, load_registry
from eii_custodian.publicdata.frame import live
from eii_custodian.publicdata.grids.build import (
    FACT_LINEAGE,
    SOURCE_REGISTRY,
    GridResult,
)
from eii_custodian.release import producer
from eii_custodian.release.assembly import read_assembly

BANK_ROW = dict(
    activity_key="INVENTED-activity",
    period="2026",
    value="25.00",
    source_id="INVENTED-source",
)


@pytest.fixture(scope="module")
def warm_frame_entry_cache(tmp_path_factory):
    with tempfile.TemporaryDirectory(
        prefix="INVENTED-warm-", dir=tmp_path_factory.getbasetemp()
    ) as folder:
        _world(Path(folder))


def frame_with_grids(tmp_path, tables, lineage_names):
    with tempfile.TemporaryDirectory(prefix="INVENTED-frame-", dir=tmp_path) as folder:
        prepared = _world(Path(folder))
        grids = GridResult(
            {
                **tables,
                **{name: [{"INVENTED-lineage": name}] for name in lineage_names},
            },
            {},
            {},
        )
        with patch.object(live, "build_grids", return_value=grids):
            return _build(prepared, Path(folder) / "output")


@pytest.mark.parametrize("lineage_name", [FACT_LINEAGE, SOURCE_REGISTRY])
def test_frame_keeps_each_grid_lineage_by_product(tmp_path, lineage_name):
    rows = [dict(cell=1, period="2026-01")]
    result = frame_with_grids(tmp_path, {"pub_night_lights": rows}, [lineage_name])
    assert result.tables[lineage_name] == [{"INVENTED-lineage": lineage_name}]
    assert result.tables["pub_night_lights"] == rows


@settings(deadline=None)
@given(
    tables=st.dictionaries(
        st.text(alphabet="abc", max_size=4).map("INVENTED-grid-".__add__),
        st.just([{"INVENTED-value": "INVENTED-row"}]),
        max_size=4,
    )
)
@example({})
@example({"INVENTED-grid-a": [{"INVENTED-value": "INVENTED-row"}]})
def test_frame_preserves_every_grid_table(
    tmp_path_factory, warm_frame_entry_cache, tables
):
    lineage = {
        name: [{"INVENTED-lineage": name}] for name in (FACT_LINEAGE, SOURCE_REGISTRY)
    }
    with tempfile.TemporaryDirectory(
        prefix="INVENTED-property-", dir=tmp_path_factory.getbasetemp()
    ) as folder:
        result = frame_with_grids(Path(folder), tables, list(lineage))
    assert all(result.tables[name] == rows for name, rows in tables.items())
    assert all(result.tables[name] == rows for name, rows in lineage.items())


def test_frame_record_to_producer_ignores_grid_by_products(tmp_path):
    rows = [dict(cell=1, period="2026-01")]
    frame = frame_with_grids(
        tmp_path,
        {"pub_night_lights": rows},
        [FACT_LINEAGE, SOURCE_REGISTRY],
    )
    cache = tmp_path / "INVENTED-cache"
    spec = inputs(cache)
    phase = json.loads((cache / "assembly/gis_property_singles.json").read_bytes())
    dump(
        cache / "assembly/frame.json",
        dict(
            method="public-assembly.frame",
            method_version="1",
            source_chain=phase["source_chain"],
            table_sources={"pub_night_lights": ["INVENTED-source"]},
            tables={
                name: frame.tables[name]
                for name in ("pub_night_lights", FACT_LINEAGE, SOURCE_REGISTRY)
            },
        ),
    )
    spec["tables"].append(
        dict(
            name="pub_night_lights",
            phase="frame",
            columns=[
                dict(name="cell", logical_type="cell", nullable=False),
                dict(name="period", logical_type="month", nullable=False),
            ],
            source_keys=["INVENTED-source"],
        )
    )
    dump(cache / "review/release_spec.json", spec)
    approve(cache)
    document = producer.produce(cache)
    tables = {item["name"]: item for item in document["tables"]}
    assert tables["pub_night_lights"]["rows"] == [
        dict(cell=1, period="2026-01", source_id="INVENTED-source")
    ]
    chain = tables["fact_lineage"]["rows"]
    assert {item["table_name"] for item in chain} == set(tables)
    edge = next(item for item in chain if item["table_name"] == "pub_night_lights")
    assert edge["source_id"] == "INVENTED-source"
    assert edge["transform"] == (
        "eii_custodian.publicdata.assembly_adapters.Production.frame@1"
    )
    source = next(
        row
        for row in tables["source_registry"]["rows"]
        if row["source_id"] == edge["source_id"]
    )
    assert source["publisher"] == "INVENTED-publisher"
    assert source["licence"] == "INVENTED-licence"
    assert source["retrieved_on"] == "2026-01-02"
    assert source["sha256"] == spec["sources"]["INVENTED-source"]["body"]["sha256"]


def test_same_inputs_produce_identical_envelope_review_and_full_chain(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    spec = inputs(cache)
    expected = approve(cache)
    producer.produce(cache)
    paths = [
        cache / "assembly" / name for name in ("release.json", "release_review.json")
    ]
    first = [path.read_bytes() for path in paths]
    assert read_assembly(cache) == expected
    producer.produce(cache)
    assert [path.read_bytes() for path in paths] == first
    tables = {item["name"]: item for item in expected["tables"]}
    row = tables["pub_bank_credit"]["rows"][0]
    assert row == BANK_ROW
    chain = tables["fact_lineage"]["rows"]
    assert {item["table_name"] for item in chain} == set(tables)
    edge = next(item for item in chain if item["table_name"] == "pub_bank_credit")
    assert edge["transform"] == (
        "eii_custodian.publicdata.assembly_adapters.Production.gis_property_singles@1"
    )
    assert edge["input_class"] == "public"
    source = tables["source_registry"]["rows"][0]
    assert source["sha256"] == spec["sources"]["INVENTED-source"]["body"]["sha256"]
    assert source["publisher"] == "INVENTED-publisher"
    assert source["licence"] == "INVENTED-licence"
    assert source["retrieved_on"] == "2026-01-02"
    assert expected["sources"][0]["source_id"] == edge["source_id"]
    assert "assembly/final_audit.json" in expected["files"]
    for link in spec["sources"]["INVENTED-source"].values():
        if isinstance(link, dict):
            assert expected["files"][link["path"]] == link["sha256"]


def change_receipt(cache, spec, mutate):
    ref = spec["sources"]["INVENTED-source"]["receipt"]
    path = cache / ref["path"]
    receipt = json.loads(path.read_bytes())
    mutate(receipt)
    ref["sha256"] = dump(path, receipt)
    dump(cache / "review/release_spec.json", spec)


def change_phase(cache, mutate):
    path = cache / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    mutate(phase)
    dump(path, phase)


def change_citation(cache, spec, fields):
    """Reseal both copies so a chain comparison cannot mask a receipt guard."""
    change_receipt(cache, spec, lambda receipt: receipt.update(fields))
    change_phase(
        cache, lambda phase: phase["source_chain"]["INVENTED-source"].update(fields)
    )


def refuses_without_candidate(cache, reason):
    with pytest.raises(ValueError, match="^" + reason + "$"):
        producer.prepare(cache)
    for name in ("release_candidate.json", "release.json", "release_review.json"):
        assert not (cache / "assembly" / name).exists()


def two_source_inputs(cache):
    """Two distinct INVENTED receipt/body pairs bound to the same table."""
    from eii_custodian.publicdata.fetch.snapshots import publish_snapshot

    spec = inputs(cache)
    first = spec["sources"]["INVENTED-source"]
    receipt = json.loads((cache / first["receipt"]["path"]).read_bytes())
    receipt.pop("sha256")
    receipt.pop("bytes")
    receipt.update(
        source_id="INVENTED-second",
        key="INVENTED-second",
        title_en="INVENTED-second-series",
        fetch_url="https://invented.invalid/second",
    )
    snapshot = publish_snapshot(cache / "INVENTED-second", "json", b"[]", receipt)
    spec["sources"]["INVENTED-second"] = dict(
        format="sidecar",
        receipt=dict(
            path=snapshot.receipt_path.relative_to(cache).as_posix(),
            sha256=hashlib.sha256(snapshot.receipt_path.read_bytes()).hexdigest(),
        ),
        body=dict(
            path=snapshot.path.relative_to(cache).as_posix(), sha256=snapshot.sha256
        ),
    )
    keys = ["INVENTED-source", "INVENTED-second"]
    spec["tables"][0]["source_keys"] = keys
    dump(cache / "review/release_spec.json", spec)

    def bind(phase):
        phase["source_chain"]["INVENTED-second"] = dict(snapshot.sidecar)
        phase["table_sources"]["pub_bank_credit"] = keys

    change_phase(cache, bind)
    return spec


@pytest.mark.parametrize("link", ["receipt", "body"])
def test_missing_receipt_or_body_is_refused(tmp_path, link):
    spec = inputs(tmp_path)
    (tmp_path / spec["sources"]["INVENTED-source"][link]["path"]).unlink()
    with pytest.raises(ValueError, match="producer_receipt_missing"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize("link", ["receipt", "body"])
def test_hash_mismatch_is_refused(tmp_path, link):
    spec = inputs(tmp_path)
    (tmp_path / spec["sources"]["INVENTED-source"][link]["path"]).write_bytes(b"{}")
    with pytest.raises(ValueError, match="producer_hash_mismatch"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "kind",
    [
        "synthetic_feed",
        "simulation_output",
        "INVENTED-unknown",
        "cdse_backup",
        "citation_only",
    ],
)
def test_non_public_receipt_kind_is_refused_even_with_resealed_hash(tmp_path, kind):
    spec = inputs(tmp_path)
    change_receipt(tmp_path, spec, lambda receipt: receipt.update(kind=kind))
    with pytest.raises(ValueError, match="producer_non_public"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "field",
    ["title_en", "publisher", "licence_id", "retrieved_utc", "fetch_url", "sha256"],
)
def test_incomplete_source_chain_is_refused(tmp_path, field):
    spec = inputs(tmp_path)
    change_receipt(tmp_path, spec, lambda receipt: receipt.pop(field))
    with pytest.raises(ValueError, match="producer_receipt_" + field + "_invalid"):
        producer.prepare(tmp_path)


def test_receipt_body_hash_disagreement_is_refused_after_resealing(tmp_path):
    spec = inputs(tmp_path)
    change_receipt(tmp_path, spec, lambda receipt: receipt.update(sha256="ab" * 32))
    change_phase(
        tmp_path,
        lambda phase: phase["source_chain"]["INVENTED-source"].update(sha256="ab" * 32),
    )
    refuses_without_candidate(tmp_path, "producer_receipt_body_hash_mismatch")


@pytest.mark.parametrize(
    "name",
    [
        "INVENTED-unknown",
        "resident_pay",
        "presence_count",
        "source_registry",
        "fact_lineage",
    ],
)
def test_unknown_or_non_public_table_is_refused(tmp_path, name):
    spec = inputs(tmp_path)
    phase_path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(phase_path.read_bytes())
    phase["tables"][name] = phase["tables"].pop("pub_bank_credit")
    dump(phase_path, phase)
    spec["tables"][0]["name"] = name
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(ValueError, match="producer_table_refused"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "plant",
    [
        "method",
        "method_version",
        "source_keys",
        "row_source",
        "extra_field",
        "omitted_table",
        "phase_source",
    ],
)
def test_fact_without_complete_chain_or_schema_refuses(tmp_path, plant):
    spec = inputs(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    if plant in {"method", "method_version"}:
        phase.pop(plant)
    elif plant == "source_keys":
        spec["tables"][0]["source_keys"] = []
    elif plant == "row_source":
        phase["tables"]["pub_bank_credit"][0]["source_id"] = "INVENTED-other"
    elif plant == "extra_field":
        phase["tables"]["pub_bank_credit"][0]["untyped_number"] = 5
    elif plant == "omitted_table":
        spec["tables"] = []
    else:
        phase["source_chain"]["INVENTED-source"]["sha256"] = "ab" * 32
    dump(path, phase)
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(
        ValueError, match=r"producer_chain_incomplete|producer_schema_refused"
    ):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "plant",
    ["missing", "hash", "same_maker", "verdict", "code", "extra_key", "blank_builder"],
)
def test_review_never_fabricated_or_rebound_for_changed_inputs(tmp_path, plant):
    inputs(tmp_path)
    approve(tmp_path)
    path = tmp_path / "review/release_approval.json"
    review = json.loads(path.read_bytes())
    if plant == "missing":
        path.unlink()
    else:
        if plant == "hash":
            review["input_sha256"] = "ab" * 32
        elif plant == "same_maker":
            review["reviewer"] = " INVENTED-BUILDER "
        elif plant == "verdict":
            review["verdict"] = "PENDING"
        elif plant == "extra_key":
            review["note"] = "INVENTED-extra"
        elif plant == "blank_builder":
            review["builder"] = "  "
        else:
            review["code_version"] = "ab" * 20
        dump(path, review)
    with pytest.raises(
        ValueError,
        match={
            "missing": "candidate_written_approval_missing",
            "hash": "approval_hash_mismatch",
            "same_maker": "approval_same_maker",
            "verdict": "approval_verdict_invalid",
            "code": "approval_code_mismatch",
            "extra_key": "approval_fields_invalid",
            "blank_builder": "approval_builder_invalid",
        }[plant],
    ):
        producer.produce(tmp_path)
    assert (tmp_path / "assembly/release_candidate.json").is_file()
    assert not (tmp_path / "assembly/release.json").exists()
    assert not (tmp_path / "assembly/release_review.json").exists()


def test_stale_approval_does_not_sign_changed_phase_rows(tmp_path):
    inputs(tmp_path)
    approve(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    phase["tables"]["pub_bank_credit"][0]["value"] = "26.00"
    dump(path, phase)
    with pytest.raises(ValueError, match="approval_hash_mismatch"):
        producer.produce(tmp_path)


def test_native_manifest_receipt_uses_same_adapter(tmp_path):
    spec = inputs(tmp_path)
    ref = spec["sources"]["INVENTED-source"]
    receipt = json.loads((tmp_path / ref["receipt"]["path"]).read_bytes())
    path = "INVENTED-source/INVENTED.manifest.json"
    digest = dump(tmp_path / path, dict(receipt=receipt, outputs={}))
    ref.update(format="manifest", receipt=dict(path=path, sha256=digest))
    dump(tmp_path / "review/release_spec.json", spec)
    approve(tmp_path)
    producer.produce(tmp_path)
    assert read_assembly(tmp_path)["sources"][0]["publisher"] == receipt["publisher"]


@pytest.mark.parametrize("plant", ["traversal", "absolute", "symlink"])
def test_input_paths_stay_inside_cache(tmp_path, plant):
    cache = tmp_path / "INVENTED-cache"
    spec = inputs(cache)
    ref = spec["sources"]["INVENTED-source"]["body"]
    if plant == "traversal":
        ref["path"] = "../INVENTED-outside"
    elif plant == "absolute":
        ref["path"] = "/INVENTED-outside"
    else:
        (cache / "INVENTED-alias").symlink_to(
            cache / "INVENTED-source", target_is_directory=True
        )
        ref["path"] = ref["path"].replace("INVENTED-source/", "INVENTED-alias/")
    dump(cache / "review/release_spec.json", spec)
    with pytest.raises(
        ValueError,
        match="assembly_path_invalid"
        if plant == "symlink"
        else "assembly_output_invalid",
    ):
        producer.prepare(cache)


def test_pending_final_audit_remains_blocking(tmp_path):
    inputs(tmp_path)
    path = tmp_path / "assembly/final_audit.json"
    audit = json.loads(path.read_bytes())
    audit["oi03"]["state"] = "pending"
    dump(path, audit)
    with pytest.raises(ValueError, match="assembly_gate_pending"):
        producer.prepare(tmp_path)


def test_artifact_bytes_are_bound_and_copied_as_descriptors(tmp_path):
    from eii_custodian.release.artefacts import place_artefact

    spec = inputs(tmp_path)
    path = "artefacts/INVENTED-evidence.json"
    digest = dump(tmp_path / "INVENTED-evidence", dict(method="INVENTED-evidence.v1"))
    # Decision 0096: the spec copies the placed record, never a typed hash.
    placed = place_artefact(tmp_path, path, tmp_path / "INVENTED-evidence")
    assert placed == dict(path=path, sha256=digest)
    spec["artefacts"] = [placed]
    dump(tmp_path / "review/release_spec.json", spec)
    approve(tmp_path)
    producer.produce(tmp_path)
    envelope = read_assembly(tmp_path)
    assert envelope["artefacts"] == spec["artefacts"]
    assert envelope["files"][path] == digest


def test_spec_does_not_supply_or_override_original_rows(tmp_path):
    spec = inputs(tmp_path)
    spec["tables"][0]["rows"] = [dict(value="999.00")]
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(ValueError, match="producer_schema_refused"):
        producer.prepare(tmp_path)


def test_producer_reader_and_native_build_release_end_to_end(tmp_path):
    from eii_product.store.release_check import check_release
    from operations.build import build_release

    root = Path(__file__).resolve().parents[2]
    cache = tmp_path / "INVENTED-cache"
    graph_inputs(cache)
    expected = approve(cache)
    assert not (cache / "assembly/release.json").exists()
    destination = build_release(
        tmp_path,
        code_root=root,
        cache=cache,
        extensions=root / "data/engine_extensions",
    )
    assert read_assembly(cache) == expected
    checked = check_release(destination)
    assert checked.document["release_id"] == destination.name
    assert checked.document["sources"] == expected["sources"]
    assert list((tmp_path / ".operations/build").iterdir()) == []


def test_existing_s2_bank_builder_supplies_original_rows_and_receipt(tmp_path):
    from dataclasses import replace

    from custodian.tests.test_production_adapters import context
    from custodian.tests.test_source_completeness import entry

    from eii_custodian.publicdata.frame.build import FrameResult
    from eii_custodian.publicdata.review.cache_fixture import write_cached

    spec = inputs(tmp_path)
    row = replace(
        entry(),
        source_id="bank_credit_act",
        key="INVENTED-source",
        release_tables=("pub_bank_credit",),
        publisher="INVENTED-publisher",
        title_en="INVENTED-bank-credit",
    )
    write_cached(
        tmp_path,
        row,
        json.dumps(
            [
                dict(
                    year="2026",
                    economic_activity="INVENTED-activity",
                    lnsht_lqtsdy="INVENTED-label",
                    value=25,
                )
            ]
        ).encode(),
    )
    pins = json.loads((tmp_path / "snapshot_pins.json").read_bytes())
    state = context(tmp_path, (row,))
    state.selected = pins
    state.frame_result = FrameResult({"grid_cell": []}, [], {}, {})
    state.gis_property_singles()
    phase = json.loads((tmp_path / "assembly/gis_property_singles.json").read_bytes())
    assert phase["table_sources"] == {"pub_bank_credit": [row.key]}
    from eii_custodian.publicdata.fetch.snapshots import read_snapshot

    snapshot = read_snapshot(tmp_path / row.key, pins[row.key])
    spec["sources"][row.key] = dict(
        format="sidecar",
        receipt=dict(
            path=snapshot.receipt_path.relative_to(tmp_path).as_posix(),
            sha256=hashlib.sha256(snapshot.receipt_path.read_bytes()).hexdigest(),
        ),
        body=dict(
            path=snapshot.path.relative_to(tmp_path).as_posix(), sha256=snapshot.sha256
        ),
    )
    spec["tables"][0]["columns"].extend(
        [
            dict(name="unit", logical_type="string", nullable=True),
        ]
    )
    dump(tmp_path / "review/release_spec.json", spec)
    approve(tmp_path)
    result = producer.produce(tmp_path)
    table = next(item for item in result["tables"] if item["name"] == "pub_bank_credit")
    assert table["rows"] == [
        dict(
            period="2026",
            activity_key="INVENTED-activity",
            value="25.00",
            unit=None,
            source_id=row.key,
        )
    ]


@pytest.mark.parametrize("selected_phase", ["gis_property_singles", "series_stage"])
def test_duplicate_table_in_another_phase_cannot_hide_behind_spec(
    tmp_path, selected_phase
):
    spec = inputs(tmp_path)
    phase = json.loads((tmp_path / "assembly/gis_property_singles.json").read_bytes())
    phase["method"] = "public-assembly.series_stage"
    phase["tables"]["pub_bank_credit"][0]["value"] = "99.00"
    dump(tmp_path / "assembly/series_stage.json", phase)
    spec["tables"][0]["phase"] = selected_phase
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(ValueError, match="producer_schema_refused"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize("binding", ["source_tables", "table_sources"])
def test_declared_phase_input_cannot_be_left_out_of_fact_lineage(tmp_path, binding):
    inputs(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    phase[binding] = (
        {
            "INVENTED-source": ["pub_bank_credit"],
            "INVENTED-required-other": ["pub_bank_credit"],
        }
        if binding == "source_tables"
        else {"pub_bank_credit": ["INVENTED-source", "INVENTED-required-other"]}
    )
    dump(path, phase)
    with pytest.raises(ValueError, match="producer_chain_incomplete"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize("field", ["provenance", "origin", "input_class"])
@pytest.mark.parametrize("kind", ["synthetic", "simulated", "INVENTED-unknown"])
def test_generated_or_unknown_row_kind_never_gets_a_public_lineage(
    tmp_path, field, kind
):
    inputs(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    phase["tables"]["pub_bank_credit"][0][field] = kind
    dump(path, phase)
    with pytest.raises(ValueError, match="producer_non_public"):
        producer.prepare(tmp_path)


def test_json_decimal_lexeme_is_preserved_without_binary_float(tmp_path):
    inputs(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    path.write_text(path.read_text().replace('"25.00"', "25.00"))
    candidate = producer.prepare(tmp_path)
    table = next(
        item for item in candidate["tables"] if item["name"] == "pub_bank_credit"
    )
    assert table["rows"][0]["value"] == "25.00"


@pytest.mark.parametrize("value", ["25.001", "NaN", "Infinity", True, "INVENTED-text"])
def test_numeric_value_cannot_be_silently_rounded_or_coerced(tmp_path, value):
    inputs(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    phase["tables"]["pub_bank_credit"][0]["value"] = value
    dump(path, phase)
    with pytest.raises(ValueError, match="producer_schema_refused"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize("plant", ["nullable", "type", "duplicate"])
def test_column_schema_must_be_typed_and_unambiguous(tmp_path, plant):
    spec = inputs(tmp_path)
    column = spec["tables"][0]["columns"][0]
    if plant == "nullable":
        column["nullable"] = "INVENTED-wrong-type"
    elif plant == "type":
        column["logical_type"] = "INVENTED-wrong-type"
    else:
        spec["tables"][0]["columns"].append(dict(column))
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(ValueError, match="producer_schema_refused"):
        producer.prepare(tmp_path)


def test_unknown_phase_version_cannot_be_attributed_to_current_builder(tmp_path):
    inputs(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    phase["method_version"] = "INVENTED-unimplemented"
    dump(path, phase)
    with pytest.raises(ValueError, match="producer_chain_incomplete"):
        producer.prepare(tmp_path)


def test_non_accident_phase_version_two_is_refused(tmp_path):
    inputs(tmp_path)
    change_phase(tmp_path, lambda phase: phase.update(method_version="2"))
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "url",
    [
        "https://invented.invalid/credit?api_key=INVENTED-token",
        "https://invented.invalid/credit#INVENTED-fragment",
        "https://INVENTED-user:INVENTED-token" + chr(64) + "invented.invalid/credit",
    ],
    ids=["query", "fragment", "userinfo"],
)
def test_citation_url_cannot_carry_credentials(tmp_path, url):
    spec = inputs(tmp_path)
    change_receipt(tmp_path, spec, lambda receipt: receipt.update(fetch_url=url))
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    phase["source_chain"]["INVENTED-source"]["fetch_url"] = url
    dump(path, phase)
    with pytest.raises(ValueError, match="producer_receipt_url_invalid"):
        producer.prepare(tmp_path)
    assert not (tmp_path / "assembly/release_candidate.json").exists()


@pytest.mark.parametrize("link", ["receipt", "body"])
def test_both_missing_files_report_missing_receipt_before_hash_or_chain(tmp_path, link):
    spec = inputs(tmp_path)
    (tmp_path / spec["sources"]["INVENTED-source"][link]["path"]).unlink()
    with pytest.raises(ValueError, match="producer_receipt_missing"):
        producer.produce(tmp_path)
    assert not (tmp_path / "assembly/release_candidate.json").exists()


def graph_inputs(cache):
    """The existing S2 graph writer, with invented Public and lineage nodes."""
    from eii_custodian.publicdata.review.graph import (
        _EDGE_TYPES,
        _NODE_TYPES,
        EDGE_COLUMNS,
        NODE_COLUMNS,
        GraphEdge,
        GraphNode,
        _write_parquet,
    )

    spec = inputs(cache)
    phase_path = cache / "assembly/gis_property_singles.json"
    phase = json.loads(phase_path.read_bytes())
    graph = cache / "assembly/graph"
    graph.mkdir()
    nodes = [
        GraphNode(
            "activity:INVENTED-activity",
            "activity",
            "INVENTED-activity",
            "INVENTED-label",
            "",
            "public",
            "INVENTED-source",
        ),
        GraphNode(
            "source:INVENTED-source",
            "source",
            "INVENTED-source",
            "INVENTED-publisher",
            "",
            "lineage",
            "INVENTED-source",
        ),
    ]
    edges = [
        GraphEdge(
            "INVENTED-edge",
            "sourced_from",
            nodes[0].node_id,
            nodes[1].node_id,
            "lineage",
            "lineage",
            None,
            None,
            None,
            None,
            None,
            "INVENTED-source",
        )
    ]
    _write_parquet(graph / "graph_node.parquet", NODE_COLUMNS, _NODE_TYPES, nodes)
    _write_parquet(graph / "graph_edge.parquet", EDGE_COLUMNS, _EDGE_TYPES, edges)
    dump(
        cache / "assembly/spine_graph.json",
        dict(
            method="public-assembly.spine_graph",
            method_version="1",
            source_chain=phase["source_chain"],
            table_sources={
                "graph_node": ["INVENTED-source"],
                "graph_edge": ["INVENTED-source"],
            },
            spine={},
            manifest={},
            left_out=[],
        ),
    )
    for name, columns in (("graph_node", NODE_COLUMNS), ("graph_edge", EDGE_COLUMNS)):
        spec["tables"].append(
            dict(
                name=name,
                phase="spine_graph",
                source_keys=["INVENTED-source"],
                columns=[
                    dict(
                        name=column,
                        logical_type="decimal(18,6)"
                        if column in {"attr_value", "attr_value_2"}
                        else "string",
                        nullable=column
                        in {
                            "period",
                            "attr_value",
                            "attr_value_2",
                            "attr_unit",
                            "attr_unit_2",
                        },
                    )
                    for column in columns
                ],
            )
        )
    dump(cache / "review/release_spec.json", spec)
    return spec


def expected_graph_keys(tags):
    return sorted(
        "places_ovt/part-00014" if tag == "places_ovt" else tag for tag in tags
    )


def test_spine_phase_binds_parquet_and_preserves_record(tmp_path):
    from custodian.tests.test_release_spec_draft import GRAPH_RECORD, spine_inputs

    from eii_custodian.publicdata.review.cache_fixture import read_parquet

    spine_inputs(tmp_path)
    record = json.loads((tmp_path / GRAPH_RECORD).read_bytes())
    assert "table_sources" not in record and "source_tables" not in record
    fields = {"spine", "membership", "manifest", "left_out", "source_chain"}
    assert fields <= record.keys()
    files = {}
    phase = producer._phase(tmp_path, "spine_graph", files)
    expected = {}
    for table in ("graph_node", "graph_edge"):
        path = f"assembly/graph/{table}.parquet"
        rows = read_parquet((tmp_path / path).read_bytes())
        assert phase["tables"][table] == list(rows)
        tags = {row["source_id"] for row in rows}
        assert tags == {"lic_active", "lic_cancelled", "cls_isic4", "places_ovt"}
        expected[table] = expected_graph_keys(tags)
    assert phase.get("table_sources") == expected
    assert phase == dict(record, tables=phase["tables"], table_sources=expected)
    assert json.loads((tmp_path / GRAPH_RECORD).read_bytes()) == record
    assert set(files) == {
        GRAPH_RECORD,
        "assembly/graph/graph_node.parquet",
        "assembly/graph/graph_edge.parquet",
    }
    for path, digest in files.items():
        assert digest == hashlib.sha256((tmp_path / path).read_bytes()).hexdigest()


def write_graph_edges(cache, rows):
    from eii_custodian.publicdata.review import graph

    path = cache / "assembly/graph/graph_edge.parquet"
    edges = [graph.GraphEdge(**row) for row in rows]
    graph._write_parquet(path, graph.EDGE_COLUMNS, graph._EDGE_TYPES, edges)


def test_spine_separate_sources_for_each_file(tmp_path):
    from itertools import combinations

    from custodian.tests.test_release_spec_draft import spine_inputs

    spine_inputs(tmp_path)
    phase = producer._phase(tmp_path, "spine_graph", {})
    nodes = phase.get("table_sources", {}).get("graph_node")
    assert nodes and "cls_isic4" in nodes
    # Exercise every nonempty subset of the edge feeds, keeping the nodes fixed.
    original = phase["tables"]["graph_edge"]
    tags = sorted({row["source_id"] for row in original})
    for size in range(1, len(tags) + 1):
        for subset in combinations(tags, size):
            write_graph_edges(
                tmp_path, [row for row in original if row["source_id"] in subset]
            )
            data = producer._phase(tmp_path, "spine_graph", {})
            assert data["table_sources"]["graph_node"] == nodes
            assert data["table_sources"]["graph_edge"] == expected_graph_keys(subset)


@pytest.mark.parametrize(
    ("tag", "message", "code"),
    [
        (None, "lineage_inputs_incomplete", None),
        ("", "lineage_inputs_incomplete", None),
        ("INVENTED-other", "producer_graph_source_unresolved", "source_link_missing"),
    ],
)
def test_spine_invalid_lineage_tag(tmp_path, tag, message, code):
    from custodian.tests.test_release_spec_draft import spine_refuses, spine_release

    listing, _, _ = spine_release(tmp_path)
    phase = producer._phase(tmp_path, "spine_graph", {})
    edges = phase["tables"]["graph_edge"]
    edge = next(e for e in edges if e["edge_type"] == "sourced_from")
    edge["source_id"] = tag
    write_graph_edges(tmp_path, edges)
    spine_refuses(tmp_path, listing, message, code)


def test_spine_resolves_both_key_and_source_id(tmp_path):
    from custodian.tests.test_release_spec_draft import GRAPH_RECORD, spine_inputs

    spine_inputs(tmp_path)
    path = tmp_path / GRAPH_RECORD
    record = json.loads(path.read_bytes())
    chain = record["source_chain"]
    chain["INVENTED-feed"] = chain.pop("lic_active")
    chain["lic_cancelled"]["source_id"] = "INVENTED-family"
    dump(path, record)
    phase = producer._phase(tmp_path, "spine_graph", {})
    for table in ("graph_node", "graph_edge"):
        keys = phase.get("table_sources", {}).get(table, [])
        assert "INVENTED-feed" in keys and "lic_active" not in keys
        assert "lic_cancelled" in keys


def test_existing_s2_graph_parquet_outputs_enter_the_envelope(tmp_path):
    graph_inputs(tmp_path)
    approve(tmp_path)
    document = producer.produce(tmp_path)
    tables = {item["name"]: item for item in document["tables"]}
    assert len(tables["graph_node"]["rows"]) == 2
    assert tables["graph_node"]["rows"][1]["provenance"] == "lineage"
    assert tables["graph_edge"]["rows"][0]["provenance"] == "lineage"
    assert {edge["table_name"] for edge in tables["fact_lineage"]["rows"]} == set(
        tables
    )
    assert "assembly/graph/graph_node.parquet" in document["files"]
    assert "assembly/graph/graph_edge.parquet" in document["files"]


@pytest.mark.parametrize("table", ["graph_node", "graph_edge"])
def test_generated_graph_row_refuses_even_with_otherwise_public_receipts(
    tmp_path, table
):
    from eii_custodian.publicdata.review import graph

    graph_inputs(tmp_path)
    path = tmp_path / "assembly/graph" / (table + ".parquet")
    from eii_custodian.publicdata.review.cache_fixture import read_parquet

    rows = [
        dict(row, provenance="synthetic") for row in read_parquet(path.read_bytes())
    ]
    columns = graph.NODE_COLUMNS if table == "graph_node" else graph.EDGE_COLUMNS
    types = graph._NODE_TYPES if table == "graph_node" else graph._EDGE_TYPES
    graph._write_parquet(
        path, columns, types, [tuple(row[column] for column in columns) for row in rows]
    )
    with pytest.raises(ValueError, match="producer_non_public"):
        producer.prepare(tmp_path)


@given(
    st.one_of(
        st.integers(min_value=-(10**8), max_value=10**8).map(lambda cents: cents * 100),
        st.integers(min_value=-(10**12), max_value=10**12),
    )
)
@example(0)
@example((10**6) * 10**4)
@example((10**6 - 1) * 10**4)
@example(1)
def test_decimal_encoding_matches_exact_decimal_storage_oracle(integer):
    value = Decimal(integer).scaleb(-4)
    column = ColumnSpec("value", "decimal(8,2)", False)
    fits = abs(value) < Decimal("1000000") and value == value.quantize(Decimal("0.01"))
    if fits:
        encoded = producer._value(value, column)
        assert encoded == str(value)
        assert Decimal(encoded) == value
    else:
        with pytest.raises(ValueError, match="producer_schema_refused"):
            producer._value(value, column)


def test_row_input_list_cannot_reference_an_unreleased_source(tmp_path):
    spec = inputs(tmp_path)
    spec["tables"][0]["columns"].append(
        dict(name="source_ids", logical_type="string", nullable=False)
    )
    dump(tmp_path / "review/release_spec.json", spec)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    phase["tables"]["pub_bank_credit"][0]["source_ids"] = (
        "INVENTED-source;INVENTED-missing"
    )
    dump(path, phase)
    with pytest.raises(ValueError, match="producer_chain_incomplete"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "path", [".env", "INVENTED-source/.env", ".private/INVENTED-body"]
)
def test_forbidden_input_name_is_refused_before_any_file_read(tmp_path, path):
    spec = inputs(tmp_path)
    spec["sources"]["INVENTED-source"]["body"]["path"] = path
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(ValueError, match="producer_path_refused"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "field,value",
    [
        ("built_at", 5),
        ("build_id", ""),
        ("rules_version_id", []),
        ("release_contract_version", "INVENTED-unsupported"),
    ],
)
def test_common_build_metadata_is_typed_and_supported(tmp_path, field, value):
    spec = inputs(tmp_path)
    spec["scalars"][field] = value
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(ValueError, match="producer_schema_refused"):
        producer.prepare(tmp_path)


def test_citation_with_licence_keeps_blank_basis_without_terms_gate(tmp_path):
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, dict(licence_basis=""))
    approve(tmp_path)
    producer.produce(tmp_path)
    document = read_assembly(tmp_path)
    assert document["sources"][0]["licence_basis"] == ""
    assert document["sources"][0]["licence"] == "INVENTED-licence"


SOURCE_TEXT_FIELDS = ["publisher", "title_en", "licence_id", "fetch_url"]


@pytest.mark.parametrize(
    "stored,expected", [("", "not_stated"), ("SYN-wrong", "SYN-wrong")]
)
def test_producer_reads_reviewed_relabel_and_keeps_unreviewed_licence(
    tmp_path, stored, expected
):
    entry = next(row for row in load_registry() if row.key == "gis_rail")
    spec = inputs(tmp_path)
    change_citation(
        tmp_path,
        spec,
        dict(
            source_id=entry.source_id,
            key=entry.key,
            licence_id=stored,
            licence_basis=entry.licence_basis,
        ),
    )
    ref = spec["sources"]["INVENTED-source"]
    receipt_path = tmp_path / ref["receipt"]["path"]
    before = receipt_path.read_bytes()
    files = {}
    row, receipt = producer._source(tmp_path, entry.key, ref, files)
    assert row["licence"] == receipt["licence_id"] == expected
    assert receipt_path.read_bytes() == before
    assert json.loads(before)["licence_id"] == stored
    assert files[ref["receipt"]["path"]] == hashlib.sha256(before).hexdigest()
    assert ("receipt_relabels" in receipt) is (stored == "")


def test_producer_skips_relabel_for_listing_receipt(tmp_path, monkeypatch):
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, dict(key="gis_rail/listing"))
    monkeypatch.setattr(
        producer, "relabel_receipt", lambda *_: pytest.fail("listing relabelled")
    )
    row, receipt = producer._source(
        tmp_path, "gis_rail", spec["sources"]["INVENTED-source"], {}
    )
    assert row["licence"] == receipt["licence_id"] == "INVENTED-licence"


@pytest.mark.parametrize("key,basis", [("util_elec", None), ("gis_rail", "SYN-wrong")])
def test_producer_keeps_existing_refusal_for_unreviewed_blank_licence(
    tmp_path, key, basis
):
    entry = next(row for row in load_registry() if row.key == key)
    spec = inputs(tmp_path)
    change_citation(
        tmp_path,
        spec,
        dict(
            source_id=entry.source_id,
            key=entry.key,
            licence_id="",
            licence_basis=entry.licence_basis if basis is None else basis,
        ),
    )
    with pytest.raises(ValueError, match=r"^producer_receipt_licence_id_invalid$"):
        producer._source(tmp_path, entry.key, spec["sources"]["INVENTED-source"], {})


@pytest.mark.parametrize("field", SOURCE_TEXT_FIELDS)
@pytest.mark.parametrize("value", ["", "   ", None, 7, [], {}])
def test_release_source_requires_each_product_citation_field(tmp_path, field, value):
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, {field: value})
    refuses_without_candidate(tmp_path, "producer_receipt_" + field + "_invalid")


@settings(deadline=None)
@given(
    field=st.sampled_from(SOURCE_TEXT_FIELDS),
    blank=st.text(alphabet=" \t\r\n\v\f\u00a0\u2003", max_size=40),
)
def test_release_source_refuses_any_blank_citation_text(field, blank):
    with tempfile.TemporaryDirectory(prefix="INVENTED-source-text-") as folder:
        cache = Path(folder)
        spec = inputs(cache)
        change_citation(cache, spec, {field: blank})
        refuses_without_candidate(cache, "producer_receipt_" + field + "_invalid")


@pytest.mark.parametrize("version", [True, "1", 2])
def test_spec_version_is_the_supported_integer(tmp_path, version):
    spec = inputs(tmp_path)
    spec["version"] = version
    dump(tmp_path / "review/release_spec.json", spec)
    with pytest.raises(ValueError, match="producer_schema_refused"):
        producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_id", "INVENTED-other"),
        ("publisher", "INVENTED-other"),
        ("licence_id", "INVENTED-other"),
        ("licence_basis", "INVENTED-other"),
        ("retrieved_utc", "2026-01-03T00:00:00Z"),
        ("fetch_url", "https://invented.invalid/other"),
    ],
)
def test_phase_chain_field_disagreeing_with_receipt_is_refused(tmp_path, field, value):
    inputs(tmp_path)
    change_phase(
        tmp_path,
        lambda phase: phase["source_chain"]["INVENTED-source"].update({field: value}),
    )
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


@pytest.fixture
def listed_entry(monkeypatch):
    row = replace(
        next(row for row in load_registry() if row.key == "gis_rail"),
        key="INVENTED-source",
        source_id="INVENTED-source",
        licence_id="INVENTED-licence",
        licence_basis="dataset",
    )
    monkeypatch.setattr(producer, "load_registry", lambda: (row,))
    monkeypatch.setattr(private_use, "PRIVATE_USE_KEYS", frozenset({row.key}))
    return row


@pytest.fixture
def private_spec(tmp_path, listed_entry):
    spec = inputs(tmp_path)
    change_receipt(
        tmp_path,
        spec,
        lambda receipt: receipt.update(
            licence_id=private_use.PRIVATE_USE_MARKER,
            registry_licence_id=listed_entry.licence_id,
        ),
    )
    return spec


def test_private_receipt_releases_registry_licence(
    tmp_path, private_spec, listed_entry
):
    candidate = producer.prepare(tmp_path)
    assert candidate["sources"][0]["licence"] == listed_entry.licence_id
    assert candidate["sources"][0]["licence"] != private_use.PRIVATE_USE_MARKER


def test_private_marker_on_unlisted_key_is_refused(tmp_path, private_spec, monkeypatch):
    monkeypatch.setattr(private_use, "PRIVATE_USE_KEYS", frozenset())
    refuses_without_candidate(tmp_path, "producer_receipt_licence_id_invalid")


def test_agreeing_wrong_registry_licence_is_refused(tmp_path, private_spec):
    wrong = "INVENTED-wrong-licence"
    change_receipt(
        tmp_path,
        private_spec,
        lambda receipt: receipt.update(registry_licence_id=wrong),
    )
    change_phase(
        tmp_path,
        lambda phase: phase["source_chain"]["INVENTED-source"].update(licence_id=wrong),
    )
    refuses_without_candidate(tmp_path, "producer_receipt_registry_licence_id_invalid")


def test_private_marker_without_registry_licence_is_refused(tmp_path, private_spec):
    change_receipt(
        tmp_path, private_spec, lambda receipt: receipt.pop("registry_licence_id")
    )
    refuses_without_candidate(tmp_path, "producer_receipt_registry_licence_id_invalid")


def test_listed_original_receipt_refuses_marker_in_phase_link(tmp_path, listed_entry):
    inputs(tmp_path)
    change_phase(
        tmp_path,
        lambda phase: phase["source_chain"][listed_entry.key].update(
            licence_id=private_use.PRIVATE_USE_MARKER
        ),
    )
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_private_receipt_without_registry_entry_is_refused(
    tmp_path, private_spec, monkeypatch
):
    monkeypatch.setattr(producer, "load_registry", lambda: ())
    refuses_without_candidate(tmp_path, "producer_receipt_registry_entry_missing")


def test_registry_field_without_marker_is_refused(tmp_path, private_spec, listed_entry):
    change_receipt(
        tmp_path,
        private_spec,
        lambda receipt: receipt.update(licence_id=listed_entry.licence_id),
    )
    refuses_without_candidate(tmp_path, "producer_receipt_licence_id_invalid")


def test_citation_without_licence_or_basis_is_refused(tmp_path):
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, dict(licence_id="", licence_basis=""))
    # Decide the producer guard directly as well as the later chain check.
    with pytest.raises(ValueError, match=r"^producer_receipt_licence_id_invalid$"):
        producer._source(
            tmp_path, "INVENTED-source", spec["sources"]["INVENTED-source"], {}
        )
    refuses_without_candidate(tmp_path, "producer_receipt_licence_id_invalid")


@pytest.mark.parametrize("field", ["origin", "provenance", "input_class"])
def test_receipt_level_generated_class_is_refused(tmp_path, field):
    spec = inputs(tmp_path)
    change_receipt(tmp_path, spec, lambda receipt: receipt.update({field: "synthetic"}))
    refuses_without_candidate(tmp_path, "producer_non_public")


@pytest.mark.parametrize(
    "fields",
    [dict(publisher="   "), dict(key="INVENTED-other-key"), dict(switched_off=True)],
    ids=["blank_publisher", "wrong_key", "switched_off"],
)
def test_unusable_or_misbound_receipt_is_refused(tmp_path, fields):
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, fields)
    refuses_without_candidate(
        tmp_path,
        {
            "publisher": "producer_receipt_publisher_invalid",
            "key": "producer_receipt_key_mismatch",
            "switched_off": "producer_receipt_switched_off",
        }[next(iter(fields))],
    )


@pytest.mark.parametrize(
    "fields",
    [
        dict(fetch_url="https:///credit"),
        dict(fetch_url="https://invented.invalid/a b"),
        dict(fetch_url="https://invented.invalid/a\tb"),
        dict(retrieved_utc="2026-13-45T00:00:00Z"),
    ],
    ids=["hostless", "space", "control", "invalid_date"],
)
def test_citation_url_and_retrieval_date_are_well_formed(tmp_path, fields):
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, fields)
    refuses_without_candidate(
        tmp_path,
        "producer_receipt_date_invalid"
        if "retrieved_utc" in fields
        else "producer_receipt_url_invalid",
    )


def test_row_without_tag_under_two_sources_is_refused(tmp_path):
    two_source_inputs(tmp_path)
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_non_graph_row_cannot_claim_lineage_provenance(tmp_path):
    inputs(tmp_path)
    change_phase(
        tmp_path,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(
            provenance="lineage"
        ),
    )
    refuses_without_candidate(tmp_path, "producer_non_public")


def test_row_input_list_cannot_be_empty(tmp_path):
    spec = inputs(tmp_path)
    spec["tables"][0]["columns"].append(
        dict(name="source_ids", logical_type="string", nullable=False)
    )
    dump(tmp_path / "review/release_spec.json", spec)
    change_phase(
        tmp_path,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(source_ids=""),
    )
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


@pytest.mark.parametrize(
    "logical,value",
    [("int", "7"), ("int", True), ("int", 2**63), ("bool", 1), ("string", 7)],
    ids=["text_int", "bool_int", "overflow_int", "int_bool", "int_string"],
)
def test_typed_values_are_not_coerced(tmp_path, logical, value):
    spec = inputs(tmp_path)
    spec["tables"][0]["columns"].append(
        dict(name="INVENTED_extra", logical_type=logical, nullable=False)
    )
    dump(tmp_path / "review/release_spec.json", spec)
    change_phase(
        tmp_path,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(
            INVENTED_extra=value
        ),
    )
    refuses_without_candidate(tmp_path, "producer_schema_refused")


@pytest.mark.parametrize(
    "logical,value",
    [
        ("date", "2026-13-45"),
        ("timestamp", "2026-13-45T00:00:00Z"),
        ("geometry", {"wkb_hex": "INVENTED-invalid-hex"}),
        ("geometry", {"wkb_hex": 7}),
    ],
    ids=["date", "timestamp", "geometry_value", "geometry_type"],
)
def test_typed_decode_errors_have_closed_schema_refusal(tmp_path, logical, value):
    spec = inputs(tmp_path)
    column = dict(name="INVENTED_extra", logical_type=logical, nullable=False)
    if logical == "geometry":
        column.update(geometry_type="POINT", srid=4326)
    spec["tables"][0]["columns"].append(column)
    dump(tmp_path / "review/release_spec.json", spec)
    change_phase(
        tmp_path,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(
            INVENTED_extra=value
        ),
    )
    refuses_without_candidate(
        tmp_path,
        "input_type_invalid"
        if logical == "geometry" and value == {"wkb_hex": 7}
        else "producer_schema_refused",
    )


@pytest.mark.parametrize("logical", ["date", "month", "timestamp", "geometry"])
@pytest.mark.parametrize("error_type", [ValueError, TypeError])
def test_decode_exception_mapping_covers_each_typed_branch(
    monkeypatch, logical, error_type
):
    def reject(value, column):
        raise error_type("INVENTED-decode-error")

    monkeypatch.setattr(producer, "decode", reject)
    column = ColumnSpec("INVENTED_extra", logical, False)
    value = (
        {"wkb_hex": "INVENTED-invalid"} if logical == "geometry" else "INVENTED-invalid"
    )
    with pytest.raises(
        ValueError,
        match=r"^input_type_invalid$"
        if error_type is TypeError
        else r"^producer_schema_refused$",
    ):
        producer._value(value, column)


def test_omitted_graph_phase_table_cannot_disappear_from_release(tmp_path):
    spec = graph_inputs(tmp_path)
    spec["tables"] = [
        table for table in spec["tables"] if table["name"] != "graph_edge"
    ]
    dump(tmp_path / "review/release_spec.json", spec)
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_empty_spec_tables_without_a_phase_is_refused(tmp_path):
    spec = inputs(tmp_path)
    (tmp_path / "assembly/gis_property_singles.json").unlink()
    spec["tables"] = []
    dump(tmp_path / "review/release_spec.json", spec)
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


@pytest.mark.parametrize("rewrite", [False, True], ids=["append", "rewrite"])
def test_gazetteer_combination_preserves_complete_frame_prefix(tmp_path, rewrite):
    spec = inputs(tmp_path)
    phase = json.loads((tmp_path / "assembly/gis_property_singles.json").read_bytes())
    original = [dict(place_key="INVENTED-1", name_en="INVENTED-a")]
    dump(
        tmp_path / "assembly/frame.json",
        dict(
            method="public-assembly.frame",
            method_version="1",
            source_chain=phase["source_chain"],
            tables=dict(gazetteer=original),
            table_sources=dict(gazetteer=["INVENTED-source"]),
        ),
    )
    added = dict(place_key="INVENTED-2", name_en="INVENTED-b")
    combined = (
        [{**original[0], "name_en": "INVENTED-rewritten"}] if rewrite else original
    )
    change_phase(
        tmp_path,
        lambda phase: phase["tables"].update(gazetteer=[*combined, added]),
    )
    change_phase(
        tmp_path,
        lambda phase: phase["table_sources"].update(gazetteer=["INVENTED-source"]),
    )
    spec["tables"].append(
        dict(
            name="gazetteer",
            phase="gis_property_singles",
            columns=[
                dict(name=column, logical_type="string", nullable=False)
                for column in ("place_key", "name_en")
            ],
            source_keys=["INVENTED-source"],
        )
    )
    dump(tmp_path / "review/release_spec.json", spec)
    if rewrite:
        refuses_without_candidate(tmp_path, "producer_schema_refused")
    else:
        candidate = producer.prepare(tmp_path)
        table = next(
            table for table in candidate["tables"] if table["name"] == "gazetteer"
        )
        assert table["rows"] == [*original, added]


def test_spec_cannot_list_the_same_table_twice(tmp_path):
    spec = inputs(tmp_path)
    spec["tables"].append(dict(spec["tables"][0]))
    dump(tmp_path / "review/release_spec.json", spec)
    refuses_without_candidate(tmp_path, "producer_schema_refused")


@pytest.mark.parametrize("plant", ["empty", "duplicate", "unknown"])
def test_table_source_keys_must_be_nonempty_unique_and_released(tmp_path, plant):
    spec = inputs(tmp_path)
    spec["tables"][0]["source_keys"] = {
        "empty": [],
        "duplicate": ["INVENTED-source", "INVENTED-source"],
        "unknown": ["INVENTED-source", "INVENTED-unreleased"],
    }[plant]
    dump(tmp_path / "review/release_spec.json", spec)
    change_phase(tmp_path, lambda phase: phase.pop("table_sources"))
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


@pytest.mark.parametrize(
    "plant",
    [
        "hash_keys",
        "source_keys",
        "spec_keys",
        "scalar_keys",
        "format",
        "hash_case",
        "hash_short",
    ],
)
def test_input_spec_and_hash_references_have_closed_shapes(tmp_path, plant):
    spec = inputs(tmp_path)
    source = spec["sources"]["INVENTED-source"]
    if plant == "hash_keys":
        source["body"]["size"] = 1
    elif plant == "source_keys":
        source["note"] = "INVENTED-extra"
    elif plant == "spec_keys":
        spec["rows"] = []
    elif plant == "scalar_keys":
        spec["scalars"]["INVENTED_extra"] = "INVENTED-extra"
    elif plant == "format":
        source["format"] = "INVENTED-format"
    elif plant == "hash_case":
        source["body"]["sha256"] = source["body"]["sha256"].upper()
    else:
        source["body"]["sha256"] = source["body"]["sha256"][:-1]
    dump(tmp_path / "review/release_spec.json", spec)
    refuses_without_candidate(
        tmp_path,
        "producer_receipt_format_invalid"
        if plant == "format"
        else "producer_schema_refused",
    )


@pytest.mark.parametrize("value", ["INVENTED-commit", "AB" * 20, "ab" * 19])
def test_code_version_is_a_full_lowercase_commit_hash(tmp_path, value):
    spec = inputs(tmp_path)
    spec["scalars"]["code_version"] = value
    dump(tmp_path / "review/release_spec.json", spec)
    refuses_without_candidate(tmp_path, "producer_schema_refused")


def test_artefact_descriptors_must_be_a_list(tmp_path):
    spec = inputs(tmp_path)
    spec["artefacts"] = {}
    dump(tmp_path / "review/release_spec.json", spec)
    refuses_without_candidate(tmp_path, "producer_schema_refused")


def test_artefact_path_must_use_artefacts_namespace(tmp_path):
    spec = inputs(tmp_path)
    path = "INVENTED-source/INVENTED-evidence.json"
    digest = dump(tmp_path / path, dict(method="INVENTED-evidence.v1"))
    spec["artefacts"] = [dict(path=path, sha256=digest)]
    dump(tmp_path / "review/release_spec.json", spec)
    refuses_without_candidate(tmp_path, "producer_path_refused")


@pytest.mark.parametrize("table", ["graph_node", "graph_edge"])
def test_missing_graph_file_has_closed_receipt_refusal(tmp_path, table):
    graph_inputs(tmp_path)
    (tmp_path / "assembly/graph" / (table + ".parquet")).unlink()
    refuses_without_candidate(tmp_path, "producer_receipt_missing")


def test_missing_final_audit_has_closed_receipt_refusal(tmp_path):
    inputs(tmp_path)
    (tmp_path / "assembly/final_audit.json").unlink()
    refuses_without_candidate(tmp_path, "producer_receipt_missing")


def test_final_audit_must_be_an_object(tmp_path):
    inputs(tmp_path)
    dump(tmp_path / "assembly/final_audit.json", [])
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        producer._read(tmp_path, "assembly/final_audit.json", {})
    refuses_without_candidate(tmp_path, "producer_schema_refused")


def test_same_inputs_in_two_cache_folders_give_identical_bytes(tmp_path):
    first, second = tmp_path / "INVENTED-cache", tmp_path / "INVENTED-other-cache"
    for cache in (first, second):
        two_source_inputs(cache)
        change_phase(
            cache,
            lambda phase: phase["tables"]["pub_bank_credit"][0].update(
                source_id="INVENTED-source"
            ),
        )
        approve(cache)
        producer.produce(cache)
    names = ("release_candidate.json", "release.json", "release_review.json")
    for name in names:
        assert (first / "assembly" / name).read_bytes() == (
            second / "assembly" / name
        ).read_bytes()

    # Reordering a bound input changes its digest and its approval. Its output
    # tables/citations must retain the same deterministic source order.
    spec_path = second / "review/release_spec.json"
    spec = json.loads(spec_path.read_bytes())
    spec["tables"][0]["source_keys"].reverse()
    dump(spec_path, spec)
    approve(second)
    producer.produce(second)
    left, right = read_assembly(first), read_assembly(second)
    for field in ("version", "scalars", "sources", "tables", "artefacts"):
        assert left[field] == right[field]
    lineage = next(
        table for table in right["tables"] if table["name"] == "fact_lineage"
    )
    assert [
        row["source_id"]
        for row in lineage["rows"]
        if row["table_name"] == "pub_bank_credit"
    ] == ["INVENTED-second", "INVENTED-source"]
    assert left["files"].pop("review/release_spec.json") != right["files"].pop(
        "review/release_spec.json"
    )
    assert left["files"] == right["files"]


def test_native_build_release_command_returns_success_and_verified_export(
    tmp_path, capsys
):
    from functools import partial
    from unittest.mock import patch

    from commands.main import main
    from eii_product.store.release_check import check_release
    from operations.build import build_release

    code = Path(__file__).resolve().parents[2]
    cache = tmp_path / "data/public_cache"
    graph_inputs(cache)
    expected = approve(cache)
    # Only relocate the invented operator root. Sandbox and validator defaults
    # remain the real run_in_sandbox and check_release implementations.
    with patch(
        "commands.build_release.build_release",
        partial(
            build_release, code_root=code, extensions=code / "data/engine_extensions"
        ),
    ):
        assert main(["build-release"], {}, tmp_path) == 0
    assert "PASS build-release:" in capsys.readouterr().out
    exports = list((tmp_path / "data/releases").iterdir())
    assert len(exports) == 1
    checked = check_release(exports[0])
    assert checked.document["release_id"] == exports[0].name
    assert checked.document["sources"] == expected["sources"]
    assert list((tmp_path / ".operations/build").iterdir()) == []


def test_public_receipt_kinds_are_exactly_the_approved_release_set():
    assert PUBLIC_RECEIPT_KINDS == frozenset(
        {
            "awards_intake",
            "besttime",
            "comtrade_api",
            "https_file",
            "paged_cards",
            "paged_layer",
            "portal_dataset",
            "public_dataset",
            "public_document",
            "public_page",
            "reviewed_config",
            "terms_page",
        }
    )


@pytest.mark.parametrize(
    "kind", ["cdse_backup", "citation_only", "register_file", "company_web"]
)
def test_refused_receipt_kind_never_reads_its_body(tmp_path, monkeypatch, kind):
    spec = inputs(tmp_path)
    change_receipt(tmp_path, spec, lambda receipt: receipt.update(kind=kind))
    body_name = spec["sources"]["INVENTED-source"]["body"]["path"]
    load = producer._load
    names = []

    def guarded_load(cache, name):
        names.append(name)
        if name == body_name:
            raise AssertionError("refused_source_body_read")
        return load(cache, name)

    monkeypatch.setattr(producer, "_load", guarded_load)
    with pytest.raises(ValueError, match="producer_non_public"):
        producer.prepare(tmp_path)
    assert spec["sources"]["INVENTED-source"]["receipt"]["path"] in names


# Round 3c: the refusal branches of the pinned producer read, one input each.
def test_a_missing_input_folder_is_absent_and_never_created(tmp_path):
    graph_inputs(tmp_path)
    shutil.rmtree(tmp_path / "assembly/graph")
    refuses_without_candidate(tmp_path, "producer_receipt_missing")
    assert not (tmp_path / "assembly/graph").exists()


def test_a_file_in_place_of_an_input_folder_is_refused(tmp_path):
    graph_inputs(tmp_path)
    shutil.rmtree(tmp_path / "assembly/graph")
    (tmp_path / "assembly/graph").write_bytes(b"INVENTED-not-a-folder")
    refuses_without_candidate(tmp_path, "producer_path_refused")


def test_a_folder_in_place_of_an_input_file_is_refused(tmp_path):
    inputs(tmp_path)
    (tmp_path / "assembly/final_audit.json").unlink()
    (tmp_path / "assembly/final_audit.json").mkdir()
    refuses_without_candidate(tmp_path, "producer_path_refused")


def test_an_unreadable_input_file_is_a_missing_receipt(tmp_path):
    inputs(tmp_path)
    (tmp_path / "assembly/final_audit.json").chmod(0)
    refuses_without_candidate(tmp_path, "producer_receipt_missing")


@settings(deadline=None)
@given(
    stored=st.lists(st.sampled_from("abc"), min_size=1, max_size=3),
    asked=st.lists(st.sampled_from("abc"), min_size=1, max_size=3),
    body=st.binary(max_size=64),
)
def test_a_pinned_read_returns_exactly_the_stored_bytes_or_absent(stored, asked, body):
    """Any stored file reads back exactly; any other name is absent, made nowhere."""
    with tempfile.TemporaryDirectory() as folder:
        cache = Path(folder) / "INVENTED-cache"
        stored_path = cache.joinpath(*stored[:-1], "INVENTED-" + stored[-1])
        stored_path.parent.mkdir(parents=True)
        stored_path.write_bytes(body)
        before = sorted(cache.rglob("*"))
        name = "/".join([*asked[:-1], "INVENTED-" + asked[-1]])
        loaded = producer._load(cache, name)
        assert loaded == (body if asked == stored else None)
        assert sorted(cache.rglob("*")) == before


@pytest.mark.parametrize(
    "value", [[], ["INVENTED-caveat"], ["INVENTED-a", "INVENTED-a"]]
)
def test_stored_only_caveat_lists_are_dropped_before_schema_check(tmp_path, value):
    cache = tmp_path / "INVENTED-cache"
    inputs(cache)
    change_phase(
        cache,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(caveat_keys=value),
    )
    before = (cache / "assembly/gis_property_singles.json").read_bytes()
    document = producer.prepare(cache)
    table = next(
        table for table in document["tables"] if table["name"] == "pub_bank_credit"
    )
    assert table["rows"] == [BANK_ROW]
    assert (cache / "assembly/gis_property_singles.json").read_bytes() == before


@pytest.mark.parametrize(
    "value", [None, {}, {"INVENTED_source": "INVENTED-map", "INVENTED_count": 2}]
)
def test_stored_mapping_coverage_is_dropped_before_schema_check(tmp_path, value):
    """R1 (L-1985): a stored coverage map leaves the release, not the phase record."""
    cache = tmp_path / "INVENTED-cache"
    inputs(cache)
    change_phase(
        cache,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(
            mapping_coverage=value
        ),
    )
    before = (cache / "assembly/gis_property_singles.json").read_bytes()
    document = producer.prepare(cache)
    table = next(
        table for table in document["tables"] if table["name"] == "pub_bank_credit"
    )
    assert table["rows"] == [BANK_ROW]
    assert (cache / "assembly/gis_property_singles.json").read_bytes() == before


@pytest.mark.parametrize("value", ["INVENTED", 7, [], [{"INVENTED": 1}], True])
def test_malformed_stored_mapping_coverage_is_refused(tmp_path, value):
    cache = tmp_path / "INVENTED-cache"
    inputs(cache)
    change_phase(
        cache,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(
            mapping_coverage=value
        ),
    )
    refuses_without_candidate(cache, "producer_schema_refused")


def test_listing_receipt_key_of_the_chain_row_is_accepted(tmp_path):
    """R1 (L-1985): a listing-based source's chain row cites its listing receipt."""
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, dict(key="INVENTED-source/listing"))
    producer.prepare(tmp_path)


@pytest.mark.parametrize(
    "key", ["INVENTED-source/other", "INVENTED-source/listing/x", "/listing"]
)
def test_other_receipt_key_suffixes_stay_refused(tmp_path, key):
    spec = inputs(tmp_path)
    change_citation(tmp_path, spec, dict(key=key))
    refuses_without_candidate(tmp_path, "producer_receipt_key_mismatch")


@pytest.mark.parametrize(
    "value",
    ["INVENTED", 7, None, {"toString": None}, [7], [None], [[]], [{"toString": None}]],
)
def test_malformed_stored_only_caveats_are_refused(tmp_path, value):
    cache = tmp_path / "INVENTED-cache"
    inputs(cache)
    change_phase(
        cache,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(caveat_keys=value),
    )
    refuses_without_candidate(cache, "producer_schema_refused")


@pytest.mark.parametrize("value", [[], ["INVENTED-caveat"], "INVENTED", None])
def test_other_unexpected_stored_keys_are_refused(tmp_path, value):
    cache = tmp_path / "INVENTED-cache"
    inputs(cache)
    change_phase(
        cache,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(
            INVENTED_other=value
        ),
    )
    refuses_without_candidate(cache, "producer_schema_refused")


def test_a_spec_named_caveat_column_is_preserved(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    spec = inputs(cache)
    spec["tables"][0]["columns"].append(
        dict(name="caveat_keys", logical_type="string", nullable=False)
    )
    dump(cache / producer.SPEC, spec)
    change_phase(
        cache,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(
            caveat_keys="INVENTED"
        ),
    )
    document = producer.prepare(cache)
    table = next(
        table for table in document["tables"] if table["name"] == "pub_bank_credit"
    )
    assert table["rows"][0]["caveat_keys"] == "INVENTED"


def test_an_unresolved_column_type_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    spec = inputs(cache)
    spec["tables"][0]["columns"][0]["logical_type"] = "unresolved"
    dump(cache / producer.SPEC, spec)
    refuses_without_candidate(cache, "producer_schema_refused")


@pytest.mark.parametrize("key", ["unresolved_columns", "omitted_empty_tables"])
@pytest.mark.parametrize("value", [[], ["pub_bank_credit.period"]])
def test_draft_review_keys_in_a_release_spec_are_refused(tmp_path, key, value):
    cache = tmp_path / "INVENTED-cache"
    spec = inputs(cache)
    spec[key] = value
    dump(cache / producer.SPEC, spec)
    refuses_without_candidate(cache, "producer_schema_refused")


@settings(deadline=None)
@given(st.lists(st.text(), max_size=10))
@example([])
@example(["INVENTED", "INVENTED"])
def test_caveat_projection_preserves_all_release_values(caveats):
    with tempfile.TemporaryDirectory(prefix="INVENTED-caveats-") as folder:
        cache = Path(folder)
        inputs(cache)
        baseline = producer.prepare(cache)
        change_phase(
            cache,
            lambda phase: phase["tables"]["pub_bank_credit"][0].update(
                caveat_keys=caveats
            ),
        )
        projected = producer.prepare(cache)
        assert projected["tables"] == baseline["tables"]
        assert projected["sources"] == baseline["sources"]


@pytest.mark.parametrize("position", [0, 1])
@pytest.mark.parametrize("hostile", [{"toString": None}, 7, None, []])
def test_each_stored_caveat_leaf_refuses_hostile_values(tmp_path, position, hostile):
    cache = tmp_path / "INVENTED-cache"
    inputs(cache)
    value = ["INVENTED-a", "INVENTED-b"]
    value[position] = hostile
    change_phase(
        cache,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(caveat_keys=value),
    )
    refuses_without_candidate(cache, "producer_schema_refused")


def test_an_unresolved_column_is_refused_by_the_schema_reader():
    with pytest.raises(ValueError, match=r"\Aproducer_schema_refused\Z"):
        producer._columns(
            [dict(name="period", logical_type="unresolved", nullable=True)]
        )


def as_table(cache, name, row, columns, *, two_sources=False):
    """Rebind the invented table to ``name`` with one row and its columns.

    The row and the columns gain every key column of ``name`` that they lack.
    """
    lacking = [column for column in by_name(name).key if column not in row]
    row = dict.fromkeys(lacking, "INVENTED-key") | row
    columns = [
        *(dict(name=key, logical_type="string", nullable=False) for key in lacking),
        *columns,
    ]
    spec = two_source_inputs(cache) if two_sources else inputs(cache)
    spec["tables"][0].update(name=name, columns=columns)
    dump(cache / "review/release_spec.json", spec)

    def rebind(phase):
        phase["table_sources"][name] = phase["table_sources"].pop("pub_bank_credit")
        phase["tables"] = {name: [row]}

    change_phase(cache, rebind)
    return spec


def candidate_rows(cache, name):
    candidate = producer.prepare(cache)
    return next(item for item in candidate["tables"] if item["name"] == name)["rows"]


CUSTOMS_COLUMNS = [
    dict(name="period", logical_type="string", nullable=False),
    *(
        dict(name=field, logical_type="decimal(18,2)", nullable=False)
        for field in ("value_qar", "weight_kg", "quantity")
    ),
]


def test_customs_figures_round_half_even_at_the_column_scale(tmp_path):
    # D23: three and thirteen decimals, and both ties, round half to even.
    row = dict(
        period="2026",
        value_qar="35911.075",
        weight_kg="271.1300000000001",
        quantity="43914.465",
    )
    as_table(tmp_path, "pub_customs_import", row, CUSTOMS_COLUMNS)
    assert candidate_rows(tmp_path, "pub_customs_import") == [
        dict(
            tariff_code="INVENTED-key",
            origin_iso3="INVENTED-key",
            period="2026",
            value_qar="35911.08",
            weight_kg="271.13",
            quantity="43914.46",
            source_id="INVENTED-source",
        )
    ]


@pytest.mark.parametrize("value", ["NaN", "Infinity", True, "INVENTED-text"])
def test_customs_rounding_never_admits_a_value_that_is_not_a_decimal(tmp_path, value):
    row = dict(period="2026", value_qar=value, weight_kg="1.00", quantity="1.00")
    as_table(tmp_path, "pub_customs_import", row, CUSTOMS_COLUMNS)
    refuses_without_candidate(tmp_path, "producer_schema_refused")


def test_rounding_at_write_is_only_the_customs_table_of_d23(tmp_path):
    # The same over-scale value in any other table is still refused.
    row = dict(period="2026", value_qar="35911.075", weight_kg="1.00", quantity="1.00")
    as_table(tmp_path, "pub_sector_accounts", row, CUSTOMS_COLUMNS)
    refuses_without_candidate(tmp_path, "producer_schema_refused")


def test_untagged_row_takes_its_phase_record_row_source(tmp_path):
    two_source_inputs(tmp_path)
    change_phase(
        tmp_path,
        lambda phase: phase.update(
            row_sources={"pub_bank_credit": ["INVENTED-second"]}
        ),
    )
    assert candidate_rows(tmp_path, "pub_bank_credit")[0]["source_id"] == (
        "INVENTED-second"
    )


@pytest.mark.parametrize(
    "stored",
    [
        ["INVENTED-second", "INVENTED-second"],
        [""],
        [["INVENTED-second"]],
        ["INVENTED-unreleased"],
        "INVENTED-second",
    ],
)
def test_row_sources_misaligned_untyped_or_unreleased_are_refused(tmp_path, stored):
    two_source_inputs(tmp_path)
    change_phase(
        tmp_path, lambda phase: phase.update(row_sources={"pub_bank_credit": stored})
    )
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


@pytest.mark.parametrize("stored", [[], {}, "", 0, False])
def test_falsy_row_sources_of_a_sole_source_table_are_refused(tmp_path, stored):
    # R1-SPEC.pre F5: a falsy binding is not an absent one.
    inputs(tmp_path)
    change_phase(
        tmp_path, lambda phase: phase.update(row_sources={"pub_bank_credit": stored})
    )
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


@pytest.mark.parametrize("parent", [[], ["pub_bank_credit"], "pub_bank_credit"])
def test_row_sources_that_are_not_a_map_are_refused(tmp_path, parent):
    inputs(tmp_path)
    change_phase(tmp_path, lambda phase: phase.update(row_sources=parent))
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_null_row_sources_of_a_table_leave_its_rows_to_their_own_tags(tmp_path):
    inputs(tmp_path)
    change_phase(
        tmp_path, lambda phase: phase.update(row_sources={"pub_bank_credit": None})
    )
    assert candidate_rows(tmp_path, "pub_bank_credit")[0]["source_id"] == (
        "INVENTED-source"
    )


def test_row_own_tag_wins_over_the_stored_row_source(tmp_path):
    two_source_inputs(tmp_path)

    def plant(phase):
        phase["tables"]["pub_bank_credit"][0]["source_id"] = "INVENTED-source"
        phase["row_sources"] = {"pub_bank_credit": ["INVENTED-second"]}

    change_phase(tmp_path, plant)
    assert candidate_rows(tmp_path, "pub_bank_credit")[0]["source_id"] == (
        "INVENTED-source"
    )


QUARTER_COLUMNS = [
    dict(name="period", logical_type="string", nullable=False),
    dict(name="value", logical_type="decimal(18,2)", nullable=False),
]


def test_untagged_quarter_row_names_the_primary_source_and_keeps_both(tmp_path):
    # D24: the table keeps both source keys in its lineage.
    row = dict(period="2026", value="25.00")
    as_table(tmp_path, "pub_property_quarter", row, QUARTER_COLUMNS, two_sources=True)
    with patch.dict(
        producer._PRIMARY_SOURCE, {"pub_property_quarter": "INVENTED-second"}
    ):
        candidate = producer.prepare(tmp_path)
    tables = {item["name"]: item for item in candidate["tables"]}
    assert tables["pub_property_quarter"]["rows"][0]["source_id"] == "INVENTED-second"
    assert {
        item["source_id"]
        for item in tables["fact_lineage"]["rows"]
        if item["table_name"] == "pub_property_quarter"
    } == {"INVENTED-source", "INVENTED-second"}


def test_primary_source_outside_the_table_keys_is_refused(tmp_path):
    row = dict(period="2026", value="25.00")
    as_table(tmp_path, "pub_property_quarter", row, QUARTER_COLUMNS, two_sources=True)
    # The real primary key is not among this table's invented keys.
    assert producer._PRIMARY_SOURCE == {
        "pub_property_quarter": "prop_sales",
        "pub_place": "places_ovt/part-00014",
    }
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_untagged_row_of_another_two_source_table_is_still_refused(tmp_path):
    row = dict(period="2026", value="25.00")
    as_table(tmp_path, "pub_property_resi", row, QUARTER_COLUMNS, two_sources=True)
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_a_stored_layer_tag_names_its_receipted_source(tmp_path):
    # R1 real data: reviewed district landmarks store the layer tag of their
    # boundary source; the release names the receipted source key itself.
    inputs(tmp_path)

    def plant(phase):
        phase["tables"]["pub_bank_credit"][0]["source_id"] = "INVENTED-source.layer"

    change_phase(tmp_path, plant)
    with patch.dict(
        producer._LAYER_SOURCE, {"INVENTED-source.layer": "INVENTED-source"}
    ):
        rows = candidate_rows(tmp_path, "pub_bank_credit")
    assert rows[0]["source_id"] == "INVENTED-source"


def test_a_layer_tag_outside_the_table_keys_is_refused(tmp_path):
    inputs(tmp_path)

    def plant(phase):
        phase["tables"]["pub_bank_credit"][0]["source_id"] = "INVENTED-source.layer"

    change_phase(tmp_path, plant)
    with patch.dict(
        producer._LAYER_SOURCE, {"INVENTED-source.layer": "INVENTED-other"}
    ):
        refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_an_unlisted_layer_tag_is_still_refused(tmp_path):
    inputs(tmp_path)

    def plant(phase):
        phase["tables"]["pub_bank_credit"][0]["source_id"] = "INVENTED-source.layer"

    change_phase(tmp_path, plant)
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_the_layer_map_is_closed_to_the_district_landmark_tag():
    from eii_custodian.publicdata.places.review import DISTRICT_SOURCE

    assert producer._LAYER_SOURCE == {DISTRICT_SOURCE: "bnd_hdx"}


def test_a_tag_equal_to_one_table_key_names_that_key_when_parts_share_its_id():
    # R1 real data: the building parts carry the source id of their collection.
    receipts = {"INVENTED-a": {"source_id": "INVENTED-a"}}
    receipts["INVENTED-a/part-1"] = {"source_id": "INVENTED-a"}
    keys = ["INVENTED-a", "INVENTED-a/part-1"]
    assert producer._source_key("INVENTED-a", keys, receipts) == "INVENTED-a"
    assert producer._source_key("INVENTED-a/part-1", keys, receipts) == (
        "INVENTED-a/part-1"
    )


def test_a_shared_source_id_that_is_no_table_key_is_still_ambiguous():
    receipts = {
        "INVENTED-a/part-1": {"source_id": "INVENTED-a"},
        "INVENTED-a/part-2": {"source_id": "INVENTED-a"},
    }
    with pytest.raises(ValueError, match="producer_chain_incomplete"):
        producer._source_key("INVENTED-a", list(receipts), receipts)


PROVENANCE_COLUMNS = [
    *QUARTER_COLUMNS,
    dict(name="provenance", logical_type="string", nullable=False),
]


def test_the_stored_spelling_public_is_public(tmp_path):
    # R1 real data: the frame stores "Public" on pub_night_lights rows.
    row = dict(period="2026", value="25.00", provenance="Public")
    as_table(tmp_path, "pub_property_resi", row, PROVENANCE_COLUMNS)
    rows = candidate_rows(tmp_path, "pub_property_resi")
    assert rows[0]["provenance"] == "Public"


@pytest.mark.parametrize("value", ["Synthetic", "Simulated", "SYNTHETIC", "Lineage"])
def test_a_non_public_provenance_in_any_spelling_is_refused(tmp_path, value):
    row = dict(period="2026", value="25.00", provenance=value)
    as_table(tmp_path, "pub_property_resi", row, PROVENANCE_COLUMNS)
    refuses_without_candidate(tmp_path, "producer_non_public")


def test_the_go_live_deferral_is_closed_to_the_two_largest_tables():
    # D29 (2026-11-25): only these two tables of these two phases are deferred.
    assert producer._DEFERRED == {
        "frame": frozenset({"pub_pop_agesex_grid"}),
        "gis_property_singles": frozenset({"pub_trade_ext"}),
    }


def test_a_deferred_table_is_hashed_and_checked_but_not_written(tmp_path):
    inputs(tmp_path)
    body = (tmp_path / "assembly/gis_property_singles.json").read_bytes()
    with patch.dict(
        producer._DEFERRED, {"gis_property_singles": frozenset({"pub_bank_credit"})}
    ):
        candidate = producer.prepare(tmp_path)
    names = {item["name"] for item in candidate["tables"]}
    assert "pub_bank_credit" not in names
    assert {"source_registry", "fact_lineage"} <= names
    assert candidate["files"]["assembly/gis_property_singles.json"] == (
        hashlib.sha256(body).hexdigest()
    )


def test_a_deferred_table_with_a_broken_chain_is_still_refused(tmp_path):
    inputs(tmp_path)

    def plant(phase):
        phase["table_sources"]["pub_bank_credit"] = ["INVENTED-other"]

    change_phase(tmp_path, plant)
    with patch.dict(
        producer._DEFERRED, {"gis_property_singles": frozenset({"pub_bank_credit"})}
    ):
        refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_a_deferred_table_left_out_of_the_spec_is_still_refused(tmp_path):
    spec = inputs(tmp_path)
    spec["tables"] = [t for t in spec["tables"] if t["name"] != "pub_bank_credit"]
    dump(tmp_path / "review/release_spec.json", spec)
    with patch.dict(
        producer._DEFERRED, {"gis_property_singles": frozenset({"pub_bank_credit"})}
    ):
        with pytest.raises(ValueError):
            producer.prepare(tmp_path)
    assert not (tmp_path / "assembly/release_candidate.json").exists()


def test_the_place_primary_source_is_the_one_data_part_of_its_source():
    from eii_custodian.publicdata.assembly_sources import SOURCE_COMPONENTS

    assert SOURCE_COMPONENTS["places_ovt"] == frozenset({"places_ovt/part-00014"})
    assert producer._PRIMARY_SOURCE["pub_place"] in SOURCE_COMPONENTS["places_ovt"]
