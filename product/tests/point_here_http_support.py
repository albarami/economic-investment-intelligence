"""Invented point-read support; split without changing the cases."""

import importlib
import json
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

import pytest
from product.tests.point_context_http_support import (
    answered,
    area,
    ask,
    point_parity,
    released,
    tables_with,
)
from product.tests.public_http_support import Client
from product.tests.test_building_heights_read import released as heights_asset
from public_release_fixture import SOURCE_ID, ZONE_SOURCE
from shapely.geometry import MultiPolygon, Polygon, box

from eii_core.facts import fact_id
from eii_core.shapes import great_circle_m
from eii_product.api.building_heights import ReleasedBuildingHeights

SLOTS = (
    "building",
    "plot",
    "zoning",
    "places",
    "land_price",
    "district",
    "municipality",
)


# The four ends of one published range: the place in its entry and the metric.
RANGE_ENDS = (
    ("low_fact_id", "guide_price_low"),
    ("high_fact_id", "guide_price_high"),
    ("published_low_fact_id", "guide_price_low_published"),
    ("published_high_fact_id", "guide_price_high_published"),
)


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


def _prices_of_one_year(tables):
    return tuple(
        _rows(table, [row for row in table.rows if row["period"] == "2025"])
        if table.name == "pub_land_price"
        else table
        for table in widen(tables)
    )


def _metres(point, row):
    unrounded = great_circle_m(point, (float(row["lat"]), float(row["lon"])))
    shown = Decimal.from_float(unrounded).quantize(
        Decimal("1"), rounding=ROUND_HALF_EVEN
    )
    return unrounded, int(shown)


# --- H5: a row that is not the verified release's --------------------------------


def _first(field, value):
    def change(rows):
        assert rows
        return [{**rows[0], field: value}, *rows[1:]]

    return change


def _no_parcels_and_no_zoning(tables):
    return widen(tables, leave_out=("pub_parcel", "pub_zoning"))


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
