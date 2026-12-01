"""Offline production coverage selection with invented receipt evidence."""

from dataclasses import replace

from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import entry, receipt

from eii_custodian.publicdata.assembly_reports import gather_audit
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame import layers


def zone_row():
    return next(row for row in load_registry() if row.key == "census_zone_sector")


def coverage(tmp_path, *, absent=False, partial=False):
    zone = zone_row()
    if partial:
        zone = replace(zone, columns=zone.columns[:1])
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


def test_z3_partial_declaration(tmp_path):
    assert coverage(tmp_path, partial=True) == {
        "geography": "MUNICIPALITY",
        "row": "pop_muni",
        "reason": "zone_row_without_share_columns",
    }


def test_z4_registry_contract():
    names = layers.COUNTS["census_zone_sector"]
    assert {names[0], names[4]} <= dict(zone_row().columns).keys()


def test_z5_frame_contract():
    names = layers.COUNTS["census_zone_sector"]
    assert layers.ZONE_SHARE_COLUMNS == frozenset({names[0], names[4]})
    assert layers.ZONE_SHARE_COLUMNS
