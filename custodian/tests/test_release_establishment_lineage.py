"""Replay an invented additions record with the late size rows still unadorned."""

import json
from types import SimpleNamespace

import pytest
from custodian.tests.test_release_producer import (
    candidate_rows,
    refuses_without_candidate,
    two_source_inputs,
)
from public_assembly_fixture import approve, dump

from eii_core.manifest import canonical_json
from eii_custodian.publicdata.additions.common import attach_lineage
from eii_custodian.publicdata.series.establishment import sec_hr_size_establishment_rows
from eii_custodian.release import producer, spec_draft

TABLE = "pub_establishment_size"
SIZE = "sec_hr_size"
OTHER = "INVENTED-source"
PHASE = "assembly/additions.json"


def size_rows():
    rows = sec_hr_size_establishment_rows(
        [
            dict(
                year="2026",
                activity_code=561,
                size_of_establishment="Establishments with less than 10 Employees",
                number_of_employees=13,
                number_of_establishments=3,
            )
        ]
    )
    return [dict(row, source_key=SIZE) for row in rows]


@pytest.fixture
def mixed(tmp_path, monkeypatch):
    spec = two_source_inputs(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    path.rename(tmp_path / PHASE)
    chain = phase["source_chain"]
    first = chain[OTHER]
    normal = attach_lineage(
        dict(size_rows()[0], table_code="INVENTED-bulletin", value="17"),
        source_key=OTHER,
        publisher=first["publisher"],
        licence_id=first["licence_id"],
        licence_basis=first["licence_basis"],
        retrieved_utc=first["retrieved_utc"],
        sha256=first["sha256"],
        period="2025",
        method="invented.industry.establishments@3",
    )
    entry = SimpleNamespace(
        key=SIZE,
        source_id=SIZE,
        publisher="INVENTED-size-publisher",
        licence_id="INVENTED-size-licence",
        licence_basis="owner_decision",
        skip_reason="",
    )
    monkeypatch.setattr(producer, "load_registry", lambda: (entry,))
    ref = spec["sources"][SIZE] = spec["sources"].pop("INVENTED-second")
    receipt = chain[SIZE] = chain.pop("INVENTED-second")
    receipt.update(
        key=SIZE,
        source_id=SIZE,
        licence_id=entry.licence_id,
        licence_basis=entry.licence_basis,
        retrieved_utc="2026-02-03T04:05:06Z",
    )
    ref["receipt"]["sha256"] = dump(tmp_path / ref["receipt"]["path"], receipt)
    rows = [normal, *size_rows()]
    keys = [OTHER, SIZE]
    phase.update(
        method="public-assembly.additions",
        tables={TABLE: rows},
        table_sources={TABLE: keys},
    )
    dump(tmp_path / PHASE, phase)
    columns = spec_draft._columns(rows)
    next(c for c in columns if c["name"] == "value")["logical_type"] = "decimal(18,2)"
    spec["tables"][0].update(
        name=TABLE, phase="additions", source_keys=keys, columns=columns
    )
    dump(tmp_path / producer.SPEC, spec)
    return entry, receipt, phase, spec


def test_mixed_establishment_lineage(tmp_path, mixed):
    entry, receipt, phase, _ = mixed
    held = (tmp_path / PHASE).read_bytes()
    approve(tmp_path)
    document = producer.produce(tmp_path)
    table = next(item for item in document["tables"] if item["name"] == TABLE)
    assert len(table["rows"]) == 3
    for original, row in zip(
        phase["tables"][TABLE][1:], table["rows"][1:], strict=True
    ):
        assert row == dict(
            original,
            value=str(original["value"]),
            source_id=SIZE,
            publisher=entry.publisher,
            licence_id=entry.licence_id,
            licence_basis=entry.licence_basis,
            retrieved_utc=receipt["retrieved_utc"],
            sha256=receipt["sha256"],
            method="eii_custodian.publicdata.series.establishment."
            f"sec_hr_size_establishment_rows@{phase['method_version']}",
        )
    assert (tmp_path / PHASE).read_bytes() == held


def test_normal_establishment_bytes_unchanged(tmp_path, mixed):
    normal = mixed[2]["tables"][TABLE][0]
    expected = canonical_json(dict(normal, source_id=OTHER)).encode()
    assert canonical_json(candidate_rows(tmp_path, TABLE)[0]).encode() == expected


@pytest.mark.parametrize("field", ["sha256", "retrieved_utc"])
@pytest.mark.parametrize("missing", [True, False])
def test_incomplete_size_receipt(tmp_path, mixed, field, missing):
    _, receipt, _, spec = mixed
    if missing:
        del receipt[field]
    else:
        receipt[field] = ""
    ref = spec["sources"][SIZE]["receipt"]
    ref["sha256"] = dump(tmp_path / ref["path"], receipt)
    dump(tmp_path / producer.SPEC, spec)
    refuses_without_candidate(tmp_path, f"producer_receipt_{field}_invalid")


@pytest.mark.parametrize("version", [None, "", 1, "1.0"])
def test_invalid_additions_version(tmp_path, mixed, version):
    phase = mixed[2]
    if version is None:
        del phase["method_version"]
    else:
        phase["method_version"] = version
    dump(tmp_path / PHASE, phase)
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


def test_missing_size_entry(tmp_path, mixed, monkeypatch):
    monkeypatch.setattr(producer, "load_registry", tuple)
    refuses_without_candidate(tmp_path, "producer_chain_incomplete")


@pytest.mark.parametrize("field", ["publisher", "licence_id", "licence_basis"])
def test_empty_size_entry_field(tmp_path, mixed, field):
    setattr(mixed[0], field, "")
    refuses_without_candidate(tmp_path, "lineage_incomplete")


@pytest.mark.parametrize("index", [0, 1])
def test_partial_lineage_is_not_replaced(tmp_path, mixed, index):
    phase = mixed[2]
    row = phase["tables"][TABLE][index]
    if index == 0:
        del row["publisher"]
    else:
        row["publisher"] = "INVENTED-already-present"
    dump(tmp_path / PHASE, phase)
    refuses_without_candidate(tmp_path, "producer_schema_refused")


def test_no_enrichment_for_another_source(tmp_path, mixed):
    phase = mixed[2]
    phase["tables"][TABLE][1]["source_key"] = OTHER
    dump(tmp_path / PHASE, phase)
    refuses_without_candidate(tmp_path, "producer_schema_refused")


def test_existing_size_lineage_is_retained(tmp_path, mixed):
    entry, receipt, phase, _ = mixed
    size = phase["tables"][TABLE][1]
    size.update(
        publisher=entry.publisher,
        licence_id=entry.licence_id,
        licence_basis=entry.licence_basis,
        retrieved_utc=receipt["retrieved_utc"],
        sha256=receipt["sha256"],
        method="invented.previous.size@1",
    )
    dump(tmp_path / PHASE, phase)
    assert candidate_rows(tmp_path, TABLE)[1] == dict(
        size, source_id=SIZE, value=str(size["value"])
    )


def test_missing_size_receipt(tmp_path, mixed):
    ref = mixed[3]["sources"][SIZE]["receipt"]
    (tmp_path / ref["path"]).unlink()
    refuses_without_candidate(tmp_path, "producer_receipt_missing")
