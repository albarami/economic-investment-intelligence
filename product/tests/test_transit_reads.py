"""Monthly users of public transport by mode, for the country (S3-T38).

Every row, source and figure is invented. A figure is the monthly users of a
mode as the publisher counts them; the hand-worked numbers are in the comments.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.ledger_clock_support import (
    freeze_searched_log_clocks,
    freeze_searched_log_ids,
    prove_fixed_log_clock_and_id,
)
from product.tests.market_reads_support import (
    SOURCE_HOTEL,
    context,
    facts_by_id,
    lineage_row,
    source_row,
)
from product.tests.public_http_support import Client
from product.tests.test_market_reads import mount_for
from product.tests.transit_reads_support import (
    EARLIER,
    FIRST,
    LAST,
    MODES,
    MONTHS,
    QUERY,
    SOURCE,
    TABLE,
    Counts,
    TransitStore,
    store_with,
    t1_counts,
    transit_rows,
)
from pydantic import ValidationError

from eii_core.facts import Fact, fact_id, validate_chain
from eii_product.api.app import create_app
from eii_product.api.release import Artefact
from eii_product.api.results import wire_fact
from eii_product.ledger.local import LocalLedger
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.public_context_tools import CARD_MODELS, run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys

TOOL = "transit_sheet"
USERS = "transit_users"
YEAR = "transit_users_year"
CHANGE = "transit_users_change"
ALL = "all"
FLAG = "far_from_neighbours"
OTHER_TABLE = "pub_hotel_monthly"
CLOSED = [{"status": "NO_DATA", "reason_key": "table_form_unknown"}]
# The sum of the three modes in each of the twenty-six months, by hand:
# 6200 in January 2024 and 111 more each month, except February 2025
# (1000 + 6300 + 200) and February 2026 (875 + 7500 + 225).
MONTH_SUMS = [
    6200,
    6311,
    6422,
    6533,
    6644,
    6755,
    6866,
    6977,
    7088,
    7199,
    7310,
    7421,
    7532,
    7500,
    7754,
    7865,
    7976,
    8087,
    8198,
    8309,
    8420,
    8531,
    8642,
    8753,
    8864,
    8600,
]
# The words that would turn users of a month into something else, and the
# words of a division by a population or by days.
OTHER_WORDS = (
    "person",
    "people",
    "resident",
    "commuter",
    "passenger",
    "traveller",
    "inhabitant",
    "population",
    "per capita",
    "per day",
    "daily",
    "a day",
    "per head",
)


def card(store: TransitStore, args: dict[str, Any]) -> Any:
    assert TOOL in CARD_MODELS, "the transit card is not bound"
    parsed = CARD_MODELS[TOOL].model_validate(args).model_dump(exclude_none=True)
    return run_card(store, TOOL, parsed, context())


def calm(store: TransitStore, args: dict[str, Any]) -> Any:
    """The answer of the card where the demand is a withheld answer.

    An error on the way fails the demand of the test that calls: a guard that
    is gone shows as a failed assertion there, never as a crash on the way.
    """
    try:
        return card(store, args)
    except Exception as error:
        raise AssertionError(
            f"the card raised {type(error).__name__} where it must answer"
        ) from error


def of_kind(result: Any, kind: str) -> list[dict[str, Any]]:
    return [row for row in result.payload["entries"] if row.get("kind") == kind]


def value(result: Any, entry: dict[str, Any]) -> Any:
    return facts_by_id(result)[entry["fact_id"]].value


def values(result: Any, kind: str) -> list[Any]:
    """The figures of the lines of one kind that hold one, in their order."""
    return [
        value(result, entry)
        for entry in of_kind(result, kind)
        if entry["status"] == "OK"
    ]


def answer(result: Any) -> tuple[Any, ...]:
    return (
        result.status,
        result.reason,
        result.payload,
        tuple((f.fact_id, str(f.value), f.unit, f.period) for f in result.facts),
    )


def without(counts: Counts, *keys: tuple[str, str]) -> Counts:
    return {key: riders for key, riders in counts.items() if key not in keys}


def half_up(value: Fraction) -> int:
    """Whole numbers only: half goes away from nought."""
    size = (2 * abs(value.numerator) + value.denominator) // (2 * value.denominator)
    return -size if value < 0 else size


def bar_of(value: int, end: int) -> int:
    return half_up(Fraction(value * 1000, end)) if end else 0


def serialised(result: Any) -> str:
    return json.dumps(
        {
            "status": result.status,
            "reason": result.reason,
            "payload": result.payload,
            "facts": [wire_fact(fact) for fact in result.facts],
        },
        sort_keys=True,
        default=str,
    )


def test_t1_every_month_sum_year_change_and_bar_without_a_mode() -> None:
    store = TransitStore()
    result = card(store, {})
    assert (result.status, result.reason) == ("OK", None)
    payload = result.payload
    assert set(payload) == {"mode", "first", "last", "entries"}
    assert (payload["mode"], payload["first"], payload["last"]) == (
        None,
        "2024-01",
        "2026-02",
    )
    assert [row["kind"] for row in payload["entries"]] == (
        ["all_modes"] * 26 + ["mode"] * 3 + ["year"] * 3 + ["change"]
    )
    months = of_kind(result, "all_modes")
    assert [row["period"] for row in months] == list(MONTHS)
    assert MONTHS[0] == "2024-01" and MONTHS[13] == "2025-02" and len(MONTHS) == 26
    assert MONTHS[24:] == ("2026-01", "2026-02")
    assert values(result, "all_modes") == MONTH_SUMS
    for row in months:
        assert set(row) == {"kind", "period", "status", "fact_id", "flag", "bar"}
        assert (row["status"], row["flag"]) == ("OK", None)
    # One scale for the months: it ends at the largest sum, 8864 in January 2026.
    # 6200 / 8864 = 699.46, 7500 / 8864 = 846.12, 8600 / 8864 = 970.22 thousandths.
    bars = [row["bar"] for row in months]
    assert (bars[0], bars[13], bars[24], bars[25]) == (699, 846, 1000, 970)
    assert bars == [bar_of(total, 8864) for total in MONTH_SUMS]
    # The three modes of the last month, in their fixed order, on their own scale.
    modes = of_kind(result, "mode")
    assert [(row["mode"], row["period"]) for row in modes] == [
        ("bus", "2026-02"),
        ("metro", "2026-02"),
        ("tram", "2026-02"),
    ]
    assert values(result, "mode") == [875, 7500, 225]
    # 875 / 7500 = 116.67 and 225 / 7500 = 30 thousandths.
    assert [row["bar"] for row in modes] == [117, 1000, 30]
    for row in modes:
        assert set(row) == {
            "kind",
            "mode",
            "period",
            "status",
            "fact_id",
            "flag",
            "bar",
        }
        assert (row["status"], row["flag"]) == ("OK", None)
    # 2024: 12660 + 66600 + 2466. 2025: 13970 + 81000 + 2597. 2026 holds two months.
    years = of_kind(result, "year")
    assert [(row["period"], row["mode"], row["status"]) for row in years] == [
        ("2024", None, "OK"),
        ("2025", None, "OK"),
        ("2026", None, "NO_DATA"),
    ]
    assert [value(result, row) for row in years[:2]] == [81726, 97567]
    assert sum(MONTH_SUMS[:12]) == 81726 and sum(MONTH_SUMS[12:24]) == 97567
    # 81726 / 97567 = 837.64 thousandths.
    assert [row["bar"] for row in years[:2]] == [838, 1000]
    assert years[2] == {
        "kind": "year",
        "mode": None,
        "period": "2026",
        "status": "NO_DATA",
        "reason_key": "period_incomplete",
    }
    # February 2026 against February 2025: 8600 / 7500 - 1 = +14.67 percent.
    # Against January 2026 it would be 8600 / 8864 - 1 = -2.98 percent.
    (change,) = of_kind(result, "change")
    assert change == {
        "kind": "change",
        "mode": None,
        "period": "2026-02",
        "against": "2025-02",
        "status": "OK",
        "fact_id": change["fact_id"],
        "flag": None,
    }
    assert value(result, change) == 15
    assert len(result.facts) == 26 + 3 + 2 + 1
    assert len({fact.fact_id for fact in result.facts}) == len(result.facts)
    for fact in result.facts:
        assert type(fact.value) is int


# Each mode by itself: its first and last month, its two whole years, its bars
# and its change, by hand. The tram and the bus stand exactly on half a percent.
T1_MODES: dict[str, dict[str, Any]] = {
    # 5000 and a hundred more each month: 7500 in February 2026, the largest.
    # Bars 5000 / 7500 = 666.67 and 6300 / 7500 = 840 thousandths.
    # Years 66600 and 81000: 66600 / 81000 = 822.22 thousandths.
    # Change 7500 / 6300 - 1 = +19.05 percent.
    "metro": {
        "months": {0: 5000, 13: 6300, 24: 7400, 25: 7500},
        "bars": {0: 667, 13: 840, 25: 1000},
        "years": [66600, 81000],
        "year_bars": [822, 1000],
        "change": 19,
    },
    # 200 and one more each month, 200 in February 2025, 225 in February 2026.
    # Bars 200 / 225 = 888.89 and 224 / 225 = 995.56 thousandths.
    # Years 2466 and 2597: 2466 / 2597 = 949.56 thousandths.
    # Change 225 / 200 - 1 = +12.5 percent exactly: 13 half up, 12 half even.
    "tram": {
        "months": {0: 200, 13: 200, 24: 224, 25: 225},
        "bars": {0: 889, 13: 889, 24: 996, 25: 1000},
        "years": [2466, 2597],
        "year_bars": [950, 1000],
        "change": 13,
    },
    # 1000 and ten more each month, 1000 in February 2025, 875 in February 2026.
    # The largest is 1240 in January 2026: 1000 / 1240 = 806.45 and
    # 875 / 1240 = 705.65 thousandths.
    # Years 12660 and 13970: 12660 / 13970 = 906.23 thousandths.
    # Change 875 / 1000 - 1 = -12.5 percent exactly: -13 half up, -12 half even.
    "bus": {
        "months": {0: 1000, 13: 1000, 24: 1240, 25: 875},
        "bars": {0: 806, 13: 806, 24: 1000, 25: 706},
        "years": [12660, 13970],
        "year_bars": [906, 1000],
        "change": -13,
    },
}


@pytest.mark.parametrize("mode", list(T1_MODES))
def test_t1_every_month_year_change_and_bar_of_a_chosen_mode(mode: str) -> None:
    hand = T1_MODES[mode]
    result = card(TransitStore(), {"mode": mode})
    assert (result.status, result.reason) == ("OK", None)
    payload = result.payload
    assert (payload["mode"], payload["first"], payload["last"]) == (
        mode,
        "2024-01",
        "2026-02",
    )
    assert [row["kind"] for row in payload["entries"]] == (
        ["month"] * 26 + ["year"] * 3 + ["change"]
    )
    months = of_kind(result, "month")
    assert [row["period"] for row in months] == list(MONTHS)
    for row in months:
        assert set(row) == {
            "kind",
            "mode",
            "period",
            "status",
            "fact_id",
            "flag",
            "bar",
        }
        assert (row["mode"], row["status"], row["flag"]) == (mode, "OK", None)
    held = values(result, "month")
    for index, riders in hand["months"].items():
        assert held[index] == riders
    for index, bar in hand["bars"].items():
        assert months[index]["bar"] == bar
    assert [row["bar"] for row in months] == [bar_of(v, max(held)) for v in held]
    years = of_kind(result, "year")
    assert [(row["period"], row["mode"], row["status"]) for row in years] == [
        ("2024", mode, "OK"),
        ("2025", mode, "OK"),
        ("2026", mode, "NO_DATA"),
    ]
    assert [value(result, row) for row in years[:2]] == hand["years"]
    assert [row["bar"] for row in years[:2]] == hand["year_bars"]
    assert years[2]["reason_key"] == "period_incomplete"
    (change,) = of_kind(result, "change")
    assert (change["mode"], change["period"], change["against"]) == (
        mode,
        "2026-02",
        "2025-02",
    )
    assert (change["status"], change["flag"]) == ("OK", None)
    assert value(result, change) == hand["change"]
    assert set(change) == {
        "kind",
        "mode",
        "period",
        "against",
        "status",
        "fact_id",
        "flag",
    }
    assert len(result.facts) == 26 + 2 + 1


@st.composite
def _table(draw: st.DrawFn) -> Counts:
    """A table of whole years and a few months more, with some rows left out."""
    first_year = draw(st.integers(2019, 2030))
    count = draw(st.integers(1, 30))
    months = [f"{first_year + i // 12}-{i % 12 + 1:02d}" for i in range(count)]
    counts = {
        (month, mode): draw(st.integers(0, 9_000_000))
        for month in months
        for mode in MODES
    }
    dropped = draw(st.lists(st.sampled_from(sorted(counts)), max_size=3))
    kept = without(counts, *dropped)
    return kept or counts


@settings(deadline=None)
@given(_table())
def test_t2_random_table_months_modes_years_and_bars(counts: Counts) -> None:
    store = store_with(transit_rows(counts))
    whole = card(store, {})
    apart = {mode: card(store, {"mode": mode}) for mode in MODES}
    held = sorted({month for month, _ in counts})
    first, last = held[0], held[-1]
    assert (whole.payload["first"], whole.payload["last"]) == (first, last)
    span = [row["period"] for row in of_kind(whole, "all_modes")]
    assert span[0] == first and span[-1] == last and span == sorted(set(span))
    by_month = {
        mode: {row["period"]: row for row in of_kind(apart[mode], "month")}
        for mode in MODES
    }
    # The three modes add up to the sum, month by month, or there is no sum.
    for row in of_kind(whole, "all_modes"):
        month = row["period"]
        parts = [by_month[mode][month] for mode in MODES]
        assert [part["status"] == "OK" for part in parts] == [
            (month, mode) in counts for mode in MODES
        ]
        if all((month, mode) in counts for mode in MODES):
            assert value(whole, row) == sum(counts[month, mode] for mode in MODES)
            assert value(whole, row) == sum(
                value(apart[mode], part)
                for mode, part in zip(MODES, parts, strict=True)
            )
        else:
            assert (row["status"], row["reason_key"]) == (
                "NO_DATA",
                "period_incomplete",
            )
    # The months of a whole year add up to the year, or there is no year.
    years = sorted({month[:4] for month in span})
    assert [row["period"] for row in of_kind(whole, "year")] == years
    for index, year in enumerate(years):
        twelve = [f"{year}-{number:02d}" for number in range(1, 13)]
        total = 0
        for mode in MODES:
            row = of_kind(apart[mode], "year")[index]
            assert (row["period"], row["mode"]) == (year, mode)
            if all((month, mode) in counts for month in twelve):
                own = [value(apart[mode], by_month[mode][month]) for month in twelve]
                assert value(apart[mode], row) == sum(own)
                total += sum(own)
            else:
                assert (row["status"], row["reason_key"]) == (
                    "NO_DATA",
                    "period_incomplete",
                )
        row = of_kind(whole, "year")[index]
        if all((month, mode) in counts for month in twelve for mode in MODES):
            assert value(whole, row) == total
            sums = {r["period"]: r for r in of_kind(whole, "all_modes")}
            assert total == sum(value(whole, sums[month]) for month in twelve)
        else:
            assert (row["status"], row["reason_key"]) == (
                "NO_DATA",
                "period_incomplete",
            )
    # The bars of one scale keep the order of the exact values and end at 1000.
    for result in (whole, *apart.values()):
        for kind in ("all_modes", "mode", "month", "year"):
            shown = [row for row in of_kind(result, kind) if row["status"] == "OK"]
            exact = [value(result, row) for row in shown]
            bars = [row["bar"] for row in shown]
            assert bars == [bar_of(v, max(exact)) for v in exact]
            assert all(type(bar) is int and 0 <= bar <= 1000 for bar in bars)
            if exact and max(exact) > 0:
                assert max(bars) == 1000
            order = sorted(range(len(exact)), key=lambda i: exact[i])
            assert [bars[i] for i in order] == sorted(bars)
        assert all("bar" not in row for row in of_kind(result, "change"))


def test_t3_two_modes_are_answered_apart_each_with_its_own_rows_only() -> None:
    counts = t1_counts()
    store = TransitStore()
    metro, tram = card(store, {"mode": "metro"}), card(store, {"mode": "tram"})
    assert values(metro, "month") == [counts[month, "metro"] for month in MONTHS]
    assert values(tram, "month") == [counts[month, "tram"] for month in MONTHS]
    assert {row.get("mode") for row in metro.payload["entries"]} == {"metro"}
    assert {row.get("mode") for row in tram.payload["entries"]} == {"tram"}
    assert not set(facts_by_id(metro)) & set(facts_by_id(tram))
    # Every count of the bus and of the tram is another one: the answer for the
    # metro does not move, and no kind of the whole table stands in it.
    moved = {
        key: riders if key[1] == "metro" else riders * 3 + 7
        for key, riders in counts.items()
    }
    again = card(store_with(transit_rows(moved)), {"mode": "metro"})
    assert answer(again) == answer(metro)
    assert of_kind(metro, "all_modes") == [] and of_kind(metro, "mode") == []
    # The years and the change are of the chosen mode alone.
    assert values(metro, "year") == [66600, 81000]
    assert values(tram, "year") == [2466, 2597]
    assert values(metro, "change") == [19] and values(tram, "change") == [13]
    for result, mode in ((metro, "metro"), (tram, "tram")):
        assert {q["mode"] for q in result.bindings.values()} == {mode}


def test_t4_a_missing_month_of_one_mode_in_a_whole_year() -> None:
    gone = ("2025-06", "tram")
    store = store_with(transit_rows(without(t1_counts(), gone)))
    whole = calm(store, {})
    assert (whole.payload["first"], whole.payload["last"]) == (FIRST, LAST)
    months = of_kind(whole, "all_modes")
    assert [row["period"] for row in months] == list(MONTHS)
    assert months[17] == {
        "kind": "all_modes",
        "period": "2025-06",
        "status": "NO_DATA",
        "reason_key": "period_incomplete",
    }
    assert [row["status"] for row in months] == ["OK"] * 17 + ["NO_DATA"] + ["OK"] * 8
    years = of_kind(whole, "year")
    assert [(row["period"], row["status"]) for row in years] == [
        ("2024", "OK"),
        ("2025", "NO_DATA"),
        ("2026", "NO_DATA"),
    ]
    assert years[1] == {
        "kind": "year",
        "mode": None,
        "period": "2025",
        "status": "NO_DATA",
        "reason_key": "period_incomplete",
    }
    assert value(whole, years[0]) == 81726
    # Neither month of the change is the missing one.
    assert values(whole, "change") == [15]
    tram = calm(store, {"mode": "tram"})
    own = of_kind(tram, "month")
    assert [row["period"] for row in own] == list(MONTHS)
    assert own[17] == {
        "kind": "month",
        "mode": "tram",
        "period": "2025-06",
        "status": "NO_DATA",
        "reason_key": "not_published",
    }
    assert [row["status"] for row in own] == ["OK"] * 17 + ["NO_DATA"] + ["OK"] * 8
    assert [(row["period"], row["status"]) for row in of_kind(tram, "year")] == [
        ("2024", "OK"),
        ("2025", "NO_DATA"),
        ("2026", "NO_DATA"),
    ]
    assert of_kind(tram, "year")[1]["reason_key"] == "period_incomplete"
    assert values(tram, "change") == [13]
    # The other modes hold all their rows.
    metro = calm(store, {"mode": "metro"})
    assert [row["status"] for row in of_kind(metro, "month")] == ["OK"] * 26
    assert values(metro, "year") == [66600, 81000]


@pytest.mark.parametrize("gone", [EARLIER, LAST], ids=["the_earlier", "the_last"])
def test_t4_a_change_without_one_of_its_two_months(gone: str) -> None:
    store = store_with(transit_rows(without(t1_counts(), (gone, "tram"))))
    no_change = {
        "kind": "change",
        "period": "2026-02",
        "against": "2025-02",
        "status": "NO_DATA",
        "reason_key": "no_earlier_month",
    }
    whole = calm(store, {})
    # The last month of the table stays the last, whichever mode lacks it.
    assert (whole.payload["first"], whole.payload["last"]) == (FIRST, LAST)
    assert of_kind(whole, "change") == [{**no_change, "mode": None}]
    assert list(of_kind(whole, "change")[0]) == [
        "kind",
        "mode",
        "period",
        "against",
        "status",
        "reason_key",
    ]
    tram = calm(store, {"mode": "tram"})
    assert of_kind(tram, "change") == [{**no_change, "mode": "tram"}]
    sums = {row["period"]: row for row in of_kind(whole, "all_modes")}
    assert sums[gone]["reason_key"] == "period_incomplete"
    modes = of_kind(whole, "mode")
    assert [row["mode"] for row in modes] == ["bus", "metro", "tram"]
    if gone == LAST:
        assert modes[2] == {
            "kind": "mode",
            "mode": "tram",
            "period": "2026-02",
            "status": "NO_DATA",
            "reason_key": "not_published",
        }
        assert [value(whole, row) for row in modes[:2]] == [875, 7500]
    else:
        assert values(whole, "mode") == [875, 7500, 225]
    # A mode that holds both months keeps its change.
    assert values(calm(store, {"mode": "metro"}), "change") == [19]


def test_t4_nought_in_the_earlier_month_gives_no_change() -> None:
    counts = {**t1_counts(), (EARLIER, "tram"): 0}
    store = store_with(transit_rows(counts))
    tram = calm(store, {"mode": "tram"})
    assert of_kind(tram, "change") == [
        {
            "kind": "change",
            "mode": "tram",
            "period": "2026-02",
            "against": "2025-02",
            "status": "NO_DATA",
            "reason_key": "no_earlier_month",
        }
    ]
    # The month of nought itself is a published count, and it is shown.
    assert values(tram, "month")[13] == 0
    # The sum of that month is not nought: 1000 + 6300 + 0, so 8600 / 7300 - 1.
    assert values(calm(store, {}), "change") == [18]
    nothing = {**counts, (EARLIER, "bus"): 0, (EARLIER, "metro"): 0}
    empty = calm(store_with(transit_rows(nothing)), {})
    assert of_kind(empty, "change")[0]["reason_key"] == "no_earlier_month"
    assert values(empty, "all_modes")[13] == 0


def test_t4_a_table_shorter_than_a_year_has_no_change_and_no_whole_year() -> None:
    counts = {key: n for key, n in t1_counts().items() if key[0] >= "2025-09"}
    whole = calm(store_with(transit_rows(counts)), {})
    assert (whole.payload["first"], whole.payload["last"]) == ("2025-09", "2026-02")
    assert [row["reason_key"] for row in of_kind(whole, "year")] == [
        "period_incomplete",
        "period_incomplete",
    ]
    assert of_kind(whole, "change")[0]["reason_key"] == "no_earlier_month"
    assert of_kind(whole, "change")[0]["against"] == "2025-02"
    assert len(of_kind(whole, "all_modes")) == 6 and whole.status == "OK"


def _flags(result: Any) -> dict[tuple[str, str | None, str], str | None]:
    """The flag of every shown figure, by kind, mode and period."""
    return {
        (row["kind"], row.get("mode"), row["period"]): row["flag"]
        for row in result.payload["entries"]
        if row["status"] == "OK"
    }


def _flagged(result: Any) -> set[tuple[str, str | None, str]]:
    flags = _flags(result)
    assert set(flags.values()) <= {None, FLAG}
    marked = {key for key, flag in flags.items() if flag == FLAG}
    by_fact = {
        row["fact_id"]: (row["kind"], row.get("mode"), row["period"])
        for row in result.payload["entries"]
        if row["status"] == "OK"
    }
    # The fact of a flagged figure says so by a caveat, and no other fact does.
    for fact in result.facts:
        assert (FLAG in fact.caveat_keys) == (by_fact[fact.fact_id] in marked)
    return marked


T5 = {
    # A month in the middle of a whole year, and not one of the change's two.
    "2025-06": {
        "whole": {("all_modes", None, "2025-06"), ("year", None, "2025")},
        "tram": {("month", "tram", "2025-06"), ("year", "tram", "2025")},
    },
    # The earlier month of the change.
    "2025-02": {
        "whole": {
            ("all_modes", None, "2025-02"),
            ("year", None, "2025"),
            ("change", None, "2026-02"),
        },
        "tram": {
            ("month", "tram", "2025-02"),
            ("year", "tram", "2025"),
            ("change", "tram", "2026-02"),
        },
    },
    # The last month: its year is not whole, so no year carries the flag.
    "2026-02": {
        "whole": {
            ("all_modes", None, "2026-02"),
            ("mode", "tram", "2026-02"),
            ("change", None, "2026-02"),
        },
        "tram": {("month", "tram", "2026-02"), ("change", "tram", "2026-02")},
    },
}


@pytest.mark.parametrize("month", list(T5))
def test_t5_the_flag_stands_on_what_holds_the_row_and_on_nothing_else(
    month: str,
) -> None:
    rows = transit_rows(t1_counts(), flagged=frozenset({(month, "tram")}))
    store = store_with(rows)
    whole, tram, metro = (
        card(store, {}),
        card(store, {"mode": "tram"}),
        card(store, {"mode": "metro"}),
    )
    assert _flagged(whole) == T5[month]["whole"]
    assert _flagged(tram) == T5[month]["tram"]
    assert _flagged(metro) == set()
    # A flag changes no figure: the flagged table gives the same numbers.
    plain = TransitStore()
    for result, args in ((whole, {}), (tram, {"mode": "tram"})):
        calm_values = [str(fact.value) for fact in card(plain, args).facts]
        assert [str(fact.value) for fact in result.facts] == calm_values
    # No word gives a cause: the flag is one closed word and one caveat key.
    assert {FLAG} == {
        key
        for fact in (*whole.facts, *tram.facts)
        for key in fact.caveat_keys
        if key != "calculated"
    }


def test_t5_no_flag_stands_where_no_row_is_marked() -> None:
    for args in ({}, {"mode": "tram"}):
        assert _flagged(card(TransitStore(), args)) == set()


def _closed_cases() -> dict[str, list[dict[str, Any]]]:
    rows = transit_rows(t1_counts())
    tram = next(r for r in rows if (r["period"], r["mode"]) == ("2025-06", "tram"))
    rest = [row for row in rows if row is not tram]
    return {
        "an_unknown_mode": [*rows, {**tram, "mode": "ferry"}],
        "a_mode_in_other_letters": [*rest, {**tram, "mode": "Tram"}],
        "a_second_row_alike": [*rows, dict(tram)],
        "a_second_row_with_another_count": [*rows, {**tram, "riders": 9}],
        "a_month_beyond_twelve": [*rest, {**tram, "period": "2025-13"}],
        "a_year_alone": [*rest, {**tram, "period": "2025"}],
        "a_day": [*rest, {**tram, "period": "2025-06-01"}],
        "a_period_without_digits": [*rest, {**tram, "period": "abcd-ef"}],
        "a_count_below_nought": [*rest, {**tram, "riders": -1}],
        "a_count_that_is_not_whole": [*rest, {**tram, "riders": Decimal("205.5")}],
        "a_count_as_text": [*rest, {**tram, "riders": "205"}],
        "a_flag_of_another_form": [*rest, {**tram, "anomaly_flag": "perhaps"}],
    }


@pytest.mark.parametrize("case", list(_closed_cases()))
@pytest.mark.parametrize("args", [{}, {"mode": "tram"}, {"mode": "metro"}], ids=str)
def test_t6_a_table_of_an_unknown_form_ends_the_whole_answer(
    case: str, args: dict[str, Any]
) -> None:
    result = calm(store_with(_closed_cases()[case]), args)
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "table_form_unknown",
        (),
    )
    assert result.payload == {
        "mode": args.get("mode"),
        "first": "",
        "last": "",
        "entries": CLOSED,
    }
    assert result.bindings == {}


def _kind_of(result: Any) -> dict[str, dict[str, Any]]:
    return {
        row["fact_id"]: row for row in result.payload["entries"] if "fact_id" in row
    }


@pytest.mark.parametrize("args", [{}, {"mode": "tram"}], ids=str)
def test_t7_each_fact_resolves_through_its_chain_and_is_admitted(
    args: dict[str, Any],
) -> None:
    store = TransitStore()
    result = card(store, args)
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    assert [r["source_id"] for r in lines] == [SOURCE]
    sources = [r for r in store.tables["source_registry"] if r["source_id"] == SOURCE]
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert set(mount.emitted) == {fact.fact_id for fact in result.facts}
    entries = _kind_of(result)
    assert set(entries) == set(mount.emitted) == set(result.bindings)
    metric_of = {
        "all_modes": USERS,
        "mode": USERS,
        "month": USERS,
        "year": YEAR,
        "change": CHANGE,
    }
    for fact in result.facts:
        entry = entries[fact.fact_id]
        worked_out = entry["kind"] in {"all_modes", "year", "change"}
        assert fact.geography == {"kind": "national"}
        assert fact.period == entry["period"]
        assert fact.unit == ("percent" if entry["kind"] == "change" else "count")
        assert fact.caveat_keys == (["calculated"] if worked_out else [])
        assert (fact.provenance, fact.evidence_status) == ("public", "observed")
        assert "monthly users as the publisher counts them" in fact.label_en.lower()
        assert fact.lineage_ref == "lin_" + TABLE
        assert validate_chain(fact.lineage_ref, lines, sources) is None
        mode = entry.get("mode") or ALL
        assert result.bindings[fact.fact_id] == {"mode": mode, "period": fact.period}
        assert fact.fact_id == fact_id(
            release_id=store.release_id,
            metric_key=metric_of[entry["kind"]],
            geography={"kind": "national"},
            period=entry["period"],
            qualifiers={"mode": mode},
        )
        chain = mount.opened(fact.fact_id, None)
        assert chain is not None
        assert chain["lineage"]["tableName"] == TABLE
        assert chain["lineage"]["sourceIds"] == [SOURCE]
        assert [s["sourceId"] for s in chain["sources"]] == [SOURCE]
        assert chain["binding"] == {
            "metricKey": metric_of[entry["kind"]],
            "presentation": "ordinary",
            "qualifiers": {"mode": mode, "period": fact.period},
        }


def _all_refused(result: Any, entries: int) -> None:
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "chain_refused",
        (),
    )
    assert result.bindings == {}
    assert len(result.payload["entries"]) == entries
    for row in result.payload["entries"]:
        assert (row["status"], row["reason_key"]) == ("NO_DATA", "chain_refused")
        assert "fact_id" not in row and "bar" not in row and "flag" not in row


def test_t7_a_cut_chain_withholds_every_entry() -> None:
    store = TransitStore()
    store.tables["source_registry"] = [
        r for r in store.tables["source_registry"] if r["source_id"] != SOURCE
    ]
    whole = calm(store, {})
    # The year of two months stays what it is: it never had a figure.
    assert of_kind(whole, "year")[2]["reason_key"] == "period_incomplete"
    whole.payload["entries"].remove(of_kind(whole, "year")[2])
    _all_refused(whole, 26 + 3 + 2 + 1)
    assert (whole.payload["first"], whole.payload["last"]) == (FIRST, LAST)
    tram = calm(store, {"mode": "tram"})
    tram.payload["entries"].remove(of_kind(tram, "year")[2])
    _all_refused(tram, 26 + 2 + 1)


def test_t7_a_chain_that_does_not_name_the_source_withholds_every_entry() -> None:
    """The chain of the table is whole, but it is the chain of another source."""
    store = TransitStore()
    store.tables["fact_lineage"] = [
        r for r in store.tables["fact_lineage"] if r["table_name"] != TABLE
    ] + [lineage_row(TABLE, SOURCE_HOTEL)]
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    registered = [
        r for r in store.tables["source_registry"] if r["source_id"] == SOURCE_HOTEL
    ]
    assert validate_chain("lin_" + TABLE, lines, registered) is None
    whole = calm(store, {})
    whole.payload["entries"].remove(of_kind(whole, "year")[2])
    _all_refused(whole, 26 + 3 + 2 + 1)


def test_t7_a_good_answer_is_not_admitted_where_its_chain_is_cut() -> None:
    good_store = TransitStore()
    good = card(good_store, {})
    cut = TransitStore()
    cut.tables["source_registry"] = [
        r for r in cut.tables["source_registry"] if r["source_id"] != SOURCE
    ]
    mount = mount_for(cut)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(good)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}
    # An answer that does not bind its facts is not admitted either.
    whole = mount_for(good_store)
    with pytest.raises(ValueError) as unbound:
        whole.prepare_card(dataclasses.replace(good, bindings={}))
    assert unbound.value.args == ("chain_refused",)
    assert whole.emitted == {}
    whole.prepare_card(good)()
    assert set(whole.emitted) == {fact.fact_id for fact in good.facts}


@pytest.mark.parametrize(
    ("metric", "kinds"),
    [(USERS, {"all_modes", "mode"}), (YEAR, {"year"}), (CHANGE, {"change"})],
)
def test_t7_a_fact_that_cannot_be_built_withholds_its_entry(
    monkeypatch: pytest.MonkeyPatch, metric: str, kinds: set[str]
) -> None:
    from eii_product.tools import fact_builder

    assert metric in fact_builder.LABELS, "the transit card has no labels"
    monkeypatch.delitem(fact_builder.LABELS, metric)
    result = calm(TransitStore(), {})
    for row in result.payload["entries"]:
        if row["kind"] in kinds and row.get("reason_key") != "period_incomplete":
            assert (row["status"], row["reason_key"]) == ("NO_DATA", "chain_refused")
            assert "fact_id" not in row and "bar" not in row
        elif row.get("reason_key") != "period_incomplete":
            assert row["status"] == "OK"
    assert result.status == "OK"
    assert set(result.bindings) == {fact.fact_id for fact in result.facts}


def test_t7_a_held_table_without_lineage_is_a_fault_as_for_the_market_cards() -> None:
    bare = TransitStore()
    bare.tables["fact_lineage"] = [
        r for r in bare.tables["fact_lineage"] if r["table_name"] != TABLE
    ]
    with pytest.raises(ValueError, match=r"^missing_input$"):
        card(bare, {})


REFUSED: list[dict[str, Any]] = [
    {"station": "SYN-station-secret"},
    {"area_id": "SYN-area-secret"},
    {"hour": "SYN-hour-secret"},
    {"hour": 8031},
    {"road": "SYN-road-secret"},
    {"line": "SYN-line-secret"},
    {"date": "SYN-2031-date"},
    {"period": "SYN-2031"},
    {"mode": "metro", "station": "SYN-station-secret"},
    {"mode": "tram", "hour": "SYN-hour-secret"},
    {"mode": "SYN-ferry"},
    {"mode": "Metro"},
    {"mode": "all"},
    {"mode": 7031},
    {"mode": ["metro", "SYN-list-secret"]},
    {"mode": {"SYN-key-secret": "metro"}},
    {"mode": True},
]


@pytest.mark.parametrize(
    "args", REFUSED, ids=[",".join(a) + str(i) for i, a in enumerate(REFUSED)]
)
def test_t8_refusals_are_closed_and_do_not_repeat_the_sent_value(
    args: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    assert TOOL in CARD_MODELS, "the transit card is not bound"
    from eii_product.tools import transit_reads

    caplog.set_level(logging.DEBUG)
    store = TransitStore()
    with pytest.raises(ValidationError):
        CARD_MODELS[TOOL].model_validate(args)
    # The closed input refuses by itself, before any lookup of what was sent.
    with pytest.raises(ArgumentError) as chosen:
        transit_reads._chosen(args)
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    # The card refuses by itself as well, whoever calls it.
    with pytest.raises(ArgumentError) as caught:
        transit_reads.run_transit(store, args)
    assert str(caught.value) == "INVALID_ARGUMENT"
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for name, sent in args.items():
        if (name, sent) not in (("mode", "metro"), ("mode", "tram")):
            assert name not in text
            assert str(sent) not in text
    for word in ("SYN-", "8031", "7031", "ferry", "Metro", "True"):
        assert word not in text


def _client(store: TransitStore, ledger: LocalLedger) -> Client:
    return Client(
        create_app(
            Path("product/tests/fixtures/tiles"),
            store=store,
            ledger=ledger,
            fc_setting_reader=lambda: None,
        )
    )


@pytest.mark.parametrize(
    "args", REFUSED, ids=[",".join(a) + str(i) for i, a in enumerate(REFUSED)]
)
def test_t8_the_route_refuses_and_repeats_nothing(
    args: dict[str, Any],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freeze_searched_log_clocks(monkeypatch)
    freeze_searched_log_ids(monkeypatch)
    caplog.set_level(logging.DEBUG)
    store = TransitStore()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    try:
        response = _client(store, ledger).post("/api/tools/" + TOOL, json=args)
        assert response.status_code == 422, response.status_code
        body = response.json()
        assert set(body) == {"error"}
        assert set(body["error"]) == {"code", "message_key", "error_id"}
        assert body["error"]["code"] == "INVALID_ARGUMENT"
        assert store.asked == []
        assert ledger.rows() == []
        captured = capsys.readouterr()
        prove_fixed_log_clock_and_id(
            captured.out,
            body["error"],
            (*args, "SYN-", "8031", "7031", "ferry", "Metro", "secret"),
        )
        output = response.text + captured.out + captured.err + caplog.text
        for name in args:
            assert name not in output
        for word in ("SYN-", "8031", "7031", "ferry", "Metro", "secret"):
            assert word not in output
    finally:
        ledger.close()


def test_t8_a_release_without_the_table_answers_as_the_market_cards_do() -> None:
    gone = TransitStore()
    gone.tables["release_manifest"] = [
        r for r in gone.tables["release_manifest"] if r["table_name"] != TABLE
    ]
    for args in ({}, {"mode": "metro"}):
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
    # A held table without a row has no month: one closed entry, no figure.
    empty = card(store_with([]), {"mode": "metro"})
    assert (empty.status, empty.reason, empty.facts) == ("NO_DATA", "missing_input", ())
    assert empty.payload == {
        "mode": "metro",
        "first": "",
        "last": "",
        "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}],
    }


def test_t8_the_route_answers_the_two_closed_requests(tmp_path: Path) -> None:
    store = TransitStore()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    try:
        client = _client(store, ledger)
        whole = client.post("/api/tools/" + TOOL, json={})
        assert whole.status_code == 200, whole.status_code
        assert whole.json()["status"] == "OK"
        assert whole.json()["payload"]["mode"] is None
        assert whole.json()["payload"] == json.loads(
            json.dumps(card(TransitStore(), {}).payload)
        )
        tram = client.post("/api/tools/" + TOOL, json={"mode": "tram"})
        assert tram.status_code == 200, tram.status_code
        assert tram.json()["payload"]["mode"] == "tram"
        # What is sent: the closed envelope, and nothing of the bindings.
        assert set(tram.json()) == {
            "tool",
            "call_id",
            "release_id",
            "engine",
            "status",
            "blocks",
            "facts",
            "payload",
            "caveat_keys",
        }
        assert "rowSourceId" not in tram.text and "bindings" not in tram.text
        assert sorted(json.dumps(row["arguments"]) for row in ledger.rows()) == [
            '{"mode": "tram"}',
            "{}",
        ]
    finally:
        ledger.close()


def test_t9_both_stores_and_the_closed_lists() -> None:
    assert TOOL in tool_keys()
    assert TOOL in CARD_MODELS
    assert tool_keys().count(TOOL) == 1
    owned = {item.key: item for item in public_card_descriptors(context())}
    assert owned[TOOL].queries == (
        "public_release_manifest",
        QUERY,
        "public_lineage_for_table",
        "sector_facts_sources",
    )
    rows = transit_rows(t1_counts(), flagged=frozenset({("2026-01", "tram")}))
    for args in ({}, {"mode": "bus"}, {"mode": "metro"}, {"mode": "tram"}):
        left = store_with(rows, engine="embedded")
        right = store_with(rows, engine="postgres")
        assert answer(card(left, args)) == answer(card(right, args))
        assert card(left, args).bindings == card(right, args).bindings
        assert left.asked == right.asked
        assert {name for name, _ in left.asked} == set(owned[TOOL].queries)
        assert [params for name, params in left.asked if name == QUERY] == [{}, {}]
        runs = [owned[TOOL].run(store, args) for store in (left, right)]
        assert runs[0].engine != runs[1].engine
        assert dataclasses.replace(runs[0], engine="") == dataclasses.replace(
            runs[1], engine=""
        )
        assert runs[0].status == "OK"
        assert len(runs[0].facts) == len(card(left, args).facts)


def test_t9_the_stored_query_reads_the_table_in_both_forms_of_the_mark(
    tmp_path: Path,
) -> None:
    """The packaged text on an embedded file: its columns, its order, its mark."""
    import duckdb

    from eii_product.store.embedded import EmbeddedStore
    from eii_product.store.registry import PACKAGED

    assert QUERY in {query.name for query in PACKAGED.queries}, "no stored query"
    path = tmp_path / "release.duckdb"
    with duckdb.connect(str(path)) as made:
        made.execute(
            "CREATE TABLE pub_transit_monthly (period VARCHAR, mode VARCHAR, "
            "riders BIGINT, anomaly_flag BOOLEAN, source_id VARCHAR)"
        )
        made.executemany(
            "INSERT INTO pub_transit_monthly VALUES (?, ?, ?, ?, ?)",
            [
                ["2026-01", "tram", 31, True, SOURCE],
                ["2025-12", "metro", 7031, False, SOURCE],
                ["2026-01", "bus", 1031, False, SOURCE],
            ],
        )
    store = EmbeddedStore(path, "a" * 64, PACKAGED)
    try:
        read = store.fetch(PACKAGED.lookup(QUERY), {})
    finally:
        store.close()
    assert read.columns == ("period", "mode", "riders", "anomaly_flag", "source_id")
    assert list(read.rows) == [
        ("2025-12", "metro", 7031, "false", SOURCE),
        ("2026-01", "bus", 1031, "false", SOURCE),
        ("2026-01", "tram", 31, "true", SOURCE),
    ]
    assert all(type(row[2]) is int for row in read.rows)


@pytest.mark.parametrize("args", [{}, {"mode": "tram"}], ids=str)
def test_t9_the_answer_calls_the_figure_users_of_a_month_and_nothing_else(
    args: dict[str, Any],
) -> None:
    rows = transit_rows(
        without(t1_counts(), ("2025-06", "bus")),
        flagged=frozenset({("2026-01", "tram"), ("2026-02", "tram")}),
    )
    result = card(store_with(rows), args)
    text = serialised(result).lower()
    assert "monthly users as the publisher counts them" in text
    for word in OTHER_WORDS:
        assert word not in text, word
    # The closed words of the answer: its kinds, its reasons and its one flag.
    assert {row["kind"] for row in result.payload["entries"]} <= {
        "all_modes",
        "mode",
        "month",
        "year",
        "change",
    }
    assert {row.get("reason_key") for row in result.payload["entries"]} <= {
        None,
        "period_incomplete",
        "not_published",
        "no_earlier_month",
    }
    assert {row.get("flag") for row in result.payload["entries"]} <= {None, FLAG}
    # No figure is placed on a station, a line, an hour or a road.
    for word in ("station", "line", "hour", "road", "stop", "route"):
        assert word not in {key for row in result.payload["entries"] for key in row}
    for fact in result.facts:
        assert fact.geography == {"kind": "national"}
        assert set(fact.caveat_keys) <= {"calculated", FLAG}


def _other_source_store() -> tuple[TransitStore, list[dict[str, Any]]]:
    """Every row under another registered source that stands under the table too."""
    rows = transit_rows(t1_counts(), source=SOURCE_HOTEL)
    store = store_with(rows)
    store.tables["fact_lineage"].append(lineage_row(TABLE, SOURCE_HOTEL))
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    assert [r["source_id"] for r in lines] == [SOURCE, SOURCE_HOTEL]
    registered = {r["source_id"] for r in store.tables["source_registry"]}
    assert {SOURCE, SOURCE_HOTEL} <= registered
    return store, lines


def test_t10_all_rows_under_another_registered_source_are_withheld() -> None:
    store, lines = _other_source_store()
    sources = [
        r
        for r in store.tables["source_registry"]
        if r["source_id"] in {SOURCE, SOURCE_HOTEL}
    ]
    # The chain of the table is whole and names both sources.
    assert validate_chain("lin_" + TABLE, lines, sources) is None
    whole = calm(store, {})
    whole.payload["entries"].remove(of_kind(whole, "year")[2])
    _all_refused(whole, 26 + 3 + 2 + 1)
    tram = calm(store, {"mode": "tram"})
    tram.payload["entries"].remove(of_kind(tram, "year")[2])
    _all_refused(tram, 26 + 2 + 1)
    # The same rows under the source of the card are answered on this store.
    for row in store.tables[TABLE]:
        row["source_id"] = SOURCE
    assert len(calm(store, {}).facts) == 26 + 3 + 2 + 1


def test_t10_one_row_under_another_source_withholds_what_holds_it() -> None:
    rows = transit_rows(t1_counts())
    for row in rows:
        if (row["period"], row["mode"]) == ("2025-06", "tram"):
            row["source_id"] = SOURCE_HOTEL
    store = store_with(rows)
    store.tables["fact_lineage"].append(lineage_row(TABLE, SOURCE_HOTEL))
    whole = calm(store, {})
    refused = {
        (row["kind"], row["period"])
        for row in whole.payload["entries"]
        if row.get("reason_key") == "chain_refused"
    }
    assert refused == {("all_modes", "2025-06"), ("year", "2025")}
    assert len(whole.facts) == 26 + 3 + 2 + 1 - 2
    tram = calm(store, {"mode": "tram"})
    assert {
        (row["kind"], row["period"])
        for row in tram.payload["entries"]
        if row.get("reason_key") == "chain_refused"
    } == {("month", "2025-06"), ("year", "2025")}
    assert len(calm(store, {"mode": "metro"}).facts) == 26 + 2 + 1
    # No figure of a withheld row stands in the answer: 217 is its count.
    assert t1_counts()["2025-06", "tram"] == 217
    assert 217 not in [fact.value for fact in tram.facts]


def test_t10_a_good_answer_is_refused_where_the_chain_names_another_source() -> None:
    """At the admission alone: the answer is good, the release is another."""
    good = card(TransitStore(), {"mode": "tram"})
    assert (good.status, len(good.facts)) == ("OK", 29)
    other = TransitStore()
    other.tables["fact_lineage"] = [
        r for r in other.tables["fact_lineage"] if r["table_name"] != TABLE
    ] + [lineage_row(TABLE, SOURCE_HOTEL)]
    registered = {r["source_id"] for r in other.tables["source_registry"]}
    assert {SOURCE, SOURCE_HOTEL} <= registered
    mount = mount_for(other)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(good)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}
    # The same answer is admitted where the chain names the source of the card,
    # also beside another source: the source alone was the fault.
    both = TransitStore()
    both.tables["fact_lineage"].append(lineage_row(TABLE, SOURCE_HOTEL))
    passing = mount_for(both)
    passing.prepare_card(good)()
    assert set(passing.emitted) == {fact.fact_id for fact in good.facts}
    for fact in good.facts:
        opened = passing.opened(fact.fact_id, None)
        assert opened["lineage"]["sourceIds"] == [SOURCE]
        assert [s["sourceId"] for s in opened["sources"]] == [SOURCE]


def _fact_changed(result: Any, fact: Fact, **changes: Any) -> Any:
    """The answer with one field of one fact changed and nothing else."""
    changed = fact.model_copy(update=changes)
    return dataclasses.replace(
        result, facts=tuple(changed if f is fact else f for f in result.facts)
    )


def _rebound(result: Any, fact: Fact, **changes: str | None) -> Any:
    """The answer with one qualifier of one fact changed; None takes it away."""
    qualifiers = {**result.bindings[fact.fact_id], **changes}
    return dataclasses.replace(
        result,
        bindings={
            **result.bindings,
            fact.fact_id: {k: v for k, v in qualifiers.items() if v is not None},
        },
    )


def _whole_fact(result: Any, fact: Fact, metric: str, **identity: Any) -> Any:
    """One fact with an identity and a binding that agree with each other."""
    mode = identity.pop("mode", result.bindings[fact.fact_id]["mode"])
    period = identity.pop("period", fact.period)
    geography = identity.pop("geography", fact.geography)
    assert not identity
    new_id = fact_id(
        release_id=fact.release_id,
        metric_key=metric,
        geography=geography,
        period=period,
        qualifiers={"mode": mode},
    )
    bindings = {k: v for k, v in result.bindings.items() if k != fact.fact_id}
    bindings[new_id] = {"mode": mode, "period": period}
    changed = fact.model_copy(
        update={"fact_id": new_id, "period": period, "geography": geography}
    )
    return dataclasses.replace(
        result,
        facts=tuple(changed if f is fact else f for f in result.facts),
        bindings=bindings,
    )


# One fault each, in the last month of the tram (a count), in its whole year
# 2025 or in its change: everything else stays as the card answered it.
BINDING_FAULTS: dict[str, Callable[[Any, Fact, Fact, Fact], Any]] = {
    "a_further_qualifier": lambda good, month, year, change: _rebound(
        good, month, indicator="riders"
    ),
    "no_mode": lambda good, month, year, change: _rebound(good, month, mode=None),
    "no_period": lambda good, month, year, change: _rebound(good, month, period=None),
    "the_period_of_another_fact": lambda good, month, year, change: _rebound(
        good, month, period="2026-01"
    ),
    "the_period_of_the_year": lambda good, month, year, change: _rebound(
        good, year, period="2024"
    ),
    "a_mode_that_is_not_the_facts": lambda good, month, year, change: _rebound(
        good, month, mode="metro"
    ),
    "every_mode_for_one_mode": lambda good, month, year, change: _rebound(
        good, month, mode=ALL
    ),
    "a_mode_that_does_not_exist": lambda good, month, year, change: _rebound(
        good, month, mode="SYN-ferry"
    ),
    "a_whole_fact_of_a_mode_that_does_not_exist": (
        lambda good, month, year, change: _whole_fact(
            good, month, USERS, mode="SYN-ferry"
        )
    ),
    "another_unit": lambda good, month, year, change: _fact_changed(
        good, month, unit="qar"
    ),
    "the_unit_of_the_change_on_a_count": lambda good, month, year, change: (
        _fact_changed(good, month, unit="percent")
    ),
    "the_unit_of_a_count_on_the_change": lambda good, month, year, change: (
        _fact_changed(good, change, unit="count")
    ),
    "a_whole_count_under_the_metric_of_the_year": (
        lambda good, month, year, change: _whole_fact(good, month, YEAR)
    ),
    "a_whole_year_under_the_metric_of_the_month": (
        lambda good, month, year, change: _whole_fact(good, year, USERS)
    ),
    "a_whole_change_under_the_metric_of_the_month": (
        lambda good, month, year, change: _whole_fact(good, change, USERS)
    ),
    "a_whole_fact_of_a_place": lambda good, month, year, change: _whole_fact(
        good, month, USERS, geography={"kind": "public", "public_code": "zone:SYN-z"}
    ),
    "a_place_that_the_identity_refuses": lambda good, month, year, change: (
        _fact_changed(
            good, month, geography={"kind": "national", "apportioned_from": "SYN-m"}
        )
    ),
    "the_chain_of_another_table": lambda good, month, year, change: _fact_changed(
        good, month, lineage_ref="lin_" + OTHER_TABLE
    ),
    "another_period_of_the_fact": lambda good, month, year, change: _fact_changed(
        good, month, period="2026-01"
    ),
}


@pytest.mark.parametrize("fault", list(BINDING_FAULTS))
def test_t10_a_binding_that_is_not_its_facts_own_is_refused(fault: str) -> None:
    store = TransitStore()
    # Another table of the release whose checked chain names the same source.
    store.tables["fact_lineage"] = [
        r for r in store.tables["fact_lineage"] if r["table_name"] != OTHER_TABLE
    ] + [lineage_row(OTHER_TABLE, SOURCE)]
    good = card(store, {"mode": "tram"})
    facts = facts_by_id(good)
    month = facts[of_kind(good, "month")[-1]["fact_id"]]
    year = facts[of_kind(good, "year")[1]["fact_id"]]
    change = facts[of_kind(good, "change")[0]["fact_id"]]
    assert (month.unit, month.period, month.value) == ("count", "2026-02", 225)
    assert (year.unit, year.period, year.value) == ("count", "2025", 2597)
    assert (change.unit, change.period, change.value) == ("percent", "2026-02", 13)
    assert good.bindings[month.fact_id] == {"mode": "tram", "period": "2026-02"}
    # The unchanged answer passes on this store, and its chains open.
    passing = mount_for(store)
    passing.prepare_card(good)()
    assert set(passing.emitted) == set(facts)
    for fact in (month, year, change):
        opened = passing.opened(fact.fact_id, None)
        assert opened is not None
        assert opened["lineage"]["sourceIds"] == [SOURCE]
    changed = BINDING_FAULTS[fault](good, month, year, change)
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


@settings(deadline=None)
@given(
    st.dictionaries(
        st.sampled_from(("mode", "period", "indicator", "station", "base_period")),
        st.sampled_from(
            ("tram", "metro", ALL, "SYN-ferry", "2026-02", "2025-02", "2026", "")
        ),
    )
)
def test_t10_only_the_facts_own_qualifiers_are_admitted(
    qualifiers: dict[str, str],
) -> None:
    store = TransitStore()
    good = card(store, {"mode": "tram"})
    newest = of_kind(good, "month")[-1]["fact_id"]
    changed = dataclasses.replace(good, bindings={**good.bindings, newest: qualifiers})
    mount = mount_for(store)
    if qualifiers == {"mode": "tram", "period": "2026-02"}:
        mount.prepare_card(changed)()
        assert set(mount.emitted) == {fact.fact_id for fact in good.facts}
        return
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


def test_t10_the_metric_of_a_binding_is_the_one_its_unit_and_period_give() -> None:
    """Asked of the binding itself: a count of a month is no figure of a year."""
    from eii_product.tools import transit_reads

    good = card(TransitStore(), {"mode": "tram"})
    month = facts_by_id(good)[of_kind(good, "month")[-1]["fact_id"]]
    assert transit_reads.own_binding(month, USERS, good.bindings[month.fact_id])
    # The same count under an identity worked out with the metric of the year,
    # bound to that metric: identity and binding agree, the unit and period do not.
    changed = _whole_fact(good, month, YEAR)
    moved = next(f for f in changed.facts if f.fact_id not in facts_by_id(good))
    assert moved.fact_id == fact_id(
        release_id=month.release_id,
        metric_key=YEAR,
        geography=month.geography,
        period=month.period,
        qualifiers={"mode": "tram"},
    )
    assert (moved.unit, moved.period) == ("count", "2026-02")
    bound = changed.bindings[moved.fact_id]
    assert transit_reads.own_binding(moved, YEAR, bound) is False
    # The three metrics of the card, and nothing for another unit or period.
    for unit, period, metric in (
        ("count", "2026-02", USERS),
        ("percent", "2026-02", CHANGE),
        ("count", "2025", YEAR),
        ("percent", "2025", None),
        ("qar", "2026-02", None),
        ("count", "2026-Q1", None),
        ("count", "2026-02-01", None),
        ("count", "", None),
    ):
        other = month.model_copy(update={"unit": unit, "period": period})
        assert transit_reads.metric_of(other) == metric, (unit, period)


def test_t10_a_binding_under_another_source_than_the_cards_is_refused() -> None:
    """The source of a binding is the card's own, also where the chain of the
    table names a second registered source beside it."""
    good = card(TransitStore(), {"mode": "tram"})
    from eii_product.api.release import _TransitBinding

    fact = facts_by_id(good)[of_kind(good, "month")[-1]["fact_id"]]
    both = TransitStore()
    both.tables["fact_lineage"].append(lineage_row(TABLE, SOURCE_HOTEL))
    fields = {
        "metricKey": USERS,
        "qualifiers": dict(good.bindings[fact.fact_id]),
        "table": TABLE,
    }
    other = _TransitBinding.model_validate({**fields, "rowSourceId": SOURCE_HOTEL})
    mount = mount_for(both)
    with pytest.raises(ValueError) as caught:
        mount.prepare([(fact, other)])
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}
    # The same binding under the source of the card is admitted on this release.
    own = _TransitBinding.model_validate({**fields, "rowSourceId": SOURCE})
    mount.prepare([(fact, own)])()
    assert set(mount.emitted) == {fact.fact_id}


def test_t10_a_supplied_null_is_not_an_absent_field(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert TOOL in CARD_MODELS, "the transit card is not bound"
    from eii_product.tools import transit_reads

    caplog.set_level(logging.DEBUG)
    store = TransitStore()
    with pytest.raises(ValidationError):
        CARD_MODELS[TOOL].model_validate({"mode": None})
    with pytest.raises(ArgumentError) as chosen:
        transit_reads._chosen({"mode": None})
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    with pytest.raises(ArgumentError) as caught:
        transit_reads.run_transit(store, {"mode": None})
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for sent in ("mode", "None", "null"):
        assert sent not in text
    # No field at all stays the request for every mode.
    assert transit_reads._chosen({}) is None
    whole = transit_reads.run_transit(store, {})
    assert (whole.status, whole.payload["mode"]) == ("OK", None)
    assert answer(whole) == answer(card(TransitStore(), {}))


def test_t10_a_supplied_null_is_refused_over_http(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = TransitStore()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    try:
        client = _client(store, ledger)
        response = client.post("/api/tools/" + TOOL, json={"mode": None})
        assert response.status_code == 422, response.status_code
        body = response.json()
        assert set(body) == {"error"}
        assert body["error"]["code"] == "INVALID_ARGUMENT"
        assert store.asked == []
        assert ledger.rows() == []
        captured = capsys.readouterr()
        output = response.text + captured.out + captured.err + caplog.text
        assert "mode" not in output
        # No field at all stays the request for every mode, and is answered.
        assert CARD_MODELS[TOOL].model_validate({}).model_dump(exclude_none=True) == {}
        whole = client.post("/api/tools/" + TOOL, json={})
        assert whole.status_code == 200, whole.status_code
        assert whole.json()["payload"]["mode"] is None
        assert {json.dumps(row["arguments"]) for row in ledger.rows()} == {"{}"}
    finally:
        ledger.close()


def _good(args: dict[str, Any], source: str) -> tuple[TransitStore, Any]:
    """A good answer on a release that holds another registered table as well."""
    store = TransitStore()
    store.tables["pub_invented_table"] = []
    store.tables["fact_lineage"].append(lineage_row("pub_invented_table", source))
    if source != SOURCE:
        store.tables["source_registry"].append(source_row(source, "e" * 64))
    return store, card(store, args)


@pytest.mark.parametrize("source", [SOURCE, "SYN-other-publisher"])
@pytest.mark.parametrize("args", [{}, {"mode": "tram"}], ids=str)
def test_t11_each_figure_under_another_registered_table_is_refused(
    args: dict[str, Any], source: str
) -> None:
    """Once a table of the same publication, once one of another publication."""
    store, good = _good(args, source)
    passing = mount_for(store)
    passing.prepare_card(good)()
    assert set(passing.emitted) == {fact.fact_id for fact in good.facts}
    for fact in good.facts:
        moved = fact.model_copy(update={"lineage_ref": "lin_pub_invented_table"})
        mount = mount_for(store)
        with pytest.raises(ValueError) as caught:
            mount.prepare_card(_fact_changed(good, fact, lineage_ref=moved.lineage_ref))
        assert caught.value.args == ("chain_refused",)
        assert mount.emitted == {}
        # At a later opening, had such a figure ever been let in.
        later = mount_for(store)
        later.prepare_card(good)()
        _, declared = later.emitted[fact.fact_id]
        later.emitted[fact.fact_id] = (moved, declared)
        with pytest.raises(ValueError) as opened:
            later.opened(fact.fact_id, None)
        assert opened.value.args == ("chain_refused",)


@pytest.mark.parametrize("args", [{}, {"mode": "tram"}], ids=str)
def test_t11_each_figure_under_a_file_of_the_release_is_refused(
    args: dict[str, Any],
) -> None:
    store, good = _good(args, SOURCE)
    path, digest = "artefacts/SYN-invented.json", "ab" * 32
    file_lines = [
        {
            "lineage_id": "lin_syn_file",
            "release_id": store.release_id,
            "artefact_path": path,
            "artefact_sha256": digest,
            "method": "invented.file",
            "method_version": "v1",
            "input_class": "public",
            "source_id": SOURCE,
        }
    ]

    def with_file() -> Any:
        mount = mount_for(store)
        mount.artefacts = (
            Artefact(releaseId=store.release_id, path=path, sha256=digest),
        )
        mount.artefact_lineages["lin_syn_file"] = file_lines
        return mount

    for fact in good.facts:
        moved = fact.model_copy(update={"lineage_ref": "lin_syn_file"})
        mount = with_file()
        with pytest.raises(ValueError) as caught:
            mount.prepare_card(_fact_changed(good, fact, lineage_ref="lin_syn_file"))
        assert caught.value.args == ("chain_refused",)
        assert mount.emitted == {}
        later = with_file()
        later.prepare_card(good)()
        _, declared = later.emitted[fact.fact_id]
        later.emitted[fact.fact_id] = (moved, declared)
        with pytest.raises(ValueError) as opened:
            later.opened(fact.fact_id, None)
        assert opened.value.args == ("chain_refused",)


@pytest.mark.parametrize("args", [{}, {"mode": "tram"}], ids=str)
def test_t11_the_declared_table_and_source_stand_in_nothing_that_is_sent(
    args: dict[str, Any],
) -> None:
    from eii_product.api.release import CARD_TABLES

    assert {CARD_TABLES.get(key) for key in (USERS, YEAR, CHANGE)} == {TABLE}
    store = TransitStore()
    good = card(store, args)
    mount = mount_for(store)
    mount.prepare_card(good)()
    for fact in good.facts:
        _, declared = mount.emitted[fact.fact_id]
        # The admission holds the table and the source of the card by itself.
        assert (declared.table, declared.rowSourceId) == (TABLE, SOURCE)
        opened = mount.opened(fact.fact_id, None)
        assert set(opened) == {"fact_id", "release_id", "lineage", "sources", "binding"}
        assert set(opened["binding"]) == {"metricKey", "presentation", "qualifiers"}
        sent = json.dumps(opened, default=str)
        assert "rowSourceId" not in sent and '"table"' not in sent
    # The answer itself carries no source and no table of its own to trust.
    # The reference of the chain is each fact's own; beside it, nothing names them.
    assert not hasattr(good, "source_id")
    text = json.dumps([good.payload, good.bindings], sort_keys=True, default=str)
    assert SOURCE not in text and TABLE not in text
