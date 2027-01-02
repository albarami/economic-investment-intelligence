"""Invented visits bound replay retention without losing a visible Fact's source."""

import ast
import asyncio
import gc
import json
import subprocess
import sys
import weakref
from functools import partial
from itertools import pairwise
from pathlib import Path

import pytest
from fastapi import FastAPI
from product.tests.test_playbook_http import http_request
from product.tests.test_public_playbook import catalogue

from eii_product.api import playbooks
from eii_product.api.answers import Answer
from eii_product.assistant.playbooks.models import Bundle
from eii_product.assistant.playbooks.registry import load_playbook


def make_answer(identity="INVENTED-answer", **kwargs):
    cat = catalogue()
    return Answer(
        identity,
        Bundle("ab" * 32, {}),
        load_playbook("site_check", cat),
        cat,
        **kwargs,
    )


def keeper(monkeypatch, count=2, size=1024 * 1024):
    monkeypatch.setattr(playbooks, "MAX_ANSWERS", count, raising=False)
    monkeypatch.setattr(playbooks, "MAX_EVENT_BYTES", size, raising=False)
    return getattr(playbooks, "KeptAnswers", dict)()


async def finish(answer):
    return [event async for event in answer.events()]


def wire(events):
    return b"".join(
        (
            f"id: {e.id}\r\nevent: {e.kind}\r\ndata: "
            + json.dumps(e.data, ensure_ascii=False, separators=(",", ":"))
            + "\r\n\r\n"
        ).encode()
        for e in events
    )


@pytest.mark.parametrize("limit", ["count", "bytes"])
def test_t1_oldest_finished_answers_leave_and_newer_replay(monkeypatch, limit):
    async def run():
        sample = wire(await finish(make_answer("INVENTED-0")))
        kept = keeper(
            monkeypatch,
            count=2 if limit == "count" else 100,
            size=2 * len(sample) if limit == "bytes" else 1024 * 1024,
        )
        expected = {}
        for number in range(6):
            identity = f"INVENTED-{number}"
            answer = make_answer(identity)
            kept[identity] = answer
            expected[identity] = wire(await finish(answer))
        assert list(kept) == ["INVENTED-4", "INVENTED-5"]
        app = FastAPI()
        app.include_router(playbooks.answer_router(kept))
        for number in range(6):
            identity = f"INVENTED-{number}"
            result = await http_request(app, "GET", f"/api/answers/{identity}/events")
            body = b"".join(message.get("body", b"") for message in result)
            if number < 4:
                assert result[0]["status"] == 404
                assert json.loads(body)["error"]["code"] == "NOT_FOUND"
            else:
                assert result[0]["status"] == 200
                assert body == expected[identity]

    asyncio.run(run())


def test_t1_unopened_answers_are_eligible(monkeypatch):
    kept = keeper(monkeypatch)
    for number in range(6):
        answer = make_answer(f"INVENTED-{number}")
        kept[answer.answer_id] = answer
    assert list(kept) == ["INVENTED-4", "INVENTED-5"]
    assert all(answer.task is None for answer in kept.values())


def test_t1_exact_utf8_byte_boundary(monkeypatch):
    async def run():
        answer = make_answer()
        await answer.emit("status", {"INVENTED": "معلم مخترع"})
        await finish(answer)
        expected = wire(answer.history)
        assert len(expected) > len(expected.decode())
        kept = keeper(monkeypatch, count=100, size=len(expected))
        kept[answer.answer_id] = answer
        assert answer.answer_id in kept
        smaller = keeper(monkeypatch, count=100, size=len(expected) - 1)
        smaller[answer.answer_id] = answer
        assert answer.answer_id not in smaller
        assert answer.event_bytes == len(expected)

    asyncio.run(run())


def test_t3_finished_answer_releases_bundle_and_replays_every_cursor():
    async def run():
        answer = make_answer()
        bundle = weakref.ref(answer.bundle)
        original_events = await finish(answer)
        original = [(e.id, e.kind, e.data) for e in original_events]
        app = FastAPI()
        app.include_router(playbooks.answer_router({answer.answer_id: answer}))
        for cursor in range(len(original) + 1):
            replay = [(e.id, e.kind, e.data) async for e in answer.events(cursor)]
            assert replay == original[cursor:]
            result = await http_request(
                app,
                "GET",
                f"/api/answers/{answer.answer_id}/events",
                headers=[(b"last-event-id", str(cursor).encode())],
            )
            assert result[0]["status"] == 200
            assert b"".join(m.get("body", b"") for m in result) == wire(
                original_events[cursor:]
            )
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            await anext(answer.events(len(original) + 1))
        gc.collect()
        assert bundle() is None

    asyncio.run(run())


