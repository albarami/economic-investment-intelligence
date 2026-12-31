"""Release and lineage leave the event loop; answers stay the same bytes."""

from __future__ import annotations

import asyncio
import gc
import hashlib
import json
import threading
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

import public_release_fixture as fixture
import pytest
from product.tests.public_http_support import Client
from product.tests.public_opening_server import build_fixture_app
from product.tests.release_answer_bytes import (
    FACT_ID,
    GOOD_LINEAGE_BODY,
    GOOD_LINEAGE_HEADERS,
    GOOD_LINEAGE_SHA256,
    GOOD_RELEASE_BODY,
    GOOD_RELEASE_HEADERS,
    GOOD_RELEASE_SHA256,
    REFUSAL_HEADERS,
)
from product.tests.test_answers_in_a_thread import (
    LIMIT,
    FullPlaces,
    Held,
    Together,
    area,
    happens,
    on_one_loop,
    story,
)

from eii_product.api import playbooks, tools
from eii_product.api.app import create_app
from eii_product.ledger.local import LocalLedger

# The two routes' own places, as chosen in release.py.
RELEASE_PLACES = 4


def with_the_closed_place(tables):
    """The stored bytes name the release whose one shared place has closed."""
    return tuple(
        replace(
            table,
            rows=tuple(
                {
                    **row,
                    **{
                        column.name: fixture._value(table.name, column)
                        for column in table.columns
                        if column.name in {"name_ar", "date_closed"}
                    },
                }
                for row in table.rows
            ),
        )
        if table.name == "pub_place_fsq"
        else table
        for table in tables
    )


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    work = tmp_path_factory.mktemp("release-off-loop")
    app, store, ledger = build_fixture_app(work, work / "web", with_the_closed_place)
    yield SimpleNamespace(
        app=app, store=store, ledger=ledger, mount=app.state.release_mount
    )
    ledger.close()
    store.close()


@pytest.fixture
def fresh(tmp_path):
    app, store, ledger = build_fixture_app(
        tmp_path, tmp_path / "web", with_the_closed_place
    )
    yield SimpleNamespace(
        app=app, store=store, ledger=ledger, mount=app.state.release_mount
    )
    ledger.close()
    store.close()


def refusal_of(response):
    """The refusal without its own id; its bytes, id and length are proved here."""
    error = dict(response.json()["error"])
    error_id = error.pop("error_id")
    assert str(UUID(error_id)) == error_id
    assert UUID(error_id).version == 4
    # Only the id differs between two answers: every other byte is written out.
    body = {"code": error["code"], "message_key": error["message_key"]}
    whole = {"error": {**body, "error_id": error_id}}
    assert response.content == json.dumps(whole, separators=(",", ":")).encode()
    assert response.headers["content-length"] == str(len(response.content))
    headers = {
        key: value for key, value in response.headers.items() if key != "content-length"
    }
    return response.status_code, headers, error


def not_there(key="not_found"):
    """The one right refusal of what is not there: status, headers and words."""
    return 404, REFUSAL_HEADERS, {"code": "NOT_FOUND", "message_key": key}


class HeldFetch:
    """fetch waits for an event while it holds the invented store lock."""

    def __init__(self, real):
        self.real = real
        self.lock = threading.Lock()
        self.entered = threading.Event()
        self.free = threading.Event()
        self.left = threading.Event()
        self.attempts = 0
        self.third = threading.Event()
        self.attempt_lock = threading.Lock()

    def __call__(self, *args, **kwargs):
        with self.attempt_lock:
            self.attempts += 1
            if self.attempts >= 3:
                self.third.set()
        with self.lock:
            self.entered.set()
            if not self.free.wait(LIMIT):
                self.free.set()
            try:
                return self.real(*args, **kwargs)
            finally:
                self.left.set()

    def let_go(self):
        self.free.set()


