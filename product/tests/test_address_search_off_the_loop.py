"""The live address search leaves the event loop; answers stay the same."""

from __future__ import annotations

import asyncio
import gc
import json
import threading
from unittest.mock import patch

from product.tests.address_search_support import (
    GOOD_BODY,
    INVALID_HEADERS,
    JSON_HEADERS,
    KEY,
    LABEL,
    NOT_FOUND_HEADERS,
    QUERY,
    SEARCH_PLACES,
    boom,
    empty,
    error_without_id,
    hit,
    log_fields,
    post_search,
    search_app,
    serving_search,
)
from product.tests.public_http_support import Client
from product.tests.test_answers_in_a_thread import (
    LIMIT,
    Held,
    Together,
    area,
    happens,
    on_one_loop,
)

from eii_product.api import tools

OK_LOG = {
    "answer_id": None,
    "engine": None,
    "error_code": None,
    "event": "address_search",
    "level": "info",
    "release_id": None,
    "seat_key": None,
    "status": "OK",
    "tool": None,
}
NOT_FOUND_LOG = {**OK_LOG, "error_code": "NOT_FOUND", "status": "NOT_FOUND"}
INVALID_LOG = {
    **OK_LOG,
    "error_code": "INVALID_ARGUMENT",
    "status": "INVALID_ARGUMENT",
}


