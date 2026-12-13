"""FastAPI factory for tiles, address search and optional loaded Public playbooks."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from urllib.request import urlopen

from fastapi import FastAPI

from eii_product.api.address_search import AddressIndex, Search, address_router
from eii_product.api.answers import Gate, default_gate
from eii_product.api.gis_imagery import ReleasedImagery, imagery_router
from eii_product.api.health import HealthSource
from eii_product.api.health import build_router as build_health_router
from eii_product.api.layers import build_layer_router
from eii_product.api.live_address_search import (
    TransportFactory,
    offline_unset,
)
from eii_product.api.live_address_search import (
    build_router as build_live_address_router,
)
from eii_product.api.map_modes import build_router as build_map_router
from eii_product.api.playbooks import build_router as build_playbook_router
from eii_product.api.startup import ServingPolicy
from eii_product.api.tiles import build_router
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
    basemap_name: str | None = None,
    fc_setting_reader: Callable[[], str | None] = read_fc_register_file,
    fc_rows_reader: Callable[..., RegisterBundle | None] = read_fc_register_rows,
) -> FastAPI:
    """Build the application, requiring a ledger when a store is supplied.

    Existing callers pass only the tile folder. The address route defaults to
    the config reader, offline unset and the live transport. A named release
    or web folder requires the serving policy before any route is mounted. The
    financial centre register is read once here; an invalid value stops the start.
    """
    if store is not None and (release_dir is not None or web_dir is not None):
        if startup_policy is None:
            raise ConfigError("startup_policy_required")
        if release_dir is None:
            raise ConfigError("release_dir_required")
        startup_policy.require(store, release_dir)
    fc_setting = fc_setting_reader()
    if fc_setting is not None:
        try:
            fc_rows_reader(fc_setting)
        except RegisterRefusal as exc:
            if exc.reason == "read_refused":
                raise ConfigError("EII_FC_REGISTER_FILE") from None
            raise
    # Callers from the operations commands pass map-asset arguments. The count
    # path is served by the map-mode router below (its default is the photoreal
    # limit's own path) and the register setting by the start check above; the
    # other two arguments' routers are not on this base and are accepted and
    # not served here.
    del font_dir, basemap_name
    app = FastAPI(title="eii tile spike", docs_url=None, redoc_url=None)
    app.include_router(build_router(tile_dir))
    app.include_router(build_health_router(health_source))
    app.include_router(
        address_router(AddressIndex(None) if addresses is None else addresses)
    )
    app.include_router(imagery_router(imagery))
    app.include_router(
        build_live_address_router(key_reader, offline_reader, transport_factory, opener)
    )
    app.include_router(build_layer_router(fc_setting, fc_rows_reader))
    if store is not None:
        catalogue = load_catalogue(catalogue_directory())
        if not isinstance(catalogue, Catalogue):
            raise ValueError("catalogue_invalid")
        app.include_router(build_playbook_router(store, ledger, catalogue, gate=gate))
    app.include_router(
        build_map_router(
            key_reader,
            offline_reader,
            tile_opener if opener is urlopen else opener,
            COUNT_PATH if count_path is None else count_path,
        )
    )
    return app
