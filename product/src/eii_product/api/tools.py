"""Public tool dispatch, behind one exact outcome/ledger boundary."""

import json
import re
from collections.abc import Mapping
from functools import partial
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from starlette.responses import JSONResponse

from eii_product.api.area_context import AreaContextFactory, ReadOnce
from eii_product.api.playbooks import (
    TOOLS_AT_ONCE,
    PlaybookRoute,
    SessionsFull,
    in_worker_thread,
    refusal,
)
from eii_product.api.point_bind import PointReads
from eii_product.api.public_layers import unproven_place_points
from eii_product.api.release import MountedRelease, source_records
from eii_product.api.results import PublicResult, error_response, make_answer
from eii_product.api.session_store import SessionStore
from eii_product.api.shapes import _pairs
from eii_product.api.workers import AnswerWorkers
from eii_product.ledger.local import LocalLedger
from eii_product.store.protocol import ReleaseStore
from eii_product.store.registry import PACKAGED
from eii_product.tools.make_area import (
    MakeAreaContext,
    MakeAreaResult,
    make_area,
    validate_request,
)
from eii_product.tools.point_context import POINT_KEY, point_context
from eii_product.tools.point_here import HereContext
from eii_product.tools.public_context_tools import CARD_MODELS, PLACE_KEY, run_card
from eii_product.tools.resolve import (
    ResolveContext,
    parse_request,
    require_payload,
    resolve,
)

_ROUTED_SHAPES = frozenset({"walk", "drive"})
_ROADS_SOURCE = "roads_osm"
_POINT_BODY_LIMIT = 1024
_POINT_ID = re.compile(r"[!-~]{1,256}")


def _resolved(
    store: ReleaseStore,
    args: dict[str, Any],
    context: ResolveContext,
    mount: MountedRelease | None,
) -> PublicResult:
    """Project only validated candidates; never turn resolver metadata into facts."""
    result = resolve(store, args, context)
    if result.tool != "resolve" or result.release_id != store.release_id:
        raise ValueError("resolve_result_invalid")
    payload = result.payload
    if result.status == "OK":
        if payload is None:
            raise ValueError("resolve_result_invalid")
        require_payload(payload)
        if not payload["candidates"]:
            raise ValueError("resolve_result_invalid")
        payload = _resolve_payload(payload, mount)
    elif result.status not in {"NO_DATA", "OUT_OF_SCOPE"} or payload is not None:
        raise ValueError("resolve_result_invalid")
    return PublicResult(result.tool, result.status, result.release_id, payload)


def _resolve_payload(
    payload: Mapping[str, object], mount: MountedRelease | None
) -> dict[str, object]:
    """Attach the registry records of the returned candidates."""
    candidates = payload["candidates"]
    if type(candidates) is not list:
        raise ValueError("resolve_result_invalid")
    source_ids: list[str] = []
    within_ids: list[str] = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            raise ValueError("resolve_result_invalid")
        source_id = candidate.get("source_id")
        if type(source_id) is not str or source_id == "":
            raise ValueError("chain_refused")
        source_ids.append(source_id)
        within = candidate.get("within")
        if within is not None:
            within_ids.append(within["source_id"])
    return {**payload, "sources": source_records(mount, source_ids + within_ids)}


def _made(
    store: ReleaseStore,
    args: dict[str, Any],
    context: MakeAreaContext,
    mount: MountedRelease | None,
) -> MakeAreaResult:
    """Add the routed-area credit beside the unchanged area record."""
    result = make_area(store, args, context)
    if result.status != "OK" or result.payload is None:
        return result
    record = result.payload.get("record")
    shape = record.get("shape") if isinstance(record, Mapping) else None
    source_ids = [_ROADS_SOURCE] if shape in _ROUTED_SHAPES else []
    payload = dict(result.payload)
    payload["sources"] = source_records(mount, source_ids)
    return MakeAreaResult(
        result.tool, result.status, result.reason, result.release_id, payload
    )


