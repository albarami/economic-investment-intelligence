"""Companies without an activity text stay marked in the complete month."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from custodian.tests.worldgen.invented_register import FRAME_CELLS
from custodian.tests.worldgen.month_support import (
    centre_company,
    commerce_company,
    month_args,
    month_rows,
    template_rows,
)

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


def test_missing_activity_is_kept_marked_and_counted(tmp_path: Path) -> None:
    rows = _rows_without_activity(tmp_path)
    folder = tmp_path / "gap"
    folder.mkdir()
    args = month_args(folder, rows)
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert result.report.verdict == "pass", result.report.text()
    assert result.finished is True
    coverage = json.loads((args[5] / "coverage.json").read_text(encoding="utf-8"))
    assert coverage["months"][0]["status"] == "complete"
    names = {
        row["trade_name"]
        for row in csv.DictReader(
            (args[5] / "establishment.csv").open(encoding="utf-8")
        )
    }
    assert "SYN Month Commerce Silent" in names
    assert "SYN Month Commerce Quiet" in names
    assert "SYN Month Centre Silent" in names
    texts = {
        row["activity_text"]
        for row in csv.DictReader(
            (args[5] / "establishment_activity.csv").open(encoding="utf-8")
        )
    }
    assert "unknown" not in texts
    assert "" in texts
    with (args[5] / "establishment_activity.csv").open() as handle:
        activities = list(csv.DictReader(handle))
    missing = [row for row in activities if row["activity_basis"] == "not_published"]
    assert len(missing) == 3
    assert all(
        row["activity_text"] == row["activity_code"] == ""
        and row["is_primary"] == "true"
        for row in missing
    )
    assert result.counts["not_published_biz_register"] == 2
    assert result.counts["not_published_fc_register"] == 1
    silent = "companies whose register publishes no activity."
    told = "companies with an activity published by their register."
    assert [gap for gap in coverage["known_gaps"] if gap.endswith((silent, told))] == [
        f"{result.counts['register_biz_register']} biz_register {told}",
        f"2 biz_register {silent}",
        f"{result.counts['register_fc_register']} fc_register {told}",
        f"1 fc_register {silent}",
    ]


def test_missing_activity_finishes_without_interim(tmp_path: Path) -> None:
    rows = _rows_without_activity(tmp_path)
    folder = tmp_path / "refuse"
    folder.mkdir()
    args = month_args(folder, rows)
    result = write_december_month(*args, seed="SYN-month-seed", interim=False)
    assert result.finished and result.report.verdict == "pass"
    assert args[4].exists()
    assert args[5].exists()
