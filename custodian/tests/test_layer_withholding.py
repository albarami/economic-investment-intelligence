"""Release-table withholding events, with invented rows and bound artefacts."""

from __future__ import annotations

import builtins
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path

import public_assembly_fixture as assembly_fixture
import public_release_fixture as fixture
import pytest
from custodian.tests.test_operations_assembly import envelope, json_value
from pydantic import ValidationError

from eii_core.manifest import ColumnSpec, canonical_json
from eii_custodian.publicdata.places.display import DISPLAY_CONTEXT_TRANSFORM
from eii_custodian.release import producer
from eii_custodian.release.artefacts import place_artefact
from eii_custodian.release.assembly import build
from eii_custodian.release.public_only import TableWrite, write_public_only
from eii_product.api.public_layers import FDI_FIELDS

LAYER_KEYS = (
    "commercial_points",
    "landmarks",
    "fdi_projects",
    "public_places",
    "health_centres",
    "rail_plan",
)
REASON_KEYS = (
    "published_text_length",
    "published_text_form",
    "published_text_identifier",
)
TARGET_TABLES = (
    "pub_poi_comm",
    "gazetteer",
    "fdi_projects",
    "pub_place",
    "pub_place_fsq",
    "pub_health_centre",
    "pub_rail_plan",
)


def _table(tables: Sequence[TableWrite], name: str) -> TableWrite:
    return next(table for table in tables if table.name == name)


def _replace(
    tables: Sequence[TableWrite], name: str, rows: Sequence[Mapping[str, object]]
) -> tuple[TableWrite, ...]:
    return tuple(
        TableWrite(table.name, table.columns, tuple(rows))
        if table.name == name
        else table
        for table in tables
    )


def _row(tables: Sequence[TableWrite], table_name: str, **changes: object) -> dict:
    row = dict(_table(tables, table_name).rows[0])
    if table_name == "fdi_projects":
        columns = {column.name: column for column in _table(tables, table_name).columns}
        for field in FDI_FIELDS:
            if columns[field].nullable:
                row[field] = None
    row.update(changes)
    row["source_id"] = fixture.SOURCE_ID
    return row


def invented_layers() -> tuple[TableWrite, ...]:
    """Six layer projections; each quantity below is a refusal-event count."""
    tables = fixture.release_ready(fixture._cards_tables())
    replacements = {
        "pub_poi_comm": [
            _row(
                tables,
                "pub_poi_comm",
                feature_key="INVENTED-commercial-control",
                name="INVENTED Control 2",
            ),
            _row(
                tables,
                "pub_poi_comm",
                feature_key="INVENTED-commercial-form",
                name="INVENTED Shop ٢",
            ),
        ],
        "gazetteer": [
            _row(
                tables,
                "gazetteer",
                place_key="INVENTED-landmark-control",
                kind="landmark",
                name_en="INVENTED Control 2",
            ),
            _row(
                tables,
                "gazetteer",
                place_key="INVENTED-landmark-length",
                kind="landmark",
                name_en="x" * 200 + "2",
            ),
            _row(
                tables,
                "gazetteer",
                place_key="INVENTED-" + "1" * 8,
                kind="landmark",
                name_en="INVENTED Control 2",
            ),
            _row(
                tables,
                "gazetteer",
                place_key="INVENTED-ignored",
                kind="district",
                name_en=" INVENTED Ignored 2",
            ),
        ],
        "fdi_projects": [
            _row(
                tables,
                "fdi_projects",
                project_key="INVENTED-fdi-control",
                company="INVENTED Control 2",
            ),
            _row(
                tables,
                "fdi_projects",
                project_key="INVENTED-fdi-primary",
                company=" INVENTED Co 2",
                description=" INVENTED Description 2",
            ),
            _row(
                tables,
                "fdi_projects",
                project_key="fdi_abcd" + "1" * 8 + "abcd",
                company="INVENTED Control 2",
                sector=" INVENTED Sector 2",
                description="x" * 200 + "2",
            ),
        ],
        "pub_place": [
            _row(
                tables,
                "pub_place",
                place_id="INVENTED-place-control",
                name="INVENTED Control 2",
            ),
            _row(
                tables,
                "pub_place",
                place_id="INVENTED-place-form",
                name=" INVENTED Place 2",
            ),
        ],
        "pub_place_fsq": [
            _row(
                tables,
                "pub_place_fsq",
                fsq_place_id="INVENTED-fsq-control",
                name="INVENTED Control 2",
            ),
            _row(
                tables,
                "pub_place_fsq",
                fsq_place_id="INVENTED-fsq-identifier",
                name="INVENTED " + "1" * 11,
            ),
        ],
        "pub_health_centre": [
            _row(
                tables,
                "pub_health_centre",
                feature_key="INVENTED-health-control",
                name_en="INVENTED Control 2",
            ),
            _row(
                tables,
                "pub_health_centre",
                feature_key="INVENTED-health-form",
                name_en=" INVENTED Centre 2",
            ),
        ],
        "pub_rail_plan": [
            _row(
                tables,
                "pub_rail_plan",
                feature_key="INVENTED-rail-control",
                name_en="INVENTED Control 2",
            ),
            _row(
                tables,
                "pub_rail_plan",
                feature_key="INVENTED-rail-identifier",
                name_en="INVENTED Rail " + "1" * 8,
            ),
        ],
    }
    for name, rows in replacements.items():
        tables = _replace(tables, name, rows)
    return tables


