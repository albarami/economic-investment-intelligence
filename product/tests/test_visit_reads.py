"""The visits card: published visits of health centres and of museums.

Every venue, name, source record and figure here is invented. The figures are
worked out by hand beside each case.
"""

from __future__ import annotations

import csv
import dataclasses
import json
import logging
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from hypothesis import assume, given
from hypothesis import strategies as st
from product.tests.market_reads_support import (
    RELEASE,
    context,
    facts_by_id,
    lineage_row,
)
from product.tests.public_http_support import Client
from product.tests.test_market_reads import mount_for
from product.tests.test_s3_t20_serving_policy import SRC as PRODUCT_SRC
from product.tests.test_s3_t20_serving_policy import violations as policy_violations
from product.tests.visit_reads_support import (
    AR_CENTRE,
    QUERY,
    SOURCE_HEALTH,
    SOURCE_MUSEUM,
    TABLE,
    VisitStore,
    centre,
    centre_row,
    museum,
    museum_row,
    museum_year,
    store_with,
    t1_centres,
    t1_museums,
    t1_rows,
)
from pydantic import ValidationError

from eii_core.facts import Fact, fact_id, validate_chain
from eii_product.api import release
from eii_product.api.app import create_app
from eii_product.api.release import Artefact
from eii_product.ledger.local import LocalLedger
from eii_product.tools import fact_builder, visit_reads
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.public_context_tools import CARD_MODELS, run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys

TOOL = "visits_sheet"
VISITS = "venue_visits"
CHANGE = "venue_visits_change"
NOTE = "name_may_continue"
HEALTH = {"kind": "health_centres"}
MUSEUMS = {"kind": "museums"}
# The fifteen museum keys that may be one venue under two or three spellings.
FIFTEEN = (1, 2, 3, 4, 5, 6, 12, 13, 17, 18, 21, 22, 27, 30, 31)
SOURCES = (
    Path(__file__).resolve().parents[2] / "custodian" / "publicdata" / "sources.yaml"
)
CROSSWALK = (
    Path(__file__).resolve().parents[2]
    / "custodian"
    / "publicdata"
    / "review"
    / "venue_crosswalk.csv"
)
VENUE_KEYS = {
    "kind",
    "venue_key",
    "name_en",
    "name_ar",
    "region",
    "period",
    "status",
    "fact_id",
    "bar",
    "note",
}
# What the card must never call a visit, in a label, a reason or a note.
FORBIDDEN = frozenset(
    "person persons people customer customers demand footfall present presence "
    "unique different distinct busyness busy estimate estimated".split()
)


def card(store: VisitStore, args: dict[str, Any]) -> Any:
    assert TOOL in CARD_MODELS, "the visits card is not bound"
    parsed = CARD_MODELS[TOOL].model_validate(args).model_dump(exclude_none=True)
    return run_card(store, TOOL, parsed, context())


def calm(store: VisitStore, args: dict[str, Any]) -> Any:
    """The answer of the card where the demand is a withheld answer.

    An error on the way fails the demand of the test that calls: a guard that
    is gone shows as a failed assertion there, never as a crash on the way.
    """
    try:
        return card(store, args)
    except AssertionError:
        raise
    except Exception as error:
        raise AssertionError(
            f"the card raised {type(error).__name__} where it must answer"
        ) from error


def of_kind(result: Any, kind: str) -> list[dict[str, Any]]:
    return [row for row in result.payload["entries"] if row.get("kind") == kind]


def shown(result: Any, kind: str) -> list[tuple[Any, ...]]:
    """Each entry of one kind as period, status, exact value or reason, bar."""
    facts = facts_by_id(result)
    return [
        (
            row["period"],
            row["status"],
            facts[row["fact_id"]].value if row["status"] == "OK" else row["reason_key"],
            row.get("bar"),
        )
        for row in of_kind(result, kind)
    ]


def listed(result: Any) -> list[tuple[Any, ...]]:
    """Each venue of a list as key, period, status, value or reason, bar, note."""
    facts = facts_by_id(result)
    return [
        (
            row["venue_key"],
            row["period"],
            row["status"],
            facts[row["fact_id"]].value if row["status"] == "OK" else row["reason_key"],
            row.get("bar"),
            row["note"],
        )
        for row in of_kind(result, "venue")
    ]


def head(result: Any) -> tuple[Any, ...]:
    payload = result.payload
    return tuple(payload[k] for k in ("kind", "venue_key", "first", "last", "period"))


def answer(result: Any) -> tuple[Any, ...]:
    return (
        result.status,
        result.reason,
        result.payload,
        tuple((f.fact_id, str(f.value), f.unit, f.period) for f in result.facts),
    )


def identity(metric: str, key: str, period: str, indicator: str) -> str:
    return fact_id(
        release_id=RELEASE,
        metric_key=metric,
        geography={"kind": "public", "public_code": "place:" + key},
        period=period,
        qualifiers={"indicator": indicator},
    )


def half_up(value: int, end: int) -> int:
    """The bar of an exact count, by whole numbers alone."""
    return 0 if end == 0 else (2 * value * 1000 + end) // (2 * end)


# T1: both kinds, four venues each, five years, every figure by hand.


def test_t1_health_centres_one_year_one_order_one_scale() -> None:
    result = card(VisitStore(), HEALTH)
    assert result.status == "OK"
    assert head(result) == ("health_centres", None, "2020", "2024", "2024")
    # 2000 ends the scale. 202 and 201 both have the bar 101 (201 / 2000 is
    # 100.5, half up), so the order stands on the exact values: 202 first,
    # then the two of 201 by the number of the key, 2 before 10.
    assert listed(result) == [
        (centre(1), "2024", "OK", 2000, 1000, None),
        (centre(3), "2024", "OK", 202, 101, None),
        (centre(2), "2024", "OK", 201, 101, None),
        (centre(10), "2024", "OK", 201, 101, None),
    ]
    for row in result.payload["entries"]:
        assert set(row) == VENUE_KEYS
        number = row["venue_key"].rsplit(":", 1)[1]
        # A name is shown exactly as it is stored.
        assert (row["kind"], row["name_en"], row["name_ar"], row["region"]) == (
            "venue",
            "SYN-centre-" + number,
            AR_CENTRE,
            "SYN-region",
        )
    assert len(result.facts) == 4
    for row in result.payload["entries"]:
        fact = facts_by_id(result)[row["fact_id"]]
        assert (fact.unit, fact.period, fact.caveat_keys) == ("count", "2024", [])
        assert fact.label_en == "Patient visits as published"
        assert fact.geography == {
            "kind": "public",
            "public_code": "place:" + row["venue_key"],
        }
        assert fact.fact_id == identity(
            VISITS, row["venue_key"], "2024", "patient_visits"
        )


def test_t1_one_health_centre_its_years_and_the_half_of_a_percent() -> None:
    result = card(VisitStore(), {**HEALTH, "venue_key": centre(2)})
    assert head(result) == ("health_centres", centre(2), "2020", "2024", "")
    # One scale for the years: it ends at 4000. 201 / 4000 is 50.25: bar 50.
    assert shown(result, "year") == [
        ("2020", "OK", 4000, 1000),
        ("2021", "OK", 400, 100),
        ("2022", "OK", 800, 200),
        ("2023", "OK", 200, 50),
        ("2024", "OK", 201, 50),
    ]
    assert of_kind(result, "month") == []
    # (201 - 200) / 200 is half a percent exactly: rounded half up, it is 1.
    # From the bars of the two years (50 and 50) it would be nought.
    assert shown(result, "change") == [("2024", "OK", 1, None)]
    change = of_kind(result, "change")[0]
    assert set(change) == {"kind", "period", "against", "status", "fact_id", "note"}
    assert change["against"] == "2023"
    fact = facts_by_id(result)[change["fact_id"]]
    assert (fact.unit, fact.period, fact.caveat_keys) == (
        "percent",
        "2024",
        ["calculated"],
    )
    assert fact.label_en == "Change in patient visits as published"
    assert fact.fact_id == identity(CHANGE, centre(2), "2024", "patient_visits")
    for row in of_kind(result, "year"):
        assert set(row) == {"kind", "period", "status", "fact_id", "bar", "note"}
        year = facts_by_id(result)[row["fact_id"]]
        assert (year.unit, year.caveat_keys) == ("count", [])
        assert year.fact_id == identity(
            VISITS, centre(2), row["period"], "patient_visits"
        )
    assert [row["kind"] for row in result.payload["entries"]] == [
        *["year"] * 5,
        "change",
    ]
    assert {row["note"] for row in result.payload["entries"]} == {None}
    # (2000 - 1300) / 1300 = 53.8; (202 - 3300) / 3300 = -93.9;
    # (201 - 730) / 730 = -72.5 (72.46...).
    for number, percent in ((1, 54), (3, -94), (10, -72)):
        other = card(VisitStore(), {**HEALTH, "venue_key": centre(number)})
        assert shown(other, "change") == [("2024", "OK", percent, None)]


