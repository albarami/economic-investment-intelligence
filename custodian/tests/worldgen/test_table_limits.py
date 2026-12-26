"""Digit limits, exact remainder, and one-pass overlap against the old comparison."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration import REFERENCE, handed, load
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import CalibrationError
from eii_custodian.worldgen.employment.constants import (
    AMOUNT_FRACTION_DIGITS,
    AMOUNT_INTEGER_DIGITS,
    WHOLE_NUMBER_DIGITS,
)

ROOT = repository_root(Path(__file__))
STANDIN = ROOT / "custodian/worldgen/calibration/standin"
COMPANIES = "activity,area,size_band,companies\nA,national,s01_09,{companies}\n"
WORKFORCE = (
    "occupation_group,activity,size_band,employees,salary_level_qar\n"
    "1,A,s01_09,{employees},{salary}\n"
)
DECLARED = b'{"min_companies":1,"min_employees":1,"salary_rounding_unit":"7"}'


def _load(companies: str, workforce: str, declared: bytes = DECLARED):
    return load_table(companies.encode(), workforce.encode(), declared, REFERENCE)


def test_whole_number_at_the_digit_limit_is_accepted() -> None:
    digits = "1" + ("0" * (WHOLE_NUMBER_DIGITS - 1))
    table = _load(
        COMPANIES.format(companies=digits),
        WORKFORCE.format(employees="3", salary="14"),
    )
    assert table.companies[0].companies == int(digits)


def test_whole_number_one_past_the_digit_limit_fails() -> None:
    digits = "1" + ("0" * WHOLE_NUMBER_DIGITS)
    with pytest.raises(CalibrationError) as caught:
        _load(
            COMPANIES.format(companies=digits),
            WORKFORCE.format(employees="3", salary="14"),
        )
    assert str(caught.value) == "whole_numbers"


def test_amount_at_the_digit_limits_is_accepted() -> None:
    integer = "1" + ("0" * (AMOUNT_INTEGER_DIGITS - 2)) + "4"
    fraction = "0" * (AMOUNT_FRACTION_DIGITS - 1) + "0"
    salary = f"{integer}.{fraction}"
    declared = b'{"min_companies":1,"min_employees":1,"salary_rounding_unit":"1"}'
    table = _load(
        COMPANIES.format(companies="2"),
        WORKFORCE.format(employees="3", salary=salary),
        declared,
    )
    assert table.workforce[0].salary_level_qar == Decimal(salary)


def test_amount_one_past_integer_digits_fails() -> None:
    integer = "1" + ("0" * AMOUNT_INTEGER_DIGITS)
    with pytest.raises(CalibrationError) as caught:
        _load(
            COMPANIES.format(companies="2"),
            WORKFORCE.format(employees="3", salary=integer),
        )
    assert str(caught.value) == "amounts"


def test_amount_one_past_fraction_digits_fails() -> None:
    salary = "14." + ("0" * (AMOUNT_FRACTION_DIGITS + 1))
    with pytest.raises(CalibrationError) as caught:
        _load(
            COMPANIES.format(companies="2"),
            WORKFORCE.format(employees="3", salary=salary),
        )
    assert str(caught.value) == "amounts"


def test_long_pay_level_remainder_uses_exact_fractions() -> None:
    salary = "1" + ("0" * 16) + "4"
    declared = (
        b'{"min_companies":1,"min_employees":1,"salary_rounding_unit":"0.000000000003"}'
    )
    with pytest.raises(CalibrationError) as caught:
        _load(
            COMPANIES.format(companies="2"),
            WORKFORCE.format(employees="3", salary=salary),
            declared,
        )
    assert str(caught.value) == "salary_rounding"
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def _old_workforce_overlap(rows: list[tuple[str, str, str, str]]) -> tuple[int, ...]:
    """Plain copy of the old pairwise comparison; named without pay, pooled with it."""
    found: list[int] = []
    keys: list[tuple[str, ...]] = []
    for index, (occupation, activity, band, salary) in enumerate(rows, 1):
        key = (occupation, activity, band, salary)
        overlap = any(
            all(
                a == b
                for a, b in zip(
                    key[: len(key) - 1] if activity != "*" else key,
                    prior[: len(prior) - 1] if activity != "*" else prior,
                    strict=True,
                )
            )
            for prior in keys
        )
        if overlap:
            found.append(index)
        keys.append(key)
    return tuple(found)


@given(
    st.lists(
        st.tuples(
            st.sampled_from(("1", "2")),
            st.sampled_from(("A", "B", "*")),
            st.sampled_from(("s01_09", "s10_49")),
            st.sampled_from(("14", "21", "28")),
        ),
        min_size=1,
        max_size=8,
    )
)
def test_one_pass_overlap_matches_old_comparison(
    rows: list[tuple[str, str, str, str]],
) -> None:
    expected = _old_workforce_overlap(rows)
    companies = b"activity,area,size_band,companies\nA,national,s01_09,2\n"
    header = "occupation_group,activity,size_band,employees,salary_level_qar\n"
    body = "".join(
        f"{occupation},{activity},{band},3,{salary}\n"
        for occupation, activity, band, salary in rows
    )
    from eii_custodian.worldgen.calibration.table import check_table

    report = check_table(companies, (header + body).encode(), DECLARED, REFERENCE)
    workforce = next(file for file in report.files if file.file == "workforce.csv")
    rule = next(item for item in workforce.rules if item.rule == "overlapping_cells")
    assert (not rule.passed) == bool(expected)
    assert len(rule.problems) == len(expected)


def test_old_residual_cases_still_hold(tmp_path: Path) -> None:
    folder = tmp_path / "handed"
    folder.mkdir()
    for name in ("companies.csv", "workforce.csv", "declared_format.json"):
        (folder / name).write_bytes((STANDIN / name).read_bytes())
    path = folder / "workforce.csv"
    with path.open("a") as output:
        output.write("1,*,s01_09,3,21\n")
    with pytest.raises(CalibrationError, match="one_row_per_cell"):
        load(folder)
    path.write_bytes((STANDIN / "workforce.csv").read_bytes())
    with path.open("a") as output:
        output.write("1,*,s01_09,3,14\n")
    table = load(folder)
    assert any(
        cell.activity == "*" and cell.salary_level_qar == 14 for cell in table.workforce
    )
    companies, workforce, declared = handed(folder)
    assert load_table(companies, workforce, declared, REFERENCE).workforce
