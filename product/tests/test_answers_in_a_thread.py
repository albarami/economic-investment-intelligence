"""BE-12: an answer in the making no longer holds the other requests."""

import asyncio
import gc
import json
import re
import sqlite3
import threading
from contextlib import closing, contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import replace
from itertools import chain, groupby
from operator import attrgetter, itemgetter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

import anyio
import pytest
from fastapi import FastAPI
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests import public_http_support
from product.tests.public_http_support import Client
from product.tests.public_opening_server import build_fixture_app
from product.tests.test_public_playbook import catalogue

from eii_product.api import playbooks, results, tools
from eii_product.api.area_context import RoutingSource
from eii_product.api.session_store import SessionStore
from eii_product.api.workers import AnswerWorkers
from eii_product.assistant.playbooks import engine
from eii_product.ledger import local
from eii_product.ledger.local import LocalLedger, tool_entry
from eii_product.store.protocol import StoreRefusal
from eii_product.tools.make_area import ArgumentError, MakeAreaResult

# Seconds that a held side waits before it notes that nothing let it go.
LIMIT = 10
# Seconds that a whole scene may take.
SCENE = 6 * LIMIT
# The name of the request that asks, seen in its worker thread too.
ASKER: ContextVar[str] = ContextVar("ASKER", default="nobody")
IDENTITY = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")

# The statements of the ledger before this change, as literal text.
OLD_TABLE = (
    "CREATE TABLE IF NOT EXISTS ledger_entry (entry_id TEXT, occurred_at TEXT, "
    "seat_key TEXT, organisation_id TEXT, brief_id TEXT, answer_id TEXT, kind TEXT, "
    "playbook TEXT, tool TEXT, arguments TEXT, question_text TEXT, area_cell TEXT, "
    "activity_key TEXT, release_id TEXT, engine TEXT, status TEXT, fact_ids TEXT, "
    "writer TEXT, injection_flag TEXT, origin TEXT, PRIMARY KEY (entry_id), "
    "CHECK (origin = 'live'))"
)
OLD_ROW = "INSERT INTO ledger_entry VALUES (" + ",".join("?" * 20) + ")"


class Together(Client):
    """The same client; its requests are awaited together on one event loop."""

    def request(self, *args, **kwargs):
        unstarted = SimpleNamespace(run=lambda request: request)
        with patch.object(public_http_support, "asyncio", unstarted):
            return super().request(*args, **kwargs)


class Held:
    """Calls held inside the code under test until the event loop lets them go."""

    def __init__(self, real, wanted=1, bound=LIMIT):
        self.real = real
        self.wanted = wanted
        self.bound = bound
        self.order = []
        self.loop = threading.get_ident()
        self.threads = []
        self.inside = self.most = 0
        self.lock = threading.Lock()
        self.entered, self.free, self.left = (threading.Event() for _ in range(3))

    def __call__(self, *args, **kwargs):
        with self.lock:
            self.threads.append(threading.get_ident())
            self.inside += 1
            self.most = max(self.most, self.inside)
            if self.inside == self.wanted:
                self.entered.set()
        if threading.get_ident() != self.loop and not self.free.wait(self.bound):
            self.order.append("ran out")
            self.free.set()
        try:
            return self.real(*args, **kwargs)
        finally:
            with self.lock:
                self.inside -= 1
            self.left.set()

    def let_go(self):
        self.order.append("let go")
        self.free.set()


async def happens(event):
    """Wait beside the event loop; a wait that ran out fails the test."""
    assert await asyncio.to_thread(event.wait, LIMIT), "the wait ran out"


def on_one_loop(scene):
    async def bounded():
        async with asyncio.timeout(SCENE):
            return await scene()

    return asyncio.run(bounded())


class FullPlaces:
    """Every place taken; one request is cancelled and one more asks for a place.

    Each held call ends by the test's own signal, one by one. What happens is written
    down in order, so that no two clocks are compared.
    """

    ONE_MORE = "one more"

    def __init__(self, real, places, bound=2 * SCENE):
        self.real = real
        self.held = {f"held {n}": Held(real, bound=bound) for n in range(places)}
        self.order = []
        self.asked = threading.Event()
        self.worked = threading.Event()
        self.limiter = None
        self.queued = None

    def __call__(self, *args, **kwargs):
        who = ASKER.get()
        self.order.append(f"{who} in")
        try:
            return self.held.get(who, self.real)(*args, **kwargs)
        finally:
            self.order.append(f"{who} out")
            if who == self.ONE_MORE:
                self.worked.set()

    def ask(self, who, request):
        """One request of its own name; its worker thread keeps the name."""
        context = copy_context()
        context.run(ASKER.set, who)
        return asyncio.create_task(request(), context=context)

    async def scene(self, request):
        real_run = AnswerWorkers.run

        async def run(workers, make):
            if ASKER.get() == self.ONE_MORE:
                self.limiter = workers.limiter
                self.order.append(f"{self.ONE_MORE} asks for a place")
                self.asked.set()
            return await real_run(workers, make)

        first, *others = self.held
        try:
            with patch.object(AnswerWorkers, "run", run):
                tasks = {who: self.ask(who, request) for who in self.held}
                for held in self.held.values():
                    await happens(held.entered)
                tasks[first].cancel()
                await asyncio.gather(tasks[first], return_exceptions=True)
                self.order.append(f"{first} cancelled")
                waiting = self.ask(self.ONE_MORE, request)
                await happens(self.asked)
                started = False
                try:
                    await asyncio.wait_for(asyncio.shield(waiting), LIMIT)
                    started = True
                except TimeoutError:
                    started = False
                self.queued = self.limiter.statistics().tasks_waiting
                # The cancelled request's worker alone ends; the others stay held.
                self.order.append(f"{first} let go")
                self.held[first].let_go()
                await happens(self.worked)
                await waiting
                for who in others:
                    self.held[who].let_go()
                await asyncio.gather(*(tasks[who] for who in others))
        finally:
            for held in self.held.values():
                held.free.set()
        return started

    def ends_by_the_test(self):
        """A hold that its own clock ended proves nothing."""
        ran_out = [who for who, held in self.held.items() if "ran out" in held.order]
        assert ran_out == [], "a hold ran out by its own clock; nothing is proved"

    def place_follows_the_work(self):
        """The one more starts its work only after the cancelled one's has ended."""
        first, *others = self.held
        places = len(self.held)
        assert sorted(self.order[:places]) == [f"{who} in" for who in self.held]
        assert self.order[places : places + 6] == [
            f"{first} cancelled",
            f"{self.ONE_MORE} asks for a place",
            f"{first} let go",
            f"{first} out",
            f"{self.ONE_MORE} in",
            f"{self.ONE_MORE} out",
        ]
        assert sorted(self.order[places + 6 :]) == [f"{who} out" for who in others]
        assert self.queued == 1, "the one more did not wait for a place"
        assert self.limiter.borrowed_tokens == 0, "a worker is left behind"


