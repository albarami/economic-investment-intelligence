"""Exact coverage refusals on imported, invented December fixtures."""

from dataclasses import replace
from typing import Any

import pytest
from custodian.tests.test_worldgen_wages_guards import fixture

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import read_december_stock
from eii_custodian.worldgen.wages.coverage import classify_coverage, spread_memberships


def wrong(value: Any) -> Any:
    return value


def refused(error, expected):
    assert str(error.value) == expected


@pytest.mark.parametrize("field", ["activity", "section"])
def test_employer_requires_each_label(tmp_path, field):
    inputs = fixture(tmp_path)
    employers = (replace(inputs["employers"][0], **{field: ""}),)
    with pytest.raises(WorldRefusal) as caught:
        classify_coverage((), employers, inputs["policy"])
    refused(caught, "PAY_CELL_MAPPING")


@pytest.mark.parametrize("value", [None, 0, 1, "false"])
def test_activity_policy_requires_boolean(tmp_path, value):
    inputs = fixture(tmp_path)
    stock = read_december_stock(
        inputs["stock_folder"],
        inputs["register_keys"],
        input_record=inputs["input_record"],
    )
    policy = replace(inputs["policy"], activity_excluded={"A": wrong(value)})
    with pytest.raises(WorldRefusal) as caught:
        classify_coverage(stock.stock, inputs["employers"], policy)
    refused(caught, "COVERAGE_POLICY_MISSING")


def test_membership_missing_employer(tmp_path):
    inputs = fixture(tmp_path)
    stock = read_december_stock(
        inputs["stock_folder"],
        inputs["register_keys"],
        input_record=inputs["input_record"],
    )
    with pytest.raises(WorldRefusal) as caught:
        spread_memberships(stock.stock, ())
    refused(caught, "PAY_CELL_MAPPING")
