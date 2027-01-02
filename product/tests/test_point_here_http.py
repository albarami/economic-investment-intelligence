"""Invented point-read cases; split without changing the cases."""

import importlib
import json
import struct
import threading
from dataclasses import replace
from decimal import Decimal

import pytest
from fastapi.encoders import jsonable_encoder
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.point_context_http_support import (
    altered,
    answered,
    area,
    ask,
    point_parity,
    positions,
    released,
    unmounted,
)
from product.tests.point_here_http_support import (
    BARE,
    BUILDING,
    CLEAR,
    EMPTY,
    FAR,
    FRINGE,
    IN_HOLE,
    LAND,
    MARKET,
    MARKET_ROWS,
    METHOD_KEYS,
    MUNI,
    NEAR,
    NEIGHBOUR,
    NOTCH,
    ON_EDGE,
    PLOT_A,
    PLOT_B,
    PLOT_M,
    RANGE_ENDS,
    SECOND_PART,
    SLOTS,
    SPOT,
    TWO_ZONINGS,
    WITHHELD_ONLY,
    ZONING_A,
    ZONING_W,
    _first,
    _metres,
    _price_parity,
    _prices_of_one_year,
    _rows,
    here_of,
    public,
    source_ids,
    unreviewed_shop,
    value_of,
    widen,
    world,
)
from product.tests.point_here_http_support import client as client
from product.tests.point_here_http_support import fsq_building as fsq_building
from product.tests.point_here_http_support import wide as wide
from product.tests.public_http_support import Client
from public_release_fixture import SOURCE_ID, ZONE_SOURCE

from eii_core.calc.point_reads import SourceRef, ZoneFeature, multipart_zone_of_point
from eii_core.facts import fact_id
from eii_product.api.point_bind import StoreRead, refuse_other_rows
from eii_product.store.registry import PACKAGED
from eii_product.tools.point_context import QUERY_NAMES, point_context

ORDER = (
    "building",
    "plot",
    "zoning",
    "places",
    "land_price",
    "district",
    "nearest",
    "station",
    "municipality",
    "multiple",
)


HERE_METRICS = {
    "parcel_area",
    "parcel_date",
    "permitted_use",
    "places_in_reach",
    "place_straight_distance",
    "guide_price_class",
    "guide_price_published",
    "guide_price_low",
    "guide_price_high",
    "guide_price_low_published",
    "guide_price_high_published",
    "district_sale",
    "district_sale_count",
    "census_residents",
    "municipality_licences_active",
    "municipality_permit_documents",
    "municipality_residents",
}


LISTED_LIMIT = 50


# --- H1: every slot, covered, none here and no coverage --------------------------


def test_h1_order_is_the_closed_list_finest_first(client):
    here, _facts = here_of(client, SPOT)
    assert here["order"] == list(ORDER)
    assert set(here) == {"order", *SLOTS}
    for key in SLOTS:
        assert here[key]["state"] in {"covered", "none_here", "no_coverage"}
        assert {"state", "reason", "keys", "fact_ids", "sources"} <= set(here[key])


def test_h1_district_gives_its_own_prices_sales_and_residents(client):
    here, facts = here_of(client, SPOT)
    slot = here["district"]
    assert (slot["state"], slot["reason"]) == ("covered", None)
    assert slot["keys"] == ["district:INVENTED-district-a"]
    (held,) = slot["areas"]
    place = public("district:INVENTED-district-a")
    assert here["land_price"]["state"] == "covered"
    assert [
        (item["use_category"], *value_of(facts, item["fact_id"]))
        for item in here["land_price"]["items"]
    ] == [
        ("invented_commercial", 11.0, "qar_per_m2", "2025", place),
        ("invented_residential", 538.0, "qar_per_m2", "2025", place),
    ]
    assert [
        value_of(facts, item["published_fact_id"])
        for item in here["land_price"]["items"]
    ] == [
        (1.0, "qar_per_ft2", "2025", place),
        (50.0, "qar_per_ft2", "2025", place),
    ]
    assert held["sales"]["state"] == "covered"
    assert [
        (
            value_of(facts, item["median_fact_id"]),
            value_of(facts, item["count_fact_id"]),
        )
        for item in held["sales"]["items"]
    ] == [
        ((43.75, "qar_per_m2", "2025", place), (5, "count", "2025", place)),
        ((44.25, "qar_per_m2", "2025", place), (6, "count", "2025", place)),
    ]
    residents = held["residents"]
    assert (residents["state"], residents["geography"]) == ("covered", "district")
    (counted,) = residents["items"]
    assert counted["key"] == "district:INVENTED-district-a"
    assert value_of(facts, counted["fact_id"]) == (1234.0, "count", "2020", place)
    assert facts[counted["fact_id"]]["label_ar"] == "السكان في التعداد"
    assert source_ids(slot) == [SOURCE_ID]
    listed = [
        *(
            item[name]
            for item in here["land_price"]["items"]
            for name in ("fact_id", "published_fact_id")
        ),
        # The four ends of the one range of this district, after its prices.
        *(
            entry[name]
            for entry in here["land_price"].get("ranges", [])
            for name, _metric in RANGE_ENDS
        ),
        *(
            item[name]
            for item in held["sales"]["items"]
            for name in ("median_fact_id", "count_fact_id")
        ),
        counted["fact_id"],
    ]
    assert (
        here["land_price"]["fact_ids"] + slot["fact_ids"] == listed
        and len(set(listed)) == 13
    )


def test_h1_district_price_is_the_fact_of_the_layer(client, wide):
    """The same figure has one identity on the map and at the spot: the one
    that the land layer gives its metric, district, year, use and basis."""
    _app, store, _ledger, rows = wide
    here, _facts = here_of(client, SPOT)
    shown = {
        row["use_category"]: fact_id(
            release_id=store.release_id,
            metric_key="guide_price_class",
            geography=public("district:INVENTED-district-a"),
            period="2025",
            qualifiers={
                "use_category": row["use_category"],
                "price_basis": row["price_basis"],
            },
        )
        for row in rows["pub_land_price"]
        if row["district_key"] == "INVENTED-district-a"
        and row["period"] == "2025"
        and row["guide_price"] is not None
    }
    assert len(here["district"]["areas"]) == 1
    assert len(shown) == 2
    assert {
        item["use_category"]: item["fact_id"] for item in here["land_price"]["items"]
    } == shown


def test_h1_the_map_and_the_spot_say_the_same_price(tmp_path):
    """One district, use and year: the same value, unit, words and source chain
    in the land layer and in the answer of a press, for the price per square
    metre and for the published one; and a range is in neither as one price."""
    with world(tmp_path, change=_prices_of_one_year) as held:
        visitor = Client(held[0])
        layer = answered(visitor.get(LAND))
        here, facts = here_of(visitor, SPOT)
    on_map = {fact["fact_id"]: fact for fact in layer["facts"]}
    assert len(here["district"]["areas"]) == 1
    items = here["land_price"]["items"]
    assert len(items) == 2
    for item in items:
        for name in ("fact_id", "published_fact_id"):
            assert facts[item[name]] == on_map[item[name]]
    assert "invented_range" not in {item["use_category"] for item in items}
    assert "invented_range" not in {
        f["class_group"] for f in layer["payload"]["layers"][0]["features"]
    }


