"""All-null command capture-pin loader unless a test carries the opt-in marker."""

from __future__ import annotations

import pytest


def register_capture_pin_marker(config: pytest.Config) -> None:
    """Register the opt-in marker for the test folder that loads this module."""
    config.addinivalue_line(
        "markers",
        "real_capture_pins: use the tracked capture-pin loader",
    )


def _null_map() -> dict[str, None]:
    from eii_custodian.publicdata.benchmarks.fetch import CAPTURE_BEFORE_SKIP

    return dict.fromkeys(CAPTURE_BEFORE_SKIP)


def null_capture_pin_map() -> dict[str, None]:
    """Return the all-null map shared with the command loader stand-in."""
    return _null_map()


def apply_all_null_capture_pins(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Patch the command loader to the all-null map unless the test opts in."""
    if request.node.get_closest_marker("real_capture_pins") is not None:
        return
    from commands import build_public

    monkeypatch.setattr(build_public, "load_capture_pins", _null_map)
