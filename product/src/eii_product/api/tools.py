"""The four Public tool endpoints, behind one exact outcome/ledger boundary."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from eii_product.api.release import MountedRelease

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from starlette.responses import JSONResponse

from eii_product.api.area_context import AreaContextFactory
from eii_product.api.playbooks import PlaybookRoute, refusal
from eii_product.api.results import PublicResult, error_response, respond
from eii_product.api.session_store import SessionStore
from eii_product.ledger.local import LocalLedger
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.make_area import (
    MakeAreaContext,
    MakeAreaResult,
    make_area,
    validate_request,
)
from eii_product.tools.public_context_tools import CARD_MODELS, PLACE_KEY, run_card


def build_tools_router(
    store: ReleaseStore,
    ledger: LocalLedger,
    sessions: SessionStore,
    contexts: AreaContextFactory,
    *,
    mount: MountedRelease | None = None,
) -> APIRouter:
    del sessions  # The dependency reads the app's session store, without admission.
    router = APIRouter(route_class=PlaybookRoute)
    dependency = Depends(contexts.dependency)

    @router.post("/api/tools/{tool}")
    async def call(
        tool: str, request: Request, context: MakeAreaContext = dependency
    ) -> JSONResponse:
        if tool not in ("make_area", *CARD_MODELS):
            return refusal(404, "NOT_FOUND")
        if (
            request.query_params
            or request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return refusal(422, "INVALID_ARGUMENT")
        try:
            raw = await request.json()
            if not isinstance(raw, dict):
                return refusal(422, "INVALID_ARGUMENT")
            args: dict[str, Any] = raw
            if tool == "make_area":
                validate_request(
                    args, context.playbook_key, context.hour_keys, context.day_keys
                )
            else:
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

        def run() -> PublicResult | MakeAreaResult:
            result = (
                make_area(store, args, context)
                if tool == "make_area"
                else run_card(store, tool, args, context)
            )
            return result

        return respond(
            run,
            ledger=ledger,
            engine=store.engine,
            arguments=args,
            prepare=mount.prepare_card if mount is not None else None,
        )

    return router
