"""Make the hand-made bundle helpers importable to the tests in this directory."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _clear_suite_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The suite never reads a nationality list inherited from the parent process."""
    monkeypatch.delenv("EII_NATIONALITY_GROUPS_FILE", raising=False)
