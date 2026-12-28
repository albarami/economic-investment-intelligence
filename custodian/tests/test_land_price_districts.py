"""Invented GIS land prices must resolve to the frame's licensed districts."""

import json
from dataclasses import replace
from itertools import permutations

import pytest
from custodian.tests.test_assembly_layers import _lineage_layers
from custodian.tests.test_assembly_refusals import invented_adapters
from custodian.tests.test_frame_seventh import seventh_build
from custodian.tests.test_production_adapters import context
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely import MultiPolygon, box, from_wkb

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.fetch.build import run_build
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame import joins
from eii_custodian.publicdata.frame.build import FrameResult
from eii_custodian.publicdata.gis.layers import (
    LayerError,
    geometry_wkb,
    land_price_rows,
)
from eii_custodian.publicdata.review.cache_fixture import write_cached

_USES = (
    "ResidentialPrices",
    "ResidentialCityCenter",
    "ResidentialPriceFlats",
    "ResidentialPriceVillas",
    "CommercialPrices",
)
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


def _land_build(tmp_path, land, *features, districts_map=None):
    body = json.dumps({"layers": [{"features": features}]}).encode()
    snapshot = write_cached(tmp_path, land, body, retrieved_utc="2026-11-17T12:00:00Z")
    build = context(tmp_path, (land,))
    build.selected = {land.key: snapshot.stem}
    mapping = _DISTRICTS if districts_map is None else districts_map
    districts = [
        {"district_key": key, "geometry": box(51, 24, 52, 25)}
        for _, key in mapping.values()
        if key
    ]
    frame = FrameResult({"grid_cell": [], "district": districts}, [], {})
    getattr(frame, "map_districts", {}).update(mapping)
    build.frame_result = frame
    return build


def _assemble(tmp_path, land, *features, districts_map=None):
    build = _land_build(tmp_path, land, *features, districts_map=districts_map)
    build.gis_property_singles()
    record = json.loads((tmp_path / "assembly/gis_property_singles.json").read_text())
    return build.tables["pub_land_price"], record, build.frame_result


def test_equal_bounds_stop_build_with_reason(tmp_path, land, monkeypatch):
    feature = _feature(71, "SYN Amber")
    feature["attributes"]["CommercialPrices"] = "300-300"
    source = _land_build(tmp_path, land, feature)

    def adapters(build):
        stages = invented_adapters(build, "syn_never", None, [])
        stages["gis_property_singles"] = source.gis_property_singles
        return stages

    monkeypatch.setattr(Production, "adapters", adapters)
    result = run_build(
        source.entries, source.transport, tmp_path, source.clock, source.sleep, seed=17
    )
    expected = "REFUSED gis_property_singles guide_price_range_order"
    assert expected in json.loads((tmp_path / "build-log.json").read_text())["lines"]
    assert expected in result.lines
    assert result.failure.code == 1


def _assert_price_sum(rows, coverage, districts):
    counts = {item["reason"]: item["count"] for item in coverage}
    nulls = [
        item["count"] for item in coverage if item["reason"] == "price_not_published"
    ]
    assert len(nulls) == 5
    assert counts.get("price_rows_omitted") == districts * 5 - len(rows) - sum(nulls)
    assert counts.get("source_districts_read") == districts


def _missing_coverage(absent, districts, omitted, nulls=(0, 0, 0, 0, 0)):
    return [
        {"reason": "price_not_published", "use_category": use, "count": count}
        for use, count in zip(_USES, nulls, strict=True)
    ] + [
        {"reason": "district_not_in_source", "count": absent},
        {"reason": "source_districts_read", "count": districts},
        {"reason": "price_rows_omitted", "count": omitted},
    ]


