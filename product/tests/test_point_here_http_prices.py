"""Invented point-read cases; split without changing the cases."""

import importlib
import json
from dataclasses import replace
from decimal import Decimal

import public_release_fixture
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.point_context_http_support import (
    OVERLAP,
    UNCOVERED,
    altered,
    answered,
    area,
    ask,
    in_memory,
    positions,
    unmounted,
)
from product.tests.point_here_http_support import (
    BARE,
    EMPTY,
    LAND,
    METHOD_KEYS,
    NEIGHBOUR,
    RANGE_ENDS,
    SLOTS,
    SPOT,
    _chain,
    _first,
    _no_parcels_and_no_zoning,
    _price_of_an_unknown_basis,
    _price_parity,
    _published_ranges,
    _rows,
    here_of,
    public,
    source_ids,
    value_of,
    widen,
    world,
)
from product.tests.point_here_http_support import client as client
from product.tests.point_here_http_support import homes as homes
from product.tests.point_here_http_support import wide as wide
from product.tests.public_http_support import Client
from product.tests.test_tools_http import CardStore
from public_release_fixture import SOURCE_ID, ZONE_SOURCE
from shapely.geometry import box

from eii_core.facts import fact_id

PRICE_ENDS = (
    ("fact_id", "guide_price_class"),
    ("published_fact_id", "guide_price_published"),
)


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
        patch.setattr(
            public_release_fixture.public_only, "_refuse_land_price", lambda row: None
        )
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
