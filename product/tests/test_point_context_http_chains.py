"""Invented point-read cases; split without changing the cases."""

import json
from collections import deque
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.point_context_http_support import (
    APART,
    FAR,
    HERO,
    NO_ELECTRICITY,
    NORTH,
    OVERLAP,
    RING,
    altered,
    answered,
    area,
    as_before,
    ask,
    bound,
    copied,
    facts_of,
    kept_for,
    named_in,
    point_parity,
    positions,
    refused_chain,
    released,
    rewritten,
    second_publisher,
    shown,
    tables_with,
    without_ids,
)
from product.tests.point_context_http_support import client as client
from product.tests.point_context_http_support import made as made
from product.tests.point_context_http_support import mounted as mounted
from product.tests.public_http_support import Client
from product.tests.test_shapes_http import refused
from public_release_fixture import (
    POINT_CATCH,
    POINT_CENTRES,
    POINT_SHOWN,
    POINT_ST_N,
    POINT_ST_S,
    POINT_STATIONS,
    POINT_TIE_N,
    POINT_TIE_S,
    SOURCE_ID,
    ZONE_SOURCE,
)

from eii_product.api.public_layers import read_layer
from eii_product.api.release import method_key_of
from eii_product.store.protocol import StoreRefusal

# --- A source lost in a later read ---------------------------------------------


def lost_line(lineage, source_id=ZONE_SOURCE):
    """The later read of one chain, without the line of one of its publishers."""

    def change(rows):
        if {row["lineage_id"] for row in rows} != {lineage}:
            return rows
        assert [row["source_id"] for row in rows].count(source_id) == 1
        return [row for row in rows if row["source_id"] != source_id]

    return change


# The pin, its closed distance, the chain that loses a line, and the slot of
# the Fact whose chain is opened.
LOST = {
    "count of two publishers": (NORTH, 250, "lin_pub_health_centre", "within"),
    "publisher that no station has": (RING, 500, "lin_pub_rail_plan", "station"),
}


def lost_case(client, name):
    """The pin of one case, the chain that loses a line, and a Fact of that chain."""
    point, cutoff, lineage, slot = LOST[name]
    good = area(client, point, "distance", cutoff)
    payload = answered(ask(client, good))["payload"]
    if slot == "station":
        assert {s["sourceId"] for s in payload[slot]["sources"]} == {SOURCE_ID}
        return good, lineage, payload[slot]["fact_ids"][0]
    # Every Fact is bound to the first publisher; the count looked at both.
    assert payload["nearest"]["keys"] == [POINT_TIE_N]
    assert [item["key"] for item in payload[slot]["items"]] == [
        POINT_TIE_N,
        POINT_SHOWN,
    ]
    assert {s["sourceId"] for s in payload[slot]["sources"]} == {
        SOURCE_ID,
        ZONE_SOURCE,
    }
    return good, lineage, payload[slot]["count_fact_id"]


@pytest.mark.parametrize("name", LOST)
def test_line_lost_in_the_later_read_gives_no_answer(
    client, mounted, monkeypatch, name
):
    """A chain is whole when the Facts are prepared, or there is no answer."""
    good, lineage, _key = lost_case(client, name)
    altered(monkeypatch, mounted[1], "sector_facts_lineage", lost_line(lineage))
    refused_chain(mounted, good)


def opened_without(held, client, key, lineage, monkeypatch):
    """The chain of one Fact opens whole; without a line it is refused."""
    app, store, ledger, _rows = held
    path = "/api/facts/" + key + "/lineage"
    whole = answered(client.get(path))
    assert whole["lineage"]["sourceIds"] == [SOURCE_ID, ZONE_SOURCE]
    assert sorted(s["sourceId"] for s in whole["sources"]) == [SOURCE_ID, ZONE_SOURCE]
    altered(monkeypatch, store, "sector_facts_lineage", lost_line(lineage))
    before = (ledger.row_count(), app.state.sessions.count)
    opened = client.get(path)
    assert opened.status_code == 500
    refused(opened, 500, "INTERNAL")
    assert opened.json()["error"]["message_key"] == "chain_refused"
    assert (ledger.row_count(), app.state.sessions.count) == before


@pytest.mark.parametrize("name", LOST)
def test_line_lost_when_a_chain_is_opened_is_refused(
    client, mounted, monkeypatch, name
):
    """A chain is whole when it is opened, or it is refused like a broken one."""
    _good, lineage, key = lost_case(client, name)
    opened_without(mounted, client, key, lineage, monkeypatch)