def test_t1_museums_one_year_that_is_the_sum_of_twelve_months() -> None:
    result = card(VisitStore(), MUSEUMS)
    assert result.status == "OK"
    assert head(result) == ("museums", None, "2020-01", "2024-12", "2024")
    # 12 x 402 = 4824 ends the scale; 10 + 20 + ... + 120 = 780 and 12 x 65 =
    # 780 are equal, so 7 stands before 8; 780 / 4824 is 161.7: bar 162;
    # 12 x 5 = 60, and 60 / 4824 is 12.4: bar 12.
    assert listed(result) == [
        (museum(3), "2024", "OK", 4824, 1000, NOTE),
        (museum(7), "2024", "OK", 780, 162, None),
        (museum(8), "2024", "OK", 780, 162, None),
        (museum(20), "2024", "OK", 60, 12, None),
    ]
    for row in result.payload["entries"]:
        assert set(row) == VENUE_KEYS
        number = row["venue_key"].rsplit(":", 1)[1]
        # A missing Arabic name stays null and is not translated.
        assert (row["name_en"], row["name_ar"], row["region"]) == (
            "SYN-museum-" + number,
            None,
            None,
        )
        fact = facts_by_id(result)[row["fact_id"]]
        assert (fact.unit, fact.period, fact.caveat_keys) == (
            "count",
            "2024",
            ["calculated"],
        )
        assert fact.label_en == "Visitors as published"
        assert fact.fact_id == identity(VISITS, row["venue_key"], "2024", "visitors")


def test_t1_one_museum_its_years_its_months_and_its_change() -> None:
    result = card(VisitStore(), {**MUSEUMS, "venue_key": museum(7)})
    assert head(result) == ("museums", museum(7), "2020-01", "2024-12", "")
    # The years end at 12 x 130 = 1560: 1200 / 1560 is 769.2, 1320 is 846.2,
    # 1440 is 923.1, and 780 is the half of 1560.
    assert shown(result, "year") == [
        ("2020", "OK", 1200, 769),
        ("2021", "OK", 1320, 846),
        ("2022", "OK", 1440, 923),
        ("2023", "OK", 1560, 1000),
        ("2024", "OK", 780, 500),
    ]
    # The months of the last three years, on a scale of their own that ends at
    # 130: 120 / 130 is 923.1; 10 / 130 is 76.9, 20 is 153.8, 30 is 230.8,
    # 40 is 307.7, 50 is 384.6, 60 is 461.5, 70 is 538.5 (538.46...), 80 is
    # 615.4, 90 is 692.3, 100 is 769.2, 110 is 846.2.
    bars_2024 = (77, 154, 231, 308, 385, 462, 538, 615, 692, 769, 846, 923)
    assert shown(result, "month") == [
        *((f"2022-{m:02d}", "OK", 120, 923) for m in range(1, 13)),
        *((f"2023-{m:02d}", "OK", 130, 1000) for m in range(1, 13)),
        *((f"2024-{m:02d}", "OK", 10 * m, bars_2024[m - 1]) for m in range(1, 13)),
    ]
    # (780 - 1560) / 1560 is the half less.
    assert shown(result, "change") == [("2024", "OK", -50, None)]
    assert of_kind(result, "change")[0]["against"] == "2023"
    facts = facts_by_id(result)
    assert len(facts) == 5 + 36 + 1
    for row in of_kind(result, "month"):
        assert set(row) == {"kind", "period", "status", "fact_id", "bar", "note"}
        # A month is the published cell itself.
        assert facts[row["fact_id"]].caveat_keys == []
        assert row["fact_id"] == identity(VISITS, museum(7), row["period"], "visitors")
    for row in of_kind(result, "year"):
        assert facts[row["fact_id"]].caveat_keys == ["calculated"]
    change = facts[of_kind(result, "change")[0]["fact_id"]]
    assert change.label_en == "Change in visitors as published"
    assert change.fact_id == identity(CHANGE, museum(7), "2024", "visitors")
    # (4824 - 4800) / 4800 is half a percent exactly: 1.
    other = card(VisitStore(), {**MUSEUMS, "venue_key": museum(3)})
    assert shown(other, "change") == [("2024", "OK", 1, None)]
    assert shown(other, "year") == [
        ("2020", "OK", 2400, 498),
        ("2021", "OK", 3000, 622),
        ("2022", "OK", 3600, 746),
        ("2023", "OK", 4800, 995),
        ("2024", "OK", 4824, 1000),
    ]


# T2: a random table.


@given(
    st.dictionaries(
        st.integers(1, 60),
        st.lists(
            st.one_of(st.integers(0, 10**7), st.integers(0, 3), st.none()),
            min_size=12,
            max_size=12,
        ),
        min_size=1,
        max_size=6,
    )
)
def test_t2_random_museums_order_bars_and_exact_sums(
    table: dict[int, list[int | None]],
) -> None:
    whole = {n: sum(m) for n, m in table.items() if None not in m}  # type: ignore[arg-type]
    part = sorted(n for n, m in table.items() if None in m and set(m) != {None})
    assume(whole)
    rows = [r for n, months in table.items() for r in museum_year(n, "2024", months)]
    result = card(store_with(rows), MUSEUMS)
    assert result.payload["period"] == "2024"
    end = max(whole.values())
    order = sorted(whole, key=lambda n: (-whole[n], n))
    # The order follows the exact values, and a year is the exact sum.
    assert listed(result) == [
        *(
            (museum(n), "2024", "OK", whole[n], half_up(whole[n], end), _note(n))
            for n in order
        ),
        *(
            (museum(n), "2024", "NO_DATA", "period_incomplete", None, _note(n))
            for n in part
        ),
    ]
    bars = [row["bar"] for row in of_kind(result, "venue") if row["status"] == "OK"]
    # The bars keep the order, and the largest value ends the scale.
    assert bars == sorted(bars, reverse=True)
    assert bars[0] == (1000 if end else 0)
    assert all(0 <= bar <= 1000 for bar in bars)
    first = order[0]
    one = card(store_with(rows), {**MUSEUMS, "venue_key": museum(first)})
    assert shown(one, "year") == [("2024", "OK", whole[first], 1000 if end else 0)]
    months = table[first]
    top = max(m for m in months if m is not None)
    assert shown(one, "month") == [
        (f"2024-{i:02d}", "OK", value, half_up(value, top))  # type: ignore[arg-type]
        for i, value in enumerate(months, start=1)
    ]


def _note(number: int) -> str | None:
    return NOTE if number in FIFTEEN else None


@given(st.dictionaries(st.integers(1, 60), st.integers(0, 10**9), min_size=1))
def test_t2_random_health_centres_order_and_bars(table: dict[int, int]) -> None:
    rows = [centre_row(n, "2024", value) for n, value in table.items()]
    result = card(store_with(rows), HEALTH)
    end = max(table.values())
    order = sorted(table, key=lambda n: (-table[n], n))
    assert listed(result) == [
        (centre(n), "2024", "OK", table[n], half_up(table[n], end), None) for n in order
    ]
    bars = [row["bar"] for row in of_kind(result, "venue")]
    assert bars == sorted(bars, reverse=True)


# T3: the edges of time.


def t3_rows() -> list[dict[str, Any]]:
    return [
        *museum_year(9, "2015", 10),  # 120
        # 2016: no row at all.
        *museum_year(9, "2017", 20),  # 240
        *museum_year(9, "2018", [5] * 6 + [None] + [5] * 5),  # eleven months
        *museum_year(10, "2019", 3),  # 36
        *museum_year(10, "2020", 4),  # 48
        *museum_year(11, "2021", 7),  # 84, its first year
        centre_row(4, "2020", 10),
        # 2021: no row.
        centre_row(4, "2022", 30),
        *(centre_row(5, str(2019 + n), n) for n in range(1, 6)),  # 2020 to 2024
    ]


