"""Invented staged map-asset inventory control builder."""

from __future__ import annotations

import functools
import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

from product.tests import map_assets
from product.tests.public_http_support import Client

from eii_product.api.app import create_app
from eii_product.store.release_check import CheckedRelease

INTENDED_ID = "invented-release-r"
OTHER_ID = "invented-release-s"
BUNDLE_FONT = "bundle.woff2"
ARABIC_READY = "arabic_bundle_font_ready"
FIRST_FRAME = "first_story_frame"
BASEMAP_URL = "/tiles/basemap.pmtiles"
BASEMAP_PATH = "artefacts/tiles/basemap.pmtiles"
UNLISTED_SPAN = "768-1023.pbf"
PADDED_SPAN = "00-0255.pbf"
OTHER_STACK = "Other Stack"
MISSING_SPAN = "1536-1791.pbf"
ABSENT_BASEMAP = "artefacts/tiles/absent.pmtiles"
RETAINED_FIELDS = frozenset(
    {
        "release_id",
        "path",
        "served_name",
        "checked_sha256",
        "summary_sha256",
        "mounted_sha256",
        "served_sha256",
        "expected_media_type",
        "observed_media_type",
    }
)
LABELS = (
    "installed_release",
    "summary_identity",
    "member_identity",
    "mount_root",
    "basemap_selector",
    "basemap_cardinality",
    "url_binding",
    "stack_presence",
    "stack_admission",
    "span_admission",
    "range_uniqueness",
    "summary_path",
    "summary_hash",
    "mounted_bytes",
    "served_bytes",
    "full_response",
    "media_type",
    "missing_glyph_readiness",
    "language_coverage",
    "unknown_coverage",
    "range_reconciliation",
    "unlisted_success",
    "handler_attribution",
    "bundle_availability",
    "arabic_readiness",
    "evidence_boundary",
)


def sha256_bytes(payload: bytes) -> str:
    """Hex digest of one complete byte string, discarded after hashing."""
    digest = hashlib.sha256()
    digest.update(payload)
    return digest.hexdigest()


