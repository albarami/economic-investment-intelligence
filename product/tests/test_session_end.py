"""A visit without a request for two hours ends, over HTTP (decision 0273), and
a visit that never came back makes room on a full list (decision 0310).

Every visitor, key and record here is invented, and the clock is the test's own:
no case waits by a real one.
"""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from functools import partial
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from product.tests import point_context_http_support as points
from product.tests.public_http_support import Client
from product.tests.test_playbook_lineage_http import AREA, START, answer_facts_of
from product.tests.test_session_store import TWO_HOURS, Clock, timed
from product.tests.test_shapes_http import polygon

from eii_product.api import app as application

HOUR = 60 * 60
STEP = 10 * 60
LAYER = "/api/layers/zone_electricity_growth"
QUESTION = "/api/playbooks/site_check"
SHAPES = "/api/areas/shapes"
OPENS = (200, None)
UNKNOWN_SOURCE = (404, "NOT_FOUND")
UNKNOWN_AREA = (422, "INVALID_ARGUMENT")
FULL = (429, "RATE_LIMITED")
# The first request of a visitor who comes back after its two hours.
RETURNS = ("source", "area", "question", "press", "draw")


@pytest.fixture
def mounted_on(tmp_path, monkeypatch):
    """Makes the mounted application over the invented release on a moved clock."""
    monkeypatch.setattr(
        points, "build_fixture", partial(points.build_fixture, s3_opening=True)
    )
    with ExitStack() as opened:

        def make(cap: int | None = None) -> tuple[Any, Clock, Any]:
            clock = Clock()
            monkeypatch.setattr(
                application,
                "SessionStore",
                lambda default: timed(default if cap is None else cap, clock),
            )
            app, _store, ledger, _rows = opened.enter_context(
                points.released(tmp_path / "INVENTED-ending")
            )
            return app, clock, ledger

        yield make


def told(response: Any) -> tuple[int, str | None]:
    """The status of a reply and the closed code of its refusal, if it has one."""
    return response.status_code, (response.json().get("error") or {}).get("code")


def source(client: Client, fact_id: str) -> tuple[int, str | None]:
    """The opening of the source of one figure."""
    return told(client.get(f"/api/facts/{fact_id}/lineage"))


def area_read(client: Client, shape_id: str) -> tuple[int, str | None]:
    """A read for a drawn area."""
    return told(client.post("/api/tools/make_area", json={"shape_id": shape_id}))


def press(client: Client) -> Any:
    return points.ask(client, points.area(client, points.RING))


def rest_of_visit(client: Client, started: Any, shown: frozenset[str]) -> Any:
    """The Facts of a started question, a pressed place and a drawn area."""
    answer = {fact["fact_id"] for fact in answer_facts_of(client, started)}
    pressed = press(client)
    assert pressed.status_code == 200
    place = {fact["fact_id"] for fact in pressed.json()["facts"]}
    drawn = client.post(SHAPES, json=polygon())
    assert drawn.status_code == 201
    # What no layer showed to everybody belongs to this visit alone.
    assert answer - shown and place - shown
    return SimpleNamespace(
        key=client.cookies["eii_session"],
        own=(answer | place) - shown,
        shape=drawn.json()["shape_id"],
    )


def visit(client: Client, shown: frozenset[str] = frozenset()) -> Any:
    """One visitor asks a question, presses a place and draws an area."""
    started = client.post(QUESTION, json={**START, **AREA})
    assert started.status_code == 202
    return rest_of_visit(client, started, shown)


def with_key(app: Any, key: str) -> Client:
    client = Client(app)
    client.cookies["eii_session"] = key
    return client


def keeps_all(app: Any, client: Client, had: Any) -> bool:
    """Its Facts, its chains and its area are there, and its sources open."""
    mount = app.state.release_mount
    return (
        had.key in mount.answered
        and had.key in mount.kept
        and set(mount.answered[had.key]) | set(mount.kept[had.key]) >= had.own
        and all(source(client, fact) == OPENS for fact in sorted(had.own))
        and area_read(client, had.shape) == OPENS
        and client.cookies["eii_session"] == had.key
    )


def come_back(client: Client, had: Any, how: str) -> None:
    """The first request after the two hours, sent with the old key."""
    if how == "source":
        assert source(client, min(had.own)) == UNKNOWN_SOURCE
    elif how == "area":
        assert area_read(client, had.shape) == UNKNOWN_AREA
    elif how == "question":
        assert client.post(QUESTION, json={**START, **AREA}).status_code == 202
    elif how == "press":
        assert press(client).status_code == 200
    else:
        assert client.post(SHAPES, json=polygon()).status_code == 201