def test_t3_a_missing_year_a_year_of_eleven_months_and_no_year_before() -> None:
    store = store_with(t3_rows())
    result = card(store, {**MUSEUMS, "venue_key": museum(9)})
    assert head(result) == ("museums", museum(9), "2015-01", "2018-12", "")
    # A whole missing year stands in its place, and so does a year of eleven
    # months: neither is nought, and neither gets a sum.
    assert shown(result, "year") == [
        ("2015", "OK", 120, 500),
        ("2016", "NO_DATA", "not_published", None),
        ("2017", "OK", 240, 1000),
        ("2018", "NO_DATA", "period_incomplete", None),
    ]
    for row in of_kind(result, "year"):
        if row["status"] == "NO_DATA":
            assert set(row) == {"kind", "period", "status", "reason_key", "note"}
    # The months of its last three years that hold a row: 2015, 2017, 2018.
    months = shown(result, "month")
    assert [m[0] for m in months] == [
        f"{year}-{m:02d}" for year in ("2015", "2017", "2018") for m in range(1, 13)
    ]
    assert months[:12] == [(f"2015-{m:02d}", "OK", 10, 500) for m in range(1, 13)]
    assert months[12:24] == [(f"2017-{m:02d}", "OK", 20, 1000) for m in range(1, 13)]
    assert months[24:] == [
        (f"2018-{m:02d}", "NO_DATA", "not_published", None)
        if m == 7
        else (f"2018-{m:02d}", "OK", 5, 250)
        for m in range(1, 13)
    ]
    # The last year with a figure is 2017. The year directly before it has
    # none: no change is shown against 2015.
    assert shown(result, "change") == [("2017", "NO_DATA", "no_earlier_year", None)]
    change = of_kind(result, "change")[0]
    assert set(change) == {"kind", "period", "against", "status", "reason_key", "note"}
    assert change["against"] == "2016"


def test_t3_a_venue_that_ends_early_and_a_first_year() -> None:
    store = store_with(t3_rows())
    # The newest year in which a museum has its twelve months is 2021.
    result = card(store, MUSEUMS)
    assert head(result) == ("museums", None, "2015-01", "2021-12", "2021")
    assert listed(result) == [
        (museum(11), "2021", "OK", 84, 1000, None),
        (museum(9), "2021", "NO_DATA", "not_published", None, None),
        (museum(10), "2021", "NO_DATA", "not_published", None, None),
    ]
    for row in of_kind(result, "venue")[1:]:
        assert set(row) == VENUE_KEYS - {"fact_id", "bar"} | {"reason_key"}
    # Its first year: there is no year before it.
    first = card(store, {**MUSEUMS, "venue_key": museum(11)})
    assert shown(first, "year") == [("2021", "OK", 84, 1000)]
    assert shown(first, "change") == [("2021", "NO_DATA", "no_earlier_year", None)]
    assert of_kind(first, "change")[0]["against"] == "2020"
    # (48 - 36) / 36 is 33.3.
    two = card(store, {**MUSEUMS, "venue_key": museum(10)})
    assert shown(two, "year") == [("2019", "OK", 36, 750), ("2020", "OK", 48, 1000)]
    assert shown(two, "change") == [("2020", "OK", 33, None)]


def test_t3_health_centres_a_missing_year_and_an_early_end() -> None:
    store = store_with(t3_rows())
    result = card(store, HEALTH)
    assert head(result) == ("health_centres", None, "2020", "2024", "2024")
    assert listed(result) == [
        (centre(5), "2024", "OK", 5, 1000, None),
        (centre(4), "2024", "NO_DATA", "not_published", None, None),
    ]
    one = card(store, {**HEALTH, "venue_key": centre(4)})
    assert head(one) == ("health_centres", centre(4), "2020", "2022", "")
    # 10 / 30 is 333.3.
    assert shown(one, "year") == [
        ("2020", "OK", 10, 333),
        ("2021", "NO_DATA", "not_published", None),
        ("2022", "OK", 30, 1000),
    ]
    assert shown(one, "change") == [("2022", "NO_DATA", "no_earlier_year", None)]
    assert of_kind(one, "change")[0]["against"] == "2021"


# T4: the one year of the museums.


def test_t4_one_venue_of_twelve_months_decides_the_year_of_all() -> None:
    rows = [
        *museum_year(7, "2023", 10),
        *museum_year(8, "2023", 20),
        *museum_year(9, "2023", 30),
        *museum_year(7, "2024", 1),  # twelve months: 12
        *museum_year(8, "2024", [9] * 11 + [None]),  # eleven
        *museum_year(9, "2024", [None] + [9] * 11),  # eleven
    ]
    result = card(store_with(rows), MUSEUMS)
    assert head(result) == ("museums", None, "2023-01", "2024-12", "2024")
    # Every venue stands for 2024; none falls back to its own whole year.
    assert listed(result) == [
        (museum(7), "2024", "OK", 12, 1000, None),
        (museum(8), "2024", "NO_DATA", "period_incomplete", None, None),
        (museum(9), "2024", "NO_DATA", "period_incomplete", None, None),
    ]
    assert {row["period"] for row in result.payload["entries"]} == {"2024"}
    assert len(result.facts) == 1


def test_t4_no_venue_with_twelve_months_in_any_year() -> None:
    rows = [
        *museum_year(7, "2023", [4] * 11 + [None]),
        *museum_year(8, "2024", [None] + [6] * 11),
    ]
    store = store_with(rows)
    result = calm(store, MUSEUMS)
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "period_incomplete",
        (),
    )
    assert head(result) == ("museums", None, "2023-01", "2024-12", "")
    assert listed(result) == [
        (museum(7), "", "NO_DATA", "period_incomplete", None, None),
        (museum(8), "", "NO_DATA", "period_incomplete", None, None),
    ]
    one = calm(store, {**MUSEUMS, "venue_key": museum(7)})
    assert shown(one, "year") == [("2023", "NO_DATA", "period_incomplete", None)]
    assert shown(one, "month") == [
        *((f"2023-{m:02d}", "OK", 4, 1000) for m in range(1, 12)),
        ("2023-12", "NO_DATA", "not_published", None),
    ]
    assert shown(one, "change") == [("", "NO_DATA", "no_earlier_year", None)]
    assert of_kind(one, "change")[0]["against"] == ""


# T5: a missing figure is never nought.


def t5_rows() -> list[dict[str, Any]]:
    return [
        *museum_year(7, "2023", [0] + [10] * 11),  # a published nought: 110
        *museum_year(7, "2024", [0, None] + [50] * 10),  # no row in February
        centre_row(4, "2024", 0),
        centre_row(5, "2023", 9),  # no row in 2024
        centre_row(6, "2024", 0),
        centre_row(7, "2023", 0),
        centre_row(7, "2024", 5),
    ]


def test_t5_a_month_without_a_row_is_missing_and_a_published_nought_is_shown() -> None:
    result = card(store_with(t5_rows()), {**MUSEUMS, "venue_key": museum(7)})
    # The nought of January counts in the sum of 2023; eleven months give no
    # sum for 2024, whatever a missing month might be taken for.
    assert shown(result, "year") == [
        ("2023", "OK", 110, 1000),
        ("2024", "NO_DATA", "period_incomplete", None),
    ]
    months = shown(result, "month")
    # The months end at 50: 10 / 50 is the bar 200.
    assert months[:12] == [
        ("2023-01", "OK", 0, 0),
        *((f"2023-{m:02d}", "OK", 10, 200) for m in range(2, 13)),
    ]
    assert months[12:] == [
        ("2024-01", "OK", 0, 0),
        ("2024-02", "NO_DATA", "not_published", None),
        *((f"2024-{m:02d}", "OK", 50, 1000) for m in range(3, 13)),
    ]
    missing = of_kind(result, "month")[13]
    assert set(missing) == {"kind", "period", "status", "reason_key", "note"}
    assert shown(result, "change") == [("2023", "NO_DATA", "no_earlier_year", None)]


def test_t5_health_centres_a_published_nought_and_a_centre_without_a_row() -> None:
    store = store_with(t5_rows())
    result = card(store, HEALTH)
    assert listed(result) == [
        (centre(7), "2024", "OK", 5, 1000, None),
        (centre(4), "2024", "OK", 0, 0, None),
        (centre(6), "2024", "OK", 0, 0, None),
        (centre(5), "2024", "NO_DATA", "not_published", None, None),
    ]
    # Nought in the year before: no percentage of nought is shown.
    one = card(store, {**HEALTH, "venue_key": centre(7)})
    assert shown(one, "year") == [("2023", "OK", 0, 0), ("2024", "OK", 5, 1000)]
    assert shown(one, "change") == [("2024", "NO_DATA", "no_earlier_year", None)]
    assert of_kind(one, "change")[0]["against"] == "2023"
    # Only noughts: the scale has no end, and every bar is nought.
    only = card(store_with([centre_row(4, "2024", 0)]), HEALTH)
    assert listed(only) == [(centre(4), "2024", "OK", 0, 0, None)]


# T6: the fifteen keys.


