"""An area around a named place is made once per application (decision 0230).

A counter shows a making: the routing stand-in counts its calls, and the store
counts its reads of the grid, one for each area that is made. No clock decides.
"""

import dataclasses
import logging
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from queue import Queue

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.public_http_support import Client
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_shapes_http import polygon, refused
from product.tests.test_tools_http import service as service
from public_release_fixture import build_fixture

from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.startup import ServingPolicy, developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.protocol import QueryResult, StoreRefusal
from eii_product.store.registry import PACKAGED
from eii_product.tools.make_area import (
    MakeAreaContext,
    canonical_payload,
    decode_area,
    make_area,
)
from eii_product.tools.public_context_tools import chain
from eii_product.tools.registry import (
    descriptor,
    public_card_descriptors,
    scan_places_descriptor,
    scan_places_parity_cases,
)
from eii_product.tools.routing import (
    ROUTING_TILES_UNAVAILABLE,
    RoutingTilesUnavailable,
)
from eii_product.tools.scan_places import RoutingBinding, ScanPlacesContext

TILES = Path("product/tests/fixtures/tiles")
# Seconds. A wait that runs out fails its test; it never decides a result.
LIMIT = 30
ASKS = "asks"
GRID = "make_area_grid_cells"
PLACES = "resolve_gazetteer"

# The places of the invented release: one with a base cell, at its stored point,
# one without a base cell and one outside the land.
PLACE = "INVENTED-landmark-a"
ONE = Decimal("1.000000")
STEP = Decimal("0.000001")
NOCELL, OUTSIDE = "district:INVENTED-null", "INVENTED-outside"
# More invented places, which the store of these tests adds: longitude, latitude.
# One lies on the zero of latitude; two share one coordinate with the first place.
ZERO, EAST, NORTH = "INVENTED-zero", "INVENTED-east", "INVENTED-north"
ADDED = {
    ZERO: (Decimal("0.5"), Decimal("0")),
    EAST: (Decimal("1.5"), Decimal("1")),
    NORTH: (Decimal("1"), Decimal("1.5")),
}
HOUR, DAY = "INVENTED-hour", "INVENTED-day"

WALK = {"mode": "walk", "cutoff": 5}
BY_KEY = {"place_key": PLACE, **WALK}
BY_POINT = {"latitude": ONE, "longitude": ONE, **WALK}
ASKED = {"latitude": 1.0, "longitude": 1.0, **WALK}
PRESETS = (
    {"mode": "distance", "cutoff": 250},
    {"mode": "walk", "cutoff": 5},
    {"mode": "drive", "cutoff": 10},
)
SITUATION = {"situation": "weekday_lunch", "summer": False}
CLOCK = {"hour_key": HOUR, "day_key": DAY}
CARDS = (
    ("night_lights", {"month_key": "2026-03"}),
    ("population_age_sex", {"split": "none"}),
)
FAULT = RoutingTilesUnavailable(ROUTING_TILES_UNAVAILABLE)
FAULT_SEEN = ("RoutingTilesUnavailable", ROUTING_TILES_UNAVAILABLE)


class _Route:
    """The routing stand-in of `test_routed_areas_http`: it counts its calls.

    Held, it tells `seen` that it makes an area and waits to be let go. A fault
    that is put into `faults` is raised by the next call, after its wait.
    """

    def __init__(self):
        self.calls = []
        self.faults = []
        self.held = False
        self.seen = Queue()
        self.let_go = threading.Event()

    def __call__(self, mode, minutes, lat, lon):
        self.calls.append((mode, minutes))
        fault = self.faults.pop(0) if self.faults else None
        if self.held:
            self.seen.put(f"makes {mode} {minutes}")
            assert self.let_go.wait(LIMIT), "the wait ran out"
        if fault is not None:
            raise fault
        span = Decimal(minutes) / 1000 * (2 if mode == "drive" else 1)
        return (
            (lat - span, lon - span),
            (lat - span, lon + span),
            (lat + span, lon + span),
            (lat + span, lon - span),
            (lat - span, lon - span),
        )


def _watch(store, patch):
    """Count each named read of the store, with the invented places in its answers."""
    reads = Counter()
    fetch = store.fetch

    def read(query, params):
        reads[query.name] += 1
        result = fetch(query, params)
        if query.name == PLACES:
            at = {name: index for index, name in enumerate(result.columns)}
            rows = list(result.rows)
            for key, (lon, lat) in ADDED.items():
                row = list(result.rows[0])
                row[at["place_key"]], row[at["cell"]] = key, None
                row[at["lon"]], row[at["lat"]] = lon, lat
                rows.append(tuple(row))
            return QueryResult(result.columns, tuple(rows))
        if query.name == "make_area_gazetteer_point":
            key = params["place_key"]
            if key in ADDED:
                return QueryResult(result.columns, ((key, *ADDED[key]),))
        return result

    patch.setattr(store, "fetch", read)
    return reads


class _Served:
    """One application over the invented release, with its counters."""

    def __init__(self, app, store, ledger, route, reads):
        self.app, self.store, self.ledger = app, store, ledger
        self.route, self.reads = route, reads
        self.client = Client(app)

    def context(self, playbook="site_check"):
        """The context that the application gives a sessionless call."""
        return self.app.state.area_contexts.for_playbook(playbook)


