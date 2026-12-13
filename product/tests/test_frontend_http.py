"""Same-origin static serving and path/type refusal plants."""

from pathlib import Path

import pytest
from product.tests.public_http_support import Client
from starlette.middleware.cors import CORSMiddleware

from eii_product.api.app import create_app


@pytest.fixture
def web(tmp_path):
    root = tmp_path / "web"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<main>INVENTED-bundle</main>")
    for suffix in ("js", "css", "woff2", "svg", "png", "json"):
        (root / "assets" / ("bundle." + suffix)).write_bytes(b"INVENTED-asset")
    for name in (".hidden.js", "bundle.txt", "bundle.js.map", "\\bundle.js"):
        (root / "assets" / name).write_bytes(b"INVENTED-disallowed")
    return root


def client(web):
    return Client(
        create_app(
            Path("product/tests/fixtures/tiles"),
            web_dir=web,
            fc_setting_reader=lambda: None,
        )
    )


def error(response):
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message_key", "error_id"}
    assert body["error"]["code"] == "NOT_FOUND"


def test_index_exact_types_nosniff_no_cors(web):
    with client(web) as http:
        assert http.get("/").text == "<main>INVENTED-bundle</main>"
        for suffix, kind in [
            ("js", "text/javascript"),
            ("css", "text/css"),
            ("woff2", "font/woff2"),
            ("svg", "image/svg+xml"),
            ("png", "image/png"),
            ("json", "application/json"),
        ]:
            response = http.get(
                "/assets/bundle." + suffix,
                headers={"Origin": "https://invented.invalid"},
            )
            assert response.status_code == 200
            assert response.content == b"INVENTED-asset"
            assert response.headers["content-type"].split(";")[0] == kind
            assert response.headers["x-content-type-options"] == "nosniff"
            assert "access-control-allow-origin" not in response.headers
        assert http.get("/api/nope").status_code == 404
        assert "INVENTED-bundle" not in http.get("/api/nope").text


@pytest.mark.parametrize(
    "name",
    [
        "..",
        "%2e%2e",
        "%2e%2e%2fbundle.js",
        "%5cbundle.js",
        "%2fbundle.js",
        ".hidden.js",
        "bundle.txt",
        "bundle.js.map",
        "missing.js",
        "bundle.js/extra",
        "bundle%00.js",
    ],
)
def test_invalid_asset_names(web, name):
    # Normalized dot/slash paths can miss the route entirely; never serve bytes.
    response = client(web).get("/assets/" + name)
    assert response.status_code == 404
    assert "INVENTED-" not in response.text


def test_missing_bundle_and_symlink_escape(web, tmp_path):
    outside = tmp_path / "outside.js"
    outside.write_text("INVENTED-outside")
    (web / "assets" / "escape.js").symlink_to(outside)
    error(client(web).get("/assets/escape.js"))
    error(client(None).get("/"))
    error(client(None).get("/assets/bundle.js"))
    (web / "index.html").unlink()
    error(client(web).get("/"))
    (web / "index.html").symlink_to(outside)
    error(client(web).get("/"))


def test_cors_plant_is_observable(web):
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        web_dir=web,
        fc_setting_reader=lambda: None,
    )
    app.add_middleware(CORSMiddleware, allow_origins=["*"])
    response = Client(app).get(
        "/assets/bundle.js", headers={"Origin": "https://invented.invalid"}
    )
    assert response.headers["access-control-allow-origin"] == "*"
