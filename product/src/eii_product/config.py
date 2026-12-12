"""Process configuration. This task reads one variable."""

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
