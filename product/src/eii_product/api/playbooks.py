"""Closed Public playbook requests and resumable template SSE answers."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Callable, Coroutine
from contextlib import aclosing
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.sse import EventSourceResponse
from starlette.types import Receive, Scope, Send

from eii_core.reasons import closed_code, reason

if TYPE_CHECKING:
    from eii_product.api.area_context import AreaContextFactory
    from eii_product.api.release import MountedRelease
    from eii_product.assistant.playbooks.models import Bundle
    from eii_product.assistant.playbooks.registry import Definition
    from eii_product.assistant.templates.writer import Draft

from eii_product.api.answers import Answer, Gate, default_gate
from eii_product.api.session_store import CapReached, SessionKey, SessionStore
from eii_product.api.workers import AnswerWorkers
from eii_product.assistant.catalogue.schema import Catalogue
from eii_product.assistant.playbooks.engine import execute
from eii_product.assistant.playbooks.inputs import Inputs
from eii_product.assistant.playbooks.inputs import Pin as Pin
from eii_product.assistant.playbooks.registry import load_playbook
from eii_product.ledger.local import LocalLedger
from eii_product.ledger.recorder import Recorder
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.make_area import ArgumentError, MakeAreaContext

# At most this many playbook answers are made at the same moment.
STORIES_AT_ONCE = 4
# At most this many tool answers are made at the same moment, beside the stories.
TOOLS_AT_ONCE = 8
# Bounds on finished replay histories, measured as their retained UTF-8 frames.
MAX_ANSWERS = 256
MAX_EVENT_BYTES = 64 * 1024 * 1024


class KeptAnswers(dict[str, Answer]):
    """Insertion order is age; producers and open readers may exceed the bounds."""

    def __setitem__(self, identity: str, answer: Answer) -> None:
        answer.retention_changed = self.trim
        super().__setitem__(identity, answer)
        self.trim()

    def trim(self) -> None:
        size = sum(answer.event_bytes for answer in self.values())
        for identity, answer in list(self.items()):
            if len(self) <= MAX_ANSWERS and size <= MAX_EVENT_BYTES:
                break
            if answer.readers == 0 and (answer.task is None or answer.finished):
                size -= answer.event_bytes
                answer.retention_changed = None
                del self[identity]


class AnswerResponse(EventSourceResponse):
    """Hold the answer through headers, body sends and deterministic teardown."""

    def __init__(self, answer: Answer, events: AsyncGenerator[bytes]) -> None:
        super().__init__(events)
        self._answer = answer
        self._events = events

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self._answer.readers += 1
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                await self._events.aclose()
            finally:
                self._answer.readers -= 1
                self._answer.notify_keeper()


async def in_worker_thread[Made](
    make: Callable[[], Made], workers: AnswerWorkers
) -> Made:
    """Make an answer beside the event loop; a request that ended gets none."""
    return await workers.run(make)


def refusal(
    status: int,
    code: str,
    *,
    message_key: str | None = None,
    answer_id: str | None = None,
    release_id: str | None = None,
) -> JSONResponse:
    diagnostic = (
        closed_code(message_key, code.lower())
        if message_key is not None
        else code.lower()
    )
    error_id = str(uuid4())
    print(
        json.dumps(
            dict(
                ts=datetime.now(UTC).isoformat(),
                level="error",
                event="playbook_refused",
                answer_id=answer_id,
                seat_key="",
                tool=None,
                engine=None,
                release_id=release_id,
                status=status,
                duration_ms=None,
                error_code=code if message_key is None else diagnostic,
                error_id=error_id,
            ),
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message_key": diagnostic,
                "error_id": error_id,
            }
        },
    )


class SessionsFull(Exception):
    """No new session fits; the answer rolls back before admission."""


def admit_session(request: Request) -> SessionKey:
    """Admit the trusted cookie, or refuse when the session store is at its cap."""
    sessions: SessionStore = request.app.state.sessions
    found = sessions.admit(request.cookies.get("eii_session"))
    if isinstance(found, CapReached):
        raise SessionsFull("RATE_LIMITED")
    return found


class PlaybookRoute(APIRoute):
    """Keep request-validation errors on this router in the BE-91 envelope."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                return refusal(422, "INVALID_ARGUMENT")

        return handle


