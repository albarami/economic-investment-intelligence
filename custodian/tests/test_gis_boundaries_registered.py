"""ZonesA registration from the reviewed metadata; invented responses only."""

import json
from pathlib import Path

import pytest
from custodian.tests.test_gis_paged import _clock, _LayerTransport, _sleep, _stored
from custodian.tests.test_source_completeness import receipt

from eii_custodian.publicdata.confirm_s2_t13 import load_confirmation
from eii_custodian.publicdata.confirm_s2_t19 import bind
from eii_custodian.publicdata.fetch.build import fetch_entry
from eii_custodian.publicdata.fetch.kinds import prepare
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.gis.fields import NEVER_TAKEN, declaration_for

COLUMNS = (
    ("ZONE_KEY", "integer"),
    ("ZONE_NO", "integer"),
    ("SOURCE", "number"),
    ("RELIABLE", "number"),
    ("STARTDATE", "integer"),
    ("ENDDATE", "integer"),
    ("ENAME", "string"),
    ("ANAME", "string"),
    ("KEY_NO", "number"),
    ("SHAPE", "object"),
    ("MUNICIPAL_CODE", "string"),
    ("ZONENO_A", "string"),
    ("SHAPE.AREA", "number"),
    ("SHAPE.LEN", "number"),
    ("ZONENO_AR", "integer"),
)
NAMES = tuple(name for name, _ in COLUMNS)
ESRI_TYPES = (
    "esriFieldTypeInteger",
    "esriFieldTypeSmallInteger",
    "esriFieldTypeDouble",
    "esriFieldTypeDouble",
    "esriFieldTypeDate",
    "esriFieldTypeDate",
    "esriFieldTypeString",
    "esriFieldTypeString",
    "esriFieldTypeDouble",
    "esriFieldTypeGeometry",
    "esriFieldTypeString",
    "esriFieldTypeString",
    "esriFieldTypeDouble",
    "esriFieldTypeDouble",
    "esriFieldTypeSmallInteger",
)


def _entry():
    return next(entry for entry in load_registry() if entry.key == "gis_boundaries")


def test_g1_committed_registry():
    entry = _entry()
    assert entry.kind == "paged_layer"
    assert entry.layer == 0
    assert entry.skip_reason == ""
    assert entry.caveat_keys == ()
    assert entry.columns == COLUMNS
    assert entry.title_en == "ZonesA"
    assert entry.nightly_live_fetch is True
    assert entry.release_tables == ()


def test_g2_committed_declaration():
    source = declaration_for("gis_boundaries")
    assert source is not None
    assert len(source.layers) == 1
    layer = source.layers[0]
    assert layer.geometry == "polygon"
    assert layer.layer_id == 0
    assert layer.page_limit == 1000
    assert layer.layer_name == "Zones"
    assert layer.service_path == "/server/rest/services/Vector/ZonesA/MapServer"
    assert tuple(field.name for field in layer.fields) == NAMES
    assert tuple(field.esri_type for field in layer.fields) == ESRI_TYPES
    assert set(NAMES).isdisjoint(NEVER_TAKEN | {"OBJECTID"})


def test_g3_registry_matches_declaration():
    assert tuple(name for name, _ in _entry().columns) == NAMES
    source = declaration_for("gis_boundaries")
    assert source is not None
    assert tuple(field.name for field in source.layers[0].fields) == NAMES


def _feature(columns=COLUMNS):
    attributes = {
        name: "SYN-ZONE" if kind == "string" else 1
        for name, kind in columns
        if name != "SHAPE"
    }
    return {
        "attributes": attributes,
        "geometry": {
            "rings": [[[10, 20], [11, 20], [11, 21], [10, 20]]],
            "spatialReference": {"wkid": 4326},
        },
    }


def test_g4_paged_fetch(tmp_path):
    transport = _LayerTransport([_feature()], max_count=1000)
    prepared = prepare(_entry(), transport, _sleep)
    assert prepared.failure is None
    assert fetch_entry(_entry(), transport, tmp_path, _clock, _sleep) is None
    stored = _stored(tmp_path)
    assert stored["layers"][0]["features"] == [_feature()]
    assert stored["layers"][0]["count"] == 1


@pytest.mark.parametrize(
    "code,message", [(499, "Token Required"), (400, "Please sign in")]
)
def test_g4_access_demand_loads_nothing(tmp_path, code, message):
    transport = _LayerTransport(
        [_feature()],
        max_count=1000,
        token_at="meta",
        token_code=code,
        token_message=message,
    )
    failure = fetch_entry(_entry(), transport, tmp_path, _clock, _sleep)
    assert failure is not None
    assert failure.check == "unavailable"
    assert list(tmp_path.iterdir()) == []
    assert not any("outFields" in url for url in transport.urls)


def test_g5_receipt_binding():
    review = Path("custodian/publicdata/review")
    registrations = json.loads((review / "s2_t19_confirmation.yaml").read_text())[
        "sources"
    ]
    confirmation = load_confirmation(review / "s2_t13_confirmation.yaml")
    entries = load_registry()
    missing = next(
        row
        for row in bind(registrations, entries, {}, confirmation)
        if row.key == "gis_boundaries"
    )
    assert missing.disposition == "refused"
    assert missing.reason == "receipt_missing"
    invented = receipt(_entry())
    bound = next(
        row
        for row in bind(
            registrations, entries, {"gis_boundaries": invented}, confirmation
        )
        if row.key == "gis_boundaries"
    )
    assert bound.disposition == "receipt_bound"
    assert bound.sha256 == invented["sha256"]
    assert bound.retrieved_utc == invented["retrieved_utc"]
