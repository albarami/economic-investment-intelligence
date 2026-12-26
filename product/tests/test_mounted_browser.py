"""Built bundle on the real API, disposable loaded invented tables, no API mocks."""

import json
import os
import socket
import subprocess
import threading
import time
from contextlib import closing, contextmanager, nullcontext
from dataclasses import replace
from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path

import public_release_fixture as fixture
import pytest
from product.tests import test_building_heights_startup as heights_startup
from product.tests.make_area_support import _square
from product.tests.map_assets import CENTER_LAT, CENTER_LON, write_assets
from product.tests.test_building_heights_read import _square as building_ring
from product.tests.test_building_heights_read import older_landmark
from product.tests.test_mounted_credit import ADDRESS_URL, FIELDS
from product.tests.test_mounted_credit import loaded as loaded
from product.tests.test_mounted_credit import pending_loaded as pending_loaded
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_permit_layer import permit_release as permit_release
from product.tests.test_s3_t12_box13_layer_credit import _rows
from uvicorn import Config, Server

from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.startup import ServingPolicy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.registry import PACKAGED

# Released keys from custodian/src/eii_custodian/publicdata/assembly_sources.py.
# Only the keys are real. The credits and observations below are invented.
CHILD_IDS = {
    "public_places": ["places_fsq/copy"],  # :1083
    "night_lights": ["ntl_blackmarble/2024-01"],  # :1057
    "population_age_sex": ["worldpop_qat_agesex/2025/m/25"],  # :1160
    "property_prices": ["prop_resi_units/weekly-residential-units-sales-bulletin"],
}


# Literal release keys, independent of both HTTP projections. The first
# contributor supplies the feature, the others share its table lineage.
LAYER_SOURCES = {
    "zoning": ("pub_zoning", ["gis_zoning"]),
    "parcels": ("pub_parcel", ["gis_parcels", "gis_address"]),
    "rail_plan": ("pub_rail_plan", ["gis_rail"]),
    "land_prices": ("pub_land_price", ["gis_land_price"]),
    "health_centres": ("pub_health_centre", ["gis_phcc"]),
    "commercial_points": ("pub_poi_comm", ["gis_poi_comm"]),
    "address_points": ("pub_address_point", ["gis_address"]),
    "landmarks": ("gazetteer", ["gis_landmarks"]),
    "company_points": ("pub_register_company", ["biz_register"]),
    "fdi_projects": ("fdi_projects", ["fdi_projects"]),
    "night_lights": ("pub_night_lights", CHILD_IDS["night_lights"]),
    "property_prices": ("pub_property_resi", CHILD_IDS["property_prices"]),
    "public_places": ("pub_place_fsq", CHILD_IDS["public_places"]),
    "zone_electricity_growth": ("pub_zone_utility", ["util_elec"]),
}


def _child_tables(contributors, registry):
    bindings = {table: keys[0] for table, keys in contributors.items()}
    for table in fixture._resolve_tables():
        if table.name == "fact_lineage":
            rows = tuple(
                dict(row, source_id=source)
                for row in table.rows
                for source in contributors.get(row["table_name"], (row["source_id"],))
            )
        elif table.name == "pub_pop_agesex_grid" and table.name in bindings:
            # C38 cells carry the family id. The file key is in fact_lineage.
            rows = (dict(table.rows[0], age_band="25", sex="male"),)
        elif table.name == "source_registry" or "pub_place_fsq" in bindings:
            # As in the layer proof, isolate the copy and its own chain fact.
            rows = _rows(table, bindings, registry)
        else:
            rows = table.rows
        if "pub_land_price" in bindings:
            if table.name == "pub_land_price":
                bounds = next(row for row in rows if row["guide_price"] is None)
                rows = (
                    *rows,
                    dict(
                        bounds,
                        district_key="INVENTED-district-b",
                        use_category="invented_residential",
                    ),
                )
            elif table.name == "district":
                key = "INVENTED-district-k"
                rows = (
                    *rows,
                    dict(rows[0], district_key=key, name_en=key, name_ar=key),
                )
        yield replace(table, rows=rows)