@contextmanager
def limits():
    """Every application limit at which an answer takes its turn."""
    found = []
    real = playbooks.in_worker_thread

    async def run(make, owner):
        limiter = getattr(owner, "limiter", owner)
        if limiter not in found:
            found.append(limiter)
        return await real(make, owner)

    with (
        patch.object(playbooks, "in_worker_thread", run),
        patch.object(tools, "in_worker_thread", run),
    ):
        yield found


async def settled(held, found, count):
    """Until each of the requests is inside or waits its turn at a limit."""
    async with asyncio.timeout(3 * LIMIT):
        while "ran out" not in held.order and count > held.inside + sum(
            limit.statistics().tasks_waiting for limit in found
        ):
            await asyncio.sleep(0)


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    work = tmp_path_factory.mktemp("answers-in-a-thread")
    app, store, ledger = build_fixture_app(work, work / "web")
    yield SimpleNamespace(
        app=app,
        store=store,
        ledger=ledger,
        mount=app.state.release_mount,
        recorder=None,
    )
    ledger.close()
    store.close()


def story(client, place=1):
    pin = {"lat": place, "lon": place}
    return client.post(
        "/api/playbooks/site_check",
        json={
            "activity": "INVENTED-activity",
            "lang": "en",
            "pin": pin,
            "mode": "walk",
            "cutoff": 15,
        },
    )


def area(client, place=1):
    return client.post(
        "/api/tools/make_area",
        json={"latitude": place, "longitude": place, "mode": "walk", "cutoff": 5},
    )


def search(client):
    return client.post(
        "/api/tools/resolve",
        json={"text": "INVENTED-activity", "lang": "en", "kind": "activity"},
    )


# How each kind of answer is asked for, answered, and made.
ASK = {"story": story, "tool": area, "search": search}
ANSWERED = {"story": 202, "tool": 200}
MAKER = {"story": (playbooks, "execute"), "tool": (tools, "make_area")}


def events(served, started):
    """The events of one answer, its new ids replaced."""
    text = Client(served.app).get(started.json()["events_url"]).text
    assert "event: done" in text
    return IDENTITY.sub("INVENTED-id", text)


def plain(rows):
    """Ledger rows without the ids and times that are new in each request."""
    new = {"entry_id", "occurred_at", "answer_id"}
    return [{key: row[key] for key in row if key not in new} for row in rows]


def alone(served, place=1):
    """One story on its own: its events and its ledger rows."""
    before = served.ledger.row_count()
    started = story(Client(served.app), place)
    assert started.status_code == 202
    return events(served, started), plain(served.ledger.rows()[before:])


def left_behind(served):
    """All that an answer can leave: rows, session slots and admitted facts."""
    return (
        served.ledger.rows(),
        served.app.state.sessions.count,
        {seat: set(facts) for seat, facts in served.mount.answered.items()},
        set(served.mount.emitted),
    )


@pytest.mark.parametrize("kind", ["story", "tool"])
def test_a_light_request_is_answered_meanwhile(served, kind):
    held = Held(getattr(*MAKER[kind]))

    async def scene():
        answer = asyncio.create_task(ASK[kind](Together(served.app)))
        await happens(held.entered)
        light = await Together(served.app).get("/api/release")
        held.order.append("light request answered")
        held.let_go()
        return light, await answer

    with patch.object(*MAKER[kind], held):
        light, answer = on_one_loop(scene)
    assert held.threads and held.loop not in held.threads, "answer ran on the loop"
    assert held.order == ["light request answered", "let go"]
    assert (light.status_code, answer.status_code) == (200, ANSWERED[kind])


def test_two_answers_at_once(served, monkeypatch):
    places = (1, 2)
    single = [alone(served, place) for place in places]
    assert single[0] != single[1]
    meeting, met, real = threading.Barrier(2), [], engine.tool_entry

    def together(**entry):
        # The two answers make each of their entries at the same moment.
        try:
            meeting.wait(LIMIT)
            met.append("met")
        except threading.BrokenBarrierError:
            met.append("alone")
        return real(**entry)

    monkeypatch.setattr(engine, "tool_entry", together)
    clients = [Together(served.app) for _ in places]

    async def scene():
        pairs = zip(clients, places, strict=True)
        return await asyncio.gather(*(story(*pair) for pair in pairs))

    before = served.ledger.row_count()
    started = on_one_loop(scene)
    assert met == ["met"] * sum(len(rows) for _, rows in single)
    assert [answer.status_code for answer in started] == [202, 202]
    pieces = [
        (answer_id, plain(rows))
        for answer_id, rows in groupby(
            served.ledger.rows()[before:], key=itemgetter("answer_id")
        )
    ]
    assert len(pieces) == 2
    for client, answer, (told, rows) in zip(clients, started, single, strict=True):
        assert events(served, answer) == told
        assert (answer.json()["answer_id"], rows) in pieces
        # Each session holds exactly the facts of its own answer.
        own = served.mount.answered[client.cookies["eii_session"]]
        assert own and set(own) == set(re.findall(r'"fact_id":"(f_[0-9a-f]+)"', told))
        reader = Client(served.app)
        reader.cookies.update(client.cookies)
        for fact_id in own:
            chain_of = reader.get("/api/facts/" + fact_id + "/lineage")
            assert (chain_of.status_code, chain_of.json()["fact_id"]) == (200, fact_id)


