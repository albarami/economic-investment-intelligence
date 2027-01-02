"""Invented point-read cases; split without changing the cases."""

import copy
import importlib
import json
from dataclasses import replace
from decimal import Decimal

import pytest
from fastapi.encoders import jsonable_encoder
from product.tests.point_context_http_support import OVERLAP, answered, area, ask
from product.tests.point_here_http_support import (
    BARE,
    NEIGHBOUR,
    NOTCH,
    RANGE_ENDS,
    SPOT,
    _chain,
    _misnamed,
    _slots,
    _unnamed,
    public,
)
from product.tests.point_here_http_support import wide as wide
from product.tests.public_http_support import Client
from public_release_fixture import POINT_MID, POINT_TIE_N, POINT_TIE_S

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
