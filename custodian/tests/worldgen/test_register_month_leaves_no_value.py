"""Month reports, coverage and refusals hold no stand-in value."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest
from custodian.tests.worldgen.invented_register import STANDIN_FILES, stage_bundle
from custodian.tests.worldgen.month_support import (
    ACTIVITY,
    LICENCE_BIZ,
    LICENCE_FC,
    NATION_WORD,
    STATUS_ACTIVE,
    month_args,
    month_rows,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.snapshot import write_december_month

_TOKEN = r"(?<![0-9A-Za-z_-]){}(?![0-9A-Za-z_-])"


def _standin_tokens() -> frozenset[str]:
    tokens: set[str] = set()
    wanted = {
        "registration_number",
        "qfc_number",
        "name_en",
        "name_ar",
        "licence_status",
        "registration_status",
        "establishment_nationality",
        "registered_cell",
    }
    for path in STANDIN_FILES.values():
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                for field, value in row.items():
                    text = (value or "").strip()
                    if text and (field in wanted or text.startswith("SYN")):
                        tokens.add(text)
    return frozenset(tokens)


def _assert_clean(text: str, tokens: frozenset[str]) -> None:
    for token in tokens:
        pattern = re.compile(_TOKEN.format(re.escape(token)))
        assert pattern.search(text) is None, token


def test_month_outputs_hold_no_standin_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tokens = _standin_tokens() | {
        ACTIVITY,
        LICENCE_BIZ,
        LICENCE_FC,
        NATION_WORD,
        STATUS_ACTIVE,
    }
    planted = "SYN-PLANTED-KEY"
    probe = f"before {planted} after"
    assert re.search(_TOKEN.format(re.escape(planted)), probe)
    args = month_args(tmp_path)
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    captured = capsys.readouterr()
    assert str(result) == '{"finished":true,"verdict":"pass"}'
    assert "counts" not in repr(result)
    coverage = (args[5] / "coverage.json").read_text(encoding="utf-8")
    surfaces = (
        result.report.text(),
        str(result),
        repr(result),
        coverage,
        json.dumps(result.counts),
        captured.out,
        captured.err,
    )
    for text in surfaces:
        _assert_clean(text, tokens)
        assert planted not in text
        assert str(tmp_path) not in text
        for row in args[0].rows:
            assert re.search(_TOKEN.format(re.escape(row.key)), text) is None
            assert re.search(_TOKEN.format(re.escape(row.name)), text) is None


def test_month_refusals_hold_no_standin_value(tmp_path: Path) -> None:
    tokens = _standin_tokens()
    rows = month_rows(tmp_path, later=False, unresolved=0)
    folder = tmp_path / "refuse"
    folder.mkdir()
    args = list(month_args(folder, rows))
    args[5].mkdir()
    with pytest.raises(WorldRefusal) as caught:
        write_december_month(*args, seed="SYN-month-seed", interim=True)
    text = str(caught.value)
    assert text == "destination_exists"
    _assert_clean(text, tokens)
    bundle, _pin, _cells = stage_bundle(tmp_path / "bundle")
    assert str(bundle) not in text