def test_h1_district_without_a_census_row_reads_the_zone_on_its_own_geography(client):
    here, facts = here_of(client, NEIGHBOUR)
    (held,) = here["district"]["areas"]
    assert here["district"]["keys"] == ["district:INVENTED-district-b"]
    residents = held["residents"]
    assert (residents["state"], residents["geography"]) == ("covered", "zone")
    (counted,) = residents["items"]
    assert counted["key"] == "zone:INVENTED-zone-b"
    assert value_of(facts, counted["fact_id"]) == (
        4321.0,
        "count",
        "2020",
        public("zone:INVENTED-zone-b"),
    )
    (price,) = here["land_price"]["items"]
    assert value_of(facts, price["fact_id"])[0] == 22.0
    assert value_of(facts, price["published_fact_id"])[0] == 2.0


def test_h1_municipality_gives_the_whole_municipality(client):
    here, facts = here_of(client, SPOT)
    slot = here["municipality"]
    assert (slot["state"], slot["reason"]) == ("covered", None)
    assert slot["keys"] == ["municipality:" + MUNI]
    assert slot["caveat_keys"] == ["whole_municipality"]
    (held,) = slot["areas"]
    place = public("municipality:" + MUNI)
    licences = facts[held["licences"]["fact_id"]]
    assert (licences["label_en"], licences["label_ar"]) == (
        "Active licences added over all activities",
        "مجموع الرخص السارية لكل الأنشطة",
    )
    assert value_of(facts, held["licences"]["fact_id"]) == (
        42,
        "count",
        "2025-05",
        place,
    )
    assert [
        (item["document_type"], item["permit_type"], *value_of(facts, item["fact_id"]))
        for item in held["permits"]["items"]
    ] == [
        ("building_permit", "New Building", 12, "count", "2024-03", place),
        ("building_permit", "all", 21, "count", "2024-03", place),
        ("completion_certificate", "all", 8, "count", "2024-03", place),
    ]
    assert value_of(facts, held["residents"]["fact_id"]) == (
        5000.0,
        "count",
        "2025",
        place,
    )
    assert source_ids(slot) == [SOURCE_ID]


def test_h1_plot_and_zoning_give_the_published_area_dates_and_words(client):
    here, facts = here_of(client, SPOT)
    plot = here["plot"]
    assert (plot["state"], plot["reason"]) == ("covered", None)
    assert plot["keys"] == ["parcels:" + PLOT_A, "parcels:" + PLOT_B]
    first, second = plot["items"]
    assert value_of(facts, first["area_fact_id"]) == (
        1234.5,
        "square_metre",
        "published",
        public("feature:" + PLOT_A),
    )
    assert value_of(facts, second["area_fact_id"])[0] == 77.25
    assert value_of(facts, first["start_fact_id"])[:2] == (
        "2026-01-02",
        "calendar_date",
    )
    assert first["end_fact_id"] is None
    assert value_of(facts, second["end_fact_id"])[:2] == ("2026-03-04", "calendar_date")
    assert "feature_key" not in json.dumps(plot)
    zoning = here["zoning"]
    assert (zoning["state"], zoning["keys"]) == ("covered", ["zoning:" + ZONING_A])
    (item,) = zoning["items"]
    assert item["words"] == {
        "zoning_code": "INVENTED-code",
        "permitted_use": '{"use":"INVENTED-use"}',
        "height_rule": "INVENTED height words",
    }
    assert facts[item["fact_id"]]["geography"] == public("feature:" + ZONING_A)
    assert source_ids(plot) == [SOURCE_ID] and source_ids(zoning) == [SOURCE_ID]


def test_h1_none_here_is_not_no_coverage(client):
    here, facts = here_of(client, EMPTY)
    assert {
        key: (here[key]["state"], here[key]["reason"])
        for key in ("building", "plot", "zoning", "places", "district")
    } == {
        "building": ("none_here", "no_outline_here"),
        "plot": ("none_here", "no_parcel_here"),
        "zoning": ("none_here", "no_zoning_here"),
        "places": ("none_here", "no_listed_place_in_reach"),
        "district": ("none_here", "no_district_here"),
    }
    assert here["municipality"]["state"] == "covered"
    for key in ("building", "plot", "zoning", "district"):
        assert here[key]["keys"] == [] and here[key]["fact_ids"] == []
    assert [facts[i]["value"] for i in here["places"]["fact_ids"]] == [0, 0]


def test_h1_a_spot_in_no_municipality_is_none_here(client, wide):
    """The land of a pin ends with the municipalities, so the pin itself is
    refused there; the slot is asked directly and names its own absence."""
    _app, store, _ledger, _rows = wide
    pin = dict(zip(("latitude", "longitude"), FRINGE, strict=True))
    refused = client.post(
        "/api/tools/make_area", json={**pin, "mode": "distance", "cutoff": 500}
    )
    assert answered(refused)["status"] == "OUT_OF_SCOPE"
    point_here = importlib.import_module("eii_product.tools.point_here")
    spot = point_here._Spot(point_here.HereContext(None, None), store, "", FRINGE)
    slot = spot.municipality()
    assert (slot["state"], slot["reason"]) == ("none_here", "no_municipality_here")
    assert slot["keys"] == [] and slot["fact_ids"] == [] and slot["areas"] == []


def test_h1_a_release_without_outlines_has_no_coverage_of_the_building(tmp_path):
    with world(tmp_path, building=False) as held:
        here, _facts = here_of(Client(held[0]), SPOT)
    slot = here["building"]
    assert (slot["state"], slot["reason"]) == ("no_coverage", "outlines_not_released")
    assert slot["keys"] == [] and slot["places"] == []


# --- H2: boundary, hole, second part, two parcels --------------------------------


def test_h2_boundary_hole_and_second_part(client):
    edge, _facts = here_of(client, ON_EDGE)
    assert edge["plot"]["keys"] == ["parcels:" + PLOT_A]
    hole, _facts = here_of(client, IN_HOLE)
    assert (hole["plot"]["state"], hole["plot"]["keys"]) == ("none_here", [])
    second, facts = here_of(client, SECOND_PART)
    assert second["plot"]["keys"] == ["parcels:" + PLOT_M]
    assert facts[second["plot"]["items"][0]["area_fact_id"]]["value"] == 9.75


def test_h2_two_parcels_over_one_point_give_both(client):
    here, facts = here_of(client, SPOT)
    assert [facts[item["area_fact_id"]]["value"] for item in here["plot"]["items"]] == [
        1234.5,
        77.25,
    ]


# --- H3: the building and the places inside its outline --------------------------


