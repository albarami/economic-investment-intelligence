"""Keep the values of one release out of the later memory clean-ups of the process.

A serving process holds the values of its one immutable release until it ends.
Python's full memory clean-up visits every object that it tracks and stops every
request while it does. ``settle`` takes what is held now out of those visits. A
process that does not serve one release for its whole life never asks for it.
"""

from __future__ import annotations

import gc

_serving = False


def serve_for_life() -> None:
    """Say once, before the application is made, that this process only serves."""
    global _serving
    _serving = True


def settle() -> None:
    """After a value is made that stays until the end of the process."""
    if _serving:
        gc.freeze()