def _application(store, folder, ledger, reads):
    route = _Route()
    app = create_app(
        TILES,
        store=store,
        ledger=ledger,
        fc_setting_reader=lambda: None,
        release_dir=folder,
        # The fixture `release` has verified this release.
        startup_policy=ServingPolicy("development", store.release_id, lambda: None),
        routing=RoutingSource.from_call(route),
    )
    return _Served(app, store, ledger, route, reads)


@pytest.fixture(scope="module")
def release(tmp_path_factory):
    """The invented release with its roads source, loaded and verified once."""
    folder = tmp_path_factory.mktemp("kept-areas-release")
    identity = build_fixture(folder, cards=True, resolver=True, scan_places=True)
    load_cards(folder, identity)
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    developer_policy(folder).require(store, folder)
    yield folder, store
    store.close()


@pytest.fixture
def start(release, tmp_path, monkeypatch):
    """Start applications over the invented release; each has made no area yet."""
    folder, store = release
    reads = _watch(store, monkeypatch)
    ledgers = []

    def started():
        ledgers.append(LocalLedger(tmp_path / f"areas-{len(ledgers)}.sqlite"))
        return _application(store, folder, ledgers[-1], reads)

    yield started
    for ledger in ledgers:
        ledger.close()


def _keeper(app):
    """The keeper of an application. An application without one keeps nothing."""
    return getattr(app.state.area_contexts, "kept", None)


def _kept(app):
    keeper = _keeper(app)
    return 0 if keeper is None else len(keeper)


def _limit(app, patch, **limits):
    """Give the keeper of an application small limits, where it has one."""
    keeper = _keeper(app)
    if keeper is not None:
        for name, value in limits.items():
            patch.setattr(keeper, name, value)


def _anew(context):
    """The same context without a keeper: each area is made as before."""
    fields = {f.name: getattr(context, f.name) for f in dataclasses.fields(context)}
    fields.pop("kept", None)
    return MakeAreaContext(**fields)


def _forget(app):
    """Take the keeper from an application: it answers as before."""
    if _keeper(app) is not None:
        app.state.area_contexts.kept = None


def _outcome(ask):
    """The canonical bytes of an answer, or the fault that was raised."""
    try:
        return canonical_payload(ask())
    except (RoutingTilesUnavailable, StoreRefusal, ValueError) as fault:
        return type(fault).__name__, str(fault)