def test_t6_the_constant_is_the_fifteen_keys_and_each_stands_in_the_crosswalk() -> None:
    assert visit_reads.NOTE == NOTE
    assert visit_reads.MAY_CONTINUE == {museum(n) for n in FIFTEEN}
    assert len(visit_reads.MAY_CONTINUE) == 15
    with CROSSWALK.open(encoding="utf-8", newline="") as file:
        keys = {row["venue_key"] for row in csv.DictReader(file)}
    museums = {key for key in keys if key.startswith("venue:visits_museum:")}
    centres = {key for key in keys if key.startswith("venue:visits_phcc:")}
    assert museums | centres == keys
    assert (len(museums), len(centres)) == (31, 35)
    assert visit_reads.MAY_CONTINUE <= museums
    assert museums == {museum(n) for n in range(1, 32)}


def _all_museums() -> list[dict[str, Any]]:
    return [
        *(r for n in range(1, 32) for r in museum_year(n, "2023", 50 + n)),
        *(r for n in range(1, 32) for r in museum_year(n, "2024", 100 + n)),
        *(centre_row(n, "2024", 10 + n) for n in (1, 2, 3)),
    ]


def test_t6_the_note_stands_on_the_fifteen_alone_and_no_series_is_joined() -> None:
    store = store_with(_all_museums())
    result = card(store, MUSEUMS)
    assert result.status == "OK"
    # Thirty-one keys, thirty-one series: each keeps its own figure.
    assert listed(result) == [
        (museum(n), "2024", "OK", 12 * (100 + n), half_up(100 + n, 131), _note(n))
        for n in range(31, 0, -1)
    ]
    assert len({row["fact_id"] for row in result.payload["entries"]}) == 31
    for number in range(1, 32):
        one = card(store, {**MUSEUMS, "venue_key": museum(number)})
        assert shown(one, "year") == [
            ("2023", "OK", 12 * (50 + number), half_up(50 + number, 100 + number)),
            ("2024", "OK", 12 * (100 + number), 1000),
        ]
        kinds = [row["kind"] for row in one.payload["entries"]]
        assert kinds == [*["year"] * 2, *["month"] * 24, "change"]
        assert {row["note"] for row in one.payload["entries"]} == {_note(number)}
        # No entry names another key.
        text = json.dumps(one.payload["entries"])
        assert "venue:" not in text
    centres = card(store, HEALTH)
    assert {row["note"] for row in centres.payload["entries"]} == {None}
    one = card(store, {**HEALTH, "venue_key": centre(3)})
    assert {row["note"] for row in one.payload["entries"]} == {None}


# T7: each fact through its chain.


@pytest.mark.parametrize(
    ("args", "source", "count"),
    [
        (HEALTH, SOURCE_HEALTH, 4),
        ({**HEALTH, "venue_key": centre(2)}, SOURCE_HEALTH, 6),
        (MUSEUMS, SOURCE_MUSEUM, 4),
        ({**MUSEUMS, "venue_key": museum(7)}, SOURCE_MUSEUM, 42),
    ],
    ids=["centres", "a centre", "museums", "a museum"],
)
def test_t7_each_fact_resolves_to_the_source_of_its_kind_and_is_admitted(
    args: dict[str, Any], source: str, count: int
) -> None:
    store = VisitStore()
    result = card(store, args)
    assert result.source_id == source
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    assert [r["source_id"] for r in lines] == [SOURCE_MUSEUM, SOURCE_HEALTH]
    sources = [
        r
        for r in store.tables["source_registry"]
        if r["source_id"] in {SOURCE_MUSEUM, SOURCE_HEALTH}
    ]
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert len(result.facts) == count
    # The same venue in two periods gives two facts.
    assert len({fact.fact_id for fact in result.facts}) == count
    assert set(mount.emitted) == {fact.fact_id for fact in result.facts}
    indicator = "patient_visits" if source == SOURCE_HEALTH else "visitors"
    for fact in result.facts:
        assert fact.lineage_ref == "lin_" + TABLE
        assert validate_chain(fact.lineage_ref, lines, sources) is None
        chain = mount.opened(fact.fact_id, None)
        assert chain is not None
        assert chain["lineage"]["tableName"] == TABLE
        assert chain["lineage"]["sourceIds"] == [source]
        assert [s["sourceId"] for s in chain["sources"]] == [source]
        assert chain["binding"] == {
            "metricKey": CHANGE if fact.unit == "percent" else VISITS,
            "presentation": "ordinary",
            "qualifiers": {"indicator": indicator, "period": fact.period},
        }


def test_t7_one_venue_in_two_periods_gives_two_facts() -> None:
    result = card(VisitStore(), {**HEALTH, "venue_key": centre(1)})
    years = of_kind(result, "year")
    assert [row["period"] for row in years] == ["2020", "2021", "2022", "2023", "2024"]
    assert len({row["fact_id"] for row in years}) == 5
    facts = facts_by_id(result)
    places = {facts[row["fact_id"]].geography["public_code"] for row in years}
    assert places == {"place:" + centre(1)}
    assert [facts[row["fact_id"]].period for row in years] == [
        row["period"] for row in years
    ]


@pytest.mark.parametrize("cut", [SOURCE_HEALTH, SOURCE_MUSEUM])
@pytest.mark.parametrize("args", [HEALTH, {**MUSEUMS, "venue_key": museum(7)}])
def test_t7_a_cut_chain_withholds_every_entry(args: dict[str, Any], cut: str) -> None:
    store = VisitStore()
    store.tables["source_registry"] = [
        r for r in store.tables["source_registry"] if r["source_id"] != cut
    ]
    result = calm(store, args)
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "chain_refused",
        (),
    )
    assert result.source_id is None
    assert len(result.payload["entries"]) == (4 if args == HEALTH else 42)
    for row in result.payload["entries"]:
        assert (row["status"], row["reason_key"]) == ("NO_DATA", "chain_refused")
        assert "fact_id" not in row and "bar" not in row
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert mount.emitted == {}


@pytest.mark.parametrize(
    ("args", "own"), [(HEALTH, SOURCE_HEALTH), (MUSEUMS, SOURCE_MUSEUM)]
)
def test_t7_a_chain_that_does_not_name_the_source_of_the_kind(
    args: dict[str, Any], own: str
) -> None:
    good_store = VisitStore()
    good = card(good_store, args)
    assert good.status == "OK"
    store = VisitStore()
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if not (r["table_name"] == TABLE and r["source_id"] == own)
    ]
    result = calm(store, args)
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "chain_refused",
        (),
    )
    assert {row["reason_key"] for row in result.payload["entries"]} == {"chain_refused"}
    # The good answer of another release is not admitted by this one either.
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(good)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


def test_t7_a_fact_that_cannot_be_built_withholds_its_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    labels = getattr(fact_builder, "VISIT_LABELS", None)
    assert labels is not None, "the visits card has no labels"
    monkeypatch.setitem(labels, (CHANGE, "patient_visits"), ("Change 2", "تغير"))
    result = calm(VisitStore(), {**HEALTH, "venue_key": centre(2)})
    assert result.status == "OK"
    assert shown(result, "change") == [("2024", "NO_DATA", "chain_refused", None)]
    assert len(result.facts) == 5


def test_t7_a_table_without_lineage_is_not_an_answer() -> None:
    bare = VisitStore()
    bare.tables["fact_lineage"] = [
        r for r in bare.tables["fact_lineage"] if r["table_name"] != TABLE
    ]
    with pytest.raises(ValueError, match=r"^missing_input$"):
        card(bare, HEALTH)


# T8: the closed input and the closed ends.

REFUSED: list[dict[str, Any]] = [
    {},
    {"venue_key": "venue:visits_phcc:1"},
    {"kind": "SYN-zoos"},
    {"kind": "Museums"},
    {"kind": 7},
    {"kind": ["museums"]},
    {"kind": "museums", "venue_key": 7},
    {"kind": "museums", "venue_key": ["SYN-key-secret"]},
    {"kind": "museums", "venue_key": ""},
    {"kind": "museums", "venue_key": "SYN-long-" + "k" * 60},
    {"kind": "museums", "name": "SYN-name-secret"},
    {"kind": "museums", "place_id": "SYN-place-secret"},
    {"kind": "health_centres", "area_id": "SYN-area-secret"},
    {"kind": "health_centres", "distance": 500},
    {"kind": "museums", "hour": "SYN-hour-secret"},
    {"kind": "museums", "year": "SYN-2031"},
    {"kind": "museums", "region": "SYN-region-secret"},
]


