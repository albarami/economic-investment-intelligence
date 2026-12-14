"""Load the shared all-null capture-pin loader for scripts tests."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from capture_pin_null_loader import (
    apply_all_null_capture_pins,
    register_capture_pin_marker,
)

_ROOT_CONFTEST = Path(__file__).resolve().parents[2] / "conftest.py"


def _load_root_profile() -> None:
    """Register the root Hypothesis profile when this file is imported as `conftest`.

    `scripts/tests` is on the pytest pythonpath, so `-p conftest` loads this
    module instead of the repository root conftest. The profile has to exist
    before the Hypothesis plugin reads `--hypothesis-profile`.
    """
    spec = importlib.util.spec_from_file_location("eii_root_conftest", _ROOT_CONFTEST)
    if spec is None or spec.loader is None:
        raise ImportError("root conftest missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)


_load_root_profile()


def pytest_configure(config: pytest.Config) -> None:
    """Register the opt-in marker wherever this folder's tests run."""
    register_capture_pin_marker(config)


@pytest.fixture(autouse=True)
def all_null_capture_pins(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the command loader on the all-null map unless the test opts in."""
    apply_all_null_capture_pins(request, monkeypatch)