def test_line_lost_from_a_chain_that_a_layer_has_shown_is_refused(
    tmp_path, monkeypatch
):
    """The multiple of a point answer is opened whole, whoever showed it first."""
    change = tables_with({"fact_lineage": second_publisher})
    with released(tmp_path / "shown", change) as held:
        visitor = Client(held[0])
        layer = answered(visitor.get("/api/layers/zone_electricity_growth"))
        shown_first = {
            feature["fact_id"] for feature in layer["payload"]["layers"][0]["features"]
        }
        body = answered(ask(visitor, area(visitor, RING)))
        (multiple,) = body["payload"]["multiple"]
        assert multiple["state"] == "ok" and multiple["fact_id"] in shown_first
        opened_without(
            held, visitor, multiple["fact_id"], "lin_pub_zone_utility", monkeypatch
        )


def test_no_part_of_a_chain_is_ever_enough(client, mounted):
    """Any distance or count of an answer, any part of its chain, either read."""
    app, store, ledger, rows = mounted
    good = area(client, NORTH, "distance", 250)
    body = answered(ask(client, good))
    facts = [fact for fact in body["facts"] if fact["unit"] != "ratio"]
    assert sorted(
        {f["lineage_ref"] for f in as_before(body)["facts"] if f["unit"] != "ratio"}
    ) == [
        "lin_pub_health_centre",
        "lin_pub_rail_plan",
    ]
    # The Facts of ``here`` are drawn with them: eleven chains, including residents.
    assert len({fact["lineage_ref"] for fact in facts}) == 11
    assert "lin_pub_population_municipality" in {fact["lineage_ref"] for fact in facts}

    @settings(deadline=None)
    @given(data=st.data())
    def never(data):
        fact = facts[data.draw(st.integers(0, len(facts) - 1))]
        named = sorted(
            row["source_id"]
            for row in rows["fact_lineage"]
            if row["lineage_id"] == fact["lineage_ref"]
        )
        kept = data.draw(st.sets(st.sampled_from(named), max_size=len(named) - 1))

        def part(found):
            if {row["lineage_id"] for row in found} != {fact["lineage_ref"]}:
                return found
            return [row for row in found if row["source_id"] in kept]

        before = (ledger.row_count(), app.state.sessions.count)
        with pytest.MonkeyPatch.context() as patch:
            altered(patch, store, "sector_facts_lineage", part)
            opened = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
            asked = ask(Client(app), good)
        for response in (opened, asked):
            assert response.status_code == 500
            refused(response, 500, "INTERNAL")
            assert response.json()["error"]["message_key"] == "chain_refused"
        assert (ledger.row_count(), app.state.sessions.count) == before

    never()


@pytest.fixture(scope="module", params=sorted(NO_ELECTRICITY))
def unlit(request, tmp_path_factory):
    """A release that declares the utility table and holds no electricity row."""
    change = tables_with({"pub_zone_utility": NO_ELECTRICITY[request.param]})
    with released(tmp_path_factory.mktemp("point-unlit"), change) as held:
        yield held


def test_table_without_electricity_is_an_absence(unlit, client):
    """No eligible row is no multiple; the other three reads answer as always."""
    usual = answered(ask(client, area(client, OVERLAP)))
    assert [row["state"] for row in usual["payload"]["multiple"]] == ["ok", "ok"]
    served = Client(unlit[0])
    body = answered(ask(served, area(served, OVERLAP)))
    assert body["status"] == "OK"
    payload = body["payload"]
    assert payload["multiple"] == [
        {
            "zone_key": "zone:INVENTED-zone-" + key,
            "state": "no_multiple",
            "reason": "missing_input",
            "fact_id": None,
            "year_before": None,
            "year_after": None,
        }
        for key in "cd"
    ]
    assert payload["series"] == []
    for slot in ("zone", "nearest", "within", "station", "sources"):
        assert without_ids(payload[slot]) == without_ids(usual["payload"][slot])
    assert shown(body) == [pair for pair in shown(usual) if pair[0] != "ratio"]


def test_hero_layer_without_electricity_answers_as_before(unlit):
    """The layer of the same release keeps the answer that it had."""
    layer = Client(unlit[0]).get("/api/layers/zone_electricity_growth")
    assert layer.status_code == 500
    refused(layer, 500, "INTERNAL")
    assert layer.json()["error"]["message_key"] == "input_key_missing"


