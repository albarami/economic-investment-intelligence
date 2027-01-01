"""Every stock row carries the exact key of its own register establishment."""

import csv
import inspect
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.stock_register_keys import stock_register_keys
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from custodian.tests.test_worldgen_stock_survivors_seam import (
    folder_keys,
    rewrite_table,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import (
    build_december_stock,
    read_december_stock,
    validate_stock,
)

ROW_ONE = "ROW-aaaaaaaaaaaaaaaaaaaa"
ROW_TWO = "ROW-bbbbbbbbbbbbbbbbbbbb"
ESTABLISHMENT_ONE = "SYN-E-7MQE8B"
ESTABLISHMENT_TWO = "SYN-E-8MQE9C"


def _row(person: str, establishment: str, registration: str) -> dict[str, str]:
    return {
        "person_id": person,
        "registration_number": registration,
        "establishment_id": establishment,
        "occupation_group": "1",
        "employer_sector": "private",
        "worksite_basis": "unknown",
        "gender": "",
        "nationality_group": "syn_a",
    }


def _pair_map() -> dict[str, str]:
    return {ESTABLISHMENT_ONE: ROW_ONE, ESTABLISHMENT_TWO: ROW_TWO}


def test_registration_other_company_when_two_rows_are_exchanged() -> None:
    rows = (
        _row("SYN-P-7WVJ2T3C", ESTABLISHMENT_ONE, ROW_TWO),
        _row("SYN-P-8WVJ2T3D", ESTABLISHMENT_TWO, ROW_ONE),
    )
    with pytest.raises(WorldRefusal) as caught:
        validate_stock(rows, _pair_map())
    assert str(caught.value) == "registration_other_company"
    assert ROW_ONE not in str(caught.value) and ROW_TWO not in str(caught.value)


def test_registration_other_company_on_last_record() -> None:
    rows = (
        _row("SYN-P-7WVJ2T3C", ESTABLISHMENT_ONE, ROW_ONE),
        _row("SYN-P-8WVJ2T3D", ESTABLISHMENT_TWO, ROW_ONE),
    )
    with pytest.raises(WorldRefusal) as caught:
        validate_stock(rows, _pair_map())
    assert str(caught.value) == "registration_other_company"
    assert ESTABLISHMENT_TWO not in str(caught.value)


def test_registration_unknown_when_row_key_case_changes() -> None:
    changed = "ROW-A" + ROW_ONE[5:]
    row = _row("SYN-P-7WVJ2T3C", ESTABLISHMENT_ONE, changed)
    with pytest.raises(WorldRefusal) as caught:
        validate_stock((row,), _pair_map())
    assert str(caught.value) == "registration_unknown"
    assert changed not in str(caught.value)


def test_wider_register_month_map_checks_pairs_not_eligibility() -> None:
    register_keys = {
        ESTABLISHMENT_ONE: ROW_ONE,
        ESTABLISHMENT_TWO: ROW_TWO,
    }
    row = _row("SYN-P-7WVJ2T3C", ESTABLISHMENT_ONE, ROW_ONE)
    validate_stock((row,), register_keys)


def test_read_back_rejects_changed_key_after_hashes_are_made_again(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "out"
    args = stock_inputs(tmp_path)
    build_december_stock(
        *args, seed="SYN-seed", destination=folder, input_record=stock_record(args[1])
    )
    register_keys = stock_register_keys(args[0], "SYN-seed")
    assert len(set(register_keys.values())) > 1
    rows = list(csv.reader((folder / "december_stock.csv").read_text().splitlines()))
    header = rows[0]
    establishment = header.index("establishment_id")
    registration = header.index("registration_number")
    other = next(
        key
        for establishment_id, key in register_keys.items()
        if establishment_id != rows[-1][establishment]
    )
    rows[-1][registration] = other
    rows = [header, *sorted(rows[1:])]
    rewrite_table(folder, "december_stock.csv", rows)
    with pytest.raises(WorldRefusal) as caught:
        read_december_stock(folder, register_keys, input_record=stock_record(args[1]))
    assert str(caught.value) == "registration_other_company"
    assert other not in str(caught.value)


@pytest.mark.parametrize("function", [validate_stock, read_december_stock])
def test_register_keys_has_no_default(function: Any) -> None:
    parameters = tuple(inspect.signature(function).parameters.values())
    assert len(parameters) > 1
    assert parameters[1].default is inspect.Parameter.empty


def test_t8_register_map_ignores_stock_bytes_and_excludes_header(
    tmp_path: Path,
) -> None:
    args = stock_inputs(tmp_path)
    folder = tmp_path / "out"
    build_december_stock(
        *args, seed="SYN", destination=folder, input_record=stock_record(args[1])
    )
    expected = stock_register_keys(args[0], "SYN")
    assert len(expected) == len(args[0].rows)
    assert "establishment_id" not in expected
    assert "registration_number" not in expected.values()
    (folder / "december_stock.csv").write_text("SYN-malformed-stock\n")
    assert folder_keys(folder) == expected
