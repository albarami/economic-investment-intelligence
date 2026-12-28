"""Every route is asked; the store refuses fetch, plan and ping on the loop."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from product.tests.public_http_support import Client
from product.tests.public_opening_server import build_fixture_app
from product.tests.release_answer_bytes import FACT_ID
from product.tests.test_answers_in_a_thread import story
from product.tests.test_shapes_http import polygon

from eii_product.api.app import create_app
from eii_product.api.public_layers import PUBLIC_LAYER_KEYS
from eii_product.imagery_provider.address import AddressHit
from eii_product.store.registry import PACKAGED


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    work = tmp_path_factory.mktemp("store-not-on-loop")
    app, store, ledger = build_fixture_app(work, work / "web")
    yield SimpleNamespace(
        app=app, store=store, ledger=ledger, mount=app.state.release_mount
    )
    ledger.close()
    store.close()


def walk_routes(app):
    """Every HTTP route of the application, including nested included routers."""
    found = []
    stack = list(app.routes)
    while stack:
        route = stack.pop()
        nested = getattr(route, "routes", None)
        original = getattr(route, "original_router", None)
        if nested:
            stack.extend(nested)
            continue
        if original is not None:
            stack.extend(original.routes)
            continue
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path is None or not methods:
            continue
        for method in sorted(methods):
            if method == "HEAD":
                continue
            found.append((method, path))
    return found


class LoopGuard:
    """Refuse fetch, plan and ping on a thread that already runs an event loop."""

    def __init__(self, store, route, violations=None):
        self.store = store
        self.route = route
        self.violations = [] if violations is None else violations
        self.real = {name: getattr(store, name) for name in ("fetch", "plan", "ping")}

    def install(self):
        for name in self.real:
            setattr(self.store, name, self._wrap(name))

    def restore(self):
        for name, call in self.real.items():
            setattr(self.store, name, call)

    def _wrap(self, name):
        real = self.real[name]

        def guarded(*args, **kwargs):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return real(*args, **kwargs)
            message = self.route + " " + name + " on a thread with a running event loop"
            self.violations.append(message)
            raise AssertionError(message)

        return guarded


def prepared(served):
    """One input for each route, reaching its reads where it has them."""
    started = story(Client(served.app))
    answer_id = started.json()["answer_id"]
    Client(served.app).get("/api/layers/parcels")
    bodies = {
        ("GET", "/openapi.json"): ("GET", "/openapi.json", b"", None),
        ("GET", "/"): ("GET", "/", b"", None),
        ("GET", "/assets/{name:path}"): ("GET", "/assets/app.js", b"", None),
        ("GET", "/fonts/{stack}/{span}"): (
            "GET",
            "/fonts/Noto Sans Medium/0-255.pbf",
            b"",
            None,
        ),
        ("GET", "/api/release"): ("GET", "/api/release", b"", None),
        ("GET", "/api/facts/{fact_id}/lineage"): (
            "GET",
            "/api/facts/" + FACT_ID + "/lineage",
            b"",
            None,
        ),
        ("POST", "/api/areas/shapes"): (
            "POST",
            "/api/areas/shapes",
            json.dumps(polygon()).encode(),
            {"Content-Type": "application/json"},
        ),
        ("GET", "/tiles/{name}"): ("GET", "/tiles/basemap.pmtiles", b"", None),
        ("GET", "/tiles"): ("GET", "/tiles", b"", None),
        ("GET", "/health"): ("GET", "/health", b"", None),
        ("POST", "/api/address-search/structured"): (
            "POST",
            "/api/address-search/structured",
            json.dumps({"zone": "1", "street": "1", "building": "1"}).encode(),
            {"Content-Type": "application/json"},
        ),
        ("GET", "/api/gis-imagery/{date}/{level}/{row}/{column}"): (
            "GET",
            "/api/gis-imagery/2026-01-01/1/0/0",
            b"",
            None,
        ),
        ("GET", "/api/gis-imagery/credit"): (
            "GET",
            "/api/gis-imagery/credit",
            b"",
            None,
        ),
        ("GET", "/api/building-heights"): ("GET", "/api/building-heights", b"", None),
        ("POST", "/api/address-search"): (
            "POST",
            "/api/address-search",
            json.dumps({"text": "INVENTED", "lang": "en"}).encode(),
            {"Content-Type": "application/json"},
        ),
        ("GET", "/api/layers/{layer}"): ("GET", "/api/layers/parcels", b"", None),
        ("POST", "/api/playbooks/{playbook}"): (
            "POST",
            "/api/playbooks/site_check",
            json.dumps(
                {
                    "activity": "INVENTED-activity",
                    "lang": "en",
                    "pin": {"lat": 1, "lon": 1},
                    "mode": "walk",
                    "cutoff": 15,
                }
            ).encode(),
            {"Content-Type": "application/json"},
        ),
        ("GET", "/api/answers/{answer_id}/events"): (
            "GET",
            "/api/answers/" + answer_id + "/events",
            b"",
            None,
        ),
        ("POST", "/api/tools/{tool}"): (
            "POST",
            "/api/tools/resolve",
            json.dumps(
                {"text": "INVENTED-activity", "lang": "en", "kind": "activity"}
            ).encode(),
            {"Content-Type": "application/json"},
        ),
        ("GET", "/api/map-modes"): ("GET", "/api/map-modes", b"", None),
        ("GET", "/api/imagery/tiles/{z}/{x}/{y}"): (
            "GET",
            "/api/imagery/tiles/1/0/0",
            b"",
            None,
        ),
        ("POST", "/api/photoreal/views"): ("POST", "/api/photoreal/views", b"", None),
        ("DELETE", "/api/photoreal/views/{identifier}"): (
            "DELETE",
            "/api/photoreal/views/invented",
            b"",
            None,
        ),
        ("GET", "/api/photoreal/{path:path}"): (
            "GET",
            "/api/photoreal/invented?view=invented",
            b"",
            None,
        ),
    }
    for key in PUBLIC_LAYER_KEYS:
        bodies[("GET", "/api/layers/{layer}")] = (
            "GET",
            "/api/layers/" + key,
            b"",
            None,
        )
        break
    return bodies


def test_the_guard_refuses_a_store_call_on_the_loop(served):
    """T2/N4: the guard itself is red when a store call runs on the loop."""
    guard = LoopGuard(served.store, "GET /api/release")
    guard.install()
    try:

        async def on_loop():
            served.store.fetch(PACKAGED.lookup("public_release_manifest"), {})

        with pytest.raises(
            AssertionError,
            match=r"GET /api/release fetch on a thread with a running event loop",
        ):
            asyncio.run(on_loop())
    finally:
        guard.restore()


def test_every_route_is_asked_and_none_reads_the_store_on_the_loop(tmp_path):
    """T2: every route from the application is asked; a missing input is red."""
    app, store, ledger = build_fixture_app(tmp_path, tmp_path / "web")
    served = SimpleNamespace(
        app=app, store=store, ledger=ledger, mount=app.state.release_mount
    )
    try:
        routes = walk_routes(served.app)
        assert routes, "the application listed no route"
        assert ("GET", "/api/release") in routes
        assert ("GET", "/api/facts/{fact_id}/lineage") in routes
        assert ("POST", "/api/areas/shapes") in routes
        client = Client(served.app)
        violations = []
        # The first land read must happen on this request, before a story keeps it.
        shapes = (
            "POST",
            "/api/areas/shapes",
            json.dumps(polygon()).encode(),
            {"Content-Type": "application/json"},
        )
        guard = LoopGuard(served.store, "POST /api/areas/shapes", violations)
        guard.install()
        try:
            client.request(*shapes)
        finally:
            guard.restore()
        inputs = prepared(served)
        missing = [route for route in routes if route not in inputs]
        assert missing == [], "route without a prepared input: " + repr(missing)
        asked = [("POST", "/api/areas/shapes")]
        for method, path in routes:
            asked_method, asked_path, body, headers = inputs[(method, path)]
            guard = LoopGuard(served.store, method + " " + path, violations)
            guard.install()
            try:
                client.request(asked_method, asked_path, body, headers)
            finally:
                guard.restore()
            asked.append((method, path))
        assert set(asked) == set(routes), "a route was not asked"
        assert violations == [], violations[0]
    finally:
        ledger.close()
        store.close()


def test_address_search_transport_is_not_called_on_the_loop(tmp_path):
    """T10: with a key and online, the transport refuses a thread that runs a loop."""
    called = []
    violations = []

    def transport(text, lang, key):
        del text, lang, key
        called.append(True)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return (AddressHit("SYN-lane", -11.3125, -22.6875),)
        message = (
            "POST /api/address-search transport on a thread with a running event loop"
        )
        violations.append(message)
        raise AssertionError(message)

    app = create_app(
        tmp_path,
        key_reader=lambda: "SYN-imagery-key",
        offline_reader=lambda: False,
        transport_factory=lambda _opener: transport,
        opener=lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("opened")),
        fc_setting_reader=lambda: None,
    )
    response = Client(app).post(
        "/api/address-search", json={"text": "INVENTED", "lang": "en"}
    )
    assert called == [True], "the transport was not reached"
    assert violations == [], violations[0]
    assert response.status_code == 200