def sha256_file(path: Path) -> str:
    """Stream one complete file and return its hex digest."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def glyph_filename(start: int, end: int) -> str:
    return f"{start}-{end}.pbf"


def glyph_rel(span: str, stack: str = map_assets.FONT_STACK) -> str:
    return f"artefacts/fonts/{stack}/{span}"


def glyph_served(span: str, stack: str = map_assets.FONT_STACK) -> str:
    return f"/fonts/{stack}/{span}"


def fixture_spans() -> tuple[str, ...]:
    return tuple(glyph_filename(start, end) for start, end in map_assets.GLYPH_RANGES)


def expected_paths() -> tuple[str, ...]:
    glyphs = tuple(glyph_rel(span) for span in fixture_spans())
    return (BASEMAP_PATH, *glyphs)


def media_type_of(header: str) -> str:
    return header.split(";", 1)[0]


@dataclass
class Observation:
    served_name: str
    relative_path: str
    status: int
    media_type: str
    body: bytes
    redirected: bool


@dataclass
class InventedControl:
    intended_id: str
    checked: CheckedRelease
    summary: dict[str, Any]
    bound_tile_dir: Path
    bound_font_dir: Path | None
    web_dir: Path
    observations: list[Observation]
    dispatched: set[str]
    demand: dict[str, frozenset[str] | None]
    events: list[str]
    bundle: Observation
    output_rows: list[dict[str, Any]] | None = None
    app: Any = None


@dataclass
class InventoryResult:
    ready: bool
    failed_label: str | None = None
    failed_subject: str | None = None
    refusal: str | None = None
    missing_paths: frozenset[str] = field(default_factory=frozenset)
    unexpected_paths: frozenset[str] = field(default_factory=frozenset)
    required_minus_listed: dict[str, frozenset[str]] = field(default_factory=dict)
    unverified_languages: frozenset[str] = field(default_factory=frozenset)
    listed_minus_observed: frozenset[str] = field(default_factory=frozenset)
    observed_minus_listed: frozenset[str] = field(default_factory=frozenset)
    expected_minus_dispatched: frozenset[str] = field(default_factory=frozenset)
    extra_fields: frozenset[str] = field(default_factory=frozenset)
    sheet_rows: tuple[dict[str, Any], ...] = ()
    expected_paths: tuple[str, ...] = ()
    dispatched_names: tuple[str, ...] = ()
    font_dir: object | None = None
    basemap_row: dict[str, Any] | None = None
    stack_ready: bool = True
    arabic_ready: bool = True
    first_frame_ready: bool = True


def _write_web(root: Path) -> Path:
    web = root / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<main>INVENTED-bundle</main>", encoding="utf-8")
    for suffix in ("js", "css", "woff2", "svg", "png", "json"):
        (web / "assets" / ("bundle." + suffix)).write_bytes(b"INVENTED-asset")
    return web


def _checked_document(
    folder: Path, release_id: str, artefacts: list[dict[str, str]]
) -> CheckedRelease:
    document: dict[str, object] = {
        "release_id": release_id,
        "release_kind": "public_only",
        "artefacts": artefacts,
    }
    return CheckedRelease(folder, document, {})


def _artefacts_from_disk(folder: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    archive = folder / BASEMAP_PATH
    rows.append({"path": BASEMAP_PATH, "sha256": sha256_file(archive)})
    stack_dir = folder / "artefacts/fonts" / map_assets.FONT_STACK
    for span in fixture_spans():
        path = stack_dir / span
        rows.append({"path": glyph_rel(span), "sha256": sha256_file(path)})
    return rows


def _summary_from(release_id: str, artefacts: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "release_id": release_id,
        "release_kind": "public_only",
        "artefacts": [
            {"releaseId": release_id, "path": row["path"], "sha256": row["sha256"]}
            for row in artefacts
        ],
        "basemap_url": BASEMAP_URL,
    }


def wrap_map_handlers(app: Any, dispatched: set[str]) -> None:
    """Record actual entry to serve_tile and glyph; never a route listing."""

    def walk(route: Any) -> None:
        original = getattr(route, "original_router", None)
        if original is not None:
            for inner in original.routes:
                walk(inner)
            return
        nested = getattr(route, "routes", None)
        if nested:
            for inner in nested:
                walk(inner)
        endpoint = getattr(route, "endpoint", None)
        name = getattr(endpoint, "__name__", None)
        if name == "serve_tile":
            route.endpoint = _wrap_tile(endpoint, dispatched)
            if hasattr(route, "dependant"):
                route.dependant.call = route.endpoint
        elif name == "glyph":
            route.endpoint = _wrap_glyph(endpoint, dispatched)
            if hasattr(route, "dependant"):
                route.dependant.call = route.endpoint

    for route in app.routes:
        walk(route)


def _wrap_tile(fn: Callable[..., Any], dispatched: set[str]) -> Callable[..., Any]:
    @functools.wraps(fn)
    def wrapped(name: str) -> Any:
        dispatched.add(f"/tiles/{name}")
        return fn(name)

    return wrapped


def _wrap_glyph(fn: Callable[..., Any], dispatched: set[str]) -> Callable[..., Any]:
    @functools.wraps(fn)
    async def wrapped(stack: str, span: str) -> Any:
        dispatched.add(f"/fonts/{stack}/{span}")
        return await fn(stack, span)

    return wrapped


def _observe(client: Client, served: str, relative: str) -> Observation:
    encoded = quote(served, safe="/")
    response = client.get(encoded)
    headers = {key.lower(): value for key, value in response.headers.items()}
    return Observation(
        served_name=served,
        relative_path=relative,
        status=response.status_code,
        media_type=media_type_of(headers.get("content-type", "")),
        body=response.content,
        redirected="location" in headers,
    )


def build_control(tmp_path: Path) -> InventedControl:
    """Write the invented mount, wrap handlers and observe every fixture name."""
    folder = tmp_path / "release"
    tile_dir = folder / "artefacts/tiles"
    font_dir = folder / "artefacts/fonts"
    map_assets.write_assets(tile_dir, font_dir)
    web = _write_web(tmp_path)
    artefacts = _artefacts_from_disk(folder)
    checked = _checked_document(folder, INTENDED_ID, artefacts)
    dispatched: set[str] = set()
    app = create_app(
        tile_dir,
        web_dir=web,
        font_dir=font_dir,
        basemap_name=map_assets.ARCHIVE_NAME,
        fc_setting_reader=lambda: None,
    )
    wrap_map_handlers(app, dispatched)
    client = Client(app)
    observations = [
        _observe(client, BASEMAP_URL, BASEMAP_PATH),
        *[
            _observe(client, glyph_served(span), glyph_rel(span))
            for span in fixture_spans()
        ],
    ]
    bundle = _observe(client, f"/assets/{BUNDLE_FONT}", f"assets/{BUNDLE_FONT}")
    demand_names = frozenset(
        f"{map_assets.FONT_STACK}/{span}" for span in fixture_spans()
    )
    return InventedControl(
        intended_id=INTENDED_ID,
        checked=checked,
        summary=_summary_from(INTENDED_ID, artefacts),
        bound_tile_dir=tile_dir,
        bound_font_dir=font_dir,
        web_dir=web,
        observations=observations,
        dispatched=dispatched,
        demand={"en": demand_names, "ar": demand_names},
        events=[ARABIC_READY, FIRST_FRAME],
        bundle=bundle,
        app=app,
    )