class Waiting:
    """The invented transport waits for an event, with a time bound."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.free = threading.Event()
        self.left = threading.Event()
        self.threads: list[int] = []

    def __call__(self, text: str, lang: str, key: str):
        del text, lang, key
        self.threads.append(threading.get_ident())
        self.entered.set()
        # Longer than the page wait, so a blocked loop is seen before this returns.
        if not self.free.wait(LIMIT * 2):
            self.free.set()
        self.left.set()
        return hit("", "", "")

    def let_go(self) -> None:
        self.free.set()


def test_plain_page_and_release_answer_while_search_waits(tmp_path):
    """T9: the page and the release name answer while the transport waits."""
    held = Waiting()
    app, store, ledger = serving_search(tmp_path, held)
    try:
        client = Client(app)
        assert client.get("/api/layers/parcels").status_code == 200

        async def scene():
            search = asyncio.create_task(
                Together(app).request(
                    "POST",
                    "/api/address-search",
                    json.dumps({"text": QUERY, "lang": "en"}).encode(),
                    {"Content-Type": "application/json"},
                )
            )
            page = asyncio.create_task(Together(app).get("/"))
            release = asyncio.create_task(Together(app).get("/api/release"))
            page_done = False
            got_page = None
            got_release = None
            try:
                # Do not wait for entered on this loop first: a transport on the
                # loop would hold the wait until the search itself had ended.
                got_page = await asyncio.wait_for(asyncio.shield(page), LIMIT)
                page_done = True
                got_release = await asyncio.wait_for(asyncio.shield(release), LIMIT)
            except (TimeoutError, AssertionError):
                held.let_go()
                await page
                await release
                await search
                assert page_done, "the plain page did not answer"
                raise
            assert held.entered.is_set(), "the transport was not reached"
            assert page_done, "the plain page did not answer"
            held.let_go()
            got_search = await search
            return got_page, got_release, got_search

        page, release, search = on_one_loop(scene)
        assert page.status_code in {200, 404}
        assert release.status_code == 200
        assert search.status_code == 200
        assert search.content == GOOD_BODY
        loop = threading.get_ident()
        assert held.threads and loop not in held.threads
    finally:
        ledger.close()
        store.close()


def test_search_answers_keep_status_body_headers_and_logs(tmp_path):
    """T11: values taken from the unchanged code; key and visitor text stay out."""
    cases = (
        (
            search_app(tmp_path, hit),
            {"text": QUERY, "lang": "en"},
            200,
            JSON_HEADERS,
            OK_LOG,
        ),
        (
            search_app(tmp_path, empty),
            {"text": QUERY, "lang": "en"},
            404,
            NOT_FOUND_HEADERS,
            NOT_FOUND_LOG,
        ),
        (
            search_app(tmp_path, hit),
            {"text": QUERY, "lang": "en", "extra": 1},
            422,
            INVALID_HEADERS,
            INVALID_LOG,
        ),
        (
            search_app(tmp_path, hit, key=None),
            {"text": QUERY, "lang": "en"},
            404,
            NOT_FOUND_HEADERS,
            NOT_FOUND_LOG,
        ),
        (
            search_app(tmp_path, hit, offline=True),
            {"text": QUERY, "lang": "en"},
            404,
            NOT_FOUND_HEADERS,
            NOT_FOUND_LOG,
        ),
        (
            search_app(tmp_path, boom),
            {"text": QUERY, "lang": "en"},
            404,
            NOT_FOUND_HEADERS,
            NOT_FOUND_LOG,
        ),
    )
    for app, payload, status, headers, log in cases:
        response, lines = post_search(app, payload)
        assert response.status_code == status
        assert dict(response.headers) == headers
        if status == 200:
            assert response.content == GOOD_BODY
        elif status == 422:
            assert error_without_id(response) == {
                "code": "INVALID_ARGUMENT",
                "message_key": "invalid_argument",
            }
        else:
            assert error_without_id(response) == {
                "code": "NOT_FOUND",
                "message_key": "address_search_not_found",
            }
        assert log_fields(lines) == [log]
        joined = "\n".join(lines)
        assert KEY not in joined
        assert QUERY not in joined
        if status != 200:
            assert LABEL not in joined
            assert KEY not in response.text
            assert QUERY not in response.text


def test_a_cancelled_search_is_observed(tmp_path):
    """T12: a cancelled search observes a late failure and returns its place."""
    errors: list[object] = []
    finished = threading.Event()

    def work(text: str, lang: str, key: str):
        del text, lang, key
        try:
            raise ValueError("invented_transport")
        finally:
            finished.set()

    held = Held(work)
    app = search_app(tmp_path, held)

    async def scene():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, error: errors.append(error))
        request = asyncio.create_task(
            Together(app).request(
                "POST",
                "/api/address-search",
                json.dumps({"text": QUERY, "lang": "en"}).encode(),
                {"Content-Type": "application/json"},
            )
        )
        await happens(held.entered)
        request.cancel()
        ended = await asyncio.gather(request, return_exceptions=True)
        held.let_go()
        await happens(held.left)
        await happens(finished)
        await asyncio.sleep(0)
        gc.collect()
        return ended[0]

    ended = on_one_loop(scene)
    nxt, _lines = post_search(search_app(tmp_path, hit), {"text": QUERY, "lang": "en"})
    assert type(ended) is asyncio.CancelledError
    assert errors == [], "a cancelled worker's error was not retrieved"
    assert nxt.status_code == 200


def test_shutdown_waits_for_cancelled_search(tmp_path):
    """T12: the application closes only after the leftover search has ended."""
    closed = threading.Event()
    read_open: list[bool] = []

    def last(text: str, lang: str, key: str):
        read_open.append(not closed.is_set())
        return hit(text, lang, key)

    held = Held(last)
    app = search_app(tmp_path, held)

    async def scene():
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        request = asyncio.create_task(
            Together(app).request(
                "POST",
                "/api/address-search",
                json.dumps({"text": QUERY, "lang": "en"}).encode(),
                {"Content-Type": "application/json"},
            )
        )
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


def test_a_cancelled_search_keeps_its_place_until_work_ends(tmp_path):
    """T12: a cancelled search keeps its place until the call has ended."""
    started_work = 0
    started_lock = threading.Lock()
    filled = threading.Event()

    def real(text: str, lang: str, key: str):
        return hit(text, lang, key)

    held = Held(real)

    def watching(text: str, lang: str, key: str):
        nonlocal started_work
        with started_lock:
            started_work += 1
            n = started_work
            if n >= SEARCH_PLACES:
                filled.set()
        if n <= SEARCH_PLACES:
            return held(text, lang, key)
        return real(text, lang, key)

    app = search_app(tmp_path, watching)

    async def scene():
        asked = [
            asyncio.create_task(
                Together(app).request(
                    "POST",
                    "/api/address-search",
                    json.dumps({"text": QUERY, "lang": "en"}).encode(),
                    {"Content-Type": "application/json"},
                )
            )
            for _ in range(SEARCH_PLACES)
        ]
        await happens(held.entered)
        if not all(task.done() for task in asked):
            await happens(filled)
        asked[0].cancel()
        await asyncio.gather(asked[0], return_exceptions=True)
        waiting = asyncio.create_task(
            Together(app).request(
                "POST",
                "/api/address-search",
                json.dumps({"text": QUERY, "lang": "en"}).encode(),
                {"Content-Type": "application/json"},
            )
        )
        started = False
        try:
            await asyncio.wait_for(asyncio.shield(waiting), LIMIT)
            started = True
        except TimeoutError:
            started = False
        held.let_go()
        filled.set()
        await waiting
        await asyncio.gather(*asked[1:], return_exceptions=True)
        return started

    started = on_one_loop(scene)
    assert started is False, "the place came back before the work ended"


def test_search_keeps_a_place_when_tools_are_held(tmp_path):
    """N14: eight held tools leave the address search a worker of its own."""
    held_tool = Held(tools.make_area, 8)
    search_threads: list[int] = []

    def noted(text: str, lang: str, key: str):
        search_threads.append(threading.get_ident())
        return hit(text, lang, key)

    app, store, ledger = serving_search(tmp_path, noted)
    try:

        async def scene():
            tools_asked = [
                asyncio.create_task(area(Together(app), place))
                for place in (1, 2, 3, 4, 5, 6, 7, 8)
            ]
            await happens(held_tool.entered)
            search = asyncio.create_task(
                Together(app).request(
                    "POST",
                    "/api/address-search",
                    json.dumps({"text": QUERY, "lang": "en"}).encode(),
                    {"Content-Type": "application/json"},
                )
            )
            answered = False
            try:
                got = await asyncio.wait_for(asyncio.shield(search), LIMIT)
                answered = True
            except TimeoutError:
                held_tool.let_go()
                got = await search
                await asyncio.gather(*tools_asked)
                assert answered, "the address search did not get a worker"
            held_tool.let_go()
            answers = await asyncio.gather(*tools_asked)
            return got, answers

        with patch.object(tools, "make_area", held_tool):
            search, answers = on_one_loop(scene)
        assert search.status_code == 200
        assert search.content == GOOD_BODY
        assert search_threads and held_tool.loop not in search_threads
        assert [answer.status_code for answer in answers] == [200] * 8
    finally:
        ledger.close()
        store.close()
