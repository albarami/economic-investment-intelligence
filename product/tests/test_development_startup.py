"""Embedded foreground construction contacts neither PostgreSQL nor Docker."""

import asyncio
import builtins
import hashlib
import json
import shutil

import pytest
from product.tests.test_playbook_http import http_request
from product.tests.test_tiles_range import _request, _serve

from eii_product.api import health
from eii_product.store.startup import StartupRefusal
from operations.development import serve_embedded

_FONT_NAME = "INVENTED-face.woff2"


@pytest.fixture
def loaded(tmp_path_factory):
    """A loaded invented public release small enough for the health probe."""
    import hashlib

    from product.tests.map_assets import write_assets
    from public_release_fixture import build_fixture
    from routing_release_fixture import TILES, invented_extract
    from test_live_public_release_load import _RecordingPostgres

    from eii_product.store.loader import _parquet_rows, run_load
    from eii_product.store.release_check import check_release, manifest_rows

    folder = tmp_path_factory.mktemp("development-public")
    assets = folder / "artefacts"
    write_assets(assets / "tiles", assets / "fonts")
    refs = [
        {
            "path": path.relative_to(folder).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in sorted(assets.rglob("*"))
        if path.is_file()
    ]
    refs.append(invented_extract(folder / TILES))
    identity = build_fixture(folder, cards=True, artefacts=tuple(refs))
    checked = check_release(folder)
    rows = {
        entry["name"]: _parquet_rows(
            folder / entry["file"], checked.schemas[entry["name"]]
        )
        for entry in checked.document["tables"]
    }
    rows["release_manifest"] = manifest_rows(checked.document)
    connection = _RecordingPostgres(rows, names=tuple(rows), columns=checked.schemas)
    assert (
        run_load(
            folder,
            host="invented.invalid",
            port=1,
            database="INVENTED",
            connect=lambda **kw: connection,
        )
        == 0
    )
    return folder, identity


def test_explicit_embedded_serves_checked_release_without_postgres(
    loaded, tmp_path, monkeypatch
):
    source, identity = loaded
    home = tmp_path / "development"
    target = home / "releases" / identity
    target.parent.mkdir(parents=True)
    shutil.copytree(source, target)
    assets = tmp_path / "web" / "dist" / "assets"
    assets.mkdir(parents=True)
    (assets / _FONT_NAME).write_bytes(b"INVENTED-font")
    attempts = []
    original = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split(".")[0] == "psycopg":
            attempts.append(name)
            raise AssertionError("INVENTED-postgres-import")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    calls = []

    def server(app, **options):
        calls.append(options)
        from product.tests.public_http_support import Client

        response = Client(app).get("/api/release")
        assert response.status_code == 200
        payload = response.json()
        assert payload["release_id"] == identity
        assert health.HEALTH_PROBE_BUDGET_SECONDS == 4.0
        with monkeypatch.context() as probe:
            # This case exercises the full embedded startup check, not its latency.
            probe.setattr(health, "HEALTH_PROBE_BUDGET_SECONDS", 30.0)
            messages = asyncio.run(http_request(app, "GET", "/health"))
        body = b"".join(
            message.get("body", b"")
            for message in messages
            if message["type"] == "http.response.body"
        )
        assert json.loads(body)["release_id"] == identity
        started = next(
            message for message in messages if message["type"] == "http.response.start"
        )
        assert started["status"] == 200
        basemap_url = payload["basemap_url"]
        assert basemap_url == "/tiles/basemap.pmtiles"
        expected_archive = (target / "artefacts/tiles/basemap.pmtiles").read_bytes()
        digest = hashlib.sha256(expected_archive).hexdigest()
        assert [
            row
            for row in payload["artefacts"]
            if row["path"] == "artefacts/tiles/basemap.pmtiles"
        ] == [
            {
                "releaseId": identity,
                "path": "artefacts/tiles/basemap.pmtiles",
                "sha256": digest,
            }
        ]
        with _serve(app) as port:
            status, headers, served = _request(port, "GET", basemap_url)
            assert status == 200
            assert headers.get("content-type", "").startswith(
                "application/octet-stream"
            )
            assert headers.get("content-length") == str(len(expected_archive))
            assert headers.get("accept-ranges") == "bytes"
            assert served == expected_archive
            assert hashlib.sha256(served).hexdigest() == digest
            status, headers, served = _request(
                port, "GET", basemap_url, headers={"Range": "bytes=0-9"}
            )
            assert status == 206
            assert headers.get("content-range") == f"bytes 0-9/{len(expected_archive)}"
            assert headers.get("content-length") == "10"
            assert served == expected_archive[:10]
            status, headers, served = _request(
                port,
                "GET",
                basemap_url,
                headers={"Range": f"bytes={len(expected_archive)}-"},
            )
            assert status == 416
            assert headers.get("content-range") == f"bytes */{len(expected_archive)}"
            assert served == b""
            status, _, served = _request(port, "GET", basemap_url)
            assert status == 200
            assert served == expected_archive

    settings = {
        "EII_ENVIRONMENT": "development",
        "EII_RELEASE_DIR": str(target),
        "EII_STATE_DIR": str(home / "state"),
    }
    serve_embedded(tmp_path, settings, server=server)
    assert calls == [
        dict(host="127.0.0.1", port=8000, access_log=False, log_config=None)
    ]
    assert attempts == []
    assert (home / "state/local-ledger.sqlite").is_file()
    assert not (home / "state/photoreal-count.log").exists()
    archive = target / "artefacts/tiles/basemap.pmtiles"
    kept_bytes = archive.read_bytes()
    reached: list[dict[str, object]] = []

    def fail_if_reached(app, **options):
        reached.append(options)

    try:
        flipped = bytearray(kept_bytes)
        flipped[0] ^= 0xFF
        archive.write_bytes(flipped)
        with pytest.raises(StartupRefusal, match=r"^startup_artefact_mismatch$"):
            serve_embedded(tmp_path, settings, server=fail_if_reached)
        assert reached == []
    finally:
        archive.write_bytes(kept_bytes)
