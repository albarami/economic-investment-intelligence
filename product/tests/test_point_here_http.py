"""What the release holds at the pressed spot: the part ``here`` of the point read.

Every district, parcel, zoning polygon, building, place, count and source here
is invented. The second engine of the parity case is a stand-in, so nothing
here is two-store evidence.
"""

import copy
import importlib
import json
import struct
import threading
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

import pytest
from fastapi.encoders import jsonable_encoder
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.public_http_support import Client
from product.tests.test_building_heights_read import released as heights_asset
from product.tests.test_point_context_http import (
    APART,
    CORNER,
    EDGE,
    HOLE,
    ISLAND,
    LAYERS,
    NO_ELECTRICITY,
    NORTH,
    OUTLINES,
    OVERLAP,
    OWN_CORNER,
    UNCOVERED,
    altered,
    answered,
    area,
    ask,
    in_memory,
    one,
    outlined,
    point_parity,
    positions,
    released,
    rewritten,
    second_publisher,
    tables_with,
    unmounted,
    without,
)
from product.tests.test_point_context_http import FAR as AWAY
from product.tests.test_tools_http import CardStore
from public_release_fixture import (
    POINT_MID,
    POINT_OUT,
    POINT_ST_N,
    POINT_ST_S,
    POINT_TIE_N,
    POINT_TIE_S,
    SOURCE_ID,
    ZONE_SOURCE,
    typed_empty_geometry,
)
from shapely.geometry import MultiPolygon, Polygon, box

