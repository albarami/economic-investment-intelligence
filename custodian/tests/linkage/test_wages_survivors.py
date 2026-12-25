"""Decimal types and complete fixed-point rendering, including direct inputs."""

from decimal import Decimal
from typing import Any

import pytest

from eii_custodian.linkage.wages import money_text, sum_month


def test_empty_sum_retains_decimal_fields():
    total, count = sum_month((), ())
    assert count == 0
    for value in (total.net_salary, total.extra_income, total.deductions):
        assert type(value) is Decimal
        assert str(value) == "0"


@pytest.mark.parametrize(
    "value,text", [("1E+3", "1000"), ("Infinity", "Infinity"), ("NaN", "NaN")]
)
def test_fixed_point_representation(value, text):
    assert money_text(Decimal(value)) == text


def wrong(value: Any) -> Any:
    return value


def test_direct_numeric_input_keeps_lowercase_nonfinite_rendering():
    # The direct formatter accepts this runtime input; no Money receives a float.
    assert money_text(wrong(float("nan"))) == "nan"
