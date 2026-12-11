"""Process configuration. This task reads one variable."""

from __future__ import annotations

import os


def read_esri_api_key() -> str | None:
    """Return ``ESRI_API_KEY`` from the process environment, or nothing."""
    value = os.environ.get("ESRI_API_KEY")
    if type(value) is not str or value == "":
        return None
    return value
