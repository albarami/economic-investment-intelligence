"""A directory with withheld rows gives no count, never a zero.

A count of a directory is unknown when a row that belongs to it is withheld
because its display context is unproven: then no count, no fact, no bar and no
credit of that directory is served, also when other rows are proven. The first
directory is asked whole: while one row of it is unreviewed, 0 where it holds no
row would hide what another directory lists there. The second is asked for the
rows in reach. Every place, district, source, row and figure here is invented.
"""

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.point_context_http_support import area, in_memory
from product.tests.point_here_http_support import _metres, here_of, source_ids
from product.tests.scan_places_support import fixture, records, replace_rows
from product.tests.test_place_reads import (
    CAFE,
    COFFEE,
    EDITION,
    FOOD,
    WITHHELD,
    district_tables,
    listed,
    value,
)

from eii_product.tools import place_reads
from eii_product.tools.place_reads import KINDS
from eii_product.tools.scan_places import scan_places

# Latitude and longitude: the spot whose reach holds rows, and the one whose
# reach holds none. ELSEWHERE is in the reach of neither.
NEAR, FAR, ELSEWHERE = (1.0, 1.0), (2.25, 2.25), (Decimal("0.2"), Decimal("0.2"))
STEP = Decimal("0.0001")
RELEASES = {
    "all_null": (None, None, None),
    "some_null": (None, "outside", "outside"),
    "none_null": ("outside", "outside", "outside"),
}
SHOPS = ("INVENTED-shop-a", "INVENTED-shop-b", "INVENTED-shop-c")
OTHER = "INVENTED-other-directory-place"
DIRECTORY, SECOND = "INVENTED-directory-source", "INVENTED-second-source"
BORDERS, CENSUS = "INVENTED-border-source", "src-invented"
CAVEAT = "open_listings_incomplete"
MISSING = {"status": "NO_DATA", "reason_key": "missing_input"}
NO_COUNT = {"entry": "count", **MISSING}
CATEGORIES = ["cafe", "coffee_shop"]


def own_source(tables, table, source):
    """A registry record and a chain of its own, so that a credit is told apart."""
    held = tables[table][0]["source_id"]
    original = next(r for r in tables["source_registry"] if r["source_id"] == held)
    tables["source_registry"] = [
        *tables["source_registry"],
        {**original, "source_id": source, "title": source},
    ]
    tables["fact_lineage"] = [
        {**row, "source_id": source} if row["table_name"] == table else row
        for row in tables["fact_lineage"]
    ]
    tables[table] = [{**row, "source_id": source} for row in tables[table]]


def shop(seed, key, position, context, **changes):
    return {
        **seed,
        "place_id": key,
        "name": key,
        "category": "cafe",
        "lat": Decimal(str(position[0])),
        "lon": Decimal(str(position[1])),
        "display_context": context,
        **changes,
    }


def north_of(point, steps):
    return (Decimal(str(point[0])) + STEP * steps, Decimal(str(point[1])))


def directories(name, declared=True):
    """One of the three releases: three rows of the first directory beside
    NEAR, and one row of the second, beside NEAR unless every context is null."""

    def change(tables):
        seed, other = tables["pub_place"][0], tables["pub_place_fsq"][0]
        tables["pub_place"] = [
            shop(seed, key, north_of(NEAR, index + 1), context)
            for index, (key, context) in enumerate(
                zip(SHOPS, RELEASES[name], strict=True)
            )
        ]
        lat, lon = ELSEWHERE if name == "all_null" else north_of(NEAR, 4)
        tables["pub_place_fsq"] = [
            {**other, "fsq_place_id": OTHER, "name": OTHER, "lat": lat, "lon": lon}
        ]
        own_source(tables, "pub_place", DIRECTORY)
        own_source(tables, "pub_place_fsq", SECOND)
        if not declared:
            tables["release_manifest"] = [
                row
                for row in tables["release_manifest"]
                if row["table_name"] != "pub_place"
            ]

    return change