def test_an_ended_visit_gives_all_back_and_a_renewed_one_keeps_all(mounted_on):
    app, clock, _ledger = mounted_on()
    mount, sessions = app.state.release_mount, app.state.sessions
    anybody = Client(app)
    shown = frozenset(
        fact["fact_id"] for fact in points.answered(anybody.get(LAYER))["facts"]
    )
    assert shown and dict(anybody.cookies) == {}
    # The one who stays comes first; each of the others ten minutes after the
    # one before, so that each reaches its two hours alone.
    stayed = Client(app)
    kept = visit(stayed, shown)
    leaving = {how: Client(app) for how in RETURNS}
    gone = {}
    for how, client in leaving.items():
        clock.move(STEP)
        gone[how] = visit(client, shown)
    assert len({had.key for had in gone.values()} | {kept.key}) == len(RETURNS) + 1
    assert sessions.count == len(RETURNS) + 1
    # The one who stays is renewed in between, by the opening of one source:
    # a little before its own two hours, which then pass without an end.
    clock.move(TWO_HOURS - len(RETURNS) * STEP - STEP)
    assert source(stayed, min(kept.own)) == OPENS
    clock.move(STEP)
    for how, client in leaving.items():
        # Exactly two hours after the last request of this one, and of no other.
        clock.move(STEP)
        had = gone[how]
        listed = sessions.count
        assert had.key in mount.answered and had.key in mount.kept, how
        come_back(client, had, how)
        # The store, the Facts and the chains hold nothing for the old key.
        assert had.key not in mount.answered, how
        assert had.key not in mount.kept, how
        assert sessions.shapes(had.key).seat is None, how
        assert sessions.count == listed - (how in ("source", "area")), how
        # The sources of its answer and of its place, and its area, are gone.
        old = with_key(app, had.key)
        for fact in sorted(had.own):
            assert source(old, fact) == UNKNOWN_SOURCE, how
        assert area_read(old, had.shape) == UNKNOWN_AREA, how
        # Its next question gets a new key, not the old one.
        again = old.post(QUESTION, json={**START, **AREA})
        assert again.status_code == 202 and "set-cookie" in again.headers, how
        assert old.cookies["eii_session"] not in {had.key, kept.key}, how
        assert client.cookies["eii_session"] != had.key or how in ("source", "area")
        assert had.key not in mount.answered and had.key not in mount.kept, how
    # The second visitor, renewed in between, keeps all three.
    assert keeps_all(app, stayed, kept)
    # A Fact that a layer showed to everybody still opens, for anybody.
    for client in (anybody, with_key(app, gone["source"].key), stayed):
        for fact in sorted(shown):
            assert source(client, fact) == OPENS
    assert dict(anybody.cookies) == {}


def test_a_full_list_of_live_visits_refuses_and_every_one_keeps_all(mounted_on):
    app, clock, _ledger = mounted_on(2)
    sessions = app.state.sessions
    visitors = [Client(app), Client(app)]
    had = [visit(client) for client in visitors]
    # One second short of two hours: both are still live.
    clock.move(TWO_HOURS - 1)
    late = Client(app)
    assert told(late.post(QUESTION, json={**START, **AREA})) == FULL
    assert told(press(late)) == FULL
    assert told(late.post(SHAPES, json=polygon())) == FULL
    assert dict(late.cookies) == {} and sessions.count == 2
    for client, one in zip(visitors, had, strict=True):
        assert keeps_all(app, client, one)


def test_many_more_visitors_than_places_are_all_admitted_over_http(mounted_on):
    cap = 3
    app, clock, _ledger = mounted_on(cap)
    mount, sessions = app.state.release_mount, app.state.sessions
    keys: list[str] = []
    for number in range(4 * cap):
        client = Client(app)
        started = client.post(QUESTION, json={**START, **AREA})
        assert started.status_code == 202, number
        keys.append(rest_of_visit(client, started, frozenset()).key)
        assert len(set(keys)) == number + 1
        assert sessions.count == min(number + 1, cap)
        # The keys of the Facts and of the chains are those of the live visits.
        live = set(keys[-cap:])
        assert set(mount.answered) == set(mount.kept) == live, number
        # A third of two hours later the next one comes: the fourth finds the
        # first one ended, and takes its place.
        clock.move(TWO_HOURS / cap)


