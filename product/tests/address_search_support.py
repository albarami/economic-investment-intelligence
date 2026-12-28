"""Invented address-search apps and the answers of the unchanged route."""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from pathlib import Path

from product.tests.public_http_support import Client
from product.tests.public_opening_server import build_fixture_app

from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.startup import developer_policy
from eii_product.imagery_provider.address import AddressHit

KEY = "SYN-imagery-key"
LABEL = "SYN-lane"
QUERY = "INVENTED-query"
HIT = AddressHit(LABEL, -11.3125, -22.6875)
GOOD_BODY = b'{"results":[{"label":"SYN-lane","point":{"longitude":-11.3125,"latitude":-22.6875}}]}'
NOT_FOUND_BODY_PREFIX = b'{"error":{"code":"NOT_FOUND","message_key":"address_search_not_found","error_id":"'
INVALID_BODY_PREFIX = (
    b'{"error":{"code":"INVALID_ARGUMENT","message_key":"invalid_argument","error_id":"'
)
JSON_HEADERS = {"content-length": "85", "content-type": "application/json"}
NOT_FOUND_HEADERS = {"content-length": "117", "content-type": "application/json"}
INVALID_HEADERS = {"content-length": "116", "content-type": "application/json"}
SEARCH_PLACES = 4


class Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage())


def hit(_text: str, _lang: str, _key: str) -> tuple[AddressHit, ...]:
    return (HIT,)


def empty(_text: str, _lang: str, _key: str) -> tuple[AddressHit, ...]:
    return ()


def boom(_text: str, _lang: str, _key: str) -> tuple[AddressHit, ...]:
    raise RuntimeError(KEY + " " + QUERY)


def denied(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("provider_attempt")


def route(
    mode: str, _minutes: int, lat: Decimal, lon: Decimal
) -> tuple[tuple[object, object], ...]:
    delta = Decimal(".02") if mode == "drive" else Decimal(".01")
    return (
        (lat - delta, lon - delta),
        (lat - delta, lon + delta),
        (lat + delta, lon + delta),
        (lat + delta, lon - delta),
        (lat - delta, lon - delta),
    )


def search_app(tmp: Path, transport, *, key: str | None = KEY, offline: bool = False):
    return create_app(
        tmp,
        key_reader=lambda: key,
        offline_reader=lambda: offline,
        transport_factory=lambda _opener: transport,
        opener=denied,
        fc_setting_reader=lambda: None,
    )


def serving_search(work: Path, transport):
    """A mounted fixture whose live search uses the invented transport."""
    first, store, ledger = build_fixture_app(work, work / "web")
    mount = first.state.release_mount
    if mount is not None:
        mount.plot_index.stop()
    folder = work / "release"
    app = create_app(
        work / "tiles",
        store=store,
        ledger=ledger,
        release_dir=folder,
        startup_policy=developer_policy(folder),
        web_dir=work / "web",
        font_dir=work / "fonts",
        basemap_name="basemap.pmtiles",
        routing=RoutingSource.from_call(route),
        key_reader=lambda: KEY,
        offline_reader=lambda: False,
        transport_factory=lambda _opener: transport,
        opener=denied,
        count_path=work / "photoreal-count.log",
        fc_setting_reader=lambda: None,
    )
    return app, store, ledger


def post_search(
    app, payload: dict[str, object] | None = None, raw: bytes | None = None
):
    body = raw if raw is not None else json.dumps(payload).encode()
    handler = Capture()
    logger = logging.getLogger("eii.address_search")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    try:
        response = Client(app).request(
            "POST",
            "/api/address-search",
            body,
            {"Content-Type": "application/json"},
        )
    finally:
        logger.removeHandler(handler)
    return response, handler.lines


def log_fields(lines: list[str]) -> list[dict[str, object]]:
    found = []
    for line in lines:
        record = json.loads(line)
        record.pop("error_id", None)
        record.pop("duration_ms", None)
        record.pop("ts", None)
        found.append(record)
    return found


def error_without_id(response) -> dict[str, str]:
    error = dict(response.json()["error"])
    error.pop("error_id")
    return error
