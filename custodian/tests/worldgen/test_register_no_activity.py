"""Companies without an activity text leave the month and are counted."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from custodian.tests.worldgen.invented_register import FRAME_CELLS
from custodian.tests.worldgen.month_support import (
    centre_company,
    commerce_company,
    month_args,
    month_rows,
    template_rows,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.snapshot import write_december_month


def _rows_without_activity(folder: Path):
    biz, fc = template_rows(folder)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(folder, later=False, unresolved=0))
    rows.append(
        commerce_company(
            biz, 61, cell=cell, activity=None, name="SYN Month Commerce Silent"
        )
    )
    rows.append(
        commerce_company(
            biz, 62, cell=cell, activity=None, name="SYN Month Commerce Quiet"
        )
    )
    rows.append(
        centre_company(fc, 3, cell=cell, activity=None, name="SYN Month Centre Silent")
    )
    return tuple(sorted(rows, key=lambda row: (row.source, row.key)))


def test_missing_activity_is_left_out_and_counted(tmp_path: Path) -> None:
    rows = _rows_without_activity(tmp_path)
    folder = tmp_path / "gap"
    folder.mkdir()
    args = month_args(folder, rows)
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert result.report.verdict == "pass", result.report.text()
    assert result.finished is False
    coverage = json.loads((args[5] / "coverage.json").read_text(encoding="utf-8"))
    assert coverage["months"][0]["status"] == "incomplete"
    names = {
        row["trade_name"]
        for row in csv.DictReader(
            (args[5] / "establishment.csv").open(encoding="utf-8")
        )
    }
    assert "SYN Month Commerce Silent" not in names
    assert "SYN Month Commerce Quiet" not in names
    assert "SYN Month Centre Silent" not in names
    texts = {
        row["activity_text"]
        for row in csv.DictReader(
            (args[5] / "establishment_activity.csv").open(encoding="utf-8")
        )
    }
    assert "unknown" not in texts
    assert result.counts["left_out_biz_register"] == 2
    assert result.counts["left_out_fc_register"] == 1
    gaps = " ".join(coverage["known_gaps"])
    assert "2" in gaps
    assert "1" in gaps


def test_unfinished_month_refuses_without_interim(tmp_path: Path) -> None:
    rows = _rows_without_activity(tmp_path)
    folder = tmp_path / "refuse"
    folder.mkdir()
    args = month_args(folder, rows)
    with pytest.raises(WorldRefusal, match="register_month_unfinished"):
        write_december_month(*args, seed="SYN-month-seed", interim=False)
    assert not args[4].exists()
    assert not args[5].exists()