def test_the_ledger_stays_on_its_thread(served, monkeypatch):
    threads = {kind: set() for kind in ("ledger", "store", "route", "chain", "body")}

    def noted(kind, real):
        def call(*args, **kwargs):
            threads[kind].add(threading.get_ident())
            return real(*args, **kwargs)

        return call

    for name in ("transaction", "write", "require_entry", "require_entries"):
        call = noted("ledger", getattr(served.ledger, name))
        monkeypatch.setattr(served.ledger, name, call)
    contexts = served.app.state.area_contexts
    route = RoutingSource.from_call(noted("route", contexts.routing.call))
    monkeypatch.setattr(contexts, "routing", route)
    for kind, owner, name in (
        ("store", served.store, "fetch"),
        ("chain", served.mount, "checked"),
        ("body", results, "jsonable_encoder"),
    ):
        monkeypatch.setattr(owner, name, noted(kind, getattr(owner, name)))

    async def scene():
        client = Together(served.app)
        # No named place: its area is made at each request (decision 0230), so
        # the route is asked here also after the cases before on this application.
        answers = [await story(client, 2), await search(client), await area(client, 2)]
        card = {
            "area_id": answers[-1].json()["payload"]["area_id"],
            "month_key": "2026-03",
        }
        answers.append(await client.post("/api/tools/night_lights", json=card))
        assert answers[-1].json()["facts"]
        return threading.get_ident(), [answer.status_code for answer in answers]

    loop, statuses = on_one_loop(scene)
    assert threads.pop("ledger") == {loop}
    # No query, route, source chain or body of the two routes is made on the loop.
    assert [kind for kind, own in threads.items() if loop in own] == []
    assert statuses == [202, 200, 200, 200]
    assert all(threads.values())


def raising(owner, name, error):
    """One named step of the answer raises one error."""
    return lambda served: patch.object(owner(served), name, side_effect=error)


def returning(status, reason=None, payload=None):
    """A tool result that the resolver of an area could hand over."""

    def result(served):
        made = MakeAreaResult(
            "make_area", status, reason, served.store.release_id, payload
        )
        return patch.object(tools, "make_area", return_value=made)

    return result


def first_entry(**changed):
    """The first entry of a story gets other values."""

    def made(**values):
        row = tool_entry(**values)
        return {**row, **changed} if values["tool"] == "resolve" else row

    return patch.object(engine, "tool_entry", made)


@contextmanager
def taken_id(served):
    """Another answer's row already has the id of the story's first entry."""
    row = entry("INVENTED-other")
    served.ledger.write(row)
    with first_entry(entry_id=row["entry_id"]):
        yield


def failing_commit(served):
    """The first transaction fails once its body is complete; the others are real."""
    real = served.ledger.transaction

    @contextmanager
    def first():
        with real():
            yield
            raise RuntimeError("INVENTED-commit-failure")

    later = iter(real, None)
    return patch.object(
        served.ledger, "transaction", side_effect=chain([first()], later)
    )


def full_store(served):
    """No new session fits any more."""
    sessions = SessionStore(1)
    # The one visit came back: it never makes room for a new one (decision 0310).
    sessions.admit(sessions.admit(None).key)
    return patch.object(served.app.state, "sessions", sessions)


STORE = StoreRefusal("STORE_UNAVAILABLE")
CHAIN = ValueError("chain_refused")
DISK = sqlite3.OperationalError("INVENTED-disk")
of_mount, of_ledger = attrgetter("mount"), attrgetter("ledger")


def of_playbooks(_served):
    return playbooks