def build_router(
    store: ReleaseStore,
    ledger: LocalLedger | None,
    catalogue: Catalogue,
    *,
    gate: Gate = default_gate,
    area_contexts: AreaContextFactory | None = None,
    mount: MountedRelease | None = None,
    writer: Callable[[Bundle, Definition, Catalogue], Draft | None] | None = None,
) -> APIRouter:
    """A store cannot serve playbooks without the BE-69 writer."""
    if ledger is None:
        raise ValueError("ledger_required")
    answers: dict[str, Answer] = KeptAnswers()
    limiter = AnswerWorkers(STORIES_AT_ONCE)
    router = APIRouter(route_class=PlaybookRoute, lifespan=limiter.lifespan)

    def admitted(request: Request) -> SessionKey:
        return admit_session(request)

    async def context_dependency(request: Request) -> MakeAreaContext | None:
        return None if area_contexts is None else area_contexts.dependency(request)

    dependency = Depends(
        context_dependency if area_contexts is None else area_contexts.dependency
    )

    @router.post("/api/playbooks/{playbook}", status_code=202, response_model=None)
    async def start(
        playbook: str,
        raw: dict[str, object],
        request: Request,
        response: Response,
        context: MakeAreaContext | None = dependency,
    ) -> dict[str, str] | Response:
        try:
            definition = load_playbook(playbook, catalogue)
        except ValueError as error:
            return refusal(404, "NOT_FOUND", message_key=reason(error))
        except OSError as error:
            from eii_product.api.results import error_response

            return error_response(error)
        try:
            inputs = Inputs.model_validate(raw)
        except ValueError:
            return refusal(422, "INVALID_ARGUMENT")
        answer_id = str(uuid4())
        entries = Recorder()
        session: SessionKey | None = None
        executing = False

        def make() -> tuple[Bundle, Callable[[str], None] | None]:
            nonlocal executing
            executing = True
            bundle = execute(
                store,
                definition,
                inputs.model_dump(exclude_none=True),
                catalogue,
                entries,
                answer_id,
                area_context=context,
            )
            executing = False
            # Chains validate before the first row; admission waits for the commit.
            return bundle, None if mount is None else mount.prepare_answer(bundle)

        try:
            try:
                bundle, admit = await in_worker_thread(make, limiter)
                with ledger.transaction():
                    executing = True
                    entries.write_to(ledger)
                    executing = False
                    session = None if admit is None else admitted(request)
            except BaseException:
                # A failed commit frees this request's own new session slot.
                if session is not None:
                    request.app.state.sessions.release(session)
                raise
        except ArgumentError as error:
            return refusal(422, "INVALID_ARGUMENT", message_key=reason(error))
        except SessionsFull:
            return refusal(429, "RATE_LIMITED")
        except Exception as error:
            from eii_product.api.results import error_response

            # Only execution and its ledger invariant belong to the playbook.
            # Card lineage, store, timeout and commit failures keep their class.
            diagnostic = reason(error)
            if executing and diagnostic in {"operation_failed", "ledger_cardinality"}:
                return refusal(
                    500,
                    "PLAYBOOK_FAILED",
                    message_key=diagnostic,
                    answer_id=answer_id,
                    release_id=store.release_id,
                )
            return error_response(
                error, answer_id=answer_id, release_id=store.release_id
            )
        if admit is not None and session is not None:
            # Kept only while the session is live: nothing follows its end.
            request.app.state.sessions.while_live(session.key, admit)
            session.keep(response)
        draft = None if writer is None else writer(bundle, definition, catalogue)
        answers[answer_id] = Answer(
            answer_id, bundle, definition, catalogue, gate=gate, candidate=draft
        )
        return {
            "answer_id": answer_id,
            "events_url": f"/api/answers/{answer_id}/events",
        }

    router.include_router(answer_router(answers))
    return router


def answer_router(answers: dict[str, Answer]) -> APIRouter:
    router = APIRouter(route_class=PlaybookRoute)

    @router.get("/api/answers/{answer_id}/events")
    async def events(
        answer_id: str, last_event_id: Annotated[str | None, Header()] = None
    ) -> Response:
        answer = answers.get(answer_id)
        if answer is None:
            return refusal(404, "NOT_FOUND", answer_id=answer_id)
        try:
            after = 0 if last_event_id is None else int(last_event_id)
            if after < 0 or after > len(answer.history):
                raise ValueError("cursor")
        except ValueError:
            return refusal(422, "INVALID_ARGUMENT")

        async def stream() -> AsyncGenerator[bytes]:
            async with aclosing(answer.events(after)) as reader:
                async for event in reader:
                    yield event.wire

        return AnswerResponse(answer, stream())

    return router