@pytest.mark.parametrize(
    "args", REFUSED, ids=[",".join(a) + str(i) for i, a in enumerate(REFUSED)]
)
def test_t8_the_closed_input_refuses_and_repeats_nothing(
    args: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    assert TOOL in CARD_MODELS, "the visits card is not bound"
    caplog.set_level(logging.DEBUG)
    store = VisitStore()
    with pytest.raises(ValidationError):
        CARD_MODELS[TOOL].model_validate(args)
    # The closed input refuses by itself, before any lookup of what was sent.
    with pytest.raises(ArgumentError) as chosen:
        visit_reads._request(args)
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    # The card refuses by itself as well, whoever calls it.
    with pytest.raises(ArgumentError) as caught:
        visit_reads.run_visits(store, args)
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for value in args.values():
        sent = value[0] if isinstance(value, list) else value
        if sent not in ("museums", "health_centres", ""):
            assert str(sent) not in text
    assert "SYN-" not in text and "venue:" not in text


UNLISTED: list[dict[str, Any]] = [
    {"kind": "museums", "venue_key": "venue:visits_phcc:1"},
    {"kind": "health_centres", "venue_key": "venue:visits_museum:3"},
    {"kind": "museums", "venue_key": "venue:visits_museum:999"},
    {"kind": "health_centres", "venue_key": "venue:visits_phcc:999"},
    {"kind": "museums", "venue_key": "SYN-venue-secret"},
    {"kind": "museums", "venue_key": "venue:visits_museum:03"},
]


@pytest.mark.parametrize(
    "args", UNLISTED, ids=["other_kind", "other_kind_too", "unknown", "u2", "u3", "u4"]
)
def test_t8_a_key_that_the_kind_does_not_hold_is_refused_and_not_repeated(
    args: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    store = VisitStore()
    # The key of the other kind stands in the table, under its own kind.
    held = {row["venue_key"] for row in store.tables[TABLE]}
    assert {"venue:visits_phcc:1", "venue:visits_museum:3"} <= held
    assert TOOL in CARD_MODELS, "the visits card is not bound"
    parsed = CARD_MODELS[TOOL].model_validate(args).model_dump(exclude_none=True)
    with pytest.raises(ArgumentError) as caught:
        run_card(store, TOOL, parsed, context())
    assert caught.value.args == ("INVALID_ARGUMENT",)
    text = repr(caught.value) + str(caught.value) + caplog.text
    assert args["venue_key"] not in text
    assert "venue:" not in text and "SYN-" not in text
    # The table was read, and nothing after it.
    assert [name for name, _ in store.asked] == ["public_release_manifest", QUERY]


def test_t8_an_unlisted_key_over_http_stands_in_no_answer_and_no_log(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = VisitStore()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    sent = "venue:visits_phcc:1"
    try:
        client = Client(
            create_app(
                Path("product/tests/fixtures/tiles"),
                store=store,
                ledger=ledger,
                fc_setting_reader=lambda: None,
            )
        )
        response = client.post(
            "/api/tools/" + TOOL, json={"kind": "museums", "venue_key": sent}
        )
        assert response.status_code == 422, response.status_code
        body = response.json()
        assert set(body) == {"error"}
        assert body["error"]["code"] == "INVALID_ARGUMENT"
        captured = capsys.readouterr()
        output = response.text + captured.out + captured.err + caplog.text
        assert sent not in output
        assert "venue_key" not in output
        assert sent not in json.dumps(ledger.rows(), default=str)
        # A further field and a wrong type are refused before any read.
        asked = len(store.asked)
        for raw in (
            {"kind": "museums", "name": "SYN-name-secret"},
            {"kind": "museums", "venue_key": 7},
            {"venue_key": sent},
        ):
            refused = client.post("/api/tools/" + TOOL, json=raw)
            assert refused.status_code == 422, refused.status_code
            assert refused.json()["error"]["code"] == "INVALID_ARGUMENT"
            assert "SYN-" not in refused.text and sent not in refused.text
        assert len(store.asked) == asked
    finally:
        ledger.close()


def test_t8_a_release_without_the_table_answers_as_the_market_cards_do() -> None:
    gone = VisitStore()
    gone.tables["release_manifest"] = [
        r for r in gone.tables["release_manifest"] if r["table_name"] != TABLE
    ]
    for args in (HEALTH, {**MUSEUMS, "venue_key": museum(7)}):
        gone.asked.clear()
        result = card(gone, args)
        assert (result.status, result.reason, result.facts) == (
            "NO_DATA",
            "missing_input",
            (),
        )
        assert result.payload == {
            "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}]
        }
        assert [name for name, _ in gone.asked] == ["public_release_manifest"]
        mount_for(gone).prepare_card(result)()
    # A table that holds no row of the kind names no venue and no period.
    empty = card(store_with(t1_centres()), MUSEUMS)
    assert (empty.status, empty.reason) == ("NO_DATA", "missing_input")
    assert empty.payload == {
        "kind": "museums",
        "venue_key": None,
        "first": "",
        "last": "",
        "period": "",
        "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}],
    }


UNKNOWN_FORMS: dict[str, list[dict[str, Any]]] = {
    "an_unknown_kind": [centre_row(90, "2024", 1, venue_kind="SYN-kind")],
    "an_unknown_indicator": [centre_row(90, "2024", 1, indicator="SYN-indicator")],
    "an_unknown_unit": [centre_row(90, "2024", 1, unit="persons")],
    "a_second_row_for_one_venue_and_period": [centre_row(1, "2024", 7)],
    "a_second_month": [museum_row(7, "2024-05", 7)],
    "a_month_for_a_health_centre": [centre_row(90, "2024-05", 1)],
    "a_year_for_a_museum": [museum_row(90, "2024", 1)],
    "a_period_of_another_form": [museum_row(90, "2024-13", 1)],
    "a_quarter": [centre_row(90, "2024Q1", 1)],
    "a_period_that_is_no_text": [centre_row(90, "2024", 1, period=2024)],
    "a_value_below_nought": [centre_row(90, "2024", -1)],
    "a_value_that_is_no_whole_number": [centre_row(90, "2024", "7")],
    "a_museum_key_with_the_indicator_of_a_health_centre": [
        museum_row(90, "2024-05", 1, indicator="patient_visits")
    ],
    "a_museum_key_among_the_health_centres": [
        centre_row(90, "2024", 1, venue_key="venue:visits_museum:90")
    ],
    "a_key_without_a_number": [centre_row(90, "2024", 1, venue_key="venue:invented")],
    "a_key_with_a_number_of_seven_digits": [
        centre_row(90, "2024", 1, venue_key="venue:visits_phcc:1234567")
    ],
    "a_key_with_a_nought_before_its_number": [
        centre_row(90, "2024", 1, venue_key="venue:visits_phcc:090")
    ],
    "a_key_in_capitals": [centre_row(90, "2024", 1, venue_key="VENUE:visits_phcc:90")],
    "one_key_under_both_kinds": [
        centre_row(90, "2024", 1, venue_key="venue:invented:90"),
        museum_row(90, "2024-05", 1, venue_key="venue:invented:90"),
    ],
    "a_name_that_is_no_text": [centre_row(90, "2024", 1, name_en=None)],
}


@pytest.mark.parametrize("args", [HEALTH, {**MUSEUMS, "venue_key": museum(7)}])
@pytest.mark.parametrize("fault", list(UNKNOWN_FORMS))
def test_t8_an_unknown_form_ends_the_whole_answer(
    fault: str, args: dict[str, Any]
) -> None:
    result = calm(store_with([*t1_rows(), *UNKNOWN_FORMS[fault]]), args)
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "table_form_unknown",
        (),
    )
    assert result.payload == {
        "kind": args["kind"],
        "venue_key": None,
        "first": "",
        "last": "",
        "period": "",
        "entries": [{"status": "NO_DATA", "reason_key": "table_form_unknown"}],
    }
    assert result.source_id is None


def test_t8_a_key_of_another_word_in_the_form_of_the_contract_is_read() -> None:
    """The contract fixes the form of a key, not the word of its publication."""
    key = "venue:invented:4"
    rows = [*t1_rows(), *museum_year(4, "2024", 1000, venue_key=key)]
    store = store_with(rows)
    result = card(store, MUSEUMS)
    # 12 x 1000 = 12000 ends the scale: 4824 / 12000 is the bar 402.
    assert listed(result)[:2] == [
        (key, "2024", "OK", 12000, 1000, None),
        (museum(3), "2024", "OK", 4824, 402, NOTE),
    ]
    one = card(store, {**MUSEUMS, "venue_key": key})
    assert shown(one, "year") == [("2024", "OK", 12000, 1000)]
    assert one.facts[0].geography == {"kind": "public", "public_code": "place:" + key}
    mount = mount_for(store)
    mount.prepare_card(one)()
    assert set(mount.emitted) == {fact.fact_id for fact in one.facts}
    # It is a key of the museums alone.
    with pytest.raises(ArgumentError) as caught:
        card(store, {**HEALTH, "venue_key": key})
    assert caught.value.args == ("INVALID_ARGUMENT",)


# T9: both stores, the closed lists and the words.


def test_t9_the_sources_are_the_registered_keys() -> None:
    """The word in a venue key is not the key of the source: the release holds
    the registered key in its rows and in its chain."""
    assert SOURCES.is_file()
    registered = {
        row["key"]
        for row in yaml.safe_load(SOURCES.read_text(encoding="utf-8"))["sources"]
        if TABLE in row["release_tables"]
    }
    assert registered == {visit_reads.SOURCE_HEALTH, visit_reads.SOURCE_MUSEUM}
    assert (visit_reads.SOURCE_HEALTH, visit_reads.SOURCE_MUSEUM) == (
        SOURCE_HEALTH,
        SOURCE_MUSEUM,
    )


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize(
    ("args", "word", "rows"),
    [(HEALTH, "visits_phcc", t1_centres), (MUSEUMS, "visits_museum", t1_museums)],
)
def test_t9_the_bare_word_of_a_source_has_no_chain(
    engine: str, args: dict[str, str], word: str, rows: Any
) -> None:
    held = card(store_with(rows(), engine=engine), args)
    assert held.status == "OK"
    bare = card(store_with(rows(source_id=word), engine=engine), args)
    assert (bare.status, bare.facts) == ("NO_DATA", ())
    assert {row["reason_key"] for row in bare.payload["entries"]} == {"chain_refused"}


def test_t9_both_stores_and_the_closed_lists() -> None:
    assert TOOL in tool_keys()
    assert tool_keys().count(TOOL) == 1
    assert TOOL in CARD_MODELS
    owned = {item.key: item for item in public_card_descriptors(context())}
    assert owned[TOOL].queries == (
        "public_release_manifest",
        QUERY,
        "public_lineage_for_table",
        "sector_facts_sources",
    )
    for args in (
        HEALTH,
        {**HEALTH, "venue_key": centre(10)},
        MUSEUMS,
        {**MUSEUMS, "venue_key": museum(3)},
    ):
        left = VisitStore(engine="embedded")
        right = VisitStore(engine="postgres")
        assert answer(card(left, args)) == answer(card(right, args))
        assert left.asked == right.asked
        assert {name for name, _ in left.asked} == set(owned[TOOL].queries)
        runs = [owned[TOOL].run(store, args) for store in (left, right)]
        assert runs[0].engine != runs[1].engine
        assert dataclasses.replace(runs[0], engine="") == dataclasses.replace(
            runs[1], engine=""
        )
        assert runs[0].status == "OK"
        assert len(runs[0].facts) == len(card(left, args).facts)


def test_t9_the_card_keeps_the_source_rule_of_the_serving_policy() -> None:
    """The older guard reads every product source and stops at the first file
    that breaks it; this asks it for the module of the card by itself."""
    name = "tools/visit_reads.py"
    source = (PRODUCT_SRC / name).read_text(encoding="utf-8")
    assert policy_violations(source, name) == set()


def test_t9_the_words_of_a_visit() -> None:
    labels = getattr(fact_builder, "VISIT_LABELS", None)
    assert labels is not None, "the visits card has no labels"
    assert {key: value[0] for key, value in labels.items()} == {
        (VISITS, "patient_visits"): "Patient visits as published",
        (VISITS, "visitors"): "Visitors as published",
        (CHANGE, "patient_visits"): "Change in patient visits as published",
        (CHANGE, "visitors"): "Change in visitors as published",
    }
    texts = [value[0] for value in labels.values()]
    edges = store_with(t3_rows())
    for store, args in (
        (VisitStore(), HEALTH),
        (VisitStore(), {**HEALTH, "venue_key": centre(2)}),
        (VisitStore(), MUSEUMS),
        (VisitStore(), {**MUSEUMS, "venue_key": museum(3)}),
        (edges, MUSEUMS),
        (edges, {**MUSEUMS, "venue_key": museum(9)}),
        (edges, {**HEALTH, "venue_key": centre(4)}),
    ):
        result = card(store, args)
        texts.extend(fact.label_en for fact in result.facts)
        for row in result.payload["entries"]:
            texts.extend(row)
            texts.extend(
                str(row[key])
                for key in ("kind", "status", "reason_key", "note")
                if row.get(key) is not None
            )
        texts.extend(result.payload)
    texts.extend(
        str(value)
        for name, value in vars(visit_reads).items()
        if name.isupper() and isinstance(value, str)
    )
    words = set(re.findall(r"[a-z]+", " ".join(texts).lower().replace("_", " ")))
    assert {"patient", "visits", "visitors", "published"} <= words
    assert words & FORBIDDEN == set()
    reasons = {
        "not_published",
        "period_incomplete",
        "no_earlier_year",
        "chain_refused",
        "table_form_unknown",
        "missing_input",
    }
    seen = {t for t in texts if t in reasons}
    assert {"not_published", "period_incomplete", "no_earlier_year"} <= seen


def test_t9_no_total_and_never_both_kinds_in_one_answer() -> None:
    store = VisitStore()
    for args, indicator, prefix in (
        (HEALTH, "patient_visits", "place:venue:visits_phcc:"),
        (MUSEUMS, "visitors", "place:venue:visits_museum:"),
    ):
        result = card(store, args)
        assert {row["kind"] for row in result.payload["entries"]} == {"venue"}
        assert len(result.facts) == len(result.payload["entries"]) == 4
        for fact in result.facts:
            # One venue behind each figure, and the venue is of this kind.
            assert fact.geography["public_code"].startswith(prefix)
            assert fact.fact_id == identity(
                VISITS,
                fact.geography["public_code"].removeprefix("place:"),
                "2024",
                indicator,
            )
    # No figure of an answer is the sum of its venues.
    museums = card(store, MUSEUMS)
    values = [fact.value for fact in museums.facts]
    assert sum(values) not in values


# T10: the source is held twice.


@pytest.mark.parametrize(
    ("rows", "args", "count"),
    [
        ([*t1_centres(), *t1_museums(source_id=SOURCE_HEALTH)], MUSEUMS, 4),
        (
            [*t1_centres(), *t1_museums(source_id=SOURCE_HEALTH)],
            {**MUSEUMS, "venue_key": museum(7)},
            42,
        ),
        ([*t1_centres(source_id=SOURCE_MUSEUM), *t1_museums()], HEALTH, 4),
        (
            [*t1_centres(source_id=SOURCE_MUSEUM), *t1_museums()],
            {**HEALTH, "venue_key": centre(2)},
            6,
        ),
        ([*t1_centres(source_id="SYN-unlisted"), *t1_museums()], HEALTH, 4),
    ],
    ids=["museums", "a museum", "centres", "a centre", "an unknown source"],
)
def test_t10_rows_under_the_source_of_the_other_kind_are_withheld(
    rows: list[dict[str, Any]], args: dict[str, Any], count: int
) -> None:
    store = store_with(rows)
    # Both publications stay registered and in the checked chain of the table.
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    assert [r["source_id"] for r in lines] == [SOURCE_MUSEUM, SOURCE_HEALTH]
    result = calm(store, args)
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "chain_refused",
        (),
    )
    assert result.source_id is None
    assert len(result.payload["entries"]) == count
    for row in result.payload["entries"]:
        assert (row["status"], row["reason_key"]) == ("NO_DATA", "chain_refused")
        assert "fact_id" not in row and "bar" not in row
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert mount.emitted == {}
    # The other kind of the same table keeps its own answer and its own source.
    other, own = (
        (MUSEUMS, SOURCE_MUSEUM)
        if args["kind"] == "health_centres"
        else (HEALTH, SOURCE_HEALTH)
    )
    untouched = card(store, other)
    assert (untouched.status, untouched.source_id) == ("OK", own)
    assert len(untouched.facts) == 4


def test_t10_one_row_under_another_source_withholds_what_rests_on_it() -> None:
    rows = t1_rows()
    index = next(
        i
        for i, row in enumerate(rows)
        if (row["venue_key"], row["period"]) == (museum(7), "2024-05")
    )
    rows[index] = {**rows[index], "source_id": SOURCE_HEALTH}
    store = store_with(rows)
    result = card(store, MUSEUMS)
    # The year of that venue rests on the row: it is withheld, and it stands
    # after the venues that have a figure.
    assert listed(result) == [
        (museum(3), "2024", "OK", 4824, 1000, NOTE),
        (museum(8), "2024", "OK", 780, 162, None),
        (museum(20), "2024", "OK", 60, 12, None),
        (museum(7), "2024", "NO_DATA", "chain_refused", None, None),
    ]
    one = card(store, {**MUSEUMS, "venue_key": museum(7)})
    assert shown(one, "year")[-2:] == [
        ("2023", "OK", 1560, 1000),
        ("2024", "NO_DATA", "chain_refused", None),
    ]
    months = dict((m[0], m[1:]) for m in shown(one, "month"))
    assert months["2024-05"] == ("NO_DATA", "chain_refused", None)
    assert months["2024-04"] == ("OK", 40, 308)
    # The last published year is 2024, and it has no chain: no change is
    # shown for it, and none for an earlier year in its place.
    assert shown(one, "change") == [("2024", "NO_DATA", "chain_refused", None)]
    assert of_kind(one, "change")[0]["against"] == "2023"
    mount = mount_for(store)
    mount.prepare_card(one)()
    assert set(mount.emitted) == {fact.fact_id for fact in one.facts}


@pytest.mark.parametrize(
    ("args", "own", "other"),
    [
        (HEALTH, SOURCE_HEALTH, SOURCE_MUSEUM),
        ({**MUSEUMS, "venue_key": museum(7)}, SOURCE_MUSEUM, SOURCE_HEALTH),
    ],
    ids=["centres", "a museum"],
)
@pytest.mark.parametrize("wrong", ["the_other_kind", "SYN-unregistered", None])
def test_t10_a_good_answer_that_names_another_source_is_not_admitted(
    wrong: str | None, args: dict[str, Any], own: str, other: str
) -> None:
    store = VisitStore()
    good = card(store, args)
    assert (good.status, good.source_id) == ("OK", own)
    registered = {r["source_id"] for r in store.tables["source_registry"]}
    assert {own, other} <= registered
    named = other if wrong == "the_other_kind" else wrong
    # Nothing but the named source is replaced.
    replaced = dataclasses.replace(good, source_id=named)
    assert (replaced.facts, replaced.payload) == (good.facts, good.payload)
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(replaced)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}
    # The unchanged answer is admitted by the same mount: the source alone was
    # the fault.
    mount.prepare_card(good)()
    assert set(mount.emitted) == {fact.fact_id for fact in good.facts}


