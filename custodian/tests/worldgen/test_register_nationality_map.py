"""Nationality words map, stay unsettled, or stay unpublished."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from custodian.tests.worldgen.invented_register import FRAME_CELLS
from custodian.tests.worldgen.month_support import (
    GROUPS,
    NATION_WORD,
    PUBLIC,
    commerce_company,
    default_word_rows,
    month_args,
    month_rows,
    template_rows,
    write_words,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.snapshot import write_december_month
from eii_custodian.worldgen.register.words import read_register_words


def _nation_rows(folder: Path):
    biz, _fc = template_rows(folder)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(folder, later=False, unresolved=0))
    rows[0] = commerce_company(biz, 1, cell=cell, establishment_nationality=NATION_WORD)
    rows[1] = commerce_company(
        biz, 2, cell=cell, establishment_nationality="SYN Month Nation Open"
    )
    rows[2] = commerce_company(
        biz, 3, cell=cell, establishment_nationality="SYN Month Nation Open"
    )
    rows[3] = commerce_company(biz, 4, cell=cell, establishment_nationality=None)
    rows[4] = commerce_company(biz, 5, cell=cell, establishment_nationality=None)
    rows[5] = commerce_company(biz, 6, cell=cell, establishment_nationality=None)
    return tuple(sorted(rows, key=lambda row: (row.source, row.key)))


def test_nationality_cases_are_counted_apart(tmp_path: Path) -> None:
    rows = _nation_rows(tmp_path)
    folder = tmp_path / "nation"
    folder.mkdir()
    args = list(month_args(folder, rows))
    extra = [
        *default_word_rows(),
        (
            "establishment_nationality",
            "biz_register",
            "SYN Month Nation Open",
            PUBLIC,
            "",
            "unsettled",
            "2026-12-01",
        ),
    ]
    args[2] = read_register_words(write_words(folder / "register_words.csv", extra))
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert result.report.verdict == "pass", result.report.text()
    assert result.finished is False
    assert result.counts["nationality_mapped"] == 55
    assert result.counts["nationality_unsettled"] == 2
    assert result.counts["nationality_none"] == 5
    written = {
        row["trade_name"]: row["establishment_nationality"]
        for row in csv.DictReader(
            (args[5] / "establishment.csv").open(encoding="utf-8")
        )
    }
    assert written["SYN Month Commerce 01"] == GROUPS[0]
    assert written["SYN Month Commerce 02"] == ""
    assert written["SYN Month Commerce 04"] == ""
    centre = written["SYN Month Centre 01"]
    assert centre == ""


def test_unknown_nationality_word_refuses(tmp_path: Path) -> None:
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    rows[0] = commerce_company(
        biz, 1, cell=cell, establishment_nationality="SYN Month Nation Unknown"
    )
    folder = tmp_path / "unknown-nation"
    folder.mkdir()
    args = month_args(
        folder, tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    )
    with pytest.raises(
        WorldRefusal, match=r"^unknown_register_word:establishment_nationality$"
    ):
        write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert not args[4].exists()
    assert not args[5].exists()


def test_mapped_nationality_outside_the_list_refuses(tmp_path: Path) -> None:
    rows = month_rows(tmp_path, later=False, unresolved=0)
    folder = tmp_path / "outside"
    folder.mkdir()
    args = list(month_args(folder, rows))
    planted = default_word_rows()
    planted[-1] = (
        "establishment_nationality",
        "biz_register",
        NATION_WORD,
        PUBLIC,
        "invented_group_outside",
        "mapped",
        "2026-12-01",
    )
    args[2] = read_register_words(write_words(folder / "register_words.csv", planted))
    with pytest.raises(WorldRefusal, match="nationality_not_in_list"):
        write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert not args[4].exists()
    assert not args[5].exists()