CONTRADICTED = {
    "totals without their rows": (
        "sector_facts_utility",
        lambda rows: [],
        "chain_refused",
    ),
    "rows without their totals": (
        "sector_facts_utility_national",
        lambda rows: [],
        "input_key_missing",
    ),
    "rows with one national year": (
        "sector_facts_utility_national",
        lambda rows: rows[:1],
        "input_key_missing",
    ),
}


@pytest.mark.parametrize("name", CONTRADICTED)
def test_utility_rows_that_contradict_each_other_give_no_answer(
    client, mounted, monkeypatch, name
):
    """Rows without totals, or totals without rows, are no absence."""
    query, change, code = CONTRADICTED[name]
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(monkeypatch, mounted[1], query, change)
    refused_chain(mounted, good, code)


# --- A credit belongs to its own row -------------------------------------------


@pytest.fixture(scope="module")
def two_station_publishers(tmp_path_factory):
    """Centres of one publisher; the southern station of the tie has the other."""
    changes = {
        "pub_health_centre": lambda rows: [
            {**row, "source_id": SOURCE_ID} for row in rows
        ],
        "pub_rail_plan": rewritten("feature_key", POINT_ST_S, source_id=ZONE_SOURCE),
    }
    folder = tmp_path_factory.mktemp("point-stations")
    with released(folder, tables_with(changes)) as held:
        yield held


def test_binding_of_a_station_is_the_one_of_its_own_row(two_station_publishers):
    """Two stations tie; the dated source of the one is refused for the other."""
    app, _store, ledger, _rows = two_station_publishers
    mount = app.state.release_mount
    visitor = Client(app)
    body = answered(ask(visitor, area(visitor, RING)))
    station = body["payload"]["station"]
    assert station["keys"] == [POINT_ST_N, POINT_ST_S]
    north, south = (bound(visitor, body, key) for key in station["fact_ids"])
    assert (north[1].rowSourceId, north[1].rowRetrievalDate) == (
        SOURCE_ID,
        "2026-01-02",
    )
    assert (south[1].rowSourceId, south[1].rowRetrievalDate) == (
        ZONE_SOURCE,
        "2026-02-03",
    )
    assert list(mount.checked([north, south])) == station["fact_ids"]
    neighbour = north[1].model_copy(
        update={
            "rowSourceId": south[1].rowSourceId,
            "rowRetrievalDate": south[1].rowRetrievalDate,
        }
    )
    before = (ledger.row_count(), app.state.sessions.count)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.checked([(north[0], neighbour)])
    assert (ledger.row_count(), app.state.sessions.count) == before


def test_neighbour_that_the_server_itself_names_gives_no_answer(
    two_station_publishers, monkeypatch
):
    """The same through the tool: the binding that the server makes is checked."""
    mount = two_station_publishers[0].state.release_mount
    visitor = Client(two_station_publishers[0])
    good = area(visitor, RING)
    station = answered(ask(visitor, good))["payload"]["station"]
    assert station["keys"] == [POINT_ST_N, POINT_ST_S]
    present = mount._row_source

    def of_the_neighbour(metric, key):
        return present(metric, POINT_ST_S if key == POINT_ST_N else key)

    assert present("station_distance", POINT_ST_N) == (SOURCE_ID, "2026-01-02")
    assert of_the_neighbour("station_distance", POINT_ST_N) == (
        ZONE_SOURCE,
        "2026-02-03",
    )
    monkeypatch.setattr(mount, "_row_source", of_the_neighbour)
    refused_chain(two_station_publishers, good)


def recast(fact, binding, **changes):
    """The Fact with other fields, under the identifier that its binding gives."""
    from eii_core.facts import fact_id

    other = fact.model_copy(update=changes)
    identifier = fact_id(
        release_id=other.release_id,
        metric_key=binding.metricKey,
        geography=other.geography,
        period=other.period,
        qualifiers=binding.qualifiers,
    )
    return other.model_copy(update={"fact_id": identifier})


def retold(fact, binding, **values):
    """Another binding, and the Fact under the identifier of that binding."""
    other = binding.model_copy(update=values)
    return recast(fact, other), other


def unbound(fact, binding):
    from eii_product.api.release import Binding

    return fact, Binding(metricKey=binding.metricKey, qualifiers=binding.qualifiers)


