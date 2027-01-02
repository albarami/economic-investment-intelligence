"""One read of the point layers and the land for a serving product (decision 0223).

An area leaves out the places that the map withholds for a null display context,
and for no other reason. Every place, area and store here is invented.
"""

from __future__ import annotations

import threading
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from product.tests.point_here_http_support import SPOT
from product.tests.point_here_http_support import fsq_building as fsq_building
from product.tests.public_http_support import Client
from product.tests.test_playbook_lineage_http import frames
from product.tests.test_shapes_http import polygon
from product.tests.test_tools_http import CardStore
from product.tests.test_tools_http import service as service

from eii_product.api import public_layers
from eii_product.api.app import create_app
from eii_product.api.session_store import SessionShapes
from eii_product.ledger.local import LocalLedger
from eii_product.tools.make_area import make_area

UNPROVEN = "display_context_unproven"
REFUSED = "release_point_refused"
BROKEN_LAND = "geometry text refused"
LAND = "make_area_municipalities"
PIN = {"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 500}
ONCE = Counter(dict.fromkeys((*public_layers.PUBLIC_POINT_LAYER_KEYS, LAND), 1))


@pytest.fixture
def reads(service: Any) -> Iterator[Counter[str]]:
    """Every read of a point layer for the snapshot, and of the land outline."""
    _client, _ledger, store, _calls = service
    seen: Counter[str] = Counter()
    layer, fetch = public_layers.read_layer, store.fetch

    def counted_layer(held: Any, key: str) -> Any:
        seen[key] += 1
        time.sleep(0.01)  # Two threads at once overlap inside the read.
        return layer(held, key)

    def counted_fetch(query: Any, params: Any) -> Any:
        if query.name == LAND:
            seen[LAND] += 1
            time.sleep(0.01)
        return fetch(query, params)

    with (
        patch.object(public_layers, "read_layer", counted_layer),
        patch.object(store, "fetch", counted_fetch),
    ):
        yield seen


def _shown(client: Client) -> list[str]:
    """What the map shows of the places."""
    body = client.get("/api/layers/public_places").json()["payload"]
    return sorted(f["feature_id"] for f in body["layers"][0]["features"])


def _withheld(client: Client) -> list[str]:
    body = client.get("/api/layers/public_places").json()["payload"]
    return [entry["reason_key"] for entry in body.get("withheld", [])]


def _held(response: Any) -> list[str]:
    """The places inside one area that was made."""
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "OK"
    ids: list[str] = body["payload"]["point_feature_ids"]["public_places"]
    return ids


def _refusal(response: Any) -> str:
    assert response.status_code == 500, response.text
    key: str = response.json()["error"]["message_key"]
    return key


def _area(client: Client, request: dict[str, Any] = PIN) -> Any:
    return client.post("/api/tools/make_area", json=request)


def test_areas_and_one_whole_answer_read_once(
    service: Any, reads: Counter[str]
) -> None:
    client, _ledger, _store, _calls = service
    assert reads == Counter()
    first = _held(_area(client))
    assert first == _shown(client) != []
    walk = {**PIN, "mode": "walk", "cutoff": 5}
    assert _held(_area(client, walk)) == first
    started = client.post(
        "/api/playbooks/site_check",
        json={"pin": {"lat": 1, "lon": 1}, "lang": "en"},
    )
    assert started.status_code == 202
    assert frames(client, started)[-1][0] == "done"
    assert client.post("/api/areas/shapes", json=polygon()).status_code == 201
    assert reads == ONCE


def test_an_invalid_request_reads_nothing(service: Any, reads: Counter[str]) -> None:
    client, _ledger, _store, _calls = service
    assert _area(client, {**PIN, "cutoff": 501}).status_code == 422
    assert reads == Counter()


@pytest.mark.parametrize(
    ("place", "spelled"), [(4, "none"), (5, "-0.000000")], ids=["cell", "signed_zero"]
)
def test_an_identifier_that_is_not_the_rebuilt_one_reads_no_point_layer(
    service: Any, reads: Counter[str], place: int, spelled: str
) -> None:
    """The product is cold: the first request of all carries the wrong identifier."""
    client, _ledger, store, _calls = service
    context = client.app.state.area_contexts.for_session(SessionShapes())
    pin = PIN if spelled == "none" else {**PIN, "latitude": 0}
    built = make_area(store, pin, replace(context, point_snapshot=None)).payload
    assert built is not None
    area_id = str(built["area_id"])
    parts = area_id.split("/")
    parts[place] = spelled
    assert "/".join(parts) != area_id
    assert _area(client, {"area_id": "/".join(parts)}).status_code == 422
    assert reads == Counter({LAND: 1})
    assert _held(_area(client, {"area_id": area_id})) == _held(_area(client, pin))
    assert reads == ONCE


def test_two_threads_at_once_cause_one_read(service: Any, reads: Counter[str]) -> None:
    client, _ledger, store, _calls = service
    context = client.app.state.area_contexts.for_session(SessionShapes())
    together = threading.Barrier(2, timeout=30)
    answers: list[Any] = []

    def ask() -> None:
        together.wait()
        answers.append(make_area(store, PIN, context).payload)

    threads = [threading.Thread(target=ask) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert len(answers) == 2
    assert answers[0] == answers[1] and answers[0]["point_feature_ids"]
    assert reads == ONCE


def test_a_caller_cannot_change_what_is_kept(service: Any) -> None:
    client, _ledger, _store, _calls = service
    kept = client.app.state.area_contexts.point_snapshot()
    assert isinstance(kept["public_places"], tuple)
    with pytest.raises(TypeError, match="does not support item assignment"):
        kept["public_places"] = ()
    # The lists of one answer belong to that answer alone.
    context = client.app.state.area_contexts.for_session(SessionShapes())
    first = make_area(_store, PIN, context).payload
    assert first is not None
    held = first["point_feature_ids"]
    assert isinstance(held, dict)
    expected = list(held["public_places"])
    held["public_places"].clear()
    again = make_area(_store, PIN, context).payload
    assert again is not None
    assert again["point_feature_ids"]["public_places"] == expected != []  # type: ignore[index]


def test_a_refused_snapshot_is_not_kept(service: Any) -> None:
    client, _ledger, store, _calls = service
    held = store.tables["pub_place"]
    store.tables["pub_place"] = (dict(held[0], display_context="INVENTED"),)
    assert _refusal(_area(client)) == REFUSED
    assert _refusal(_area(client)) == REFUSED
    store.tables["pub_place"] = held
    assert _held(_area(client)) == _shown(client) != []


def test_a_refused_land_outline_is_not_kept(service: Any) -> None:
    client, _ledger, store, _calls = service
    held = store.tables["municipality"]
    store.tables["municipality"] = [dict(held[0], geometry=b"\x01\x00")]
    assert _refusal(_area(client)) == BROKEN_LAND
    shape = client.post("/api/areas/shapes", json=polygon())
    assert _refusal(shape) == BROKEN_LAND
    store.tables["municipality"] = held
    assert _held(_area(client)) == _shown(client) != []
    assert client.post("/api/areas/shapes", json=polygon()).status_code == 201


def test_two_apps_never_share(tmp_path: Path) -> None:
    """Two releases in one process: other places, and other land."""
    clients = []
    ledgers = []
    for name in ("first", "second", "third"):
        store = CardStore()
        place = store.tables["pub_place"][0]
        store.tables["pub_place"] = (dict(place, place_id="INVENTED-" + name),)
        store.tables["pub_place_fsq"] = ()
        if name == "third":
            store.tables["municipality"] = ()
        ledger = LocalLedger(tmp_path / (name + ".sqlite"))
        ledgers.append(ledger)
        app = create_app(
            Path("product/tests/fixtures/tiles"),
            store=store,
            ledger=ledger,
            fc_setting_reader=lambda: None,
        )
        clients.append(Client(app))
    first, second, third = clients
    for _ in range(2):
        assert _held(_area(first)) == ["public_places:INVENTED-first"]
        assert _held(_area(second)) == ["public_places:INVENTED-second"]
        assert _area(third).json()["status"] == "OUT_OF_SCOPE"
    for ledger in ledgers:
        ledger.close()


def _places(store: Any, *rows: dict[str, Any]) -> None:
    """The given changes to one shown place, in the order of their names."""
    place = store.tables["pub_place"][0]
    store.tables["pub_place"] = tuple(
        {**place, "place_id": f"INVENTED-{index}", **row}
        for index, row in enumerate(rows)
    )


@pytest.mark.parametrize("view", ["map", "area"])
def test_fsq_only_open_points_reach_the_map_and_area(
    fsq_building: Any, view: str
) -> None:
    client = Client(fsq_building[0])
    pin = {**PIN, "latitude": SPOT[0], "longitude": SPOT[1]}
    points = _shown(client) if view == "map" else _held(_area(client, pin))
    assert points == ["public_places:INVENTED-open"]


def test_a_null_context_is_left_out_as_the_map_leaves_it_out(service: Any) -> None:
    client, _ledger, store, _calls = service
    _places(store, {"display_context": None}, {})
    store.tables["pub_place_fsq"] = ()
    assert _held(_area(client)) == ["public_places:INVENTED-1"]
    assert _shown(client) == ["public_places:INVENTED-1"]
    assert _withheld(client) == [UNPROVEN]


def test_an_area_is_made_when_every_context_is_null(service: Any) -> None:
    client, _ledger, store, _calls = service
    _places(store, *[{"display_context": None}] * 3)
    other = store.tables["pub_place_fsq"][0]["fsq_place_id"]
    assert _held(_area(client)) == ["public_places:" + other] == _shown(client)
    assert _withheld(client) == [UNPROVEN] * 3


@pytest.mark.parametrize(
    ("categories", "shown"),
    [("", ["INVENTED-b"]), ("INVENTED-shop", ["INVENTED-a", "INVENTED-b"])],
    ids=["no_category", "a_category"],
)
def test_a_listed_place_is_left_out_by_its_key_while_it_has_no_category(
    service: Any, categories: str, shown: list[str]
) -> None:
    """Two invented rows; the key of the first is in the set (decision 0233)."""
    client, _ledger, store, _calls = service
    place = store.tables["pub_place_fsq"][0]
    store.tables["pub_place"] = ()
    store.tables["pub_place_fsq"] = (
        {**place, "fsq_place_id": "INVENTED-a", "category_ids": categories},
        {**place, "fsq_place_id": "INVENTED-b", "category_ids": ""},
    )
    held = frozenset({public_layers.listed_place_key("INVENTED-a")})
    expected = ["public_places:" + name for name in shown]
    with patch.object(public_layers, "LISTED_PLACES_LEFT_OUT", held):
        assert _shown(client) == expected
        assert _held(_area(client)) == expected
        assert _withheld(client) == [UNPROVEN] * (2 - len(shown))


def test_the_set_of_listed_places_holds_one_unreadable_key() -> None:
    (key,) = public_layers.LISTED_PLACES_LEFT_OUT
    assert len(key) == len(public_layers.listed_place_key("INVENTED"))
    assert key.isalpha()


@pytest.mark.parametrize("null_first", [False, True], ids=["alone", "after_a_null"])
@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("missing_column", REFUSED),
        ("unknown_value", REFUSED),
        ("unusable_confidence", REFUSED),
        ("missing_source", "source_missing"),
        ("broken_check", "source_missing"),
    ],
)
def test_every_other_fault_still_refuses_the_area(
    service: Any, fault: str, expected: str, null_first: bool
) -> None:
    """One change to one valid row; the map withholds it, the area refuses."""
    client, _ledger, store, _calls = service
    change: dict[str, Any] = {
        "missing_column": {},
        "unknown_value": {"display_context": "outside_area"},
        "unusable_confidence": {"confidence": Decimal("1.2500")},
        "missing_source": {"source_id": "INVENTED-unbound"},
        "broken_check": {"display_context": "showcase"},
    }[fault]
    _places(store, *[{"display_context": None}] * null_first, change)
    broken = store.tables["pub_place"][-1]["place_id"]
    if fault == "broken_check":
        check = store.tables["pub_place_verification"][0]
        store.tables["pub_place_verification"] = (
            dict(check, place_id=broken, status="verified_open", source_id="INVENTED"),
        )
    read = public_layers.read

    def without_the_column(held: Any, name: str, **params: Any) -> Any:
        rows = read(held, name, **params)
        if fault == "missing_column" and name == "layer_public_places":
            for row in rows:
                if row["place_id"] == broken:
                    del row["display_context"]
        return rows

    with patch.object(public_layers, "read", without_the_column):
        assert _refusal(_area(client)) == expected
        assert _withheld(client) == [UNPROVEN] * null_first + [expected]
