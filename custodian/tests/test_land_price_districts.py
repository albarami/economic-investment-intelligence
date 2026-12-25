"""Invented GIS land prices must resolve to the frame's licensed districts."""

import json
from dataclasses import replace
from itertools import permutations

import pytest
from custodian.tests.test_assembly_layers import _lineage_layers
from custodian.tests.test_frame_seventh import seventh_build
from custodian.tests.test_production_adapters import context

from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame import joins
from eii_custodian.publicdata.frame.build import FrameResult
from eii_custodian.publicdata.gis.layers import LayerError, land_price_rows
from eii_custodian.publicdata.review.cache_fixture import write_cached

_DISTRICTS = {
    71: ("SYN Amber", "syn_amber"),
    72: ("  Syn\t Blue  ", "syn_blue"),
    73: ("SYN Unlicensed", None),
    74: (None, "syn_unnamed"),
}


@pytest.fixture(scope="module")
def land():
    row = next(e for e in load_registry() if e.source_id == "gis_land_price")
    return replace(row, key="invented_land")


def _feature(number, name):
    feature = _lineage_layers("gis_land_price")[0]["features"][0]
    attrs = feature["attributes"]
    attrs.update(DIST_NO=number, District_No=number, ANAME="SYN Amber")
    if name is None:
        attrs.pop("ENAME", None)
    else:
        attrs["ENAME"] = name
    return feature


def _assemble(tmp_path, land, *features, districts_map=None):
    body = json.dumps({"layers": [{"features": features}]}).encode()
    snapshot = write_cached(tmp_path, land, body, retrieved_utc="2026-11-17T12:00:00Z")
    build = context(tmp_path, (land,))
    build.selected = {land.key: snapshot.stem}
    mapping = _DISTRICTS if districts_map is None else districts_map
    districts = [{"district_key": key} for _, key in mapping.values() if key]
    frame = FrameResult({"grid_cell": [], "district": districts}, [], {})
    getattr(frame, "map_districts", {}).update(mapping)
    build.frame_result = frame
    build.gis_property_singles()
    record = json.loads((tmp_path / "assembly/gis_property_singles.json").read_text())
    return build.tables["pub_land_price"], record, frame


def _missing_coverage(absent, residential=0):
    return [
        {"reason": "price_not_published", "use_category": use, "count": count}
        for use, count in (
            ("ResidentialPrices", residential),
            ("ResidentialCityCenter", 0),
            ("ResidentialPriceFlats", 0),
            ("ResidentialPriceVillas", 0),
            ("CommercialPrices", 0),
        )
    ] + [{"reason": "district_not_in_source", "count": absent}]


def test_land_price_ranges_and_missing_coverage(tmp_path, land):
    amber = _feature(71, "SYN Amber")
    amber["attributes"].update(CommercialPrices="300-400", ResidentialPriceVillas=None)
    blue = _feature(72, "Syn Blue")
    blue["attributes"].update(ResidentialPrices=None, CommercialPrices=None)
    rows, record, _ = _assemble(
        tmp_path,
        land,
        amber,
        blue,
        _feature(73, "SYN Unlicensed"),
        _feature(79, "SYN Unknown"),
        _feature(74, "SYN Wrong"),
        districts_map={**_DISTRICTS, 75: ("SYN Absent", "syn_absent")},
    )
    assert len(rows) == 7
    assert rows == [
        {
            "district_key": district,
            "period": "2026",
            "use_category": use,
            "guide_price": price,
            "guide_price_low": low,
            "guide_price_high": high,
            "price_basis": "per_ft2",
            "as_of": "2026-11-17",
        }
        for district, use, price, low, high in (
            ("syn_amber", "ResidentialPrices", 1, None, None),
            ("syn_amber", "ResidentialCityCenter", 1, None, None),
            ("syn_amber", "ResidentialPriceFlats", 1, None, None),
            ("syn_amber", "CommercialPrices", None, 300, 400),
            ("syn_blue", "ResidentialCityCenter", 1, None, None),
            ("syn_blue", "ResidentialPriceFlats", 1, None, None),
            ("syn_blue", "ResidentialPriceVillas", 1, None, None),
        )
    ]
    assert record["bulletin_coverage"] == {
        land.key: [
            {"reason": "district_name_unconfirmed", "count": 1},
            {"reason": "district_number_unmatched", "count": 1},
            {"reason": "district_without_licensed_key", "count": 1},
            *[
                {"reason": "price_not_published", "use_category": use, "count": count}
                for use, count in (
                    ("ResidentialPrices", 1),
                    ("ResidentialCityCenter", 0),
                    ("ResidentialPriceFlats", 0),
                    ("ResidentialPriceVillas", 1),
                    ("CommercialPrices", 1),
                )
            ],
            {"reason": "district_not_in_source", "count": 1},
        ]
    }
    prices = [row for row in rows if row["guide_price"] is None]
    assert len(prices) == 1
    assert prices[0]["district_key"] == "syn_amber"
    assert prices[0]["guide_price_low"] == 300
    assert prices[0]["guide_price_high"] == 400


