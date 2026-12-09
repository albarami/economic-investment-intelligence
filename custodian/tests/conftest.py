"""Load the shared all-null capture-pin loader for custodian tests."""

from __future__ import annotations

import pytest
from capture_pin_null_loader import (
    apply_all_null_capture_pins,
    register_capture_pin_marker,
)


def pytest_configure(config: pytest.Config) -> None:
    """Register the opt-in marker wherever this folder's tests run."""
    register_capture_pin_marker(config)


@pytest.fixture(autouse=True)
def all_null_capture_pins(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the command loader on the all-null map unless the test opts in."""
    apply_all_null_capture_pins(request, monkeypatch)
