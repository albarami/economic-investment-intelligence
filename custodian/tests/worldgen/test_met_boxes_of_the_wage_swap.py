"""Regression tests for demands the checked S4-T15 evidence did not notice."""

import pytest
from custodian.tests.worldgen import test_wage_feed as wages


def test_changed_seed_changes_generated_pay_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = wages.small_month("2024-01")
    monkeypatch.setattr(wages, "SEED", wages.OTHER_SEED)
    second = wages.small_month("2024-01")

    assert [row.pay for row in first] != [row.pay for row in second]