# The slot of the Fact, the change of the pair, and the reason of its refusal.
NOT_ITS_ROW = {
    "chain of another table": (
        "nearest",
        lambda fact, binding: (
            fact.model_copy(update={"lineage_ref": "lin_pub_rail_plan"}),
            binding,
        ),
        "chain_refused",
    ),
    "period of another row": (
        "nearest",
        lambda fact, binding: (recast(fact, binding, period="2024"), binding),
        "chain_refused",
    ),
    "identifier of another Fact": (
        "nearest",
        lambda fact, binding: (
            fact.model_copy(update={"fact_id": "f_" + "0" * 32}),
            binding,
        ),
        "chain_refused",
    ),
    "feature that the release does not hold": (
        "nearest",
        lambda fact, binding: retold(
            fact, binding, qualifiers={"feature_key": "fea-0000000000000000"}
        ),
        "chain_refused",
    ),
    "feature that is no centre": (
        "nearest",
        lambda fact, binding: retold(
            fact, binding, qualifiers={"feature_key": POINT_CATCH}
        ),
        "chain_refused",
    ),
    "distance of no feature": (
        "nearest",
        lambda fact, binding: retold(fact, binding, qualifiers={}),
        "chain_refused",
    ),
    "count of one feature": (
        "within",
        lambda fact, binding: retold(
            fact, binding, qualifiers={"feature_key": POINT_TIE_N}
        ),
        "chain_refused",
    ),
    "count of the second publisher": (
        "within",
        lambda fact, binding: (
            fact,
            binding.model_copy(
                update={"rowSourceId": ZONE_SOURCE, "rowRetrievalDate": "2026-02-03"}
            ),
        ),
        "chain_refused",
    ),
    "count without the binding of a point": ("within", unbound, "metric_unbound"),
    "count of an apportioned area": (
        "within",
        lambda fact, binding: (
            fact.model_copy(
                update={
                    "geography": {
                        **fact.geography,
                        "apportioned_from": "municipality:INVENTED",
                    }
                }
            ),
            binding,
        ),
        "chain_refused",
    ),
    # Refused on any code: the binding of a point is of the three metrics alone.
    "binding of a point for another metric": (
        "within",
        lambda fact, binding: (
            fact,
            binding.model_copy(update={"metricKey": "ranked_ratio"}),
        ),
        "metric_unbound",
    ),
}


@pytest.mark.parametrize("name", NOT_ITS_ROW)
def test_binding_that_is_not_of_its_own_row_is_refused(client, mounted, name):
    """A Fact is bound to the verified row of its feature, or it is refused."""
    app, _store, ledger, _rows = mounted
    mount = app.state.release_mount
    slot, change, reason = NOT_ITS_ROW[name]
    body = answered(ask(client, area(client, RING)))
    payload = body["payload"]
    key = payload["within"]["count_fact_id"]
    if slot == "nearest":
        nearest = payload["nearest"]
        key = nearest["fact_ids"][nearest["keys"].index(POINT_TIE_N)]
    fact, binding = bound(client, body, key)
    assert list(mount.checked([(fact, binding)])) == [key]
    before = (ledger.row_count(), app.state.sessions.count)
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        mount.checked([change(fact, binding)])
    assert (ledger.row_count(), app.state.sessions.count) == before


class Slotted:
    """An object that keeps one value without a dictionary of its own."""

    __slots__ = ("at",)

    def __init__(self, at):
        self.at = at


def test_walk_finds_a_position_that_is_kept(tmp_path, made):
    """The walk itself: a text, a number or a key at any depth is found."""
    with copied(made, tmp_path / "walk") as held:
        app = held[0]
        good = area(Client(app), APART)
        assert named_in(kept_for(app), good, APART) == ([], [])
        hidden = {
            "text below a seat": {"INVENTED-seat": {"f_invented": [(good,)]}},
            "key": {good.split("/")[5]: None},
            "number": {"INVENTED-seat": [{"at": Decimal(str(APART[1]))}]},
            "slot": [Slotted(APART[0])],
            "field": SimpleNamespace(at=SimpleNamespace(area_id=good)),
            "bytes": (good.encode(),),
            "queue": deque([{"at": APART[0]}]),
        }
        for name, value in hidden.items():
            with pytest.MonkeyPatch.context() as patch:
                patch.setitem(app.state.release_mount.citations, "INVENTED", value)
                assert named_in(kept_for(app), good, APART) != ([], []), name
        assert named_in(kept_for(app), good, APART) == ([], [])