def _counts(total: int, **reasons: int) -> dict:
    return dict(
        withheld_count=total,
        by_reason_key={key: reasons.get(key, 0) for key in REASON_KEYS},
    )


def _expected() -> dict:
    return {
        "version": 1,
        "layers": {
            "commercial_points": _counts(1, published_text_form=1),
            "landmarks": _counts(
                2, published_text_length=1, published_text_identifier=1
            ),
            "fdi_projects": _counts(
                4,
                published_text_length=1,
                published_text_form=2,
                published_text_identifier=1,
            ),
            "public_places": _counts(
                2, published_text_form=1, published_text_identifier=1
            ),
            "health_centres": _counts(1, published_text_form=1),
            "rail_plan": _counts(1, published_text_identifier=1),
        },
    }


def test_exact_layer_events():
    from eii_custodian.release.layer_withholding import record_bytes

    tables = invented_layers()
    assert json.loads(record_bytes(tables)) == _expected()
    empty = tables
    for name in TARGET_TABLES:
        empty = _replace(empty, name, ())
    explicit_zero = _counts(0)
    assert json.loads(record_bytes(empty)) == {
        "version": 1,
        "layers": {key: explicit_zero for key in LAYER_KEYS},
    }
    only_place = tuple(table for table in tables if table.name != "pub_place_fsq")
    only_fsq = tuple(table for table in tables if table.name != "pub_place")
    assert json.loads(record_bytes(only_place))["layers"]["public_places"] == _counts(
        1, published_text_form=1
    )
    assert json.loads(record_bytes(only_fsq))["layers"]["public_places"] == _counts(
        1, published_text_identifier=1
    )


def test_rule_boundaries():
    from eii_core.layer_text import _key_published_text_refusal

    cases = (
        ("x" * 199 + "2", None),
        ("x" * 200 + "2", "published_text_length"),
        ("INVENTED-" + "1" * 7, None),
        ("INVENTED-" + "1" * 8, "published_text_identifier"),
        ("INVENTED-" + "1" * 9, None),
        ("INVENTED-" + "1" * 10, None),
        ("INVENTED-" + "1" * 11, "published_text_identifier"),
        ("INVENTED-" + "1" * 12, None),
        (" INVENTED 2", "published_text_form"),
        ("INVENTED 2 ", "published_text_form"),
        ("INVENTED ٢", "published_text_form"),
    )
    for value, expected in cases:
        assert _key_published_text_refusal(value) == expected
    with pytest.raises(ValidationError, match="published_text_character"):
        _key_published_text_refusal("2\u200d")


