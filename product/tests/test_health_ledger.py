"""The health count reads the persistent journal and preserves idempotency."""

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.public_http_support import Client
from product.tests.test_playbook_http import http_request

from eii_product.api.app import create_app
from eii_product.api.health import HealthSource, _font_assets
from eii_product.ledger.local import LocalLedger, tool_entry
from eii_product.store.protocol import StoreHealth
from eii_product.store.release_check import CheckedRelease

FONT_REFUSALS = (
    "asset_missing",
    "asset_path_refused",
    "font_stack_refused",
    "font_span_refused",
    "font_range_refused",
)


def _font_release(web: Path) -> CheckedRelease:
    (web / "assets").mkdir()
    (web / "assets/interface.woff2").write_bytes(b"INVENTED-font")
    return CheckedRelease(
        web, {"artefacts": [{"path": "artefacts/fonts/Noto Sans Medium/0-255.pbf"}]}, {}
    )


@settings(deadline=None)
@given(st.sampled_from(FONT_REFUSALS))
def test_font_health_reports_each_closed_path_refusal_as_invalid(
    tmp_path_factory, code
):
    web = tmp_path_factory.mktemp("web")
    checked = _font_release(web)
    with (
        patch("eii_product.api.health._font_path", side_effect=ValueError(code)),
    ):
        assert _font_assets(checked, web) == "invalid"


@pytest.mark.parametrize("code", ["INVENTED-unknown", "operation_failed"])
def test_font_health_does_not_swallow_other_value_errors(tmp_path: Path, code):
    checked = _font_release(tmp_path)
    with (
        patch("eii_product.api.health._font_path", side_effect=ValueError(code)),
        pytest.raises(ValueError, match="^" + code + "$"),
    ):
        _font_assets(checked, tmp_path)


def test_operational_count_survives_reopen_and_duplicate(tmp_path):
    path = tmp_path / "INVENTED-ledger.sqlite"
    ledger = LocalLedger(path)
    assert ledger.row_count() == 0
    row = tool_entry(
        answer_id="INVENTED-answer",
        tool="INVENTED-tool",
        arguments={},
        release_id="ab" * 32,
        engine="embedded",
        status="OK",
        fact_ids=[],
    )
    ledger.write(row)
    ledger.write(row)
    assert ledger.row_count() == 1
    ledger.close()
    reopened = LocalLedger(path)
    assert reopened.row_count() == 1
    reopened.close()


def _health_app(verify, ledger=None):
    store = Mock(engine="embedded", release_id="ab" * 32)
    store.ping.return_value = StoreHealth(ok=True)
    count = ledger.row_count if ledger is not None else lambda: 0
    source = HealthSource(store, verify, count, lambda: ("ok", "ok", "ok"))
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        health_source=source,
        ledger=ledger,
        fc_setting_reader=lambda: None,
    )
    return app, source


def test_b1_light_request_finishes_while_health_waits():
    async def run():
        loop = asyncio.get_running_loop()
        entered = asyncio.Event()
        release = threading.Event()
        order = []

        def verify():
            loop.call_soon_threadsafe(entered.set)
            release.wait()

        app, _ = _health_app(verify)

        @app.get("/light")
        async def light():
            return {"ok": True}

        async def request(path):
            messages = await http_request(app, "GET", path)
            order.append(path)
            return messages[0]["status"]

        health = asyncio.create_task(request("/health"))
        try:
            await entered.wait()
            assert await request("/light") == 200
        finally:
            release.set()
        status = await health
        assert order == ["/light", "/health"]
        assert status == 200

    asyncio.run(run())


def test_b2_health_counts_on_the_ledger_thread(tmp_path):
    async def run():
        with closing(LocalLedger(tmp_path / "INVENTED-health.sqlite")) as ledger:
            app, source = _health_app(lambda: None, ledger)
            for answer in ("INVENTED-first", "INVENTED-second"):
                ledger.write(
                    tool_entry(
                        answer_id=answer,
                        tool="INVENTED-tool",
                        arguments={},
                        release_id=source.store.release_id,
                        engine=source.store.engine,
                        status="OK",
                        fact_ids=[],
                    )
                )
            messages = await http_request(app, "GET", "/health")
            assert messages[0]["status"] == 200
            assert json.loads(messages[1]["body"])["local_ledger_rows"] == 2

    asyncio.run(run())


def test_b3_concurrent_health_requests_share_one_probe(monkeypatch):
    release = threading.Event()
    verify = Mock(side_effect=release.wait)
    app, source = _health_app(verify)
    waiters = []
    join = threading.Thread.join

    def observe_join(thread, timeout=None):
        if thread is source._probe.thread:
            waiters.append(thread)
            if len(waiters) == 2:
                release.set()
        join(thread, timeout)

    # Two independent ASGI callers can overlap even on a synchronous probe read.
    monkeypatch.setattr(threading.Thread, "join", observe_join)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(Client(app).get, "/health") for _ in range(2)]
            first, second = [request.result() for request in requests]
    finally:
        release.set()
    verify.assert_called_once_with()
    assert first.status_code == second.status_code == 200
    assert first.content == second.content