def test_session_keeps_no_position(tmp_path, made, capfd, caplog):
    """After an answer with Facts nothing kept for the seat names the place."""
    with copied(made, tmp_path / "kept") as held:
        app, _store, ledger, _rows = held
        visitor = Client(app)
        good = area(visitor, APART)
        capfd.readouterr()
        caplog.clear()
        body = answered(ask(visitor, good))
        assert sorted({fact["unit"] for fact in as_before(body)["facts"]}) == [
            "count",
            "metres",
            "ratio",
        ]
        # The walk below also covers the Facts of the part ``here``.
        assert len(body["facts"]) > len(as_before(body)["facts"])
        # The answer itself keeps the identifier in the geography of its Facts.
        assert good in {fact["geography"].get("area_id") for fact in body["facts"]}
        seat = app.state.sessions.shapes(visitor.cookies["eii_session"]).seat
        for opened in (False, True):
            leaves = kept_for(app)
            # The walk reaches what is kept for this seat: its key, each Fact.
            assert seat in leaves
            assert {fact["fact_id"] for fact in body["facts"]} <= set(leaves)
            assert named_in(leaves, good, APART) == ([], [])
            if opened:
                break
            for fact in body["facts"]:
                path = "/api/facts/" + fact["fact_id"] + "/lineage"
                assert visitor.get(path).status_code == 200
        written = capfd.readouterr()
        for text in (
            json.dumps(ledger.rows()),
            written.out,
            written.err,
            caplog.text,
        ):
            assert [found for found in positions(good, APART) if found in text] == []


def credit(row):
    """The wire form of one source of the release's own registry."""
    return dict(
        sourceId=row["source_id"],
        kind=row["kind"],
        inputClass="public",
        publisher=row["publisher"],
        datasetOrPage=row["title"],
        licenceOrTerms=row["licence"],
        licenceBasis=row["licence_basis"],
        termsWords=row["terms_words"],
        termsReadOn=row["terms_read_on"],
        retrievalDate=str(row["retrieved_on"]),
        sha256=row["sha256"],
        publisherPage=None,
    )


def chain_of(held, fact, binding):
    """The body of the chain of one Fact, written out from the release's rows."""
    _app, store, _ledger, rows = held
    lines = [
        row for row in rows["fact_lineage"] if row["lineage_id"] == fact["lineage_ref"]
    ]
    (transform,) = {row["transform"] for row in lines}
    (table,) = {row["table_name"] for row in lines}
    method, version = transform.rsplit("@", 1)
    named = sorted({row["source_id"] for row in lines})
    registry = {row["source_id"]: row for row in rows["source_registry"]}
    return {
        "fact_id": fact["fact_id"],
        "release_id": store.release_id,
        "lineage": {
            "lineageId": fact["lineage_ref"],
            "releaseId": store.release_id,
            "tableName": table,
            "method": method,
            "methodVersion": version,
            "sourceIds": named,
            "inputClasses": ["public"],
        },
        "sources": [credit(registry[source_id]) for source_id in named],
        "binding": {"presentation": "ordinary", **binding},
        "method_key": method_key_of(binding["metricKey"]),
    }


def test_every_chain_of_an_answer_opens_for_its_seat_alone(tmp_path, made):
    """The body of each chain, field by field; another seat is told nothing."""
    with copied(made, tmp_path / "chains") as held:
        app = held[0]
        visitor = Client(app)
        body = answered(ask(visitor, area(visitor, RING)))
        payload = body["payload"]
        own = {"calculation": "MTH-127", "calculationVersion": "MTH-127-v1"}
        dated = {SOURCE_ID: "2026-01-02", ZONE_SOURCE: "2026-02-03"}
        bindings = {
            payload["within"]["count_fact_id"]: {
                **own,
                "metricKey": "centres_in_radius",
                "qualifiers": {},
                "rowSourceId": SOURCE_ID,
                "rowRetrievalDate": dated[SOURCE_ID],
            },
            payload["multiple"][0]["fact_id"]: {
                "metricKey": "ranked_ratio",
                "qualifiers": {"utility": "electricity"},
            },
        }
        for metric, rows, pairs in (
            (
                "centre_distance",
                POINT_CENTRES,
                [(item["key"], item["fact_id"]) for item in payload["within"]["items"]],
            ),
            (
                "station_distance",
                POINT_STATIONS,
                zip(
                    payload["station"]["keys"],
                    payload["station"]["fact_ids"],
                    strict=True,
                ),
            ),
        ):
            for key, identifier in pairs:
                bindings[identifier] = {
                    **own,
                    "metricKey": metric,
                    "qualifiers": {"feature_key": key},
                    "rowSourceId": rows[key][1],
                    "rowRetrievalDate": dated[rows[key][1]],
                }
        body = as_before(body)
        assert set(bindings) == set(facts_of(body)) and len(bindings) == 9
        other = Client(app)
        assert answered(ask(other, area(other, OVERLAP)))["facts"]
        assert "eii_session" in other.cookies
        for identifier, fact in facts_of(body).items():
            path = "/api/facts/" + identifier + "/lineage"
            assert answered(visitor.get(path)) == chain_of(
                held, fact, bindings[identifier]
            )
            for stranger in (other, Client(app)):
                refused(stranger.get(path), 404, "NOT_FOUND")


