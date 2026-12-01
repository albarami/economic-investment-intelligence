"""Offline production coverage selection with invented receipt evidence."""

from custodian.tests.test_gate_records import test_coverage_geography as default_cases
from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import entry, receipt

from eii_custodian.publicdata.assembly_reports import gather_audit
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame import layers
from eii_custodian.publicdata.gate_report import coverage_geography


def zone_row():
    return next(row for row in load_registry() if row.key == "census_zone_sector")


def coverage(tmp_path, *, absent=False):
    zone = zone_row()
    municipality = entry("pop_muni")
    others = tuple(
        row for row in load_registry() if row.key not in {zone.key, municipality.key}
    )
    state = context(tmp_path, (*others, zone, municipality))
    state.receipts = {row.key: receipt(row) for row in (zone, municipality)}
    if absent:
        del state.receipts[zone.key]
    return gather_audit(state)["coverage"]


def test_z1_production_zone(tmp_path):
    assert coverage(tmp_path) == {
        "geography": "ZONE",
        "row": zone_row().key,
        "reason": "",
    }


def test_z2_absent_receipt(tmp_path):
    assert coverage(tmp_path, absent=True) == {
        "geography": "MUNICIPALITY",
        "row": "pop_muni",
        "reason": "zone_row_absent",
    }


def test_z3_partial_contract(tmp_path, monkeypatch):
    monkeypatch.setitem(
        layers.SCHEMAS,
        "census_zone_sector",
        {
            key: value
            for key, value in layers.SCHEMAS["census_zone_sector"].items()
            if key != "Private"
        },
    )
    assert coverage(tmp_path) == {
        "geography": "MUNICIPALITY",
        "row": "pop_muni",
        "reason": "zone_row_without_share_columns",
    }


def test_z4_registry_contract():
    assert layers.ZONE_SHARE_COLUMNS <= layers.SCHEMAS["census_zone_sector"].keys()
    assert zone_row().columns == ()


def test_z5_frame_contract():
    assert layers.ZONE_SHARE_COLUMNS == frozenset(
        {"Total_Economic_active___15", "Private"}
    )


def test_z6_default_contract():
    default_cases()
    zone = entry("census_zone_sector", columns=())
    municipality = entry("pop_muni")
    receipts = {row.key: receipt(row) for row in (zone, municipality)}
    assert coverage_geography([zone, municipality], receipts, {"private", "total"}) == {
        "geography": "MUNICIPALITY",
        "row": "pop_muni",
        "reason": "zone_row_without_share_columns",
    }
