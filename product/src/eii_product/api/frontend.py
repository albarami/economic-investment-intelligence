"""Closed same-origin paths for the built bundle; no SPA or proxy fallback."""

import re
from pathlib import Path

from fastapi import APIRouter
from starlette.responses import FileResponse, Response

from eii_product.api.playbooks import refusal

ASSET_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.(js|css|woff2|svg|png|json)\Z")
ASSET_TYPES = {
    ".js": "text/javascript",
    ".css": "text/css",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".json": "application/json",
}


def _inside(base: Path, name: str) -> Path | None:
    try:
        resolved = (base / name).resolve()
        resolved.relative_to(base.resolve())
        return resolved if resolved.is_file() else None
    except (OSError, ValueError, RuntimeError):
        return None


def build_router(web_dir: Path | None) -> APIRouter:
    router = APIRouter()

    @router.get("/", response_model=None)
    async def index() -> Response:
        path = None if web_dir is None else _inside(web_dir, "index.html")
        if path is None:
            return refusal(404, "NOT_FOUND")
        return FileResponse(
            path, media_type="text/html", headers={"X-Content-Type-Options": "nosniff"}
        )

    @router.get("/assets/{name:path}", response_model=None)
    async def asset(name: str) -> Response:
        if web_dir is None or ASSET_NAME.fullmatch(name) is None:
            return refusal(404, "NOT_FOUND")
        path = _inside(web_dir / "assets", name)
        if path is None:
            return refusal(404, "NOT_FOUND")
        return FileResponse(
            path,
            media_type=ASSET_TYPES[Path(name).suffix],
            headers={"X-Content-Type-Options": "nosniff"},
        )

    return router