def test_t2_making_and_open_reader_survive_then_release(monkeypatch):
    async def run():
        kept = keeper(monkeypatch, count=1)
        entered, release = asyncio.Event(), asyncio.Event()

        async def gate(*args):
            from eii_product.assistant.accounting import account

            entered.set()
            await release.wait()
            return account(*args)

        making = make_answer("INVENTED-making", gate=gate)
        making.bundle.cards = [
            {"kind": "unit_economics", "status": "NO_DATA", "fact_ids": []}
        ]
        kept[making.answer_id] = making
        departed = making.events()
        await anext(departed)
        await entered.wait()
        await departed.aclose()
        reading = make_answer("INVENTED-reading")
        reader = reading.events()
        first = await anext(reader)
        kept[reading.answer_id] = reading
        for number in range(6):
            answer = make_answer(f"INVENTED-pressure-{number}")
            kept[answer.answer_id] = answer
            await finish(answer)
        assert making.answer_id in kept
        assert reading.answer_id in kept
        events = [first, *[event async for event in reader]]
        assert [event.id for event in events] == list(range(1, len(events) + 1))
        assert wire(events) == wire(reading.history)
        release.set()
        await making.task
        # Finishing the producer and closing the reader make both evictable.
        answer = make_answer("INVENTED-last")
        kept[answer.answer_id] = answer
        await finish(answer)
        assert list(kept) == [answer.answer_id]

    asyncio.run(run())


def test_t2_departed_reader_does_not_hold_finished_answer(monkeypatch):
    async def run():
        kept = keeper(monkeypatch, count=1)
        answer = make_answer()
        kept[answer.answer_id] = answer
        reader = answer.events()
        await anext(reader)
        await reader.aclose()
        newer = make_answer("INVENTED-newer")
        kept[newer.answer_id] = newer
        await finish(newer)
        assert list(kept) == [newer.answer_id]

    asyncio.run(run())


@pytest.mark.parametrize("leaves", [False, True])
@pytest.mark.parametrize("pause", ["headers", "body"])
def test_t2_http_reader_is_held_from_headers_until_response_ends(
    monkeypatch, leaves, pause
):
    async def run():
        kept = keeper(monkeypatch, count=1)
        answer = make_answer("INVENTED-headers")
        kept[answer.answer_id] = answer
        app = FastAPI()
        app.include_router(playbooks.answer_router(kept))
        headers, proceed, disconnect = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def opening(scope, receive, send):
            async def slow_headers(message):
                await send(message)
                if (
                    pause == "headers" and message["type"] == "http.response.start"
                ) or (pause == "body" and message.get("body")):
                    headers.set()
                    await proceed.wait()

            await app(scope, receive, slow_headers)

        request = asyncio.create_task(
            http_request(
                opening,
                "GET",
                f"/api/answers/{answer.answer_id}/events",
                disconnect=disconnect,
            )
        )
        await headers.wait()
        try:
            for number in range(6):
                newer = make_answer(f"INVENTED-pressure-{number}")
                kept[newer.answer_id] = newer
                await finish(newer)
            assert answer.answer_id in kept
            if leaves:
                disconnect.set()
            else:
                proceed.set()
            messages = await request
        finally:
            proceed.set()
            await request
        if not leaves:
            assert b"".join(m.get("body", b"") for m in messages) == wire(
                answer.history
            )
        newest = make_answer("INVENTED-last")
        kept[newest.answer_id] = newest
        await finish(newest)
        assert list(kept) == [newest.answer_id]

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["accounting", "producer"])
def test_t4_failed_answers_keep_their_refusal_and_can_leave(monkeypatch, failure):
    async def run():
        from eii_product.assistant.accounting import account

        async def gate(*args):
            if failure == "producer":
                raise ValueError("INVENTED-failure")
            return {key: False for key in account(*args)}

        kept = keeper(monkeypatch, count=1)
        answer = make_answer(gate=gate)
        kept[answer.answer_id] = answer
        events = await finish(answer)
        assert [event.kind for event in events] == ["error"]
        assert events[0].data["code"] == "ANSWER_FAILED"
        newer = make_answer("INVENTED-newer")
        kept[newer.answer_id] = newer
        await finish(newer)
        assert list(kept) == [newer.answer_id]

    asyncio.run(run())