def test_licensed_keys_preserve_price_rows(tmp_path, land):
    blue = _feature(72, "Syn Blue")
    blue["attributes"].update(CommercialPrices="1,420.50", ResidentialPrices=None)
    amber = _feature(71, "SYN Amber")
    amber["attributes"].update(ResidentialPriceFlats="320", CommercialPrices="420")
    rows, record, frame = _assemble(tmp_path, land, blue, amber)
    expected = [
        {**row, "district_key": key}
        for feature, key in ((blue, "syn_blue"), (amber, "syn_amber"))
        for row in land_price_rows([feature], land.url, as_of="2026-11-17")
    ]
    assert rows == expected
    assert {r["district_key"] for r in rows} <= {
        r["district_key"] for r in frame.tables["district"]
    }
    assert record["bulletin_coverage"] == {
        land.key: _missing_coverage(1, residential=1)
    }


@pytest.mark.parametrize(
    ("number", "name"),
    [(71, "SYN Ambers"), (71, None), (71, 1), (74, "SYN Amber"), (74, " \t ")],
    ids=["near", "absent", "nontext", "map-absent", "both-blank"],
)
def test_english_name_confirms_number(tmp_path, land, number, name):
    good = _feature(72, "  sYN    bLUE\t")
    rows, record, _ = _assemble(tmp_path, land, good, _feature(number, name))
    assert [row["district_key"] for row in rows] == ["syn_blue"] * 5
    assert record["bulletin_coverage"] == {
        land.key: [
            {"reason": "district_name_unconfirmed", "count": 1},
            *_missing_coverage(1),
        ]
    }


@pytest.mark.parametrize(
    ("number", "name", "reason"),
    [
        (79, "SYN Amber", "district_number_unmatched"),
        (73, "SYN Unlicensed", "district_without_licensed_key"),
    ],
    ids=["unknown", "unlicensed"],
)
def test_number_and_licensed_key_required(tmp_path, land, number, name, reason):
    rows, record, _ = _assemble(tmp_path, land, _feature(number, name))
    assert rows == []
    assert record["bulletin_coverage"] == {
        land.key: [{"reason": reason, "count": 1}, *_missing_coverage(3)]
    }


def test_coverage_counts_districts_without_identifying_them(tmp_path, land):
    rows, record, _ = _assemble(
        tmp_path,
        land,
        _feature(73, "SYN Unlicensed"),
        _feature(79, "SYN Unknown"),
        _feature(71, "SYN Wrong"),
        _feature(72, None),
    )
    assert record["bulletin_coverage"] == {
        land.key: [
            {"reason": "district_name_unconfirmed", "count": 2},
            {"reason": "district_number_unmatched", "count": 1},
            {"reason": "district_without_licensed_key", "count": 1},
            *_missing_coverage(1),
        ]
    }
    assert rows == record["tables"]["pub_land_price"] == []
    assert "SYN" not in json.dumps(record)


def test_map_excludes_repeated_numbers_in_any_order():
    make_map = getattr(joins, "map_districts", None)
    assert callable(make_map)
    rows = [
        {"KEY_NO": 3, "DIST_NO": 71, "ENAME": "SYN Amber"},
        {"KEY_NO": 4, "DIST_NO": 71, "ENAME": "SYN Other"},
        {"KEY_NO": 4, "DIST_NO": 72, "ENAME": "SYN Blue"},
        {"KEY_NO": 5, "DIST_NO": 73, "ENAME": "SYN Unlicensed"},
    ]
    keys = {(3, 71): "syn_amber", (4, 71): "syn_other", (4, 72): "syn_blue"}
    for order in permutations(rows):
        assert make_map(list(order), keys) == {
            72: ("SYN Blue", "syn_blue"),
            73: ("SYN Unlicensed", None),
        }


def test_live_frame_carries_its_district_map(tmp_path):
    frame = seventh_build.__wrapped__(tmp_path)()
    (district,) = frame.tables["district"]
    assert getattr(frame, "map_districts", {}) == {
        73: ("Invented district", district["district_key"])
    }


def test_unmatched_feature_still_checks_both_numbers(tmp_path, land):
    feature = _feature(79, "SYN Unknown")
    feature["attributes"]["District_No"] = 80
    with pytest.raises(LayerError, match=r"^district numbers differ$"):
        _assemble(tmp_path, land, feature)


def test_empty_layer_still_checks_service_year(tmp_path, land):
    with pytest.raises(LayerError, match=r"^service name year$"):
        _assemble(tmp_path, replace(land, url="Invented"))
