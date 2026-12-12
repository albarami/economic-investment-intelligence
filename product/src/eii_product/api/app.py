"""FastAPI factory for tiles, address search and optional loaded Public playbooks."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from urllib.request import urlopen

from fastapi import FastAPI

from eii_product.api.address_search import AddressIndex, Search, address_router
from eii_product.api.answers import Gate, default_gate
from eii_product.api.gis_imagery import ReleasedImagery, imagery_router
from eii_product.api.live_address_search import (
    TransportFactory,
    offline_unset,
)
from eii_product.api.live_address_search import (
    build_router as build_live_address_router,
)
from eii_product.api.playbooks import build_router as build_playbook_router
from eii_product.api.tiles import build_router
from eii_product.assistant.catalogue.load import catalogue_directory, load_catalogue
from eii_product.assistant.catalogue.schema import Catalogue
from eii_product.config import read_esri_api_key
from eii_product.imagery_provider.address import live_transport
from eii_product.ledger.local import LocalLedger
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
) -> FastAPI:
    """Build the application, requiring a ledger when a store is supplied.

    Existing callers pass only the tile folder. The address route defaults to
    the config reader, offline unset and the live transport.
    """
    app = FastAPI(title="eii tile spike", docs_url=None, redoc_url=None)
    app.include_router(build_router(tile_dir))
    app.include_router(
        address_router(AddressIndex(None) if addresses is None else addresses)
    )
    app.include_router(imagery_router(imagery))
    app.include_router(
        build_live_address_router(key_reader, offline_reader, transport_factory, opener)
    )
    if store is not None:
        catalogue = load_catalogue(catalogue_directory())
        if not isinstance(catalogue, Catalogue):
            raise ValueError("catalogue_invalid")
        app.include_router(build_playbook_router(store, ledger, catalogue, gate=gate))
    return app