def test_t5_same_question_growth_after_full_collection_in_own_process():
    program = """
import asyncio
import gc
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from pytest import MonkeyPatch
from product.tests.test_kept_growth import keeper, make_answer, finish

async def run():
    kept = keeper(MonkeyPatch(), count=3)
    async def visit(number):
        answer = make_answer(f"INVENTED-{number}")
        kept[answer.answer_id] = answer
        await finish(answer)
    for number in range(6):
        await visit(number)
    gc.collect()
    before = len(gc.get_objects())
    for number in range(6, 46):
        await visit(number)
    gc.collect()
    after = len(gc.get_objects())
    print(json.dumps({"before_objects": before, "after_objects": after, "answers": len(kept)}))
    assert after <= before + 16, (before, after)
    assert len(kept) == 3
asyncio.run(run())
"""
    result = subprocess.run(
        [sys.executable, "-P", "-c", program], capture_output=True, text=True
    )
    print(result.stdout)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.fixture
def growth_release(tmp_path, monkeypatch):
    from product.tests import point_context_http_support as points

    monkeypatch.setattr(
        points, "build_fixture", partial(points.build_fixture, s3_opening=True)
    )
    with points.released(tmp_path / "INVENTED-growth") as held:
        yield held


def test_t6_repeated_questions_and_presses_keep_one_seats_sources(growth_release):
    from product.tests.point_context_http_support import RING, area, ask
    from product.tests.public_http_support import Client
    from product.tests.test_playbook_lineage_http import AREA, START, answer_facts_of

    def run(held):
        app = held[0]
        visitor, stranger = Client(app), Client(app)
        stranger.cookies["eii_session"] = app.state.sessions.admit(None).key
        point = area(visitor, RING)
        mount = app.state.release_mount
        counts = {}
        identities = set()
        for number in range(1, 41):
            started = visitor.post(
                "/api/playbooks/site_check",
                json={**START, **AREA},
            )
            assert started.status_code == 202
            facts = answer_facts_of(visitor, started)
            pressed = ask(visitor, point)
            assert pressed.status_code == 200
            facts += pressed.json()["facts"]
            identities.update(fact["fact_id"] for fact in facts)
            if number in {1, 10, 40}:
                seat = visitor.cookies["eii_session"]
                counts[number] = (
                    len(mount.answered.get(seat, {})),
                    len(mount.kept.get(seat, {})),
                    len(mount.emitted),
                )
        print("INVENTED repeated visits", counts)
        assert counts[1] == counts[10] == counts[40]
        assert counts[1][0] > 0 and counts[1][1] > 0
        for identity in identities:
            path = f"/api/facts/{identity}/lineage"
            assert visitor.get(path).status_code == 200
            response = stranger.get(path)
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "NOT_FOUND"

    run(growth_release)


def test_t6_distinct_questions_and_places_add_session_facts(growth_release):
    from product.tests.point_context_http_support import RING, area, ask
    from product.tests.public_http_support import Client
    from product.tests.test_playbook_lineage_http import AREA, START, answer_facts_of

    def run(held):
        app = held[0]
        visitor = Client(app)
        mount = app.state.release_mount
        rows = []
        for number in range(3):
            point = (RING[0] + number / 1000, RING[1])
            started = visitor.post(
                "/api/playbooks/site_check",
                json={**START, **AREA, "cutoff": (5, 10, 15)[number]},
            )
            assert started.status_code == 202
            assert answer_facts_of(visitor, started)
            pressed = ask(visitor, area(visitor, point))
            assert pressed.status_code == 200 and pressed.json()["facts"]
            seat = visitor.cookies["eii_session"]
            rows.append(
                (len(mount.answered[seat]), len(mount.kept[seat]), len(mount.emitted))
            )
        print("INVENTED distinct visits", rows)
        assert all(
            right[0] > left[0] and right[1] > left[1] for left, right in pairwise(rows)
        )

    run(growth_release)


