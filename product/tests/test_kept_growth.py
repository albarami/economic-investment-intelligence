"""Invented visits bound replay retention without losing a visible Fact's source."""

import asyncio
import gc
import json
import subprocess
import sys
import weakref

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