def test_h3_building_lists_the_places_inside_its_outline(client):
    here, _facts = here_of(client, SPOT)
    slot = here["building"]
    assert (slot["state"], slot["reason"]) == ("covered", None)
    assert slot["keys"] == [BUILDING]
    assert slot["caveat_keys"] == ["listed_by_published_position"]
    assert [place["key"] for place in slot["places"]] == [
        "public_places:INVENTED-shop-inside"
    ]
    assert slot["places"][0]["name_segments"] == [
        {"kind": "plain", "text": "INVENTED-shop-inside"}
    ]
    assert slot["fact_ids"] == []
    # No height, floor count, estimate, share, score or worker figure: the
    # slot is closed, and what it holds beside its sources has no number.
    assert set(slot) == {
        "state",
        "reason",
        "keys",
        "fact_ids",
        "caveat_keys",
        "places",
        "more",
        "sources",
    }
    assert slot["more"] is False
    assert set(slot["places"][0]) == {"key", "table", "kind", "name_segments"} | {
        "name_ar",
        "source_id",
    }
    assert not any(c.isdigit() for c in json.dumps(slot["places"]))
    assert source_ids(slot) == [SOURCE_ID]
    # The place outside the outline is listed in the reach, and the one that the
    # map leaves out is listed neither there nor in the building.
    listed = [item["key"] for item in here["places"]["items"]]
    assert "public_places:INVENTED-shop-outside" in listed
    assert "public_places:INVENTED-shop-withheld" not in listed


def test_h3_a_point_in_the_box_of_an_outline_and_outside_it_has_no_building(client):
    """The notch of the outline is inside its box and is not the building."""
    here, _facts = here_of(client, NOTCH)
    slot = here["building"]
    assert (slot["state"], slot["reason"]) == ("none_here", "no_outline_here")
    assert slot["keys"] == [] and slot["places"] == [] and slot["fact_ids"] == []
    inside, _facts = here_of(client, SPOT)
    assert inside["building"]["keys"] == [BUILDING]


# --- H4: two tables, the limit and the order -------------------------------------


def test_h4_an_unreviewed_row_leaves_its_directory_out_everywhere(tmp_path):
    """One row of the first directory, beside SPOT, is unreviewed. So that
    directory gives nothing, there and where it holds no row: no count, no item,
    no distance and no credit. The other directory is as before, and the
    building keeps the row that the map shows, with its own credit."""
    with world(tmp_path, change=unreviewed_shop) as held:
        served = Client(held[0])
        here, facts = here_of(served, SPOT)
        empty, none = here_of(served, EMPTY)
    building = here["building"]
    assert [place["key"] for place in building["places"]] == [
        "public_places:INVENTED-shop-inside"
    ]
    assert source_ids(building) == [SOURCE_ID]
    slot = empty["places"]
    assert (slot["state"], slot["reason"]) == ("no_coverage", "places_snapshot_absent")
    assert [
        (count["table"], none[count["fact_id"]]["value"]) for count in slot["counts"]
    ] == [("pub_place_fsq", 0)]
    assert slot["items"] == [] and source_ids(slot) == [ZONE_SOURCE]
    slot = here["places"]
    assert (slot["state"], slot["reason"]) == ("covered", None)
    assert [
        (item["key"], item["table"], item["source_id"]) for item in slot["items"]
    ] == [("public_places:INVENTED-fsq-twin", "pub_place_fsq", ZONE_SOURCE)]
    assert [
        (count["table"], facts[count["fact_id"]]["value"]) for count in slot["counts"]
    ] == [("pub_place_fsq", 1)]
    assert slot["fact_ids"] == [
        slot["counts"][0]["fact_id"],
        slot["items"][0]["distance_fact_id"],
    ]
    assert source_ids(slot) == [ZONE_SOURCE]


def test_h4_the_same_shop_in_both_tables_has_two_sources_and_two_counts(client):
    here, facts = here_of(client, CLEAR)
    slot = here["places"]
    assert (slot["state"], slot["reason"]) == ("covered", None)
    assert slot["caveat_keys"] == ["open_listings_incomplete"]
    twins = [
        (item["key"], item["table"], item["source_id"])
        for item in slot["items"]
        if item["name_segments"] == [{"kind": "plain", "text": "INVENTED-shop-twin"}]
    ]
    assert sorted(twins) == [
        ("public_places:INVENTED-fsq-twin", "pub_place_fsq", ZONE_SOURCE),
        ("public_places:INVENTED-shop-twin", "pub_place", SOURCE_ID),
    ]
    assert [
        (count["table"], facts[count["fact_id"]]["value"]) for count in slot["counts"]
    ] == [("pub_place", 2), ("pub_place_fsq", 1)]
    assert sorted(source_ids(slot)) == [SOURCE_ID, ZONE_SOURCE]
    for count in slot["counts"]:
        assert facts[count["fact_id"]]["unit"] == "count"
        assert facts[count["fact_id"]]["geography"]["kind"] == "area_shape"


@pytest.mark.parametrize(
    "point, expected", [(SPOT, ["public_places:INVENTED-open"]), (NEIGHBOUR, [])]
)
def test_fsq_card_counts_and_lists_only_open_places(fsq_building, point, expected):
    here, facts = here_of(Client(fsq_building[0]), point)
    places = here["places"]
    assert {
        count["table"]: facts[count["fact_id"]]["value"] for count in places["counts"]
    } == {"pub_place": 0, "pub_place_fsq": len(expected)}
    assert [item["key"] for item in places["items"]] == expected
    distances = [facts[item["distance_fact_id"]] for item in places["items"]]
    assert [fact["unit"] for fact in distances] == ["metres"] * len(expected)
    assert [item["key"] for item in here["building"]["places"]] == expected


def test_fsq_card_count_is_of_the_listed_rows_not_of_the_snapshot(
    fsq_building, monkeypatch
):
    """An invented snapshot still names a closed place; the count does not."""
    from eii_product.tools import point_here

    real = point_here._point_feature_ids
    seen = []

    def stale(layers, outline):
        inside = real(layers, outline)
        if "public_places" not in layers:  # the unreviewed rows, not the map
            return inside
        held = (*inside["public_places"], "public_places:INVENTED-closed")
        seen.append(sorted(held))
        return {**inside, "public_places": held}

    monkeypatch.setattr(point_here, "_point_feature_ids", stale)
    here, facts = here_of(Client(fsq_building[0]), SPOT)
    assert seen == [["public_places:INVENTED-closed", "public_places:INVENTED-open"]]
    places = here["places"]
    assert {
        count["table"]: facts[count["fact_id"]]["value"] for count in places["counts"]
    } == {"pub_place": 0, "pub_place_fsq": 1}
    assert [item["key"] for item in places["items"]] == ["public_places:INVENTED-open"]


@pytest.fixture
def fsq_read(fsq_building):
    app, store, _, _ = fsq_building
    name = "point_here_places_fsq"
    params = {"fsq_place_id": ["INVENTED-open", "INVENTED-closed"]}
    result = store.fetch(PACKAGED.lookup(name), params)
    return app.state.release_mount, StoreRead(name, params, result)