@pytest.fixture(scope="module", params=["layers", "card"])
def child_release(tmp_path_factory, request):
    # The story reads native night rows with the family id. Keep that mount
    # separate from the layer proof, which uses a child-keyed night row.
    views = (
        {"public_places": "pub_place_fsq", "night_lights": "pub_night_lights"}
        if request.param == "layers"
        else {"population_age_sex": "pub_pop_agesex_grid"}
    )
    bindings = {table: CHILD_IDS[key] for key, table in views.items()}
    # The cards fixture already holds the night and population parents.
    keys = [key for ids in bindings.values() for key in ids]
    if "public_places" in views:
        keys.append("places_fsq")
    folder = tmp_path_factory.mktemp("mounted-children")
    loaded = _load_children(folder, bindings, keys, {})
    return loaded, {key: CHILD_IDS[key] for key in views}


def _load_children(folder, bindings, keys, terms):
    # Replace the bulletin already in the cards fixture, keeping one row per key.
    sources = {s["source_id"]: s for s in fixture._cards_sources()}
    registry = {}
    for day, key in enumerate(keys, 1):
        source = dict(
            fixture._source_record(),
            source_id=key,
            title=f"INVENTED file {key}",
            publisher=f"INVENTED publisher {key}",
            licence_basis="provider_terms" if key == "places_fsq" else "dataset",
            sha256=f"ef{day:x}a" * 16,
        )
        if key == "gis_address":
            source.update(url=ADDRESS_URL, licence_basis="owner_decision")
        sources[key] = source
        words, read_on = terms.get(
            key, (f"INVENTED terms for {key}", date(2025, 2, day).isoformat())
        )
        registry[key] = dict(
            source,
            retrieved_on=date.fromisoformat(source["retrieved_on"]),
            terms_words=words,
            terms_read_on=read_on,
        )
    identity = fixture.write_public_only(
        folder,
        fixture._scalars(),
        tuple(sources.values()),
        tuple(_child_tables(bindings, registry)),
    )
    return load_cards(folder, identity)


@pytest.fixture(scope="module")
def layer_release(tmp_path_factory):
    contributors = dict(LAYER_SOURCES.values())
    # The unselected annual sales must be present to catch a credit leak.
    contributors["pub_property_sale"] = ["prop_sales"]
    keys = list(dict.fromkeys(key for ids in contributors.values() for key in ids))
    return _load_children(
        tmp_path_factory.mktemp("mounted-layers"), contributors, keys, {}
    )


@pytest.mark.parametrize(
    "layers",
    [
        pytest.param(
            ("zoning", "parcels", "rail_plan", "land_prices", "health_centres"),
            id="gis",
        ),
        pytest.param(
            (
                "commercial_points",
                "address_points",
                "landmarks",
                "company_points",
                "fdi_projects",
            ),
            id="points",
        ),
        pytest.param(
            (
                "night_lights",
                "property_prices",
                "public_places",
                "zone_electricity_growth",
            ),
            id="series",
        ),
    ],
)
def test_visible_layer_credits(layer_release, tmp_path, layers):
    expected = {key: sorted(LAYER_SOURCES[key][1]) for key in layers}
    _audit(layer_release, tmp_path, expected)


@pytest.mark.parametrize("width,height,scale", [(3413, 1440, 1.5), (1920, 1080, 1)])
def test_guide_price_card_and_key(layer_release, tmp_path, width, height, scale):
    _audit(
        layer_release,
        tmp_path,
        {"land_prices": LAYER_SOURCES["land_prices"][1]},
        guide_view={
            "viewport": {"width": width, "height": height},
            "deviceScaleFactor": scale,
        },
    )


def _story_route(mode, minutes, lat, lon):
    span = Decimal(".02") if mode == "drive" else Decimal(".01")
    return _square(lat - span, lon - span, lat + span, lon + span)


def test_visible_released_children(child_release, tmp_path):
    loaded, expected = child_release
    _audit(loaded, tmp_path, expected)


