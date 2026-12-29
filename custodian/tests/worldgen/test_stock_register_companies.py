"""ROW- keys can employ; four sorts of company employ nobody."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_worldgen_register import read
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record

from eii_custodian.worldgen.calibration.values import CompanyCell, WorkforceCell
from eii_custodian.worldgen.employment.stock import (
    build_december_stock,
    select_employers,
)


def test_row_key_company_employs_and_key_is_letter_for_letter(tmp_path: Path) -> None:
    args = list(stock_inputs(tmp_path))
    row_company = next(row for row in args[0].rows if row.key.startswith("ROW-"))
    args[0] = replace(args[0], rows=(row_company,))
    args[1] = replace(
        args[1],
        workforce=(replace(args[1].workforce[0], employees=1, activity="A"),),
        sections=("A",),
    )
    result = build_december_stock(
        *args,
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    assert len(result.stock) == 1
    assert result.stock[0]["registration_number"] == row_company.key
    assert row_company.key in {row["registration_number"] for row in result.stock}


def test_four_sorts_of_company_employ_nobody(tmp_path: Path) -> None:
    registers = read(tmp_path)
    active, counts = select_employers(registers, Decimal(0), "SYN-seed")
    employed_keys = {row.key for row in active}
    centre = [row for row in registers.rows if row.source == "fc_register"]
    later = [row for row in registers.rows if not row.eligible]
    assert centre
    assert later
    assert all(row.key not in employed_keys for row in centre)
    assert all(row.key not in employed_keys for row in later)
    unmapped_biz = [
        row
        for row in registers.rows
        if row.source == "biz_register" and row.section is None
    ]
    assert unmapped_biz
    assert all(row.key in employed_keys for row in unmapped_biz)
    dormant, dormant_counts = select_employers(registers, Decimal(1), "SYN-seed")
    assert dormant == ()
    assert dormant_counts["drawn_dormant"] == 11
    result = build_december_stock(
        *stock_inputs(tmp_path / "built"),
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(stock_inputs(tmp_path / "built")[1]),
    )
    stock_keys = {row["registration_number"] for row in result.stock}
    assert all(row.key not in stock_keys for row in centre)
    assert all(row.key not in stock_keys for row in later)
    unmapped_keys = {
        row.key
        for row in registers.rows
        if row.source == "biz_register" and row.section is None
    }
    assert unmapped_keys
    assert stock_keys.isdisjoint(unmapped_keys)
    assert counts["financial_centre_without_jobs"] == 2


def _one_section_table(table):
    return replace(
        table,
        companies=(CompanyCell("A", "national", "s01_09", 1, 1),),
        workforce=(WorkforceCell("1", "A", "s01_09", 1, Decimal(14), 1),),
        sections=("A",),
    )


def test_unmapped_company_employs_nobody_beside_one_section_demand(
    tmp_path: Path,
) -> None:
    args = list(stock_inputs(tmp_path))
    mapped = next(
        row
        for row in args[0].rows
        if row.source == "biz_register" and row.section == "A" and row.eligible
    )
    unmapped = next(
        row
        for row in args[0].rows
        if row.source == "biz_register" and row.section is None and row.eligible
    )
    table = _one_section_table(args[1])
    args[0] = replace(args[0], rows=(mapped, unmapped))
    args[1] = table
    result = build_december_stock(
        *args,
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    # Hand-worked: one worker in section A; the company without a section takes none.
    assert len(result.stock) == 1
    assert {row["registration_number"] for row in result.stock} == {mapped.key}
    assert unmapped.key not in {row["registration_number"] for row in result.stock}

    apart = list(stock_inputs(tmp_path / "apart"))
    apart[0] = replace(apart[0], rows=(unmapped,))
    apart[1] = table
    with pytest.raises(ValueError, match="no_company_for_activity"):
        build_december_stock(
            *apart,
            seed="SYN-seed",
            destination=tmp_path / "apart-out",
            input_record=stock_record(apart[1]),
        )