@pytest.mark.parametrize("fault", ["missing_credit", "off_chain", "missing_table"])
def test_chain_required(fault):
    from eii_custodian.release.layer_withholding import record_bytes

    tables = invented_layers()
    if fault == "missing_credit":
        registry = _table(tables, "source_registry")
        rows = [dict(row) for row in registry.rows]
        rows[0]["terms_read_on"] = ""
        tables = _replace(tables, "source_registry", rows)
    elif fault == "off_chain":
        commercial = _table(tables, "pub_poi_comm")
        rows = [dict(row) for row in commercial.rows]
        rows[0]["source_id"] = "INVENTED-off-chain"
        tables = _replace(tables, "pub_poi_comm", rows)
    else:
        tables = tuple(table for table in tables if table.name != "pub_rail_plan")
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        record_bytes(tables)


def test_no_response_input(monkeypatch):
    from eii_custodian.release.layer_withholding import record_bytes

    tables = invented_layers()
    original_import = builtins.__import__

    def no_product(name, *args, **kwargs):
        if name == "eii_product" or name.startswith("eii_product."):
            raise AssertionError("product/API import during release production")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_product)
    invented_response = {"withheld": []}
    before = record_bytes(tables)
    invented_response["withheld"] = [{"reason_key": "published_text_form"}] * 17
    assert record_bytes(tables) == before


def _producer_cache(tmp_path: Path, path: str, body: bytes):
    cache = tmp_path / "INVENTED-producer"
    spec = assembly_fixture.inputs(cache)
    source = tmp_path / "INVENTED-report-source"
    source.write_bytes(body)
    ref = place_artefact(cache, path, source)
    spec["artefacts"] = [ref]
    assembly_fixture.dump(cache / producer.SPEC, spec)
    return cache, spec, ref


def _assembly(cache: Path, tables: Sequence[TableWrite], path: str, body: bytes):
    document = envelope(cache)
    report = cache / path
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_bytes(body)
    digest = hashlib.sha256(body).hexdigest()
    document["sources"] = list(fixture._cards_sources())
    document["tables"] = json.loads(
        json.dumps(
            [
                dict(
                    name=table.name,
                    columns=[asdict(c) for c in table.columns],
                    rows=table.rows,
                )
                for table in tables
            ],
            default=json_value,
        )
    )
    document["artefacts"] = [dict(path=path, sha256=digest)]
    document["files"][path] = digest
    (cache / "assembly/release.json").write_text(json.dumps(document))
    review_path = cache / "assembly/release_review.json"
    review = json.loads(review_path.read_bytes())
    review["input_sha256"] = hashlib.sha256(
        canonical_json(document).encode()
    ).hexdigest()
    review_path.write_text(json.dumps(review))
    return document


