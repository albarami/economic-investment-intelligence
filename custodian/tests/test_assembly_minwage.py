"""Statutory rule rows and citation lineage on invented receipts and wages."""

import json
from pathlib import Path

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_public_series import series_cache
from custodian.tests.test_source_completeness import entry, receipt

from eii_custodian.publicdata import completeness as c
from eii_custodian.publicdata.assembly import AssemblyError


def wage_build(tmp_path, survey, receipt_state="valid"):
    row = entry(
        "ref_min_wage", kind="citation_only", release_tables=("pub_wage_table",)
    )
    build = context(tmp_path, (row,))
    if receipt_state != "absent":
        build.receipts[row.key] = {**receipt(row), "sha256": "CITATION_ONLY"}
        if receipt_state == "licence_drift":
            build.receipts[row.key]["licence_id"] = "Invented different licence"
    if survey:
        fixtures = json.loads(
            (
                Path(__file__).parent / "fixtures/series/confirmed_shapes.json"
            ).read_text()
        )
        wage, digest = series_cache(tmp_path, "wage_occ", fixtures["wage_occ"])
        build.entries += (wage,)
        build.selected[wage.key] = digest
    if survey:
        # Invented wages do not satisfy the unrelated full-pack regression pins.
        with pytest.raises(AssemblyError, match=r"^assembly_regression_refused$"):
            build.series_stage()
    else:
        build.series_stage()
    return row, build


def minimum_check(row, build):
    return c.check(
        entries=(row,),
        pack=c.Pack({row.source_id: ()}, frozenset()),
        inventory={row.source_id: ()},
        catalogue={"pub_wage_table"},
        receipts={
            key: value for key, value in build.receipts.items() if key == row.key
        },
        outputs={
            key: value for key, value in build.source_tables.items() if key == row.key
        },
        absences={},
        cached_source_ids=(),
    )


@pytest.mark.parametrize("survey", [False, True])
def test_minwage_exact_rows_and_credit(tmp_path, survey):
    row, build = wage_build(tmp_path, survey)
    rows = build.tables.get("pub_wage_table", [])
    assert [item for item in rows if item["table_code"] == row.key] == [
        {
            "table_code": "ref_min_wage",
            "period": "2020",
            "breakdown_key": "ALL",
            "indicator": indicator,
            "unit": "QAR",
            "value": value,
            "source_id": "ref_min_wage",
        }
        for indicator, value in (
            ("statutory_minimum_basic", "1000.00"),
            ("statutory_minimum_housing_allowance", "500.00"),
            ("statutory_minimum_food_allowance", "300.00"),
        )
    ]
    result = minimum_check(row, build)
    assert {"id": row.key, "state": "in use", "reason": ""} in result, result
    record = json.loads((tmp_path / "assembly/series_stage.json").read_text())
    assert record["row_sources"]["pub_wage_table"][-3:] == [row.key] * 3
    chain = record["source_chain"][row.key]
    for field in ("sha256", "retrieved_utc", "licence_id"):
        assert chain[field] == build.receipts[row.key][field]
    if survey:
        internal = json.loads(
            (tmp_path / "series/internal/pub_wage_table.json").read_text()
        )
        assert rows[:-3] == internal["rows"]
        assert record["row_sources"]["pub_wage_table"][:-3] == internal["row_sources"]
        assert build.source_tables["wage_occ"] == ["pub_wage_table"]


@pytest.mark.parametrize(
    "receipt_state,expected_reason",
    [
        ("absent", "source_receipt_missing: missing or invalid receipt"),
        ("licence_drift", "source_receipt_missing: field=licence_id"),
    ],
    ids=["absent", "licence_drift"],
)
def test_minwage_invalid_receipt_withholds_rows_and_credit(
    tmp_path, receipt_state, expected_reason
):
    row, build = wage_build(tmp_path, True, receipt_state)
    assert all(item["table_code"] != row.key for item in build.tables["pub_wage_table"])
    assert row.key not in build.table_sources["pub_wage_table"]
    assert row.key not in build.source_tables
    assert {
        "id": row.key,
        "state": "failed",
        "reason": expected_reason,
    } in minimum_check(row, build)