# --- The two stores are compared by value --------------------------------------


@pytest.mark.parametrize("unit", ["metres", "count", "ratio"])
def test_parity_compares_the_value_of_each_fact(client, mounted, monkeypatch, unit):
    """One value that differs on the second engine alone fails the comparison."""
    from eii_product.tools import point_context as tool

    app, store, _ledger, _rows = mounted
    good = area(client, RING)
    assert point_parity(app, store, good, []).coverage.passed
    present = tool.point_context

    def other(read, *args):
        result = present(read, *args)
        if read.engine != "postgres":
            return result
        facts = list(result.facts)
        place = [fact.unit for fact in facts].index(unit)
        facts[place] = facts[place].model_copy(update={"value": facts[place].value + 1})
        return replace(result, facts=tuple(facts))

    monkeypatch.setattr(tool, "point_context", other)
    with pytest.raises(StoreRefusal, match=r"^field mismatch row=[0-9]+ column=2$"):
        point_parity(app, store, good, [])


# --- Credits of every row that was looked at ------------------------------------


@pytest.mark.parametrize(
    ("release", "slot", "loser"),
    [
        pytest.param("mounted", "nearest", POINT_TIE_S, id="centre that did not win"),
        pytest.param(
            "two_station_publishers",
            "station",
            POINT_ST_S,
            id="station that did not win",
        ),
    ],
)
def test_credits_name_the_publisher_of_every_row_looked_at(
    request, release, slot, loser
):
    """A centre or a station that did not win is credited like one that did."""
    held = request.getfixturevalue(release)
    visitor = Client(held[0])
    payload = answered(ask(visitor, area(visitor, FAR, "walk", 5)))["payload"]
    # No zone and no winner at this point is of the second publisher.
    assert [o["source_id"] for o in payload["zone"]["outlines"]] == [SOURCE_ID]
    assert payload["within"] is None
    for name in ("nearest", "station"):
        assert [s["sourceId"] for s in payload[name]["sources"]] == [SOURCE_ID]
    assert payload[slot]["keys"] and loser not in payload[slot]["keys"]
    assert [s["sourceId"] for s in payload["sources"]] == [SOURCE_ID, ZONE_SOURCE]


def test_multiple_names_the_source_of_the_utility_row(client, mounted, monkeypatch):
    """The multiple is of the utility table; the outline has a source of its own."""
    from eii_product.tools import point_facts

    passed = []
    present = point_facts.electricity_multiple_of_zone

    def seen(multiple):
        passed.append(multiple)
        return present(multiple)

    monkeypatch.setattr(point_facts, "electricity_multiple_of_zone", seen)
    body = answered(ask(client, area(client, RING)))
    (found,) = body["payload"]["zone"]["outlines"]
    assert (found["source_id"], found["retrieval_date"]) == (ZONE_SOURCE, "2026-02-03")
    (multiple,) = passed
    assert multiple.zone_key == "zone:INVENTED-zone-a"
    utility = mounted[0].state.release_mount.rows["pub_zone_utility"]
    assert {row["source_id"] for row in utility} == {SOURCE_ID}
    assert (multiple.source.source_id, multiple.source.retrieval_date) == (
        SOURCE_ID,
        "2026-01-02",
    )


# --- An absence is of the release, never of the store alone ---------------------