@pytest.mark.parametrize(
    "words,read_on",
    [
        pytest.param("INVENTED residential bulletin terms", "2025-02-01", id="dated"),
        pytest.param("terms to be read", "pending", id="pending"),
    ],
)
def test_residential_sales_credit(tmp_path_factory, tmp_path, words, read_on):
    (bulletin,) = CHILD_IDS["property_prices"]
    # The cards lineage already cites the bulletin. Only the registry holds its parent.
    folder = tmp_path_factory.mktemp("mounted-residential")
    loaded = _load_children(
        folder, {}, [bulletin, "prop_resi_units"], {bulletin: (words, read_on)}
    )
    _audit(loaded, tmp_path, {"property_prices": [bulletin]})


def test_annual_sales_credit(layer_release, tmp_path):
    _audit(layer_release, tmp_path, {"property_prices": ["prop_sales"]})


def test_p10_permits(permit_release, tmp_path):
    _audit(
        permit_release,
        tmp_path,
        {"construction_pipeline": ["src-invented", "invented-frame"]},
    )


def test_built_browser_uses_mounted_http(loaded, pending_loaded, tmp_path):
    _audit(loaded, tmp_path, {}, pending=pending_loaded)


def test_parent_story_card_credits(tmp_path):
    folder = tmp_path / "story"
    folder.mkdir()
    identity = fixture.build_fixture(folder, resolver=True)
    _audit(load_cards(folder, identity), tmp_path, {}, parent_story=True)


def test_visible_picker_and_drive_credits(tmp_path):
    folder = tmp_path / "view-credit"
    folder.mkdir()
    identity = fixture.build_fixture(
        folder, cards=True, resolver=True, scan_places=True
    )
    loaded = load_cards(folder, identity)
    routing = RoutingSource.from_call(_story_route)
    with _mounted_origin(loaded, tmp_path, "view-credit-origin", routing) as origin:
        result = subprocess.run(
            ["node", "tests/audit/view-credit.mjs"],
            cwd="web",
            env={
                **os.environ,
                "EII_TEST_ORIGIN": origin,
                "PLAYWRIGHT_BROWSERS_PATH": str(
                    Path("data/tools/playwright").resolve()
                ),
            },
            capture_output=True,
            text=True,
            timeout=120,
        )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS view-credit: en/ar dark/light" in result.stdout
    for language in ("en", "ar"):
        for theme in ("dark", "light"):
            assert f"{language} {theme} view-credit OK" in result.stdout


def _buildings_in_view(parts):
    # Put the four invented footprints inside map_assets' opening bounds.
    for index, feature in enumerate(parts["table"]["features"]):
        ring = building_ring(CENTER_LON + index * 0.001, CENTER_LAT)
        feature["geometry"]["coordinates"] = [ring]
    (empty,) = (row for row in parts["heights"] if row["height_m"] is None)
    empty.update(height_m="12.00", height_source="3dglobfp", reason="")


def _mounted_heights(tmp_path, monkeypatch, *, older=False):
    def in_view(parts):
        _buildings_in_view(parts)
        if older:
            older_landmark(parts)
            del parts["manifest"]["credits"]

    # Change only this call to the startup fixture, before it hashes the asset.
    with monkeypatch.context() as patch:
        writer = partial(heights_startup.write_asset, change=in_view)
        patch.setattr(heights_startup, "write_asset", writer)
        return heights_startup._release(tmp_path)


def test_building_credits(loaded, tmp_path, monkeypatch):
    heights = _mounted_heights(tmp_path, monkeypatch)
    older = _mounted_heights(tmp_path / "older-asset", monkeypatch, older=True)
    browsers = str(Path("data/tools/playwright").resolve())
    for name, release in (("heights", heights), ("older", older), ("control", loaded)):
        with _mounted_origin(release, tmp_path, name, None) as origin:
            result = subprocess.run(
                ["node", "tests/audit/building-credits.mjs", origin, name],
                cwd="web",
                env={**os.environ, "PLAYWRIGHT_BROWSERS_PATH": browsers},
                capture_output=True,
                text=True,
                timeout=120,
            )
        assert result.returncode == 0, result.stdout + result.stderr
        for language in ("en", "ar"):
            for theme in ("dark", "light"):
                assert f"{language} {theme} {name} OK" in result.stdout