def _changed_fact(result: Any, fact: Fact, **changes: Any) -> Any:
    """The answer with one field of one fact changed and nothing else."""
    changed = fact.model_copy(update=changes)
    return dataclasses.replace(
        result, facts=tuple(changed if f is fact else f for f in result.facts)
    )


def _changed_entry(result: Any, fact: Fact, **changes: Any) -> Any:
    """The answer with one field of the entry of one fact changed."""
    entries = [
        {**row, **changes} if row.get("fact_id") == fact.fact_id else row
        for row in result.payload["entries"]
    ]
    return dataclasses.replace(result, payload={**result.payload, "entries": entries})


# One fault each in a good answer of one health centre; `year` is the fact of
# its newest year and `change` the fact of its change.
ANSWER_FAULTS: dict[str, Any] = {
    "another_unit": lambda good, year, change: _changed_fact(good, year, unit="qar"),
    "the_unit_of_the_change": lambda good, year, change: _changed_fact(
        good, year, unit="percent"
    ),
    "the_unit_of_a_count": lambda good, year, change: _changed_fact(
        good, change, unit="count"
    ),
    "another_period_in_the_entry": lambda good, year, change: _changed_entry(
        good, year, period="2023"
    ),
    "no_period_in_the_entry": lambda good, year, change: dataclasses.replace(
        good,
        payload={
            **good.payload,
            "entries": [
                {k: v for k, v in row.items() if k != "period"}
                if row.get("fact_id") == year.fact_id
                else row
                for row in good.payload["entries"]
            ],
        },
    ),
    "another_period_in_the_fact": lambda good, year, change: _changed_fact(
        good, year, period="2023"
    ),
    "the_kind_of_the_other_publication": lambda good, year, change: dataclasses.replace(
        good, payload={**good.payload, "kind": "museums"}
    ),
    "an_unknown_kind": lambda good, year, change: dataclasses.replace(
        good, payload={**good.payload, "kind": "SYN-zoos"}
    ),
    "a_venue_of_the_other_kind": lambda good, year, change: _changed_fact(
        good,
        year,
        geography={"kind": "public", "public_code": "place:" + museum(7)},
    ),
    "a_fact_without_an_entry": lambda good, year, change: dataclasses.replace(
        good,
        payload={
            **good.payload,
            "entries": [
                row
                for row in good.payload["entries"]
                if row.get("fact_id") != year.fact_id
            ],
        },
    ),
    "a_geography_without_a_place": lambda good, year, change: _changed_fact(
        good, year, geography={"kind": "national"}
    ),
}