def test_plain_page_answers_while_store_is_held(served):
    """T1: GET / answers while a worker holds the store; release and lineage wait."""
    client = Client(served.app)
    assert client.get("/api/layers/parcels").status_code == 200
    plain = client.get("/")
    held = HeldFetch(served.store.fetch)

    async def scene():
        worker = asyncio.create_task(area(Together(served.app), 2))
        await happens(held.entered)
        release = asyncio.create_task(Together(served.app).get("/api/release"))
        lineage = asyncio.create_task(
            Together(served.app).get("/api/facts/" + FACT_ID + "/lineage")
        )
        page = asyncio.create_task(Together(served.app).get("/"))
        page_done = False
        try:
            await happens(held.third)
            await asyncio.wait_for(asyncio.shield(page), LIMIT)
            page_done = True
            assert not release.done(), "release answered while the store was held"
            assert not lineage.done(), "lineage answered while the store was held"
        except (TimeoutError, AssertionError):
            held.let_go()
            await page
            await asyncio.gather(release, lineage, worker)
            assert page_done, "the plain page did not answer"
            raise
        assert page_done, "the plain page did not answer"
        held.let_go()
        got_page, got_release, got_lineage, got_worker = await asyncio.gather(
            page, release, lineage, worker
        )
        return got_page, got_release, got_lineage, got_worker

    with patch.object(served.store, "fetch", held):
        page, release, lineage, worker = on_one_loop(scene)
    if plain.status_code == 200:
        assert plain.content
        assert (page.status_code, page.content) == (200, plain.content)
        assert page.headers == plain.headers
    else:
        assert refusal_of(plain) == not_there("asset_missing")
        assert refusal_of(page) == not_there("asset_missing")
    assert (release.status_code, release.content) == (200, GOOD_RELEASE_BODY)
    assert (lineage.status_code, lineage.content) == (200, GOOD_LINEAGE_BODY)
    assert worker.status_code == 200


def test_good_answers_and_refusals_keep_their_bytes(served, tmp_path):
    """T3: bytes, status and headers written from the unchanged code."""
    client = Client(served.app)
    assert client.get("/api/layers/parcels").status_code == 200
    release = client.get("/api/release")
    assert release.status_code == 200
    assert release.headers == GOOD_RELEASE_HEADERS
    assert release.content == GOOD_RELEASE_BODY
    assert hashlib.sha256(release.content).hexdigest() == GOOD_RELEASE_SHA256
    lineage = client.get("/api/facts/" + FACT_ID + "/lineage")
    assert lineage.status_code == 200
    assert lineage.headers == GOOD_LINEAGE_HEADERS
    assert lineage.content == GOOD_LINEAGE_BODY
    assert hashlib.sha256(lineage.content).hexdigest() == GOOD_LINEAGE_SHA256

    cases = (
        (
            client.get("/api/release?extra=INVENTED"),
            422,
            "INVALID_ARGUMENT",
            "invalid_argument",
        ),
        (
            client.request("GET", "/api/release", b"{}"),
            422,
            "INVALID_ARGUMENT",
            "invalid_argument",
        ),
        (
            client.get("/api/facts/" + FACT_ID + "/lineage?extra=INVENTED"),
            422,
            "INVALID_ARGUMENT",
            "invalid_argument",
        ),
        (
            client.request("GET", "/api/facts/" + FACT_ID + "/lineage", b"{}"),
            422,
            "INVALID_ARGUMENT",
            "invalid_argument",
        ),
        (
            client.get("/api/facts/bad/lineage"),
            422,
            "INVALID_ARGUMENT",
            "invalid_argument",
        ),
        (
            client.get("/api/facts/f_" + "e" * 32 + "/lineage"),
            404,
            "NOT_FOUND",
            "not_found",
        ),
    )
    for response, status, code, key in cases:
        got_status, headers, error = refusal_of(response)
        assert (got_status, headers, error) == (
            status,
            REFUSAL_HEADERS,
            {"code": code, "message_key": key},
        )

    ledger = LocalLedger(tmp_path / "nomount.sqlite")
    try:
        bare = create_app(tmp_path / "tiles", fc_setting_reader=lambda: None)
        bare_client = Client(bare)
        for path in ("/api/release", "/api/facts/" + FACT_ID + "/lineage"):
            got_status, headers, error = refusal_of(bare_client.get(path))
            assert (got_status, headers, error) == (
                503,
                REFUSAL_HEADERS,
                {"code": "STORE_UNAVAILABLE", "message_key": "store_unavailable"},
            )
    finally:
        ledger.close()

    mount = served.mount
    original = mount.summary

    def unverified():
        raise ValueError("mount_unverified")

    mount.summary = unverified
    try:
        got_status, headers, error = refusal_of(client.get("/api/release"))
        assert (got_status, headers, error) == (
            500,
            REFUSAL_HEADERS,
            {"code": "INTERNAL", "message_key": "mount_unverified"},
        )
    finally:
        mount.summary = original

    original_opened = mount.opened

    def refused_chain(fact_id, seat):
        raise ValueError("chain_refused")

    mount.opened = refused_chain
    try:
        got_status, headers, error = refusal_of(
            client.get("/api/facts/" + FACT_ID + "/lineage")
        )
        assert (got_status, headers, error) == (
            500,
            REFUSAL_HEADERS,
            {"code": "INTERNAL", "message_key": "chain_refused"},
        )
    finally:
        mount.opened = original_opened


