"""Named layer parsers bind their real outputs to application tables."""

import json
from dataclasses import asdict
from pathlib import Path

import pytest
from custodian.tests.singles_entries import dcool_entry
from custodian.tests.test_dcool import _names, _row
from custodian.tests.test_gis_layers import _grid, _point, _square
from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import entry, receipt

from eii_custodian.publicdata.assembly_reports import draw_tables
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame.build import FrameResult
from eii_custodian.publicdata.gis import layers as gis
from eii_custodian.publicdata.property.price_as_of import as_of_from_receipt
from eii_custodian.publicdata.review.cache_fixture import write_cached
from eii_custodian.publicdata.singles.dcool import parse_dcool


def test_landmarks_extend_the_catalogued_gazetteer_with_bound_sources(
    tmp_path: Path,
) -> None:
    row = entry(source="gis_landmarks", release_tables=("gazetteer",))
    base = entry(source="bnd_hdx", release_tables=("gazetteer",))
    body = {
        "layers": [
            {
                "features": [
                    {
                        "attributes": {"ENAME": "SYN MARK", "ANAME": "SYN MARK AR"},
                        "geometry": _point(10.25, 20.5),
                    }
                ]
            }
        ]
    }
    identity = write_cached(tmp_path, row, json.dumps(body).encode()).stem
    state = context(tmp_path, (row,))
    state.selected = {row.key: identity}
    state.receipts = {base.key: receipt(base)}
    state.frame_result = FrameResult({"grid_cell": _grid(10.25, 20.5)}, [], {})
    state.table(
        "gazetteer", [{"place_key": "SYN-base", "lon": 10.25, "lat": 20.5}], (base.key,)
    )
    state.record("frame", {"tables": state.tables})
    state.gis_property_singles()
    assert set(state.tables) == {"gazetteer"}
    assert len(state.tables["gazetteer"]) == 2
    assert state.tables["gazetteer"][1]["name_en"] == "SYN MARK"
    assert state.table_sources["gazetteer"] == {row.key, base.key}
    assert state.source_tables[row.key] == ["gazetteer"]
    assert draw_tables(state) == {}
    assert state.draw_exclusions == [
        {
            "table": "gazetteer",
            "sources": [base.key, row.key],
            "reason": "assembly_draw_lineage_ambiguous",
        }
    ]


def test_changed_frame_gazetteer_cannot_be_hidden_by_later_phase(
    tmp_path: Path,
) -> None:
    import pytest

    from eii_custodian.publicdata.assembly import AssemblyError

    row = entry(source="bnd_hdx", release_tables=("gazetteer",))
    state = context(tmp_path, (row,))
    state.receipts = {row.key: receipt(row)}
    state.table("gazetteer", [{"place_key": "SYN-base"}], (row.key,))
    state.record("frame", {"tables": state.tables})
    state.tables["gazetteer"] = [{"place_key": "SYN-replacement"}]
    state.record("gis_property_singles", {"tables": state.tables})
    with pytest.raises(AssemblyError, match="assembly_table_duplicate"):
        draw_tables(state)


def test_district_cooling_branch_binds_its_table_rows_and_entry_key(
    tmp_path: Path,
) -> None:
    row = dcool_entry()
    body = [_row()]
    identity = write_cached(tmp_path, row, json.dumps(body).encode()).stem
    state = context(tmp_path, (row,))
    state.selected = {row.key: identity}
    names = _names()
    state.frame_result = FrameResult(
        {"grid_cell": [], "municipality": names}, [], {}, {}
    )
    decoy = entry(source="invented_decoy")
    state.receipts[decoy.key] = receipt(decoy)
    state.gis_property_singles()
    assert "pub_district_cooling" in state.tables, "cooling table absent"
    assert state.tables["pub_district_cooling"] == [
        asdict(value) for value in parse_dcool(body, names)
    ], "cooling rows differ"
    assert state.table_sources["pub_district_cooling"] == {row.key}, (
        "cooling lineage differs"
    )
    record = json.loads((tmp_path / "assembly/gis_property_singles.json").read_text())
    assert record["source_tables"][row.key] == ["pub_district_cooling"]


_GIS_TABLES = (
    ("gis_address", "pub_address_point"),
    ("gis_parcels", "pub_parcel"),
    ("gis_zoning", "pub_zoning"),
    ("gis_rail", "pub_rail_plan"),
    ("gis_phcc", "pub_health_centre"),
    ("gis_poi_comm", "pub_poi_comm"),
    ("gis_land_price", "pub_land_price"),
)


_HEALTH_PATHS = {
    "gis_phcc": "/server/rest/services/Vector/PHCC_LOCATION_2026/MapServer",
    "gis_phcc_areas": "/server/rest/services/Vector/PHCC_CATCHMENT_2026_Q/MapServer",
}


