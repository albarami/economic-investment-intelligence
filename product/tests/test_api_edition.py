"""An open page can identify a changed server before it reads any API body."""

import hashlib
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

import pytest
from product.tests.public_http_support import Client
from product.tests.public_opening_server import build_fixture_app
from product.tests.test_mounted_release_http import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted
from product.tests.test_playbook_lineage_http import AREA, START

from eii_product.api.answers import Answer, Event
from eii_product.api.app import create_app
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger

HEADER = "eii-edition"
HEAD = "/api/release"
KEPT = "/api/layers/parcels"
MONTH = "/api/layers/night_lights?month_key=2026-03"
GZIP = {"Accept-Encoding": "gzip"}
TILES = Path("product/tests/fixtures/tiles")


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    web = tmp_path_factory.mktemp("page")
    (web / "index.html").write_text("invented")
    assets = web / "assets"
    assets.mkdir()
    (assets / "z.js").touch()
    (assets / "a.css").touch()
    return web


class RouteFailure(Exception):
    pass


def _responses(app):
    """Observe uncaught 500s after the framework has sent them, as a server would."""

    @app.get("/api/broken")
    async def broken():
        raise RouteFailure

    async def observe(scope, receive, send):
        async def check(message):
            if message["type"] == "http.response.start":
                names = [key.lower() for key, _ in message["headers"]]
                assert names.count(HEADER.encode()) <= 1
            await send(message)

        try:
            await app(scope, receive, check)
        except RouteFailure:
            assert scope["path"] == "/api/broken"

    client = Client(observe)
    urls = client.post("/api/playbooks/site_check", json={**START, **AREA})
    assert urls.status_code == 202
    stream = urls.json()["events_url"]
    made = client.post(
        "/api/tools/make_area",
        json={"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 500},
    )
    area = made.json()["payload"]["area_id"]
    client.get(KEPT)
    return {
        "head": (200, client.get(HEAD)),
        "kept": (200, client.get(KEPT)),
        "packed": (200, client.get(KEPT, GZIP)),
        "month": (200, client.get(MONTH)),
        "month_gzip": (200, client.get(MONTH, GZIP)),
        "tool": (200, made),
        "card": (
            200,
            client.post(
                "/api/tools/night_lights",
                json={"area_id": area, "month_key": "2026-03"},
            ),
        ),
        "argument": (422, client.get(HEAD + "?extra=yes")),
        "missing": (404, client.get("/api/no-such-path")),
        "error": (500, client.get("/api/broken")),
        "stream": (200, client.get(stream)),
    }, stream


@pytest.fixture(scope="module")
def serving(tmp_path_factory, page):
    """Identical invented releases, except that only the second serves the page."""
    apps = []
    try:
        for web in (None, page):
            work = tmp_path_factory.mktemp("edition")
            app, store, ledger = build_fixture_app(work, web)
            apps.append((app, store, ledger))
        assert apps[0][1].release_id == apps[1][1].release_id
        answers = []
        for app, _, _ in apps:
            # Hold only the per-request IDs constant for byte comparison.
            with (
                patch(
                    "eii_product.api.results.uuid4",
                    side_effect=[UUID(int=1), UUID(int=2)],
                ),
                patch(
                    "eii_product.api.playbooks.uuid4",
                    side_effect=[UUID(int=3), UUID(int=4)],
                ),
            ):
                rows, url = _responses(app)
                answers.append(rows)
        yield apps[1][0], apps[1][1].release_id, answers, url
    finally:
        for app, store, ledger in apps:
            app.state.release_mount.plot_index.stop()
            ledger.close()
            store.close()


def test_t1_all_api_replies(serving):
    _, identity, (_, rows), _ = serving
    assert {name: reply.status_code for name, (_, reply) in rows.items()} == {
        name: status for name, (status, _) in rows.items()
    }
    assert rows["packed"][1].headers["content-encoding"] == "gzip"
    assert b"event: done" in rows["stream"][1].content
    expected = hashlib.sha256(identity.encode() + b"\0a.css\0z.js").hexdigest()[:16]
    assert re.fullmatch("[0-9a-f]{16}", expected)
    assert {name: reply.headers.get(HEADER) for name, (_, reply) in rows.items()} == {
        name: expected for name in rows
    }


def test_t2_inputs_and_startup_only(
    serving, mounted, loaded, page, tmp_path, monkeypatch
):
    app, identity, (_, rows), _ = serving
    original = rows["head"][1].headers.get(HEADER)
    assert identity != mounted[1].release_id
    ledger = LocalLedger(tmp_path / "ledger.sqlite")

    def start(web=page):
        other = create_app(
            TILES,
            store=mounted[1],
            ledger=ledger,
            release_dir=loaded[0],
            startup_policy=developer_policy(loaded[0]),
            web_dir=web,
            fc_setting_reader=lambda: None,
        )
        try:
            return Client(other).get(HEAD).headers.get(HEADER)
        finally:
            other.state.release_mount.plot_index.stop()

    scan = Path.rglob

    def listing(path, pattern):
        return sorted(scan(path, pattern), reverse=reverse)

    try:
        assert start(tmp_path / "missing") is None
        monkeypatch.setattr(Path, "rglob", listing)
        reverse = False
        changed = start()
        assert changed != original
        reverse = True
        assert start() == changed
        with TemporaryDirectory(dir=page / "assets") as nested:
            assert start() == changed
            (Path(nested) / "new.js").touch()
            assert start() != changed
            assert Client(app).get(HEAD).headers.get(HEADER) == original
    finally:
        ledger.close()


def test_t2_mount_boundaries(serving, page):
    app, _, (bare, _), _ = serving
    assert all(HEADER not in reply.headers for _, reply in bare.values())
    no_store = Client(create_app(TILES, web_dir=page, fc_setting_reader=lambda: None))
    assert HEADER not in no_store.get(HEAD).headers
    for path in ("/", "/assets/z.js"):
        reply = Client(app).get(path)
        assert reply.status_code == 200
        assert HEADER not in reply.headers


def test_t3_identical_responses(serving):
    _, _, (base, rows), _ = serving
    for name, (_, reply) in rows.items():
        before = base[name][1]
        assert reply.status_code == before.status_code, name
        assert reply.content == before.content, name
        others = {k: v for k, v in reply.headers.items() if k != HEADER}
        assert others == before.headers, name


def test_t3_first_event_precedes_second(serving, monkeypatch):
    app, _, _, url = serving
    order = []

    async def events(self, after):
        yield Event(1, "plan_step", b"id: 1\r\nevent: plan_step\r\ndata: {}\r\n\r\n")
        order.append("make second")
        yield Event(2, "done", b"id: 2\r\nevent: done\r\ndata: {}\r\n\r\n")

    async def observe(scope, receive, send):
        async def record(message):
            await send(message)
            if message.get("body", b"").startswith(b"id: 1\r\n"):
                order.append("sent first")

        await app(scope, receive, record)

    monkeypatch.setattr(Answer, "events", events)
    response = Client(observe).get(url)
    assert b"id: 2\r\n" in response.content
    assert order == ["sent first", "make second"]
    assert HEADER in response.headers