def _one_centre() -> tuple[VisitStore, Any, Fact, Fact]:
    store = VisitStore()
    good = card(store, {**HEALTH, "venue_key": centre(2)})
    facts = facts_by_id(good)
    year = facts[of_kind(good, "year")[-1]["fact_id"]]
    change = facts[of_kind(good, "change")[0]["fact_id"]]
    assert (year.unit, year.period, change.unit) == ("count", "2024", "percent")
    return store, good, year, change


@pytest.mark.parametrize("fault", list(ANSWER_FAULTS))
def test_t10_an_answer_that_is_not_its_facts_own_is_refused(fault: str) -> None:
    store, good, year, change = _one_centre()
    passing = mount_for(store)
    passing.prepare_card(good)()
    assert set(passing.emitted) == {fact.fact_id for fact in good.facts}
    changed = ANSWER_FAULTS[fault](good, year, change)
    assert changed.source_id == SOURCE_HEALTH
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


BINDING_FAULTS: dict[str, dict[str, Any]] = {
    "a_further_qualifier": {
        "qualifiers": {
            "indicator": "patient_visits",
            "period": "2024",
            "series": "SYN-series",
        }
    },
    "no_indicator": {"qualifiers": {"period": "2024"}},
    "no_period": {"qualifiers": {"indicator": "patient_visits"}},
    "another_period": {"qualifiers": {"indicator": "patient_visits", "period": "2023"}},
    "the_indicator_of_the_other_kind": {
        "qualifiers": {"indicator": "visitors", "period": "2024"}
    },
    "an_unknown_indicator": {
        "qualifiers": {"indicator": "SYN-indicator", "period": "2024"}
    },
    "the_metric_of_the_change": {"metricKey": CHANGE},
    "the_source_of_the_other_kind": {"rowSourceId": SOURCE_MUSEUM},
    "an_unregistered_source": {"rowSourceId": "SYN-unregistered"},
}


@pytest.mark.parametrize("fault", [None, *BINDING_FAULTS])
def test_t10_the_admission_asks_for_exactly_the_binding_of_this_card(
    fault: str | None,
) -> None:
    bound = getattr(release, "_VisitBinding", None)
    assert bound is not None, "the binding of the visits card is not there"
    store, _, year, _ = _one_centre()
    fields = {
        "metricKey": VISITS,
        "qualifiers": {"indicator": "patient_visits", "period": "2024"},
        "rowSourceId": SOURCE_HEALTH,
        "table": TABLE,
        **({} if fault is None else BINDING_FAULTS[fault]),
    }
    mount = mount_for(store)
    binding = bound.model_validate(fields)
    if fault is None:
        # The counter-case: the binding of the fact itself is admitted.
        mount.prepare([(year, binding)])()
        assert list(mount.emitted) == [year.fact_id]
        return
    with pytest.raises(ValueError) as caught:
        mount.prepare([(year, binding)])
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


def _own(fact: Fact, metric: str = VISITS, **changes: Any) -> Fact:
    """The fact with one field changed and with the identity that DAT-93 gives
    the changed fact, so that its identity is no reason to refuse it."""
    changed = fact.model_copy(update=changes)
    identity = fact_id(
        release_id=changed.release_id,
        metric_key=metric,
        geography=changed.geography,
        period=changed.period,
        qualifiers={"indicator": "patient_visits"},
    )
    return changed.model_copy(update={"fact_id": identity})


def _public(code: str, **more: str) -> dict[str, str]:
    return {"kind": "public", "public_code": code, **more}


