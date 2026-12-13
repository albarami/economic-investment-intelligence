"""Closed Public playbook requests and resumable template SSE answers."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable, Coroutine
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Header, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from eii_product.api.area_context import AreaContextFactory

from eii_product.api.answers import Answer, Gate, default_gate
from eii_product.assistant.catalogue.schema import Catalogue
from eii_product.assistant.playbooks.engine import execute
from eii_product.assistant.playbooks.registry import load_playbook
from eii_product.ledger.local import LocalLedger
from eii_product.store.protocol import ReleaseStore


def refusal(
    status: int,
    code: str,
    *,
    answer_id: str | None = None,
    release_id: str | None = None,
) -> JSONResponse:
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
                error_code=code,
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
                "message_key": code.lower(),
                "error_id": error_id,
            }
        },
    )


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


class Pin(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    lat: Annotated[float, Field(ge=-90, le=90)]
    lon: Annotated[float, Field(ge=-180, le=180)]


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    activity: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$", max_length=200)]
    lang: Literal["en", "ar"] = "en"
    pin: Pin | None = None
    shape_id: str | None = None

    @model_validator(mode="after")
    def supported_area(self) -> Inputs:
        if self.pin is None or self.shape_id is not None:
            raise ValueError("INVALID_ARGUMENT")
        if self.activity.isdigit() and len(self.activity) in {8, 11}:
            raise ValueError("INVALID_ARGUMENT")
        return self


def build_router(
    store: ReleaseStore,
    ledger: LocalLedger | None,
    catalogue: Catalogue,
    *,
    gate: Gate = default_gate,
    area_contexts: AreaContextFactory | None = None,
) -> APIRouter:
    """A store cannot serve playbooks without the BE-69 writer."""
    if ledger is None:
        raise ValueError("ledger_required")
    answers: dict[str, Answer] = {}
    router = APIRouter(route_class=PlaybookRoute)

    @router.post("/api/playbooks/{playbook}", status_code=202, response_model=None)
    async def start(playbook: str, raw: dict[str, object]) -> dict[str, str] | Response:
        try:
            definition = load_playbook(playbook, catalogue)
        except ValueError:
            return refusal(404, "NOT_FOUND")
        try:
            inputs = Inputs.model_validate(raw)
        except ValueError:
            return refusal(422, "INVALID_ARGUMENT")
        answer_id = str(uuid4())
        try:
            with ledger.transaction():
                bundle = execute(
                    store,
                    definition,
                    inputs.model_dump(exclude_none=True),
                    catalogue,
                    ledger,
                    answer_id,
                    area_context=None
                    if area_contexts is None
                    else area_contexts.for_playbook(definition.name),
                )
        except Exception:
            return refusal(
                500, "PLAYBOOK_FAILED", answer_id=answer_id, release_id=store.release_id
            )
        answers[answer_id] = Answer(answer_id, bundle, definition, catalogue, gate=gate)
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

        async def stream() -> AsyncIterator[str]:
            async for event in answer.events(after):
                frame = ServerSentEvent(
                    data=event.data, event=event.kind, id=str(event.id)
                )
                data = json.dumps(
                    jsonable_encoder(frame.data),
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                yield f"id: {frame.id}\r\nevent: {frame.event}\r\ndata: {data}\r\n\r\n"

        return EventSourceResponse(stream())

    return router
