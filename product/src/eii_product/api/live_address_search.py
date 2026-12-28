"""POST /api/address-search. The key and the transport are arguments.

The live transport is built only after the key is present and offline is unset.
A result is returned in the response and is not written anywhere.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from eii_product.api.playbooks import in_worker_thread
from eii_product.api.workers import AnswerWorkers
from eii_product.imagery_provider.address import (
    MAX_LOCATIONS,
    AddressHit,
)

LOGGER = logging.getLogger("eii.address_search")
_TEXT_LIMIT = 200
_LANGS = frozenset({"en", "ar"})
_LOG_FIELDS = (
    "answer_id",
    "duration_ms",
    "engine",
    "error_code",
    "error_id",
    "event",
    "level",
    "release_id",
    "seat_key",
    "status",
    "tool",
    "ts",
)
Transport = Callable[[str, str, str], tuple[AddressHit, ...]]
Opener = Callable[..., object]
TransportFactory = Callable[[Opener], Transport]
# Four places of their own: four stories, eight tools, four release and two
# shapes already hold eighteen of the forty default threads.
ADDRESS_AT_ONCE = 4


def offline_unset() -> bool:
    """The presenter's offline control is unset until a reader is injected."""
    return False


def build_router(
    key_reader: Callable[[], str | None],
    offline_reader: Callable[[], bool],
    transport_factory: TransportFactory,
    opener: Opener,
) -> APIRouter:
    """Routes for the address search. Nothing is stored."""
    limiter = AnswerWorkers(ADDRESS_AT_ONCE)
    router = APIRouter(lifespan=limiter.lifespan)

    @router.post("/api/address-search")
    async def address_search(request: Request) -> JSONResponse:
        started = time.monotonic()
        parsed = _parse_body(await request.body())
        if parsed is None:
            return _invalid(started)
        text, lang = parsed
        key = key_reader()
        offline = offline_reader()
        if type(key) is not str or key == "" or offline is not False:
            return _not_found(started)

        def answer() -> JSONResponse:
            transport = transport_factory(opener)
            try:
                hits = transport(text, lang, key)
            except Exception:
                return _not_found(started)
            kept = hits[:MAX_LOCATIONS]
            if not kept:
                return _not_found(started)
            return _ok(started, kept)

        return await in_worker_thread(answer, limiter)

    return router


def _parse_body(raw: bytes) -> tuple[str, str] | None:
    try:
        body = json.loads(raw)
    except ValueError:
        return None
    if type(body) is not dict or set(body) != {"text", "lang"}:
        return None
    text = body["text"]
    lang = body["lang"]
    if type(text) is not str or not 1 <= len(text) <= _TEXT_LIMIT:
        return None
    if type(lang) is not str or lang not in _LANGS:
        return None
    return text, lang


def _invalid(started: float) -> JSONResponse:
    error_id = _log("INVALID_ARGUMENT", "INVALID_ARGUMENT", started)
    return JSONResponse(
        status_code=422,
        content=_error("INVALID_ARGUMENT", "invalid_argument", error_id),
    )


def _not_found(started: float) -> JSONResponse:
    error_id = _log("NOT_FOUND", "NOT_FOUND", started)
    return JSONResponse(
        status_code=404,
        content=_error("NOT_FOUND", "address_search_not_found", error_id),
    )


def _ok(started: float, hits: tuple[AddressHit, ...]) -> JSONResponse:
    _log("OK", None, started)
    results = [
        {
            "label": hit.label,
            "point": {"longitude": hit.longitude, "latitude": hit.latitude},
        }
        for hit in hits
    ]
    return JSONResponse(status_code=200, content={"results": results})


def _error(code: str, message_key: str, error_id: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message_key": message_key, "error_id": error_id}}


def _log(status: str, error_code: str | None, started: float) -> str:
    error_id = uuid.uuid4().hex
    duration_ms = int((time.monotonic() - started) * 1000)
    record = {
        "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "level": "info",
        "event": "address_search",
        "answer_id": None,
        "seat_key": None,
        "tool": None,
        "engine": None,
        "release_id": None,
        "status": status,
        "duration_ms": duration_ms,
        "error_code": error_code,
        "error_id": error_id,
    }
    if tuple(sorted(record)) != _LOG_FIELDS:
        raise RuntimeError("log fields drifted")
    LOGGER.info("%s", json.dumps(record, sort_keys=True))
    return error_id