def test_t6_visible_sources_survive_http_answer_eviction(growth_release, monkeypatch):
    from product.tests.public_http_support import Client
    from product.tests.test_playbook_lineage_http import AREA, START

    monkeypatch.setattr(playbooks, "MAX_ANSWERS", 2, raising=False)
    visitor = Client(growth_release[0])
    stranger = Client(visitor.app)
    histories = {}
    identities = set()
    for _ in range(6):
        started = visitor.post("/api/playbooks/site_check", json={**START, **AREA})
        assert started.status_code == 202
        address = started.json()["events_url"]
        response = visitor.get(address)
        assert response.status_code == 200 and "event: done" in response.text
        histories[address] = response.text
        for part in response.text.split("\r\n\r\n"):
            if "event: evidence" in part:
                data = json.loads(part.split("data: ", 1)[1])
                identities.update(fact["fact_id"] for fact in data["facts"])
    assert identities
    for number, (address, text) in enumerate(histories.items()):
        response = visitor.get(address)
        if number < 4:
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "NOT_FOUND"
        else:
            assert response.status_code == 200 and response.text == text
    for identity in identities:
        path = f"/api/facts/{identity}/lineage"
        assert visitor.get(path).status_code == 200
        response = stranger.get(path)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"


GC_LOAD = """
import gc
import json
import sys
import time
import tracemalloc

exec(sys.argv[1])
assert gc.isenabled()
made = gone = 0
class Waste:
    __slots__ = ("cycle", "payload")
    def __init__(self):
        global made
        made += 1
        self.cycle = self
        self.payload = bytearray(64)
    def __del__(self):
        global gone
        gone += 1

full = []
started = 0
def observed(phase, info):
    global started
    if info["generation"] == 2:
        if phase == "start":
            started = time.perf_counter()
        else:
            full.append((time.perf_counter() - started, tracemalloc.get_traced_memory()[0]))

gc.callbacks.append(observed)
tracemalloc.start()
kept = [None] * 16
for number in range(4400):
    rows = [[] for _ in range(1000)]
    for row in rows:
        row.append(row)
    kept[number % len(kept)] = (rows, [Waste() for _ in range(32)])
gc.callbacks.remove(observed)
current, peak = tracemalloc.get_traced_memory()
print(json.dumps({"thresholds": gc.get_threshold(), "full": len(full),
    "full_seconds": sum(row[0] for row in full), "full_samples": full,
    "created": made, "reclaimed": gone, "current_bytes": current, "peak_bytes": peak}))
assert gc.isenabled() and not gc.garbage
assert gone > made // 2, (made, gone)
assert len(full) >= 3, full
assert full[-1][1] <= full[-3][1] + 512 * 1024, full
"""


def test_t7_entry_sets_full_collection_threshold_once_and_waste_is_reclaimed():
    root = Path(__file__).resolve().parents[2]
    tree = ast.parse((root / "scripts/operations/serve.py").read_text())
    main = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    calls = [node for node in ast.walk(main) if isinstance(node, ast.Call)]
    settings = [
        node
        for node in calls
        if isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "gc"
        and node.func.attr == "set_threshold"
    ]
    assert len(settings) == 1
    setting = settings[0]
    assert ast.unparse(setting) == "gc.set_threshold(*gc.get_threshold()[:2], 50)"
    settle = next(
        node
        for node in calls
        if isinstance(node.func, ast.Name) and node.func.id == "settle"
    )
    run = next(
        node
        for node in calls
        if isinstance(node.func, ast.Attribute) and node.func.attr == "run"
    )
    assert settle.lineno < setting.lineno < run.lineno
    results = []
    for code in ("pass", ast.unparse(setting)):
        child = subprocess.run(
            [sys.executable, "-P", "-c", GC_LOAD, code], capture_output=True, text=True
        )
        print(child.stdout)
        assert child.returncode == 0, child.stdout + child.stderr
        results.append(json.loads(child.stdout))
    assert results[0]["full"] > results[1]["full"]