def test_fsq_keyed_read_agrees_with_the_mounted_rows(fsq_read):
    mount, read = fsq_read
    assert [row[0] for row in read.result.rows] == ["INVENTED-open"]
    refuse_other_rows([read], mount.rows, mount.point_columns)


@pytest.mark.parametrize("fault", ["missing", "changed", "extra", "closed"])
def test_fsq_comparison_refuses_wrong_rows(fsq_read, fault):
    mount, read = fsq_read
    held = {r["fsq_place_id"]: r for r in mount.rows["pub_place_fsq"]}
    opened = held["INVENTED-open"]
    rows = {
        "missing": [],
        "changed": [dict(opened, name="INVENTED Changed")],
        "extra": [opened, dict(opened, fsq_place_id="INVENTED-extra")],
        "closed": [opened, held["INVENTED-closed"]],
    }[fault]
    result = read.result
    wrong = replace(
        result, rows=tuple(tuple(r[c] for c in result.columns) for r in rows)
    )
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        refuse_other_rows(
            [replace(read, result=wrong)], mount.rows, mount.point_columns
        )


def test_h4_fifty_one_places_give_fifty_rows_and_the_count_fifty_one(client):
    here, facts = here_of(client, MARKET)
    slot = here["places"]
    assert LISTED_LIMIT == 50 and len(slot["items"]) == 50
    (count,) = [c for c in slot["counts"] if c["table"] == "pub_place"]
    assert facts[count["fact_id"]]["value"] == 51
    expected = sorted(
        (_metres(MARKET, row)[0], "public_places:" + row["place_id"], row)
        for row in MARKET_ROWS
    )[:50]
    assert [item["key"] for item in slot["items"]] == [key for _, key, _ in expected]
    assert [facts[item["distance_fact_id"]]["value"] for item in slot["items"]] == [
        _metres(MARKET, row)[1] for _, _, row in expected
    ]
    assert all(
        facts[item["distance_fact_id"]]["unit"] == "metres" for item in slot["items"]
    )


def test_h4_one_rounded_distance_keeps_the_unrounded_order(client):
    here, facts = here_of(client, MARKET)
    keys = [item["key"] for item in here["places"]["items"]]
    near, far = keys.index("public_places:" + NEAR), keys.index("public_places:" + FAR)
    values = [
        facts[item["distance_fact_id"]]["value"] for item in here["places"]["items"]
    ]
    assert values[near] == values[far] == 100
    assert far == near + 1


ALTERED = {
    "point_here_land_prices": ("guide_price", Decimal("3")),
    "point_here_sales": ("deal_count", 77),
    "point_here_census_district": ("value", Decimal("9999")),
    "point_here_licences": ("active_count", 16),
    "point_here_permits": ("document_count", 181),
    "point_here_population": ("value", Decimal("5001")),
    "point_here_places": ("name", "INVENTED-other-name"),
    "point_here_places_fsq": ("name", "INVENTED-other-name"),
    "point_here_parcels": ("area_m2", Decimal("1234.75")),
    "point_here_zoning": ("zoning_code", "INVENTED-other-code"),
    "point_here_municipalities": ("name_en", "INVENTED-other-name"),
    "layer_district_geometry": ("name_en", "INVENTED-other-name"),
}


