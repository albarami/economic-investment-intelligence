"""The closed OPS-30 health projection; failure never selects another store."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal, cast

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from eii_core.reasons import closed_code, reason
from eii_product.api.frontend import _font_path
from eii_product.api.map_assets import basemap_entry, font_entries
from eii_product.api.tiles import tile_status
from eii_product.config import ConfigError
from eii_product.store.protocol import ReleaseStore
from eii_product.store.release_check import CheckedRelease

# OPS-31: a PostgreSQL observation expires within five seconds.
POSTGRES_PING_MAX_AGE_SECONDS = 5.0
# One probe budget for the ping and the release check together.
HEALTH_PROBE_BUDGET_SECONDS = 4.0

AssetStatus = Literal["ok", "missing", "invalid"]
Parity = Literal["identical", "failed", "unverified"]


def asset_reason(assets: tuple[AssetStatus, AssetStatus, AssetStatus]) -> str:
    """Preserve every failed slot, in the fixed health order, as one closed code."""
    failed = [
        name + "_" + status
        for name, status in zip(("basemap", "fonts", "replays"), assets, strict=True)
        if status != "ok"
    ]
    return closed_code(
        "_".join(failed) or "installed_local_assets", "local_assets_invalid"
    )


def _font_assets(checked: CheckedRelease, web: Path) -> AssetStatus:
    try:
        entries = font_entries(checked)
    except ConfigError:
        return "missing"
    if not any((web / "assets").glob("*.woff2")):
        return "missing"
    root = checked.folder / "artefacts/fonts"
    for entry in entries:
        parts = PurePosixPath(entry).parts
        try:
            if _font_path(root, parts[2], parts[3]) is None:
                return "invalid"
        except ValueError as error:
            if reason(error) not in (
                "asset_missing",
                "asset_path_refused",
                "font_stack_refused",
                "font_span_refused",
                "font_range_refused",
            ):
                raise
            return "invalid"
    return "ok"


def local_assets(
    checked: CheckedRelease, web: Path
) -> tuple[AssetStatus, AssetStatus, AssetStatus]:
    """Observe map artefacts selected by the checked manifest."""
    try:
        basemap_entry(checked)
        tiles = cast(
            AssetStatus,
            tile_status(checked.folder / "artefacts/tiles", "basemap.pmtiles"),
        )
    except ConfigError:
        tiles = "missing"
    return tiles, _font_assets(checked, web), "ok"


class _Probe:
    """One bounded in-flight observation, never an accumulating pool of retries."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.started = 0.0
        self.result: list[tuple[bool, Parity]] = []
        self.ping: list[tuple[bool, float]] = []

    def read(
        self, store: ReleaseStore, verify: Callable[[], None]
    ) -> tuple[bool, Parity]:
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                result: list[tuple[bool, Parity]] = []
                ping: list[tuple[bool, float]] = []

                def observe() -> None:
                    up = False
                    parity: Parity = "unverified"
                    try:
                        up = store.ping(HEALTH_PROBE_BUDGET_SECONDS).ok
                        ping.append((up, time.monotonic()))
                        if up:
                            verify()
                            parity = "identical"
                    except Exception as error:
                        logging.getLogger(__name__).warning(
                            "health_probe_refused", extra={"error_code": reason(error)}
                        )
                        if up:
                            parity = "failed"
                    result.append((up, parity))

                self.result = result
                self.ping = ping
                self.started = time.monotonic()
                self.thread = threading.Thread(target=observe, daemon=True)
                self.thread.start()
            thread, started, result, ping = (
                self.thread,
                self.started,
                self.result,
                self.ping,
            )

        def ping_is_fresh() -> bool:
            return (
                bool(ping)
                and time.monotonic() - ping[0][1] < POSTGRES_PING_MAX_AGE_SECONDS
            )

        thread.join(
            max(0.0, HEALTH_PROBE_BUDGET_SECONDS - (time.monotonic() - started))
        )
        if thread.is_alive() or not result:
            logging.getLogger(__name__).warning(
                "health_probe_refused", extra={"error_code": "verification_timeout"}
            )
            return (
                ping_is_fresh() and ping[0][0],
                "unverified",
            )
        return result[0][0] and ping_is_fresh(), result[0][1]


class Health(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["ok", "degraded"]
    store: Literal["postgres", "embedded"]
    postgres: Literal["up", "down", "not_used"]
    release_id: str
    release_hash: str
    parity: Parity
    ledger: Literal["postgres", "local"]
    local_ledger_rows: int = Field(ge=0)
    model: Literal["live", "replay", "template"]
    traffic: Literal["live", "simulated"]
    tiles: AssetStatus
    fonts: AssetStatus
    replays: AssetStatus


@dataclass(frozen=True)
class HealthSource:
    store: ReleaseStore
    verify: Callable[[], None]
    local_rows: Callable[[], int]
    assets: Callable[[], tuple[AssetStatus, AssetStatus, AssetStatus]]
    _probe: _Probe = field(default_factory=_Probe, init=False, repr=False)

    def read(self) -> Health:
        return self._health(*self._probe.read(self.store, self.verify))

    async def read_async(self) -> Health:
        # Only the probe may wait in a worker. The SQLite ledger belongs to this thread.
        result = await run_in_threadpool(self._probe.read, self.store, self.verify)
        return self._health(*result)

    def _health(self, up: bool, parity: Parity) -> Health:
        postgres: Literal["up", "down", "not_used"] = (
            "not_used" if self.store.engine == "embedded" else "up"
        )
        if not up and self.store.engine == "postgres":
            postgres = "down"
        rows = self.local_rows()
        tiles, fonts, replays = self.assets()
        ok = (
            postgres != "down"
            and parity == "identical"
            and (tiles, fonts, replays) == ("ok", "ok", "ok")
        )
        return Health(
            status="ok" if ok else "degraded",
            store=self.store.engine,
            postgres=postgres,
            release_id=self.store.release_id,
            release_hash=self.store.release_id,
            parity=parity,
            ledger="local",
            local_ledger_rows=rows,
            model="template",
            traffic="simulated",
            tiles=tiles,
            fonts=fonts,
            replays=replays,
        )


def build_router(source: HealthSource | None) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    async def health() -> JSONResponse:
        if source is None:
            return JSONResponse({"error": "STORE_UNAVAILABLE"}, status_code=503)
        result = await source.read_async()
        return JSONResponse(
            result.model_dump(), status_code=200 if result.status == "ok" else 503
        )

    return router
