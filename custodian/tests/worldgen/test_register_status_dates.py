"""Statuses go through the words; licence dates stay as published."""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.worldgen.invented_register import (
    FRAME_CELLS,
    write_activity_map,
)
from custodian.tests.worldgen.month_support import (
    LICENCE_BIZ,
    PUBLIC,
    centre_company,
    commerce_company,
    default_word_rows,
    month_args,
    month_rows,
    template_rows,
    write_words,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.reader import read_registers
from eii_custodian.worldgen.register.snapshot import write_december_month
from eii_custodian.worldgen.register.words import read_register_words


def _establishments(destination: Path) -> dict[str, dict[str, str]]:
    return {
        row["trade_name"]: row
        for row in csv.DictReader(
            (destination / "establishment.csv").open(encoding="utf-8")
        )
    }


def _legal(destination: Path) -> dict[str, dict[str, str]]:
    establishments = list(
        csv.DictReader((destination / "establishment.csv").open(encoding="utf-8"))
    )
    legal = {
        row["legal_entity_id"]: row
        for row in csv.DictReader(
            (destination / "legal_entity.csv").open(encoding="utf-8")
        )
    }
    return {row["trade_name"]: legal[row["legal_entity_id"]] for row in establishments}


def test_reader_carries_published_status_dates_and_nationality(tmp_path: Path) -> None:
    from custodian.tests.worldgen.invented_register import loaded_bundle

    loaded, bundle, pin, cells = loaded_bundle(tmp_path)
    result = read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    by_key = {
        row["registration_number"]: row for row in loaded.tables["pub_register_company"]
    }
    mapped = next(
        row
        for row in result.rows
        if row.source == "biz_register" and row.licence_issue_date
    )
    published = by_key[mapped.key]
    assert mapped.licence_status == published["licence_status"]
    assert mapped.licence_issue_date == published["licence_issue_date"]
    assert mapped.licence_expiry_date == published["licence_expiry_date"]
    assert mapped.establishment_nationality == published["establishment_nationality"]
    assert mapped.registration_status is None
    centre = next(row for row in result.rows if row.source == "fc_register")
    centre_published = by_key[centre.key]
    assert centre.licence_status == centre_published["licence_status"]
    assert centre.licence_issue_date is None
    assert centre.establishment_nationality is None


def test_status_words_and_empty_status(tmp_path: Path) -> None:
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    rows[0] = commerce_company(biz, 1, cell=cell, licence_status=LICENCE_BIZ)
    rows[1] = commerce_company(
        biz, 2, cell=cell, licence_status="SYN Month Licence Closed"
    )
    rows[2] = commerce_company(biz, 3, cell=cell, licence_status=None)
    rows[3] = commerce_company(
        biz, 4, cell=cell, registration_status="SYN Month Status Closed"
    )
    folder = tmp_path / "status"
    folder.mkdir()
    args = list(
        month_args(folder, tuple(sorted(rows, key=lambda row: (row.source, row.key))))
    )
    extra = [
        *default_word_rows(),
        (
            "licence_status",
            "biz_register",
            "SYN Month Licence Closed",
            PUBLIC,
            "",
            "no_value",
            "2026-12-01",
        ),
        (
            "registration_status",
            "biz_register",
            "SYN Month Status Closed",
            PUBLIC,
            "cancelled",
            "mapped",
            "2026-12-01",
        ),
    ]
    args[2] = read_register_words(write_words(folder / "register_words.csv", extra))
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert result.report.verdict == "pass", result.report.text()
    written = _establishments(args[5])
    legal = _legal(args[5])
    assert written["SYN Month Commerce 01"]["licence_status"] == "active"
    assert written["SYN Month Commerce 02"]["licence_status"] == ""
    assert written["SYN Month Commerce 03"]["licence_status"] == ""
    assert legal["SYN Month Commerce 01"]["registration_status"] == "active"
    assert legal["SYN Month Commerce 04"]["registration_status"] == "cancelled"
    assert result.counts["no_value_licence_status_biz_register"] == 1
    assert result.counts["not_shown_licence_status_biz_register"] == 1
    assert result.counts["no_value_licence_status_fc_register"] == 0


def test_unknown_status_word_refuses(tmp_path: Path) -> None:
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    rows[0] = commerce_company(
        biz, 1, cell=cell, licence_status="SYN Month Licence Unknown"
    )
    folder = tmp_path / "unknown"
    folder.mkdir()
    args = month_args(
        folder, tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    )
    with pytest.raises(WorldRefusal, match=r"^unknown_register_word:licence_status$"):
        write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert not args[4].exists()
    assert not args[5].exists()


def test_licence_dates_stay_as_published(tmp_path: Path) -> None:
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    rows[0] = commerce_company(
        biz,
        1,
        cell=cell,
        licence_issue_date="2024-01-15",
        licence_expiry_date=None,
    )
    rows[1] = commerce_company(
        biz,
        2,
        cell=cell,
        licence_issue_date=None,
        licence_expiry_date="2024-06-01",
    )
    rows[2] = commerce_company(
        biz,
        3,
        cell=cell,
        licence_issue_date="2025-06-01",
        licence_expiry_date="2025-01-01",
    )
    rows[3] = commerce_company(
        biz,
        4,
        cell=cell,
        licence_issue_date="2020-01-01",
        licence_expiry_date="2020-12-31",
    )
    folder = tmp_path / "dates"
    folder.mkdir()
    args = month_args(
        folder, tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    )
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert result.report.verdict == "pass", result.report.text()
    written = _establishments(args[5])
    assert written["SYN Month Commerce 01"]["licence_valid_from"] == "2024-01-15"
    assert written["SYN Month Commerce 01"]["licence_valid_to"] == ""
    assert written["SYN Month Commerce 02"]["licence_valid_from"] == ""
    assert written["SYN Month Commerce 02"]["licence_valid_to"] == "2024-06-01"
    assert written["SYN Month Commerce 03"]["licence_valid_from"] == "2025-06-01"
    assert written["SYN Month Commerce 03"]["licence_valid_to"] == "2025-01-01"
    assert written["SYN Month Commerce 04"]["licence_valid_to"] == "2020-12-31"
    names = set(written)
    assert "SYN Month Commerce 04" in names


def test_registration_dates_do_not_fill_licence_dates(tmp_path: Path) -> None:
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    rows[0] = commerce_company(
        biz,
        1,
        cell=cell,
        licence_issue_date=None,
        licence_expiry_date=None,
    )
    folder = tmp_path / "apart"
    folder.mkdir()
    args = month_args(
        folder, tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    )
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert result.report.verdict == "pass", result.report.text()
    written = _establishments(args[5])
    assert written["SYN Month Commerce 01"]["licence_valid_from"] == ""
    assert written["SYN Month Commerce 01"]["licence_valid_to"] == ""
    assert written["SYN Month Commerce 01"]["as_of_date"] == "2025-12-31"


def test_same_word_maps_apart_by_register(tmp_path: Path) -> None:
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    shared = "SYN Month Shared Status"
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    rows[0] = commerce_company(biz, 1, cell=cell, licence_status=shared)
    centre = next(row for row in rows if row.source == "fc_register")
    rows[rows.index(centre)] = replace(centre, licence_status=shared)
    folder = tmp_path / "apart-words"
    folder.mkdir()
    args = list(
        month_args(folder, tuple(sorted(rows, key=lambda row: (row.source, row.key))))
    )
    extra = [
        *default_word_rows(),
        (
            "licence_status",
            "biz_register",
            shared,
            PUBLIC,
            "suspended",
            "mapped",
            "2026-12-01",
        ),
        (
            "licence_status",
            "fc_register",
            shared,
            PUBLIC,
            "cancelled",
            "mapped",
            "2026-12-01",
        ),
    ]
    args[2] = read_register_words(write_words(folder / "register_words.csv", extra))
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert result.report.verdict == "pass", result.report.text()
    written = _establishments(args[5])
    assert written["SYN Month Commerce 01"]["licence_status"] == "suspended"
    assert written[centre.name]["licence_status"] == "cancelled"


def _written_month(folder: Path, rows, extra=()):
    folder.mkdir()
    ordered = tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    args = list(month_args(folder, ordered))
    words = write_words(folder / "register_words.csv", [*default_word_rows(), *extra])
    args[2] = read_register_words(words)
    result = write_december_month(*args, seed="SYN-month-seed", interim=True)
    return result, args[5]


def test_both_groups_without_a_value_stay_in_the_address_base(tmp_path: Path) -> None:
    """43 active, 4 not shown and 3 without a value: 49 of 50 addresses is 0.98."""
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    closed = "SYN Month Licence Closed"
    licence = {**dict.fromkeys(range(44, 48)), **dict.fromkeys(range(48, 51), closed)}
    rows = [
        commerce_company(
            biz,
            index,
            cell=None if index == 1 else cell,
            licence_status=licence.get(index, LICENCE_BIZ),
        )
        for index in range(1, 51)
    ]
    word = ("licence_status", "biz_register", closed, PUBLIC, "", "no_value")
    result, month = _written_month(
        tmp_path / "base", rows, extra=[(*word, "2026-12-01")]
    )
    assert result.report.verdict == "pass", result.report.text()
    gaps = json.loads((month / "coverage.json").read_text(encoding="utf-8"))
    base = [line for line in gaps["known_gaps"] if "DAT-24 base" in line]
    assert base == [
        "3 biz_register companies in the DAT-24 base, licence word without a value.",
        "4 biz_register companies in the DAT-24 base, no licence status shown.",
    ]


def test_a_lapsed_registration_is_no_closure(tmp_path: Path) -> None:
    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    lapsed = "SYN Month Status Lapsed"
    rows[0] = commerce_company(
        biz,
        1,
        cell=cell,
        registration_status=lapsed,
        licence_expiry_date="2024-01-31",
    )
    word = ("registration_status", "biz_register", lapsed, PUBLIC, "", "no_value")
    result, month = _written_month(
        tmp_path / "lapsed", rows, extra=[(*word, "2026-12-01")]
    )
    assert result.report.verdict == "pass", result.report.text()
    assert _legal(month)["SYN Month Commerce 01"]["registration_status"] == ""
    assert _establishments(month)["SYN Month Commerce 01"]["licence_status"] == "active"
    assert result.counts["in_month"] == len(rows)
    assert result.counts["no_value_registration_status_biz_register"] == 1


def test_the_centre_publishes_no_licence_date(tmp_path: Path) -> None:
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    _biz, fc = template_rows(tmp_path / "again")
    rows.append(centre_company(fc, 3, cell=next(iter(FRAME_CELLS))))
    result, month = _written_month(tmp_path / "centre", rows)
    assert result.report.verdict == "pass", result.report.text()
    gaps = json.loads((month / "coverage.json").read_text(encoding="utf-8"))
    centre = [line for line in gaps["known_gaps"] if "fc_register" in line]
    assert centre == [
        "3 fc_register companies with an activity published by their register.",
        "3 fc_register companies, first licence date: not published there.",
        "3 fc_register companies, second licence date: not published there.",
    ]
    assert not any("open-ended" in line for line in gaps["known_gaps"])


def test_the_number_lists_are_written_nowhere(tmp_path: Path) -> None:
    rows = month_rows(tmp_path, later=False, unresolved=0)
    result, month = _written_month(tmp_path / "lists", rows)
    assert result.report.verdict == "pass", result.report.text()
    assert sorted(path.name for path in month.parent.iterdir()) == [
        "cells.csv",
        "month",
        "register_words.csv",
        "scratch",
    ]
