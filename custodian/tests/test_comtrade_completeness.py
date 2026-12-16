"""Decision 0149 option A, using invented selections only."""

from __future__ import annotations

from collections.abc import Mapping
from itertools import pairwise
from typing import Any

import pytest
from custodian.tests.fixtures.comtrade.invented import (
    CHAPTER,
    FLOW_IN,
    HOST,
    MARKER,
    PARTNER,
    REVISION,
    YEAR,
)

from eii_custodian.publicdata.comtrade import policy


def control() -> dict[str, Any]:
    """Invented record counts; every limit has units of records per call."""
    selectors = {
        "type": "invented-type",
        "frequency": "annual",
        "classification": REVISION,
        "period": YEAR,
        "reporter": "ZZB",
        "commodity": CHAPTER,
        "flow": FLOW_IN,
        "partner": PARTNER,
        "second_partner": "ZZC",
        "customs": "invented-customs",
        "transport_mode": "invented-mode",
        "aggregation": "invented-aggregation",
        "breakdown": "invented-breakdown",
    }
    return dict(
        tier_limit=9,
        max_records=7,
        count_answer={"count": 4},
        count_selectors=selectors,
        data_selectors=dict(selectors),
        count_run=HOST,
        data_run=HOST,
        count_marker=MARKER,
        data_marker=MARKER,
        count_first=True,
        data_record_count=4,
    )


def check(arguments: Mapping[str, Any]) -> str:
    """Keep absence of the new API an assertion failure on the base."""
    function = getattr(policy, "selection_completeness", None)
    assert callable(function), "selection_completeness does not exist"
    return str(function(**arguments))


REFUSALS = (
    "cap_unknown",
    "count_missing",
    "count_ambiguous",
    "selector_mismatch",
    "vintage_mismatch",
    "count_at_cap",
    "data_capped",
    "record_count_mismatch",
)


def refusal_input(outcome: str) -> dict[str, Any]:
    """Change exactly one argument of the valid control for each refusal."""
    arguments = control()
    changes: dict[str, dict[str, Any]] = {
        "cap_unknown": {"tier_limit": None},
        "count_missing": {"count_answer": {"count": True}},
        "count_ambiguous": {"count_answer": {"count": 4, "COUNT": 4}},
        "selector_mismatch": {
            "data_selectors": {
                **arguments["data_selectors"],
                "classification": REVISION + "-other",
            }
        },
        "vintage_mismatch": {"data_run": HOST + "-other"},
        "count_at_cap": {"count_answer": {"count": 7}},
        "data_capped": {"data_record_count": 7},
        "record_count_mismatch": {"data_record_count": 3},
    }
    arguments.update(changes[outcome])
    return arguments


@pytest.mark.parametrize("outcome", REFUSALS, ids=REFUSALS)
def test_refusal(outcome: str) -> None:
    assert check(refusal_input(outcome)) == outcome


def test_consistent_below_cap() -> None:
    assert check(control()) == "consistent_below_cap"


@pytest.mark.parametrize(
    ("earlier", "later"),
    tuple(pairwise(REFUSALS)),
    ids=[f"{first}_before_{second}" for first, second in pairwise(REFUSALS)],
)
def test_refusal_order(earlier: str, later: str) -> None:
    arguments = refusal_input(later)
    original = control()
    for name, value in refusal_input(earlier).items():
        if value != original[name]:
            arguments[name] = value
    if (earlier, later) == ("count_missing", "count_ambiguous"):
        arguments["count_answer"] = {"count": True, "COUNT": 4}
    assert check(arguments) == earlier


@pytest.mark.parametrize("answer", (None, {}, {"count": True}, {"count": "4"}))
def test_count_missing(answer: Mapping[str, object] | None) -> None:
    arguments = control()
    arguments["count_answer"] = answer
    assert check(arguments) == "count_missing"


@pytest.mark.parametrize("name", tuple(control()["count_selectors"]))
@pytest.mark.parametrize("change", ["value", "presence", "type"])
def test_every_selector_must_agree(name: str, change: str) -> None:
    arguments = control()
    count, data = arguments["count_selectors"], arguments["data_selectors"]
    if change == "presence":
        count[name] = data[name] = None
    elif change == "type":
        count[name] = data[name] = 1
    assert check(arguments) == "consistent_below_cap"
    if change == "presence":
        del data[name]
    elif change == "type":
        data[name] = True
    else:
        data[name] += "-other"
    assert check(arguments) == "selector_mismatch"


def test_selector_equal_value_different_type() -> None:
    arguments = control()
    arguments["count_selectors"]["period"] = 2042
    arguments["data_selectors"]["period"] = 2042.0
    assert (
        arguments["count_selectors"]["period"] == arguments["data_selectors"]["period"]
    )
    assert check(arguments) == "selector_mismatch"

    arguments["data_selectors"]["period"] = 2042
    assert check(arguments) == "consistent_below_cap"


@pytest.mark.parametrize("key", (None, 2, 2.5, b"count", ("count",)))
def test_non_string_count_key(key: object) -> None:
    arguments = control()
    assert check(arguments) == "consistent_below_cap"
    arguments["count_answer"][key] = 4
    assert check(arguments) == "consistent_below_cap"


@pytest.mark.parametrize(
    ("count_marker", "data_marker", "count_first", "expected"),
    (
        (None, MARKER, True, "vintage_mismatch"),
        (MARKER, None, True, "vintage_mismatch"),
        (MARKER, MARKER + "-other", True, "vintage_mismatch"),
        (None, None, False, "vintage_mismatch"),
        (None, None, True, "consistent_below_cap"),
    ),
    ids=(
        "count_marker_absent",
        "data_marker_absent",
        "unequal_markers",
        "no_markers_count_later",
        "no_markers_count_first",
    ),
)
def test_marker_vintage(
    count_marker: str | None,
    data_marker: str | None,
    count_first: bool,
    expected: str,
) -> None:
    arguments = control()
    arguments.update(
        count_marker=count_marker, data_marker=data_marker, count_first=count_first
    )
    assert check(arguments) == expected


@pytest.mark.parametrize(
    ("tier_limit", "max_records", "count", "expected"),
    (
        (9, None, 9, "count_at_cap"),
        (9, None, 8, "consistent_below_cap"),
        (5, 7, 5, "count_at_cap"),
        (5, 7, 4, "consistent_below_cap"),
        (9, 7, 7, "count_at_cap"),
        (9, 7, 6, "consistent_below_cap"),
    ),
    ids=("no_max_at", "no_max_below", "tier_at", "tier_below", "max_at", "max_below"),
)
def test_effective_cap(
    tier_limit: int, max_records: int | None, count: int, expected: str
) -> None:
    arguments = control()
    arguments.update(
        tier_limit=tier_limit,
        max_records=max_records,
        count_answer={"count": count},
        data_record_count=count,
    )
    assert check(arguments) == expected


def test_count_above_cap() -> None:
    arguments = control()
    arguments["count_answer"] = {"count": 8}
    assert check(arguments) == "count_at_cap"