def _audit(
    loaded, tmp_path, expected, *, parent_story=False, pending=None, guide_view=None
):
    _, _, rows = loaded
    registry = {row["source_id"]: row for row in rows["source_registry"]}
    fields = {"publisher": "publisher", **FIELDS}
    credits = {
        child: {name: registry[child][column] for name, column in fields.items()}
        for ids in expected.values()
        for child in ids
    }
    routing = (
        RoutingSource.from_call(_story_route)
        if "population_age_sex" in expected or parent_story
        else None
    )
    # Only the plain layer run mounts the pending release; it reads that
    # origin from stdin, and the child and story runs never read stdin.
    pending_mount = (
        _mounted_origin(pending, tmp_path, "pending", None)
        if pending is not None
        else nullcontext()
    )
    with pending_mount as pending_origin:
        with _mounted_origin(loaded, tmp_path, "dated", routing) as dated_origin:
            result = subprocess.run(
                ["node", "tests/audit/mounted-release.mjs"],
                cwd="web",
                env={
                    **os.environ,
                    "EII_TEST_SHOTS": os.environ.get("EII_TEST_SHOTS", str(tmp_path))
                    if "construction_pipeline" in expected or guide_view
                    else str(tmp_path),
                    "EII_TEST_GUIDE_VIEW": json.dumps(guide_view),
                    "EII_TEST_CHILD_IDS": json.dumps(expected),
                    "EII_TEST_CHILD_CREDITS": json.dumps(credits),
                    "EII_TEST_PARENT_STORY": json.dumps(parent_story),
                    "EII_TEST_ORIGIN": dated_origin,
                    "PLAYWRIGHT_BROWSERS_PATH": str(
                        Path("data/tools/playwright").resolve()
                    ),
                },
                input=pending_origin,
                capture_output=True,
                text=True,
                timeout=120,
            )
            assert result.returncode == 0, result.stdout + result.stderr
            assert "PASS mounted-browser: en/ar dark/light" in result.stdout
            for layer in expected:
                if layer != "population_age_sex":
                    for language in ("en", "ar"):
                        for theme in ("dark", "light"):
                            assert f"{language} {theme} {layer} OK" in result.stdout
            if parent_story:
                for language in ("en", "ar"):
                    for theme in ("dark", "light"):
                        assert f"{language} {theme} place OK" in result.stdout


@contextmanager
def _mounted_origin(loaded_mount, tmp_path, name, routing):
    folder, identity, _ = loaded_mount
    mount_dir = tmp_path / name
    mount_dir.mkdir()
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    server = None
    thread = None

    def mounted_app(ledger):
        return create_app(
            mount_dir / "tiles",
            store=store,
            ledger=ledger,
            release_dir=folder,
            startup_policy=ServingPolicy("development", store.release_id, lambda: None),
            web_dir=Path("web/dist"),
            font_dir=mount_dir / "fonts",
            basemap_name="basemap.pmtiles",
            fc_setting_reader=lambda: None,
            key_reader=lambda: None,
            routing=routing,
        )

    def serve():
        # The story's POSTs write to SQLite on the serving thread.
        nonlocal server
        with closing(LocalLedger(mount_dir / "browser-ledger.sqlite")) as ledger:
            server = Server(
                Config(
                    mounted_app(ledger),
                    host="127.0.0.1",
                    port=port,
                    log_level="error",
                    access_log=False,
                )
            )
            server.run()

    try:
        write_assets(mount_dir / "tiles", mount_dir / "fonts")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while (
            (server is None or not server.started)
            and thread.is_alive()
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        assert server is not None
        assert server.started
        yield f"http://127.0.0.1:{port}"
    finally:
        if server is not None:
            server.should_exit = True
        if thread is not None:
            thread.join(timeout=10)
            assert not thread.is_alive()
        store.close()
