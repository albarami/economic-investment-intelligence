"""FastAPI factory for tiles, address search and optional loaded Public playbooks."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any, Literal
from urllib.request import urlopen

from fastapi import FastAPI

from eii_product.api.address_search import (
    AddressIndex,
    Search,
    address_router,
    mounted_addresses,
)
from eii_product.api.answers import Gate, default_gate
from eii_product.api.area_context import (
    AreaContextFactory,
    ReadOnce,
    RoutingSource,
    kept_areas,
)
from eii_product.api.building_heights import (
    ReleasedBuildingHeights,
    building_heights_router,
)
from eii_product.api.edition import EditionApp, edition
from eii_product.api.frontend import build_router as build_frontend_router
from eii_product.api.gis_imagery import ReleasedImagery, imagery_router
from eii_product.api.health import HealthSource
from eii_product.api.health import build_router as build_health_router
from eii_product.api.layers import build_layer_router, pack_layer
from eii_product.api.live_address_search import (
    TransportFactory,
    offline_unset,
)
from eii_product.api.live_address_search import (
    build_router as build_live_address_router,
)
from eii_product.api.map_modes import build_router as build_map_router
from eii_product.api.playbooks import build_router as build_playbook_router
from eii_product.api.public_layers import (
    PUBLIC_LAYER_KEYS,
    public_point_snapshot,
    read_layer,
)
from eii_product.api.release import MountedRelease, build_release_router
from eii_product.api.session_store import SESSION_CAP, SessionShapes, SessionStore
from eii_product.api.shapes import build_router as build_shapes_router
from eii_product.api.shapes import kept_land
from eii_product.api.startup import ServingPolicy
from eii_product.api.tiles import build_router
from eii_product.api.tools import build_tools_router
from eii_product.assistant.catalogue.load import catalogue_directory, load_catalogue
from eii_product.assistant.catalogue.schema import Catalogue
from eii_product.config import ConfigError, read_esri_api_key, read_fc_register_file
from eii_product.imagery_provider.address import live_transport
from eii_product.ledger.local import LocalLedger
from eii_product.photoreal_tiles.limit import COUNT_PATH
from eii_product.photoreal_tiles.proxy import tile_opener
from eii_product.register_file import (
    RegisterBundle,
    RegisterRefusal,
    read_fc_register_rows,
)
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.make_area import ArgumentError, make_area
from eii_product.tools.public_context_tools import read


def listed_fc_register_sha256(store: ReleaseStore | None) -> str | None:
    """The register file's hash the loaded release lists, through its fixed read.

    The loader repeats the value on every row. No store, no listed value or
    two disagreeing stored values list nothing.
    """
    if store is None:
        return None
    values = {
        row["fc_register_sha256"] for row in read(store, "release_fc_register_sha256")
    }
    if len(values) != 1:
        return None
    value = values.pop()
    return value if type(value) is str else None


def create_app(
    tile_dir: Path,
    *,
    addresses: Search | None = None,
    imagery: ReleasedImagery | None = None,
    store: ReleaseStore | None = None,
    ledger: LocalLedger | None = None,
    gate: Gate = default_gate,
    key_reader: Callable[[], str | None] = read_esri_api_key,
    offline_reader: Callable[[], bool] = offline_unset,
    transport_factory: TransportFactory = live_transport,
    opener: Callable[..., object] = urlopen,
    release_dir: Path | None = None,
    web_dir: Path | None = None,
    startup_policy: ServingPolicy | None = None,
    health_source: HealthSource | None = None,
    count_path: Path | None = None,
    font_dir: Path | None = None,
    basemap_name: Literal["basemap.pmtiles"] | None = None,
    fc_setting_reader: Callable[[], str | None] = read_fc_register_file,
    fc_rows_reader: Callable[..., RegisterBundle | None] = read_fc_register_rows,
    fc_listed_reader: Callable[
        [ReleaseStore | None], str | None
    ] = listed_fc_register_sha256,
    session_cap: int = SESSION_CAP,
    routing: RoutingSource | None = None,
    heights: ReleasedBuildingHeights | None = None,
) -> FastAPI:
    """Build the application, requiring a ledger when a store is supplied.

    Existing callers pass only the tile folder. The address route defaults to
    the config reader, offline unset and the live transport. A named release
    or web folder requires the serving policy before any route is mounted. The
    financial centre register is checked against the release-listed hash;
    an invalid value stops the start.
    """
    if store is not None and (release_dir is not None or web_dir is not None):
        if startup_policy is None:
            raise ConfigError("startup_policy_required")
        if release_dir is None:
            raise ConfigError("release_dir_required")
        startup_policy.require(store, release_dir)
    if basemap_name not in (None, "basemap.pmtiles"):
        raise ConfigError("basemap_name")
    if routing is not None and not isinstance(routing, RoutingSource):
        raise ConfigError("routing_tiles")
    fc_setting = fc_setting_reader()
    fc_reader = fc_rows_reader
    if fc_setting is not None:
        fc_reader = partial(fc_rows_reader, listed_sha256=fc_listed_reader(store))
        try:
            fc_reader(fc_setting)
        except RegisterRefusal as exc:
            if exc.reason == "read_refused":
                raise ConfigError("EII_FC_REGISTER_FILE") from None
            raise
    sessions = SessionStore(session_cap)
    app = EditionApp(title="eii tile spike", docs_url=None, redoc_url=None)
    app.state.sessions = sessions
    mount = (
        MountedRelease(store, release_dir, basemap_name=basemap_name)
        if store is not None and release_dir is not None
        else None
    )
    app.state.release_mount = mount
    if mount is not None:
        # An ended session takes its Facts and its chains with it (decision 0273).
        sessions.forget = mount.forget_session
        if web_dir is not None and web_dir.is_dir():
            app.edition = edition(mount.store.release_id, web_dir)
        # The index of the two large tables is made beside the requests, from
        # the start of the process; the end of the process ends its making.
        mount.plot_index.start()
        app.router.add_event_handler("shutdown", mount.plot_index.stop)
    if heights is None and mount is not None:
        # The checked release's own pinned heights (S3-T16), or none.
        heights = mount.heights
    app.include_router(build_release_router(mount))
    land = kept_land(store)
    # Catalogue-only construction probes have no serving-store identity.
    app.state.area_contexts = (
        AreaContextFactory(
            store.release_id,
            routing,
            point_snapshot=ReadOnce(lambda: public_point_snapshot(store)),
            land=land,
            hosting_off=frozenset()
            if startup_policy is None
            else startup_policy.hosting_off(),
            # Without a mounted release nothing is kept (decision 0230).
            kept=None if mount is None else kept_areas(store),
        )
        if store is not None and hasattr(store, "release_id")
        else None
    )
    app.include_router(build_shapes_router(store, sessions, land))
    app.include_router(build_router(tile_dir))
    app.include_router(build_health_router(health_source))
    if mount is not None:
        addresses = mounted_addresses(mount.store, mount.rows["source_registry"])
    app.include_router(
        address_router(AddressIndex(None) if addresses is None else addresses)
    )
    app.include_router(imagery_router(imagery))
    app.include_router(building_heights_router(heights))
    app.include_router(
        build_live_address_router(key_reader, offline_reader, transport_factory, opener)
    )
    readers = None
    area_reader = None
    kept_layers = None
    if store is not None and app.state.area_contexts is not None:

        def mounted_layer(key: str, month: str | None) -> dict[str, Any]:
            body = read_layer(store, key, month)
            return mount.layer(body) if mount is not None else body

        def permits(
            month: str | None, area_id: str, shapes: SessionShapes
        ) -> dict[str, Any]:
            # Only registered drawings have an opaque ID. A pin ID embeds coordinates.
            if "/polygon/" not in area_id:
                raise ArgumentError("INVALID_ARGUMENT")
            context = app.state.area_contexts.for_session(shapes)
            result = make_area(store, {"area_id": area_id}, context)
            if result.payload is None:
                raise ArgumentError("INVALID_ARGUMENT")
            body = read_layer(
                store, "construction_pipeline", month, area=result.payload
            )
            if mount is None:
                return body
            # Its estimates are kept only while the session is live.
            live = app.state.sessions.while_live
            return mount.layer(body, seat=shapes.seat, live=live)

        def packed_layer(key: str) -> bytes:
            return pack_layer(mounted_layer(key, None))

        area_reader = permits
        readers = {key: partial(mounted_layer, key) for key in PUBLIC_LAYER_KEYS}
        if mount is not None:
            # Each finished layer is made at its first request (decision 0226).
            kept_layers = {
                key: ReadOnce(partial(packed_layer, key)) for key in PUBLIC_LAYER_KEYS
            }
    app.include_router(
        build_layer_router(
            fc_setting,
            fc_reader,
            public_readers=readers,
            area_reader=area_reader,
            kept_layers=kept_layers,
        )
    )
    if store is not None:
        catalogue = load_catalogue(catalogue_directory())
        if not isinstance(catalogue, Catalogue):
            raise ValueError("catalogue_invalid")
        app.include_router(
            build_playbook_router(
                store,
                ledger,
                catalogue,
                gate=gate,
                area_contexts=app.state.area_contexts,
                mount=mount,
                writer=None if startup_policy is None else startup_policy.candidate,
            )
        )
        if app.state.area_contexts is not None and ledger is not None:
            app.include_router(
                build_tools_router(
                    store, ledger, sessions, app.state.area_contexts, mount=mount
                )
            )
    app.include_router(
        build_map_router(
            key_reader,
            offline_reader,
            tile_opener if opener is urlopen else opener,
            COUNT_PATH if count_path is None else count_path,
        )
    )
    app.include_router(build_frontend_router(web_dir, font_dir))
    return app
