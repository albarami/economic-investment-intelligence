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
PostgresStatus = Literal["up", "down", "unverified", "not_used"]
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


Ping = tuple[bool, float]


@dataclass
class _Observation:
    started: float
    ping: Ping | None = None
    result: tuple[Parity, str | None, float] | None = None

    def observe(self, store: ReleaseStore, verify: Callable[[], None]) -> None:
        parity: Parity = "unverified"
        code = None
        try:
            up = store.ping(HEALTH_PROBE_BUDGET_SECONDS).ok
            self.ping = (up, time.monotonic())
            if up:
                verify()
                parity = "identical"
            else:
                code = "STORE_UNAVAILABLE"
        except Exception as error:
            code = reason(error)
            if self.ping is None:
                self.ping = (False, time.monotonic())
            else:
                parity = "failed"
        self.result = parity, code, time.monotonic()

    def read(self) -> tuple[Ping | None, Parity]:
        # Snapshot completion first: the worker publishes the ping before the result.
        result = self.result
        ping = self.ping
        if result is None:
            parity: Parity = "unverified"
            code: str | None = "verification_timeout"
            end = time.monotonic()
        else:
            parity, code, end = result
        split = end if ping is None else ping[1]
        database = split - self.started
        comparison = end - split
        step = "comparison" if ping and ping[0] else "database"
        if database > HEALTH_PROBE_BUDGET_SECONDS and ping and ping[0]:
            ping = None
            step = "database"
            code = "verification_timeout"
        elif code is None and end - self.started > HEALTH_PROBE_BUDGET_SECONDS:
            code = "verification_timeout"
        event = "health_probe_refused"
        if code is None and max(database, comparison) > 1.0:
            event = "health_probe_slow"
            code = "verification_slow"
            step = "database" if database >= comparison else "comparison"
        if code is not None:
            logging.getLogger(__name__).warning(
                "%s %s %s %d %d",
                event,
                step,
                code,
                int(database * 1000),
                int(comparison * 1000),
                extra={"error_code": code},
            )
        return ping, parity


class _Probe:
    """One bounded in-flight observation, never an accumulating pool of retries."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.observation: _Observation

    def read(
        self, store: ReleaseStore, verify: Callable[[], None]
    ) -> tuple[Ping | None, Parity]:
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.observation = _Observation(time.monotonic())
                self.thread = threading.Thread(
                    target=self.observation.observe, args=(store, verify), daemon=True
                )
                self.thread.start()
            thread, observation = self.thread, self.observation

        thread.join(
            max(
                0.0,
                HEALTH_PROBE_BUDGET_SECONDS - (time.monotonic() - observation.started),
            )
        )
        return observation.read()


class Health(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Literal["ok", "degraded"]
    store: Literal["postgres", "embedded"]
    postgres: PostgresStatus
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
    serving_closed: Callable[[], bool] = lambda: False
    _probe: _Probe = field(default_factory=_Probe, init=False, repr=False)

    def read(self) -> Health:
        return self._health(*self._probe.read(self.store, self.verify))

    async def read_async(self) -> Health:
        # Only the probe may wait in a worker. The SQLite ledger belongs to this thread.
        result = await run_in_threadpool(self._probe.read, self.store, self.verify)
        return self._health(*result)

    def _health(self, ping: Ping | None, parity: Parity) -> Health:
        rows = self.local_rows()
        tiles, fonts, replays = self.assets()
        postgres: PostgresStatus
        if self.store.engine == "embedded":
            postgres = "not_used"
        elif self.serving_closed() or (ping is not None and not ping[0]):
            postgres = "down"
        elif (
            ping is None or time.monotonic() - ping[1] >= POSTGRES_PING_MAX_AGE_SECONDS
        ):
            postgres = "unverified"
        else:
            postgres = "up"
        ok = (
            postgres in ("up", "not_used")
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