def test_a_wrong_request_is_refused_without_the_mount(served, monkeypatch):
    """Counter-case: a wrong request is refused without calling the mount."""
    called = []
    monkeypatch.setattr(served.mount, "summary", lambda: called.append("summary") or {})
    refused = Client(served.app).get("/api/release?extra=INVENTED")
    assert refusal_of(refused) == (
        422,
        REFUSAL_HEADERS,
        {"code": "INVALID_ARGUMENT", "message_key": "invalid_argument"},
    )
    assert called == []


@pytest.mark.parametrize("route", ["release", "lineage"])
@pytest.mark.parametrize("fails", [False, True])
def test_a_cancelled_request_is_observed(fresh, monkeypatch, route, fails):
    """T4: cancelled work ends and is observed; the place comes back."""
    client = Client(fresh.app)
    assert client.get("/api/layers/parcels").status_code == 200
    errors = []
    finished = threading.Event()
    target = "summary" if route == "release" else "opened"
    real = getattr(fresh.mount, target)

    def work(*args, **kwargs):
        try:
            if fails:
                raise ValueError("mount_unverified")
            return real(*args, **kwargs)
        finally:
            finished.set()

    held = Held(work)

    async def scene():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, error: errors.append(error))
        path = (
            "/api/release"
            if route == "release"
            else "/api/facts/" + FACT_ID + "/lineage"
        )
        request = asyncio.create_task(Together(fresh.app).get(path))
        await happens(held.entered)
        request.cancel()
        ended = await asyncio.gather(request, return_exceptions=True)
        held.let_go()
        await happens(held.left)
        await happens(finished)
        await asyncio.sleep(0)
        gc.collect()
        return ended[0]

    with patch.object(fresh.mount, target, held):
        ended = on_one_loop(scene)
    nxt = Client(fresh.app).get("/api/release")
    assert type(ended) is asyncio.CancelledError
    assert errors == [], "a cancelled worker's error was not retrieved"
    assert (nxt.status_code, nxt.content) == (200, GOOD_RELEASE_BODY)


@pytest.mark.parametrize("route", ["release", "lineage"])
def test_shutdown_waits_for_cancelled_release_work(fresh, monkeypatch, route):
    """T4: the application closes only after the leftover work has ended."""
    Client(fresh.app).get("/api/layers/parcels")
    closed = threading.Event()
    read_open = []
    target = "summary" if route == "release" else "opened"
    real = getattr(fresh.mount, target)

    def last(*args, **kwargs):
        read_open.append(not closed.is_set())
        return real(*args, **kwargs)

    held = Held(last)
    monkeypatch.setattr(fresh.mount, target, held)

    async def scene():
        lifespan = fresh.app.router.lifespan_context(fresh.app)
        await lifespan.__aenter__()
        path = (
            "/api/release"
            if route == "release"
            else "/api/facts/" + FACT_ID + "/lineage"
        )
        request = asyncio.create_task(Together(fresh.app).get(path))
        await happens(held.entered)
        request.cancel()
        await asyncio.gather(request, return_exceptions=True)
        began = asyncio.Event()

        async def shutdown():
            began.set()
            await lifespan.__aexit__(None, None, None)
            closed.set()

        ending = asyncio.create_task(shutdown())
        await began.wait()
        ended_early = ending.done()
        held.let_go()
        await ending
        await happens(held.left)
        return ended_early

    assert on_one_loop(scene) is False, "shutdown ended before the worker"
    assert read_open == [True]


@pytest.mark.parametrize("route", ["release", "lineage"])
def test_a_cancelled_request_keeps_its_place_until_work_ends(fresh, route):
    """T4/N7: a cancelled request keeps its place until the work has ended."""
    Client(fresh.app).get("/api/layers/parcels")
    target = "summary" if route == "release" else "opened"
    path = (
        "/api/release" if route == "release" else "/api/facts/" + FACT_ID + "/lineage"
    )
    full = FullPlaces(getattr(fresh.mount, target), RELEASE_PLACES)

    def request():
        return Together(fresh.app).get(path)

    with patch.object(fresh.mount, target, full):
        started = on_one_loop(lambda: full.scene(request))
    full.ends_by_the_test()
    assert started is False, "the place came back before the work ended"
    full.place_follows_the_work()


