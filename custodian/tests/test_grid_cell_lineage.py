"""Frame declarations, written evidence and release bindings on invented inputs."""

import json
from dataclasses import replace

import pytest
from custodian.tests.building_fixture import world
from custodian.tests.test_production_adapters import context
from custodian.tests.test_release_producer import two_source_inputs
from custodian.tests.test_release_spec_draft import promote, setup, stored_geometry
from custodian.tests.test_source_completeness import entry, receipt
from public_assembly_fixture import dump

from eii_custodian.publicdata import assembly_adapters, completeness
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.publicdata.frame.build import FrameResult
from eii_custodian.publicdata.review.cache_fixture import write_cached
from eii_custodian.release import producer, spec_draft

# frame.live.build_live_frame includes the raster builder's two lineage products.
# producer._phase drops those two and _candidate generates them for the release.
FRAME_SOURCES = {
    "grid_cell": ["bnd_hdx"],
    "zone": ["bnd_hdx"],
    "district": ["bnd_hdx"],
    "municipality": ["bnd_hdx", "bnd_muni_2025"],
    "gazetteer": [
        "bldg_ovt",
        "bldg_ovt/part-00288",
        "bldg_ovt/part-00384",
        "bldg_ovt/part-00385",
        "bnd_hdx",
        "gis_landmarks",
    ],
    "pub_census_zone": [
        "census_zone_hh",
        "census_zone_lab",
        "census_zone_occ",
        "census_zone_sector",
    ],
    "pub_census_district": ["census_district_pop"],
    "pub_population_municipality": ["pop_muni"],
    "pub_census_national": ["census_2020_workbook", "est_census"],
    "pub_pop_agesex_grid": [
        "worldpop_qat_agesex",
        "worldpop_qat_agesex/2025/f/00",
        "worldpop_qat_agesex/2025/f/01",
        "worldpop_qat_agesex/2025/f/05",
        "worldpop_qat_agesex/2025/f/10",
        "worldpop_qat_agesex/2025/f/15",
        "worldpop_qat_agesex/2025/f/20",
        "worldpop_qat_agesex/2025/f/25",
        "worldpop_qat_agesex/2025/f/30",
        "worldpop_qat_agesex/2025/f/35",
        "worldpop_qat_agesex/2025/f/40",
        "worldpop_qat_agesex/2025/f/45",
        "worldpop_qat_agesex/2025/f/50",
        "worldpop_qat_agesex/2025/f/55",
        "worldpop_qat_agesex/2025/f/60",
        "worldpop_qat_agesex/2025/f/65",
        "worldpop_qat_agesex/2025/f/70",
        "worldpop_qat_agesex/2025/f/75",
        "worldpop_qat_agesex/2025/f/80",
        "worldpop_qat_agesex/2025/f/85",
        "worldpop_qat_agesex/2025/f/90",
        "worldpop_qat_agesex/2025/m/00",
        "worldpop_qat_agesex/2025/m/01",
        "worldpop_qat_agesex/2025/m/05",
        "worldpop_qat_agesex/2025/m/10",
        "worldpop_qat_agesex/2025/m/15",
        "worldpop_qat_agesex/2025/m/20",
        "worldpop_qat_agesex/2025/m/25",
        "worldpop_qat_agesex/2025/m/30",
        "worldpop_qat_agesex/2025/m/35",
        "worldpop_qat_agesex/2025/m/40",
        "worldpop_qat_agesex/2025/m/45",
        "worldpop_qat_agesex/2025/m/50",
        "worldpop_qat_agesex/2025/m/55",
        "worldpop_qat_agesex/2025/m/60",
        "worldpop_qat_agesex/2025/m/65",
        "worldpop_qat_agesex/2025/m/70",
        "worldpop_qat_agesex/2025/m/75",
        "worldpop_qat_agesex/2025/m/80",
        "worldpop_qat_agesex/2025/m/85",
        "worldpop_qat_agesex/2025/m/90",
    ],
    "pub_night_lights": [
        "ntl_blackmarble",
        "ntl_blackmarble/2024-01",
        "ntl_blackmarble/2024-02",
        "ntl_blackmarble/2024-03",
        "ntl_blackmarble/2024-04",
        "ntl_blackmarble/2024-05",
        "ntl_blackmarble/2024-06",
        "ntl_blackmarble/2024-07",
        "ntl_blackmarble/2024-08",
        "ntl_blackmarble/2024-09",
        "ntl_blackmarble/2024-10",
        "ntl_blackmarble/2024-11",
        "ntl_blackmarble/2024-12",
        "ntl_blackmarble/2025-01",
        "ntl_blackmarble/2025-02",
        "ntl_blackmarble/2025-03",
        "ntl_blackmarble/2025-04",
        "ntl_blackmarble/2025-05",
        "ntl_blackmarble/2025-06",
        "ntl_blackmarble/2025-07",
        "ntl_blackmarble/2025-08",
        "ntl_blackmarble/2025-09",
        "ntl_blackmarble/2025-10",
        "ntl_blackmarble/2025-11",
        "ntl_blackmarble/2025-12",
    ],
    "fact_lineage": [],
    "source_registry": [],
}


@pytest.fixture(scope="module")
def registry():
    return load_registry()


@pytest.fixture
def hdx(registry):
    return next(row for row in registry if row.key == "bnd_hdx")


def _keys(registry, name):
    return sorted(row.key for row in registry if name in row.release_tables)


def test_g1_exact_frame_declarations(registry):
    assert {name: _keys(registry, name) for name in FRAME_SOURCES} == FRAME_SOURCES