def test_utility_reads_that_the_store_alone_emptied_give_no_answer(
    client, mounted, monkeypatch
):
    """No row and no total from the store is no absence of a release that has them."""
    good = area(client, RING)
    (usual,) = answered(ask(client, good))["payload"]["multiple"]
    assert usual["state"] == "ok"
    for query in ("sector_facts_utility", "sector_facts_utility_national"):
        altered(monkeypatch, mounted[1], query, lambda rows: [])
    refused_chain(mounted, good)


OF_THE_LAYER = {"metricKey": "electricity_growth_class", "qualifiers": {}}


OF_THE_POINT = {"metricKey": "ranked_ratio", "qualifiers": {"utility": "electricity"}}


ORDERS = {
    "point first, then the layer": ("point", "layer"),
    "the layer first, then the point": ("layer", "point"),
}


def chain(client, key):
    return answered(client.get("/api/facts/" + key + "/lineage"))


def both(held, order, point=RING):
    """One visitor's pin, then the answer of its point and the layer, in this order."""
    visitor = Client(held[0])
    good = area(visitor, point)
    got = {
        step: answered(visitor.get(HERO) if step == "layer" else ask(visitor, good))
        for step in order
    }
    return visitor, good, got.get("layer"), got.get("point")


def asked_by_the_page(layer):
    """The Fact whose chain the page asks for a group of a layer answer: the
    first of its lineage and metric, in the order of the answer."""
    metric = {
        feature["fact_id"]: feature["metric_key"]
        for feature in layer["payload"]["layers"][0]["features"]
    }
    first = {}
    for fact in layer["facts"]:
        group = (fact["lineage_ref"], metric[fact["fact_id"]])
        first.setdefault(group, fact["fact_id"])
    return list(first.values())


@pytest.fixture(scope="module")
def layer_alone(made, tmp_path_factory):
    """The release and each chain of the layer where nobody asked for a point."""
    with copied(made, tmp_path_factory.mktemp("layer-alone") / "own") as held:
        visitor = Client(held[0])
        layer = answered(visitor.get(HERO))
        yield held[1].release_id, {key: chain(visitor, key) for key in facts_of(layer)}


@pytest.mark.parametrize("name", ORDERS)
def test_fact_of_a_layer_and_of_a_point_answer_opens_as_the_layer_shows_it(
    tmp_path, made, layer_alone, name
):
    """Whichever was asked first, the layer's chains are those of a layer alone."""
    release_id, alone = layer_alone
    with copied(made, tmp_path / "both") as held:
        assert held[1].release_id == release_id
        visitor, _good, layer, body = both(held, ORDERS[name])
        (multiple,) = body["payload"]["multiple"]
        shared = set(facts_of(layer)) & set(facts_of(body))
        assert shared == {multiple["fact_id"]}
        assert asked_by_the_page(layer) == [multiple["fact_id"]]
        assert set(facts_of(layer)) == set(alone)
        for key in facts_of(layer):
            opened = chain(visitor, key)
            assert opened["binding"] == {"presentation": "ordinary", **OF_THE_LAYER}
            assert opened == alone[key]


def test_multiple_that_no_layer_has_shown_opens_as_the_point_answer_binds_it(
    tmp_path,
    made,
):
    """A chain that only a point answer holds keeps the binding of that answer."""
    with copied(made, tmp_path / "alone") as held:
        visitor, _good, _layer, body = both(held, ("point",))
        (multiple,) = body["payload"]["multiple"]
        key = multiple["fact_id"]
        assert multiple["state"] == "ok"
        assert key not in held[0].state.release_mount.emitted
        assert chain(visitor, key) == chain_of(held, facts_of(body)[key], OF_THE_POINT)


def test_line_lost_from_a_chain_that_a_layer_shows_later_is_refused(
    tmp_path, monkeypatch
):
    """The other order: the point first, then the layer; the chain opens whole."""
    change = tables_with({"fact_lineage": second_publisher})
    with released(tmp_path / "shown-later", change) as held:
        visitor, _good, layer, body = both(held, ORDERS["point first, then the layer"])
        (multiple,) = body["payload"]["multiple"]
        assert multiple["state"] == "ok" and multiple["fact_id"] in facts_of(layer)
        opened_without(
            held, visitor, multiple["fact_id"], "lin_pub_zone_utility", monkeypatch
        )