def _tool(client, body):
    answer = client.post("/api/tools/make_area", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _story(client, **body):
    asked = client.post("/api/playbooks/site_check", json=body)
    assert asked.status_code == 202, asked.text
    stream = client.get(asked.json()["events_url"]).text
    assert "event: done" in stream and "event: error" not in stream
    return stream


def _lands(served):
    """Count the areas that reach the check against the land."""
    factory = served.app.state.area_contexts
    land, asked = factory.land, []

    def counted():
        asked.append("land")
        return land()

    factory.land = counted
    return asked


# T1: the second request for a named place does not route again.


@pytest.mark.parametrize(
    "first,second",
    (
        ({"place_key": PLACE}, {"place_key": PLACE}),
        ({"latitude": 1.0, "longitude": 1.0}, {"latitude": 1, "longitude": 1}),
        ({"place_key": PLACE}, {"latitude": 1.0, "longitude": 1.0}),
    ),
    ids=("key", "point", "key_then_point"),
)
def test_second_request_for_a_named_place_does_not_route_again(start, first, second):
    served = start()
    made = _tool(served.client, {**first, **WALK})
    assert served.route.calls == [("walk", 5)]
    makings = served.reads[GRID]
    again = _tool(Client(served.app), {**second, **WALK})
    assert served.route.calls == [("walk", 5)]
    assert served.reads[GRID] == makings
    assert again["payload"] == made["payload"]
    assert again["call_id"] != made["call_id"]


def test_story_routes_each_of_its_areas_once(start):
    served = start()
    _story(served.client, pin={"lat": 1.0, "lon": 1.0})
    routed = list(served.route.calls)
    assert routed
    assert sorted(routed) == sorted(set(routed))
    # A second visitor opens the same place.
    _story(Client(served.app), pin={"lat": 1.0, "lon": 1.0})
    assert served.route.calls == routed


def test_card_with_the_returned_identifier_does_not_route_again(start):
    served = start()
    area = _tool(served.client, ASKED)["payload"]["area_id"]
    for tool, extra in CARDS:
        card = served.client.post("/api/tools/" + tool, json={"area_id": area, **extra})
        assert card.status_code == 200, card.text
        assert card.json()["status"] == "OK"
    assert _tool(served.client, {"area_id": area})["payload"]["area_id"] == area
    assert served.route.calls == [("walk", 5)]


def test_two_applications_keep_apart(start):
    one, other = start(), start()
    _tool(one.client, ASKED)
    assert one.route.calls == [("walk", 5)]
    _tool(other.client, ASKED)
    assert other.route.calls == [("walk", 5)]
    _tool(one.client, ASKED)
    _tool(other.client, ASKED)
    assert one.route.calls == other.route.calls == [("walk", 5)]


def test_nothing_is_kept_without_a_mounted_release(service, monkeypatch):
    client, _ledger, store, calls = service
    fetch = store.fetch

    def with_places(query, params):
        if query.name != PLACES:
            return fetch(query, params)
        # The asked pin would be a named place, were the places read.
        return QueryResult(("place_key", "lon", "lat"), ((PLACE, ONE, ONE),))

    monkeypatch.setattr(store, "fetch", with_places)
    for times in (1, 2):
        answer = client.post("/api/tools/make_area", json=ASKED)
        assert answer.status_code == 200
        assert calls == [("walk", 5)] * times
    assert _kept(client.app) == 0


# T2: only the stored point of a place is a named place.


@pytest.mark.parametrize(
    "beside",
    ((STEP, 0), (-STEP, 0), (0, STEP), (0, -STEP)),
    ids=("north", "south", "east", "west"),
)
def test_pin_beside_a_named_place_is_made_each_time(start, beside):
    served = start()
    context = served.context()
    for _ in range(2):
        assert make_area(served.store, BY_POINT, context).status == "OK"
    assert served.route.calls == [("walk", 5)]
    kept = _kept(served.app)
    pin = {**WALK, "latitude": ONE + beside[0], "longitude": ONE + beside[1]}
    for times in (1, 2):
        assert make_area(served.store, pin, context).status == "OK"
        assert served.route.calls == [("walk", 5)] * (1 + times)
    assert _kept(served.app) == kept


def test_pin_that_reduces_to_minus_zero_is_its_own_answer(start):
    served = start()
    context = served.context()
    at_zero = {
        "latitude": Decimal("0"),
        "longitude": ADDED[ZERO][0],
        "mode": "distance",
        "cutoff": 250,
    }
    below = {**at_zero, "latitude": Decimal("-0.0000004")}
    anew = {
        name: canonical_payload(make_area(served.store, request, _anew(context)))
        for name, request in (("zero", at_zero), ("below", below))
    }
    # Both are answered, and they are written differently.
    assert b'"status":"OK"' in anew["zero"] and b'"status":"OK"' in anew["below"]
    assert anew["zero"] != anew["below"]
    for name, request in (("zero", at_zero), ("below", below)) * 2:
        got = make_area(served.store, request, context)
        assert canonical_payload(got) == anew[name]


def test_refused_read_of_the_places_names_no_place(start, monkeypatch):
    served = start()
    context = served.context()
    anew = _outcome(lambda: make_area(served.store, BY_POINT, _anew(context)))
    served.route.calls.clear()
    fetch = served.store.fetch

    def refusing(query, params):
        if query.name == PLACES:
            raise StoreRefusal("STORE_UNAVAILABLE")
        return fetch(query, params)

    with monkeypatch.context() as broken:
        broken.setattr(served.store, "fetch", refusing)
        for times in (1, 2):
            assert _outcome(lambda: make_area(served.store, BY_POINT, context)) == anew
            assert served.route.calls == [("walk", 5)] * times
        assert _kept(served.app) == 0
    # The next request reads the places again, and the area is kept from then on.
    for _ in range(2):
        assert _outcome(lambda: make_area(served.store, BY_POINT, context)) == anew
    assert served.route.calls == [("walk", 5)] * 3


def test_place_without_a_stored_point_names_no_point(start, monkeypatch):
    served = start()
    fetch = served.store.fetch

    def pointless(query, params):
        result = fetch(query, params)
        if query.name != PLACES:
            return result
        row = list(result.rows[0])
        for name, value in (("place_key", "INVENTED-pointless"), ("lon", None)):
            row[result.columns.index(name)] = value
        return QueryResult(result.columns, (tuple(row), *result.rows))

    monkeypatch.setattr(served.store, "fetch", pointless)
    context = served.context()
    anew = _outcome(lambda: make_area(served.store, BY_POINT, _anew(context)))
    for _ in range(2):
        assert _outcome(lambda: make_area(served.store, BY_POINT, context)) == anew
    assert served.route.calls == [("walk", 5)] * 2


# T3: what is never kept.


def test_drawing_is_never_kept(start):
    served = start()
    client = served.client
    shape = client.post("/api/areas/shapes", json=polygon()).json()["shape_id"]
    drawn = _tool(client, {"shape_id": shape})
    assert "/polygon/" in drawn["payload"]["area_id"]
    makings = served.reads[GRID]
    for body in ({"shape_id": shape}, {"area_id": drawn["payload"]["area_id"]}):
        for _ in range(2):
            assert _tool(client, body)["payload"] == drawn["payload"]
            makings += 1
            assert served.reads[GRID] == makings
    assert _kept(served.app) == 0


@pytest.mark.parametrize(
    "request_,status,lands",
    (
        ({"place_key": OUTSIDE, **WALK}, "OUT_OF_SCOPE", 1),
        ({"place_key": "INVENTED-unknown", **WALK}, "INVALID_ARGUMENT", 0),
        (
            {"place_key": PLACE, "mode": "drive", "cutoff": 10, **SITUATION},
            "INVALID_ARGUMENT",
            1,
        ),
        (
            {"place_key": NOCELL, "mode": "drive", "cutoff": 10, **SITUATION},
            "NO_DATA",
            1,
        ),
        (
            {"place_key": PLACE, "mode": "drive", "cutoff": 10, **CLOCK},
            "INVALID_ARGUMENT",
            1,
        ),
        ({"place_key": NOCELL, "mode": "drive", "cutoff": 10, **CLOCK}, "NO_DATA", 1),
    ),
    ids=(
        "outside",
        "unknown_key",
        "situation",
        "situation_without_cell",
        "hour_and_day",
        "hour_and_day_without_cell",
    ),
)
def test_refusal_is_never_kept(start, request_, status, lands):
    served = start()
    reached = _lands(served)
    context = replace(
        served.context(), hour_keys=frozenset({HOUR}), day_keys=frozenset({DAY})
    )
    for times in (1, 2):
        answer = make_area(served.store, request_, context)
        assert (answer.status, answer.payload) == (status, None)
        assert len(reached) == lands * times
    assert _kept(served.app) == 0
    assert served.route.calls == []


@pytest.mark.parametrize("keys", (SITUATION, CLOCK), ids=("situation", "hour_and_day"))
@pytest.mark.parametrize(
    "place,status",
    ((PLACE, "INVALID_ARGUMENT"), (NOCELL, "NO_DATA")),
    ids=("with_cell", "without_cell"),
)
def test_drive_with_a_situation_an_hour_or_a_day_is_made_anew(
    start, keys, place, status
):
    served = start()
    context = replace(
        served.context(), hour_keys=frozenset({HOUR}), day_keys=frozenset({DAY})
    )
    drive = {"place_key": place, "mode": "drive", "cutoff": 10}
    for _ in range(2):
        assert make_area(served.store, drive, context).status == "OK"
    assert served.route.calls == [("drive", 10)]
    kept = _kept(served.app)
    answer = make_area(served.store, {**drive, **keys}, context)
    assert (answer.status, answer.payload) == (status, None)
    assert _kept(served.app) == kept


def test_fault_leaves_nothing(start):
    served = start()
    context = served.context()
    served.route.faults.append(FAULT)
    with pytest.raises(RoutingTilesUnavailable, match=ROUTING_TILES_UNAVAILABLE):
        make_area(served.store, BY_KEY, context)
    assert _kept(served.app) == 0
    for _ in range(2):
        assert make_area(served.store, BY_KEY, context).status == "OK"
    assert served.route.calls == [("walk", 5)] * 2


# T4: the points, and the checks that come first.


@pytest.mark.parametrize(
    "order",
    ((True, False), (False, True)),
    ids=("points_first", "points_last"),
)
@pytest.mark.parametrize("request_", (BY_KEY, BY_POINT), ids=("key", "point"))
def test_with_and_without_points_each_its_own_answer(start, order, request_):
    served = start()
    asked = served.context()
    bare = replace(asked, point_snapshot=None)
    anew = {
        points: canonical_payload(make_area(served.store, request_, _anew(context)))
        for points, context in ((True, asked), (False, bare))
    }
    assert b'"point_feature_ids":null' in anew[False]
    assert b'"point_feature_ids":null' not in anew[True]
    routed = len(served.route.calls)
    for points in order * 2:
        got = make_area(served.store, request_, asked if points else bare)
        assert canonical_payload(got) == anew[points]
    assert len(served.route.calls) == routed + 1


OTHER_POINTS = {"INVENTED-layer": (("INVENTED-point", ONE, ONE),)}
NO_POINTS = {"INVENTED-layer": ()}


@pytest.mark.parametrize("order", ((0, 1, 2, 3), (3, 2, 1, 0)), ids=("first", "last"))
def test_another_source_of_the_points_gets_its_own_answer(start, order):
    served = start()
    asked = served.context()
    # The application's snapshot, another snapshot, and two lists handed over.
    contexts = (
        asked,
        replace(asked, point_snapshot=lambda: OTHER_POINTS),
        replace(asked, point_snapshot=None, public_points=OTHER_POINTS),
        replace(asked, point_snapshot=None, public_points=NO_POINTS),
    )
    anew = [
        canonical_payload(make_area(served.store, BY_KEY, _anew(context)))
        for context in contexts
    ]
    assert anew[1] == anew[2] and len(set(anew)) == 3
    assert b'"INVENTED-layer":["INVENTED-point"]' in anew[1]
    for index in order * 2:
        got = make_area(served.store, BY_KEY, contexts[index])
        assert canonical_payload(got) == anew[index]


def test_each_form_and_each_place_is_its_own_area(start):
    served = start()
    context = served.context()
    # The same place in three forms, and three places in the same form.
    requests = [
        {"place_key": PLACE, "mode": "walk", "cutoff": 5},
        {"place_key": PLACE, "mode": "drive", "cutoff": 5},
        {"place_key": PLACE, "mode": "walk", "cutoff": 10},
        {"place_key": EAST, "mode": "walk", "cutoff": 5},
        {"place_key": NORTH, "mode": "walk", "cutoff": 5},
    ]
    anew = [
        canonical_payload(make_area(served.store, request_, _anew(context)))
        for request_ in requests
    ]
    assert len(set(anew)) == len(requests)
    assert all(b'"status":"OK"' in made for made in anew)
    for _ in range(2):
        for request_, made in zip(requests, anew, strict=True):
            got = make_area(served.store, request_, context)
            assert canonical_payload(got) == made


def _another_release(area, release_id):
    return area.replace("ma1/" + release_id[:16], "ma1/" + "cd" * 8)


def _without_cell(area, release_id):
    pieces = area.split("/")
    pieces[4] = "none"
    return "/".join(pieces)


def _another_cell(area, release_id):
    pieces = area.split("/")
    pieces[4] = str(int(pieces[4]) + 1)
    return "/".join(pieces)


@pytest.mark.parametrize(
    "spell",
    (_another_release, _without_cell, _another_cell),
    ids=("another_release", "without_cell", "another_cell"),
)
def test_wrong_identifier_is_refused_although_its_area_is_kept(start, spell):
    served = start()
    context = served.context()
    made = make_area(served.store, BY_POINT, context)
    area = made.payload["area_id"]
    decoded = decode_area(served.store, area, context)
    assert canonical_payload(decoded) == canonical_payload(made)
    assert served.route.calls == [("walk", 5)]
    wrong = spell(area, served.store.release_id)
    assert wrong != area
    for answer in (
        decode_area(served.store, wrong, context),
        make_area(served.store, {"area_id": wrong}, context),
        decode_area(served.store, wrong, replace(context, point_snapshot=None)),
    ):
        assert (answer.status, answer.payload) == ("INVALID_ARGUMENT", None)
    refused(served.client.post("/api/tools/make_area", json={"area_id": wrong}))
    for tool, extra in CARDS:
        refused(
            served.client.post("/api/tools/" + tool, json={"area_id": wrong, **extra})
        )


def test_identifier_with_another_sign_of_zero_is_refused_although_kept(start):
    served = start()
    context = served.context()
    request_ = {"place_key": ZERO, "mode": "distance", "cutoff": 250}
    made = make_area(served.store, request_, context)
    area = made.payload["area_id"]
    assert area.endswith("/0.000000/0.500000")
    decoded = decode_area(served.store, area, context)
    assert canonical_payload(decoded) == canonical_payload(made)
    wrong = area.replace("/0.000000/", "/-0.000000/")
    for answer in (
        decode_area(served.store, wrong, context),
        make_area(served.store, {"area_id": wrong}, context),
        decode_area(served.store, wrong, replace(context, point_snapshot=None)),
    ):
        assert (answer.status, answer.payload) == ("INVALID_ARGUMENT", None)


def test_another_release_gets_its_own_answer(start):
    served = start()
    here = served.context()
    there = replace(here, release_id="cd" * 32)
    first = make_area(served.store, BY_KEY, here)
    other = make_area(served.store, BY_KEY, there)
    assert other.release_id == "cd" * 32
    assert other.payload["area_id"].startswith("ma1/" + "cd" * 8 + "/")
    anew = make_area(served.store, BY_KEY, _anew(there))
    assert canonical_payload(other) == canonical_payload(anew)
    again = make_area(served.store, BY_KEY, here)
    assert canonical_payload(again) == canonical_payload(first)


def test_another_release_mode_is_refused_although_kept(start):
    served = start()
    context = served.context()
    area = make_area(served.store, BY_POINT, context).payload["area_id"]
    other = replace(context, release_mode="INVENTED-mode")
    for answer in (
        make_area(served.store, BY_POINT, other),
        make_area(served.store, {"area_id": area}, other),
        decode_area(served.store, area, other),
    ):
        assert (answer.status, answer.reason, answer.payload) == (
            "RELEASE_MODE",
            "release_not_public_only",
            None,
        )


def test_cutoff_of_another_playbook_is_refused_although_kept(start):
    served = start()
    far = {"place_key": PLACE, "mode": "drive", "cutoff": 30}
    staffing = served.context("staffing_and_pay")
    for _ in range(2):
        assert make_area(served.store, far, staffing).status == "OK"
    assert served.route.calls == [("drive", 30)]
    answer = make_area(served.store, far, served.context())
    assert (answer.status, answer.payload) == ("INVALID_ARGUMENT", None)


# T5: one making for one area.


def _watch_waits(served, patch, *, alone=False):
    """Tell `seen` when an asking thread has to wait: for a making, or for a lock.

    A thread that asks alone has nobody to wait for: its wait fails the test at
    once. The routing stand-in is held only where several threads ask.
    """
    seen = served.route.seen
    wait = threading.Event.wait

    def watched(event, timeout=None):
        if timeout is None and threading.current_thread().name.startswith(ASKS):
            assert not alone, "a thread that asks alone waits for a making"
            seen.put("waits")
        return wait(event, timeout)

    patch.setattr(threading.Event, "wait", watched)
    keeper = _keeper(served.app)
    if keeper is not None:
        patch.setattr(keeper, "_lock", _WatchedLock(seen, alone))
    served.route.held = not alone
    return seen


class _WatchedLock:
    """A real lock that tells when a caller has to wait for it."""

    def __init__(self, seen, alone):
        self._lock, self._seen, self._alone = threading.Lock(), seen, alone

    def __enter__(self):
        if not self._lock.acquire(blocking=False):
            assert not self._alone, "a thread that asks alone waits for the lock"
            self._seen.put("waits")
            assert self._lock.acquire(timeout=LIMIT), "the wait ran out"

    def __exit__(self, *_):
        self._lock.release()


@pytest.mark.parametrize("points", (False, True), ids=("no_points", "points"))
def test_two_requests_at_once_make_it_once(start, monkeypatch, points):
    served = start()
    context = served.context()
    if not points:
        context = replace(context, point_snapshot=None)
    anew = canonical_payload(make_area(served.store, BY_KEY, _anew(context)))
    served.route.calls.clear()
    seen = _watch_waits(served, monkeypatch)
    with ThreadPoolExecutor(thread_name_prefix=ASKS) as threads:
        order, asked = [], []
        try:
            for _ in range(2):
                asked.append(threads.submit(make_area, served.store, BY_KEY, context))
                order.append(seen.get(timeout=LIMIT))
            assert order == ["makes walk 5", "waits"]
        finally:
            served.route.let_go.set()
        first, second = (answer.result(LIMIT) for answer in asked)
    assert served.route.calls == [("walk", 5)]
    assert canonical_payload(first) == canonical_payload(second) == anew


def test_second_makes_it_when_the_first_fails(start, monkeypatch):
    served = start()
    context = served.context()
    anew = canonical_payload(make_area(served.store, BY_KEY, _anew(context)))
    served.route.calls.clear()
    seen = _watch_waits(served, monkeypatch)
    served.route.faults.append(FAULT)

    def ask():
        return _outcome(lambda: make_area(served.store, BY_KEY, context))

    with ThreadPoolExecutor(thread_name_prefix=ASKS) as threads:
        order, asked = [], []
        try:
            for _ in range(2):
                asked.append(threads.submit(ask))
                order.append(seen.get(timeout=LIMIT))
            assert order == ["makes walk 5", "waits"]
        finally:
            served.route.let_go.set()
        first, second = (answer.result(LIMIT) for answer in asked)
    assert first == FAULT_SEEN
    assert second == anew
    assert served.route.calls == [("walk", 5)] * 2
    assert seen.get(timeout=LIMIT) == "makes walk 5"
    assert seen.empty()
    # The area that the second made is kept.
    assert _outcome(lambda: make_area(served.store, BY_KEY, context)) == anew
    assert served.route.calls == [("walk", 5)] * 2


def test_two_different_areas_are_made_at_the_same_moment(start, monkeypatch):
    served = start()
    context = served.context()
    further = {"place_key": PLACE, "mode": "walk", "cutoff": 10}
    seen = _watch_waits(served, monkeypatch)
    with ThreadPoolExecutor(thread_name_prefix=ASKS) as threads:
        order, asked = [], []
        try:
            for request_ in (BY_KEY, further):
                asked.append(threads.submit(make_area, served.store, request_, context))
                order.append(seen.get(timeout=LIMIT))
            # The second is in its making while the first is still in its own.
            assert order == ["makes walk 5", "makes walk 10"]
        finally:
            served.route.let_go.set()
        made = [answer.result(LIMIT) for answer in asked]
    assert [answer.status for answer in made] == ["OK", "OK"]
    assert made[0].payload["area_id"] != made[1].payload["area_id"]
    assert served.route.calls == [("walk", 5), ("walk", 10)]


@pytest.mark.parametrize("points", (True, False), ids=("points", "no_points"))
def test_decoding_never_waits_for_itself(start, monkeypatch, points):
    served = start()
    context = served.context()
    if not points:
        context = replace(context, point_snapshot=None)
    area = make_area(served.store, BY_POINT, _anew(context)).payload["area_id"]
    _watch_waits(served, monkeypatch, alone=True)
    with ThreadPoolExecutor(thread_name_prefix=ASKS) as threads:
        for _ in range(2):
            asked = threads.submit(decode_area, served.store, area, context)
            assert asked.result(LIMIT).payload["area_id"] == area


# T6: bounded in number and in bytes; the least recently used goes first.


def _areas(served, context):
    """Three areas of one place, the size of each, and a way to ask for one."""
    requests = [{"place_key": PLACE, **preset} for preset in PRESETS]
    sizes = [
        len(canonical_payload(make_area(served.store, request_, _anew(context))))
        for request_ in requests
    ]

    def ask(index):
        """Ask for one area; say whether it was made for this request."""
        before = served.reads[GRID]
        assert make_area(served.store, requests[index], context).status == "OK"
        return served.reads[GRID] - before

    return sizes, ask


def test_bound_in_number_least_recently_used_goes_first(start, monkeypatch):
    served = start()
    context = replace(served.context(), point_snapshot=None)
    _limit(served.app, monkeypatch, max_areas=2)
    _sizes, ask = _areas(served, context)
    assert [ask(0), ask(1)] == [1, 1]
    # The first is used again, so the second is the least recently used.
    assert ask(0) == 0
    assert _kept(served.app) == 2
    assert ask(2) == 1
    assert _kept(served.app) == 2
    assert [ask(0), ask(2)] == [0, 0]
    assert ask(1) == 1
    assert _kept(served.app) == 2


def test_bound_in_bytes_least_recently_used_goes_first(start, monkeypatch):
    served = start()
    context = replace(served.context(), point_snapshot=None)
    (circle, walk, drive), ask = _areas(served, context)
    assert circle < walk and circle < drive
    # The two routed areas fit together, and no third beside them.
    _limit(served.app, monkeypatch, max_bytes=walk + drive)
    assert [ask(1), ask(2)] == [1, 1]
    assert ask(1) == 0
    assert _kept(served.app) == 2
    assert ask(0) == 1
    # The drive went, as the least recently used; the walk and the circle stay.
    assert [ask(1), ask(0)] == [0, 0]
    assert _kept(served.app) == 2
    assert ask(2) == 1


def test_answer_above_the_limit_in_bytes_is_given_and_not_kept(start, monkeypatch):
    served = start()
    context = replace(served.context(), point_snapshot=None)
    (circle, walk, _drive), ask = _areas(served, context)
    assert circle < walk
    _limit(served.app, monkeypatch, max_bytes=walk - 1)
    assert ask(0) == 1
    assert _kept(served.app) == 1
    for _ in range(2):
        assert ask(1) == 1
    # The circle was not pushed out for an answer that could not stay.
    assert _kept(served.app) == 1
    assert ask(0) == 0


# T7: nobody changes a kept answer.


def _spoil(result):
    """Change what a caller got, at every depth."""
    payload = result.payload
    payload["outline"]["coordinates"][0][0][0] = Decimal(9)
    payload["outline"]["coordinates"][0].clear()
    payload["outline"]["type"] = "INVENTED"
    payload["units"]["cells"].append("INVENTED")
    payload["snap_report"]["cells"].clear()
    payload["record"]["request"]["point"]["latitude"] = "INVENTED"
    payload["record"]["anchor_cell"] = "INVENTED"
    if payload["point_feature_ids"] is not None:
        for identifiers in payload["point_feature_ids"].values():
            identifiers.append("INVENTED")
        payload["point_feature_ids"]["INVENTED"] = ["INVENTED"]
    payload["area_id"] = "INVENTED"
    del payload["units"]


@pytest.mark.parametrize("points", (True, False), ids=("points", "no_points"))
@pytest.mark.parametrize("way", ("request", "identifier"))
def test_caller_changes_only_its_own_copy(start, points, way):
    served = start()
    context = served.context()
    if not points:
        context = replace(context, point_snapshot=None)
    first = make_area(served.store, BY_POINT, _anew(context))
    anew = canonical_payload(first)
    request_ = BY_POINT if way == "request" else {"area_id": first.payload["area_id"]}
    served.route.calls.clear()
    for _ in range(4):
        got = make_area(served.store, request_, context)
        assert canonical_payload(got) == anew
        _spoil(got)
    assert served.route.calls == [("walk", 5)]


# T8: the same answer, byte for byte.


@pytest.mark.parametrize("points", (True, False), ids=("points", "no_points"))
@pytest.mark.parametrize("where", ("key", "point", "identifier"))
@pytest.mark.parametrize("preset", PRESETS, ids=("distance", "walk", "drive"))
def test_kept_answer_is_byte_for_byte_the_one_made_anew(start, preset, where, points):
    served = start()
    context = served.context()
    if not points:
        context = replace(context, point_snapshot=None)
    request_ = {"place_key": PLACE, **preset}
    if where != "key":
        request_ = {"latitude": ONE, "longitude": ONE, **preset}
    made = make_area(served.store, request_, _anew(context))
    if where == "identifier":
        request_ = {"area_id": made.payload["area_id"]}
    anew = canonical_payload(make_area(served.store, request_, _anew(context)))
    assert anew == canonical_payload(made)
    makings = served.reads[GRID]
    for _ in range(3):
        got = make_area(served.store, request_, context)
        assert canonical_payload(got) == anew
        assert got.release_id == made.release_id and got.tool == "make_area"
    if where == "identifier":
        decoded = decode_area(served.store, request_["area_id"], context)
        assert canonical_payload(decoded) == anew
    assert served.reads[GRID] == makings + 1


PINS = (
    {"place_key": PLACE},
    {"latitude": ONE, "longitude": ONE},
    {"latitude": 1.0, "longitude": 1},
    {"latitude": ONE + STEP, "longitude": ONE},
    {"latitude": Decimal("1.0000004"), "longitude": Decimal("0.9999996")},
    {"place_key": NOCELL},
    {"latitude": Decimal("2.5"), "longitude": Decimal("2.5")},
    {"place_key": ZERO},
    {"latitude": Decimal("-0.0000004"), "longitude": Decimal("0.5")},
    {"place_key": OUTSIDE},
    {"latitude": Decimal("4"), "longitude": Decimal("4")},
    {"place_key": "INVENTED-unknown"},
)
OPTIONS = (
    {"mode": "distance", "cutoff": 250},
    {"mode": "distance", "cutoff": 500},
    {"mode": "walk", "cutoff": 5},
    {"mode": "drive", "cutoff": 10},
    {"mode": "drive", "cutoff": 10, **SITUATION},
    {"mode": "drive", "cutoff": 10, **CLOCK},
    {"mode": "drive", "cutoff": 30},
    {"mode": "walk", "cutoff": 7},
)
STEPS = st.lists(
    st.tuples(
        st.sampled_from(PINS),
        st.sampled_from(OPTIONS),
        st.booleans(),
        st.sampled_from(("request", "identifier", "decode")),
        st.booleans(),
    ),
    min_size=1,
    max_size=8,
)


@settings(deadline=None, max_examples=40)
@given(STEPS, st.sampled_from((None, 1, 2, 3)), st.sampled_from((None, 1, 2000)))
def test_any_order_of_requests_gives_the_answers_made_anew(
    release, tmp_path_factory, steps, areas, size
):
    folder, store = release
    ledger = LocalLedger(tmp_path_factory.mktemp("kept-areas") / "ledger.sqlite")
    with pytest.MonkeyPatch.context() as patch:
        served = _application(store, folder, ledger, _watch(store, patch))
        if areas is not None:
            _limit(served.app, patch, max_areas=areas)
        if size is not None:
            _limit(served.app, patch, max_bytes=size)
        try:
            for pin, options, points, way, fails in steps:
                context = replace(
                    served.context(),
                    hour_keys=frozenset({HOUR}),
                    day_keys=frozenset({DAY}),
                )
                if not points:
                    context = replace(context, point_snapshot=None)
                request_ = {**pin, **options}
                if way != "request":
                    made = make_area(store, request_, _anew(context))
                    if made.payload is None:
                        continue
                    request_ = {"area_id": made.payload["area_id"]}

                def ask(context, request_=request_, way=way):
                    if way == "decode":
                        return decode_area(store, request_["area_id"], context)
                    return make_area(store, request_, context)

                anew = _outcome(lambda ask=ask, context=context: ask(_anew(context)))
                if fails:
                    served.route.faults.append(FAULT)
                kept = _outcome(lambda ask=ask, context=context: ask(context))
                served.route.faults.clear()
                # A kept answer needs no route; one in the making meets the fault.
                assert kept == anew or (fails and kept == FAULT_SEEN)
        finally:
            ledger.close()


# T9: the ledger is as before, and nothing is written about a position.


def _rows(ledger):
    """The rows of a ledger, ids and times apart."""
    apart = {"entry_id", "answer_id", "occurred_at"}
    return [
        {name: value for name, value in row.items() if name not in apart}
        for row in ledger.rows()
    ]


def test_ledger_rows_are_those_of_before(start):
    kept, before = start(), start()
    _forget(before.app)
    for served in (kept, before):
        area = _tool(served.client, ASKED)["payload"]["area_id"]
        _tool(served.client, ASKED)
        _tool(served.client, {"place_key": PLACE, **WALK})
        _tool(served.client, {"area_id": area})
        for tool, extra in CARDS:
            for _ in range(2):
                card = served.client.post(
                    "/api/tools/" + tool, json={"area_id": area, **extra}
                )
                assert card.status_code == 200, card.text
        refused(
            served.client.post(
                "/api/tools/make_area", json={"place_key": "INVENTED-unknown", **WALK}
            )
        )
    rows = _rows(kept.ledger)
    assert len(rows) == 8
    assert rows == _rows(before.ledger)
    assert len({row["answer_id"] for row in kept.ledger.rows()}) == 8
    assert before.route.calls == [("walk", 5)] * 8
    assert kept.route.calls == [("walk", 5)]


def test_nothing_written_holds_a_position_or_an_identifier(
    start, monkeypatch, caplog, capsys
):
    served = start()
    context = served.context()
    caplog.set_level(logging.DEBUG)
    made = make_area(served.store, BY_POINT, context)
    area = made.payload["area_id"]
    # A kept answer, an answer too large to keep, a refusal and a fault.
    make_area(served.store, BY_POINT, context)
    decode_area(served.store, area, context)
    _limit(served.app, monkeypatch, max_bytes=1)
    make_area(served.store, {"place_key": NOCELL, **WALK}, context)
    make_area(served.store, {"place_key": OUTSIDE, **WALK}, context)
    served.route.faults.append(FAULT)
    with pytest.raises(RoutingTilesUnavailable) as fault:
        make_area(served.store, {"place_key": PLACE, **PRESETS[2]}, context)
    error = fault.value
    written = [caplog.text, *capsys.readouterr(), repr(_keeper(served.app))]
    while error is not None:
        written += [str(error), repr(error), *getattr(error, "__notes__", ())]
        error = error.__cause__ or error.__context__
    for text in written:
        for secret in ("1.000000", "2.500000", "4.000000", area, PLACE, NOCELL):
            assert secret not in text
    assert served.route.calls == [("walk", 5), ("walk", 5), ("drive", 10)]


# T10: the parity comparison makes every area on each store itself.


def test_parity_descriptor_asks_the_store_each_time(start):
    served = start()
    context = served.context()
    anew = canonical_payload(make_area(served.store, BY_KEY, _anew(context)))
    # The application has this area by now, where it keeps areas.
    make_area(served.store, BY_KEY, context)
    payloads = []
    run = descriptor(context, payloads).run
    makings, routed = served.reads[GRID], len(served.route.calls)
    for times in (1, 2):
        assert run(served.store, BY_KEY).status == "OK"
        assert served.reads[GRID] == makings + times
        assert len(served.route.calls) == routed + times
    assert payloads == [anew, anew]


SCAN_TABLES = (
    "pub_place",
    "pub_place_fsq",
    "pub_place_verification",
    "pub_venue_visits",
    "road_link",
)


def _parity_entry(served, context, area, entry):
    """One entry of the comparison that reaches an area by its identifier."""
    if entry != "scan_places":
        cards = {item.key: item.run for item in public_card_descriptors(context)}
        return cards[entry], {"area_id": area, **dict(CARDS)[entry]}
    sources = [chain(served.store, table)[0] for table in SCAN_TABLES]
    chains = {source.lineage_ref: (source,) for source in sources}
    binding = RoutingBinding(
        "SYN-graph", context, chains["lin_road_link_scan_places_distance"]
    )
    scan = ScanPlacesContext(
        PACKAGED,
        context,
        "2025",
        "SYN-graph",
        {"SYN-source-category": "place_category:SYN-food"},
        lambda *_: (Decimal("0.75"), "kilometers"),
        chains,
        binding,
    )
    (case,) = scan_places_parity_cases(area)
    return scan_places_descriptor(scan, []).run, dict(case.inputs)


@pytest.mark.parametrize("entry", ("night_lights", "population_age_sex", "scan_places"))
def test_parity_entry_with_an_identifier_asks_the_store_each_time(start, entry):
    served = start()
    context = served.context()
    area = make_area(served.store, BY_POINT, context).payload["area_id"]
    # The application has this area by now, where it keeps areas.
    assert decode_area(served.store, area, context).status == "OK"
    makings = []
    for asked in (_anew(context), context, context):
        run, inputs = _parity_entry(served, asked, area, entry)
        before = served.reads[GRID]
        assert run(served.store, inputs).status == "OK"
        makings.append(served.reads[GRID] - before)
    assert makings[0] > 0
    assert makings == [makings[0]] * 3


def test_parity_descriptor_hands_on_a_context_that_keeps_nothing(start, monkeypatch):
    served = start()
    context = _anew(served.context())
    seen = []

    def made(store, inputs, asked):
        seen.append(asked)
        return make_area(store, inputs, asked)

    monkeypatch.setattr("eii_product.tools.registry.make_area", made)
    assert descriptor(context, []).run(served.store, BY_KEY).status == "OK"
    # Only a keeper is taken out: this context reaches the tool as it is.
    assert [asked is context for asked in seen] == [True]
