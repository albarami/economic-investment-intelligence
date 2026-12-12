"""Process configuration; secrets are read at request time."""

from __future__ import annotations

import os


class ConfigError(Exception):
    """An invalid setting stops the start. The message names the variable."""

    def __init__(self, variable: str) -> None:
        super().__init__(variable)
        self.variable = variable


def read_esri_api_key() -> str | None:
    """Return ``ESRI_API_KEY`` from the process environment, or nothing."""
    value = os.environ.get("ESRI_API_KEY")
    if type(value) is not str or value == "":
        return None
    return value


def read_maptile_api_key() -> str | None:
    """Read the photorealistic key only in the serving process."""
    return os.environ.get("MAPTILE_API_KEY") or None


def map_setting(name: str) -> str:
    """Closed set of non-secret map settings; no independent settings store."""
    if name not in {
        "EII_IMAGERY_TILE_BASE",
        "EII_PHOTOREAL_TILE_BASE",
        "EII_PHOTOREAL_LIMIT",
        "EII_PHOTOREAL_PRICE_PER_THOUSAND",
    }:
        raise ValueError("unknown_map_setting")
    return os.environ.get(name, "")