def test_layer_fact_of_another_lineage_gives_its_binding_to_no_kept_chain(
    tmp_path, made, monkeypatch
):
    """The binding of a layer goes only with the lineage that the layer showed."""
    from eii_core.facts import Fact
    from eii_product.api.release import Binding

    with copied(made, tmp_path / "other-lineage") as held:
        visitor, _good, _layer, body = both(held, ("point",))
        key = body["payload"]["multiple"][0]["fact_id"]
        fact = Fact.model_validate(facts_of(body)[key])
        assert fact.lineage_ref == "lin_pub_zone_utility"
        other = fact.model_copy(update={"lineage_ref": "lin_pub_health_centre"})
        monkeypatch.setitem(
            held[0].state.release_mount.emitted, key, (other, Binding(**OF_THE_LAYER))
        )
        assert chain(visitor, key) == chain_of(held, facts_of(body)[key], OF_THE_POINT)


@pytest.mark.parametrize("name", ORDERS)
def test_session_keeps_no_position_beside_a_layer(tmp_path, made, name):
    """After both requests and every opening nothing kept names the place."""
    with copied(made, tmp_path / "walked") as held:
        app = held[0]
        visitor, good, layer, body = both(held, ORDERS[name], APART)
        assert set(facts_of(layer)) & set(facts_of(body))
        for key in facts_of(body):
            chain(visitor, key)
        seat = app.state.sessions.shapes(visitor.cookies["eii_session"]).seat
        leaves = kept_for(app)
        assert seat in leaves
        assert set(facts_of(body)) | set(facts_of(layer)) <= set(leaves)
        assert named_in(leaves, good, APART) == ([], [])


def test_any_order_of_requests_gives_the_shared_fact_one_binding(tmp_path, made):
    """Any order of point and layer requests: the layer's binding once it is shown."""
    with copied(made, tmp_path / "orders") as held:
        mount = held[0].state.release_mount
        visitor, stranger = Client(held[0]), Client(held[0])
        good = area(visitor, RING)

        @settings(deadline=None, max_examples=25)
        @given(steps=st.lists(st.sampled_from(["point", "layer"]), max_size=4))
        def one_binding(steps):
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(mount, "emitted", {})
                patch.setattr(mount, "kept", {})
                key = None
                for step in steps:
                    if step == "layer":
                        # The finished layer is kept once for the life of the
                        # application (decision 0226), the emptied record of its
                        # facts is not: each order makes the layer as a first
                        # request does.
                        shown = mount.layer(
                            read_layer(held[1], HERO.rsplit("/", 1)[1], None)
                        )
                        key = asked_by_the_page(shown)[0]
                    else:
                        body = answered(ask(visitor, good))
                        key = body["payload"]["multiple"][0]["fact_id"]
                path = "/api/facts/" + str(key) + "/lineage"
                if "layer" in steps:
                    expected = {"presentation": "ordinary", **OF_THE_LAYER}
                    assert answered(stranger.get(path))["binding"] == expected
                elif key is not None:
                    expected = {"presentation": "ordinary", **OF_THE_POINT}
                    refused(stranger.get(path), 404, "NOT_FOUND")
                if "point" in steps:
                    assert chain(visitor, key)["binding"] == expected

        one_binding()


def test_the_opening_release_writes_only_kinds_and_units_of_the_build():
    """The browser's invented release cannot drift from what a press may read."""
    from public_release_fixture import _opening_map, fixture_tables

    from eii_product.tools.fact_builder import STORED_UNITS
    from eii_product.tools.point_context import HEALTH_SHAPES, RAIL_SHAPES

    tables = {table.name: _opening_map(table) for table in fixture_tables()}
    for name, shapes in (
        ("pub_health_centre", HEALTH_SHAPES),
        ("pub_rail_plan", RAIL_SHAPES),
    ):
        kinds = {row["feature_kind"] for row in tables[name].rows}
        assert kinds and kinds <= set(shapes)
    units = {row["unit"] for row in tables["pub_census_zone"].rows}
    assert units and units <= set(STORED_UNITS)
    towns = {
        row["municipality_code"]
        for table in tables.values()
        for row in table.rows
        if "municipality_code" in row
    }
    assert towns and towns <= set(map(str, range(1, 9)))


def test_an_unknown_municipality_of_the_licences_is_a_refused_argument(client):
    response = client.post(
        "/api/tools/licence_table",
        json={"trade": "cafes", "municipality_code": "SYN-absent"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert "SYN-absent" not in response.text