def _frame(tmp_path, monkeypatch, hdx):
    prepared = world(tmp_path)
    cache = prepared.cache
    # Keep the tracked declaration and give the source invented metadata and bytes.
    boundary = entry(hdx.key, release_tables=hdx.release_tables)
    prepared.entries = tuple(
        boundary if row.key == hdx.key else row for row in prepared.entries
    )
    body = write_cached(cache, boundary, b"SYN grid boundary")
    prepared.selected[hdx.key] = body.stem
    build = context(cache, prepared.entries)
    build.reviewed_selections()

    def invented_frame(*args, **kwargs):
        prepared.produce()
        places = cache / "places_s2_t06"
        places.mkdir()
        for name in ("pub_place.jsonl", "pub_place_verification.jsonl"):
            (places / name).write_text("")
        for name in ("place_points", "build_report", "flagship_check"):
            (places / f"{name}.json").write_text("[]")
        return FrameResult(
            {
                "municipality": [
                    dict(municipality_code="SYN-M", name_en="SYN", name_ar="SYN")
                ],
                "zone": [dict(zone_code="SYN-Z")],
                "district": [dict(district_key="SYN-D")],
                "grid_cell": [
                    dict(cell=cell, geometry=stored_geometry(3)) for cell in (1, 2)
                ],
            },
            [],
            {hdx.key: build.receipts[hdx.key], "bnd_zone_2020": {"sha256": "b" * 64}},
        )

    monkeypatch.setattr(assembly_adapters, "build_public_frame", invented_frame)
    build.frame()
    record = json.loads((cache / "assembly/frame.json").read_bytes())
    _, listing = setup(cache)
    held = read_snapshot(cache / hdx.key, body.stem)
    listing[hdx.key] = dict(
        format="sidecar",
        receipt=held.receipt_path.relative_to(cache).as_posix(),
        body=body.relative_to(cache).as_posix(),
    )
    return cache, record, listing


def test_g2_adapter_writes_grid_binding(tmp_path, monkeypatch, hdx):
    _, record, _ = _frame(tmp_path, monkeypatch, hdx)
    assert record["table_sources"].get("grid_cell") == [hdx.key]


def test_g3_draft_binds_frame_grid(tmp_path, monkeypatch, hdx):
    cache, _, listing = _frame(tmp_path, monkeypatch, hdx)
    draft = spec_draft.draft(cache, listing)
    grid = next(item for item in draft["tables"] if item["name"] == "grid_cell")
    assert grid["phase"] == "frame"
    assert grid["source_keys"] == [hdx.key]


def test_g4_draft_refuses_missing_declaration(tmp_path, monkeypatch, hdx):
    old = tuple(name for name in hdx.release_tables if name != "grid_cell")
    cache, record, listing = _frame(
        tmp_path, monkeypatch, replace(hdx, release_tables=old)
    )
    assert "grid_cell" not in record["table_sources"]
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        spec_draft.draft(cache, listing)
    assert not (cache / spec_draft.DRAFT).exists()


def test_g4_producer_refuses_omitted_grid(tmp_path, monkeypatch, hdx):
    cache, _, listing = _frame(tmp_path, monkeypatch, hdx)
    draft = spec_draft.draft(cache, listing)
    tables = draft["tables"]
    tables.remove(next(item for item in tables if item["name"] == "grid_cell"))
    dump(cache / spec_draft.DRAFT, draft)
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        promote(cache)
    assert not (cache / "assembly/release_candidate.json").exists()


def test_g5_grid_rows_have_one_source(tmp_path, monkeypatch, registry, hdx):
    cache, record, listing = _frame(tmp_path, monkeypatch, hdx)
    keys = _keys(registry, "grid_cell")
    other = entry("invented_second", release_tables=("grid_cell",))
    ambiguous = _keys((*registry, other), "grid_cell")
    receipts = {**record["source_chain"], other.key: receipt(other)}
    for row in record["tables"]["grid_cell"]:
        tag = row.get("source_key") or row.get("source_id")
        assert producer._source_key(tag, keys, receipts) == hdx.key
        with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
            producer._source_key(tag, ambiguous, receipts)
    # Frame rows have no source_id column. Check their actual release lineage too.
    spec_draft.draft(cache, listing)
    tables = {table["name"]: table["rows"] for table in promote(cache)["tables"]}
    assert tables["grid_cell"] == record["tables"]["grid_cell"]
    assert [
        link["source_id"]
        for link in tables["fact_lineage"]
        if link["table_name"] == "grid_cell"
    ] == [hdx.key]


def test_g6_receipt_binds_grid_declaration(hdx):
    old = replace(hdx, release_tables=("zone", "municipality", "gazetteer", "district"))
    assert completeness.receipt_disagreement(hdx, receipt(old)) == "release_tables"
    assert completeness.receipt_disagreement(hdx, receipt(hdx)) == ""


def test_projection_refuses_untagged_row_with_two_sources(tmp_path):
    sources = two_source_inputs(tmp_path)["sources"]
    first, second = sorted(sources)
    projections = {
        name: dict(
            phase="frame",
            columns=spec_draft._columns([{"place_key": "SYN-P"}]),
            rows=[{"place_key": "SYN-P"}],
            source_keys=[first],
            row_sources={},
        )
        for name in (*spec_draft.PRIMARY_TABLES, "pub_place_fsq")
    }
    gazetteer = projections["gazetteer"]
    gazetteer["source_keys"] = [first, second]
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        spec_draft._projection_tables(tmp_path, projections, sources)
    gazetteer["row_sources"] = {"gazetteer": [second]}
    projected = spec_draft._projection_tables(tmp_path, projections, sources)
    table = next(item for item in projected if item.name == "gazetteer")
    assert table.rows[0]["source_id"] == second