def _lineage_rows(row):
    """The rows of one branch: the health centres come with their service areas."""
    if row.source_id != "gis_phcc":
        return (row,)
    areas = [r for r in load_registry() if r.source_id == "gis_phcc_areas"]
    assert len(areas) == 1, "the registry has no row of its own for the service areas"
    return (row, areas[0])


def _lineage_layers(source):
    from custodian.tests.test_gis_layers import _load, _square

    if source == "gis_address":
        return [{"features": [_load("qars_features.json")[0]]}]
    if source == "gis_parcels":
        return [{"features": [_load("parcel_ring.json")]}]
    attributes = {
        "gis_zoning": {"ZONING": "SYN-C", "CODE": 2, "RULEID": 5},
        "gis_rail": {"STATION_NAME_ENGLISH": "SYN STATION"},
        "gis_phcc": {"HC_NAME": "SYN CENTRE"},
        "gis_poi_comm": {
            "ENAME": "SYN SHOP",
            "ZONE_NO": 7,
            "STREET_NO": 12,
            "BUILDING_NO": 3,
        },
        "gis_land_price": {
            "DIST_NO": 14,
            "District_No": 14,
            "ENAME": "SYN DISTRICT",
            "ResidentialPrices": "1",
            "ResidentialCityCenter": "1",
            "ResidentialPriceFlats": "1",
            "ResidentialPriceVillas": "1",
            "CommercialPrices": "1",
        },
    }[source]
    layer = {
        "layer_name": {
            "gis_zoning": "Zoning",
            "gis_rail": "QRAIL.Metro_Stations",
            "gis_phcc": "PHCC.PHCC_LOCATION_2026",
        }.get(source, ""),
        "features": [
            {
                "attributes": attributes,
                "geometry": _square()
                if source in {"gis_zoning", "gis_land_price"}
                else _point(10.25, 20.5),
            }
        ],
    }
    if source == "gis_rail":
        layer["layer_id"] = 2
    if source == "gis_phcc":
        layer["geometry"] = "point"
        layer["service_path"] = _HEALTH_PATHS["gis_phcc"]
        return [
            layer,
            {
                "layer_name": "PHCC.PHCC_CATCHMENT_2026_Q",
                "service_path": _HEALTH_PATHS["gis_phcc_areas"],
                "geometry": "polygon",
                "features": [
                    {"attributes": {"ENAME": "SYN AREA"}, "geometry": _square()}
                ],
            },
        ]
    return [layer]


@pytest.mark.parametrize(
    ("source", "table"), _GIS_TABLES, ids=[s for s, _ in _GIS_TABLES]
)
def test_gis_parser_branch_binds_its_table_rows_and_entry_key(tmp_path, source, table):
    row = next(row for row in load_registry() if row.source_id == source)
    layers = _lineage_layers(source)
    digest = write_cached(tmp_path, row, json.dumps({"layers": layers}).encode()).stem
    keys = {bound.key for bound in _lineage_rows(row)}
    build = context(tmp_path, _lineage_rows(row))
    build.selected = {row.key: digest}
    decoy = entry(source="invented_decoy")
    build.receipts = {row.key: receipt(row), decoy.key: receipt(decoy)}
    grid = _grid(10.25, 20.5)
    build.frame_result = FrameResult(
        {
            "grid_cell": grid,
            "district": [
                {
                    "district_key": "syn_one",
                    "geometry": gis.geometry_shape(_square(), "polygon"),
                }
            ],
        },
        [],
        {},
        map_districts={14: ("SYN DISTRICT", "syn_one")},
    )
    features = [feature for layer in layers for feature in layer["features"]]
    build.gis_property_singles()
    expected = {
        "gis_address": lambda: gis.address_rows(features, grid),
        "gis_parcels": lambda: gis.parcel_rows(features),
        "gis_zoning": lambda: gis.zoning_rows(layers),
        "gis_rail": lambda: gis.rail_rows(layers),
        "gis_phcc": lambda: list(gis.health_rows(layers, _HEALTH_PATHS).rows),
        "gis_poi_comm": lambda: gis.poi_rows(features, grid),
        "gis_land_price": lambda: gis.land_price_rows(
            features, row.url, as_of=as_of_from_receipt(build.receipts[row.key])
        ),
    }[source]()
    if source == "gis_land_price":
        for price in expected:
            price["district_key"] = "syn_one"
            price["geometry"] = gis.geometry_wkb(_square(), "polygon")
            price["outline_meets_district"] = True
    assert table in build.tables
    assert build.tables[table]
    assert build.tables[table] == expected
    assert build.table_sources[table] == keys
    assert [build.source_tables[key] for key in sorted(keys)] == [[table]] * len(keys)
    assert decoy.key not in build.table_sources[table]
    assert table not in build.source_tables.get(decoy.key, [])
    stored = json.loads((tmp_path / "assembly/gis_property_singles.json").read_text())
    for key, verified in build.receipts.items():
        assert stored["source_chain"][key]["terms_words"] == verified["terms_words"]
        assert stored["source_chain"][key]["terms_read_on"] == verified["terms_read_on"]
