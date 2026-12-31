"""Invented application inputs for the calendar read control.

Every part goes in through a real interface: the release writer and its check,
the real loader, ``create_app``, ``HealthSource``, the heights artefacts that
the release manifest pins, and ``ReleasedImagery``. No answer is replaced.
``public_opening_server.build_fixture_app`` stays as it is: the control that
fails (no health source, no heights).
"""

from __future__ import annotations

import ast
import ctypes
import hashlib
import importlib
import inspect
import os
import re
import shutil
import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, NoReturn
from unittest.mock import patch

import custodian_tests_support  # noqa: F401
from fastapi import FastAPI
from public_release_fixture import _opening_map, build_fixture
from test_live_public_release_load import _RecordingPostgres

from eii_custodian.release.public_only import TableWrite
from eii_product.api import health
from eii_product.api import tools as api_tools
from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.building_heights import RELEASE_FOLDER
from eii_product.api.gis_imagery import ReleasedImagery
from eii_product.api.health import HealthSource, local_assets
from eii_product.api.map_assets import map_asset_paths
from eii_product.api.public_layers import PUBLIC_LAYER_KEYS
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.loader import _parquet_rows, run_load
from eii_product.store.protocol import Param, QueryResult
from eii_product.store.registry import PACKAGED, QueryName
from eii_product.store.release_check import check_release, manifest_rows
from eii_product.tools.point_context import POINT_KEY

map_assets = importlib.import_module("product.tests.map_assets")
FONT_STACK, write_assets = map_assets.FONT_STACK, map_assets.write_assets
Client = importlib.import_module("product.tests.public_http_support").Client
write_asset = importlib.import_module(
    "product.tests.test_building_heights_read"
).write_asset
QUERY = importlib.import_module("product.tests.test_mounted_credit").QUERY
released_fixture = importlib.import_module(
    "product.tests.test_released_imagery"
).released_fixture

CALENDAR = "pub_dated_event"
IN_OPEN = 0x20
# The two GET paths that only pass a request on to an outside provider.
PROVIDER_GETS = {
    "/api/imagery/tiles/{z}/{x}/{y}": "satellite tiles of an outside provider",
    "/api/photoreal/{path}": "3D tiles of an outside provider",
}
PROVIDER_POSTS = {
    "/api/address-search": "free text search of an outside provider",
    "/api/photoreal/views": "a 3D view of an outside provider",
}
# As in product/tests/test_development_startup.py: the full check of the
# release is what is asked here, not how fast a busy machine makes it.
HEALTH_WAIT_SECONDS = 30.0
SITE = {
    "activity": "INVENTED-activity",
    "lang": "en",
    "pin": {"lat": 1, "lon": 1},
    "mode": "walk",
    "cutoff": 15,
}


class TableWatch:
    """Every open of a file in one folder, by anybody: Python or an engine."""

    def __init__(self) -> None:
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK)
        assert self.fd >= 0

    def start(self, folder: Path) -> None:
        assert self.libc.inotify_add_watch(self.fd, str(folder).encode(), IN_OPEN) > 0

    def seen(self) -> dict[str, int]:
        """The opens since the last call, by file name."""
        counts: dict[str, int] = {}
        while True:
            try:
                data = os.read(self.fd, 1 << 20)
            except BlockingIOError:
                return counts
            at = 0
            while at < len(data):
                _, mask, _, size = struct.unpack_from("iIII", data, at)
                name = data[at + 16 : at + 16 + size].rstrip(b"\0").decode()
                at += 16 + size
                assert not mask & 0x4000, "watch queue overflow"
                if mask & IN_OPEN and name:
                    counts[name] = counts.get(name, 0) + 1

    def close(self) -> None:
        os.close(self.fd)


@dataclass
class Complete:
    """The running application, its watch and what it asked of the store."""

    app: FastAPI
    store: EmbeddedStore
    ledger: LocalLedger
    folder: Path
    watch: TableWatch
    at_start: dict[str, int]
    rows: dict[str, Any]
    queries: list[str] = field(default_factory=list)

    def close(self) -> None:
        self.app.state.release_mount.plot_index.stop()
        self.ledger.close()
        delattr(self.store, "fetch")
        self.store.close()
        self.watch.close()


def _tables(tables: tuple[TableWrite, ...]) -> tuple[TableWrite, ...]:
    """The tables of the opening fixture, and the one that it leaves out.

    ``s3_opening`` leaves out ``pub_venue_busyness``; without it the posted
    tool of that name answers 500 for a known place, so it stays in here.
    """
    return tuple(_opening_map(table) for table in tables)


def _without_calendar(tables: tuple[TableWrite, ...]) -> tuple[TableWrite, ...]:
    return tuple(
        TableWrite(
            table.name,
            table.columns,
            tuple(r for r in table.rows if r.get("table_name") != CALENDAR),
        )
        if table.name == "fact_lineage"
        else table
        for table in tables
        if table.name != CALENDAR
    )