@pytest.mark.parametrize("missing_flats", [False, True], ids=["original", "overlap"])
def test_land_price_ranges_and_missing_coverage(tmp_path, land, missing_flats):
    amber = _feature(71, "SYN Amber")
    amber["attributes"].update(CommercialPrices="400-300", ResidentialPriceVillas=None)
    blue = _feature(72, "Syn Blue")
    blue["attributes"].update(ResidentialPrices=None, CommercialPrices=None)
    wrong = _feature(74, "SYN Wrong")
    if missing_flats:
        wrong["attributes"]["ResidentialPriceFlats"] = None
    rows, record, _ = _assemble(
        tmp_path,
        land,
        amber,
        blue,
        _feature(73, "SYN Unlicensed"),
        _feature(79, "SYN Unknown"),
        wrong,
        districts_map={**_DISTRICTS, 75: ("SYN Absent", "syn_absent")},
    )
    assert len(rows) == 7
    assert rows == [
        {
            "district_key": district,
            "geometry": geometry_wkb(amber["geometry"], "polygon"),
            "outline_meets_district": False,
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
    _assert_price_sum(rows, record["bulletin_coverage"][land.key], 5)
    assert record["bulletin_coverage"] == {
        land.key: [
            {"reason": "district_name_unconfirmed", "count": 1},
            {"reason": "district_number_unmatched", "count": 1},
            {"reason": "district_without_licensed_key", "count": 1},
            *_missing_coverage(
                1,
                districts=5,
                omitted=14 if missing_flats else 15,
                nulls=(1, 0, int(missing_flats), 1, 1),
            ),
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
        {
            **row,
            "district_key": key,
            "geometry": geometry_wkb(feature["geometry"], "polygon"),
            "outline_meets_district": False,
        }
        for feature, key in ((blue, "syn_blue"), (amber, "syn_amber"))
        for row in land_price_rows([feature], land.url, as_of="2026-11-17")
    ]
    assert rows == expected
    assert {r["district_key"] for r in rows} <= {
        r["district_key"] for r in frame.tables["district"]
    }
    assert record["bulletin_coverage"] == {
        land.key: _missing_coverage(1, districts=2, omitted=0, nulls=(1, 0, 0, 0, 0))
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
            *_missing_coverage(1, districts=2, omitted=5),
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
        land.key: [
            {"reason": reason, "count": 1},
            *_missing_coverage(3, districts=1, omitted=5),
        ]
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
    _assert_price_sum(rows, record["bulletin_coverage"][land.key], 4)
    assert record["bulletin_coverage"] == {
        land.key: [
            {"reason": "district_name_unconfirmed", "count": 2},
            {"reason": "district_number_unmatched", "count": 1},
            {"reason": "district_without_licensed_key", "count": 1},
            *_missing_coverage(1, districts=4, omitted=20),
        ]
    }
    assert rows == record["tables"]["pub_land_price"] == []
    assert "SYN" not in json.dumps(record)


def test_empty_land_price_source(tmp_path, land):
    rows, record, _ = _assemble(tmp_path, land)
    assert rows == []
    _assert_price_sum(rows, record["bulletin_coverage"][land.key], 0)
    assert record["bulletin_coverage"] == {
        land.key: _missing_coverage(3, districts=0, omitted=0)
    }


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(("match", "unknown", "wrong", "unlicensed")),
            st.lists(st.sampled_from((None, "1", "2-3")), min_size=5, max_size=5),
        ),
        max_size=8,
    )
)
def test_land_price_coverage_sum(tmp_path_factory, land, source):
    features = []
    mapping = {}
    omitted = 0
    for number, (join, prices) in enumerate(source, start=1):
        feature = _feature(number, "SYN Wrong" if join == "wrong" else "SYN Amber")
        feature["attributes"].update(zip(_USES, prices, strict=True))
        features.append(feature)
        if join != "unknown":
            key = None if join == "unlicensed" else f"syn_{number}"
            mapping[number] = ("SYN Amber", key)
        if join != "match":
            omitted += sum(price is not None for price in prices)
    rows, record, _ = _assemble(
        tmp_path_factory.mktemp("prices"), land, *features, districts_map=mapping
    )
    coverage = record["bulletin_coverage"][land.key]
    _assert_price_sum(rows, coverage, len(source))
    assert {"reason": "price_rows_omitted", "count": omitted} in coverage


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


@pytest.mark.parametrize(
    "offset, extra_part, meets",
    [
        (0, False, True),
        (0.5, False, True),
        (1, False, True),
        (3, True, True),
        (3, False, False),
    ],
)
def test_price_outline(tmp_path, land, offset, extra_part, meets):
    feature = _feature(71, "SYN Amber")
    parts = [box(51 + offset, 24, 52 + offset, 25)]
    if extra_part:
        parts.append(box(51, 24, 51.5, 24.5))
    feature["geometry"] = {
        "spatialReference": {"wkid": 4326},
        "rings": [list(part.exterior.coords)[::-1] for part in parts],
    }
    rows, record, _ = _assemble(tmp_path, land, feature)
    assert len(rows) == 5
    for row in rows:
        assert "geometry" in row
        assert from_wkb(row["geometry"]).equals(MultiPolygon(parts))
        assert row.get("outline_meets_district") is meets
        assert row["guide_price"] == 1
    _assert_price_sum(rows, record["bulletin_coverage"][land.key], 1)


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("missing", "geometry"),
        ("rings", "geometry"),
        ("reference", "spatial_reference"),
        ("district", "assembly_frame_incomplete"),
    ],
)
def test_price_outline_refusal(tmp_path, land, fault, reason):
    feature = _feature(71, "SYN Amber")
    if fault == "missing":
        del feature["geometry"]
    elif fault == "rings":
        feature["geometry"]["rings"] = None
    elif fault == "reference":
        feature["geometry"]["spatialReference"] = {"wkid": 3857}
    build = _land_build(tmp_path, land, feature)
    if fault == "district":
        del build.needed_frame().tables["district"][0]["geometry"]
    with pytest.raises(
        AssemblyError if fault == "district" else LayerError, match=f"^{reason}$"
    ):
        build.gis_property_singles()


def test_omissions_need_no_outline(tmp_path, land):
    features = [
        _feature(79, "SYN Unknown"),
        _feature(73, "SYN Unlicensed"),
        _feature(71, "SYN Wrong"),
    ]
    for f in features:
        del f["geometry"]
    rows, record, _ = _assemble(tmp_path, land, *features)
    assert not rows
    _assert_price_sum(rows, record["bulletin_coverage"][land.key], 3)
