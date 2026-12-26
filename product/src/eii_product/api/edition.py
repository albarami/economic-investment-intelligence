"""One API edition per mounted release and built page."""

from hashlib import sha256
from pathlib import Path

from fastapi import FastAPI
from starlette.types import Message, Receive, Scope, Send


def edition(release_id: str, web_dir: Path) -> bytes:
    assets = web_dir / "assets"
    names = sorted(
        path.relative_to(assets).as_posix()
        for path in assets.rglob("*")
        if path.is_file()
    )
    # NUL separates the fields unambiguously even for nested asset names.
    identity = "\0".join([release_id, *names]).encode()
    return sha256(identity).hexdigest()[:16].encode("ascii")


class EditionApp(FastAPI):
    """Wrap send outside the framework's error handler so even a 500 is labelled."""

    edition: bytes | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        value = self.edition
        if (
            value is None
            or scope["type"] != "http"
            or not scope["path"].startswith("/api/")
        ):
            await super().__call__(scope, receive, send)
            return

        async def send_with_edition(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [*message.get("headers", ()), (b"eii-edition", value)]
                message = {**message, "headers": headers}
            await send(message)

        await super().__call__(scope, receive, send_with_edition)