# Each refusal as the code before this change gave it: the kind of answer, the
# planted fault, then status, code, message key, and whether the log names the
# answer and its release.
REFUSALS = {
    "store, story": (
        *("story", raising(of_playbooks, "execute", STORE)),
        *(503, "STORE_UNAVAILABLE", "store_unavailable", True),
    ),
    "time, story": (
        *("story", raising(of_playbooks, "execute", TimeoutError())),
        *(504, "QUERY_TIMEOUT", "operation_timeout", True),
    ),
    "argument, story": (
        *("story", raising(of_playbooks, "execute", ArgumentError("INVALID_ARGUMENT"))),
        *(422, "INVALID_ARGUMENT", "INVALID_ARGUMENT", False),
    ),
    "chain, story": (
        *("story", raising(of_mount, "prepare_answer", CHAIN)),
        *(500, "INTERNAL", "chain_refused", True),
    ),
    "store in a chain, story": (
        *("story", raising(of_mount, "prepare_answer", STORE)),
        *(503, "STORE_UNAVAILABLE", "store_unavailable", True),
    ),
    "time in a chain, story": (
        *("story", raising(of_mount, "prepare_answer", TimeoutError())),
        *(504, "QUERY_TIMEOUT", "operation_timeout", True),
    ),
    "fault in a chain, story": (
        *("story", raising(of_mount, "prepare_answer", RuntimeError("INVENTED"))),
        *(500, "INTERNAL", "operation_failed", True),
    ),
    "disk, story": (
        *("story", raising(of_ledger, "write", DISK)),
        *(500, "PLAYBOOK_FAILED", "operation_failed", True),
    ),
    "last check, story": (
        *("story", raising(of_ledger, "require_entries", DISK)),
        *(500, "PLAYBOOK_FAILED", "operation_failed", True),
    ),
    "taken id, story": (
        *("story", taken_id),
        *(500, "INTERNAL", "ledger_replay_conflict", True),
    ),
    "origin, story": (
        *("story", lambda _: first_entry(origin="INVENTED")),
        *(500, "INTERNAL", "ledger_entry_invalid", True),
    ),
    "savepoint, story": (
        *("story", raising(of_ledger, "transaction", DISK)),
        *(500, "INTERNAL", "operation_failed", True),
    ),
    "commit, story": (
        *("story", failing_commit),
        *(500, "INTERNAL", "operation_failed", True),
    ),
    "sessions, story": (
        *("story", full_store),
        *(429, "RATE_LIMITED", "rate_limited", False),
    ),
    "argument, tool": (
        *("tool", returning("INVALID_ARGUMENT", "shape_invalid")),
        *(422, "INVALID_ARGUMENT", "shape_invalid", False),
    ),
    "status, tool": (
        *("tool", returning("INVENTED")),
        *(500, "INTERNAL", "internal", False),
    ),
    "payload, tool": (
        *("tool", returning("OK", payload={"INVENTED": object()})),
        *(500, "INTERNAL", "operation_failed", False),
    ),
    "disk, tool": (
        *("tool", raising(of_ledger, "write", DISK)),
        *(500, "INTERNAL", "operation_failed", False),
    ),
    "savepoint, tool": (
        *("tool", raising(of_ledger, "transaction", DISK)),
        *(500, "INTERNAL", "operation_failed", False),
    ),
    "commit, tool": (
        *("tool", failing_commit),
        *(500, "INTERNAL", "operation_failed", False),
    ),
    "chain, search": (
        *("search", raising(of_mount, "prepare_card", CHAIN)),
        *(500, "INTERNAL", "chain_refused", False),
    ),
    "store in a chain, search": (
        *("search", raising(of_mount, "prepare_card", STORE)),
        *(503, "STORE_UNAVAILABLE", "store_unavailable", False),
    ),
}


@pytest.mark.parametrize("case", REFUSALS)
def test_refusals_stay(served, capsys, case):
    kind, plant, *expected = REFUSALS[case]
    client = Client(served.app)
    with plant(served):
        before = left_behind(served)
        refused = ASK[kind](client)
        assert left_behind(served) == before
    assert client.cookies == {}
    error = refused.json()["error"]
    logged = json.loads(capsys.readouterr().out)
    named = logged["answer_id"] is not None and bool(UUID(logged["answer_id"]))
    assert [refused.status_code, error["code"], error["message_key"], named] == expected
    assert logged["release_id"] == (served.store.release_id if named else None)
    assert (logged["status"], logged["error_id"]) == (
        refused.status_code,
        error["error_id"],
    )


@pytest.mark.parametrize("status", ["INVALID_ARGUMENT", "INVENTED"])
def test_a_refusal_is_told_on_the_loop(served, monkeypatch, status):
    """One thread writes the log, so that no line breaks another."""
    threads, real = [], results.refusal

    def refusal(*args, **kwargs):
        threads.append(threading.current_thread())
        return real(*args, **kwargs)

    monkeypatch.setattr(results, "refusal", refusal)
    with returning(status)(served):
        assert area(Client(served.app)).status_code >= 422
    assert threads == [threading.main_thread()]


def rows_meanwhile(ledger):
    """The rows as the ledger's own thread sees them, asked from any thread."""
    if threading.current_thread() is threading.main_thread():
        return ledger.rows()
    return anyio.from_thread.run_sync(ledger.rows)


@pytest.mark.parametrize("valid", [True, False])
def test_no_row_before_the_chains(served, monkeypatch, valid):
    before, seen = left_behind(served), []
    real = served.mount.prepare_answer

    def prepare_answer(bundle):
        seen.append(rows_meanwhile(served.ledger))
        if not valid:
            key, evidence = next(iter(bundle.facts.items()))
            foreign = evidence.fact.model_copy(update={"release_id": "ef" * 32})
            bundle.facts[key] = replace(evidence, fact=foreign)
        return real(bundle)

    monkeypatch.setattr(served.mount, "prepare_answer", prepare_answer)
    started = story(Client(served.app))
    assert seen == [before[0]]
    if valid:
        assert started.status_code == 202
        assert served.ledger.row_count() > len(before[0])
    else:
        assert started.status_code == 500
        assert started.json()["error"]["message_key"] == "chain_refused"
        assert left_behind(served) == before


def test_the_own_slot_is_freed(served):
    known, newcomer = Client(served.app), Client(served.app)
    assert story(known).status_code == 202
    before = left_behind(served)
    for client in (newcomer, known):
        with failing_commit(served):
            refused = story(client)
        assert refused.json()["error"]["message_key"] == "operation_failed"
        # The newcomer's slot is free again; the known session keeps its own.
        assert left_behind(served) == before
    sessions = served.app.state.sessions
    assert newcomer.cookies == {}
    assert sessions.admit(known.cookies["eii_session"]).created is False