from eii_core.calc.point_reads import SourceRef, ZoneFeature, multipart_zone_of_point
from eii_core.facts import fact_id
from eii_core.shapes import great_circle_m
from eii_product.api.building_heights import ReleasedBuildingHeights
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
SLOTS = (
    "building",
    "plot",
    "zoning",
    "places",
    "land_price",
    "district",
    "municipality",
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
# The four ends of one published range: the place in its entry and the metric.
RANGE_ENDS = (
    ("low_fact_id", "guide_price_low"),
    ("high_fact_id", "guide_price_high"),
    ("published_low_fact_id", "guide_price_low_published"),
    ("published_high_fact_id", "guide_price_high_published"),
)
PRICE_ENDS = (
    ("fact_id", "guide_price_class"),
    ("published_fact_id", "guide_price_published"),
)
LISTED_LIMIT = 50
LAND = "/api/layers/land_prices"
METHOD_KEYS = {
    "published_figure",
    "licences_added",
    "straight_line_distance",
    "places_in_reach",
    "centres_in_radius",
    "zone_electricity",
}

# Latitude and longitude. SPOT is the point RING of the present tests.
SPOT = (0.515625, 0.140625)
IN_HOLE = (0.515, 0.155)
ON_EDGE = (0.5, 0.12)
SECOND_PART = (0.105, 0.405)
NEIGHBOUR = (0.5, 1.5)
BARE = (1.5, 0.5)
EMPTY = (2.25, 2.25)
FRINGE = (2.75, 0.75)
# Inside the box of the building's outline and outside the outline itself.
NOTCH = (0.5162, 0.1415)
# Beside the building: its reach holds the place outside the outline and the
# twins, and neither the place inside the outline nor the withheld one.
CLEAR = (0.52, 0.141)
# Inside both zoning polygons, and inside the one that is withheld alone.
TWO_ZONINGS, WITHHELD_ONLY = (0.15, 0.47), (0.15, 0.65)
ZONING_W = "fea-cccc" + "7" * 8 + "cccc"
MARKET = (0.2, 1.2)
MUNI = "1"
PLOT_A, PLOT_B, PLOT_M = (
    "fea-aaaaaaaaaaaaaaa1",
    "fea-aaaaaaaaaaaaaaa2",
    "fea-aaaaaaaaaaaaaaa3",
)
ZONING_A = "fea-bbbbbbbbbbbbbbb1"
BUILDING = "SYN-B-0001"
# An outline with a notch: the box of it holds more than it does.
BUILDING_RING = [
    [0.1400, 0.5150],
    [0.1420, 0.5150],
    [0.1420, 0.5158],
    [0.1410, 0.5158],
    [0.1410, 0.5165],
    [0.1400, 0.5165],
    [0.1400, 0.5150],
]
NEAR, FAR = "INVENTED-order-z", "INVENTED-order-a"


def _place(key, lat, lon, context="outside"):
    return {
        "place_id": key,
        "name": key,
        "name_ar": "INVENTED-pub_place-name_ar",
        "category": "invented_kind",
        "lon": Decimal(str(lon)),
        "lat": Decimal(str(lat)),
        "cell": 619055948017172479,
        "source_release": "v-pub_place-source_release",
        "source_provider": "v-pub_place-source_provider",
        "licence": "v-pub_place-licence",
        "confidence": Decimal("0.9000"),
        "merged_ids": None,
        "display_context": context,
        "source_id": SOURCE_ID,
    }


MARKET_ROWS = [
    _place(NEAR, "0.200900", "1.2"),
    _place(FAR, "0.200901", "1.2"),
    *(
        _place(f"INVENTED-stall-{chr(97 + i // 26)}{chr(97 + i % 26)}", lat, "1.2")
        for i, lat in enumerate(
            Decimal("0.20007") + Decimal("0.00005") * i for i in range(49)
        )
    ),
]
PLACES = [
    _place("INVENTED-shop-inside", "0.5152", "0.1415"),
    _place("INVENTED-shop-outside", "0.5160", "0.141009"),
    _place("INVENTED-shop-twin", "0.5170", "0.1402"),
    # Reviewed and left out: the map does not show it, and the counts stand.
    _place("INVENTED-shop-withheld", "0.5153", "0.1405", context="absorbed"),
    *MARKET_ROWS,
]


def _rows(table, rows):
    return replace(table, rows=tuple(rows))


def widen(tables, leave_out=()):
    """The invented release of the present tests with the rows of this answer."""
    boxes = {"a": box(0, 0, 1, 1), "b": box(1, 0, 2, 1), "c": box(0, 1, 1, 2)}
    changed = []
    for table in tables:
        name, rows = table.name, list(table.rows)
        if name in leave_out:
            continue
        if name == "fact_lineage":
            rows = [
                {**row, "source_id": ZONE_SOURCE}
                if row["table_name"] == "pub_place_fsq"
                else row
                for row in rows
                if row["table_name"] not in leave_out
            ]
        elif name == "district":
            rows = [
                {
                    **row,
                    "geometry": boxes.get(
                        row["district_key"][-1], box(2.9, 2.9, 2.95, 2.95)
                    ).wkb,
                }
                for row in rows
            ]
        elif name == "pub_land_price":
            rows = [
                dict(
                    row,
                    geometry=boxes.get(key, box(2.9, 2.9, 2.95, 2.95)).wkb,
                    outline_meets_district=key != "d",
                )
                for row in rows
                if (key := row["district_key"][-1]) != "c"
            ]
            for row in rows:
                if not row["outline_meets_district"]:
                    row["geometry"] = box(2.1, 0, 2.4, 1).wkb
            rows.append({**rows[0], "period": "2024", "guide_price": Decimal("7")})
        elif name == "pub_census_district":
            rows = [
                {**rows[0], "district_key": key, "period": period, "indicator": i}
                | {"value": Decimal(value), "unit": "persons"}
                for key, period, i, value in (
                    ("INVENTED-district-a", "2020", "residents", "1234"),
                    ("INVENTED-district-a", "2010", "residents", "1000"),
                    ("INVENTED-district-a", "2020", "households", "300"),
                )
            ]
        elif name == "pub_census_zone":
            rows = [
                {**rows[0], "zone_code": "INVENTED-zone-b", "period": "2020"}
                | {"indicator": "residents", "value": Decimal("4321")}
                | {"unit": "persons"}
            ]
        elif name == "pub_licence_active":
            rows = [
                {**rows[0], "municipality_code": code, "activity_code": activity}
                | {"period": period, "active_count": count}
                for code, activity, period, count in (
                    (MUNI, "invented-act-a", "2025-05", 15),
                    (MUNI, "invented-act-b", "2025-05", 27),
                    (MUNI, "invented-act-a", "2024-05", 99),
                    ("INVENTED-other", "invented-act-a", "2025-05", 1000),
                )
            ]
        elif name == "pub_building_permits":
            rows = [
                {**rows[0], "period": period, "document_type": document}
                | {"permit_type": permit, "building_type": kind}
                | {"document_count": count}
                for period, document, permit, kind, count in (
                    ("2023-12", "building_permit", "New Building", "all", 180),
                    ("2024-03", "building_permit", "all", "all", 21),
                    ("2024-03", "completion_certificate", "all", "all", 8),
                    ("2024-03", "building_permit", "New Building", "all", 12),
                    ("2024-03", "building_permit", "New Building", "villa", 5),
                    ("2024", "building_permit", "all", "all", 300),
                )
            ]
        elif name == "pub_population_municipality":
            rows = [
                {**rows[0], "municipality_code": MUNI, "period": period}
                | {"indicator": i, "value": Decimal(value), "unit": "persons"}
                for period, i, value in (
                    ("2025", "residents", "5000"),
                    ("2024", "residents", "4000"),
                    ("2025", "employed", "3000"),
                )
            ]
        elif name == "municipality":
            # The municipality ends below the top of the land (FRINGE).
            rows = [{**rows[0], "geometry": box(0, 0, 3, 2.6).wkb}]
        elif name == "pub_parcel":
            holed = Polygon(
                box(0.10, 0.50, 0.20, 0.54).exterior.coords,
                # A hole runs against its outline, as the release stores one.
                [box(0.15, 0.51, 0.16, 0.52).exterior.coords[::-1]],
            )
            parts = MultiPolygon(
                [box(0.30, 0.10, 0.31, 0.11), box(0.40, 0.10, 0.41, 0.11)]
            )
            rows = [
                {**rows[0], "feature_key": key, "area_m2": Decimal(area_m2)}
                | {"geometry": shape.wkb, "end_date": end}
                for key, area_m2, shape, end in (
                    (PLOT_A, "1234.50", holed, None),
                    (PLOT_B, "77.25", box(0.13, 0.51, 0.15, 0.52), date(2026, 3, 4)),
                    (PLOT_M, "9.75", parts, None),
                )
            ]
        elif name == "pub_zoning":
            rows = [
                {**rows[0], "feature_key": ZONING_A, "zoning_code": "INVENTED-code"}
                | {"height_rule": "INVENTED height words", "setback_rule": None}
                | {"geometry": box(0.0, 0.0, 0.5, 1.0).wkb},
                # A key that cannot be shown as a text: the layer withholds it.
                {**rows[0], "feature_key": ZONING_W}
                | {"geometry": box(0.45, 0.10, 0.70, 0.20).wkb},
            ]
        elif name == "pub_place":
            rows = [*rows, *({**rows[0], **place} for place in PLACES)]
        elif name == "pub_place_fsq":
            twin = {**rows[0], "fsq_place_id": "INVENTED-fsq-twin"}
            twin |= {"name": "INVENTED-shop-twin", "lat": Decimal("0.5170")}
            twin |= {"lon": Decimal("0.1402")}
            own = {"source_id": ZONE_SOURCE, "date_closed": None}
            rows = [{**row, **own} for row in (*rows, twin)]
        changed.append(_rows(table, rows))
    return tuple(changed)


def _building(parts):
    feature = parts["table"]["features"][0]
    assert feature["properties"]["building_id"] == BUILDING
    feature["geometry"]["coordinates"] = [BUILDING_RING]


@contextmanager
def world(folder, change=widen, building=True):
    """The widened release, mounted, with its outlines and its index made."""
    with released(folder, change=change) as held:
        mount = held[0].state.release_mount
        if building:
            mount.heights = ReleasedBuildingHeights(
                *heights_asset(folder.parent / (folder.name + "-heights"), _building)
            )
        made(held[0])
        yield held


def made(app):
    """Wait for the index of this application, where the code has one."""
    index = getattr(app.state.release_mount, "plot_index", None)
    if index is not None:
        index.join()
    return index


@pytest.fixture(scope="module")
def wide(tmp_path_factory):
    with world(tmp_path_factory.mktemp("point-here")) as held:
        yield held


@pytest.fixture(scope="module")
def fsq_building(tmp_path_factory):
    """Two cafes at the same spot, and a closed one alone in the next district."""
    from product.tests.test_place_reads import CAFE, EDITION

    def cafes(rows):
        opened = dict(
            rows[0],
            fsq_place_id="INVENTED-open",
            name="INVENTED Open",
            name_ar=None,
            date_closed=None,
            category_ids=CAFE,
            category_labels="INVENTED Cafe",
            source_release=EDITION,
            lat=Decimal(str(SPOT[0])),
            lon=Decimal(str(SPOT[1])),
        )
        closed = dict(
            opened,
            fsq_place_id="INVENTED-closed",
            name="INVENTED Closed",
            date_closed=date(2099, 1, 1),
        )
        former = dict(
            closed,
            fsq_place_id="INVENTED-former",
            name="INVENTED Former",
            date_closed=date(2026, 2, 1),
            lat=Decimal(str(NEIGHBOUR[0])),
            lon=Decimal(str(NEIGHBOUR[1])),
        )
        return [opened, closed, former]

    change = tables_with({"pub_place": lambda rows: [], "pub_place_fsq": cafes})
    folder = tmp_path_factory.mktemp("fsq-building")
    with world(folder, lambda tables: change(widen(tables))) as held:
        yield held


def unreviewed_shop(tables):
    """The same release, in which one row of the first directory is unreviewed."""
    return tuple(
        _rows(
            table,
            (
                {**row, "display_context": None}
                if row["place_id"] == "INVENTED-shop-withheld"
                else row
                for row in table.rows
            ),
        )
        if table.name == "pub_place"
        else table
        for table in widen(tables)
    )


@pytest.fixture
def client(wide):
    return Client(wide[0])


def here_of(client, point, mode="distance", cutoff=500):
    body = answered(ask(client, area(client, point, mode, cutoff)))
    assert body["status"] == "OK"
    assert "here" in body["payload"], "the answer has no part here"
    return body["payload"]["here"], {fact["fact_id"]: fact for fact in body["facts"]}


def value_of(facts, fact_id):
    fact = facts[fact_id]
    return fact["value"], fact["unit"], fact["period"], fact["geography"]


def public(code):
    return {"kind": "public", "public_code": code}


def source_ids(slot):
    return [record["sourceId"] for record in slot["sources"]]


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


def _prices_of_one_year(tables):
    return tuple(
        _rows(table, [row for row in table.rows if row["period"] == "2025"])
        if table.name == "pub_land_price"
        else table
        for table in widen(tables)
    )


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


def _metres(point, row):
    unrounded = great_circle_m(point, (float(row["lat"]), float(row["lon"])))
    shown = Decimal.from_float(unrounded).quantize(
        Decimal("1"), rounding=ROUND_HALF_EVEN
    )
    return unrounded, int(shown)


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


# --- H5: a row that is not the verified release's --------------------------------


def _first(field, value):
    def change(rows):
        assert rows
        return [{**rows[0], field: value}, *rows[1:]]

    return change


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


# --- H7: a release without each table in turn ------------------------------------

WITHOUT = {
    "pub_parcel": ("plot", None, "table_not_released"),
    "pub_zoning": ("zoning", None, "table_not_released"),
    "district": ("district", None, "table_not_released"),
    "pub_land_price": ("land_price", None, "table_not_released"),
    "pub_property_sale": ("district", "sales", "table_not_released"),
    "pub_licence_active": ("municipality", "licences", "table_not_released"),
    "pub_building_permits": ("municipality", "permits", "table_not_released"),
    "pub_population_municipality": ("municipality", "residents", "table_not_released"),
}


def _leave_out(*names):
    def change(tables):
        for name in names:
            del tables[name]
        for table in ("release_manifest", "fact_lineage"):
            tables[table] = [
                row for row in tables[table] if row["table_name"] not in names
            ]

    return change


@pytest.mark.parametrize("table", WITHOUT)
def test_h7_a_release_without_the_table_has_no_coverage_and_no_number(tmp_path, table):
    slot_key, part, reason = WITHOUT[table]
    served, ledger = in_memory(tmp_path, _leave_out(table))
    try:
        here, _facts = here_of(served, SPOT)
    finally:
        ledger.close()
    slot = here[slot_key]
    if part is None:
        assert (slot["state"], slot["reason"]) == ("no_coverage", reason)
        assert slot["keys"] == [] and slot["fact_ids"] == []
        return
    assert slot["areas"]
    for held in slot["areas"]:
        assert (held[part]["state"], held[part]["reason"]) == ("no_coverage", reason)
        assert "fact_id" not in held[part] or held[part]["fact_id"] is None
        assert held[part].get("items", []) == []


def test_h7_a_release_without_the_municipalities_has_no_coverage_of_them():
    """No pin is made on such a release (its land is read of the same table),
    so the slot is asked directly."""
    store = CardStore()
    _leave_out("municipality")(store.tables)
    point_here = importlib.import_module("eii_product.tools.point_here")
    spot = point_here._Spot(point_here.HereContext(None, None), store, "", SPOT)
    slot = spot.municipality()
    assert (slot["state"], slot["reason"]) == ("no_coverage", "table_not_released")
    assert slot["keys"] == [] and slot["fact_ids"] == [] and slot["areas"] == []


def test_h7_a_release_without_both_place_tables_has_no_coverage(tmp_path):
    served, ledger = in_memory(tmp_path, _leave_out("pub_place", "pub_place_fsq"))
    try:
        here, _facts = here_of(served, SPOT)
    finally:
        ledger.close()
    slot = here["places"]
    assert (slot["state"], slot["reason"]) == ("no_coverage", "table_not_released")
    assert slot["items"] == [] and slot["counts"] == [] and slot["fact_ids"] == []


def test_h7_a_release_without_either_census_table_has_no_residents(tmp_path):
    served, ledger = in_memory(
        tmp_path, _leave_out("pub_census_district", "pub_census_zone")
    )
    try:
        here, _facts = here_of(served, SPOT)
    finally:
        ledger.close()
    for held in here["district"]["areas"]:
        assert (held["residents"]["state"], held["residents"]["reason"]) == (
            "no_coverage",
            "table_not_released",
        )
        assert held["residents"]["items"] == []
        assert held["residents"]["geography"] is None


def _no_parcels_and_no_zoning(tables):
    return widen(tables, leave_out=("pub_parcel", "pub_zoning"))


def test_h7_a_mounted_release_without_the_two_tables_has_no_coverage(tmp_path):
    """Its index has nothing to make, and its two slots do not say preparing."""
    with world(tmp_path, change=_no_parcels_and_no_zoning) as held:
        here, _facts = here_of(Client(held[0]), SPOT)
    for key in ("plot", "zoning"):
        assert (here[key]["state"], here[key]["reason"]) == (
            "no_coverage",
            "table_not_released",
        )
    assert here["district"]["state"] == "covered"


def _price_parity(held, *points):
    """Cover both census routes before comparing each requested card."""
    app, store, _ledger, _rows = held
    client = Client(app)
    mount = app.state.release_mount
    layers = importlib.import_module("eii_product.api.public_layers")
    context = importlib.import_module("eii_product.tools.point_here").HereContext(
        mount.plot_index, mount.heights, lambda: layers.unproven_place_points(store)
    )
    payloads = []
    pins = [area(client, pin) for pin in dict.fromkeys((SPOT, NEIGHBOUR, *points))]
    result = point_parity(app, store, pins[0], payloads, context, pins[1:])
    assert result.coverage.passed
    assert [row.status for row in result.results] == ["OK"] * len(pins)
    assert len(payloads) == 2 * len(pins)
    assert all(payloads.count(payload) == 2 for payload in payloads)
    answers = [here_of(client, point) for point in points]
    cards = [json.loads(body)["payload"]["here"] for body in payloads]
    for here, _facts in answers:
        assert cards.count(here) == 2
    return answers


def _published_ranges(tables):
    return tuple(
        _rows(
            table,
            [
                {
                    **row,
                    "guide_price": None,
                    "guide_price_low": Decimal("40"),
                    "guide_price_high": Decimal("60"),
                }
                if row["district_key"] == "INVENTED-district-b"
                or row["use_category"] == "invented_commercial"
                else row
                for row in table.rows
            ]
            + [
                {**row, "period": "2023"}
                for row in table.rows
                if row["district_key"] == "INVENTED-district-b"
            ],
        )
        if table.name == "pub_land_price"
        else table
        for table in widen(tables)
    )


def test_h7_a_published_range_is_never_shown_as_one_price(tmp_path):
    """Decision 0239: a range has two bounds and no single price. The press
    answers, names no price for that use, invents none and gives both ends."""
    with world(tmp_path, change=_published_ranges) as held:
        release_id = held[1].release_id
        mixed, facts = here_of(Client(held[0]), SPOT)
        ranged, beside = here_of(Client(held[0]), NEIGHBOUR)
    assert len(mixed["district"]["areas"]) == 1
    (price,) = mixed["land_price"]["items"]
    assert price["use_category"] == "invented_residential"
    assert value_of(facts, price["fact_id"])[0] == 538.0
    assert len(ranged["district"]["areas"]) == 1
    # No single price for the use of the range, in the newest year or from the
    # older one, and none invented: the part names its two ends and no more.
    assert {k: ranged["land_price"][k] for k in ("state", "reason", "items")} == {
        "state": "covered",
        "reason": None,
        "items": [],
    }
    use = ("invented_commercial", "per_ft2")
    for here, held_facts, letter, spans, values in (
        (mixed, facts, "a", [use, ("invented_range", "per_ft2")], [431, 646, 40, 60]),
        (ranged, beside, "b", [use], [431, 646, 40, 60]),
    ):
        key = "INVENTED-district-" + letter
        part = here["land_price"]
        shown = part.get("ranges", [])
        assert [(e["use_category"], e["price_basis"]) for e in shown] == spans
        ends = _ids(release_id, key, *use, RANGE_ENDS)
        assert {slot: shown[0][slot] for slot, _metric in RANGE_ENDS} == ends
        assert [held_facts[i]["value"] for i in ends.values()] == values
        for period in ("2023", "2024", "2025"):
            single = _ids(release_id, key, *use, PRICE_ENDS, period=period)
            assert not set(single.values()) & set(held_facts)
        named = [
            entry[slot]
            for entries, slots in ((part["items"], PRICE_ENDS), (shown, RANGE_ENDS))
            for entry in entries
            for slot, _metric in slots
        ]
        assert part["fact_ids"] == named and len(set(named)) == len(named)
    assert [
        facts[mixed["land_price"]["ranges"][1][s]]["value"] for s, _ in RANGE_ENDS
    ] == [
        3229,
        4306,
        300,
        400,
    ]


def _price_of_an_unknown_basis(tables):
    return tuple(
        _rows(
            table,
            [
                {**row, "price_basis": "INVENTED-basis"}
                if row["district_key"] == "INVENTED-district-b"
                or row["use_category"] == "invented_commercial"
                else row
                for row in table.rows
            ],
        )
        if table.name == "pub_land_price"
        else table
        for table in widen(tables)
    )


def test_h7_a_price_of_an_unknown_basis_is_withheld_and_the_good_one_stays(tmp_path):
    """As on the land layer: the row is named as withheld, never refused with
    the whole press and never shown under a guessed unit."""
    with world(tmp_path, change=_price_of_an_unknown_basis) as held:
        mixed, facts = here_of(Client(held[0]), SPOT)
        alone, _facts = here_of(Client(held[0]), NEIGHBOUR)
    assert len(mixed["district"]["areas"]) == 1
    (price,) = mixed["land_price"]["items"]
    assert mixed["land_price"]["state"] == "covered"
    assert price["use_category"] == "invented_residential"
    assert value_of(facts, price["fact_id"])[0] == 538.0
    assert mixed["land_price"]["withheld"] == [{"reason_key": "price_basis_unknown"}]
    assert len(alone["district"]["areas"]) == 1
    assert {
        k: alone["land_price"][k] for k in ("state", "reason", "items", "withheld")
    } == {
        "state": "no_coverage",
        "reason": "row_withheld",
        "items": [],
        "withheld": [{"reason_key": "price_basis_unknown"}],
    }
    assert "INVENTED-basis" not in json.dumps([mixed, alone, list(facts.values())])


# --- Both ends of a published range of guide prices (S3-T40) ---------------------

PRICE_KEYS = [
    "state",
    "reason",
    "keys",
    "fact_ids",
    "sources",
    "outlines_disagree",
    "key",
    "name_segments",
    "name_ar",
    "items",
]
ENTRY_KEYS = ["use_category", "price_basis", *(slot for slot, _metric in RANGE_ENDS)]
COMMERCIAL = ("invented_commercial", "per_ft2")
RESIDENTIAL = ("invented_residential", "per_ft2")
# The pin, the district, its single prices and its ranges, in the order of the rows.
RANGED = {
    "a price and a range of another use": (
        SPOT,
        "a",
        [COMMERCIAL, RESIDENTIAL],
        [("invented_range", "per_ft2")],
    ),
    "two ranges": (
        NEIGHBOUR,
        "b",
        [],
        [("invented_commercial", "per_m2"), RESIDENTIAL],
    ),
    "ranges alone": (BARE, "c", [], [COMMERCIAL]),
}


def _span(row, low, high, **more):
    """An invented row of a published range: no single price and two bounds."""
    bounds = {"guide_price_low": low, "guide_price_high": high}
    return {**row, "guide_price": None, **bounds, **more}


def ranged_world(tables):
    """The widened release with two ranges of the newest year in district b,
    one of them per square metre and one whose ends round to one value, an
    older year beside them, and one range alone in district c."""
    changed = []
    for table in widen(tables):
        if table.name == "pub_land_price":
            (one,) = (
                row
                for row in table.rows
                if row["district_key"] == "INVENTED-district-b"
            )
            rows = [row for row in table.rows if row is not one]
            rows += [
                _span(one, Decimal("812.75"), Decimal("990.00"), price_basis="per_m2"),
                _span(
                    one,
                    Decimal("100.00"),
                    Decimal("100.01"),
                    use_category="invented_residential",
                ),
                {**one, "period": "2023", "guide_price": Decimal("9")},
                _span(
                    one,
                    Decimal("5"),
                    Decimal("6"),
                    period="2023",
                    use_category="invented_range",
                ),
                _span(
                    one,
                    Decimal("300.00"),
                    Decimal("400.00"),
                    district_key="INVENTED-district-c",
                    geometry=box(0, 1, 1, 2).wkb,
                ),
            ]
            table = _rows(table, rows)
        changed.append(table)
    return tuple(changed)


def no_range(tables):
    """The widened release without any row of a range."""
    return tuple(
        _rows(table, [row for row in table.rows if row["guide_price"] is not None])
        if table.name == "pub_land_price"
        else table
        for table in widen(tables)
    )


@pytest.fixture(scope="module")
def ranged(tmp_path_factory):
    with world(tmp_path_factory.mktemp("point-ranges"), change=ranged_world) as held:
        yield held


def _ids(release_id, key, use, basis, ends, period="2025"):
    """The identity that the land layer gives each fact of one row, by its place
    in the entry; a published companion stands only beside a conversion."""
    return {
        slot: fact_id(
            release_id=release_id,
            metric_key=metric,
            geography=public("district:" + key),
            period=period,
            qualifiers={"use_category": use, "price_basis": basis},
        )
        if basis == "per_ft2" or "published" not in slot
        else None
        for slot, metric in ends
    }


def _price_part(release_id, letter, singles, spans, sources):
    """The whole part, written out: the single prices, then the ranges."""
    key = "INVENTED-district-" + letter
    items, ranges = (
        [
            {
                "use_category": use,
                "price_basis": basis,
                **_ids(release_id, key, use, basis, ends),
            }
            for use, basis in rows
        ]
        for rows, ends in ((singles, PRICE_ENDS), (spans, RANGE_ENDS))
    )
    name = [{"kind": "plain", "text": key}]
    return {
        "state": "covered",
        "reason": None,
        "keys": ["district:" + key],
        "fact_ids": [
            entry[slot]
            for entries, ends in ((items, PRICE_ENDS), (ranges, RANGE_ENDS))
            for entry in entries
            for slot, _metric in ends
            if entry[slot] is not None
        ],
        "sources": sources,
        "outlines_disagree": [],
        "key": "district:" + key,
        "name_segments": name,
        "name_ar": name,
        "items": items,
        **({"ranges": ranges} if ranges else {}),
    }


def _record(here):
    """The registry record of the invented source, as the other slots send it."""
    found = [
        record
        for key in SLOTS
        if key != "land_price"
        for record in here[key]["sources"]
        if record["sourceId"] == SOURCE_ID
    ]
    assert found and all(record == found[0] for record in found)
    return [found[0]]


@pytest.mark.parametrize("case", RANGED)
def test_h7_the_part_carries_each_range_of_the_newest_year(ranged, case):
    """The whole part, field by field: covered, no reason, each range with its
    two ends and the published ones beside a conversion, its identifiers after
    those of the single prices and its source credited."""
    point, letter, singles, spans = RANGED[case]
    release_id = ranged[1].release_id
    # What the tool makes, before any comparison with the verified files.
    here, _facts = here_of(unmounted(ranged), point)
    part = here["land_price"]
    expected = _price_part(release_id, letter, singles, spans, _record(here))
    assert (part["state"], part["reason"]) == ("covered", None)
    shown = part.get("ranges", [])
    assert [list(entry) for entry in shown] == [ENTRY_KEYS] * len(spans)
    assert shown == expected["ranges"]
    assert part["items"] == expected["items"]
    assert part["fact_ids"] == expected["fact_ids"]
    assert len(part["fact_ids"]) == len(set(part["fact_ids"]))
    assert source_ids(part) == [SOURCE_ID]
    assert part == expected
    assert list(part) == [*PRICE_KEYS, "ranges"]
    # The mounted release sends the same part, after its comparison.
    served, facts = here_of(Client(ranged[0]), point)
    assert served["land_price"] == expected
    assert set(expected["fact_ids"]) <= set(facts)


def newest_ranges(tables):
    """The same release with the rows of its newest year alone: the land layer
    draws a release of one year, as in the present case of the map and the spot."""
    return tuple(
        _rows(table, [row for row in table.rows if row["period"] == "2025"])
        if table.name == "pub_land_price"
        else table
        for table in ranged_world(tables)
    )


def test_h7_a_range_at_the_spot_is_the_range_of_the_map(tmp_path):
    """One release, the two real routes: each end has one identity, value,
    unit, year, place, words, caveats and source chain on the map and at the
    spot, and so has each single price."""
    with world(tmp_path, change=newest_ranges) as held:
        visitor = Client(held[0])
        layer = answered(visitor.get(LAND))
        answers = {case: here_of(visitor, RANGED[case][0]) for case in RANGED}
    on_map = {fact["fact_id"]: fact for fact in layer["facts"]}
    compared = 0
    for case, (here, facts) in answers.items():
        _point, letter, singles, spans = RANGED[case]
        code = "district:INVENTED-district-" + letter
        states = {
            state["use_category"]: state
            for zone in layer["payload"]["layers"][0]["not_ranked"]
            if zone.get("district_code") == code
            for state in zone["use_states"]
            if state["reason_key"] == "range_published"
        }
        shown = here["land_price"].get("ranges", [])
        assert [(e["use_category"], e["price_basis"]) for e in shown] == spans, case
        assert sorted(states) == sorted(use for use, _basis in spans)
        for entry in shown:
            state = states[entry["use_category"]]
            assert entry["price_basis"] == state["price_basis"]
            for slot, _metric in RANGE_ENDS:
                assert entry[slot] == state.get(slot)
                if entry[slot] is not None:
                    assert facts[entry[slot]] == on_map[entry[slot]], (case, slot)
                    compared += 1
        items = here["land_price"]["items"]
        assert [(i["use_category"], i["price_basis"]) for i in items] == singles
        for item in items:
            for slot, _metric in PRICE_ENDS:
                assert facts[item[slot]] == on_map[item[slot]]
    assert compared == 4 + 2 + 4 + 4


def test_h7_a_range_keeps_its_published_unit_beside_the_conversion(ranged):
    """Published per square metre: two facts and two nulls. Published per
    square foot: four facts, and the published ones are not rounded."""
    here, facts = here_of(Client(ranged[0]), NEIGHBOUR)
    shown = here["land_price"].get("ranges", [])
    assert [entry["price_basis"] for entry in shown] == ["per_m2", "per_ft2"]
    metre, foot = shown
    place = public("district:INVENTED-district-b")
    assert [
        metre[slot] and value_of(facts, metre[slot]) for slot, _metric in RANGE_ENDS
    ] == [
        (812.75, "qar_per_m2", "2025", place),
        (990.0, "qar_per_m2", "2025", place),
        None,
        None,
    ]
    assert [value_of(facts, foot[slot]) for slot, _metric in RANGE_ENDS] == [
        (1076.0, "qar_per_m2", "2025", place),
        (1076.0, "qar_per_m2", "2025", place),
        (100.0, "qar_per_ft2", "2025", place),
        (100.01, "qar_per_ft2", "2025", place),
    ]
    assert len({foot[slot] for slot, _metric in RANGE_ENDS}) == 4
    labels_ar = ("الحدّ الأدنى للسعر الاسترشادي", "الحدّ الأعلى للسعر الاسترشادي")
    assert [
        (facts[row["low_fact_id"]]["label_ar"], facts[row["high_fact_id"]]["label_ar"])
        for row in (metre, foot)
    ] == [labels_ar, labels_ar]
    words = [
        (facts[entry[slot]]["label_en"], facts[entry[slot]]["caveat_keys"])
        for entry in (metre, foot)
        for slot, _metric in RANGE_ENDS
        if entry[slot] is not None
    ]
    assert words == [
        ("Lower guide price", []),
        ("Upper guide price", []),
        ("Lower guide price", ["calculated"]),
        ("Upper guide price", ["calculated"]),
        ("Published layer value", []),
        ("Published layer value", []),
    ]


def test_h7_a_release_without_a_range_answers_as_before(tmp_path):
    """The counter-case: without a range the part has the fields and the bytes
    that it had before the ranges, and no field of them in any state."""
    with world(tmp_path, change=no_range) as held:
        visitor = Client(held[0])
        release_id = held[1].release_id
        sent = {
            point: ask(visitor, area(visitor, point))
            for point in (SPOT, NEIGHBOUR, BARE)
        }
    for response in sent.values():
        assert response.status_code == 200
        assert '"ranges"' not in response.text
    here = sent[SPOT].json()["payload"]["here"]
    expected = _price_part(
        release_id, "a", [COMMERCIAL, RESIDENTIAL], [], _record(here)
    )
    assert here["land_price"] == expected
    assert list(here["land_price"]) == PRICE_KEYS
    written = json.dumps(expected, ensure_ascii=False, separators=(",", ":"))
    assert '"land_price":' + written + ',"district":' in sent[SPOT].text
    bare = sent[BARE].json()["payload"]["here"]["land_price"]
    assert bare == {
        "state": "none_here",
        "reason": "no_price_outline_here",
        "keys": [],
        "fact_ids": [],
        "sources": [],
        "outlines_disagree": [],
        "items": [],
    }
    (only,) = sent[NEIGHBOUR].json()["payload"]["here"]["land_price"]["items"]
    assert only == {
        "use_category": "invented_commercial",
        "price_basis": "per_ft2",
        **_ids(release_id, "INVENTED-district-b", *COMMERCIAL, PRICE_ENDS),
    }


# One fault of one range row: the fields that make it, and the closed reason.
GOOD_SPAN = {
    "guide_price": None,
    "guide_price_low": Decimal("7000"),
    "guide_price_high": Decimal("9000"),
    "price_basis": "per_ft2",
}
SPAN_FAULTS = {
    "single with both ends": (
        {"guide_price": Decimal("8000")},
        "guide_price_form_invalid",
    ),
    "single with low end": (
        {"guide_price": Decimal("8000"), "guide_price_high": None},
        "guide_price_form_invalid",
    ),
    "single with high end": (
        {"guide_price": Decimal("8000"), "guide_price_low": None},
        "guide_price_form_invalid",
    ),
    "basis unknown": ({"price_basis": "INVENTED-basis"}, "price_basis_unknown"),
    "low end missing": ({"guide_price_low": None}, "guide_price_form_invalid"),
    "high end missing": ({"guide_price_high": None}, "guide_price_form_invalid"),
    "both ends missing": (
        {"guide_price_low": None, "guide_price_high": None},
        "guide_price_form_invalid",
    ),
    "low end nought": ({"guide_price_low": Decimal("0")}, "guide_price_form_invalid"),
    "low end below nought": (
        {"guide_price_low": Decimal("-7000")},
        "guide_price_form_invalid",
    ),
    "both ends below nought": (
        {"guide_price_low": Decimal("-9000"), "guide_price_high": Decimal("-7000")},
        "guide_price_form_invalid",
    ),
    "ends not in order": (
        {"guide_price_low": Decimal("9000"), "guide_price_high": Decimal("7000")},
        "guide_price_form_invalid",
    ),
    "ends equal": ({"guide_price_high": Decimal("7000")}, "guide_price_form_invalid"),
}


def _faulty(fault):
    """The invented ground with one faulty range row alone in district f, and
    the same row beside the good prices and the good range of district a."""

    def change(tables):
        _ground(tables)
        rows = tables["pub_land_price"]
        (alone,) = (row for row in rows if row["district_key"][-1] == "f")
        alone.update(GOOD_SPAN | SPAN_FAULTS[fault][0])
        (good,) = (row for row in rows if row["use_category"] == "invented_range")
        assert good["district_key"] == "INVENTED-district-a"
        beside = {**good, **GOOD_SPAN, **SPAN_FAULTS[fault][0]}
        rows.append({**beside, "use_category": "invented_faulty"})

    return change


def _no_figure_of(release_id, key, use, facts):
    """No fact of this row under any of the six metrics of a price or a range."""
    for basis in ("per_ft2", "per_m2", "INVENTED-basis"):
        for ends in (PRICE_ENDS, RANGE_ENDS):
            made = {
                fact_id(
                    release_id=release_id,
                    metric_key=metric,
                    geography=public("district:" + key),
                    period="2025",
                    qualifiers={"use_category": use, "price_basis": basis},
                )
                for _slot, metric in ends
            }
            assert not made & set(facts)


@pytest.mark.parametrize("fault", SPAN_FAULTS)
def test_h7_a_range_that_cannot_be_read_is_withheld_whole(tmp_path, fault):
    """Never one end alone and never a guess: the row gives no figure and one
    closed reason, and the good price and the good range beside it stay."""
    reason = SPAN_FAULTS[fault][1]
    client, ledger = in_memory(tmp_path, _faulty(fault))
    try:
        alone, lone_facts = here_of(client, (0.4, 2.2))
        beside, facts = here_of(client, SPOT)
        release_id = next(iter(facts.values()))["release_id"]
    finally:
        ledger.close()
    part = alone["land_price"]
    assert part["key"] == "district:INVENTED-district-f"
    assert {k: v for k, v in part.items() if k in ("state", "reason", "items")} == {
        "state": "no_coverage",
        "reason": "row_withheld",
        "items": [],
    }
    assert part.get("withheld") == [{"reason_key": reason}]
    assert "ranges" not in part and part["fact_ids"] == [] and part["sources"] == []
    _no_figure_of(release_id, "INVENTED-district-f", "invented_commercial", lone_facts)
    part = beside["land_price"]
    expected = _price_part(
        release_id,
        "a",
        [COMMERCIAL, RESIDENTIAL],
        [("invented_range", "per_ft2")],
        _record(beside),
    )
    assert part.get("withheld") == [{"reason_key": reason}]
    assert part == {**expected, "withheld": [{"reason_key": reason}]}
    assert list(part) == [*PRICE_KEYS, "ranges", "withheld"]
    assert [facts[i]["value"] for i in part["fact_ids"]] == [
        11,
        1,
        538,
        50,
        3229,
        4306,
        300,
        400,
    ]
    _no_figure_of(release_id, "INVENTED-district-a", "invented_faulty", facts)
    assert "INVENTED-basis" not in json.dumps([alone, beside, list(facts.values())])


@pytest.fixture(scope="module")
def cards():
    return CardStore()


_BOUND = st.one_of(
    st.none(),
    st.decimals(min_value=Decimal("-5"), max_value=Decimal("5000"), places=2),
)


@settings(max_examples=200, deadline=None)
@given(low=_BOUND, high=_BOUND, basis=st.sampled_from(["per_ft2", "per_m2"]))
def test_h7_the_shown_low_end_is_never_above_the_shown_high_end(
    cards, low, high, basis
):
    """Invented pairs of bounds: a pair above nought and in order is shown with
    both ends, the low one never above the high one after the conversion; every
    other pair gives no figure at all."""
    point_here = importlib.import_module("eii_product.tools.point_here")
    spot = point_here._Spot(
        point_here.HereContext(None, None), cards, "INVENTED-press", (0.0, 0.0)
    )
    row = _span(cards.tables["pub_land_price"][0], low, high, price_basis=basis)
    part = spot._prices(row["district_key"], [row], set())
    facts = spot.read.facts
    shown = part.get("ranges", [])
    good = low is not None and high is not None and 0 < low < high
    assert len(shown) == (1 if good else 0)
    assert part["items"] == []
    if not good:
        assert not facts and part["state"] == "no_coverage"
        assert part["withheld"] == [{"reason_key": "guide_price_form_invalid"}]
        return
    (entry,) = shown
    assert part["state"] == "covered" and "withheld" not in part
    assert facts[entry["low_fact_id"]].value <= facts[entry["high_fact_id"]].value
    converted = basis == "per_ft2"
    assert len(facts) == (4 if converted else 2)
    if converted:
        published = [
            facts[entry["published_" + end + "_fact_id"]].value
            for end in ("low", "high")
        ]
        assert published == [low, high]
    else:
        assert entry["published_low_fact_id"] is entry["published_high_fact_id"] is None
        assert [facts[entry[s]].value for s in ("low_fact_id", "high_fact_id")] == [
            low,
            high,
        ]


def test_h7_only_the_newest_year_is_answered(ranged):
    """An older year holds a single price and a range: neither is answered,
    beside the two ranges of the newest year."""
    release_id = ranged[1].release_id
    here, facts = here_of(Client(ranged[0]), NEIGHBOUR)
    part = here["land_price"]
    shown = part.get("ranges", [])
    assert [entry["use_category"] for entry in shown] == [
        "invented_commercial",
        "invented_residential",
    ]
    assert part["items"] == []
    assert len(part["fact_ids"]) == 6
    assert {facts[identifier]["period"] for identifier in part["fact_ids"]} == {"2025"}
    key = "INVENTED-district-b"
    older = {
        *_ids(release_id, key, *COMMERCIAL, PRICE_ENDS, period="2023").values(),
        *_ids(
            release_id, key, "invented_range", "per_ft2", RANGE_ENDS, period="2023"
        ).values(),
    }
    assert len(older) == 6 and not older & set(facts)
    assert "2023" not in {fact["period"] for fact in facts.values()}


def test_h8_each_end_of_a_range_opens_for_its_visitor_alone(ranged):
    """The chain of each of the four facts of a range opens for the seat that
    was answered it, under its own metric, and for no other seat."""
    app = ranged[0]
    visitor, other = Client(app), Client(app)
    here, facts = here_of(visitor, SPOT)
    shown = here["land_price"].get("ranges", [])
    assert len(shown) == 1
    (entry,) = shown
    elsewhere = answered(ask(other, area(other, NEIGHBOUR)))
    own = {fact["fact_id"] for fact in elsewhere["facts"]}
    for slot, metric in RANGE_ENDS:
        identifier = entry[slot]
        assert identifier not in own
        path = "/api/facts/" + identifier + "/lineage"
        chain = answered(visitor.get(path))
        assert chain["fact_id"] == identifier
        assert chain["binding"]["metricKey"] == metric
        assert chain["binding"]["qualifiers"] == {}
        assert chain["lineage"]["lineageId"] == facts[identifier]["lineage_ref"]
        assert chain["lineage"]["tableName"] == "pub_land_price"
        assert [source["sourceId"] for source in chain["sources"]] == [SOURCE_ID]
        assert chain["method_key"] in METHOD_KEYS
        for stranger in (other, Client(app)):
            response = stranger.get(path)
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "NOT_FOUND"


def test_h8_each_end_of_a_range_is_bound_to_its_own_metric(ranged):
    """Four facts of one range and four metrics, also where both ends give one
    rounded value; a range per square metre has two."""
    point_bind = importlib.import_module("eii_product.api.point_bind")
    here, facts = here_of(Client(ranged[0]), NEIGHBOUR)
    place = {"kind": "area_shape", "area_id": "INVENTED"}
    slots = point_bind.here_slots(here, place)
    placed = {slot.fact_id: slot.metric for slot in slots}
    assert len(placed) == len(slots)
    shown = here["land_price"].get("ranges", [])
    assert [entry["price_basis"] for entry in shown] == ["per_m2", "per_ft2"]
    metre, foot = shown
    assert (
        facts[foot["low_fact_id"]]["value"]
        == facts[foot["high_fact_id"]]["value"]
        == 1076
    )
    assert [placed.get(foot[slot]) for slot, _metric in RANGE_ENDS] == [
        metric for _slot, metric in RANGE_ENDS
    ]
    assert [placed.get(metre[slot]) for slot, _metric in RANGE_ENDS[:2]] == [
        "guide_price_low",
        "guide_price_high",
    ]
    assert None not in placed
    assert set(here["land_price"]["fact_ids"]) <= set(placed)
    assert {placed[i] for i in here["land_price"]["fact_ids"]} == {
        metric for _slot, metric in RANGE_ENDS
    }


def _other_end(fault, result, foreign, release_id):
    """The answer of the real tool with one end of a range that is not its own:
    whole in itself, so that only the verified files can tell."""
    part = result.payload["here"]["land_price"]
    metre, foot = part["ranges"]
    facts = {fact.fact_id: fact for fact in result.facts}
    low = facts[foot["low_fact_id"]]
    if fault == "changed":
        facts[low.fact_id] = low.model_copy(update={"value": low.value + 1})
    elif fault == "exchanged":
        foot["low_fact_id"], foot["high_fact_id"] = (
            foot["high_fact_id"],
            foot["low_fact_id"],
        )
    elif fault == "missing":
        del facts[foot["published_high_fact_id"]]
        foot["published_high_fact_id"] = None
    elif fault == "entry missing":
        for slot, _metric in RANGE_ENDS:
            del facts[foot[slot]]
        part["ranges"] = [metre]
    elif fault == "other order":
        part["ranges"] = [foot, metre]
    elif fault == "other use":
        metre["use_category"], foot["use_category"] = (
            foot["use_category"],
            metre["use_category"],
        )
    else:
        if fault == "other district":
            entry = foreign.payload["here"]["land_price"]["ranges"][0]
            other = next(f for f in foreign.facts if f.fact_id == entry["low_fact_id"])
        else:
            use, metric, period = {
                "added": ("invented_commercial", "guide_price_low_published", "2025"),
                "other year": ("invented_residential", "guide_price_low", "2023"),
            }[fault]
            identity = fact_id(
                release_id=release_id,
                metric_key=metric,
                geography=low.geography,
                period=period,
                qualifiers={"use_category": use, "price_basis": "per_ft2"},
            )
            other = low.model_copy(update={"fact_id": identity, "period": period})
        facts[other.fact_id] = other
        if fault == "added":
            metre["published_low_fact_id"] = other.fact_id
        else:
            del facts[low.fact_id]
            foot["low_fact_id"] = other.fact_id
    part["fact_ids"] = [
        entry[slot]
        for entry in part["ranges"]
        for slot, _metric in RANGE_ENDS
        if entry[slot] is not None
    ]
    return replace(result, facts=tuple(facts.values()))


@pytest.mark.parametrize(
    "fault",
    [
        "changed",
        "exchanged",
        "missing",
        "added",
        "other district",
        "other use",
        "other year",
        "entry missing",
        "other order",
    ],
)
def test_h8_a_range_that_is_not_the_verified_one_is_refused(ranged, monkeypatch, fault):
    """The binding builds the ranges again from the verified files: an end that
    is changed, exchanged, missing, added or of another district, use or year
    refuses the whole answer, and nothing of it is kept."""
    routes = importlib.import_module("eii_product.api.tools")
    real = routes.point_context
    app, store, ledger, _rows = ranged
    client = Client(app)
    pin, other = area(client, NEIGHBOUR), area(client, BARE)
    honest = answered(ask(client, pin))
    shown = honest["payload"]["here"]["land_price"].get("ranges", [])
    assert [entry["price_basis"] for entry in shown] == ["per_m2", "per_ft2"]
    before = ledger.row_count()

    def planted(reads, area_id, context, **part):
        result = real(reads, area_id, context, **part)
        foreign = real(reads, other, context, **part)
        return _other_end(fault, result, foreign, store.release_id)

    monkeypatch.setattr(routes, "point_context", planted)
    response = ask(client, pin)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == before


@pytest.mark.parametrize(
    "fault",
    ["foreign end", "changed before", "changed behind", "equal before", "equal behind"],
)
def test_h8_an_end_that_no_entry_names_or_that_stands_twice_is_refused(
    ranged, monkeypatch, fault
):
    """The payload stays untouched and the facts alone change: the true low end of
    the range of another district, or a second copy of a true end, before or behind
    it. The whole answer is refused and nothing of it is counted."""
    routes = importlib.import_module("eii_product.api.tools")
    real = routes.point_context
    app, _store, ledger, _rows = ranged
    client = Client(app)
    pin, other = area(client, NEIGHBOUR), area(client, BARE)
    honest = answered(ask(client, pin))
    assert len(honest["payload"]["here"]["land_price"].get("ranges", [])) == 2
    before = ledger.row_count()

    def planted(reads, area_id, context, **part):
        result = real(reads, area_id, context, **part)
        source = result
        if fault == "foreign end":
            source = real(reads, other, context, **part)
        entry = source.payload["here"]["land_price"]["ranges"][0]
        end = next(f for f in source.facts if f.fact_id == entry["low_fact_id"])
        if fault == "foreign end":
            assert end.fact_id not in {f.fact_id for f in result.facts}
            return replace(result, facts=(*result.facts, end))
        if fault.startswith("changed"):
            end = end.model_copy(update={"value": end.value + 1})
        if fault.endswith("before"):
            return replace(result, facts=(end, *result.facts))
        return replace(result, facts=(*result.facts, end))

    monkeypatch.setattr(routes, "point_context", planted)
    response = ask(client, pin)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == before


def test_h5_a_range_without_its_chain_refuses_the_answer(ranged, monkeypatch):
    """A district with a range alone: without the chain of the price table the
    press refuses, as it does for a single price, and sends no end."""
    _app, store, ledger, _rows = ranged
    client = Client(ranged[0])
    good = area(client, BARE)
    honest = answered(ask(client, good))["payload"]["here"]["land_price"]
    assert honest["items"] == [] and len(honest.get("ranges", [])) == 1
    before = ledger.row_count()
    altered(
        monkeypatch,
        store,
        "public_lineage_for_table",
        lambda rows: [row for row in rows if row["table_name"] != "pub_land_price"],
    )
    response = ask(client, good)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "missing_input"
    assert ledger.row_count() == before


def test_h8_the_store_and_its_stand_in_give_the_same_ranges(ranged):
    """Compare the embedded store and its stand-in for a price with a range,
    two ranges, and a range alone."""
    answers = _price_parity(ranged, SPOT, NEIGHBOUR, BARE)
    assert [len(here["land_price"].get("ranges", [])) for here, _facts in answers] == [
        1,
        2,
        1,
    ]
    for here, facts in answers:
        assert set(here["land_price"]["fact_ids"]) <= set(facts)


def test_h8_no_text_of_a_refused_range_holds_the_position(
    ranged, monkeypatch, capfd, caplog
):
    """A refused range and a withheld one say nothing of the pressed spot."""
    _app, store, ledger, _rows = ranged
    client = Client(ranged[0])
    good = area(client, BARE)
    honest = answered(ask(client, good))["payload"]["here"]["land_price"]
    assert len(honest.get("ranges", [])) == 1
    altered(
        monkeypatch,
        store,
        "point_here_land_prices",
        lambda rows: [
            {**row, "guide_price_high": None}
            if row["district_key"] == "INVENTED-district-c"
            else row
            for row in rows
        ],
    )
    made = here_of(unmounted(ranged), BARE)[0]["land_price"]
    assert made.get("withheld") == [{"reason_key": "guide_price_form_invalid"}]
    refusal = ask(client, good)
    assert refusal.status_code == 500
    assert refusal.json()["error"]["message_key"] == "chain_refused"
    out, err = capfd.readouterr()
    texts = [
        refusal.text,
        json.dumps(made),
        out,
        err,
        caplog.text,
        json.dumps(ledger.rows()[-3:], default=str),
    ]
    for text in texts:
        for position in positions(good, BARE):
            assert position not in text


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


def _ground(tables):
    """Invented ground. B's price is far away on C. A shifts onto B."""
    outlines = {
        "a": box(0, 0, 1.2, 1),
        "b": box(0, 1, 1, 1.3),
        "d": box(1.2, 0, 1.6, 1),
        "e": box(1.5, 0, 1.7, 1),
        "f": box(2.1, 0, 2.4, 1),
        "g": box(1, 1, 1.00001, 2),
    }
    districts = dict(
        outlines,
        a=box(0, 0, 1, 1),
        b=box(1, 0, 2, 1),
        c=box(0, 1, 1, 2),
        f=box(2.4, 0, 2.6, 1),
        g=box(1.000005, 1, 1.5, 2),
    )
    for row in tables["district"]:
        key = row["district_key"][-1]
        row["geometry"] = districts.get(key, box(2.8, 2.8, 2.9, 2.9)).wkb
    rows = []
    for row in tables["pub_land_price"]:
        key = row["district_key"][-1]
        if key not in outlines:
            continue
        row = dict(row, geometry=outlines[key].wkb, outline_meets_district=key != "b")
        if key == "f":
            row.update(
                guide_price=None,
                guide_price_low=Decimal("4"),
                guide_price_high=Decimal("8"),
            )
        rows.append(row)
    tables["pub_land_price"] = rows


_PRICE_GROUND = [
    (SPOT, "a", "a", None, 2, 1),
    ((0.4, 1.1), "a", "b", None, 2, 1),
    ((1.7, 1.000002), "g", None, None, 1, 0),
    ((1.1, 0.5), "b", "c", None, 1, 0),
    ((0.4, 1.9), None, "b", "no_price_outline_here", 0, 0),
    ((0.4, 1.2), None, "b", "price_outlines_meet", 0, 0),
    ((0.4, 1.55), None, "b", "price_outlines_meet", 0, 0),
    (BARE, None, "c", "no_price_outline_here", 0, 0),
    (EMPTY, None, None, "no_price_outline_here", 0, 0),
    # A range alone: both of its ends, no single price and no reason.
    ((0.4, 2.2), "f", None, None, 0, 1),
]


@pytest.mark.parametrize(
    "point,own,old,reason,count,spans",
    _PRICE_GROUND,
    ids=[
        "same",
        "shift",
        "sliver",
        "far",
        "old",
        "edge",
        "overlap",
        "inside",
        "outside",
        "range",
    ],
)
def test_price_ground(tmp_path, point, own, old, reason, count, spans):
    client, ledger = in_memory(tmp_path, _ground)
    try:
        here, facts = here_of(client, point)
    finally:
        ledger.close()
    assert "land_price" in here
    price = here["land_price"]
    assert price["reason"] == reason
    assert len(price["items"]) == count
    assert len(price.get("ranges", [])) == spans
    assert ("ranges" in price) == bool(spans)
    if own:
        key = "district:INVENTED-district-" + own
        assert price["key"] == key
        assert price["name_segments"] == [{"kind": "plain", "text": key.split(":")[1]}]
        for item in price["items"]:
            assert facts[item["fact_id"]]["geography"] == public(key)
        for entry in price.get("ranges", []):
            for slot, _metric in RANGE_ENDS:
                assert facts[entry[slot]]["geography"] == public(key)
        assert len(price["fact_ids"]) == 2 * count + 4 * spans
    else:
        assert not price["fact_ids"]
    assert [item["key"] for item in price["outlines_disagree"]] == (
        ["district:INVENTED-district-b"] if old == "b" or own == "b" else []
    )
    for held in here["district"]["areas"]:
        assert "prices" not in held
        for sale in held["sales"]["items"]:
            assert facts[sale["median_fact_id"]]["geography"] == public(held["key"])
    if old == "b":
        assert len(here["district"]["areas"][0]["sales"]["items"]) == 2


@pytest.mark.parametrize("fault", ["price", "list", "outline"])
def test_verified_price_ground(wide, client, monkeypatch, fault):
    routes = importlib.import_module("eii_product.api.tools")
    real = routes.point_context
    pin = area(client, (0.4, 2.2) if fault == "list" else SPOT)
    other = area(client, NEIGHBOUR)
    if fault == "outline":
        altered(
            monkeypatch,
            wide[1],
            "point_here_land_prices",
            _first("geometry", box(2, 2, 3, 3).wkb_hex),
        )
    else:

        def planted(store, area_id, context, **part):
            result = real(store, area_id, context, **part)
            here = result.payload["here"]
            if fault == "price":
                foreign = real(store, other, context, **part).payload["here"]
                here["land_price"] = foreign["land_price"]
            else:
                here["land_price"]["outlines_disagree"] = []
            return result

        monkeypatch.setattr(routes, "point_context", planted)
    response = ask(client, pin)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"


# The uses as their publisher writes them. A database that sorts by language
# puts the prices of all homes before those of villas; character codes do not.
_USES = {
    "invented_residential": "ResidentialPrices",
    "invented_commercial": "ResidentialPriceVillas",
}


def _homes(tables):
    """The price outline of the first district reaches over the spot BARE, whose
    own district has no price."""
    reach = box(0, 0, 1, 1.6).wkb
    return tuple(
        _rows(
            table,
            (
                {**row, "use_category": _USES.get(row["use_category"], "Other")}
                | ({"geometry": reach} if row["district_key"][-1] == "a" else {})
                for row in table.rows
            ),
        )
        if table.name == "pub_land_price"
        else table
        for table in widen(tables)
    )


@pytest.fixture(scope="module")
def homes(tmp_path_factory):
    with world(tmp_path_factory.mktemp("point-order"), change=_homes) as held:
        yield held


def _by_language(rows):
    return sorted(
        rows,
        key=lambda row: (
            row["district_key"].casefold(),
            row["use_category"].casefold(),
            row["period"],
        ),
    )


_ORDERS = {
    "character codes": lambda rows: sorted(
        rows, key=lambda row: (row["district_key"], row["use_category"], row["period"])
    ),
    "language": _by_language,
    "reversed": lambda rows: rows[::-1],
}


@pytest.mark.parametrize("point", [SPOT, BARE], ids=["own price", "neighbour's"])
def test_the_land_card_is_the_same_in_every_order_of_the_store(
    homes, monkeypatch, point
):
    """The order in which a store hands over the prices changes no byte of the
    answer, and the check of the answer refuses none of these orders."""
    visitor = Client(homes[0])
    pin = area(visitor, point)
    bodies = []
    for order in _ORDERS.values():
        with monkeypatch.context() as patched:
            altered(patched, homes[1], "point_here_land_prices", order)
            response = ask(visitor, pin)
        assert response.status_code == 200, response.json()["error"]
        bodies.append(response.json())
    prices = [body["payload"]["here"]["land_price"] for body in bodies]
    assert prices[0]["key"] == "district:INVENTED-district-a"
    assert [item["use_category"] for item in prices[0]["items"]] == [
        "ResidentialPriceVillas",
        "ResidentialPrices",
    ]
    assert prices[1] == prices[0] and prices[2] == prices[0]
    assert bodies[1]["facts"] == bodies[0]["facts"] == bodies[2]["facts"]


@pytest.mark.parametrize("order", _ORDERS)
@pytest.mark.parametrize("fault", ["row", "fact", "items"])
def test_a_changed_price_is_refused_in_every_order(homes, monkeypatch, order, fault):
    """No order hides a changed row, a changed figure or a card whose lines
    stand in another order than the checked one."""
    routes = importlib.import_module("eii_product.api.tools")
    real = routes.point_context
    visitor = Client(homes[0])
    pin = area(visitor, SPOT)
    change = _ORDERS[order]

    def rows(found):
        found = change(found)
        if fault == "row":
            place = next(
                n
                for n, row in enumerate(found)
                if row["district_key"] == "INVENTED-district-a"
                and row["period"] == "2025"
                and row["guide_price"] is not None
            )
            found[place] = {**found[place], "guide_price": Decimal("3")}
        return found

    def planted(*args, **part):
        result = real(*args, **part)
        price = result.payload["here"]["land_price"]
        if fault == "items":
            price["items"].reverse()
        elif fault == "fact":
            wrong = price["items"][0]["fact_id"]
            result = replace(
                result,
                facts=tuple(
                    fact.model_copy(update={"value": fact.value + 1})
                    if fact.fact_id == wrong
                    else fact
                    for fact in result.facts
                ),
            )
        return result

    altered(monkeypatch, homes[1], "point_here_land_prices", rows)
    monkeypatch.setattr(routes, "point_context", planted)
    response = ask(visitor, pin)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"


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


# --- Every Fact is named by a slot of the answer, or there is no answer ---------


def _named(payload):
    """Each identifier that a slot of the answer names: the part ``here``, the
    centres, the station, the count, and the ratios of the holding zones."""
    here = payload.get("here") or {}
    within = payload.get("within") or {}
    return {
        *(i for key, slot in here.items() if key != "order" for i in slot["fact_ids"]),
        *payload["nearest"]["fact_ids"],
        *payload["station"]["fact_ids"],
        within.get("count_fact_id"),
        *(item["fact_id"] for item in within.get("items", [])),
        *(row["fact_id"] for row in payload["multiple"]),
    } - {None}


def _unnamed(body):
    """The Facts of an answer that no slot of it names, and the identifiers
    that stand more than once among its Facts."""
    sent = [fact["fact_id"] for fact in body["facts"]]
    named = _named(body["payload"])
    return (
        [key for key in sent if key not in named],
        sorted({key for key in sent if sent.count(key) > 1}),
    )


def _chain(client, identifier):
    """The answer to the question for one chain, without its random identifier."""
    response = client.get("/api/facts/" + identifier + "/lineage")
    body = response.json()
    body.get("error", {}).pop("error_id", None)
    return response.status_code, body


# Where each kind of Fact stands in the answer that names it.
_KINDS = {
    "price": lambda body: body["payload"]["here"]["land_price"]["items"][0]["fact_id"],
    "count": lambda body: body["payload"]["within"]["count_fact_id"],
    "ratio": lambda body: body["payload"]["multiple"][0]["fact_id"],
}


def _behind(facts, far, added):
    return [*facts, next(fact for fact in far if fact.fact_id == added)]


def _before(facts, far, added):
    return [next(fact for fact in far if fact.fact_id == added), *facts]


def _copied(changed, behind):
    """A second Fact with the identifier of a true one, beside the true one."""

    def change(facts, _far, added):
        at = next(n for n, fact in enumerate(facts) if fact.fact_id == added)
        value = {"value": facts[at].value + 1} if changed else {}
        copy = facts[at].model_copy(update=value)
        return [*facts[: at + behind], copy, *facts[at + behind :]]

    return change


def _slots(payload, pin):
    """Each slot of an answer that names an identifier, as its holder, its key
    there and what its figure must be: the metric, the table of its source
    line, the geography and the qualifiers, written by hand from the methods."""
    centres, sales, found = "pub_health_centre", "pub_property_sale", []

    def put(holder, key, metric, table, code, **qualifiers):
        at = {"kind": "public", "public_code": code} if code else {"kind": "area_shape"}
        at = at if code else {**at, "area_id": pin}
        if holder.get(key) is not None:
            found.append((holder, key, (metric, table, at, qualifiers)))

    here = payload.get("here") or {}
    for item in here["plot"]["items"] if here else []:
        code = "feature:" + item["key"].removeprefix("parcels:")
        put(item, "area_fact_id", "parcel_area", "pub_parcel", code)
        for field in ("start", "end"):
            named = {"field": field + "_date"}
            put(item, field + "_fact_id", "parcel_date", "pub_parcel", code, **named)
    for item in here["zoning"]["items"] if here else []:
        code = "feature:" + item["key"].removeprefix("zoning:")
        put(item, "fact_id", "permitted_use", "pub_zoning", code)
    for item in here["places"]["counts"] if here else []:
        named = {"source_table": item["table"]}
        put(item, "fact_id", "places_in_reach", item["table"], None, **named)
    for item in here["places"]["items"] if here else []:
        named = {"source_table": item["table"], "feature_key": item["key"]}
        named["feature_key"] = named["feature_key"].split(":", 1)[1]
        metric = "place_straight_distance"
        put(item, "distance_fact_id", metric, item["table"], None, **named)
    for item in here["land_price"]["items"] if here else []:
        code, table = here["land_price"]["key"], "pub_land_price"
        named = {key: item[key] for key in ("use_category", "price_basis")}
        put(item, "fact_id", "guide_price_class", table, code, **named)
        put(item, "published_fact_id", "guide_price_published", table, code, **named)
    for item in here["land_price"].get("ranges", []) if here else []:
        code, table = here["land_price"]["key"], "pub_land_price"
        named = {key: item[key] for key in ("use_category", "price_basis")}
        for end in ("low", "high"):
            metric = "guide_price_" + end
            put(item, end + "_fact_id", metric, table, code, **named)
            slot = "published_" + end + "_fact_id"
            put(item, slot, metric + "_published", table, code, **named)
    for district in here["district"]["areas"] if here else []:
        for item in district["sales"]["items"]:
            named = {"use_category": item["property_type"], "source_table": sales}
            put(
                item, "median_fact_id", "district_sale", sales, district["key"], **named
            )
            metric = "district_sale_count"
            put(item, "count_fact_id", metric, sales, district["key"], **named)
        census = district["residents"]
        level = census["geography"]
        if census["items"]:
            assert level in ("district", "zone")
        else:
            assert level is None
        for item in census["items"]:
            prefix, _code = item["key"].split(":", 1)
            assert prefix == level
            if prefix == "district":
                assert item["key"] == district["key"]
            table, named = "pub_census_" + prefix, "residents"
            put(
                item, "fact_id", "census_residents", table, item["key"], indicator=named
            )
    for town in here["municipality"]["areas"] if here else []:
        code, table = town["key"], "pub_licence_active"
        put(town["licences"], "fact_id", "municipality_licences_active", table, code)
        for item in town["permits"]["items"]:
            named = {"category": item["document_type"]}
            named["breakdown_key"], table = item["permit_type"], "pub_building_permits"
            put(item, "fact_id", "municipality_permit_documents", table, code, **named)
        table, named = "pub_population_municipality", {"indicator": "residents"}
        put(
            town["residents"], "fact_id", "municipality_residents", table, code, **named
        )
    for part, metric, table in (
        ("nearest", "centre_distance", centres),
        ("station", "station_distance", "pub_rail_plan"),
    ):
        slot = payload[part]
        ids = slot["fact_ids"]
        assert len(ids) == len(slot["keys"]) == len(slot["names"])
        for at, key in enumerate(slot["keys"]):
            assert isinstance(ids[at], str)
            place = {"kind": "area_shape", "area_id": pin}
            found.append((ids, at, (metric, table, place, {"feature_key": key})))
    within = payload.get("within") or {}
    put(within, "count_fact_id", "centres_in_radius", centres, None)
    for item in within.get("items", []):
        put(item, "fact_id", "centre_distance", centres, None, feature_key=item["key"])
    for row in payload["multiple"]:
        named = {"utility": "electricity", "base_period": str(row["year_before"])}
        put(
            row, "fact_id", "ranked_ratio", "pub_zone_utility", row["zone_key"], **named
        )
    return found


def _misnamed(body, pin, mount):
    """The slots of an answer whose Fact is not the figure that they mean: it
    is not among the Facts, its source line is of another table, or it is not
    the identifier made again from what the slot asks for."""
    release = mount.store.release_id
    tables = {r["lineage_id"]: r["table_name"] for r in mount.rows["fact_lineage"]}
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    wrong = []
    for holder, key, (metric, table, at, named) in _slots(body["payload"], pin):
        fact = facts.get(holder[key])
        if fact is None:
            wrong.append((metric, "no fact", holder[key]))
        elif tables.get(fact["lineage_ref"]) != table:
            wrong.append((metric, "table", tables.get(fact["lineage_ref"]), table))
        elif fact["geography"] != at:
            wrong.append((metric, "geography", fact["geography"], at))
        elif holder[key] != fact_id(
            release_id=release,
            metric_key=metric,
            geography=at,
            period=fact["period"],
            qualifiers=named,
        ):
            wrong.append((metric, "identity", at, named, fact["period"]))
    return wrong


def _asked_altered(held, monkeypatch, alter, point=SPOT, other=NEIGHBOUR, watch=None):
    """The honest answer of one spot in a seat of its own, each slot of it
    naming its own figure. Then the same question with one alteration of the
    answer, of its payload or of its Facts, in a seat that holds chains
    already: no answer, no ledger line, and the chains of the seat as before.
    It gives back the honest answer, the payload that was refused, and what
    each watched chain answered before."""
    app, _store, ledger, _rows = held
    mount = app.state.release_mount
    routes = importlib.import_module("eii_product.api.tools")
    real = routes.point_context
    control, visitor, stranger = Client(app), Client(app), Client(app)
    pin = area(control, point)
    lines = ledger.row_count()
    honest = answered(ask(control, pin))
    assert honest["status"] == "OK" and ledger.row_count() == lines + 1
    assert _unnamed(honest) == ([], [])
    assert _misnamed(honest, pin, mount) == []
    for fact in honest["facts"]:
        assert _chain(control, fact["fact_id"])[0] == 200
    elsewhere = area(stranger, other)
    far = answered(ask(stranger, elsewhere))
    watched = [] if watch is None else watch(honest, far)
    seats = set(mount.kept)
    assert answered(ask(visitor, area(visitor, point)))["facts"] == honest["facts"]
    (seat,) = set(mount.kept) - seats
    kept = dict(mount.kept[seat])
    own = [fact["fact_id"] for fact in honest["facts"]]
    before = {key: _chain(visitor, key) for key in (*own, *watched)}
    lines = ledger.row_count()
    payloads, failed = [], []

    def planted(store, area_id, context, **part):
        result = real(store, area_id, context, **part)
        there = real(store, elsewhere, context, **part)
        payload = copy.deepcopy(result.payload)
        try:
            facts = alter(payload, list(result.facts), there, (pin, elsewhere))
        except Exception as error:
            failed.append(error)
            raise
        payloads.append(json.loads(json.dumps(jsonable_encoder(payload))))
        return replace(result, payload=payload, facts=tuple(facts))

    monkeypatch.setattr(routes, "point_context", planted)
    response = ask(visitor, pin)
    assert failed == []
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == lines
    # The chains of the seat: the same ones, and each opens as it did before.
    assert mount.kept[seat] == kept
    assert {key: _chain(visitor, key) for key in before} == before
    (payload,) = payloads
    return honest, payload, before


def _refused_beside_its_control(held, monkeypatch, kind, change, foreign=True):
    """The honest answer of SPOT in a seat of its own. Then the same question
    with one change of its Facts alone, in a seat that holds chains already: no
    answer, no ledger line, and no chain that the seat did not hold before."""
    found = []

    def watch(honest, other):
        own = {fact["fact_id"] for fact in honest["facts"]}
        added = _KINDS[kind](other if foreign else honest)
        # The true Fact of another place, or the identifier of a true one of this.
        assert added is not None and (added in own) is not foreign
        found.append(added)
        return found

    def alter(_payload, facts, there, _pins):
        return change(facts, there.facts, found[0])

    honest, payload, before = _asked_altered(held, monkeypatch, alter, watch=watch)
    # The payload is the honest one: the Facts alone were changed.
    assert payload == honest["payload"]
    return before[found[0]]


def test_a_price_of_another_district_behind_the_facts_is_refused(wide, monkeypatch):
    """The true guide price of another district, added to the Facts alone."""
    _refused_beside_its_control(wide, monkeypatch, "price", _behind)


def test_a_price_of_another_district_before_the_facts_is_refused(wide, monkeypatch):
    _refused_beside_its_control(wide, monkeypatch, "price", _before)


@pytest.mark.parametrize("behind", [0, 1], ids=["before", "behind"])
@pytest.mark.parametrize("changed", [True, False], ids=["changed", "equal"])
@pytest.mark.parametrize("kind", ["price", "count"])
def test_a_fact_that_stands_twice_is_refused(wide, monkeypatch, kind, changed, behind):
    """An identifier stands once among the Facts: a copy of a true Fact, changed
    or equal, before the true one or behind it, leaves no answer."""
    status, _chain_before = _refused_beside_its_control(
        wide, monkeypatch, kind, _copied(changed, behind), foreign=False
    )
    assert status == 200


def test_a_count_of_another_place_is_refused(wide, monkeypatch):
    """The true count within the reach of another pressed place: no slot of
    this answer names it, and the seat is told of no chain of it afterwards."""
    status, _body = _refused_beside_its_control(wide, monkeypatch, "count", _behind)
    assert status == 404


def test_a_ratio_of_another_zone_is_refused(wide, monkeypatch):
    """The true electricity ratio of a zone that does not hold the spot."""
    _refused_beside_its_control(wide, monkeypatch, "ratio", _behind)


# --- Each slot names the figure that it means, or there is no answer ------------


def _pick(metric, nth=0, **where):
    """The place of one slot of an answer: the nth of that metric and of those
    qualifiers, as its holder and its key there."""

    def find(payload, pin):
        found = [
            (holder, key)
            for holder, key, meant in _slots(payload, pin)
            if meant[0] == metric and where.items() <= meant[3].items()
        ]
        assert len(found) > nth, (metric, where, len(found))
        return found[nth]

    return find


def _exchanged(first, second):
    """Two slots take the reference of each other; the Facts stay as they are."""

    def alter(payload, facts, _there, pins):
        (a, i), (b, j) = first(payload, pins[0]), second(payload, pins[0])
        assert a[i] != b[j]
        a[i], b[j] = b[j], a[i]
        return facts

    return alter


def _two_property_types(payload, facts, _there, _pins):
    """The medians of two property types of one district, each for the other."""
    sales = payload["here"]["district"]["areas"][0]["sales"]["items"]
    assert len({item["property_type"] for item in sales[:2]}) == 2
    one_type, other = sales[0], sales[1]
    one_type["median_fact_id"], other["median_fact_id"] = (
        other["median_fact_id"],
        one_type["median_fact_id"],
    )
    return facts


def _two_dates(payload, facts, _there, _pins):
    """The start and the end of one parcel that has both, each for the other."""
    plots = payload["here"]["plot"]["items"]
    both = [plot for plot in plots if plot["start_fact_id"] and plot["end_fact_id"]]
    assert both != []
    plot = both[0]
    plot["start_fact_id"], plot["end_fact_id"] = (
        plot["end_fact_id"],
        plot["start_fact_id"],
    )
    return facts


def _ratio_names_the_count(payload, facts, _there, _pins):
    """One reference alone: the slot of the ratio names the count, no ratio."""
    row, count = payload["multiple"][0], payload["within"]["count_fact_id"]
    gone, row["fact_id"] = row["fact_id"], count
    assert count is not None and gone != count
    return [fact for fact in facts if fact.fact_id != gone]


def _count_under_the_ratio(payload, facts, _there, _pins):
    """The content of the count under the identifier of the ratio."""
    ratio, count = payload["multiple"][0]["fact_id"], payload["within"]["count_fact_id"]
    (held,) = [fact for fact in facts if fact.fact_id == count]
    assert ratio in {fact.fact_id for fact in facts}
    return [
        held.model_copy(update={"fact_id": ratio}) if fact.fact_id == ratio else fact
        for fact in facts
    ]


def _of_another_table(metric, other):
    """A true figure under its true identifier, with the source line of the
    table of another figure of the same answer."""

    def alter(payload, facts, _there, pins):
        (a, i), (b, j) = _pick(metric)(payload, pins[0]), _pick(other)(payload, pins[0])
        lines = {fact.fact_id: fact.lineage_ref for fact in facts}
        assert lines[a[i]] != lines[b[j]]
        return [
            fact.model_copy(update={"lineage_ref": lines[b[j]]})
            if fact.fact_id == a[i]
            else fact
            for fact in facts
        ]

    return alter


def _names_too(metric, other):
    """Two slots, one Fact: the slot of one metric names the Fact of another
    slot too, and its own Fact is gone."""

    def alter(payload, facts, _there, pins):
        (a, i), (b, j) = _pick(metric)(payload, pins[0]), _pick(other)(payload, pins[0])
        gone, a[i] = a[i], b[j]
        assert gone != b[j]
        return [fact for fact in facts if fact.fact_id != gone]

    return alter


def _type_that_is_no_text(payload, facts, _there, _pins):
    """A slot whose own qualifier is no text: no identifier is made of it."""
    payload["here"]["district"]["areas"][0]["sales"]["items"][0]["property_type"] = 7
    return facts


def _without_the_fact_of(metric):
    """A slot goes on naming its Fact, and the Fact is not among the Facts."""

    def alter(payload, facts, _there, pins):
        holder, key = _pick(metric)(payload, pins[0])
        left = [fact for fact in facts if fact.fact_id != holder[key]]
        assert len(left) == len(facts) - 1
        return left

    return alter


def _under_another_zone(payload, facts, there, _pins):
    """The ratio of the holding zone under the key of a zone elsewhere."""
    row, other = payload["multiple"][0], there.payload["multiple"][0]["zone_key"]
    assert row["zone_key"] != other
    row["zone_key"] = other
    return facts


def _renamed(node, old, new):
    """Each reference to one identifier in a payload, changed where it stands."""
    for key, value in node.items() if isinstance(node, dict) else enumerate(node):
        if value == old:
            node[key] = new
        elif isinstance(value, dict | list):
            _renamed(value, old, new)


def _of_another_place(metric):
    """The Fact of one metric and of the same qualifiers at another pressed
    place, in the place of the true one: each reference to it, and the Fact."""

    def alter(payload, facts, there, pins):
        theirs = {
            json.dumps(meant[3], sort_keys=True): holder[key]
            for holder, key, meant in _slots(there.payload, pins[1])
            if meant[0] == metric
        }
        shared = [
            (holder[key], theirs[json.dumps(meant[3], sort_keys=True)])
            for holder, key, meant in _slots(payload, pins[0])
            if meant[0] == metric and json.dumps(meant[3], sort_keys=True) in theirs
        ]
        assert shared != [], metric
        true, foreign = shared[0]
        assert true != foreign
        _renamed(payload, true, foreign)
        (fact,) = [fact for fact in there.facts if fact.fact_id == foreign]
        return [fact if own.fact_id == true else own for own in facts]

    return alter


def _census_word(original, changed):
    def alter(payload, facts, _there, _pins):
        census = payload["here"]["district"]["areas"][0]["residents"]
        assert census["geography"] == original and original != changed
        assert bool(census["items"]) == (original is not None)
        census["geography"] = changed
        return facts

    return alter


def _foreign_census(payload, facts, there, _pins):
    """A true district census carried intact to a district with no sales or census."""
    area = payload["here"]["district"]["areas"][0]
    census = there.payload["here"]["district"]["areas"][0]["residents"]
    (row,) = census["items"]
    assert area["residents"]["items"] == [] and area["key"] != row["key"]
    area["residents"] = census
    payload["here"]["district"]["fact_ids"].append(row["fact_id"])
    return _behind(facts, there.facts, row["fact_id"])


def _changed_fact(metric, field, value):
    """Only one field of one Fact changes, all references stay as they were."""

    def alter(payload, facts, _there, pins):
        holder, key = _pick(metric)(payload, pins[0])
        index = next(i for i, fact in enumerate(facts) if fact.fact_id == holder[key])
        assert getattr(facts[index], field) != value
        facts[index] = facts[index].model_copy(update={field: value})
        return facts

    return alter


def _farther_centre(payload, facts, _there, _pins):
    nearest = payload["nearest"]
    assert nearest["keys"] == [POINT_TIE_N, POINT_TIE_S]
    inside = {row["key"]: row["fact_id"] for row in payload["within"]["items"]}
    assert nearest["fact_ids"] == [inside[key] for key in nearest["keys"]]
    assert inside[POINT_MID] not in nearest["fact_ids"]
    nearest["keys"].pop()
    nearest["fact_ids"][1] = inside[POINT_MID]
    return facts


def _distance_list(part, field, change):
    def alter(payload, facts, _there, _pins):
        items = payload[part][field]
        assert len(items) == 2
        if change == "not a list":
            payload[part][field] = None
        elif change == "extra":
            items.append(items[0])
        elif change == "missing":
            items.pop()
        else:
            assert change == "null"
            items[1] = None
        return facts

    return alter


def _wrong_zone(code):
    def alter(payload, facts, _there, _pins):
        payload["multiple"][0]["zone_key"] = code
        return facts

    return alter


def _unhashable_identifier(payload, facts, _there, _pins):
    payload["multiple"][0]["fact_id"] = []
    return facts


# What is changed in an answer, and the spot where it is asked when it is not SPOT.
_ALTERED = {
    "V14 zone called district": (_census_word("zone", "district"), NEIGHBOUR, SPOT),
    "V14 district called zone": (_census_word("district", "zone"),),
    "V14 no word with items": (_census_word("district", None),),
    "V14 word without items": (_census_word(None, "zone"), BARE),
    "V14 another district": (_foreign_census, BARE, SPOT),
    "V15 district residents": (
        _changed_fact("census_residents", "geography", public("zone:INVENTED-zone-b")),
    ),
    "V15 licences": (
        _changed_fact(
            "municipality_licences_active", "geography", public("zone:INVENTED-zone-b")
        ),
    ),
    "V16 farther centre under a tied name": (_farther_centre,),
    **{
        f"V17 nearest {change} {field}": (_distance_list("nearest", field, change),)
        for field in ("keys", "fact_ids", "names")
        for change in ("extra", "missing", "not a list")
    },
    "V17 nearest null": (_distance_list("nearest", "fact_ids", "null"),),
    "V17 station missing names": (_distance_list("station", "names", "missing"),),
    "V18 numeric zone": (_wrong_zone(7),),
    "V18 decimal zone": (_wrong_zone(Decimal("7")),),
    "V18 identifier list": (_unhashable_identifier,),
    "V18 fact identifier list": (_changed_fact("ranked_ratio", "fact_id", []),),
    "V18 fact cannot be encoded": (
        _changed_fact("ranked_ratio", "period", Decimal("7")),
    ),
    "sales and residents of the district exchange": (
        _exchanged(_pick("district_sale_count"), _pick("census_residents")),
    ),
    "the ratio's slot names the count, the ratio is gone": (_ratio_names_the_count,),
    "the count's content under the ratio's identifier": (_count_under_the_ratio,),
    "median and number of one sale exchange": (
        _exchanged(_pick("district_sale"), _pick("district_sale_count")),
    ),
    "medians of two property types exchange": (_two_property_types,),
    "start and end of one parcel exchange": (_two_dates,),
    "a sale's number with the source line of the census": (
        _of_another_table("district_sale_count", "census_residents"),
    ),
    "the ratio with the source line of the centres": (
        _of_another_table("ranked_ratio", "centres_in_radius"),
    ),
    "the residents' slot names the number of sales too": (
        _names_too("census_residents", "district_sale_count"),
    ),
    "the slot of a sale's number names the residents too": (
        _names_too("district_sale_count", "census_residents"),
    ),
    "a property type that is no text": (_type_that_is_no_text,),
    "no fact of a sale's number": (_without_the_fact_of("district_sale_count"),),
    "no fact of the count": (_without_the_fact_of("centres_in_radius"),),
    "no fact of the ratio": (_without_the_fact_of("ranked_ratio"),),
    "no fact of a centre": (_without_the_fact_of("centre_distance"),),
    "residents of district and municipality exchange": (
        _exchanged(_pick("census_residents"), _pick("municipality_residents")),
    ),
    "the ratio under the key of another zone": (_under_another_zone,),
    "the ratios of two zones exchange": (
        _exchanged(_pick("ranked_ratio"), _pick("ranked_ratio", 1)),
        OVERLAP,
    ),
    "the count of another pressed place": (
        _of_another_place("centres_in_radius"),
        SPOT,
        NOTCH,
    ),
    "a listed place's distance of another pressed place": (
        _of_another_place("place_straight_distance"),
        SPOT,
        NOTCH,
    ),
    "a centre's distance of another pressed place": (
        _of_another_place("centre_distance"),
        SPOT,
        NOTCH,
    ),
}


@pytest.mark.parametrize("name", _ALTERED)
def test_a_slot_that_names_another_figure_is_refused(wide, monkeypatch, name):
    """No figure leaves under the name of another: beside its honest control,
    each alteration leaves no answer, no ledger line and no new chain."""
    alter, *spots = _ALTERED[name]
    honest, payload, _before = _asked_altered(wide, monkeypatch, alter, *spots)
    # The alteration is one of the answer itself, or of its Facts alone.
    facts_alone = (
        name.startswith(("no fact", "the count's content", "V15", "V18 fact"))
        or "source line" in name
    )
    assert (payload == honest["payload"]) is facts_alone


# Every kind of figure that a slot of a point answer can name.
_METRICS = {
    *("parcel_area", "parcel_date", "permitted_use", "places_in_reach"),
    *("place_straight_distance", "guide_price_class", "guide_price_published"),
    *("district_sale", "district_sale_count", "census_residents"),
    *("municipality_licences_active", "municipality_permit_documents"),
    *("municipality_residents", "centre_distance", "station_distance"),
    *("centres_in_radius", "ranked_ratio"),
    *(metric for _slot, metric in RANGE_ENDS),
}


def test_no_slot_takes_the_reference_of_another_meaning(wide, monkeypatch):
    """Every kind of slot at least once: each naming slot of the widest honest
    answer in turn names the Fact of the slot that is most like it and means
    something else, and its own Fact is gone with its last name. None leaves."""
    app, _store, ledger, _rows = wide
    mount = app.state.release_mount
    routes = importlib.import_module("eii_product.api.tools")
    real = routes.point_context
    visitor = Client(app)
    pin, seats = area(visitor, SPOT), set(mount.kept)
    honest = answered(ask(visitor, pin))
    assert honest["status"] == "OK" and _misnamed(honest, pin, mount) == []
    (seat,) = set(mount.kept) - seats
    slots = _slots(honest["payload"], pin)
    assert {meant[0] for _holder, _key, meant in slots} == _METRICS
    kept, lines, turn = dict(mount.kept[seat]), ledger.row_count(), []

    def planted(store, area_id, context, **part):
        result = real(store, area_id, context, **part)
        payload = copy.deepcopy(result.payload)
        found = _slots(payload, area_id)
        holder, key, meant = found[turn[-1]]
        others = [
            (sum(a == b for a, b in zip(m, meant, strict=True)), h[k])
            for h, k, m in found
            if m != meant and h[k] != holder[key]
        ]
        assert others != []
        holder[key] = max(others, key=lambda other: other[0])[1]
        named = {h[k] for h, k, _meant in found}
        facts = tuple(fact for fact in result.facts if fact.fact_id in named)
        return replace(result, payload=payload, facts=facts)

    monkeypatch.setattr(routes, "point_context", planted)
    left = []
    for at, (_holder, _key, meant) in enumerate(slots):
        turn.append(at)
        response = ask(visitor, pin)
        refused = response.status_code == 500 and (
            response.json()["error"]["message_key"] == "chain_refused"
        )
        if not refused:
            left.append((at, meant[0], meant[3], response.status_code))
    assert left == []
    assert ledger.row_count() == lines and mount.kept[seat] == kept


@contextmanager
def _emptied(folder):
    with (
        typed_empty_geometry(),
        released(folder, tables_with(dict.fromkeys(LAYERS, lambda rows: []))) as held,
    ):
        yield held


def _changed(changes):
    """A release of the other file: its own rows with these changes of tables."""
    return lambda folder: released(folder, tables_with(changes))


def _metric_price(tables):
    """A price already per square metre has no second price per square foot."""
    change = tables_with(
        {"pub_land_price": lambda rows: one(rows, price_basis="per_m2")}
    )
    return change(widen(tables))


def _rows_changed(rows):
    return one(rows, 0, value=rows[0]["value"] + 1)


def _zones_changed(rows):
    rows = rewritten("zone_code", "INVENTED-zone-a", source_id=SOURCE_ID)(rows)
    return without("zone_code", "INVENTED-zone-b")(rows)


def _centres_changed(rows):
    rows = rewritten("feature_key", POINT_TIE_N, source_id=ZONE_SOURCE)(rows)
    return without("feature_key", POINT_OUT)(rows)


# Each invented release that an honest answer of the two files is asked of,
# beside the two that this file keeps for all its cases (``wide``, ``homes``):
# first the ones with all the land of the other file, then the widened ones.
_WHOLE_LAND = {
    "unchanged": released,
    "empty tables": _emptied,
    "tables left out": _changed(dict.fromkeys(LAYERS)),
    "the four tables left out": _changed(dict.fromkeys([*LAYERS, "pub_zone_utility"])),
    **{
        "no electricity, " + name: _changed({"pub_zone_utility": change})
        for name, change in NO_ELECTRICITY.items()
    },
    "two publishers of stations": _changed(
        {
            "pub_health_centre": lambda rows: [
                {**row, "source_id": SOURCE_ID} for row in rows
            ],
            "pub_rail_plan": rewritten(
                "feature_key", POINT_ST_S, source_id=ZONE_SOURCE
            ),
        }
    ),
    "changed rows": _changed(
        {
            "zone": _zones_changed,
            "pub_health_centre": _centres_changed,
            "pub_rail_plan": without("feature_key", POINT_ST_N),
            "pub_zone_utility": _rows_changed,
        }
    ),
    "second line of the utility chain": _changed({"fact_lineage": second_publisher}),
    **{
        name + " of " + str(count): _changed(outlined(name, count))
        for name in OUTLINES
        for count in (1, 2)
    },
}
_RELEASES = {
    **_WHOLE_LAND,
    "unreviewed shop": lambda folder: world(folder, change=unreviewed_shop),
    "no outlines of buildings": lambda folder: world(folder, building=False),
    "no parcels and no zoning": lambda folder: world(
        folder, change=_no_parcels_and_no_zoning
    ),
    "prices of one year": lambda folder: world(folder, change=_prices_of_one_year),
    "price per square metre": lambda folder: world(folder, change=_metric_price),
    "published ranges": lambda folder: world(folder, change=_published_ranges),
    "price of an unknown basis": lambda folder: world(
        folder, change=_price_of_an_unknown_basis
    ),
}
# The spots of this file that every release here answers; and its spot at the
# top of the land with those of the other file, which a widened release, with
# less land, may leave off it.
_OWN = (
    *(SPOT, IN_HOLE, ON_EDGE, SECOND_PART, NEIGHBOUR, BARE, EMPTY),
    *(NOTCH, CLEAR, TWO_ZONINGS, WITHHELD_ONLY, MARKET),
)
_THEIRS = (
    *(FRINGE, HOLE, ISLAND, EDGE, CORNER, OVERLAP),
    *(OWN_CORNER, UNCOVERED, NORTH, AWAY, APART),
)
_PLAIN = tuple(_WHOLE_LAND)


def _pressed(client, point, mode="distance", cutoff=500):
    """The pin and the answer at one spot; None at a spot that is off the land."""
    spot = {"latitude": point[0], "longitude": point[1]}
    made = answered(
        client.post(
            "/api/tools/make_area", json={**spot, "mode": mode, "cutoff": cutoff}
        )
    )
    if made["status"] == "OUT_OF_SCOPE":
        return None
    assert made["status"] == "OK"
    pin = made["payload"]["area_id"]
    return pin, answered(ask(client, pin))


@pytest.mark.parametrize("name", ["wide", "homes", *_RELEASES])
def test_every_fact_of_an_honest_answer_is_named_by_a_slot(request, tmp_path, name):
    """The counter-case: an honest answer holds no Fact that no slot names, no
    identifier twice, and no slot that names another figure than its own, at
    every spot of the two files and in both modes."""
    presses = [*((point, "distance", 500) for point in (*_OWN, *_THEIRS))]
    presses += [(SPOT, "walk", 5), (AWAY, "walk", 5)]
    with (
        nullcontext(request.getfixturevalue(name))
        if name in ("wide", "homes")
        else _RELEASES[name](tmp_path / "release")
    ) as held:
        visitor, mount = Client(held[0]), held[0].state.release_mount
        answers = [_pressed(visitor, *press) for press in presses]
        wrong = [_misnamed(got[1], got[0], mount) for got in answers if got]
        # Two slots that have taken the Fact of each other: the check finds both.
        pin, turned = copy.deepcopy(next(g for g in answers if g and g[1]["facts"]))
        slots = _slots(turned["payload"], pin)
        (a, i), (b, j) = next(
            ((h, k), (g, n))
            for h, k, m in slots
            for g, n, w in slots
            if m != w and h[k] != g[n]
        )
        a[i], b[j] = b[j], a[i]
        found = _misnamed(turned, pin, mount)
    off = [press[0] for press, got in zip(presses, answers, strict=True) if not got]
    assert set(off) <= (set() if name in _PLAIN else set(_THEIRS))
    bodies = [got[1] for got in answers if got]
    assert [body["status"] for body in bodies] == ["OK"] * len(bodies)
    assert [_unnamed(body) for body in bodies] == [([], [])] * len(bodies)
    assert wrong == [[]] * len(bodies)
    # The check itself finds a Fact that no slot names, and one that stands twice.
    first = next(body for body in bodies if body["facts"])
    extra = {**first["facts"][0], "fact_id": "f_" + "0" * 32}
    assert _unnamed({**first, "facts": [*first["facts"], extra, extra]}) == (
        [extra["fact_id"]] * 2,
        [extra["fact_id"]],
    )
    assert len(found) == 2


# In no zone, and in two zones that overlap.
NO_ZONE, TWO_ZONES = UNCOVERED, OVERLAP


@pytest.mark.parametrize(
    "point,zones",
    [(SPOT, 1), (TWO_ZONES, 2), (NO_ZONE, 0)],
    ids=["one multiple", "two multiples", "the series alone"],
)
def test_a_ratio_opens_the_chain_of_the_electricity_ratio(wide, point, zones):
    """The counter-case of the true ratios: each ratio that the part
    ``multiple`` names is sent and opens the chain of the electricity ratio,
    and the series by itself gives that chain to no Fact."""
    app, _store, ledger, _rows = wide
    visitor = Client(app)
    pin = area(visitor, point)
    lines = ledger.row_count()
    body = answered(ask(visitor, pin))
    assert body["status"] == "OK" and ledger.row_count() == lines + 1
    payload = body["payload"]
    assert payload["series"] != []
    ratios = [row["fact_id"] for row in payload["multiple"]]
    assert len(ratios) == zones and None not in ratios
    assert set(ratios) <= {fact["fact_id"] for fact in body["facts"]}
    bound = set()
    for fact in body["facts"]:
        status, chain = _chain(visitor, fact["fact_id"])
        assert status == 200
        if chain["binding"]["metricKey"] != "ranked_ratio":
            continue
        bound.add(fact["fact_id"])
        assert chain["binding"]["qualifiers"] == {"utility": "electricity"}
        assert chain["method_key"] == "zone_electricity"
        assert chain["lineage"]["tableName"] == "pub_zone_utility"
        assert chain["lineage"]["lineageId"] == fact["lineage_ref"]
    assert bound == set(ratios)


# --- Price words: a fault in the maker reaches the whole-slot rebuild too. -------


@pytest.fixture(scope="module")
def price_ground(tmp_path_factory):
    """Mount the ten points' ground. Only the older year of A credits the other
    publisher. The two names differ by language and F publishes no Arabic."""

    def change(tables):
        widened = widen(tables)
        rows = {table.name: list(table.rows) for table in widened}
        _ground(rows)
        for row in rows["district"]:
            letter = row["district_key"][-1]
            row["name_ar"] = "حي مخترع " + letter if letter != "f" else ""
        for row in rows["pub_land_price"]:
            if row["period"] == "2024":
                row["source_id"] = ZONE_SOURCE
        lines = rows["fact_lineage"]
        line = next(row for row in lines if row["table_name"] == "pub_land_price")
        lines.append({**line, "source_id": ZONE_SOURCE})
        return tuple(_rows(table, rows[table.name]) for table in widened)

    with world(tmp_path_factory.mktemp("price-ground"), change) as held:
        yield held


@pytest.fixture(scope="module")
def withheld_prices(tmp_path_factory):
    with world(tmp_path_factory.mktemp("withheld"), _price_of_an_unknown_basis) as held:
        yield held


def _wrong_price_words(held, point, monkeypatch, change):
    """Change the maker in both calls. Refuse before admitting any chain or line."""
    from eii_product.tools.point_here import _Spot

    app, _store, ledger, _rows = held
    visitor = Client(app)
    pin = area(visitor, point)
    honest = answered(ask(visitor, pin))
    assert honest["status"] == "OK"
    prices = honest["payload"]["here"]["land_price"]
    real = _Spot.land_price
    made = []

    def planted(self, districts, rows):
        part = real(self, districts, rows)
        change(part, honest["payload"]["here"])
        made.append(part)
        return part

    monkeypatch.setattr(_Spot, "land_price", planted)
    mount = app.state.release_mount
    seats, lines = set(mount.kept), ledger.row_count()
    response = ask(Client(app), pin)
    assert len(made) == 2 and made[0] == made[1] != prices
    status = response.status_code
    assert status == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == lines
    assert set(mount.kept) == seats


@pytest.mark.parametrize(
    "field", ["name_segments", "name_ar", "key", "keys", "drop_ar"]
)
def test_price_words_name(price_ground, monkeypatch, field):
    # A's price on B, right beside a warning naming B.
    def change(part, here):
        other = here["district"]["areas"][0]
        assert other["key"] == "district:INVENTED-district-b"
        if field == "drop_ar":
            del part["name_ar"]
        else:
            part[field] = [other["key"]] if field == "keys" else other[field]

    _wrong_price_words(price_ground, (0.4, 1.1), monkeypatch, change)


@pytest.mark.parametrize(
    "fields",
    [("key",), ("key", "keys", "name_segments", "name_ar")],
    ids=["key", "key-and-name"],
)
def test_price_words_withheld_key(withheld_prices, monkeypatch, fields):
    # No price Fact here to give away the wrong key to the slot check.
    neighbour = here_of(Client(withheld_prices[0]), SPOT)[0]["land_price"]

    def change(part, here):
        assert part["reason"] == "row_withheld" and not part["fact_ids"]
        part.update({field: neighbour[field] for field in fields})

    _wrong_price_words(withheld_prices, NEIGHBOUR, monkeypatch, change)


@pytest.mark.parametrize(
    "point,field",
    [((0.4, 2.2), "name_ar"), ((0.4, 1.9), "name_segments"), ((0.4, 1.2), "name_ar")],
    ids=["no-arabic", "outside", "edge"],
)
def test_price_words_added_name(price_ground, monkeypatch, point, field):
    def change(part, here):
        assert field not in part
        part[field] = [{"kind": "plain", "text": "حي مخترع"}]

    _wrong_price_words(price_ground, point, monkeypatch, change)


@pytest.mark.parametrize(
    "wrong",
    [
        {"state": "none_here"},
        {"reason": "no_price_outline_here"},
        {"state": "none_here", "reason": "no_price_outline_here"},
    ],
    ids=["state", "reason", "pair"],
)
def test_price_words_state(price_ground, monkeypatch, wrong):
    _wrong_price_words(
        price_ground, SPOT, monkeypatch, lambda part, _: part.update(wrong)
    )


@pytest.mark.parametrize("fault", ["empty", "extra", "other"])
def test_price_words_sources(wide, monkeypatch, fault):
    def change(part, here):
        assert source_ids(part) == [SOURCE_ID]
        other = [r for r in here["places"]["sources"] if r["sourceId"] == ZONE_SOURCE]
        assert len(other) == 1
        part["sources"] = {
            "empty": [],
            "extra": part["sources"] + other,
            "other": other,
        }[fault]

    _wrong_price_words(wide, SPOT, monkeypatch, change)


@pytest.mark.parametrize("point", [(0.4, 1.1), (1.1, 0.5)], ids=["district", "price"])
@pytest.mark.parametrize("fault", ["missing", "extra", "name"])
def test_price_words_warnings(price_ground, monkeypatch, point, fault):
    def change(part, here):
        warnings = part["outlines_disagree"]
        (warning,) = warnings
        assert warning["key"] == "district:INVENTED-district-b"
        other = part if part["key"] != warning["key"] else here["district"]["areas"][0]
        if fault == "missing":
            warnings.clear()
        elif fault == "extra":
            warnings.append({key: other[key] for key in warning})
        else:
            warning["name_segments"] = other["name_segments"]

    _wrong_price_words(price_ground, point, monkeypatch, change)


def _same_price_answer(held, point, monkeypatch):
    """Compare the entire HTTP body with the original checks alone. Only the
    new call's own random identifier differs between the two requests."""
    from eii_product.api import release

    visitor = Client(held[0])
    pin = area(visitor, point)
    with monkeypatch.context() as patch:
        patch.setattr(release, "verify_price_words", lambda *args: None, raising=False)
        original = ask(visitor, pin)
    before = answered(original)
    assert before["status"] == "OK"
    after = ask(visitor, pin)
    status = after.status_code
    assert status == 200
    assert after.content == original.content.replace(
        before["call_id"].encode(), after.json()["call_id"].encode()
    )
    return before["payload"]["here"]["land_price"]


def test_price_words_honest_ground(price_ground, monkeypatch):
    for point, own, _old, reason, _count, _spans in _PRICE_GROUND:
        part = _same_price_answer(price_ground, point, monkeypatch)
        assert part["reason"] == reason
        assert source_ids(part) == ([SOURCE_ID] if own else [])


def test_price_words_honest_ranges_and_withheld(ranged, withheld_prices, monkeypatch):
    for point, *_ in RANGED.values():
        assert _same_price_answer(ranged, point, monkeypatch)["ranges"]
    for point in (SPOT, NEIGHBOUR):
        assert _same_price_answer(withheld_prices, point, monkeypatch)["withheld"]


@pytest.mark.parametrize("table", ["district", "pub_land_price"])
def test_price_words_missing_table(tmp_path, table, monkeypatch):
    with world(tmp_path, change=lambda tables: widen(tables, (table,))) as held:
        part = _same_price_answer(held, SPOT, monkeypatch)
        assert part["reason"] == "table_not_released"


def test_price_words_apart_from_maker(price_ground, monkeypatch):
    from eii_product.api import point_bind
    from eii_product.tools.point_here import _Spot

    visitor = unmounted(price_ground)
    mount = price_ground[0].state.release_mount
    pin = area(visitor, (0.4, 1.1))
    payload = answered(ask(visitor, pin))["payload"]
    part = payload["here"]["land_price"]
    assert part["key"] == "district:INVENTED-district-a"
    assert source_ids(part) == [SOURCE_ID]
    assert part["outlines_disagree"][0]["key"] == "district:INVENTED-district-b"
    verify = getattr(point_bind, "verify_price_words", None)
    assert callable(verify)

    def forbidden(*args, **kwargs):
        raise AssertionError("price words used the maker")

    for method in ("land_price", "_named", "_prices", "fact", "records"):
        monkeypatch.setattr(_Spot, method, forbidden)

    verify(mount.store.release_id, pin, mount.rows, part)

    # Credits follow all the uses shown, even when only the range names the
    # second publisher. Neither credit order nor membership follows row order.
    prices = [
        {**row, "source_id": ZONE_SOURCE} if row["guide_price"] is None else row
        for row in mount.rows["pub_land_price"]
    ]
    credits = payload["sources"]
    assert [r["sourceId"] for r in credits] == [SOURCE_ID, ZONE_SOURCE]

    @given(st.permutations(prices))
    def check_order(ordered):
        rows = {**mount.rows, "pub_land_price": ordered}
        verify(mount.store.release_id, pin, rows, {**part, "sources": credits})
        with pytest.raises(ValueError, match=r"^chain_refused$"):
            verify(mount.store.release_id, pin, rows, part)

    check_order()

    # Every required word, including a null reason, must actually be present.
    for field in (
        "key",
        "keys",
        "name_segments",
        "name_ar",
        "state",
        "reason",
        "sources",
        "outlines_disagree",
    ):
        missing = dict(part)
        del missing[field]
        with pytest.raises(ValueError, match=r"^chain_refused$"):
            verify(mount.store.release_id, pin, mount.rows, missing)


@pytest.fixture(scope="module")
def mixed_prices(tmp_path_factory):
    """Mount a release whose writer let through the rows it refuses today: a
    single price with one bound or both. One stands alone on F. The three
    beside the good rows of A credit another publisher."""
    from eii_custodian.release import public_only

    mixed = [case for case in SPAN_FAULTS if case.startswith("single with ")]
    assert len(mixed) == 3

    def change(tables):
        widened = widen(tables)
        rows = {table.name: list(table.rows) for table in widened}
        _faulty(mixed[0])(rows)
        prices = rows["pub_land_price"]
        beside = prices.pop()
        for number, case in enumerate(mixed):
            use = {"use_category": f"invented_mixed_{number}", "source_id": ZONE_SOURCE}
            prices.append({**beside, **GOOD_SPAN, **SPAN_FAULTS[case][0], **use})
        lines = rows["fact_lineage"]
        line = next(row for row in lines if row["table_name"] == "pub_land_price")
        lines.append({**line, "source_id": ZONE_SOURCE})
        return tuple(_rows(table, rows[table.name]) for table in widened)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(public_only, "_refuse_land_price", lambda row: None)
        with world(tmp_path_factory.mktemp("mixed-prices"), change) as held:
            yield held


def test_price_words_mixed_row_leaves_the_answer(mixed_prices, monkeypatch):
    reason = {"reason_key": "guide_price_form_invalid"}
    part = _same_price_answer(mixed_prices, SPOT, monkeypatch)
    assert (part["state"], part["withheld"]) == ("covered", [reason] * 3)
    assert [(row["use_category"], row["price_basis"]) for row in part["items"]] == [
        COMMERCIAL,
        RESIDENTIAL,
    ]
    assert [row["use_category"] for row in part["ranges"]] == ["invented_range"]
    assert source_ids(part) == [SOURCE_ID]
    part = _same_price_answer(mixed_prices, (0.4, 2.2), monkeypatch)
    assert (part["state"], part["reason"]) == ("no_coverage", "row_withheld")
    assert part["withheld"] == [reason] and part["sources"] == part["fact_ids"] == []


@pytest.mark.parametrize("point", [SPOT, (0.4, 2.2)], ids=["beside", "alone"])
def test_price_words_mixed_row_credited(mixed_prices, monkeypatch, point):
    credited = ZONE_SOURCE if point == SPOT else SOURCE_ID

    def change(part, here):
        assert credited not in source_ids(part)
        records = [r for slot in SLOTS for r in here[slot]["sources"]]
        part["sources"] = [
            *part["sources"],
            next(r for r in records if r["sourceId"] == credited),
        ]

    _wrong_price_words(mixed_prices, point, monkeypatch, change)