@pytest.fixture
def release(tmp_path):
    """Applications over invented releases, each with a store of its own."""
    ledgers = []

    def serve(change):
        folder = tmp_path / f"release-{len(ledgers)}"
        folder.mkdir()
        served, ledger = in_memory(folder, change)
        ledgers.append(ledger)
        return served

    yield serve
    for ledger in ledgers:
        ledger.close()


def call(served, tool, **body):
    response = served.post("/api/tools/" + tool, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def near(served, point, kind="cafes"):
    return call(served, "listed_near", area_id=area(served, point), kind=kind)


def without_call(body):
    return {key: held for key, held in body.items() if key != "call_id"}


# --- T6: the page's own rules, asked of each served body -------------------------


def page_takes_places(slot, facts):
    """web/src/api/point-context.ts, ``places`` (lines 634 to 663)."""
    # readGap, line 348: a covered part has no reason.
    gap = None if slot["state"] == "covered" else (slot["state"], slot["reason"])
    assert slot["state"] != "covered" or slot["reason"] is None
    # GAPS.places, lines 49 to 52, read by readGap at lines 349 to 352: a gap
    # is one of the known pairs.
    assert gap in (
        None,
        ("none_here", "no_listed_place_in_reach"),
        ("no_coverage", "table_not_released"),
        ("no_coverage", "places_snapshot_absent"),
    )
    # sealed, line 379, called with items.length at line 655: a slot without
    # items has a gap, and a slot with items has none.
    assert (gap is None) == bool(slot["items"])
    # Lines 639 and 646: each count is of a known directory, one for each.
    tables = [count["table"] for count in slot["counts"]]
    assert set(tables) <= {"pub_place", "pub_place_fsq"}
    assert len(set(tables)) == len(tables)
    # sealed, lines 375 to 378: the slot names exactly the Facts of its figures.
    named = [count["fact_id"] for count in slot["counts"]]
    named += [item["distance_fact_id"] for item in slot["items"]]
    assert sorted(named) == sorted(slot["fact_ids"])
    assert set(named) <= set(facts)


def page_takes_card(body):
    """web/src/api/place-reads.ts, ``card``, lines 248 to 254."""
    if body["facts"]:
        assert body["status"] == "OK" and body["caveat_keys"] == [CAVEAT]
    else:
        assert body["status"] == "NO_DATA"
        assert body["caveat_keys"] == [CAVEAT, "missing_input"]


def page_takes_listed_near(body):
    """web/src/api/place-reads.ts, ``loadListedNear`` (lines 560 to 572)."""
    page_takes_card(body)
    payload = body["payload"]
    # Lines 255 to 260: the closed keys of the payload.
    assert set(payload) == {"entries", "sources", "kind", "categories", "edition"}
    first, *members = payload["entries"]
    if first["status"] == "NO_DATA":
        # missing, lines 532 to 541: the entry of an absent directory.
        assert first == NO_COUNT
        # Lines 566 to 569, missing_directory: an answer without the count
        # has no member, no edition and no source at all.
        assert not members and payload["edition"] is None
        assert payload["sources"] == []
        return
    # Lines 571 and 572, and the count of the members at line 581.
    assert set(first) == {"entry", "status", "fact_id"}
    assert (first["entry"], first["status"]) == ("count", "OK")
    assert value(body, first) == len(members)


def page_takes_district_compare(body, keys):
    """web/src/api/place-reads.ts, ``district`` and ``loadDistrictCompare``."""
    page_takes_card(body)
    entries, sources = body["payload"]["entries"], body["payload"]["sources"]
    # Lines 682 to 686: district_count and district_credit.
    assert len(entries) == len(keys) or (not entries and not sources)
    assert not entries or sources
    periods = []
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    for entry in entries:
        listed = entry["listed"]
        if listed["status"] == "NO_DATA":
            # Lines 649 to 652: a district without a count has no member.
            assert listed == MISSING and entry["members"] == []
            periods.append(None)
            continue
        # Lines 654 and 655: the bar and the count of the members.
        assert set(listed) == {"status", "fact_id", "bar"}
        assert facts[listed["fact_id"]]["value"] == len(entry["members"])
        periods.append(facts[listed["fact_id"]]["period"])
    # Lines 690 to 693, edition_mismatch: all counts or none.
    assert len(set(periods)) <= 1


# --- T1: the card of a spot ------------------------------------------------------


def seen(slot, facts):
    """The whole slot of the listed places, with the value of each Fact."""
    assert slot["fact_ids"] == [
        *(count["fact_id"] for count in slot["counts"]),
        *(item["distance_fact_id"] for item in slot["items"]),
    ]
    assert slot["keys"] == [item["key"] for item in slot["items"]]
    return {
        "gap": (slot["state"], slot["reason"]),
        "counts": [
            (count["table"], facts[count["fact_id"]]["value"])
            for count in slot["counts"]
        ],
        "items": [
            (item["key"], item["table"], facts[item["distance_fact_id"]]["value"])
            for item in slot["items"]
        ],
        "credits": sorted(source_ids(slot)),
        "chains": sorted(
            {fact["lineage_ref"] for fact in facts.values()}
            & {"lin_pub_place", "lin_pub_place_fsq"}
        ),
    }


def listing(table, key, steps):
    row = dict(zip(("lat", "lon"), north_of(NEAR, steps), strict=True))
    return ("public_places:" + key, table, _metres(NEAR, row)[1])


TRUE_ZERO = {
    "gap": ("none_here", "no_listed_place_in_reach"),
    "counts": [("pub_place", 0), ("pub_place_fsq", 0)],
    "items": [],
    "credits": [DIRECTORY, SECOND],
    "chains": ["lin_pub_place", "lin_pub_place_fsq"],
}
# The first directory is not reviewed whole, so it says nothing here either.
SECOND_ZERO = {
    "gap": ("no_coverage", "places_snapshot_absent"),
    "counts": [("pub_place_fsq", 0)],
    "items": [],
    "credits": [SECOND],
    "chains": ["lin_pub_place_fsq"],
}
CARD = {
    # Every row beside the spot is withheld: the first directory is left out
    # whole, and the count of the second stays beside the gap.
    ("all_null", NEAR): {
        "gap": ("no_coverage", "places_snapshot_absent"),
        "counts": [("pub_place_fsq", 0)],
        "items": [],
        "credits": [SECOND],
        "chains": ["lin_pub_place_fsq"],
    },
    # One withheld row beside two proven ones: the number would be too low.
    ("some_null", NEAR): {
        "gap": ("covered", None),
        "counts": [("pub_place_fsq", 1)],
        "items": [listing("pub_place_fsq", OTHER, 4)],
        "credits": [SECOND],
        "chains": ["lin_pub_place_fsq"],
    },
    ("none_null", NEAR): {
        "gap": ("covered", None),
        "counts": [("pub_place", 3), ("pub_place_fsq", 1)],
        "items": [
            *(listing("pub_place", key, i + 1) for i, key in enumerate(SHOPS)),
            listing("pub_place_fsq", OTHER, 4),
        ],
        "credits": [DIRECTORY, SECOND],
        "chains": ["lin_pub_place", "lin_pub_place_fsq"],
    },
    # No row lies in this reach. Only a directory that is reviewed whole says 0.
    ("all_null", FAR): SECOND_ZERO,
    ("some_null", FAR): SECOND_ZERO,
    ("none_null", FAR): TRUE_ZERO,
}


@pytest.mark.parametrize("name,point", CARD)
def test_t1_the_card_leaves_out_a_directory_with_a_withheld_row(release, name, point):
    slot, facts = here_of(release(directories(name)), point)
    assert seen(slot["places"], facts) == CARD[name, point]


@pytest.mark.parametrize("name,point", CARD)
def test_t6_the_page_takes_the_card(release, name, point):
    slot, facts = here_of(release(directories(name)), point)
    page_takes_places(slot["places"], facts)


# --- T2: what is listed near -----------------------------------------------------


def absent_answer(body):
    """The answer of the tool for an absent table, field by field."""
    assert without_call(body) == {
        "tool": "listed_near",
        "release_id": body["release_id"],
        "engine": "embedded",
        "status": "NO_DATA",
        "blocks": [],
        "facts": [],
        "payload": {
            "kind": "cafes",
            "categories": CATEGORIES,
            "edition": None,
            "entries": [NO_COUNT],
            "sources": [],
        },
        "caveat_keys": [CAVEAT, "missing_input"],
    }


NEAR_COUNT = {
    ("all_null", NEAR): None,
    ("some_null", NEAR): None,
    ("none_null", NEAR): list(SHOPS),
    ("all_null", FAR): [],
    ("some_null", FAR): [],
    ("none_null", FAR): [],
}


@pytest.fixture
def left_out(monkeypatch):
    from eii_product.api import public_layers as layers

    ids = (*SHOPS, "INVENTED-cafe-b", "INVENTED-cafe-d", "INVENTED-cafe-b-other")
    monkeypatch.setattr(
        layers, "LISTED_PLACES_LEFT_OUT", {layers.listed_place_key(k) for k in ids}
    )


def second_directory(name, declared=True):
    def change(tables):
        store = SimpleNamespace(tables=tables)
        tables["pub_place_fsq"] = [
            listed(
                store,
                key,
                lat=north_of(NEAR, i + 1)[0],
                category_ids=CAFE if context else "",
            )
            for i, (key, context) in enumerate(zip(SHOPS, RELEASES[name], strict=True))
        ]
        own_source(tables, "pub_place_fsq", SECOND)
        if not declared:
            tables["release_manifest"] = [
                row
                for row in tables["release_manifest"]
                if row["table_name"] != "pub_place_fsq"
            ]

    return change


@pytest.mark.parametrize("name,point", NEAR_COUNT)
def test_t2_listed_near_gives_no_count_over_a_withheld_row(
    release, name, point, left_out
):
    body = near(release(second_directory(name)), point)
    members = NEAR_COUNT[name, point]
    if members is None:
        absent_answer(body)
        absent = near(release(second_directory(name, declared=False)), point)
        assert without_call(body) == without_call(absent)
        return
    first, *listed = body["payload"]["entries"]
    assert body["status"] == "OK"
    assert first == {"entry": "count", "status": "OK", "fact_id": first["fact_id"]}
    assert value(body, first) == len(members)
    assert [entry["id"] for entry in listed] == members
    assert body["payload"]["edition"] == EDITION
    assert [s["sourceId"] for s in body["payload"]["sources"]] == [SECOND]


@pytest.mark.parametrize("name,point", NEAR_COUNT)
def test_t6_the_page_takes_listed_near(release, name, point, left_out):
    page_takes_listed_near(near(release(second_directory(name)), point))


# --- T3: districts side by side --------------------------------------------------

EAST = {"a": "0.5", "b": "1.5", "c": "5.5", "d": "7.5"}
COMPARE = {
    "none_withheld": ({}, True),
    "one_withheld_in_one_of_three": ({"b": {"category_ids": ""}}, False),
    "withheld_in_a_district_not_asked": ({"d": {"category_ids": ""}}, True),
    "withheld_of_another_kind": (
        {"b-other": {"category_ids": FOOD}},
        True,
    ),
}


def districts(changed):
    """Three asked districts with one proven cafe each, and the changed rows."""
    keys = []

    def change(tables):
        store = SimpleNamespace(tables=tables)
        keys[:] = district_tables(store)
        rows = {letter: {} for letter in "abc"} | changed
        tables["pub_place_fsq"] = [
            listed(store, "INVENTED-cafe-" + name, lon=Decimal(EAST[name[0]]), **row)
            for name, row in rows.items()
        ]
        own_source(tables, "pub_place_fsq", SECOND)

    return change, keys


def compared(release, name):
    change, keys = districts(COMPARE[name][0])
    served = release(change)
    return call(served, "district_compare", districts=keys[:3], kind="cafes"), keys[:3]


@pytest.mark.parametrize("name", COMPARE)
def test_t3_a_comparison_has_every_count_or_none(release, name, left_out):
    body, _keys = compared(release, name)
    entries = body["payload"]["entries"]
    credits = sorted(source["sourceId"] for source in body["payload"]["sources"])
    # The residents and their credits stay in every case.
    assert [value(body, entries[i]["residents"]) for i in (0, 1)] == [100, 300]
    assert [entries[i]["residents"]["bar"] for i in (0, 1)] == [333, 1000]
    assert entries[2]["residents"] == MISSING
    if COMPARE[name][1]:
        assert [entry["listed"]["status"] for entry in entries] == ["OK", "OK", "OK"]
        assert [value(body, entry["listed"]) for entry in entries] == [1, 1, 1]
        assert [entry["listed"]["bar"] for entry in entries] == [1000, 1000, 1000]
        assert [[m["id"] for m in entry["members"]] for entry in entries] == [
            ["INVENTED-cafe-a"],
            ["INVENTED-cafe-b"],
            ["INVENTED-cafe-c"],
        ]
        assert credits == sorted([BORDERS, CENSUS, SECOND])
        return
    # No district has a count, a bar or a member, and the directory no credit.
    assert [entry["listed"] for entry in entries] == [MISSING, MISSING, MISSING]
    assert [entry["members"] for entry in entries] == [[], [], []]
    assert credits == sorted([BORDERS, CENSUS])
    assert {fact["fact_id"] for fact in body["facts"]} == {
        entries[i]["residents"]["fact_id"] for i in (0, 1)
    }


@pytest.mark.parametrize("name", COMPARE)
def test_t6_the_page_takes_the_comparison(release, name, left_out):
    page_takes_district_compare(*compared(release, name))


# --- T4: empty in the first directory, held in the second (L-7327) ---------------

# One reviewed identifier of the second directory for each kind that can be asked.
IDENTIFIERS = {
    kind: next(
        identifier
        for identifier, category in json.loads(
            Path(place_reads.__file__).with_name("place_categories.json").read_bytes()
        )["categories"]
        if category in words
    )
    for kind, words in KINDS.items()
}


def second_only(tables, kind, lon):
    """The one row of the first directory is unreviewed, far away and of a kind
    that nobody asks. The second lists one place of the asked kind at ``lon``."""
    seed = tables["pub_place"][0]
    tables["pub_place"] = [
        shop(seed, SHOPS[0], (1, 7.5), None, category="INVENTED-museum")
    ]
    tables["pub_place_fsq"] = [
        listed(
            SimpleNamespace(tables=tables),
            OTHER,
            category_ids=IDENTIFIERS[kind],
            lat=north_of(NEAR, 1)[0],
            lon=Decimal(lon),
        )
    ]
    own_source(tables, "pub_place", DIRECTORY)
    own_source(tables, "pub_place_fsq", SECOND)


@pytest.mark.parametrize("kind", KINDS)
def test_t4_the_list_counts_what_only_the_other_directory_lists(release, kind):
    served = release(lambda tables: second_only(tables, kind, "1"))
    slot, facts = here_of(served, NEAR)
    counts = {c["table"]: c["fact_id"] for c in slot["places"]["counts"]}
    assert set(counts) == {"pub_place_fsq"}
    assert facts[counts["pub_place_fsq"]]["value"] == 1
    body = near(served, NEAR, kind)
    first, *members = body["payload"]["entries"]
    assert value(body, first) == 1
    assert [entry["id"] for entry in members] == [OTHER]
    assert [s["sourceId"] for s in body["payload"]["sources"]] == [SECOND]
    page_takes_listed_near(body)


@pytest.mark.parametrize("kind", KINDS)
def test_t4_a_district_counts_what_only_the_other_directory_lists(release, kind):
    keys = []

    def change(tables):
        keys[:] = district_tables(SimpleNamespace(tables=tables))
        second_only(tables, kind, EAST["b"])

    served = release(change)
    body = call(served, "district_compare", districts=keys[:3], kind=kind)
    entries = body["payload"]["entries"]
    assert [value(body, entry["listed"]) for entry in entries] == [0, 1, 0]
    credits = {source["sourceId"] for source in body["payload"]["sources"]}
    assert SECOND in credits and DIRECTORY not in credits
    page_takes_district_compare(body, keys[:3])


# --- T5: the scan of places ------------------------------------------------------


def test_t5_the_scan_names_no_place_of_an_unproven_context():
    store, context, request, _routes = fixture()
    row = records(store, "places")[0]
    replace_rows(
        store,
        "places",
        [
            dict(row, place_id="SYN-unproven", display_context=None),
            dict(row, place_id="SYN-proven", display_context="outside"),
        ],
    )
    result = scan_places(store, request, context)
    assert result.status == "OK"
    assert [place.place_id for place in result.payload.places] == ["SYN-proven"]


# --- T7: any mix of contexts, confidence, kinds and positions --------------------

ROW = st.tuples(
    st.sampled_from([None, "outside", "absorbed", "showcase"]),
    st.sampled_from([Decimal("0.6999"), Decimal("0.7000"), Decimal("0.9000")]),
    st.sampled_from(["cafe", "restaurant"]),
    st.booleans(),
)


def mixed(rows):
    def change(tables):
        seed, other = tables["pub_place"][0], tables["pub_place_fsq"][0]
        tables["pub_place"] = [
            shop(
                seed,
                f"INVENTED-mixed-{chr(97 + index)}",
                north_of(NEAR if inside else ELSEWHERE, index + 1),
                context,
                confidence=confidence,
                category=kind,
            )
            for index, (context, confidence, kind, inside) in enumerate(rows)
        ] or [shop(seed, "INVENTED-mixed-far", ELSEWHERE, "outside")]
        tables["pub_place_fsq"] = [
            {**other, "lat": ELSEWHERE[0], "lon": ELSEWHERE[1], "fsq_place_id": OTHER}
        ]
        own_source(tables, "pub_place", DIRECTORY)
        own_source(tables, "pub_place_fsq", SECOND)

    return change


def judged(rows):
    """Of the rows of a count: None when one is withheld, else the shown ones."""
    if any(context is None for context, _confidence, _kind, _inside in rows):
        return None
    return sum(
        context == "outside" and confidence >= Decimal("0.7")
        for context, confidence, _kind, _inside in rows
    )


@settings(max_examples=30, deadline=None)
@given(rows=st.lists(ROW, max_size=6))
def test_t7_a_served_count_is_the_shown_rows_or_there_is_none(tmp_path_factory, rows):
    served, ledger = in_memory(tmp_path_factory.mktemp("mixed"), mixed(rows))
    try:
        slot, facts = here_of(served, NEAR)
    finally:
        ledger.close()
    reach = [row for row in rows if row[3]]
    places = slot["places"]
    counts = {c["table"]: facts[c["fact_id"]]["value"] for c in places["counts"]}
    listed = sum(item["table"] == "pub_place" for item in places["items"])
    whole = judged(rows)
    expected = None if whole is None else judged(reach)
    assert counts.get("pub_place") == expected
    assert (DIRECTORY in source_ids(places)) == (expected is not None)
    assert listed == (expected or 0)
    assert counts["pub_place_fsq"] == 0 and SECOND in source_ids(places)
    page_takes_places(places, facts)


LISTING = st.tuples(
    st.lists(
        st.sampled_from([CAFE, COFFEE, FOOD, WITHHELD, "INVENTED-unknown"]), max_size=5
    ),
    st.sampled_from(["INVENTED Plain", "INVENTED 7", "INVENTED 1\u0661"]),
    st.booleans(),
    st.booleans(),
)


@settings(max_examples=30, deadline=None)
@given(rows=st.lists(LISTING, min_size=1, max_size=6))
def test_t8_shown_members_of_the_kind_or_no_count(tmp_path_factory, rows):
    from unittest.mock import patch

    from product.tests.test_tools_http import CardStore

    from eii_product.api import public_layers as layers

    store = CardStore()
    places = [
        listed(
            store,
            f"INVENTED-listing-{i}",
            category_ids=";".join(ids),
            name=name,
            lat=north_of(NEAR if inside else ELSEWHERE, i + 1)[0],
            lon=Decimal(1) if inside else ELSEWHERE[1],
        )
        for i, (ids, name, inside, _flag) in enumerate(rows)
    ]
    keys = {
        layers.listed_place_key(p["fsq_place_id"])
        for p, r in zip(places, rows, strict=True)
        if r[3]
    }

    def change(tables):
        tables["pub_place_fsq"] = places
        own_source(tables, "pub_place_fsq", SECOND)

    with patch.object(layers, "LISTED_PLACES_LEFT_OUT", keys):
        served, ledger = in_memory(tmp_path_factory.mktemp("listed"), change)
        try:
            body = near(served, NEAR)
            layer = served.get("/api/layers/public_places").json()["payload"]["layers"][
                0
            ]
        finally:
            ledger.close()
    page_takes_listed_near(body)
    if any(inside and flag and not ids for ids, _name, inside, flag in rows):
        absent_answer(body)
        return
    shown = {f["feature_id"].removeprefix("public_places:") for f in layer["features"]}
    expected = {
        f"INVENTED-listing-{i}"
        for i, (ids, _name, inside, _flag) in enumerate(rows)
        if inside and {CAFE, COFFEE}.intersection(ids)
    } & shown
    first, *members = body["payload"]["entries"]
    assert first["status"] == "OK"
    assert value(body, first) == len(expected) == len(members)
    assert {row["id"] for row in members} == expected
    assert [s["sourceId"] for s in body["payload"]["sources"]] == [SECOND]


# --- T1 for the second directory, with its own reason (decision 0233) ------------


@pytest.mark.parametrize("categories", ["", "INVENTED-shop"], ids=["none", "one"])
def test_t1_the_second_directory_is_left_out_over_its_own_withheld_row(
    release, monkeypatch, categories
):
    """The listed place that is left out by its key while it has no category:
    the card gives no count of the second directory, and the first is whole."""
    from eii_product.api import public_layers as layers

    left_out = frozenset({layers.listed_place_key(OTHER)})
    monkeypatch.setattr(layers, "LISTED_PLACES_LEFT_OUT", left_out)

    def change(tables):
        directories("none_null")(tables)
        tables["pub_place_fsq"] = [
            {**row, "category_ids": categories} for row in tables["pub_place_fsq"]
        ]

    slot, facts = here_of(release(change), NEAR)
    whole = CARD["none_null", NEAR]
    first = {
        "gap": ("covered", None),
        "counts": [("pub_place", 3)],
        "items": whole["items"][:3],
        "credits": [DIRECTORY],
        "chains": ["lin_pub_place"],
    }
    assert seen(slot["places"], facts) == (whole if categories else first)
    page_takes_places(slot["places"], facts)
    # Its own row lies beside NEAR alone: elsewhere its 0 stays (decision 0233).
    slot, facts = here_of(release(change), FAR)
    assert seen(slot["places"], facts) == TRUE_ZERO