@pytest.mark.parametrize("kind, most", [("story", 4), ("tool", 8)])
def test_four_stories_and_eight_tools(served, kind, most):
    single = alone(served)
    before = left_behind(served)
    held = Held(getattr(*MAKER[kind]))

    async def scene():
        client = Together(served.app)
        asked = [
            asyncio.create_task(ASK[kind](Together(served.app)))
            for _ in range(most + 1)
        ]
        await settled(held, found, most + 1)
        inside = held.inside
        if inside != most:
            # A wrong capacity fails directly, before asking the other kind
            # could block behind that same planted limit.
            held.let_go()
            await asyncio.gather(*asked)
            assert inside == most
        # The one that waits its turn holds nothing.
        waiting = left_behind(served)
        # A light request and the other kind of answer do not wait.
        other = area if kind == "story" else story
        others = [await client.get("/api/release"), await other(client)]
        held.order.append("others answered")
        held.let_go()
        return waiting, others, await asyncio.gather(*asked)

    with limits() as found, patch.object(*MAKER[kind], held):
        waiting, others, answers = on_one_loop(scene)
    assert held.most == most
    assert held.order == ["others answered", "let go"]
    assert waiting == before
    assert [other.status_code < 300 for other in others] == [True, True]
    # The one that waited ends as right as the others.
    assert [answer.status_code for answer in answers] == [ANSWERED[kind]] * (most + 1)
    if kind == "story":
        assert [events(served, answer) for answer in answers] == [single[0]] * 5


def test_each_application_has_its_own_limits(served):
    other = FastAPI()
    other.include_router(
        playbooks.build_router(served.store, served.ledger, catalogue())
    )
    held = Held(playbooks.execute)

    async def scene():
        asked = [
            asyncio.create_task(story(Together(app)))
            for app in [served.app] * 4 + [other]
        ]
        await settled(held, found, 5)
        inside = held.inside
        held.let_go()
        await asyncio.gather(*asked)
        return inside

    with limits() as found, patch.object(playbooks, "execute", held):
        assert on_one_loop(scene) == 5


@pytest.mark.parametrize("how", ["task", "scope"])
@pytest.mark.parametrize("kind", ["story", "tool"])
def test_a_cancelled_request_leaves_nothing(served, kind, how):
    single, before, made = alone(served), left_behind(served), []
    # A story is held at its last step, when all its entries are made.
    at = (served.mount, "prepare_answer") if kind == "story" else MAKER["tool"]
    held, real = Held(getattr(*at)), playbooks.execute

    def execute(*args, **kwargs):
        made.append(args[5])
        return real(*args, **kwargs)

    async def scene():
        scope = anyio.CancelScope()

        async def asked():
            with scope:
                return await ASK[kind](Together(served.app))

        request = asyncio.create_task(asked())
        await happens(held.entered)
        (request if how == "task" else scope).cancel()
        held.order.append("cancelled")
        held.let_go()
        ended = await asyncio.gather(request, return_exceptions=True)
        await happens(held.left)
        return ended[0]

    with patch.object(*at, held), patch.object(playbooks, "execute", execute):
        ended = on_one_loop(scene)
    assert held.threads and held.loop not in held.threads, "answer ran on the loop"
    assert held.order == ["cancelled", "let go"]
    assert left_behind(served) == before
    assert ended is None or type(ended) is asyncio.CancelledError
    for answer_id in made:
        kept = Client(served.app).get("/api/answers/" + answer_id + "/events")
        assert kept.status_code == 404
    assert len(made) == (kind == "story")
    # The next story is right, and only its own rows are new.
    assert alone(served) == single
    assert plain(served.ledger.rows()[len(before[0]) :]) == single[1]


def entry(answer="INVENTED-answer", **changed):
    row = tool_entry(
        answer_id=answer,
        tool="INVENTED-tool",
        arguments={"own": "INVENTED-own"},
        release_id="ab" * 32,
        engine="embedded",
        status="OK",
        fact_ids=["INVENTED-fact"],
    )
    return {**row, **changed}


def stored(row):
    """One row in the form in which the code before this change stored it."""
    return [
        json.dumps(value, sort_keys=True, separators=(",", ":"))
        if key in ("arguments", "fact_ids")
        else value
        for key, value in row.items()
    ]


@pytest.fixture
def ledger(tmp_path):
    with closing(LocalLedger(tmp_path / "INVENTED-ledger.sqlite")) as ledger:
        yield ledger


def test_the_ledger_reads_its_own_rows(ledger, monkeypatch):
    others = (
        entry("INVENTED-other-" + str(number), arguments={}, fact_ids=[])
        for number in range(2000)
    )
    ledger.connection.executemany(OLD_ROW, map(stored, others))
    decoded = []

    def loads(text):
        decoded.append(text)
        return json.loads(text)

    counted = SimpleNamespace(dumps=json.dumps, loads=loads)
    monkeypatch.setattr(local, "json", counted)
    own = entry()
    ledger.write(own)
    ledger.require_entry(own)
    ledger.require_entries([own])
    assert set(decoded) == {'{"own":"INVENTED-own"}', '["INVENTED-fact"]'}
    # One row for each of the three checks, in its two JSON columns.
    assert len(decoded) == 6
    assert ledger.row_count() == 2001


@pytest.mark.parametrize(
    "case", ["replay", "changed", "missing", "too many", "other order"]
)
def test_the_ledger_still_refuses_its_own_rows(ledger, case):
    ledger.write(entry("INVENTED-other"))
    own = [entry(), entry()]
    for row in own:
        ledger.write(row)
    ledger.require_entries(own)
    if case == "replay":
        ledger.write(own[0])
        with pytest.raises(ValueError, match=r"^ledger_replay_conflict$"):
            ledger.write({**own[0], "status": "NO_DATA"})
        ledger.require_entries(own)
        return
    if case == "changed":
        ledger.connection.execute(
            "UPDATE ledger_entry SET status = 'NO_DATA' WHERE entry_id = ?",
            [own[0]["entry_id"]],
        )
    elif case == "missing":
        ledger.connection.execute(
            "DELETE FROM ledger_entry WHERE entry_id = ?", [own[0]["entry_id"]]
        )
    elif case == "too many":
        ledger.connection.execute(OLD_ROW, stored(entry()))
    else:
        own.reverse()
    with pytest.raises(ValueError, match=r"^ledger_cardinality$"):
        ledger.require_entries(own)
    if case in {"changed", "missing"}:
        with pytest.raises(ValueError, match=r"^ledger_cardinality$"):
            ledger.require_entry(own[0])
    else:
        ledger.require_entry(own[0])