async def _point_arguments(request: Request) -> dict[str, Any]:
    """One bounded ASCII object with one identifier, refused while still raw."""
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > _POINT_BODY_LIMIT:
            raise ValueError("INVALID_ARGUMENT")
        body.extend(part)
    raw = json.loads(body.decode("ascii"), object_pairs_hook=_pairs)
    if (
        type(raw) is not dict
        or set(raw) != {"area_id"}
        or type(raw["area_id"]) is not str
        or _POINT_ID.fullmatch(raw["area_id"]) is None
    ):
        raise ValueError("INVALID_ARGUMENT")
    return raw


def build_tools_router(
    store: ReleaseStore,
    ledger: LocalLedger,
    sessions: SessionStore,
    contexts: AreaContextFactory,
    *,
    mount: MountedRelease | None = None,
) -> APIRouter:
    del sessions  # The dependency reads the app's session store, without admission.
    limiter = AnswerWorkers(TOOLS_AT_ONCE)
    router = APIRouter(route_class=PlaybookRoute, lifespan=limiter.lifespan)
    dependency = Depends(contexts.dependency)
    resolve_context = ResolveContext(PACKAGED)
    # Read once for the life of the process, beside the snapshot of the map.
    unproven = ReadOnce(lambda: unproven_place_points(store))

    @router.post("/api/tools/{tool}")
    async def call(
        tool: str, request: Request, context: MakeAreaContext = dependency
    ) -> JSONResponse:
        response = await dispatch(tool, request, context)
        if tool == POINT_KEY:
            response.headers["Cache-Control"] = "no-store"
        return response

    async def dispatch(
        tool: str, request: Request, context: MakeAreaContext
    ) -> JSONResponse:
        if tool not in ("resolve", "make_area", POINT_KEY, *CARD_MODELS):
            return refusal(404, "NOT_FOUND")
        if (
            request.query_params
            or request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return refusal(422, "INVALID_ARGUMENT")
        try:
            raw = await (
                _point_arguments(request) if tool == POINT_KEY else request.json()
            )
            if not isinstance(raw, dict):
                return refusal(422, "INVALID_ARGUMENT")
            args: dict[str, Any] = raw
            if tool == "resolve":
                parse_request(args)
            elif tool == "make_area":
                validate_request(
                    args, context.playbook_key, context.hour_keys, context.day_keys
                )
            elif tool != POINT_KEY:
                args = (
                    CARD_MODELS[tool].model_validate(raw).model_dump(exclude_none=True)
                )
                if tool == "venue_busyness" and any(
                    PLACE_KEY.fullmatch(k) is None for k in args["place_keys"]
                ):
                    return refusal(422, "INVALID_ARGUMENT")
        except (ValidationError, ValueError):
            return refusal(422, "INVALID_ARGUMENT")
        except Exception as error:
            return error_response(error)

        reads = PointReads(store)

        def run() -> PublicResult | MakeAreaResult:
            result = (
                _resolved(store, args, resolve_context, mount)
                if tool == "resolve"
                else _made(store, args, context, mount)
                if tool == "make_area"
                else point_context(
                    reads,
                    args["area_id"],
                    context,
                    # Read at the press: the index and the outlines of now.
                    here=HereContext(
                        None if mount is None else mount.plot_index,
                        None if mount is None else mount.heights,
                        unproven,
                    ),
                )
                if tool == POINT_KEY
                else run_card(store, tool, args, context)
            )
            return result

        prepare = None
        if mount is not None:
            prepare = (
                partial(mount.prepare_point, reads=reads.reads, area_id=args["area_id"])
                if tool == POINT_KEY
                else mount.prepare_card
            )
        make = partial(
            make_answer,
            run,
            engine=store.engine,
            arguments={k: v for k, v in args.items() if k != "text"}
            if tool == "resolve"
            else args,
            prepare=prepare,
            request=request,
            # A session is opened to keep the chains; an unmounted release keeps none.
            admit_point=tool == POINT_KEY and mount is not None,
        )
        try:
            finish = await in_worker_thread(make, limiter)
            return finish(ledger)
        except SessionsFull:
            return refusal(429, "RATE_LIMITED")
        except Exception as error:
            return error_response(error)

    return router