def test_manifest_binding(tmp_path, monkeypatch):
    from eii_custodian.release.layer_withholding import (
        PATH,
        record_bytes,
        stage_withholding,
    )

    tables = invented_layers()
    body = record_bytes(tables)
    assert record_bytes(tables) == body
    cache = tmp_path / "INVENTED-stage"
    cache.mkdir()
    refs = stage_withholding(cache, tables)
    assert len(refs) == 1 and refs[0]["path"] == PATH
    assert (cache / PATH).read_bytes() == body
    assert refs[0]["sha256"] == hashlib.sha256(body).hexdigest()

    from eii_custodian.release import spec_draft

    registry_row = dict(_table(tables, "source_registry").rows[0])
    monkeypatch.setattr(
        spec_draft,
        "_source",
        lambda *_args: (dict(registry_row), {}),
    )
    projections = {
        name: dict(
            rows=json.loads(json.dumps(_table(tables, name).rows, default=json_value)),
            columns=[
                asdict(column)
                for column in _table(tables, name).columns
                if column.name != "source_id"
            ],
            source_keys=[fixture.SOURCE_ID],
            phase="gis_property_singles",
            row_sources={},
        )
        for name in TARGET_TABLES
    }
    projected = spec_draft._projection_tables(
        cache, projections, {fixture.SOURCE_ID: {}}
    )
    assert record_bytes(projected) == body
    undeclared = dict(projections)
    undeclared["pub_rail_plan"] = dict(undeclared["pub_rail_plan"])
    undeclared["pub_rail_plan"]["rows"] = [
        dict(row) for row in undeclared["pub_rail_plan"]["rows"]
    ]
    undeclared["pub_rail_plan"]["rows"][0]["INVENTED-undeclared"] = 1
    with pytest.raises(ValueError, match=r"\Aproducer_schema_refused\Z"):
        spec_draft._projection_tables(cache, undeclared, {fixture.SOURCE_ID: {}})

    destination = tmp_path / "INVENTED-release"
    scalars = dict(fixture._scalars(), code_version="cd" * 20)
    release_id = write_public_only(
        destination,
        scalars,
        fixture._cards_sources(),
        tables,
        artefacts=refs,
    )
    manifest = json.loads((destination / "manifest.json").read_bytes())
    assert manifest["release_id"] == release_id
    assert manifest["artefacts"] == refs

    changed = json.loads(body)
    changed["layers"]["rail_plan"]["withheld_count"] += 1
    changed_body = canonical_json(changed).encode()
    changed_ref = dict(path=PATH, sha256=hashlib.sha256(changed_body).hexdigest())
    other_id = write_public_only(
        tmp_path / "INVENTED-other-release",
        scalars,
        fixture._cards_sources(),
        tables,
        artefacts=[changed_ref],
    )
    assert other_id != release_id

    assembly_cache = tmp_path / "INVENTED-assembly"
    _assembly(assembly_cache, tables, PATH, body)
    assert build(assembly_cache, tmp_path / "INVENTED-built") == release_id

    stale = json.loads(body)
    stale["layers"]["health_centres"]["withheld_count"] += 1
    stale_body = canonical_json(stale).encode()
    stale_cache = tmp_path / "INVENTED-stale"
    _assembly(stale_cache, tables, PATH, stale_body)
    with pytest.raises(ValueError, match=r"\Aassembly_input_refused\Z"):
        build(stale_cache, tmp_path / "INVENTED-stale-output")

    metadata = dict(json.loads(body), release_id="ab" * 32)
    metadata_cache = tmp_path / "INVENTED-metadata"
    _assembly(metadata_cache, tables, PATH, canonical_json(metadata).encode())
    with pytest.raises(ValueError, match=r"\Aassembly_input_refused\Z"):
        build(metadata_cache, tmp_path / "INVENTED-metadata-output")

    producer_cache, _spec, _ref = _producer_cache(tmp_path, PATH, body)
    producer.prepare(producer_cache)
    (producer_cache / PATH).write_bytes(body + b" ")
    with pytest.raises(ValueError, match=r"\Aproducer_hash_mismatch\Z"):
        producer.prepare(producer_cache)

    repeated_cache, repeated_spec, repeated_ref = _producer_cache(
        tmp_path / "INVENTED-repeated", PATH, body
    )
    repeated_spec["artefacts"].append(dict(repeated_ref))
    assembly_fixture.dump(repeated_cache / producer.SPEC, repeated_spec)
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        producer.prepare(repeated_cache)

    mismatch_cache, mismatch_spec, _ = _producer_cache(
        tmp_path / "INVENTED-mismatch", PATH, body
    )
    mismatch_spec["artefacts"][0]["sha256"] = "cd" * 32
    assembly_fixture.dump(mismatch_cache / producer.SPEC, mismatch_spec)
    with pytest.raises(ValueError, match=r"\Aproducer_hash_mismatch\Z"):
        producer.prepare(mismatch_cache)


LISTING_KEY = "INVENTED-source"
RECEIPT_SOURCE = "INVENTED-receipt-sid"


def _stored_value(value: object) -> object:
    return json.loads(json.dumps(value, default=json_value))


def _stored_row(row: Mapping[str, object], source_id: str) -> dict[str, object]:
    stored = {name: _stored_value(value) for name, value in row.items()}
    stored["source_id"] = source_id
    return stored


