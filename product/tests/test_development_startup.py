"""Embedded foreground construction contacts neither PostgreSQL nor Docker."""

import asyncio
import builtins
import json
import shutil

import pytest
from product.tests.test_playbook_http import http_request

from operations.development import serve_embedded


@pytest.fixture
def loaded(tmp_path_factory):
    """A loaded invented public release, without the absent mounted-release module."""
    from public_release_fixture import build_fixture
    from test_live_public_release_load import _RecordingPostgres

    from eii_product.store.loader import _parquet_rows, run_load
    from eii_product.store.release_check import check_release, manifest_rows

    folder = tmp_path_factory.mktemp("development-public")
    identity = build_fixture(folder, playbook=True)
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
        messages = asyncio.run(http_request(app, "GET", "/health"))
        body = b"".join(
            message.get("body", b"")
            for message in messages
            if message["type"] == "http.response.body"
        )
        assert json.loads(body)["release_id"] == identity

    serve_embedded(
        tmp_path,
        dict(
            EII_ENVIRONMENT="development",
            EII_RELEASE_DIR=str(target),
            EII_STATE_DIR=str(home / "state"),
        ),
        server=server,
    )
    assert calls == [
        dict(host="127.0.0.1", port=8000, access_log=False, log_config=None)
    ]
    assert attempts == []
    assert (home / "state/local-ledger.sqlite").is_file()
    assert not (home / "state/photoreal-count.log").exists()