@pytest.mark.parametrize("name", ALTERED)
def test_h5_a_row_that_differs_from_the_release_refuses_the_answer(
    client, wide, monkeypatch, name
):
    """Also a parcel that is changed after the index was made."""
    _app, store, ledger, _rows = wide
    good = area(client, SPOT)
    assert answered(ask(client, good))["status"] == "OK"
    before = ledger.row_count()
    altered(monkeypatch, store, name, _first(*ALTERED[name]))
    response = ask(client, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == before


def test_h5_the_same_rows_answer_on_a_release_that_is_not_mounted(wide, monkeypatch):
    """The comparison is the mounted release's: without it the tool only reads."""
    _app, store, _ledger, _rows = wide
    served = unmounted(wide)
    good = area(served, SPOT)
    altered(
        monkeypatch,
        store,
        "point_here_sales",
        lambda rows: [{**row, "deal_count": 77} for row in rows],
    )
    body = answered(ask(served, good))
    counts = [fact["value"] for fact in body["facts"] if fact["unit"] == "count"]
    assert 77 in counts
    plot = body["payload"]["here"]["plot"]
    assert (plot["state"], plot["reason"]) == ("no_coverage", "release_not_mounted")


# --- H6: the index is made beside the requests -----------------------------------


def test_h6_a_call_answers_at_once_while_the_index_is_made(tmp_path, monkeypatch):
    plot_index = importlib.import_module("eii_product.tools.plot_index")
    started, release = threading.Event(), threading.Event()
    make = plot_index.build_tables

    def held_back(*args):
        started.set()
        assert release.wait(60)
        return make(*args)

    monkeypatch.setattr(plot_index, "build_tables", held_back)
    with released(tmp_path, change=widen, wait=False) as held:
        app = held[0]
        index = app.state.release_mount.plot_index
        try:
            assert started.wait(30)
            served = Client(app)
            good = area(served, SPOT)
            # A call that waits for the making is let go after a while, so
            # that this test fails at its assertion and does not hang.
            valve = threading.Timer(20, release.set)
            valve.start()
            try:
                response = ask(served, good)
                waited = release.is_set()
            finally:
                valve.cancel()
            assert not waited, "the call waited for the index"
            here = answered(response)["payload"]["here"]
            for key in ("plot", "zoning"):
                assert (here[key]["state"], here[key]["reason"]) == (
                    "preparing",
                    "index_preparing",
                )
                assert here[key]["keys"] == [] and here[key]["fact_ids"] == []
            assert here["district"]["state"] == "covered"
            assert here["municipality"]["state"] == "covered"
            assert here["places"]["state"] == "covered"
            assert here["order"] == list(ORDER)
        finally:
            release.set()
        index.join()
        after = answered(ask(served, good))["payload"]["here"]
        assert after["plot"]["keys"] == ["parcels:" + PLOT_A, "parcels:" + PLOT_B]
        assert after["zoning"]["state"] == "covered"


def test_h6_a_failed_making_refuses_and_the_next_one_works(tmp_path, monkeypatch):
    plot_index = importlib.import_module("eii_product.tools.plot_index")
    make = plot_index.build_tables
    calls = []

    def fails_once(*args):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("chain_refused")
        return make(*args)

    monkeypatch.setattr(plot_index, "build_tables", fails_once)
    with released(tmp_path, change=widen) as held:
        app, _store, ledger, _rows = held
        index = app.state.release_mount.plot_index
        index.join()
        served = Client(app)
        good = area(served, SPOT)
        before = ledger.row_count()
        response = ask(served, good)
        assert response.status_code == 500
        assert response.json()["error"]["message_key"] == "chain_refused"
        assert ledger.row_count() == before
        index.join()
        here = answered(ask(served, good))["payload"]["here"]
        assert here["plot"]["keys"] == ["parcels:" + PLOT_A, "parcels:" + PLOT_B]
        assert len(calls) == 2


def test_h6_the_application_stops_while_a_making_runs(tmp_path, monkeypatch):
    plot_index = importlib.import_module("eii_product.tools.plot_index")
    started, release = threading.Event(), threading.Event()

    def never_ends(*args):
        started.set()
        release.wait(60)
        raise ValueError("operation_failed")

    monkeypatch.setattr(plot_index, "build_tables", never_ends)
    with released(tmp_path, change=widen, wait=False) as held:
        app = held[0]
        index = app.state.release_mount.plot_index
        try:
            assert started.wait(30)
            assert index.stop in app.router.on_shutdown
            index.stop()
            assert index.stopped
            served = Client(app)
            here = answered(ask(served, area(served, SPOT)))["payload"]["here"]
            assert here["plot"]["state"] == "preparing"
        finally:
            release.set()
        index.join()
        assert index.stopped


def test_h7_a_district_without_a_price_row_has_no_single_price_and_no_number(wide):
    ((here, facts),) = _price_parity(wide, BARE)
    slot = here["district"]
    assert slot["keys"] == ["district:INVENTED-district-c"]
    (held,) = slot["areas"]
    assert (here["land_price"]["state"], here["land_price"]["reason"]) == (
        "none_here",
        "no_price_outline_here",
    )
    assert here["land_price"]["items"] == []
    assert (held["sales"]["state"], held["sales"]["reason"]) == (
        "none_here",
        "no_recorded_sale_here",
    )
    assert (held["residents"]["state"], held["residents"]["reason"]) == (
        "none_here",
        "no_census_row_here",
    )
    assert slot["fact_ids"] == []
    assert not any(
        fact["geography"].get("public_code", "").startswith("district:")
        for fact in facts.values()
    )
    assert "not_published" not in json.dumps(slot)


# --- H8: both stores, the registry, and no position in any text ------------------

HERE_QUERIES = (
    "layer_district_geometry",
    "point_here_municipalities",
    "point_here_land_prices",
    "point_here_sales",
    "point_here_census_district",
    "point_here_census_zone",
    "point_here_licences",
    "point_here_permits",
    "point_here_population",
    "point_here_places",
    "point_here_places_fsq",
    "point_here_parcels",
    "point_here_zoning",
)


def test_h8_both_stores_give_equal_bytes_and_the_queries_are_owned(client, wide):
    """Two pins run every read of the part: one in a district with a census
    row, one in a district that reads its zone."""
    app, store, _ledger, _rows = wide
    point_here = importlib.import_module("eii_product.tools.point_here")
    assert point_here.HERE_QUERY_NAMES == HERE_QUERIES
    assert not set(HERE_QUERIES) & set(QUERY_NAMES)
    mount = app.state.release_mount
    layers = importlib.import_module("eii_product.api.public_layers")
    here = point_here.HereContext(
        mount.plot_index, mount.heights, lambda: layers.unproven_place_points(store)
    )
    good, other = area(client, SPOT), area(client, NEIGHBOUR)
    payloads = []
    result = point_parity(app, store, good, payloads, here, (other,))
    assert result.coverage.passed and result.coverage.tools == 1
    assert [r.status for r in result.results] == ["OK", "OK"]
    assert len(payloads) == 4 and len(set(payloads)) == 2
    assert all(payloads.count(payload) == 2 for payload in payloads)
    served = answered(ask(client, good))
    assert served["payload"] in [json.loads(p)["payload"] for p in payloads]
    assert served["payload"]["here"]["plot"]["state"] == "covered"


def test_h8_no_refusal_log_or_ledger_line_holds_the_position(
    client, wide, monkeypatch, capfd, caplog
):
    _app, store, ledger, _rows = wide
    good = area(client, SPOT)
    assert answered(ask(client, good))["status"] == "OK"
    altered(monkeypatch, store, "point_here_parcels", _first("area_m2", Decimal("2")))
    refusal = ask(client, good)
    assert refusal.status_code == 500
    out, err = capfd.readouterr()
    texts = [
        refusal.text,
        out,
        err,
        caplog.text,
        json.dumps(ledger.rows()[-3:], default=str),
    ]
    for text in texts:
        for position in positions(good, SPOT):
            assert position not in text


# --- H9: the answer of today -----------------------------------------------------


def test_h9_the_answer_without_here_is_the_answer_of_today(client, wide):
    """The tool without the part is the tool of today; the route only adds to it.

    True before this answer and after it: the present slots and their Facts
    are, byte for byte, what the tool gives without the part.
    """
    app, store, _ledger, _rows = wide
    good = area(client, SPOT)
    context = app.state.area_contexts.for_session(app.state.sessions.shapes(None))
    today = point_context(store, good, context)
    assert list(today.payload) == [
        "zone",
        "nearest",
        "within",
        "station",
        "multiple",
        "series",
        "sources",
    ]
    served = answered(ask(client, good))
    payload = dict(served["payload"])
    here = payload.pop("here", None)
    assert json.dumps(payload) == json.dumps(jsonable_encoder(today.payload))
    old = [fact.fact_id for fact in today.facts]
    assert [fact["fact_id"] for fact in served["facts"]][: len(old)] == old
    assert served["facts"][: len(old)] == [
        jsonable_encoder(fact.model_dump(mode="python")) for fact in today.facts
    ]
    added = {fact["fact_id"] for fact in served["facts"][len(old) :]}
    named = (
        set() if here is None else {i for key in SLOTS for i in here[key]["fact_ids"]}
    )
    assert added == named - set(old)


# --- H10: the index and the exact test against a walk over all rows --------------

_COORD = st.integers(min_value=0, max_value=40).map(lambda n: n / 16)


@st.composite
def _boxes(draw):
    west, south = draw(_COORD), draw(_COORD)
    east = west + draw(st.integers(min_value=1, max_value=12)) / 16
    north = south + draw(st.integers(min_value=1, max_value=12)) / 16
    outer = ((south, west), (south, east), (north, east), (north, west), (south, west))
    if not draw(st.booleans()):
        return (outer,)
    lat, lon = (south + north) / 2, (west + east) / 2
    quarter_lat, quarter_lon = (north - south) / 4, (east - west) / 4
    hole = (
        (lat - quarter_lat, lon - quarter_lon),
        (lat - quarter_lat, lon + quarter_lon),
        (lat + quarter_lat, lon + quarter_lon),
        (lat + quarter_lat, lon - quarter_lon),
        (lat - quarter_lat, lon - quarter_lon),
    )
    return (outer, hole)


@settings(max_examples=120, deadline=None)
@given(
    shapes=st.lists(st.lists(_boxes(), min_size=1, max_size=2), max_size=12),
    lat=_COORD,
    lon=_COORD,
)
def test_h10_the_index_and_the_exact_test_agree_with_a_walk_over_all_rows(
    shapes, lat, lon
):
    pure = importlib.import_module("eii_core.calc.point_here")
    source = SourceRef(SOURCE_ID, "2026-01-02", None)
    rows = [
        ZoneFeature(f"row-{index}", None, None, tuple(parts), source)
        for index, parts in enumerate(shapes)
    ]
    walk = multipart_zone_of_point((lat, lon), rows).keys if rows else ()
    boxes = pure.TableBoxes.of([(row.key, pure.box_of(row.rings)) for row in rows])
    candidates = pure.holding(boxes, lat, lon)
    assert set(walk) <= set(candidates)
    chosen = [row for row in rows if row.key in set(candidates)]
    found = multipart_zone_of_point((lat, lon), chosen).keys if chosen else ()
    assert found == walk


# --- The source of every Fact of the part, and each refusal of it ----------------


def test_h8_every_source_of_the_part_opens_for_its_seat_alone(wide):
    """A Fact of the part opens for the seat that was answered it, with the
    chain of its own table, and for no seat that was not."""
    app, _store, _ledger, rows = wide
    visitor, other = Client(app), Client(app)
    body = answered(ask(visitor, area(visitor, SPOT)))
    here = body["payload"]["here"]
    named = [i for key in SLOTS for i in here[key]["fact_ids"]]
    assert len(named) == len(set(named)) and len(named) >= 20
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    tables = {row["lineage_id"]: row["table_name"] for row in rows["fact_lineage"]}
    # A second seat with an answer of its own, in another district.
    elsewhere = answered(ask(other, area(other, NEIGHBOUR)))
    own = {fact["fact_id"] for fact in elsewhere["facts"]}
    kept_from_it = [identifier for identifier in named if identifier not in own]
    assert {
        i
        for key in ("plot", "places", "land_price", "district")
        for i in here[key]["fact_ids"]
    } <= set(kept_from_it)
    metrics = set()
    for identifier in named:
        path = "/api/facts/" + identifier + "/lineage"
        chain = answered(visitor.get(path))
        fact = facts[identifier]
        assert chain["fact_id"] == identifier
        assert chain["lineage"]["lineageId"] == fact["lineage_ref"]
        assert chain["lineage"]["tableName"] == tables[fact["lineage_ref"]]
        assert chain["binding"]["qualifiers"] == {}
        assert chain["sources"] and all(s["publisher"] for s in chain["sources"])
        assert all(s["datasetOrPage"] and s["retrievalDate"] for s in chain["sources"])
        assert chain["lineage"]["method"] and chain["lineage"]["methodVersion"]
        assert "method_key" in chain and chain["method_key"] in METHOD_KEYS
        metric = chain["binding"]["metricKey"]
        if metric == "municipality_licences_active":
            assert chain["method_key"] == "licences_added"
        elif metric == "parcel_area":
            assert chain["method_key"] == "published_figure"
        metrics.add(metric)
        strangers = [Client(app), *([other] if identifier in kept_from_it else [])]
        for stranger in strangers:
            response = stranger.get(path)
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "NOT_FOUND"
    assert metrics == HERE_METRICS
    for fact in body["facts"]:
        chain = answered(visitor.get("/api/facts/" + fact["fact_id"] + "/lineage"))
        assert "method_key" in chain and chain["method_key"] in METHOD_KEYS
        assert chain["sources"] and all(
            s["publisher"] and s["datasetOrPage"] and s["retrievalDate"]
            for s in chain["sources"]
        )
        assert chain["lineage"]["method"] and chain["lineage"]["methodVersion"]


def test_h8_a_method_key_outside_the_closed_list_refuses_the_chain():
    """A chain of this tool never carries a method key that the page cannot name."""
    release = importlib.import_module("eii_product.api.release")
    chain = release.Chain(
        fact_id="f_" + "a" * 32,
        release_id="b" * 64,
        lineage=release.Lineage(
            lineageId="lin_pub_parcel",
            releaseId="b" * 64,
            tableName="pub_parcel",
            method="invented.module.hold",
            methodVersion="v1",
            sourceIds=["src-invented"],
            inputClasses=["public"],
        ),
        sources=[],
        binding=release.Binding(metricKey="parcel_area", qualifiers={}),
        method_key="not_a_method",
    )
    with pytest.raises(ValueError, match="chain_refused"):
        chain.model_dump()
    assert release.method_key_of("parcel_area") == "published_figure"
    assert release.method_key_of("place_straight_distance") == "straight_line_distance"
    assert release.method_key_of("ranked_ratio") == "zone_electricity"


def test_h2_a_zoning_row_that_cannot_be_shown_is_named_as_withheld(client):
    """Neither left out silently nor called an absence."""
    both, facts = here_of(client, TWO_ZONINGS)
    slot = both["zoning"]
    assert slot["keys"] == ["zoning:" + ZONING_A] and slot["state"] == "covered"
    assert slot["withheld"] == [{"reason_key": "published_text_identifier"}]
    alone, _facts = here_of(client, WITHHELD_ONLY)
    slot = alone["zoning"]
    assert (slot["state"], slot["reason"]) == ("no_coverage", "row_withheld")
    assert slot["withheld"] == [{"reason_key": "published_text_identifier"}]
    assert slot["keys"] == [] and slot["fact_ids"] == [] and slot["items"] == []
    assert ZONING_W not in json.dumps([both, alone, list(facts.values())])


def test_h5_a_parcel_row_that_the_read_loses_refuses_the_answer(
    client, wide, monkeypatch
):
    _app, store, ledger, _rows = wide
    good = area(client, SPOT)
    assert answered(ask(client, good))["status"] == "OK"
    before = ledger.row_count()
    altered(monkeypatch, store, "point_here_parcels", lambda rows: rows[1:])
    response = ask(client, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == before


def test_h5_a_read_by_key_is_refused_without_the_index(wide):
    """The rows of the two large tables are compared with the index alone."""
    point_bind = importlib.import_module("eii_product.api.point_bind")
    app, store, _ledger, _rows = wide
    mount = app.state.release_mount
    reads = point_bind.PointReads(store)
    reads.fetch(
        mount.store.inventory.lookup("point_here_parcels")
        if hasattr(mount.store, "inventory")
        else importlib.import_module("eii_product.store.registry").PACKAGED.lookup(
            "point_here_parcels"
        ),
        {"feature_key": [PLOT_A]},
    )
    assert len(reads.reads) == 1 and len(reads.reads[0].result.rows) == 1
    point_bind.refuse_other_rows(
        reads.reads, {}, mount.point_columns, mount.plot_index.ready()
    )
    with pytest.raises(ValueError, match="chain_refused"):
        point_bind.refuse_other_rows(reads.reads, {}, mount.point_columns, None)
    with pytest.raises(ValueError, match="chain_refused"):
        point_bind.refuse_other_rows(reads.reads, {}, mount.point_columns, {})


def test_h6_the_making_refuses_a_table_that_is_not_the_receipts(wide):
    plot_index = importlib.import_module("eii_product.tools.plot_index")
    folder, schemas, digests = wide[0].state.release_mount.plot_index._inputs
    made = plot_index.build_tables(folder, schemas, digests, threading.Event())
    assert set(made) == {"pub_parcel", "pub_zoning"}
    assert len(made["pub_parcel"].boxes) == 3 and len(made["pub_zoning"].boxes) == 2
    for table in made:
        other = {**digests, table: "0" * 64}
        with pytest.raises(ValueError, match="chain_refused"):
            plot_index.build_tables(folder, schemas, other, threading.Event())


def test_h6_a_making_ends_when_the_end_is_asked(wide):
    plot_index = importlib.import_module("eii_product.tools.plot_index")
    stop = threading.Event()
    stop.set()
    with pytest.raises(ValueError, match="operation_failed"):
        plot_index.build_tables(*wide[0].state.release_mount.plot_index._inputs, stop)


CHAINED = (
    "pub_land_price",
    "pub_property_sale",
    "pub_census_district",
    "pub_licence_active",
    "pub_building_permits",
    "pub_population_municipality",
    "pub_parcel",
    "pub_zoning",
    "pub_place",
    "pub_place_fsq",
)


@pytest.mark.parametrize("table", CHAINED)
def test_h5_a_figure_without_its_chain_refuses_the_answer(
    client, wide, monkeypatch, table
):
    """No figure of the part is sent without the chain of its own table."""
    _app, store, ledger, _rows = wide
    good = area(client, SPOT)
    assert answered(ask(client, good))["status"] == "OK"
    before = ledger.row_count()
    altered(
        monkeypatch,
        store,
        "public_lineage_for_table",
        lambda rows: [row for row in rows if row["table_name"] != table],
    )
    response = ask(client, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "missing_input"
    assert ledger.row_count() == before


def test_h5_a_municipality_read_twice_refuses_the_answer(client, wide, monkeypatch):
    _app, store, _ledger, _rows = wide
    good = area(client, SPOT)
    altered(monkeypatch, store, "point_here_municipalities", lambda rows: rows * 2)
    response = ask(client, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "duplicate_feature_key"


def test_h7_a_stored_unit_that_is_not_known_refuses_the_answer(
    client, wide, monkeypatch
):
    """An unknown unit is never read as a count of persons."""
    _app, store, _ledger, _rows = wide
    good = area(client, SPOT)
    served = unmounted(wide)
    assert answered(ask(served, good))["status"] == "OK"
    altered(
        monkeypatch,
        store,
        "point_here_census_district",
        lambda rows: [{**row, "unit": "INVENTED-unit"} for row in rows],
    )
    response = ask(served, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "input_type_invalid"


def test_h8_a_source_of_the_part_that_is_not_the_registrys_refuses_the_answer(
    client, wide, monkeypatch
):
    """The credit that a slot of the part sends is checked like the present ones."""
    tool_routes = importlib.import_module("eii_product.api.tools")
    _app, _store, ledger, _rows = wide
    good = area(client, SPOT)
    assert answered(ask(client, good))["status"] == "OK"
    present = tool_routes.point_context

    def other_credit(store, area_id, context, **part):
        result = present(store, area_id, context, **part)
        result.payload["here"]["district"]["sources"][0]["publisher"] = "INVENTED-x"
        return result

    monkeypatch.setattr(tool_routes, "point_context", other_credit)
    before = ledger.row_count()
    response = ask(client, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == before


def test_h8_a_distance_and_a_count_are_bound_to_their_own_metric_alone(client, wide):
    """A typed point enters the distance of a place and nothing else."""
    release = importlib.import_module("eii_product.api.release")
    point_facts = importlib.import_module("eii_product.tools.point_facts")
    app, store, _ledger, _rows = wide
    assert hasattr(point_facts, "place_fact"), "place_fact is not there"
    good = area(client, SPOT)
    mount = app.state.release_mount
    distance = point_facts.place_fact(store, good, "pub_place", "INVENTED-k", 100)
    count = point_facts.place_fact(store, good, "pub_place", None, 3)

    def bound(fact, metric):
        binding = release.Binding(metricKey=metric, qualifiers={})
        return mount.checked([(fact, binding)], whole=True)

    assert bound(distance, "place_straight_distance")
    assert bound(count, "places_in_reach")
    for fact, metric in (
        (distance, "places_in_reach"),
        (count, "place_straight_distance"),
    ):
        with pytest.raises(ValueError, match="chain_refused"):
            bound(fact, metric)


def test_h4_without_the_snapshot_of_the_map_the_places_have_no_coverage(client, wide):
    """The places of the part are those that the map shows, or none."""
    point_here = importlib.import_module("eii_product.tools.point_here")
    app, store, _ledger, _rows = wide
    good = area(client, SPOT)
    context = app.state.area_contexts.for_session(app.state.sessions.shapes(None))
    bare = replace(context, point_snapshot=None, public_points=None)
    mount = app.state.release_mount
    here = point_here.HereContext(mount.plot_index, mount.heights)
    slot = point_context(store, good, bare, here=here).payload["here"]["places"]
    assert (slot["state"], slot["reason"]) == ("no_coverage", "places_snapshot_absent")
    assert slot["items"] == [] and slot["counts"] == [] and slot["fact_ids"] == []
    held = point_context(store, good, bare, here=here).payload["here"]["building"]
    assert held["state"] == "covered" and held["places"] == []


def test_h4_without_the_unproven_positions_no_directory_gives_a_count(client, wide):
    """A count is known only where the unproven rows are known. A part
    that is not told where those rows lie gives no count, never a number of
    the shown rows; the building keeps the row that the map shows."""
    point_here = importlib.import_module("eii_product.tools.point_here")
    app, store, _ledger, _rows = wide
    clear = area(client, CLEAR)
    context = app.state.area_contexts.for_session(app.state.sessions.shapes(None))
    mount = app.state.release_mount
    untold = point_here.HereContext(mount.plot_index, mount.heights)
    slot = point_context(store, clear, context, here=untold).payload["here"]["places"]
    assert (slot["state"], slot["reason"]) == ("no_coverage", "places_snapshot_absent")
    assert slot["items"] == [] and slot["counts"] == [] and slot["fact_ids"] == []
    assert slot["sources"] == []
    good = area(client, SPOT)
    held = point_context(store, good, context, here=untold).payload["here"]["building"]
    assert [place["key"] for place in held["places"]] == [
        "public_places:INVENTED-shop-inside"
    ]
    # Told that this release has none of them, it counts.
    layers = importlib.import_module("eii_product.api.public_layers")
    told = point_here.HereContext(
        mount.plot_index, mount.heights, lambda: layers.unproven_place_points(store)
    )
    slot = point_context(store, clear, context, here=told).payload["here"]["places"]
    assert (slot["state"], slot["reason"]) == ("covered", None)
    assert [count["table"] for count in slot["counts"]] == [
        "pub_place",
        "pub_place_fsq",
    ]


def test_h4_an_identifier_that_both_tables_answer_refuses_the_answer(
    client, wide, monkeypatch
):
    """The map names a place by its identifier alone; two rows of one
    identifier could list a row that the map withholds."""
    _app, store, _ledger, _rows = wide
    good = area(client, SPOT)
    assert answered(ask(client, good))["status"] == "OK"
    altered(
        monkeypatch,
        store,
        "point_here_places_fsq",
        lambda rows: [{**row, "fsq_place_id": "INVENTED-shop-inside"} for row in rows],
    )
    response = ask(client, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "duplicate_feature_key"


def test_h6_no_making_begins_after_the_end_is_asked(wide, monkeypatch):
    plot_index = importlib.import_module("eii_product.tools.plot_index")
    calls = []
    monkeypatch.setattr(plot_index, "build_tables", lambda *args: calls.append(1))
    inputs = wide[0].state.release_mount.plot_index._inputs
    index = plot_index.PlotIndex(*inputs)
    index.stop()
    index.start()
    index.join()
    assert calls == [] and index.ready() is None and index.tables() is None
    again = plot_index.PlotIndex(*inputs)
    again.start()
    again.join()
    assert calls == [1]


def test_a_press_finds_the_area_outlines_prepared(tmp_path, monkeypatch):
    """The large outlines are decoded beside the requests, never by a press,
    and the parcels do not push them out; a broken one is left to the press."""
    from eii_product.tools import plot_index, point_context

    point_context._decoded.cache_clear()
    with world(tmp_path) as held:
        areas = {
            text
            for query in (
                "layer_zone_geometry",
                "layer_district_geometry",
                "point_here_municipalities",
                "point_here_land_prices",
            )
            for text in [
                dict(zip(read.columns, row, strict=True))["geometry"]
                for read in [
                    held[1].fetch(plot_index.PACKAGED.lookup(query), {}),
                ]
                for row in read.rows
            ]
        }
        assert areas
        made = point_context._decoded.cache_info()
        assert made.currsize == len(areas)
        here, _facts = here_of(Client(held[0]), SPOT)
        assert here["municipality"]["state"] == "covered"
        assert point_context._decoded.cache_info().misses == made.misses

    folder, schemas, _digests = held[0].state.release_mount.plot_index._inputs
    del schemas
    broken = [{"geometry": b"SYN"}, {"geometry": None}]
    monkeypatch.setattr(plot_index, "_parquet_rows", lambda *args: broken)
    plot_index.prepare_areas(folder, {"zone": ()}, threading.Event())
    stopped = threading.Event()
    stopped.set()
    monkeypatch.setattr(plot_index, "_stored_text", lambda value: pytest.fail("read"))
    plot_index.prepare_areas(folder, {"zone": ()}, stopped)


def _wkb_ring(ring):
    chunks = [
        struct.pack("<BI", 1, 3),
        struct.pack("<I", 1),
        struct.pack("<I", len(ring)),
    ]
    for longitude, latitude in ring:
        chunks.append(struct.pack("<dd", longitude, latitude))
    return b"".join(chunks)


# Invented neighbouring municipalities. Longitude, latitude.
_MUNI_A_CLEAN = (
    (0.0, 0.0),
    (2.0, 0.0),
    (2.0, 0.8),
    (1.5, 0.8),
    (1.5, 1.2),
    (2.0, 1.2),
    (2.0, 2.0),
    (0.0, 2.0),
    (0.0, 0.0),
)


_MUNI_A_DOUBLED = (
    (0.0, 0.0),
    (2.0, 0.0),
    (2.0, 0.0),
    (2.0, 0.8),
    (1.5, 0.8),
    (1.5, 1.2),
    (2.0, 1.2),
    (2.0, 2.0),
    (0.0, 2.0),
    (0.0, 0.0),
)


_MUNI_B = ((1.5, 0.8), (2.0, 0.8), (2.0, 1.2), (1.5, 1.2), (1.5, 0.8))


_IN_B = (1.0, 1.75)


_IN_A = (1.0, 0.5)


_OTHER = "2"


_LICENCE_B = 7


def _two_municipalities(first):
    def change(tables):
        widened = widen(tables)
        changed = []
        for table in widened:
            rows = list(table.rows)
            if table.name == "municipality":
                first_row = {**rows[0], "geometry": _wkb_ring(first)}
                second = {
                    **rows[0],
                    "municipality_code": _OTHER,
                    "geometry": _wkb_ring(_MUNI_B),
                }
                rows = [first_row, second]
            elif table.name == "pub_licence_active":
                rows = [
                    *rows,
                    {
                        **rows[0],
                        "municipality_code": _OTHER,
                        "activity_code": "invented-act-a",
                        "period": "2025-05",
                        "active_count": _LICENCE_B,
                    },
                ]
            elif table.name == "pub_population_municipality":
                rows = [
                    *rows,
                    {**rows[0], "municipality_code": _OTHER},
                ]
            elif table.name == "pub_building_permits":
                rows = [
                    *rows,
                    {**rows[0], "municipality_code": _OTHER},
                ]
            changed.append(_rows(table, rows))
        return tuple(changed)

    return change


def _municipality_licences(here, facts, code):
    slot = here["municipality"]
    held = [area for area in slot["areas"] if area["key"] == "municipality:" + code]
    assert len(held) == 1
    return value_of(facts, held[0]["licences"]["fact_id"])[0]


def test_t8_a_doubled_corner_does_not_name_the_neighbour(tmp_path):
    """T8: the notch point names only the second municipality."""
    with world(tmp_path, change=_two_municipalities(_MUNI_A_DOUBLED)) as held:
        client = Client(held[0])
        here, facts = here_of(client, _IN_B)
        slot = here["municipality"]
        assert slot["keys"] == ["municipality:" + _OTHER]
        assert "municipality:" + MUNI not in slot["keys"]
        assert _municipality_licences(here, facts, _OTHER) == _LICENCE_B
        here_a, facts_a = here_of(client, _IN_A)
        assert here_a["municipality"]["keys"] == ["municipality:" + MUNI]
        assert _municipality_licences(here_a, facts_a, MUNI) == 42


def test_t8_clean_neighbouring_municipalities(tmp_path):
    """T8 clean outlines: green on the base."""
    with world(tmp_path, change=_two_municipalities(_MUNI_A_CLEAN)) as held:
        client = Client(held[0])
        here, facts = here_of(client, _IN_B)
        slot = here["municipality"]
        assert slot["keys"] == ["municipality:" + _OTHER]
        assert "municipality:" + MUNI not in slot["keys"]
        assert _municipality_licences(here, facts, _OTHER) == _LICENCE_B
        here_a, facts_a = here_of(client, _IN_A)
        assert here_a["municipality"]["keys"] == ["municipality:" + MUNI]
        assert _municipality_licences(here_a, facts_a, MUNI) == 42
