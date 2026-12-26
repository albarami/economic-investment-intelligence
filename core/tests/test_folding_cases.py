"""The shared folding table: Python writes the expected values."""

from __future__ import annotations

import json
from pathlib import Path

from eii_core.text import normalise

TABLE = Path(__file__).resolve().parent / "fixtures" / "folding-cases.json"


def test_every_folding_case_equals_normalise() -> None:
    cases = json.loads(TABLE.read_text(encoding="utf-8"))
    assert cases, "folding table is empty"
    names = [case["name"] for case in cases]
    assert "empty" in names
    assert "mixed" in names
    assert "taa-marbuta" in names
    for case in cases:
        assert case["expected"] == normalise(case["input"]), case["name"]
