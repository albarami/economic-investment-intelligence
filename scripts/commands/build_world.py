"""The world build command: it names what is missing and starts nothing yet."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from operations.world import CUSTODY, missing

from . import exits, table


def run(root: Path, args: Sequence[str]) -> int:
    """Print every missing condition. The environment is not handed to it."""
    if args:
        table.write_usage()
        return 2
    try:
        waits = missing(root)
    except Exception:
        return exits.finish(1, "build-world", "world_conditions_unreadable")
    for name in waits:
        print(f"WAITS build-world: {name}")
    # An empty list does not start a build either (OI-31).
    return exits.finish(1, "build-world", waits[0] if waits else CUSTODY)