def _fill_nulls(row: dict[str, object], columns: Sequence) -> None:
    types = {column.name: column.logical_type for column in columns}
    for name, value in list(row.items()):
        if value is None:
            row[name] = 1 if types.get(name) == "int" else "INVENTED-filled"


def _six_layer_cache(
    cache: Path,
    *,
    source_id: str = LISTING_KEY,
    null_unresolved: bool = False,
    resolve_unresolved: bool = False,
    empty_later_gazetteer: bool = False,
) -> dict[str, dict[str, str]]:
    from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
    from eii_custodian.publicdata.gate_report import CONFIRMATION_TASKS

    body = b'[{"INVENTED":"layer"}]'
    receipt = dict(
        source_id=source_id,
        key=LISTING_KEY,
        kind="portal_dataset",
        title_en="INVENTED-layer-series",
        publisher="INVENTED-publisher",
        fetch_url="https://invented.invalid/layers",
        licence_id="INVENTED-licence",
        licence_basis="dataset",
        retrieved_utc="2026-01-02T00:00:00Z",
        terms_words="terms to be read",
        terms_read_on="pending",
        public_splits=[],
        commit_allowed=False,
        switched_off=False,
    )
    snapshot = publish_snapshot(cache / LISTING_KEY, "json", body, receipt)
    tables = invented_layers()
    stored: dict[str, list[dict[str, object]]] = {}
    for name in TARGET_TABLES:
        table = _table(tables, name)
        rows = [_stored_row(row, source_id) for row in table.rows]
        if resolve_unresolved:
            for row in rows:
                _fill_nulls(row, table.columns)
        if name == "pub_health_centre":
            for row in rows:
                row["period"] = "INVENTED-period" if resolve_unresolved else None
        if name == "pub_poi_comm":
            for row in rows:
                row["category"] = "INVENTED-category" if resolve_unresolved else None
        if name == "fdi_projects":
            for row in rows:
                if "provenance" in row:
                    row["provenance"] = "public"
        stored[name] = rows
    if null_unresolved:
        stored["pub_health_centre"][0]["period"] = None
        stored["pub_poi_comm"][0]["category"] = None
    listing = {
        LISTING_KEY: dict(
            format="sidecar",
            receipt=snapshot.receipt_path.relative_to(cache).as_posix(),
            body=snapshot.path.relative_to(cache).as_posix(),
        )
    }
    chain = {LISTING_KEY: dict(snapshot.sidecar)}
    places = stored.pop("pub_place")
    places[0]["display_context"] = "outside"
    places[1]["display_context"] = None
    frame = {"pub_place": places}
    if empty_later_gazetteer:
        frame["gazetteer"] = stored["gazetteer"]
        stored["gazetteer"] = []
    report = "places_s2_t06/build_report.json"
    digest = assembly_fixture.dump(
        cache / report, dict(display_context_transform=DISPLAY_CONTEXT_TRANSFORM)
    )
    assembly_fixture.dump(
        cache / "assembly/frame.json",
        dict(
            method="public-assembly.frame",
            method_version="1",
            source_chain=chain,
            table_sources={name: [LISTING_KEY] for name in frame},
            tables=frame,
            files={report: digest},
        ),
    )
    assembly_fixture.dump(
        cache / "assembly/gis_property_singles.json",
        dict(
            method="public-assembly.gis_property_singles",
            method_version="1",
            source_chain=chain,
            table_sources={name: [LISTING_KEY] for name in stored},
            tables=stored,
        ),
    )
    assembly_fixture.dump(
        cache / "assembly/final_audit.json",
        dict(
            completeness=[dict(state="in use")],
            terms=[dict(own_words_state="pending")],
            oi03=dict(state="recorded"),
            confirmations=[
                dict(task=task, state="recorded") for task in CONFIRMATION_TASKS
            ],
            regressions=dict(missing=[], mismatch=""),
        ),
    )
    return listing