@contextmanager
def failing_commit(ledger: Any) -> Iterator[None]:
    """The outer transaction of a request fails after its body completed."""
    real, depth = ledger.transaction, [0]

    @contextmanager
    def failing() -> Iterator[None]:
        depth[0] += 1
        try:
            with real():
                yield
                if depth[0] == 1:
                    raise RuntimeError("INVENTED-commit-failure")
        finally:
            depth[0] -= 1

    with patch.object(ledger, "transaction", failing):
        yield


@pytest.mark.parametrize("request_kind", ["question", "press"])
def test_a_failed_commit_after_the_pass_frees_only_its_own_new_place(
    mounted_on, request_kind
):
    app, clock, ledger = mounted_on(2)
    mount, sessions = app.state.release_mount, app.state.sessions
    left, stayed = Client(app), Client(app)
    gone = visit(left)
    clock.move(HOUR)
    kept = visit(stayed)
    clock.move(HOUR)
    late = Client(app)
    pin = points.area(late, points.RING)
    rows = ledger.rows()
    with failing_commit(ledger):
        failed = (
            late.post(QUESTION, json={**START, **AREA})
            if request_kind == "question"
            else points.ask(late, pin)
        )
    assert told(failed) == (500, "INTERNAL")
    assert dict(late.cookies) == {} and ledger.rows() == rows
    # The pass ended the visit of two hours before the commit failed: it stays
    # ended, and the failed request gave back its own new place only.
    assert gone.key not in mount.answered and gone.key not in mount.kept
    assert sessions.shapes(gone.key).seat is None
    assert set(mount.answered) == set(mount.kept) == {kept.key}
    assert sessions.count == 1
    assert keeps_all(app, stayed, kept)
    assert visit(late).key not in {gone.key, kept.key}
    assert sessions.count == 2


def test_clients_that_drop_their_cookie_never_shut_out_a_new_visitor(mounted_on):
    cap = 3
    app, clock, _ledger = mounted_on(cap)
    mount, sessions = app.state.release_mount, app.state.sessions
    # One visitor asks, presses, draws and opens a source: it came back.
    stayed = Client(app)
    kept = visit(stayed)
    assert source(stayed, min(kept.own)) == OPENS
    careless = Client(app)
    dropped: list[tuple[str, str]] = []
    for number in range(4 * cap):
        clock.move(1)
        pressed = press(careless)
        assert pressed.status_code == 200, number
        # A figure that no layer showed to everybody: the press alone gave it.
        own = {one["fact_id"] for one in pressed.json()["facts"]} - set(mount.emitted)
        dropped.append((careless.cookies["eii_session"], min(own)))
        careless.cookies.clear()
        # What is kept for visits stays within the places, and the first stays.
        assert sessions.count <= cap and kept.key in mount.answered, number
        assert len(mount.answered) <= cap and len(mount.kept) <= cap, number
        assert set(mount.answered) | set(mount.kept) <= {
            kept.key,
            *(key for key, _fact in dropped[-(cap - 1) :]),
        }, number
    assert len({key for key, _fact in dropped}) == 4 * cap
    # The first careless call made room long ago: its source is unknown.
    key, fact = dropped[0]
    assert key not in mount.answered and key not in mount.kept
    assert sessions.shapes(key).seat is None
    assert source(with_key(app, key), fact) == UNKNOWN_SOURCE
    # The visitor who came back pressed the same place: that source opens there.
    assert fact in kept.own and source(stayed, fact) == OPENS
    # A new visitor still gets a pressed place, a question and a drawn area.
    late = Client(app)
    assert press(late).status_code == 200
    had = visit(late)
    assert had.key == late.cookies["eii_session"] != kept.key
    assert sessions.count == cap
    assert keeps_all(app, late, had)
    # The visitor who opened a source before keeps area, Facts and sources.
    assert keeps_all(app, stayed, kept)


def test_with_every_visit_come_back_a_new_visitor_is_refused_over_http(mounted_on):
    app, _clock, _ledger = mounted_on(2)
    sessions = app.state.sessions
    visitors = [Client(app), Client(app)]
    pressed = [press(client) for client in visitors]
    assert [one.status_code for one in pressed] == [200, 200]
    # Each opens the source of its place: both came back.
    for client, one in zip(visitors, pressed, strict=True):
        assert source(client, one.json()["facts"][0]["fact_id"]) == OPENS
    late = Client(app)
    assert told(press(late)) == FULL
    assert told(late.post(QUESTION, json={**START, **AREA})) == FULL
    assert told(late.post(SHAPES, json=polygon())) == FULL
    assert dict(late.cookies) == {} and sessions.count == 2
    for client, one in zip(visitors, pressed, strict=True):
        assert source(client, one.json()["facts"][0]["fact_id"]) == OPENS