def test_an_old_file_goes_on(tmp_path):
    path = tmp_path / "INVENTED-old-ledger.sqlite"
    old = [entry("INVENTED-old-" + str(number // 8)) for number in range(24)]
    schema = "SELECT type, name, tbl_name, sql FROM sqlite_master"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(OLD_TABLE)
        connection.executemany(OLD_ROW, map(stored, old))
        connection.commit()
        before = connection.execute(schema).fetchall()
    new = [entry("INVENTED-new") for _ in range(2)]
    with closing(LocalLedger(path)) as opened:
        assert opened.rows() == old
        for row in new:
            opened.write(row)
        opened.require_entries(old[8:16])
        opened.require_entries(new)
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute(schema).fetchall() == before
        kept = connection.execute("SELECT * FROM ledger_entry ORDER BY rowid")
        assert [list(row) for row in kept] == [
            [str(int(v)) if v is False else v for v in stored(row)] for row in old + new
        ]
    with closing(LocalLedger(path)) as opened:
        assert opened.rows() == old + new


def recorder(served):
    """A new one of what a story's execution is handed to write its entries into."""
    if served.recorder is None:
        handed, real = [], playbooks.execute

        def execute(*args, **kwargs):
            handed.append(args[4])
            return real(*args, **kwargs)

        with patch.object(playbooks, "execute", execute):
            assert story(Client(served.app)).status_code == 202
        assert not isinstance(handed[0], LocalLedger), "it is the real ledger"
        served.recorder = type(handed[0])
    return served.recorder()


def refused_with(holder, step, given):
    """The kind and the text of a refusal, or nothing."""
    try:
        getattr(holder, step)(given)
    except Exception as error:
        return type(error), str(error)
    return None


CHANGES = {
    "column": lambda row: {key: row[key] for key in row if key != "writer"},
    "origin": lambda row: {**row, "origin": "INVENTED"},
    "kind": lambda row: {**row, "kind": "INVENTED"},
    "coordinates": lambda row: {**row, "arguments": {"pin": {"lat": 1, "lon": 1}}},
}


@pytest.mark.parametrize("case", [*CHANGES, "replay"])
def test_the_recorder_refuses_like_the_ledger(served, ledger, case):
    for holder in (recorder(served), ledger):
        first, second = entry(), entry()
        holder.write(first)
        if case == "replay":
            holder.write(first)
            wrong = {**first, "status": "NO_DATA"}
        else:
            wrong = CHANGES[case](second)
        reason = "replay_conflict" if case == "replay" else "entry_invalid"
        assert refused_with(holder, "write", wrong) == (ValueError, "ledger_" + reason)
        # The refused entry left nothing; the first one stands alone.
        assert refused_with(holder, "require_entries", [first]) is None
        missing = (ValueError, "ledger_cardinality")
        assert refused_with(holder, "require_entry", wrong) == missing


def test_an_entry_that_would_come_back_changed_is_refused(served, ledger):
    changed = entry(arguments={1: "INVENTED"})
    for holder in (recorder(served), ledger):
        refused = refused_with(holder, "write", changed)
        assert refused == (ValueError, "ledger_cardinality")


VALUES = {
    "entry_id": st.sampled_from(["INVENTED-a", "INVENTED-b", "INVENTED-c"]),
    "answer_id": st.sampled_from(["INVENTED-one", "INVENTED-two"]),
    "status": st.sampled_from(["OK", "NO_DATA"]),
    "origin": st.sampled_from(["live", "live", "live", "INVENTED"]),
    "arguments": st.sampled_from([{}, {}, {"month": 1}, {"pin": {}}, {1: "INVENTED"}]),
    "fact_ids": st.sampled_from([[], ["INVENTED"], ("INVENTED",), {"INVENTED"}]),
}
STEPS = st.lists(
    st.tuples(
        st.sampled_from(["write", "write", "require_entry", "require_entries"]),
        st.fixed_dictionaries(VALUES),
    ),
    max_size=8,
)


def outcomes(holder, steps):
    """What each step gives: nothing, or the kind and text of its refusal."""
    base, written, found = entry(occurred_at="INVENTED-time"), [], []
    for step, changed in steps:
        row = {**base, **changed}
        same = [own for own in written if own["answer_id"] == row["answer_id"]]
        given = same if step == "require_entries" else row
        found.append(refused_with(holder, step, given))
        if step == "write" and found[-1] is None and row not in written:
            written.append(row)
    return found


@settings(deadline=None)
@given(steps=STEPS)
def test_any_entries_are_refused_alike(served, steps):
    with closing(LocalLedger(Path(":memory:"))) as ledger:
        assert outcomes(recorder(served), steps) == outcomes(ledger, steps)


@pytest.fixture
def fresh(tmp_path):
    app, store, ledger = build_fixture_app(tmp_path, tmp_path / "web")
    yield SimpleNamespace(
        app=app, store=store, ledger=ledger, mount=app.state.release_mount
    )
    ledger.close()
    store.close()


def test_two_first_searches_load_one_index(served, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from eii_product.store.registry import PACKAGED
    from eii_product.tools.resolve import QUERY_NAMES, ResolveContext, resolve

    meeting = threading.Barrier(2)
    reads, indexes = [], []
    real = served.store.fetch

    class TogetherContext(ResolveContext):
        def index_for(self, store):
            meeting.wait(LIMIT)
            index = super().index_for(store)
            indexes.append(index)
            return index

    def fetch(query, params):
        reads.append(query.name)
        return real(query, params)

    context = TogetherContext(PACKAGED)
    monkeypatch.setattr(served.store, "fetch", fetch)
    request = {"text": "INVENTED-Craft", "lang": "en", "kind": "activity"}
    with ThreadPoolExecutor(max_workers=2) as threads:
        asked = [
            threads.submit(resolve, served.store, request, context) for _ in range(2)
        ]
        answers = [answer.result(LIMIT) for answer in asked]
    assert reads == list(QUERY_NAMES), "the first search loaded twice"
    assert indexes[0] is indexes[1]
    assert answers[0] == answers[1]
    assert answers[0].status == "OK"
    assert len(context._indexes) == 1


def test_failed_index_load_is_not_kept(served, monkeypatch):
    from eii_product.store.registry import PACKAGED
    from eii_product.tools.resolve import QUERY_NAMES, ResolveContext, resolve

    context, reads = ResolveContext(PACKAGED), []
    real = served.store.fetch

    def fetch(query, params):
        reads.append(query.name)
        if len(reads) == 3:
            raise StoreRefusal("STORE_UNAVAILABLE")
        return real(query, params)

    monkeypatch.setattr(served.store, "fetch", fetch)
    request = {"text": "INVENTED-Craft", "lang": "en", "kind": "activity"}
    with pytest.raises(StoreRefusal, match=r"^STORE_UNAVAILABLE$"):
        resolve(served.store, request, context)
    assert context._indexes == {}, "a partial index was kept"
    result = resolve(served.store, request, context)
    assert result.status == "OK"
    assert reads == [*QUERY_NAMES[:3], *QUERY_NAMES]
    ready = context.index_for(served.store)
    assert context.index_for(served.store) is ready
    assert len(reads) == 9


@pytest.mark.parametrize("kind, most", [("story", 4), ("tool", 8)])
def test_cancelled_worker_keeps_its_place(served, kind, most):
    held = Held(getattr(*MAKER[kind]), most)

    async def scene():
        asked = [
            asyncio.create_task(ASK[kind](Together(served.app))) for _ in range(most)
        ]
        await happens(held.entered)
        waiting = asyncio.create_task(ASK[kind](Together(served.app)))
        await settled(held, found, most + 1)
        asked[0].cancel()
        cancelled = await asyncio.gather(asked[0], return_exceptions=True)
        # Cancellation has unwound the host task. Read capacity before letting
        # its native thread end; a replacement must still be in the queue.
        stats = found[0].statistics()
        inside = held.inside
        held.let_go()
        answers = await asyncio.gather(*asked[1:], waiting)
        await happens(held.left)
        return cancelled, stats, inside, answers

    with limits() as found, patch.object(*MAKER[kind], held):
        cancelled, stats, inside, answers = on_one_loop(scene)
    assert type(cancelled[0]) is asyncio.CancelledError
    assert (stats.borrowed_tokens, stats.tasks_waiting) == (most, 1)
    assert inside == held.most == most
    assert len(held.threads) == most + 1
    assert [answer.status_code for answer in answers] == [ANSWERED[kind]] * most


@pytest.mark.parametrize("kind, most", [("story", 4), ("tool", 8)])
def test_cancelled_queued_request_never_starts(served, kind, most):
    held = Held(getattr(*MAKER[kind]), most)

    async def scene():
        asked = [
            asyncio.create_task(ASK[kind](Together(served.app))) for _ in range(most)
        ]
        await happens(held.entered)
        waiting = asyncio.create_task(ASK[kind](Together(served.app)))
        await settled(held, found, most + 1)
        waiting.cancel()
        await asyncio.sleep(0)
        stats = found[0].statistics()
        held.let_go()
        cancelled = await asyncio.gather(waiting, return_exceptions=True)
        answers = await asyncio.gather(*asked)
        return cancelled, stats, answers

    with limits() as found, patch.object(*MAKER[kind], held):
        cancelled, stats, answers = on_one_loop(scene)
    assert type(cancelled[0]) is asyncio.CancelledError
    assert (stats.borrowed_tokens, stats.tasks_waiting) == (most, 0)
    assert len(held.threads) == most, "cancelled queued work started"
    assert [answer.status_code for answer in answers] == [ANSWERED[kind]] * most


@pytest.mark.parametrize("kind", ["story", "tool"])
@pytest.mark.parametrize("fails", [False, True])
def test_shutdown_waits_for_cancelled_worker(fresh, monkeypatch, kind, fails):
    before = left_behind(fresh)
    read_open, closed, errors = [], threading.Event(), []
    at_close = []
    finished = threading.Event()
    worker = playbooks.in_worker_thread

    async def watched(make, *args):
        def complete():
            try:
                return make()
            finally:
                finished.set()

        return await worker(complete, *args)

    monkeypatch.setattr(playbooks, "in_worker_thread", watched)
    monkeypatch.setattr(tools, "in_worker_thread", watched)
    real = getattr(*MAKER[kind])

    def last_read(*args, **kwargs):
        read_open.append(not closed.is_set())
        if fails:
            raise StoreRefusal("STORE_UNAVAILABLE")
        return real(*args, **kwargs)

    held = Held(last_read)
    monkeypatch.setattr(*MAKER[kind], held)

    async def scene():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, error: errors.append(error))
        lifespan = fresh.app.router.lifespan_context(fresh.app)
        await lifespan.__aenter__()
        request = asyncio.create_task(ASK[kind](Together(fresh.app)))
        await happens(held.entered)
        request.cancel()
        await asyncio.gather(request, return_exceptions=True)
        began = asyncio.Event()

        async def shutdown():
            began.set()
            await lifespan.__aexit__(None, None, None)
            at_close.append(left_behind(fresh))
            fresh.ledger.close()
            fresh.store.close()
            closed.set()

        ending = asyncio.create_task(shutdown())
        await began.wait()
        ended_early = ending.done()
        held.let_go()
        await ending
        await happens(finished)
        await happens(held.left)
        # Finished operations impose no wait on another start and shutdown.
        async with fresh.app.router.lifespan_context(fresh.app):
            pass
        return ended_early

    assert on_one_loop(scene) is False, "shutdown ended before the worker"
    assert read_open == [True], "the worker's last read found a closed store"
    assert at_close == [before]
    assert errors == [], "a cancelled worker's error was not retrieved"


def test_last_release_failure_rolls_back(ledger):
    releases = []

    def authorise(action, operation, _name, _database, _trigger):
        if action == sqlite3.SQLITE_SAVEPOINT and operation == "RELEASE":
            releases.append(operation)
            # The nested write releases successfully; the real outer release
            # fails once, and recovery can then roll back and release it.
            if len(releases) == 2:
                return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    ledger.connection.set_authorizer(authorise)
    with pytest.raises(sqlite3.DatabaseError, match=r"^not authorized$"):
        with ledger.transaction():
            ledger.write(entry())
            ledger.connection.set_authorizer(authorise)
    assert ledger.rows() == [], "the failed outer release retained its row"
    assert ledger.connection.in_transaction is False
    with ledger.transaction():
        ledger.write(entry("INVENTED-next"))
    assert [row["answer_id"] for row in ledger.rows()] == ["INVENTED-next"]
    assert releases[:3] == ["RELEASE"] * 3


@pytest.mark.parametrize("kind", ["story", "tool"])
def test_cancelled_maker_still_supplies_named_area(fresh, tmp_path, monkeypatch, kind):
    reference_path = tmp_path / "reference"
    reference_path.mkdir()
    app, store, ledger = build_fixture_app(reference_path, reference_path / "web")
    reference = SimpleNamespace(app=app, store=store, ledger=ledger)
    try:
        expected = alone(reference) if kind == "story" else area(Client(app)).json()
        expected_rows = plain(ledger.rows())
    finally:
        ledger.close()
        store.close()

    contexts = fresh.app.state.area_contexts
    keeper, real = contexts.kept, contexts.kept.area
    routing = Held(contexts.routing.call)
    entered, threads, answer_ids = threading.Event(), [], []
    execute = playbooks.execute

    def watched_area(*args):
        threads.append(threading.get_ident())
        if threading.get_ident() == routing.loop:
            entered.set()
            # A planted wait on the loop must fail directly, never block it.
            return MakeAreaResult(
                "make_area", "NO_DATA", None, fresh.store.release_id, None
            )
        return real(*args)

    def watched_execute(*args, **kwargs):
        answer_ids.append(args[5])
        return execute(*args, **kwargs)

    monkeypatch.setattr(keeper, "area", watched_area)
    monkeypatch.setattr(contexts, "routing", RoutingSource.from_call(routing))
    monkeypatch.setattr(playbooks, "execute", watched_execute)
    before = left_behind(fresh)

    async def scene():
        async with fresh.app.router.lifespan_context(fresh.app):
            first = asyncio.create_task(ASK[kind](Together(fresh.app)))
            await happens(routing.entered)
            pending = next(iter(keeper._making.values()))
            wait = pending.wait

            def waiting(timeout=None):
                entered.set()
                assert wait(LIMIT), "the area wait ran out"
                return True

            monkeypatch.setattr(pending, "wait", waiting)
            second = asyncio.create_task(ASK[kind](Together(fresh.app)))
            await happens(entered)
            first.cancel()
            await asyncio.gather(first, return_exceptions=True)
            untouched = left_behind(fresh)
            light = await Together(fresh.app).get("/api/release")
            routing.order.append("light request answered")
            routing.let_go()
            answer = await second
        return light, answer, untouched

    light, answer, untouched = on_one_loop(scene)
    assert routing.loop not in threads, "the wait for an area ran on the loop"
    assert routing.order == ["light request answered", "let go"]
    assert untouched == before
    assert light.status_code == 200
    assert answer.status_code == ANSWERED[kind]
    # A story has two different routing presets; each is made once. A tool
    # has one. The second request reuses the whole area made by the first.
    assert len(routing.threads) == (2 if kind == "story" else 1)
    assert plain(fresh.ledger.rows()) == expected_rows
    if kind == "story":
        assert events(fresh, answer) == expected[0]
        assert fresh.app.state.sessions.count == 1
        assert len(answer_ids) == 2
        assert (
            Client(fresh.app)
            .get("/api/answers/" + answer_ids[0] + "/events")
            .status_code
            == 404
        )
    else:
        expected.pop("call_id")
        actual = answer.json()
        actual.pop("call_id")
        assert actual == expected
        assert fresh.app.state.sessions.count == 0


@pytest.mark.parametrize("kind", ["story", "tool"])
def test_cancelled_worker_error_is_retrieved(served, kind):
    errors = []
    before = left_behind(served)

    def fail(*_args, **_kwargs):
        raise StoreRefusal("STORE_UNAVAILABLE")

    held = Held(fail)

    async def scene():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, error: errors.append(error))
        request = asyncio.create_task(ASK[kind](Together(served.app)))
        await happens(held.entered)
        request.cancel()
        await asyncio.gather(request, return_exceptions=True)
        del request
        held.let_go()
        await happens(held.left)
        async with asyncio.timeout(LIMIT):
            while found[0].borrowed_tokens:
                await asyncio.sleep(0)
        # Allow the done callback and collection, while the loop still owns
        # the error handler. Shutdown's gather cannot retrieve this error.
        await asyncio.sleep(0)
        gc.collect()
        await asyncio.sleep(0)

    with limits() as found, patch.object(*MAKER[kind], held):
        on_one_loop(scene)
    assert errors == [], "a cancelled worker's error was not retrieved"
    assert left_behind(served) == before