def test_draft_keeps_verified_nulls_and_unresolved_metadata(tmp_path):
    from eii_custodian.release.layer_withholding import PATH
    from eii_custodian.release.spec_draft import draft

    cache = tmp_path / "INVENTED-draft-nulls"
    listing = _six_layer_cache(cache, null_unresolved=True)
    document = draft(cache, listing)
    assert "pub_health_centre.period" in document["unresolved_columns"]
    assert "pub_poi_comm.category" in document["unresolved_columns"]
    for table in document["tables"]:
        for column in table["columns"]:
            if table["name"] + "." + column["name"] in document["unresolved_columns"]:
                assert column == dict(
                    name=column["name"], logical_type="unresolved", nullable=True
                )
    assert (cache / PATH).is_file()


def test_draft_empty_later_owner_drops_earlier_projection(tmp_path):
    from eii_custodian.release.layer_withholding import PATH
    from eii_custodian.release.spec_draft import draft

    cache = tmp_path / "INVENTED-draft-empty-owner"
    listing = _six_layer_cache(
        cache, empty_later_gazetteer=True, resolve_unresolved=True
    )
    document = draft(cache, listing)
    assert "gazetteer" not in {table["name"] for table in document["tables"]}
    assert any(item["name"] == "gazetteer" for item in document["omitted_empty_tables"])
    assert not (cache / PATH).exists()


def test_draft_decoded_chain_agrees_with_producer(tmp_path, monkeypatch):
    from eii_custodian.release.assembly import decode
    from eii_custodian.release.layer_withholding import PATH, record_bytes
    from eii_custodian.release.spec_draft import DRAFT, draft

    # The producer asks a health row for the source of its kind, so the one
    # source of this fixture carries the key that a centre names.
    monkeypatch.setitem(globals(), "LISTING_KEY", "gis_phcc")
    cache = tmp_path / "INVENTED-draft-chain"
    listing = _six_layer_cache(cache, source_id=RECEIPT_SOURCE, resolve_unresolved=True)
    document = draft(cache, listing)
    placed = (cache / PATH).read_bytes()
    spec = json.loads((cache / DRAFT).read_bytes())
    spec["scalars"] = dict(fixture._scalars(), code_version="cd" * 20)
    assert spec.pop("unresolved_columns") == []
    assert spec.pop("omitted_empty_tables") == []
    assembly_fixture.dump(cache / producer.SPEC, spec)
    (cache / DRAFT).unlink()
    candidate = producer.prepare(cache)
    decoded = []
    for item in candidate["tables"]:
        columns = tuple(ColumnSpec(**column) for column in item["columns"])
        rows = tuple(
            {column.name: decode(row[column.name], column) for column in columns}
            for row in item["rows"]
        )
        decoded.append(TableWrite(item["name"], columns, rows))
    assert record_bytes(decoded) == placed
    registry = next(table for table in decoded if table.name == "source_registry")
    assert type(registry.rows[0]["retrieved_on"]).__name__ == "date"
    assert registry.rows[0]["source_id"] == LISTING_KEY
    commercial = next(table for table in decoded if table.name == "pub_poi_comm")
    assert {row["source_id"] for row in commercial.rows} == {LISTING_KEY}
    assert document["sources"][LISTING_KEY]["format"] == "sidecar"


def test_missing_report_assembly_refuses_before_publication(tmp_path):
    from eii_custodian.release.layer_withholding import PATH, record_bytes

    tables = invented_layers()
    body = record_bytes(tables)
    cache = tmp_path / "INVENTED-missing-report"
    document = _assembly(cache, tables, PATH, body)
    (cache / PATH).unlink()
    document["artefacts"] = [
        item for item in document["artefacts"] if item["path"] != PATH
    ]
    document["files"].pop(PATH, None)
    (cache / "assembly/release.json").write_text(json.dumps(document))
    review_path = cache / "assembly/release_review.json"
    review = json.loads(review_path.read_bytes())
    review["input_sha256"] = hashlib.sha256(
        canonical_json(document).encode()
    ).hexdigest()
    review_path.write_text(json.dumps(review))
    destination = tmp_path / "INVENTED-missing-report-output"
    with pytest.raises(ValueError, match=r"\Aassembly_input_refused\Z"):
        build(cache, destination)
    assert not destination.exists()