# One fault each in the fact of the newest year of one health centre: the
# metric that the binding names, and the fact. The first three carry the
# identity of the changed fact; for the last one DAT-93 gives no identity.
OWN_FAULTS: dict[str, Any] = {
    "a_count_under_the_metric_of_the_change": lambda year: (
        CHANGE,
        _own(year, CHANGE),
    ),
    "a_place_without_its_prefix": lambda year: (
        VISITS,
        _own(year, geography=_public(centre(2))),
    ),
    "a_venue_of_the_other_kind": lambda year: (
        VISITS,
        _own(year, geography=_public("place:" + museum(7))),
    ),
    "a_place_without_an_identity": lambda year: (
        VISITS,
        year.model_copy(
            update={
                "geography": _public("place:" + centre(2), apportioned_from="SYN-zone")
            }
        ),
    ),
}


@pytest.mark.parametrize("fault", [None, *OWN_FAULTS])
def test_t10_each_condition_of_the_own_binding_refuses_alone(
    fault: str | None,
) -> None:
    _, _, year, _ = _one_centre()
    own = {"indicator": "patient_visits", "period": "2024"}
    if fault is None:
        # The counter-case: the fact of the card is its own, and the helper
        # gives it the identity that it already has.
        assert _own(year) == year
        assert visit_reads.own_visit(year, VISITS, own, SOURCE_HEALTH) is True
        return
    metric, forged = OWN_FAULTS[fault](year)
    assert visit_reads.own_visit(forged, metric, own, SOURCE_HEALTH) is False


NULLS: list[dict[str, Any]] = [
    {"kind": None},
    {"kind": "museums", "venue_key": None},
    {"kind": None, "venue_key": "venue:visits_museum:7"},
    {"kind": None, "venue_key": None},
]


@pytest.mark.parametrize("args", NULLS, ids=["kind", "venue_key", "kind_alone", "both"])
def test_t10_a_supplied_null_is_refused_by_the_function(
    args: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    store = VisitStore()
    with pytest.raises(ArgumentError) as chosen:
        visit_reads._request(args)
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    with pytest.raises(ArgumentError) as caught:
        visit_reads.run_visits(store, args)
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for sent in ("venue_key", "None", "null", "venue:"):
        assert sent not in text
    assert TOOL in CARD_MODELS, "the visits card is not bound"
    with pytest.raises(ValidationError):
        CARD_MODELS[TOOL].model_validate(args)
    # A field that is left out is every venue of the kind, and is answered.
    assert visit_reads._request(MUSEUMS) == ("museums", None)
    whole = visit_reads.run_visits(store, MUSEUMS)
    assert (whole.status, whole.payload["venue_key"]) == ("OK", None)
    assert answer(whole) == answer(card(VisitStore(), MUSEUMS))


@pytest.mark.parametrize("args", NULLS, ids=["kind", "venue_key", "kind_alone", "both"])
def test_t10_a_supplied_null_is_refused_over_http(
    args: dict[str, Any],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = VisitStore()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    try:
        client = Client(
            create_app(
                Path("product/tests/fixtures/tiles"),
                store=store,
                ledger=ledger,
                fc_setting_reader=lambda: None,
            )
        )
        assert store.asked == []
        response = client.post("/api/tools/" + TOOL, json=args)
        assert response.status_code == 422, response.status_code
        body = response.json()
        assert set(body) == {"error"}
        assert set(body["error"]) == {"code", "message_key", "error_id"}
        assert body["error"]["code"] == "INVALID_ARGUMENT"
        assert store.asked == []
        assert ledger.rows() == []
        captured = capsys.readouterr()
        output = response.text + captured.out + captured.err + caplog.text
        assert "venue_key" not in output and "venue:" not in output
        # No venue key at all stays the request for every venue of the kind.
        whole = client.post("/api/tools/" + TOOL, json=MUSEUMS)
        assert whole.status_code == 200, whole.status_code
        assert whole.json()["status"] == "OK"
        assert whole.json()["payload"]["venue_key"] is None
        assert {json.dumps(row["arguments"]) for row in ledger.rows()} == {
            json.dumps(MUSEUMS)
        }
    finally:
        ledger.close()


# T11: the common rule of the cards.

OTHER_TABLE = "pub_invented_table"


def _good(args: dict[str, Any], own: str) -> tuple[VisitStore, Any]:
    """A good answer on a release that holds another registered table whose
    checked chain names the very source of this kind."""
    store = VisitStore()
    store.tables[OTHER_TABLE] = []
    store.tables["fact_lineage"].append(lineage_row(OTHER_TABLE, own))
    return store, card(store, args)


def _file_mount(store: VisitStore) -> Any:
    """A mount whose release holds a file with a whole chain of its own."""
    path, digest = "artefacts/SYN-invented.json", "ab" * 32
    mount = mount_for(store)
    mount.artefacts = (Artefact(releaseId=store.release_id, path=path, sha256=digest),)
    mount.artefact_lineages["lin_syn_file"] = [
        {
            "lineage_id": "lin_syn_file",
            "release_id": store.release_id,
            "artefact_path": path,
            "artefact_sha256": digest,
            "method": "invented.file",
            "method_version": "v1",
            "input_class": "public",
            "source_id": store.tables["source_registry"][0]["source_id"],
        }
    ]
    return mount


def _sent(body: Any) -> set[str]:
    """Every key and every text of a body that is sent, at any depth."""
    if isinstance(body, dict):
        return set(body) | {word for value in body.values() for word in _sent(value)}
    if isinstance(body, (list, tuple)):
        return {word for value in body for word in _sent(value)}
    return {body} if isinstance(body, str) else set()


CARD_ANSWERS = [
    (HEALTH, SOURCE_HEALTH),
    ({**HEALTH, "venue_key": centre(2)}, SOURCE_HEALTH),
    (MUSEUMS, SOURCE_MUSEUM),
    ({**MUSEUMS, "venue_key": museum(3)}, SOURCE_MUSEUM),
]
CARD_IDS = ["centres", "a centre", "museums", "a museum"]


@pytest.mark.parametrize("moved_to", ["lin_" + OTHER_TABLE, "lin_syn_file"])
@pytest.mark.parametrize(("args", "own"), CARD_ANSWERS, ids=CARD_IDS)
def test_t11_each_figure_under_another_table_or_a_file_is_refused(
    args: dict[str, Any], own: str, moved_to: str
) -> None:
    store, good = _good(args, own)
    plain = release.Binding(metricKey="active_count", qualifiers={})
    for fact in good.facts:
        moved = fact.model_copy(update={"lineage_ref": moved_to})
        mount = _file_mount(store)
        # The other chain is whole: without a card's binding it can be opened.
        opened = mount.project(moved, plain)["lineage"]
        assert opened.get("tableName", opened.get("artefactPath")) in (
            OTHER_TABLE,
            "artefacts/SYN-invented.json",
        )
        if moved_to == "lin_" + OTHER_TABLE:
            assert opened["sourceIds"] == [own]
        # At the admission.
        with pytest.raises(ValueError) as caught:
            mount.prepare_card(_changed_fact(good, fact, lineage_ref=moved_to))
        assert caught.value.args == ("chain_refused",)
        assert mount.emitted == {}
        # At a later opening, had such a figure ever been let in.
        mount.prepare_card(good)()
        _, declared = mount.emitted[fact.fact_id]
        mount.emitted[fact.fact_id] = (moved, declared)
        with pytest.raises(ValueError) as later:
            mount.opened(fact.fact_id, None)
        assert later.value.args == ("chain_refused",)


@pytest.mark.parametrize(("args", "own"), CARD_ANSWERS, ids=CARD_IDS)
def test_t11_the_declared_table_and_source_stand_in_nothing_that_is_sent(
    args: dict[str, Any], own: str, tmp_path: Path
) -> None:
    store, good = _good(args, own)
    mount = mount_for(store)
    mount.prepare_card(good)()
    for fact in good.facts:
        _, declared = mount.emitted[fact.fact_id]
        # The admission holds both, by itself.
        assert (declared.table, declared.rowSourceId) == (TABLE, own)
        opened = mount.opened(fact.fact_id, None)
        assert set(opened["binding"]) == {"metricKey", "presentation", "qualifiers"}
        assert set(opened["binding"]["qualifiers"]) == {"indicator", "period"}
        assert _sent(opened["binding"]) & {own, TABLE, "rowSourceId", "table"} == set()
    # The answer itself names neither to the page.
    assert _sent(good.payload) & {own, TABLE, "rowSourceId", "source_id"} == set()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    try:
        client = Client(
            create_app(
                Path("product/tests/fixtures/tiles"),
                store=store,
                ledger=ledger,
                fc_setting_reader=lambda: None,
            )
        )
        response = client.post("/api/tools/" + TOOL, json=args)
        assert response.status_code == 200, response.status_code
        body = response.json()
        assert body["status"] == "OK"
        assert _sent(body) & {own, TABLE, "rowSourceId", "source_id", "table"} == set()
    finally:
        ledger.close()