def test_release_keeps_a_place_when_stories_and_tools_are_held(served):
    """T5: four stories and eight tools leave /api/release a worker."""
    held_story = Held(playbooks.execute, 4)
    held_tool = Held(tools.make_area, 8)
    summary_threads = []
    real_summary = served.mount.summary

    def noted_summary():
        summary_threads.append(threading.get_ident())
        return real_summary()

    async def scene():
        stories = [
            asyncio.create_task(story(Together(served.app), place))
            for place in (1, 2, 3, 4)
        ]
        tools_asked = [
            asyncio.create_task(area(Together(served.app), place))
            for place in (1, 2, 3, 4, 5, 6, 7, 8)
        ]
        await happens(held_story.entered)
        await happens(held_tool.entered)
        release = asyncio.create_task(Together(served.app).get("/api/release"))
        answered = False
        try:
            got = await asyncio.wait_for(asyncio.shield(release), LIMIT)
            answered = True
        except TimeoutError:
            held_story.let_go()
            held_tool.let_go()
            got = await release
            await asyncio.gather(*stories, *tools_asked)
            assert answered, "/api/release did not get a worker"
        held_story.let_go()
        held_tool.let_go()
        answers = await asyncio.gather(*stories, *tools_asked)
        return got, answers

    with (
        patch.object(playbooks, "execute", held_story),
        patch.object(tools, "make_area", held_tool),
        patch.object(served.mount, "summary", noted_summary),
    ):
        release, answers = on_one_loop(scene)
    assert release.status_code == 200
    assert release.content == GOOD_RELEASE_BODY
    assert summary_threads and held_story.loop not in summary_threads, (
        "release ran on the loop"
    )
    assert held_story.loop not in held_story.threads
    assert held_tool.loop not in held_tool.threads
    assert [answer.status_code for answer in answers[:4]] == [202, 202, 202, 202]
    assert [answer.status_code for answer in answers[4:]] == [200] * 8


def test_a_chain_opened_beside_a_register_is_one_right_answer(served):
    """T6: opening a chain while facts are registered is old or new, never mixed."""
    client = Client(served.app)
    held = Held(served.mount.opened)

    async def scene():
        opening = asyncio.create_task(
            Together(served.app).get("/api/facts/" + FACT_ID + "/lineage")
        )
        await happens(held.entered)
        registered = await Together(served.app).get("/api/layers/parcels")
        held.let_go()
        opened = await opening
        return registered, opened

    with patch.object(served.mount, "opened", held):
        registered, opened = on_one_loop(scene)
    assert held.threads and held.loop not in held.threads, "chain opened on the loop"
    assert registered.status_code == 200
    if opened.status_code == 200:
        assert opened.headers == GOOD_LINEAGE_HEADERS
        assert opened.content == GOOD_LINEAGE_BODY
    else:
        assert refusal_of(opened) == not_there()
    later = client.get("/api/facts/" + FACT_ID + "/lineage")
    assert later.status_code == 200
    assert later.content == GOOD_LINEAGE_BODY


def test_a_chain_opened_beside_a_dropped_session_is_one_right_answer(served):
    """T6: opening a chain while its seat is dropped is old or new, never mixed."""
    owner = Client(served.app)
    started = story(owner)
    assert started.status_code == 202
    events = owner.get(started.json()["events_url"]).text
    fact_id = events.split('"fact_id":"', 1)[1].split('"', 1)[0]
    seat = owner.cookies["eii_session"]
    # The same question before the seat is dropped gives the old answer, whole.
    right = on_one_loop(lambda: _lineage_with_cookie(served.app, fact_id, seat))
    assert right.status_code == 200
    assert right.json()["fact_id"] == fact_id
    held = Held(served.mount.opened)

    async def scene():
        opening = asyncio.create_task(_lineage_with_cookie(served.app, fact_id, seat))
        await happens(held.entered)
        served.app.state.sessions._sessions.pop(seat, None)
        held.let_go()
        return await opening

    with patch.object(served.mount, "opened", held):
        opened = on_one_loop(scene)
    assert held.threads and held.loop not in held.threads, "chain opened on the loop"
    if opened.status_code == 200:
        assert opened.headers == right.headers
        assert opened.content == right.content
    else:
        assert refusal_of(opened) == not_there()


async def _lineage_with_cookie(app, fact_id, seat):
    client = Together(app)
    client.cookies["eii_session"] = seat
    return await client.get("/api/facts/" + fact_id + "/lineage")