def citation_release_inputs(cache):
    """Actual wage writer, invented parent metadata and sibling page bytes."""
    import hashlib

    from public_assembly_fixture import dump, inputs

    from eii_custodian.publicdata.fetch.registry import citation_sibling, load_registry
    from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
    from eii_custodian.release import spec_draft

    _, build = wage_build(cache, False)
    spec = inputs(cache)
    (cache / "assembly/gis_property_singles.json").unlink()
    entries = load_registry()
    sibling = citation_sibling("ref_min_wage", entries)
    parent = next(row for row in entries if row.key == "ref_min_wage")
    phase_path = cache / "assembly/series_stage.json"
    phase = json.loads(phase_path.read_bytes())
    phase["source_chain"][parent.key].update(
        source_id=parent.source_id,
        fetch_url=parent.url,
        publisher="INVENTED-parent-publisher",
        retrieved_utc="2026-01-01T00:00:00Z",
    )
    dump(phase_path, phase)
    receipt = dict(
        {
            field: value
            for field, value in phase["source_chain"][parent.key].items()
            if field != "sha256"
        },
        key=sibling.key,
        kind="public_page",
        title_en="INVENTED-citation-page",
        publisher="INVENTED-sibling-publisher",
        retrieved_utc="2026-01-02T00:00:00Z",
        licence_id="unconfirmed",
        licence_basis="owner_decision",
    )
    snapshot = publish_snapshot(
        cache / sibling.key, "html", b"<html>INVENTED wage citation</html>", receipt
    )
    receipt_path = snapshot.receipt_path.relative_to(cache).as_posix()
    body_path = snapshot.path.relative_to(cache).as_posix()
    spec["sources"] = {
        parent.key: dict(
            format="sidecar",
            receipt=dict(
                path=receipt_path,
                sha256=hashlib.sha256(snapshot.receipt_path.read_bytes()).hexdigest(),
            ),
            body=dict(path=body_path, sha256=snapshot.sha256),
        )
    }
    spec["tables"] = [
        dict(
            name="pub_wage_table",
            phase="series_stage",
            columns=spec_draft._columns(build.tables["pub_wage_table"]),
            source_keys=[parent.key],
        )
    ]
    dump(cache / "review/release_spec.json", spec)
    listing = {parent.key: dict(format="sidecar", receipt=receipt_path, body=body_path)}
    return spec, listing, snapshot, parent, sibling


def test_minwage_release_preserves_logical_source_and_sibling_credit(tmp_path):
    from public_assembly_fixture import approve, dump

    from eii_custodian.release import producer, spec_draft

    spec, listing, snapshot, parent, sibling = citation_release_inputs(tmp_path)
    document = spec_draft.draft(tmp_path, listing)
    assert document["sources"] == spec["sources"]
    assert document["tables"][0]["source_keys"] == [parent.key]
    document["scalars"] = spec["scalars"]
    assert document.pop("unresolved_columns") == []
    assert document.pop("omitted_empty_tables") == []
    dump(tmp_path / producer.SPEC, document)
    approve(tmp_path)
    released = producer.produce(tmp_path)
    tables = {item["name"]: item["rows"] for item in released["tables"]}
    assert all(row["source_id"] == parent.key for row in tables["pub_wage_table"])
    assert all(row["source_id"] == parent.key for row in tables["fact_lineage"])
    source = tables["source_registry"][0]
    assert source["source_id"] == parent.key
    assert (
        source["publisher"]
        == snapshot.sidecar["publisher"]
        == "INVENTED-sibling-publisher"
    )
    assert source["url"] == sibling.url == parent.url
    assert source["retrieved_on"] == "2026-01-02"
    assert source["sha256"] == snapshot.sha256
    assert source["licence"] == snapshot.sidecar["licence_id"] == "unconfirmed"
    assert (
        source["licence_basis"] == snapshot.sidecar["licence_basis"] == "owner_decision"
    )
    phase = json.loads((tmp_path / "assembly/series_stage.json").read_bytes())
    assert phase["source_chain"][parent.key]["sha256"] == "CITATION_ONLY"
    assert phase["row_sources"]["pub_wage_table"] == [parent.key] * len(
        tables["pub_wage_table"]
    )
