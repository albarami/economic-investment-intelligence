"""Compare sealed ACQ38 inventories without touching retained storage."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def _inventory(sealed: tuple[bytes, str]) -> dict[str, Any]:
    try:
        body, digest = sealed
        if hashlib.sha256(body).hexdigest() != digest:
            raise ValueError("parity_fingerprint_changed")
        value = json.loads(body)
    except (TypeError, ValueError, UnicodeError):
        raise ValueError("parity_fingerprint_changed") from None
    if (
        not isinstance(value, dict)
        or not {"keys", "raw", "files", "records"} <= value.keys()
    ):
        raise ValueError("parity_fingerprint_changed")
    return value


def verify_scope(
    original: tuple[bytes, str], merged: tuple[bytes, str], *, stage: str
) -> None:
    """Require exact source, bound-byte and fingerprint parity before admission."""
    if stage not in {"initial", "step_b"}:
        raise ValueError("parity_fingerprint_changed")
    before = _inventory(original)
    after = _inventory(merged)
    if before["keys"] != after["keys"]:
        raise ValueError("parity_inventory_changed")
    if before["raw"] != after["raw"]:
        raise ValueError("parity_source_changed")
    if before["files"] != after["files"]:
        raise ValueError("parity_bound_bytes_changed")
    if before != after:
        raise ValueError("parity_fingerprint_changed")
