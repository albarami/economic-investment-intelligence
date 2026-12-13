"""Closed map availability and ephemeral same-origin provider routes."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from eii_product.config import map_setting, read_maptile_api_key
from eii_product.photoreal_tiles.limit import (
    LOCK,
    VIEW_LIMIT,
    Budget,
    BudgetFailure,
    billable_limit,
)
from eii_product.photoreal_tiles.proxy import (
    closed_path,
    fetch_tile,
    safe_response,
    satellite_credit,
    valid_base,
)

NO_STORE = {"Cache-Control": "no-store"}


def build_router(
    key_reader: Callable[[], str | None],
    offline_reader: Callable[[], bool],
    opener: Callable[..., object],
    count_path: Path,
) -> APIRouter:
    router = APIRouter()
    budget = Budget(count_path)
    views: dict[str, int] = {}

    def limit() -> int:
        try:
            price = Decimal(map_setting("EII_PHOTOREAL_PRICE_PER_THOUSAND") or "6")
            maximum = billable_limit(price)
            configured = map_setting("EII_PHOTOREAL_LIMIT")
            return min(maximum, max(0, int(configured))) if configured else maximum
        except (ValueError, InvalidOperation):
            raise BudgetFailure("count_unavailable") from None

    def reason(satellite: bool) -> str | None:
        key = key_reader() if satellite else read_maptile_api_key()
        if not key:
            return "no_key"
        if offline_reader() is not False:
            return "offline"
        base = map_setting(
            "EII_IMAGERY_TILE_BASE" if satellite else "EII_PHOTOREAL_TILE_BASE"
        )
        if not valid_base(base):
            return "no_address"
        if not satellite:
            try:
                budget.available(limit())
            except BudgetFailure as error:
                return str(error)
        return None

    @router.get("/api/map-modes")
    def map_modes() -> JSONResponse:
        modes: dict[str, object] = {"open": {"available": True, "reason": None}}
        for mode, satellite in (("satellite", True), ("photoreal", False)):
            why = reason(satellite)
            modes[mode] = {"available": why is None, "reason": why}
        return JSONResponse(modes, headers=NO_STORE)

    @router.get("/api/imagery/tiles/{z}/{x}/{y}")
    def imagery(z: str, x: str, y: str) -> Response:
        if reason(True) is not None:
            return refuse()
        if not all(
            value.isascii() and value.isdecimal() and len(value) <= 2 for value in (z,)
        ):
            return refuse()
        zoom = int(z)
        if zoom > 30 or not all(
            value.isascii() and value.isdecimal() and len(value) <= 10
            for value in (x, y)
        ):
            return refuse()
        if int(x) >= 2**zoom or int(y) >= 2**zoom:
            return refuse()
        key = key_reader()
        if not key:
            return refuse()
        credit = satellite_credit(opener, map_setting("EII_IMAGERY_TILE_BASE"), key)
        if not credit:
            return refuse()
        result = fetch_tile(
            opener,
            map_setting("EII_IMAGERY_TILE_BASE"),
            f"tile/{z}/{y}/{x}",
            key,
            satellite=True,
        )
        status, raw, headers = result
        if not safe_response(raw, headers, key):
            return refuse()
        headers["x-attribution"] = credit
        return deliver((status, raw, headers), key, require_credit=True)

    @router.post("/api/photoreal/views")
    def new_view() -> Response:
        why = reason(False)
        if why is not None:
            return refuse(why)
        with LOCK:
            identifier = uuid.uuid4().hex
            views[identifier] = 0
        return JSONResponse({"view_id": identifier}, headers=NO_STORE)

    @router.get("/api/photoreal/{path:path}")
    def photoreal(path: str, request: Request) -> Response:
        if (
            not closed_path(path)
            or set(request.query_params) != {"view"}
            or len(request.query_params.multi_items()) != 1
        ):
            return refuse()
        view = request.query_params["view"]
        with LOCK:
            if view not in views:
                return refuse()
            why = reason(False)
            if why is not None:
                return refuse(why)
            if views[view] >= VIEW_LIMIT:
                return refuse("cap_reached")
            key = read_maptile_api_key()
            if not key:
                return refuse()
            try:
                result = budget.request(
                    limit(),
                    lambda: fetch_tile(
                        opener,
                        map_setting("EII_PHOTOREAL_TILE_BASE"),
                        path,
                        key,
                        satellite=False,
                    ),
                    lambda response: 200 <= response[0] < 300,
                )
            except BudgetFailure as error:
                return refuse(str(error))
            if 200 <= result[0] < 300:
                views[view] += 1
            return deliver(result, key, require_credit=False)

    return router


def refuse(reason: str = "no_key") -> JSONResponse:
    capped = reason == "cap_reached"
    return JSONResponse(
        {"error": {"code": "PROVIDER_CAP_REACHED" if capped else "NOT_FOUND"}},
        status_code=429 if capped else 404,
        headers=NO_STORE,
    )


def deliver(
    result: tuple[int, bytes, dict[str, str]], key: str, *, require_credit: bool
) -> Response:
    status, raw, headers = result
    if not 200 <= status < 300 or not safe_response(raw, headers, key):
        return refuse()
    outgoing = dict(NO_STORE)
    credit = headers.get("x-attribution", "")
    if (require_credit and not credit) or (
        credit and (not credit.isascii() or any(ord(c) < 32 for c in credit))
    ):
        return refuse()
    if credit:
        outgoing["X-Attribution"] = credit
    content_type = headers.get("content-type", "application/octet-stream")
    if content_type not in {
        "image/png",
        "image/jpeg",
        "application/json",
        "application/octet-stream",
        "model/gltf-binary",
    }:
        return refuse()
    return Response(raw, status_code=status, headers=outgoing, media_type=content_type)