def _artefacts(folder: Path) -> tuple[dict[str, str], ...]:
    """Invented map, glyph and heights files, each with its own sum."""
    write_assets(folder / "artefacts/tiles", folder / "artefacts/fonts")
    write_asset(folder / RELEASE_FOLDER)
    return tuple(
        {
            "path": path.relative_to(folder).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in sorted((folder / "artefacts").rglob("*"))
        if path.is_file()
    )


def _web(folder: Path) -> Path:
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<html>INVENTED</html>")
    (folder / "assets/invented.js").write_text("/* INVENTED */")
    (folder / "assets/invented.woff2").write_bytes(b"INVENTED")
    return folder


def build_complete_app(work: Path, *, calendar: bool) -> Complete:
    """Write, check, load and mount one invented release; watch from the write on."""
    staged = work / "staged"
    artefacts = _artefacts(staged)
    folder = work / "release"
    identity = build_fixture(
        folder,
        resolver=True,
        artefacts=artefacts,
        change=_tables if calendar else lambda t: _without_calendar(_tables(t)),
    )
    shutil.copytree(staged / "artefacts", folder / "artefacts")
    watch = TableWatch()
    watch.start(folder / "tables")
    checked = check_release(folder)
    entries: Any = checked.document["tables"]
    rows = {
        entry["name"]: _parquet_rows(
            folder / entry["file"], checked.schemas[entry["name"]]
        )
        for entry in entries
    }
    rows["release_manifest"] = manifest_rows(checked.document)
    connection = _RecordingPostgres(rows, names=tuple(rows), columns=checked.schemas)
    code = run_load(
        folder,
        host="invented.invalid",
        port=1,
        database="INVENTED",
        connect=lambda **_kw: connection,
    )
    assert code == 0
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    ledger = LocalLedger(work / "ledger.sqlite")
    policy = developer_policy(folder)
    assets = map_asset_paths(checked)
    web = _web(work / "web")
    imagery = ReleasedImagery(*released_fixture((work / "imagery").resolve()))

    def denied(*_args: object, **_kwargs: object) -> NoReturn:
        with (work / "egress-attempts.txt").open("a") as output:
            output.write("provider_attempt\n")
        raise AssertionError("provider_attempt")

    def route(
        mode: str, _minutes: int, lat: Decimal, lon: Decimal
    ) -> tuple[tuple[object, object], ...]:
        side = Decimal(".02") if mode == "drive" else Decimal(".01")
        return (
            (lat - side, lon - side),
            (lat - side, lon + side),
            (lat + side, lon + side),
            (lat + side, lon - side),
            (lat - side, lon - side),
        )

    app = create_app(
        assets.tile_dir,
        imagery=imagery,
        store=store,
        ledger=ledger,
        release_dir=folder,
        startup_policy=policy,
        health_source=HealthSource(
            store, policy.verify, ledger.row_count, lambda: local_assets(checked, web)
        ),
        web_dir=web,
        font_dir=assets.font_dir,
        basemap_name=assets.basemap_name,
        routing=RoutingSource.from_call(route),
        key_reader=lambda: None,
        offline_reader=lambda: True,
        transport_factory=denied,
        opener=denied,
        count_path=work / "photoreal-count.log",
        fc_setting_reader=lambda: None,
    )
    running = Complete(app, store, ledger, folder, watch, watch.seen(), rows)
    fetch = store.fetch

    def spy(query: object, params: Mapping[str, Param]) -> QueryResult:
        spec = PACKAGED.get(query.name) if isinstance(query, QueryName) else None
        running.queries.append(spec.text if spec is not None else repr(query))
        return fetch(query, params)

    store.fetch = spy  # type: ignore[method-assign]
    return running


def _walk(routes: Any) -> Iterator[tuple[str, tuple[str, ...]]]:
    for item in routes:
        if hasattr(item, "original_router"):
            yield from _walk(item.original_router.routes)
        elif getattr(item, "methods", None):
            yield item.path, tuple(sorted(item.methods))
        elif getattr(item, "routes", None):
            yield from _walk(item.routes)
        else:
            raise AssertionError(f"route kind not known: {item!r}")


def routes_of(app: FastAPI, method: str) -> tuple[str, ...]:
    """Every path of one method, from the application and its own description."""

    def plain(path: str) -> str:
        return path.replace(":path}", "}")

    mounted = {plain(path) for path, methods in _walk(app.routes) if method in methods}
    described = {
        path for path, item in app.openapi()["paths"].items() if method.lower() in item
    }
    assert {plain(p) for p in described} <= mounted
    return tuple(sorted(mounted))


def ask(client: Any, method: str, url: str, body: object = None) -> Any:
    """One request; the health check alone may wait longer than in service."""
    if method == "POST":
        return client.post(url, json=body)
    if url != "/health":
        return client.get(url)
    assert health.HEALTH_PROBE_BUDGET_SECONDS == 4.0
    with patch.object(health, "HEALTH_PROBE_BUDGET_SECONDS", HEALTH_WAIT_SECONDS):
        return client.get(url)


def get_cases(client: Any) -> dict[str, tuple[str, ...]]:
    """One valid request, or more, for each GET path that is served locally."""
    started = client.post("/api/playbooks/site_check", json=SITE)
    assert started.status_code == 202, started.text
    events = started.json()["events_url"]
    fact = re.search(r'"fact_id":\s*"([^"]+)"', client.get(events).text)
    assert fact is not None
    return {
        "/": ("/",),
        "/api/answers/{answer_id}/events": (events,),
        "/api/building-heights": ("/api/building-heights",),
        "/api/facts/{fact_id}/lineage": (f"/api/facts/{fact[1]}/lineage",),
        "/api/gis-imagery/credit": ("/api/gis-imagery/credit",),
        "/api/gis-imagery/{date}/{level}/{row}/{column}": (
            "/api/gis-imagery/1995-02/10/0/0",
        ),
        "/api/layers/{layer}": tuple(
            f"/api/layers/{key}" for key in sorted(PUBLIC_LAYER_KEYS)
        ),
        "/api/map-modes": ("/api/map-modes",),
        "/api/release": ("/api/release",),
        "/assets/{name}": ("/assets/invented.js",),
        "/fonts/{stack}/{span}": (f"/fonts/{FONT_STACK}/0-255.pbf",),
        "/health": ("/health",),
        "/openapi.json": ("/openapi.json",),
        "/tiles": ("/tiles",),
        "/tiles/{name}": ("/tiles/basemap.pmtiles",),
    }


def admitted_tools(source: str | None = None) -> set[str]:
    """Read the application's admission tuple, including its live module bindings."""
    tree = ast.parse(inspect.getsource(api_tools) if source is None else source)
    choices = [
        node.comparators[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Name)
        and node.left.id == "tool"
        and len(node.ops) == 1
        and isinstance(node.ops[0], ast.NotIn)
        and isinstance(node.comparators[0], ast.Tuple)
    ]
    elements = choices[0].elts if len(choices) == 1 else []
    names: list[object] = []
    for element in elements:
        if isinstance(element, ast.Constant):
            names.append(element.value)
        elif isinstance(element, ast.Name):
            names.append(vars(api_tools).get(element.id))
        elif isinstance(element, ast.Starred) and isinstance(element.value, ast.Name):
            value = vars(api_tools).get(element.value.id)
            names.extend(value if isinstance(value, Mapping) else [None])
        else:
            names.append(None)
    assert len(choices) == 1 and all(isinstance(n, str) for n in names), (
        "served_path_without_case"
    )
    return {str(name) for name in names}


def post_cases(
    client: Any, rows: dict[str, Any]
) -> dict[str, tuple[tuple[str, dict[str, Any]], ...]]:
    """One valid request for each POST path, and for each tool of ``/api/tools``."""
    place = {"place_key": "INVENTED-landmark-a", "mode": "walk", "cutoff": 5}
    made = client.post("/api/tools/make_area", json=place)
    assert made.status_code == 200, made.text
    area = made.json()["payload"]

    def first(table: str, column: str) -> str:
        return next(str(row[column]) for row in rows[table] if row[column])

    here = {"area_id": area["area_id"]}
    tools: dict[str, dict[str, Any]] = {
        "make_area": place,
        "resolve": {"text": "INVENTED-activity", "lang": "en", "kind": "activity"},
        POINT_KEY: here,
        "listed_near": {**here, "kind": "cafes"},
        "district_compare": {"districts": [first("district", "district_key")]},
        "night_lights": {
            **here,
            "month_key": first("pub_night_lights", "period")[:7],
        },
        "population_age_sex": {**here, "split": "none"},
        "venue_busyness": {"place_keys": ["INVENTED-venue-a"]},
        "imports_sheet": {"goods": "medical_equipment"},
        "hotel_sheet": {"indicator": "occupancy"},
        "licence_table": {"trade": "cafes"},
        "licence_changes": {"trade": "cafes"},
        "visits_sheet": {"kind": "health_centres"},
        "residents_sheet": {},
        "pay_sheet": {},
        "business_size_sheet": {},
        "transit_sheet": {},
    }
    assert set(tools) == admitted_tools(), "served_path_without_case"
    return {
        "/api/address-search/structured": (("/api/address-search/structured", QUERY),),
        "/api/areas/shapes": (("/api/areas/shapes", {"geometry": area["outline"]}),),
        "/api/playbooks/{playbook}": (("/api/playbooks/site_check", SITE),),
        "/api/tools/{tool}": tuple(
            (f"/api/tools/{key}", body) for key, body in sorted(tools.items())
        ),
    }
