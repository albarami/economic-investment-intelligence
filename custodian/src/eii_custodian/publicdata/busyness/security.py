"""One final guard for persisted projections and command diagnostics."""

from __future__ import annotations

import json
from collections.abc import Mapping


def assert_clean(
    environ: Mapping[str, str], value: object, *, ordinary_nonempty: bool = False
) -> None:
    """Reject secret values or a keyed address without echoing the rejected text."""
    from eii_custodian.publicdata.busyness.keys import credential_bytes

    text = json.dumps(value, sort_keys=True)
    if (
        any(
            secret in text
            for secret in credential_bytes(environ, ordinary_nonempty=ordinary_nonempty)
        )
        or "api_key_private=" in text
        or "api_key_public=" in text
    ):
        raise ValueError(
            "busy_besttime https://besttime.app/api/v1/forecasts secret_in_output"
        )
