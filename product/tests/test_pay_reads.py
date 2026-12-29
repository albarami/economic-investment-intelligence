"""The national pay card: invented counts and pay of nine groups over six years.

Every mean is the pay of all paid workers of its cells, weighted by the workers,
rounded once, half up, to the whole riyal. No figure here is a published one.
"""

from __future__ import annotations

import dataclasses
import functools
import json
import logging
import re
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from hypothesis import given
from hypothesis import strategies as st
from product.tests.market_reads_support import (
    SOURCE_A,
    context,
    facts_by_id,
    lineage_row,
)
from product.tests.pay_reads_support import (
    ACTIVITIES,
    FIRST,
    LABELS,
    SECOND,
    SOURCE_ACT,
    SOURCE_OCC,
    TABLE,
    YEARS,
    BothStore,
    Cell,
    PayStore,
    breakdown,
    other_key,
    other_rows,
    pay_tables,
    rows_of,
    t1_cells,
    wage_rows,
    without,
)
from product.tests.public_http_support import Client
from product.tests.test_market_reads import mount_for
from pydantic import ValidationError

from eii_core.facts import Fact, fact_id, validate_chain
from eii_product.api.app import create_app
from eii_product.api.results import wire_fact
from eii_product.ledger.local import LocalLedger
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.public_context_tools import CARD_MODELS, run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys

TOOL = "pay_sheet"
PAY = "pay_monthly_mean"
WORKERS = "pay_paid_workers"
ALL = "all_occupations"
CLOSED = [{"status": "NO_DATA", "reason_key": "table_form_unknown"}]
# Hand sums of the invented table (pay_reads_support). Bill over workers:
# 2020: (2 x 20009 + 6 x 10002 + 10000) / 55 = 110030 / 55 = 2000.5454...
# 2021: (8 x 180000 + 150000) / 350 = 1590000 / 350 = 4542.857...
# 2022: (8 x 200000 + 120000) / 340 = 1720000 / 340 = 5058.823...
# 2023: (8 x 102000 + 61000) / 170 = 877000 / 170 = 5158.823...
# 2024: (8 x 114000 + 93000) / 175 = 1005000 / 175 = 5742.857...
# 2025: 3897022 / 581 = 6707.438...
COUNTRY = {
    "2020": (2001, 55, 61),
    "2021": (4543, 350, 138),
    "2022": (5059, 340, 153),
    "2023": (5159, 170, 156),
    "2024": (5743, 175, 174),
    "2025": (6707, 581, 203),
}
# 2025, highest exact mean first: pay, workers, bar on the scale of 33000.
# professionals: (20 x 15000 + 20 x 17001) / 40 = 16000.5, half up 16001.
# craft_trades: (3000 + 2 x 3001) / 3 = 3000.666..., 3001.
GROUPS_2025 = [
    ("managers", 33000, 40, 1000),
    ("professionals", 16001, 40, 485),
    ("technicians", 9800, 50, 297),
    ("clerks", 6750, 40, 205),
    ("service_sales", 4300, 100, 130),
    ("machine_operators", 3180, 100, 96),
    ("craft_trades", 3001, 3, 91),
    ("agriculture_fishery", 2500, 8, 76),
    ("elementary", 2000, 200, 61),
]
# professionals in each year: 2020 is (2000 + 9 x 2001) / 10 = 2000.9.
PROFESSIONALS = {
    "2020": (2001, 10, 61),
    "2021": (4500, 40, 136),
    "2022": (5000, 40, 152),
    "2023": (5100, 20, 155),
    "2024": (5700, 20, 173),
    "2025": (16001, 40, 485),
}
SEX_WORDS = frozenset(
    "sex sexes gender genders female females male males women woman men man".split()
)


def card(store: PayStore, args: dict[str, Any]) -> Any:
    assert TOOL in CARD_MODELS, "the pay card is not bound"
    parsed = CARD_MODELS[TOOL].model_validate(args).model_dump(exclude_none=True)
    return run_card(store, TOOL, parsed, context())


def calm(store: PayStore, args: dict[str, Any]) -> Any:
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
    return [row for row in result.payload["entries"] if row["kind"] == kind]


def figures(result: Any, entry: dict[str, Any]) -> tuple[Any, Any, Any]:
    facts = facts_by_id(result)
    return (
        facts[entry["fact_id"]].value,
        facts[entry["exact_fact_id"]].value,
        entry["bar"],
    )


def store_with(rows: list[dict[str, Any]], **kwargs: Any) -> PayStore:
    return PayStore(pay_tables(rows), **kwargs)


def answer(result: Any) -> tuple[Any, ...]:
    return (
        result.status,
        result.reason,
        result.payload,
        tuple((f.fact_id, str(f.value), f.unit, f.period) for f in result.facts),
    )


def test_t1_hand_means_of_six_years_and_nine_groups() -> None:
    result = card(PayStore(), {})
    assert result.status == "OK"
    payload = result.payload
    assert set(payload) == {"table", "period", "occupation", "entries"}
    assert (payload["table"], payload["period"], payload["occupation"]) == (
        "wage_occ",
        "2025",
        None,
    )
    country = of_kind(result, "country")
    assert [row["period"] for row in country] == list(YEARS)
    for row in country:
        assert set(row) == {
            "kind",
            "period",
            "status",
            "fact_id",
            "exact_fact_id",
            "bar",
        }
        assert row["status"] == "OK"
        assert figures(result, row) == COUNTRY[row["period"]], row["period"]
    groups = of_kind(result, "occupation")
    assert [row["occupation"] for row in groups] == [g[0] for g in GROUPS_2025]
    for row, (key, pay, workers, bar) in zip(groups, GROUPS_2025, strict=True):
        assert set(row) == {
            "kind",
            "occupation",
            "period",
            "status",
            "fact_id",
            "exact_fact_id",
            "bar",
        }
        assert (row["period"], row["status"]) == ("2025", "OK")
        assert figures(result, row) == (pay, workers, bar), key
    assert of_kind(result, "occupation_year") == []
    assert len(own(result)) == 15
    # One entry a year more stands for the other published table.
    assert len(payload["entries"]) == 15 + len(YEARS)
    facts = facts_by_id(result)
    for row in own(result):
        pay_fact, count_fact = facts[row["fact_id"]], facts[row["exact_fact_id"]]
        assert (pay_fact.unit, count_fact.unit) == ("qar_per_month", "count")
        assert type(count_fact.value) is int
        assert Decimal(str(pay_fact.value)) == Decimal(str(pay_fact.value)).quantize(
            Decimal(1)
        )
        for fact in (pay_fact, count_fact):
            assert fact.period == row["period"]
            assert fact.geography == {"kind": "national"}
            assert fact.caveat_keys == ["calculated", "named_table"]
            assert (fact.provenance, fact.evidence_status) == ("public", "observed")
            assert result.bindings[fact.fact_id] == {
                "table_code": "wage_occ",
                "breakdown_key": row.get("occupation", ALL),
                "period": row["period"],
            }
    assert len(result.facts) == 30


def test_t1_chosen_group_adds_its_years_on_the_same_scale() -> None:
    result = card(PayStore(), {"occupation": "professionals"})
    assert result.payload["occupation"] == "professionals"
    years = of_kind(result, "occupation_year")
    assert [row["period"] for row in years] == list(YEARS)
    for row in years:
        assert set(row) == {
            "kind",
            "occupation",
            "period",
            "status",
            "fact_id",
            "exact_fact_id",
            "bar",
        }
        assert (row["occupation"], row["status"]) == ("professionals", "OK")
        assert figures(result, row) == PROFESSIONALS[row["period"]], row["period"]
    plain = card(PayStore(), {})
    assert [r for r in result.payload["entries"] if r["kind"] != "occupation_year"] == (
        plain.payload["entries"]
    )
    # The group's newest year is the same fact as its line among the nine.
    newest = next(r for r in of_kind(result, "occupation") if r["bar"] == 485)
    assert years[-1]["fact_id"] == newest["fact_id"]
    assert len(result.facts) == 30 + 2 * 5


def _table(draw: st.DrawFn) -> dict[str, dict[str, Cell]]:
    cells: dict[str, dict[str, Cell]] = {}
    for year in YEARS:
        cells[year] = {}
        for key in LABELS:
            first = draw(st.integers(0, 400))
            first_pay: int | None = draw(st.integers(500, 60000))
            if first == 0 and draw(st.booleans()):
                first_pay = None
            cells[year][key] = (
                first,
                first_pay,
                draw(st.integers(1, 400)),
                draw(st.integers(500, 60000)),
            )
    return cells


def _oracle(cell: Cell) -> tuple[int, Fraction]:
    w1, p1, w2, p2 = cell
    workers = int(w1 or 0) + int(w2 or 0)
    bill = Fraction(w1 or 0) * Fraction(p1 or 0) + Fraction(w2 or 0) * Fraction(p2 or 0)
    return workers, bill / workers


def _half_up(value: Fraction) -> int:
    return (2 * value.numerator + value.denominator) // (2 * value.denominator)


@given(st.composite(_table)())
def test_t2_random_table_bounds_sums_order_and_bars(
    cells: dict[str, dict[str, Cell]],
) -> None:
    store = store_with(rows_of(cells))
    result = card(store, {})
    facts = facts_by_id(result)
    exact = {
        year: {key: _oracle(cell) for key, cell in cells[year].items()}
        for year in YEARS
    }
    by_year = {row["period"]: row for row in of_kind(result, "country")}
    assert list(by_year) == list(YEARS)
    chosen = {key: card(store, {"occupation": key}) for key in LABELS}
    for year in YEARS:
        workers = sum(w for w, _ in exact[year].values())
        bill = sum((w * mean for w, mean in exact[year].values()), Fraction(0))
        mean = bill / workers
        lowest = min(m for _, m in exact[year].values())
        highest = max(m for _, m in exact[year].values())
        assert lowest <= mean <= highest
        row = by_year[year]
        assert facts[row["exact_fact_id"]].value == workers
        assert facts[row["fact_id"]].value == _half_up(mean)
        assert _half_up(lowest) <= facts[row["fact_id"]].value <= _half_up(highest)
        group_workers = 0
        for key in LABELS:
            answer_of = chosen[key]
            line = next(
                r for r in of_kind(answer_of, "occupation_year") if r["period"] == year
            )
            group_facts = facts_by_id(answer_of)
            assert group_facts[line["fact_id"]].value == _half_up(exact[year][key][1])
            group_workers += group_facts[line["exact_fact_id"]].value
        assert group_workers == workers
    newest = exact[YEARS[-1]]
    order = sorted(LABELS, key=lambda key: (-newest[key][1], key))
    groups = of_kind(result, "occupation")
    assert [row["occupation"] for row in groups] == order
    bars = [row["bar"] for row in groups]
    assert bars == sorted(bars, reverse=True)
    end = max(
        [m for _, m in newest.values()]
        + [
            sum((w * m for w, m in exact[y].values()), Fraction(0))
            / sum(w for w, _ in exact[y].values())
            for y in YEARS
        ]
    )
    for row in groups:
        assert row["bar"] == _half_up(newest[row["occupation"]][1] / end * 1000)
    assert all(0 <= row["bar"] <= 1000 for row in own(result))
    assert max(row["bar"] for row in own(result)) == 1000
    # An entry of the other table has no bar and no place on the scale.
    assert all("bar" not in row for row in others(result))
    assert len(result.payload["entries"]) == len(own(result)) + len(YEARS)


def test_t3_equal_rounded_pay_is_ordered_by_the_exact_pay() -> None:
    cells = t1_cells()
    # (3 x 6750 + 6751) / 4 = 6750.25: 6750 as clerks, and more than clerks.
    cells["2025"]["technicians"] = (3, 6750, 1, 6751)
    result = card(store_with(rows_of(cells)), {})
    groups = of_kind(result, "occupation")
    order = [row["occupation"] for row in groups]
    assert order[2:5] == ["technicians", "clerks", "service_sales"]
    facts = facts_by_id(result)
    assert facts[groups[2]["fact_id"]].value == 6750
    assert facts[groups[3]["fact_id"]].value == 6750
    assert (
        facts[groups[2]["exact_fact_id"]].value,
        facts[groups[3]["exact_fact_id"]].value,
    ) == (4, 40)
    # An exact tie falls back to the key.
    cells["2025"]["technicians"] = (30, 7000, 10, 6000)
    tied = of_kind(card(store_with(rows_of(cells)), {}), "occupation")
    assert [row["occupation"] for row in tied][2:4] == ["clerks", "technicians"]
    assert tied[2]["bar"] == tied[3]["bar"] == 205


@pytest.mark.parametrize(
    ("slot", "indicator"),
    [(1, None), (1, "paid_workers"), (1, "monthly_average_wage")],
    ids=["missing_cell", "pay_without_count", "count_without_pay"],
)
def test_t4_a_missing_cell_stops_its_year_and_its_group(
    slot: int, indicator: str | None
) -> None:
    rows = without(
        rows_of(t1_cells()), year="2023", key="clerks", slot=slot, indicator=indicator
    )
    store = store_with(rows)
    result = card(store, {"occupation": "clerks"})
    assert result.status == "OK"
    assert result.payload["period"] == "2025"
    country = {row["period"]: row for row in of_kind(result, "country")}
    assert country["2023"] == {
        "kind": "country",
        "period": "2023",
        "status": "NO_DATA",
        "reason_key": "period_incomplete",
    }
    assert figures(result, country["2022"]) == COUNTRY["2022"]
    assert figures(result, country["2024"]) == COUNTRY["2024"]
    years = {row["period"]: row for row in of_kind(result, "occupation_year")}
    assert years["2023"] == {
        "kind": "occupation_year",
        "occupation": "clerks",
        "period": "2023",
        "status": "NO_DATA",
        "reason_key": "missing_input",
    }
    assert years["2022"]["status"] == "OK"
    # Another group of the same year keeps its own figure: (41000 + 61000) / 20.
    other = card(store, {"occupation": "professionals"})
    line = next(r for r in of_kind(other, "occupation_year") if r["period"] == "2023")
    assert figures(other, line)[:2] == (5100, 20)


def test_t4_a_group_without_workers_and_a_year_of_eight_groups() -> None:
    cells = t1_cells()
    cells["2025"]["clerks"] = (0, None, 0, 6000)
    result = card(store_with(rows_of(cells)), {"occupation": "clerks"})
    assert result.payload["period"] == "2025"
    groups = of_kind(result, "occupation")
    assert groups[-1] == {
        "kind": "occupation",
        "occupation": "clerks",
        "period": "2025",
        "status": "NO_DATA",
        "reason_key": "no_workers_published",
    }
    assert [row["status"] for row in groups[:-1]] == ["OK"] * 8
    assert of_kind(result, "occupation_year")[-1] == {
        "kind": "occupation_year",
        "occupation": "clerks",
        "period": "2025",
        "status": "NO_DATA",
        "reason_key": "no_workers_published",
    }
    # The year stays complete: (3897022 - 270000) / (581 - 40) = 6704.29...
    country = of_kind(result, "country")[-1]
    assert figures(result, country)[:2] == (6704, 541)
    eight = without(rows_of(t1_cells()), year="2025", key="elementary")
    held = card(store_with(eight), {"occupation": "elementary"})
    assert held.payload["period"] == "2024"
    assert of_kind(held, "country")[-1] == {
        "kind": "country",
        "period": "2025",
        "status": "NO_DATA",
        "reason_key": "period_incomplete",
    }
    groups_2024 = of_kind(held, "occupation")
    assert {row["period"] for row in groups_2024} == {"2024"}
    assert len(groups_2024) == 9
    # 2024: eight groups at 5700 and the ninth at 6200, which leads.
    assert groups_2024[0]["occupation"] == "agriculture_fishery"
    assert figures(held, groups_2024[0])[:2] == (6200, 15)
    assert figures(held, groups_2024[1])[:2] == (5700, 20)
    assert of_kind(held, "occupation_year")[-1]["reason_key"] == "missing_input"
    absent = rows_of(t1_cells())
    for year in YEARS:
        absent = without(absent, year=year, key="clerks")
    nothing = card(store_with(absent), {})
    assert nothing.status == "NO_DATA"
    assert nothing.payload["period"] is None
    assert nothing.facts == ()
    assert {row["reason_key"] for row in own(nothing)} == {"period_incomplete"}
    assert {row.get("reason_key") for row in others(nothing)} == {"not_published"}


def test_t5_rows_of_other_table_codes_change_nothing() -> None:
    plain = card(PayStore(), {"occupation": "clerks"})
    other = t1_cells()
    for year in other:
        other[year] = {key: (7, 99000, 7, 99000) for key in other[year]}
    rows = rows_of(t1_cells())
    third = rows_of(t1_cells()) + rows_of(other, code="wage_sector", source=SOURCE_ACT)
    for code in ("wage_act", "wage_sector"):
        rows.extend(rows_of(other, code=code, source=SOURCE_ACT))
    for leaky in (False, True):
        # The rows of a code that no read asks for change nothing at all.
        unread = card(store_with(third, leaky=leaky), {"occupation": "clerks"})
        assert answer(unread) == answer(plain), leaky
        # The rows of `wage_act` reach the entries of the other table alone,
        # where this form of them is not known: no fact more, none changed.
        mixed = card(store_with(rows, leaky=leaky), {"occupation": "clerks"})
        assert present(mixed) == present(plain), leaky
        assert answer(mixed)[:2] == answer(plain)[:2]
        assert answer(mixed)[3] == answer(plain)[3]
        assert {row.get("reason_key") for row in others(mixed)} == {
            "table_form_unknown"
        }
        assert mixed.source_id == SOURCE_OCC
    store = PayStore()
    card(store, {})
    asked = [params for name, params in store.asked if name == "sector_facts_wages"]
    assert len(asked) == 2
    assert [params["table_code"] for params in asked] == ["wage_occ", "wage_act"]


@pytest.mark.parametrize(
    "extra",
    [
        wage_rows("2022", FIRST[0], "SYN-unlisted group", 4, 5000),
        wage_rows("2022", "SYN-third", LABELS["clerks"], 4, 5000),
        wage_rows("2022", FIRST[0], LABELS["clerks"], 11, None),
        wage_rows("2022", FIRST[1], LABELS["clerks"], 11, None),
        [{**wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[1], "unit": "USD"}],
        [{**wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[0], "unit": "QAR"}],
        [{**wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[0], "indicator": "x"}],
        [
            {
                **wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[0],
                "breakdown_key": f"occupation={LABELS['clerks']}",
            }
        ],
        [
            {
                **wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[0],
                "breakdown_key": "ALL",
            }
        ],
        [
            {
                **wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[0],
                "value": Decimal("2.5"),
            }
        ],
        [
            {
                **wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[1],
                "value": Decimal("-9"),
            }
        ],
        [{**wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[0], "value": "12"}],
        [
            {
                **wage_rows("2019", FIRST[1], LABELS["clerks"], 2, 9)[0],
                "breakdown_key": breakdown(FIRST[1], LABELS["clerks"])
                + "&nationality=SYN",
            }
        ],
    ],
    ids=[
        "unknown_label",
        "third_label",
        "second_row_same_form",
        "second_row_other_form",
        "unknown_unit",
        "unit_of_the_other_measure",
        "unknown_measure",
        "one_name_only",
        "no_names",
        "part_of_a_worker",
        "pay_below_nought",
        "value_not_a_number",
        "a_third_name",
    ],
)
def test_t6_an_unknown_form_ends_the_whole_answer(extra: list[dict[str, Any]]) -> None:
    result = card(store_with(rows_of(t1_cells()) + extra), {"occupation": "clerks"})
    assert result.status == "NO_DATA"
    assert result.reason == "table_form_unknown"
    assert result.facts == ()
    assert result.payload == {
        "table": "wage_occ",
        "period": None,
        "occupation": "clerks",
        "entries": CLOSED,
    }


def test_t7_each_fact_resolves_to_its_own_source_and_is_admitted() -> None:
    store = PayStore()
    result = card(store, {"occupation": "managers"})
    assert result.source_id == SOURCE_OCC
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    assert [r["source_id"] for r in lines] == [SOURCE_ACT, SOURCE_OCC]
    sources = [
        r
        for r in store.tables["source_registry"]
        if r["source_id"] in {SOURCE_ACT, SOURCE_OCC}
    ]
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert len(result.facts) == 40
    for fact in result.facts:
        assert fact.lineage_ref == "lin_" + TABLE
        assert validate_chain(fact.lineage_ref, lines, sources) is None
        chain = mount.opened(fact.fact_id, None)
        assert chain is not None
        assert chain["lineage"]["tableName"] == TABLE
        assert chain["lineage"]["sourceIds"] == [SOURCE_OCC]
        assert [s["sourceId"] for s in chain["sources"]] == [SOURCE_OCC]
        assert chain["binding"]["metricKey"] == (
            PAY if fact.unit == "qar_per_month" else WORKERS
        )
        assert chain["binding"]["qualifiers"] == result.bindings[fact.fact_id]
        assert chain["binding"]["qualifiers"]["period"] == fact.period


@pytest.mark.parametrize("cut", [SOURCE_OCC, SOURCE_ACT])
def test_t7_a_cut_chain_withholds_every_entry(cut: str) -> None:
    store = PayStore()
    store.tables["source_registry"] = [
        r for r in store.tables["source_registry"] if r["source_id"] != cut
    ]
    result = calm(store, {"occupation": "managers"})
    assert result.status == "NO_DATA"
    assert result.facts == ()
    # An answer without its chain names no source and binds nothing.
    assert result.source_id is None
    assert result.bindings == {}
    assert len(own(result)) == 21
    assert len(result.payload["entries"]) == 21 + len(YEARS)
    for row in result.payload["entries"]:
        assert row["status"] == "NO_DATA"
        assert "fact_id" not in row and "exact_fact_id" not in row and "bar" not in row
    for row in own(result):
        assert row["reason_key"] == "chain_refused"
    # This store holds no row of the other table, and its entries say so.
    assert {row.get("reason_key") for row in others(result)} == {"not_published"}


def test_t7_a_chain_of_another_source_of_the_table_is_refused() -> None:
    store = PayStore()
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if not (r["table_name"] == TABLE and r["source_id"] == SOURCE_OCC)
    ]
    result = calm(store, {})
    assert result.status == "NO_DATA"
    assert result.facts == ()
    assert {row["reason_key"] for row in own(result)} == {"chain_refused"}
    # Rows of two sources name no single source of their own.
    two = rows_of(t1_cells())
    two[0] = {**two[0], "source_id": SOURCE_ACT}
    split = card(store_with(two), {})
    assert split.facts == ()
    assert {row["reason_key"] for row in own(split)} == {"chain_refused"}
    for withheld in (result, split):
        assert {row.get("reason_key") for row in others(withheld)} == {"not_published"}
    # The release admits no pay fact under a source that is not of its table.
    good_store = PayStore()
    good = card(good_store, {})
    mount = mount_for(good_store)
    for wrong in (SOURCE_A, None):
        with pytest.raises(ValueError, match="chain_refused"):
            mount.prepare_card(dataclasses.replace(good, source_id=wrong))
    with pytest.raises(ValueError, match="chain_refused"):
        mount.prepare_card(dataclasses.replace(good, bindings={}))
    assert mount.emitted == {}


def _one_row_of_the_other() -> list[dict[str, Any]]:
    rows = rows_of(t1_cells())
    rows[-1] = {**rows[-1], "source_id": SOURCE_ACT}
    return rows


@pytest.mark.parametrize(
    "rows",
    [
        rows_of(t1_cells(), source=SOURCE_ACT),
        rows_of(t1_cells(), source="SYN-unlisted"),
        _one_row_of_the_other(),
    ],
    ids=[
        "every_row_of_the_other_publication",
        "every_row_of_an_unknown_source",
        "one_row_of_the_other_publication",
    ],
)
def test_t7_rows_of_another_source_withhold_every_entry(
    rows: list[dict[str, Any]],
) -> None:
    store = store_with(rows)
    # Both publications stay registered and in the checked chain of the table.
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    assert [r["source_id"] for r in lines] == [SOURCE_ACT, SOURCE_OCC]
    result = calm(store, {"occupation": "managers"})
    assert result.status == "NO_DATA"
    assert result.reason == "chain_refused"
    assert result.facts == ()
    assert result.source_id is None
    assert result.bindings == {}
    assert len(own(result)) == 21
    assert len(result.payload["entries"]) == 21 + len(YEARS)
    for row in result.payload["entries"]:
        assert row["status"] == "NO_DATA"
        assert "fact_id" not in row and "exact_fact_id" not in row and "bar" not in row
    for row in own(result):
        assert row["reason_key"] == "chain_refused"
    # This store holds no row of the other table, and its entries say so.
    assert {row.get("reason_key") for row in others(result)} == {"not_published"}
    # A withheld entry keeps its kind, its group and its year.
    assert [
        (row["kind"], row.get("occupation"), row["period"])
        for row in result.payload["entries"]
    ] == [
        *(("country", None, year) for year in YEARS),
        *(("occupation", group[0], "2025") for group in GROUPS_2025),
        *(("occupation_year", "managers", year) for year in YEARS),
        *(("other_table", None, year) for year in YEARS),
    ]
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert mount.emitted == {}


@given(st.data())
def test_t7_any_row_of_another_source_withholds_every_entry(
    data: st.DataObject,
) -> None:
    """Every row, or any part of the rows, under a source that is registered
    and in the chain, registered and not in it, or not registered at all."""
    rows = rows_of(t1_cells())
    wrong = data.draw(st.sampled_from((SOURCE_ACT, SOURCE_A, "SYN-unlisted")))
    marked = data.draw(
        st.one_of(
            st.just(frozenset(range(len(rows)))),
            st.frozensets(st.integers(0, len(rows) - 1), min_size=1),
        )
    )
    tagged = [
        {**row, "source_id": wrong} if index in marked else row
        for index, row in enumerate(rows)
    ]
    result = calm(store_with(tagged), {})
    assert (result.status, result.reason) == ("NO_DATA", "chain_refused")
    assert result.facts == ()
    assert result.source_id is None
    assert result.bindings == {}
    assert {row["reason_key"] for row in own(result)} == {"chain_refused"}
    assert {row.get("reason_key") for row in others(result)} == {"not_published"}


@pytest.mark.parametrize(
    "source",
    [SOURCE_ACT, "SYN-unregistered"],
    ids=["the_other_publication", "an_unregistered_source"],
)
def test_t7_a_good_answer_under_another_source_is_not_admitted(source: str) -> None:
    store = PayStore()
    good = card(store, {"occupation": "managers"})
    assert (good.status, good.source_id, len(good.facts)) == ("OK", SOURCE_OCC, 40)
    registered = {r["source_id"] for r in store.tables["source_registry"]}
    assert {SOURCE_ACT, SOURCE_OCC} <= registered
    assert "SYN-unregistered" not in registered
    mount = mount_for(store)
    # Nothing but the source is replaced.
    replaced = dataclasses.replace(good, source_id=source)
    assert (replaced.facts, replaced.bindings, replaced.payload) == (
        good.facts,
        good.bindings,
        good.payload,
    )
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(replaced)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}
    # The unchanged answer is admitted by the same mount: the source alone was
    # the fault.
    mount.prepare_card(good)()
    assert set(mount.emitted) == {fact.fact_id for fact in good.facts}


def test_t7_a_chain_that_does_not_name_the_source_admits_nothing() -> None:
    good = card(PayStore(), {"occupation": "managers"})
    assert (good.status, good.source_id, len(good.facts)) == ("OK", SOURCE_OCC, 40)
    # The same release, but the chain of its table names the other source alone.
    store = PayStore()
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if not (r["table_name"] == TABLE and r["source_id"] == SOURCE_OCC)
    ]
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(good)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


def test_t7_a_fact_that_cannot_be_built_withholds_its_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from eii_product.tools import fact_builder

    assert WORKERS in fact_builder.LABELS, "the pay card has no labels"
    monkeypatch.delitem(fact_builder.LABELS, WORKERS)
    result = calm(PayStore(), {})
    assert (result.status, result.reason, result.facts) == (
        "NO_DATA",
        "chain_refused",
        (),
    )
    assert {row["reason_key"] for row in own(result)} == {"chain_refused"}
    assert {row.get("reason_key") for row in others(result)} == {"not_published"}
    assert result.bindings == {}


def test_t7_missing_table_and_table_without_lineage() -> None:
    gone = PayStore()
    gone.tables["release_manifest"] = [
        r for r in gone.tables["release_manifest"] if r["table_name"] != TABLE
    ]
    result = card(gone, {})
    assert (result.status, result.reason) == ("NO_DATA", "missing_input")
    assert result.payload["entries"] == [
        {"status": "NO_DATA", "reason_key": "missing_input"}
    ]
    assert [name for name, _ in gone.asked] == ["public_release_manifest"]
    mount_for(gone).prepare_card(result)()
    bare = PayStore()
    bare.tables["fact_lineage"] = [
        r for r in bare.tables["fact_lineage"] if r["table_name"] != TABLE
    ]
    with pytest.raises(ValueError, match="missing_input"):
        card(bare, {})
    empty = card(store_with(rows_of(t1_cells(), code="wage_act")), {})
    assert (empty.status, empty.reason) == ("NO_DATA", "missing_input")
    assert empty.payload["entries"] == [
        {"status": "NO_DATA", "reason_key": "missing_input"}
    ]


REFUSED = [
    {"occupation": "SYN-astronauts"},
    {"occupation": "Clerks"},
    {"occupation": 7},
    {"occupation": ["clerks"]},
    {"municipality_code": "SYN-m1-secret"},
    {"occupation": "clerks", "place": "SYN-place-secret"},
    {"company": "SYN-company-secret"},
    {"person": "SYN-person-secret"},
    {"name": "SYN-name-secret"},
    {"occupation": "clerks", "period": "SYN-2031"},
]


@pytest.mark.parametrize(
    "args", REFUSED, ids=[",".join(a) + str(i) for i, a in enumerate(REFUSED)]
)
def test_t8_refusals_are_closed_and_do_not_repeat_the_sent_value(
    args: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    assert TOOL in CARD_MODELS, "the pay card is not bound"
    from eii_product.tools import pay_reads

    caplog.set_level(logging.DEBUG)
    store = PayStore()
    with pytest.raises(ValidationError):
        CARD_MODELS[TOOL].model_validate(args)
    # The closed input refuses by itself, before any lookup of what was sent.
    with pytest.raises(ArgumentError) as chosen:
        pay_reads._chosen(args)
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    # The card refuses by itself as well, whoever calls it.
    with pytest.raises(ArgumentError) as caught:
        pay_reads.run_pay(store, args)
    assert str(caught.value) == "INVALID_ARGUMENT"
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for value in args.values():
        sent = value[0] if isinstance(value, list) else value
        if sent != "clerks":
            assert str(sent) not in text
    assert "SYN-" not in text


def test_t9_both_stores_and_the_closed_lists() -> None:
    assert TOOL in tool_keys()
    assert TOOL in CARD_MODELS
    assert tool_keys().count(TOOL) == 1
    owned = {item.key: item for item in public_card_descriptors(context())}
    assert owned[TOOL].queries == (
        "public_release_manifest",
        "sector_facts_wages",
        "public_lineage_for_table",
        "sector_facts_sources",
    )
    for args in ({}, {"occupation": "elementary"}):
        left = PayStore(engine="embedded")
        right = PayStore(engine="postgres")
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


def test_t10_no_sex_in_the_whole_answer() -> None:
    store = PayStore()
    mount = mount_for(store)
    texts = []
    for args in ({}, *({"occupation": key} for key in LABELS)):
        result = card(store, args)
        mount.prepare_card(result)()
        texts.append(
            json.dumps(
                {
                    "status": result.status,
                    "reason": result.reason,
                    "payload": result.payload,
                    "facts": [wire_fact(fact) for fact in result.facts],
                    "bindings": dict(result.bindings),
                    "chains": [
                        mount.opened(fact.fact_id, None) for fact in result.facts
                    ],
                },
                ensure_ascii=False,
                default=str,
            )
        )
    text = "\n".join(texts)
    assert len(text) > 10000
    words = set(re.findall(r"[a-z]+", text.lower()))
    assert words & SEX_WORDS == set()
    for label in (*FIRST, *SECOND, "SYN-third"):
        assert label.lower() not in words
    for arabic in ("ذكور", "إناث", "الجنس", "ذكر", "أنثى"):
        assert arabic not in text
    # The refusals of an odd table name no label of a cell either.
    odd = card(
        store_with(
            rows_of(t1_cells()) + wage_rows("2022", "SYN-third", "Clerks", 4, 5000)
        ),
        {},
    )
    assert (
        set(re.findall(r"[a-z]+", json.dumps(odd.payload).lower()))
        & (SEX_WORDS | {"third"})
        == set()
    )


OTHER_TABLE = "pub_hotel_monthly"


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


def _whole_fact_of_group(
    result: Any, fact: Fact, group: str, code: str = "wage_occ", metric: str = PAY
) -> Any:
    """One fact with the identity and the binding of another group: the two
    agree with each other, so the identity alone cannot tell."""
    identity = fact_id(
        release_id=fact.release_id,
        metric_key=metric,
        geography=fact.geography,
        period=fact.period,
        qualifiers={"table_code": code, "breakdown_key": group},
    )
    bindings = {k: v for k, v in result.bindings.items() if k != fact.fact_id}
    bindings[identity] = {
        **result.bindings[fact.fact_id],
        "table_code": code,
        "breakdown_key": group,
    }
    changed = fact.model_copy(update={"fact_id": identity})
    return dataclasses.replace(
        result,
        facts=tuple(changed if f is fact else f for f in result.facts),
        bindings=bindings,
    )


# One fault each, in the binding of the country's newest pay fact (or of the
# workers behind it): everything else stays as the card answered it.
BINDING_FAULTS: dict[str, Callable[[Any, Fact, Fact], Any]] = {
    "another_unit": lambda good, pay, count: _fact_changed(good, count, unit="qar"),
    "the_unit_of_the_other_measure": lambda good, pay, count: _fact_changed(
        good, pay, unit="count"
    ),
    "another_table_code": lambda good, pay, count: _rebound(
        good, pay, table_code="wage_act"
    ),
    "the_chain_of_another_table": lambda good, pay, count: _fact_changed(
        good, pay, lineage_ref="lin_" + OTHER_TABLE
    ),
    "a_group_that_does_not_exist": lambda good, pay, count: _rebound(
        good, pay, breakdown_key="SYN-pilots"
    ),
    "a_whole_fact_of_a_group_that_does_not_exist": lambda good, pay, count: (
        _whole_fact_of_group(good, pay, "SYN-pilots")
    ),
    "a_group_that_is_not_the_facts": lambda good, pay, count: _rebound(
        good, pay, breakdown_key="clerks"
    ),
    "the_year_of_another_fact": lambda good, pay, count: _rebound(
        good, pay, period="2024"
    ),
    "no_table_code": lambda good, pay, count: _rebound(good, pay, table_code=None),
    "no_group": lambda good, pay, count: _rebound(good, pay, breakdown_key=None),
    "no_period": lambda good, pay, count: _rebound(good, pay, period=None),
    "a_further_qualifier": lambda good, pay, count: _rebound(
        good, pay, indicator="monthly_average_wage"
    ),
    "a_place_that_the_identity_refuses": lambda good, pay, count: _fact_changed(
        good, pay, geography={"kind": "national", "apportioned_from": "SYN-m1"}
    ),
}


@pytest.mark.parametrize("fault", list(BINDING_FAULTS))
def test_t11_a_binding_that_is_not_its_facts_own_is_refused(fault: str) -> None:
    store = PayStore()
    # Another table of the release whose checked chain names the same source.
    store.tables["fact_lineage"].append(lineage_row(OTHER_TABLE, SOURCE_OCC))
    good = card(store, {"occupation": "managers"})
    entry = of_kind(good, "country")[-1]
    facts = facts_by_id(good)
    pay, count = facts[entry["fact_id"]], facts[entry["exact_fact_id"]]
    assert (pay.unit, count.unit, pay.period) == ("qar_per_month", "count", "2025")
    assert good.bindings[pay.fact_id] == {
        "table_code": "wage_occ",
        "breakdown_key": ALL,
        "period": "2025",
    }
    # The unchanged answer passes on this store, and its chains open.
    passing = mount_for(store)
    passing.prepare_card(good)()
    assert set(passing.emitted) == set(facts)
    for fact in (pay, count):
        opened = passing.opened(fact.fact_id, None)
        assert opened is not None
        assert opened["lineage"]["sourceIds"] == [SOURCE_OCC]
    changed = BINDING_FAULTS[fault](good, pay, count)
    assert changed.source_id == SOURCE_OCC
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


@functools.cache
def _good_answer() -> tuple[PayStore, Any]:
    store = PayStore()
    return store, card(store, {})


@given(
    st.dictionaries(
        st.sampled_from(("table_code", "breakdown_key", "period", "indicator", "sex")),
        st.sampled_from(
            ("wage_occ", "wage_act", ALL, "clerks", "SYN-pilots", "2025", "2024", "")
        ),
    )
)
def test_t11_only_the_facts_own_qualifiers_are_admitted(
    qualifiers: dict[str, str],
) -> None:
    store, good = _good_answer()
    newest = of_kind(good, "country")[-1]["fact_id"]
    changed = dataclasses.replace(good, bindings={**good.bindings, newest: qualifiers})
    mount = mount_for(store)
    if qualifiers == {"table_code": "wage_occ", "breakdown_key": ALL, "period": "2025"}:
        mount.prepare_card(changed)()
        assert set(mount.emitted) == {fact.fact_id for fact in good.facts}
        return
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


def test_t12_a_supplied_null_is_not_an_absent_field(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from eii_product.tools import pay_reads

    caplog.set_level(logging.DEBUG)
    store = PayStore()
    with pytest.raises(ArgumentError) as chosen:
        pay_reads._chosen({"occupation": None})
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    with pytest.raises(ArgumentError) as caught:
        pay_reads.run_pay(store, {"occupation": None})
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for sent in ("occupation", "None", "null"):
        assert sent not in text
    # No field at all stays the national request.
    assert pay_reads._chosen({}) is None
    national = pay_reads.run_pay(store, {})
    assert (national.status, national.payload["occupation"]) == ("OK", None)
    assert answer(national) == answer(card(PayStore(), {}))


def test_t12_a_supplied_null_is_refused_over_http(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = PayStore()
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
        response = client.post("/api/tools/" + TOOL, json={"occupation": None})
        assert response.status_code == 422, response.status_code
        body = response.json()
        assert set(body) == {"error"}
        assert set(body["error"]) == {"code", "message_key", "error_id"}
        assert body["error"]["code"] == "INVALID_ARGUMENT"
        assert store.asked == []
        assert ledger.rows() == []
        captured = capsys.readouterr()
        output = response.text + captured.out + captured.err + caplog.text
        assert "occupation" not in output
        with pytest.raises(ValidationError):
            CARD_MODELS[TOOL].model_validate({"occupation": None})
        # No field at all stays the national request, and is answered.
        assert CARD_MODELS[TOOL].model_validate({}).model_dump(exclude_none=True) == {}
        national = client.post("/api/tools/" + TOOL, json={})
        assert national.status_code == 200, national.status_code
        assert national.json()["status"] == "OK"
        assert national.json()["payload"]["occupation"] is None
        assert {json.dumps(row["arguments"]) for row in ledger.rows()} == {"{}"}
    finally:
        ledger.close()


# The other published table of pay, by activity, beside the card's own table.
OTHER = "wage_act"
ALL_ACT = "all_activities"
COUNT_ROW, PAY_ROW = "paid_workers", "monthly_average_wage"
# Hand sums of the invented other table (pay_reads_support.OTHER_CELLS): the
# bill over the paid workers, rounded once, half up.
# 2023: (70 x 50000 + 100 x 60000) / 170 = 9500000 / 170 = 55882.35..., 55882;
#       above every mean of the first table, whose scale ends at 33000.
# 2024: (10 x 4000.5 + 40 x 6000.5 + 25 x 3000.5 + 50 x 5200.5 + 50 x 6998.5)
#       / 175 = 964987.5 / 175 = 5514.21..., 5514. Each cell rounded first
#       gives 965075 / 175 = 5514.71..., 5515; without the weights the five
#       pays give 25200.5 / 5 = 5040.1.
# 2025: (81 x 5000.5 + 200 x 8000 + 100 x 4008 + 200 x 7000) / 581
#       = 3805840.5 / 581 = 6550.5 exactly: half up 6551, half to even 6550.
# The first table has 5159, 5743 and 6707 in these years (COUNTRY).
OTHER_MEANS = {"2023": 55882, "2024": 5514, "2025": 6551}
NOT_PUBLISHED = ("2020", "2021", "2022")
ACTIVITY_WORDS = frozenset(
    "alphaworks betaworks gammaworks retail repair hire economic activity".split()
)


def others(result: Any) -> list[dict[str, Any]]:
    """The entries of the other table; an entry without a kind is none of them."""
    return [r for r in result.payload["entries"] if r.get("kind") == "other_table"]


def own(result: Any) -> list[dict[str, Any]]:
    """The entries of the card's own table: every kind but the other table's."""
    return [r for r in result.payload["entries"] if r.get("kind") != "other_table"]


def other_id(store: PayStore, year: str) -> str:
    return fact_id(
        release_id=store.release_id,
        metric_key=PAY,
        geography={"kind": "national"},
        period=year,
        qualifiers={"table_code": OTHER, "breakdown_key": ALL_ACT},
    )


def present(result: Any) -> tuple[Any, ...]:
    """What the card answered before it read the other table, value for value."""
    entries = own(result)
    kept = {
        row[name]
        for row in entries
        for name in ("fact_id", "exact_fact_id")
        if name in row
    }
    return (
        result.status,
        result.reason,
        {**result.payload, "entries": entries},
        [wire_fact(fact) for fact in result.facts if fact.fact_id in kept],
        result.source_id,
        {key: dict(value) for key, value in result.bindings.items() if key in kept},
    )


def expected_others(store: PayStore) -> list[dict[str, Any]]:
    return [
        {
            "kind": "other_table",
            "table": OTHER,
            "period": year,
            "status": "NO_DATA",
            "reason_key": "not_published",
        }
        for year in NOT_PUBLISHED
    ] + [
        {
            "kind": "other_table",
            "table": OTHER,
            "period": year,
            "status": "OK",
            "fact_id": other_id(store, year),
        }
        for year in OTHER_MEANS
    ]


@pytest.mark.parametrize("args", [{}, {"occupation": "professionals"}], ids=["{}", "g"])
def test_second_t1_hand_means_of_the_other_table(args: dict[str, Any]) -> None:
    store = BothStore()
    result = card(store, args)
    plain = card(PayStore(), args)
    assert others(result) == expected_others(store)
    # After all present entries, which stay as they are: no bar, no place in
    # the scale (2023 lies above its end) and none in the order.
    assert result.payload["entries"] == own(plain) + expected_others(store)
    assert present(result) == present(plain)
    assert {k: v for k, v in result.payload.items() if k != "entries"} == {
        "table": "wage_occ",
        "period": "2025",
        "occupation": args.get("occupation"),
    }
    facts = facts_by_id(result)
    assert len(facts) == len(plain.facts) + 3
    for year, mean in OTHER_MEANS.items():
        fact = facts[other_id(store, year)]
        assert (fact.value, fact.unit, fact.period) == (mean, "qar_per_month", year)
        assert type(fact.value) is int
        assert fact.value != COUNTRY[year][0]
        assert fact.geography == {"kind": "national"}
        assert fact.caveat_keys == ["calculated", "named_table"]
        assert (fact.provenance, fact.evidence_status) == ("public", "observed")
        assert result.bindings[fact.fact_id] == {
            "table_code": OTHER,
            "breakdown_key": ALL_ACT,
            "period": year,
        }
    # The paid workers of the other table are compared and not sent.
    assert [f.unit for f in result.facts].count("count") == len(plain.facts) // 2
    assert (result.source_id, result.other_source_id) == (SOURCE_OCC, SOURCE_ACT)


def _drawn_other(draw: st.DrawFn) -> dict[str, Cell]:
    """Cells of 2025 for one to five invented activities, with the 581 paid
    workers of the first table in all; pay to the hundredth of a riyal."""
    count = draw(st.integers(1, 5))
    size = 2 * count - 1
    cuts = sorted(draw(st.lists(st.integers(0, 581), min_size=size, max_size=size)))
    workers = [b - a for a, b in zip([0, *cuts], [*cuts, 581], strict=True)]
    cells: dict[str, Cell] = {}
    for index in range(count):
        pays: list[str | None] = []
        for held in workers[2 * index : 2 * index + 2]:
            pay = str(draw(st.decimals(min_value=0, max_value=99999, places=2)))
            pays.append(None if held == 0 and draw(st.booleans()) else pay)
        cells[f"SYN-Drawn {index} & co, 5%"] = (
            workers[2 * index],
            pays[0],
            workers[2 * index + 1],
            pays[1],
        )
    return cells


@given(st.composite(_drawn_other)(), st.integers(1, 9))
def test_second_t1_random_other_table_one_exact_mean_or_none(
    cells: dict[str, Cell], more: int
) -> None:
    _, plain = _good_answer()
    first = rows_of(t1_cells())
    result = card(store_with(first + other_rows({"2025": cells})), {})
    entry = (others(result) or [{}])[-1]
    assert (entry.get("period"), entry.get("status")) == ("2025", "OK")
    counted = [
        (Fraction(w), Fraction(Decimal(p)))
        for w1, p1, w2, p2 in cells.values()
        for w, p in ((w1, p1), (w2, p2))
        if w and p is not None
    ]
    mean = sum((w * p for w, p in counted), Fraction(0)) / 581
    assert sum(w for w, _ in counted) == 581
    assert min(p for _, p in counted) <= mean <= max(p for _, p in counted)
    fact = facts_by_id(result)[entry["fact_id"]]
    assert (fact.value, fact.unit) == (_half_up(mean), "qar_per_month")
    # However large the other mean is, the card's own part stays what it was.
    assert present(result) == present(plain)
    # Some paid workers more in one cell: no mean beside another total.
    key = next(iter(cells))
    w1, p1, w2, p2 = cells[key]
    moved = {**cells, key: (w1, p1, int(w2 or 0) + more, "1" if p2 is None else p2)}
    other = card(store_with(first + other_rows({"2025": moved})), {})
    assert others(other)[-1] == {
        "kind": "other_table",
        "table": OTHER,
        "period": "2025",
        "status": "NO_DATA",
        "reason_key": "workers_differ",
    }
    assert present(other) == present(plain)
    assert len(other.facts) == len(plain.facts)


def test_second_t2_a_year_that_the_first_table_does_not_hold_has_no_entry() -> None:
    extra = other_rows({"2019": {ACTIVITIES[0]: (1, 9000, 1, 9000)}})
    odd = [{**row, "unit": "USD"} for row in extra]
    for rows in (extra, odd):
        result = card(store_with(rows_of(t1_cells()) + other_rows() + rows), {})
        assert [row["period"] for row in others(result)] == list(YEARS)
        assert answer(result) == answer(card(BothStore(), {}))


def _k(activity: int, slot: int, year: str = "2024") -> str:
    return other_key(ACTIVITIES[activity], (FIRST, SECOND)[slot][int(year) % 2])


def _drop(
    rows: list[dict[str, Any]], key: str | None = None, indicator: str | None = None
) -> list[dict[str, Any]]:
    """The rows without those of 2024, or of one cell or one measure of it."""
    kept = [
        row
        for row in rows
        if not (
            row["period"] == "2024"
            and (key is None or row["breakdown_key"] == key)
            and (indicator is None or row["indicator"] == indicator)
        )
    ]
    assert len(kept) < len(rows)
    return kept


def _set(
    rows: list[dict[str, Any]], key: str, measure: str, **fields: Any
) -> list[dict[str, Any]]:
    """The rows with one row of 2024 changed in the fields given."""
    hit = [
        row["period"] == "2024"
        and row["breakdown_key"] == key
        and row["indicator"] == measure
        for row in rows
    ]
    assert hit.count(True) == 1
    return [{**row, **fields} if h else row for row, h in zip(rows, hit, strict=True)]


def _more(slot_label: str, workers: int, pay: int | None) -> list[dict[str, Any]]:
    """Further rows of 2024 for the first activity, under the label given."""
    return [
        {**row, "breakdown_key": other_key(ACTIVITIES[0], slot_label)}
        for row in wage_rows(
            "2024", slot_label, ACTIVITIES[0], workers, pay, code=OTHER, source=OTHER
        )
    ]


_Change = Callable[[list[dict[str, Any]]], list[dict[str, Any]]]
# One fault each in the year 2024 of the other table; 2023 and 2025 stay good.
OTHER_FAULTS: dict[str, tuple[str, _Change]] = {
    "no_row_of_the_year": ("not_published", lambda rows: _drop(rows)),
    "a_count_without_its_pay": (
        "missing_input",
        lambda rows: _drop(rows, _k(0, 1), PAY_ROW),
    ),
    "a_pay_without_its_count": (
        "missing_input",
        lambda rows: _drop(rows, _k(1, 0), COUNT_ROW),
    ),
    # The totals stay equal without it: only the rule of the two cells tells.
    "a_cell_of_nought_workers_gone": (
        "missing_input",
        lambda rows: _drop(rows, _k(2, 0)),
    ),
    "one_worker_more": (
        "workers_differ",
        lambda rows: _set(rows, _k(1, 1), COUNT_ROW, value=Decimal(51)),
    ),
    "one_worker_fewer": (
        "workers_differ",
        lambda rows: _set(rows, _k(1, 1), COUNT_ROW, value=Decimal(49)),
    ),
    # The cell of nought workers under a label that is neither of the two.
    "a_third_label": (
        "table_form_unknown",
        lambda rows: _set(
            rows,
            _k(2, 0),
            COUNT_ROW,
            breakdown_key=other_key(ACTIVITIES[2], "SYN-third"),
        ),
    ),
    "a_further_cell_under_a_third_label": (
        "table_form_unknown",
        lambda rows: rows + _more("SYN-third", 4, 9),
    ),
    # Whole, and without any paid worker: nothing to set beside 175.
    "no_worker_at_all": (
        "workers_differ",
        lambda rows: (
            _drop(rows) + other_rows({"2024": {ACTIVITIES[0]: (0, None, 0, 5000)}})
        ),
    ),
    "another_unit": (
        "table_form_unknown",
        lambda rows: _set(rows, _k(0, 0), PAY_ROW, unit="USD"),
    ),
    "the_unit_of_the_other_measure": (
        "table_form_unknown",
        lambda rows: _set(rows, _k(0, 0), COUNT_ROW, unit="QAR"),
    ),
    "an_unknown_measure": (
        "table_form_unknown",
        lambda rows: _set(rows, _k(0, 0), COUNT_ROW, indicator="x"),
    ),
    # The same cell once more, under the other form of its label.
    "a_repeated_measure": (
        "table_form_unknown",
        lambda rows: rows + _more(FIRST[1], 10, None),
    ),
    "the_key_order_of_the_first_table": (
        "table_form_unknown",
        lambda rows: _set(
            rows,
            _k(0, 0),
            COUNT_ROW,
            breakdown_key="&".join(reversed(_k(0, 0).split("&"))),
        ),
    ),
    "one_name_only": (
        "table_form_unknown",
        lambda rows: _set(
            rows, _k(0, 0), COUNT_ROW, breakdown_key=_k(0, 0).split("&")[0]
        ),
    ),
    "a_third_name": (
        "table_form_unknown",
        lambda rows: _set(
            rows, _k(0, 0), COUNT_ROW, breakdown_key=_k(0, 0) + "&nationality=SYN"
        ),
    ),
    "an_activity_without_a_label": (
        "table_form_unknown",
        lambda rows: _set(
            rows, _k(0, 0), COUNT_ROW, breakdown_key="economic_activity=&gender=Females"
        ),
    ),
    "part_of_a_worker": (
        "table_form_unknown",
        lambda rows: _set(rows, _k(0, 0), COUNT_ROW, value=Decimal("9.5")),
    ),
    "pay_below_nought": (
        "table_form_unknown",
        lambda rows: _set(rows, _k(0, 0), PAY_ROW, value=Decimal("-9")),
    ),
    "a_value_that_is_no_number": (
        "table_form_unknown",
        lambda rows: _set(rows, _k(0, 0), COUNT_ROW, value="10"),
    ),
    "a_row_of_the_other_publication": (
        "chain_refused",
        lambda rows: _set(rows, _k(0, 0), COUNT_ROW, source_id=SOURCE_OCC),
    ),
    "a_row_of_an_unknown_source": (
        "chain_refused",
        lambda rows: _set(rows, _k(0, 0), PAY_ROW, source_id="SYN-unlisted"),
    ),
}
# Two faults at once in 2024: the reason that is asked first stands.
TWO_FAULTS = {
    "the_form_before_a_missing_cell": ("a_third_label", "a_count_without_its_pay"),
    "the_form_before_the_source": ("another_unit", "a_row_of_the_other_publication"),
    "a_missing_cell_before_the_totals": ("a_pay_without_its_count", "one_worker_more"),
    "a_missing_cell_before_the_source": (
        "a_cell_of_nought_workers_gone",
        "a_row_of_an_unknown_source",
    ),
    "the_totals_before_the_source": (
        "one_worker_more",
        "a_row_of_the_other_publication",
    ),
}


def _faulty(*faults: str) -> PayStore:
    rows = other_rows()
    for fault in faults:
        rows = OTHER_FAULTS[fault][1](rows)
    return store_with(rows_of(t1_cells()) + rows)


def _one_year_withheld(result: Any, store: PayStore, reason: str) -> None:
    """2024 has the reason and no figure; 2023 and 2025 keep their means."""
    assert [(row["period"], row["status"]) for row in others(result)] == [
        *((year, "NO_DATA") for year in NOT_PUBLISHED),
        ("2023", "OK"),
        ("2024", "NO_DATA"),
        ("2025", "OK"),
    ]
    by_year = {row["period"]: row for row in others(result)}
    assert by_year["2024"] == {
        "kind": "other_table",
        "table": OTHER,
        "period": "2024",
        "status": "NO_DATA",
        "reason_key": reason,
    }
    facts = facts_by_id(result)
    assert other_id(store, "2024") not in facts
    assert other_id(store, "2024") not in result.bindings
    for year in ("2023", "2025"):
        assert by_year[year]["fact_id"] == other_id(store, year)
        assert facts[other_id(store, year)].value == OTHER_MEANS[year]


@pytest.mark.parametrize("fault", list(OTHER_FAULTS))
def test_second_t2_each_reason_stops_its_own_year_alone(fault: str) -> None:
    store = _faulty(fault)
    _one_year_withheld(
        calm(store, {"occupation": "clerks"}), store, OTHER_FAULTS[fault][0]
    )


@pytest.mark.parametrize("pair", list(TWO_FAULTS))
def test_second_t2_two_faults_give_the_reason_asked_first(pair: str) -> None:
    first_fault, second_fault = TWO_FAULTS[pair]
    assert OTHER_FAULTS[first_fault][0] != OTHER_FAULTS[second_fault][0]
    for faults in ((first_fault, second_fault), (second_fault, first_fault)):
        store = _faulty(*faults)
        _one_year_withheld(calm(store, {}), store, OTHER_FAULTS[first_fault][0])


def test_second_t2_a_year_without_the_total_of_the_first_table() -> None:
    """The first table has no total for 2024: its mean is not shown alone."""
    first = without(rows_of(t1_cells()), year="2024", key="clerks", slot=1)
    store = store_with(first + other_rows())
    result = calm(store, {})
    assert of_kind(result, "country")[4]["reason_key"] == "period_incomplete"
    _one_year_withheld(result, store, "workers_differ")
    assert present(result) == present(card(store_with(first), {}))


def test_second_t2_a_withheld_first_table_gives_no_figure_of_the_other(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def all_withheld(result: Any) -> None:
        assert [
            (row["period"], row["status"], row.get("reason_key"))
            for row in others(result)
        ] == [
            *((year, "NO_DATA", "not_published") for year in NOT_PUBLISHED),
            *((year, "NO_DATA", "chain_refused") for year in OTHER_MEANS),
        ]
        assert (result.status, result.reason) == ("NO_DATA", "chain_refused")
        assert result.facts == ()
        assert result.other_source_id is None
        assert result.bindings == {}
        assert {row["reason_key"] for row in own(result)} == {"chain_refused"}

    # Its rows stand under another source.
    under = store_with(rows_of(t1_cells(), source="SYN-unlisted") + other_rows())
    all_withheld(calm(under, {}))
    assert calm(under, {}).source_id is None
    # Its chain names the other publication alone.
    cut = BothStore()
    cut.tables["fact_lineage"] = [
        r
        for r in cut.tables["fact_lineage"]
        if not (r["table_name"] == TABLE and r["source_id"] == SOURCE_OCC)
    ]
    all_withheld(calm(cut, {}))
    # Its total cannot be built as a fact.
    from eii_product.tools import fact_builder

    monkeypatch.delitem(fact_builder.LABELS, WORKERS)
    all_withheld(calm(BothStore(), {}))


@pytest.mark.parametrize("fault", [*OTHER_FAULTS, *TWO_FAULTS])
def test_second_t3_a_fault_of_the_other_table_touches_its_own_entries_only(
    fault: str,
) -> None:
    faults = TWO_FAULTS.get(fault, (fault,))
    for args in ({}, {"occupation": "clerks"}):
        plain = card(PayStore(), args)
        result = calm(_faulty(*faults), args)
        assert len(others(result)) == len(YEARS)
        assert present(result) == present(plain)
        assert own(result) == plain.payload["entries"][: len(own(result))]
        assert result.payload["entries"][: len(own(result))] == own(result)
        for row in others(result):
            assert set(row) == (
                {"kind", "table", "period", "status", "fact_id"}
                if row["status"] == "OK"
                else {"kind", "table", "period", "status", "reason_key"}
            )
        # Every fact that the first table does not own is one of the other's.
        assert len(result.facts) == len(plain.facts) + sum(
            row["status"] == "OK" for row in others(result)
        )


def test_second_t4_the_new_fact_opens_on_its_own_publication() -> None:
    store = BothStore()
    result = card(store, {"occupation": "managers"})
    assert others(result) == expected_others(store)
    assert (result.source_id, result.other_source_id) == (SOURCE_OCC, SOURCE_ACT)
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    sources = [
        r
        for r in store.tables["source_registry"]
        if r["source_id"] in {SOURCE_ACT, SOURCE_OCC}
    ]
    hashes = {r["source_id"]: r["sha256"] for r in sources}
    assert hashes == {SOURCE_ACT: "99" * 32, SOURCE_OCC: "aa" * 32}
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert set(mount.emitted) == {fact.fact_id for fact in result.facts}
    assert len(result.facts) == 40 + 3
    for fact in result.facts:
        code = result.bindings[fact.fact_id]["table_code"]
        publication = SOURCE_ACT if code == OTHER else SOURCE_OCC
        assert fact.lineage_ref == "lin_" + TABLE
        assert validate_chain(fact.lineage_ref, lines, sources) is None
        chain = mount.opened(fact.fact_id, None)
        assert chain is not None
        assert chain["lineage"]["tableName"] == TABLE
        assert chain["lineage"]["sourceIds"] == [publication]
        assert [(s["sourceId"], s["sha256"]) for s in chain["sources"]] == [
            (publication, hashes[publication])
        ]
        assert chain["sources"][0]["datasetOrPage"].endswith(publication)
        assert chain["binding"]["qualifiers"] == result.bindings[fact.fact_id]
        assert chain["binding"]["qualifiers"]["period"] == fact.period
    for year in OTHER_MEANS:
        chain = mount.opened(other_id(store, year), None)
        assert chain is not None
        assert chain["binding"]["metricKey"] == PAY
        assert chain["binding"]["qualifiers"] == {
            "table_code": OTHER,
            "breakdown_key": ALL_ACT,
            "period": year,
        }


def test_second_t4_a_chain_cut_by_that_source_withholds_its_entries_only() -> None:
    store = BothStore()
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if not (r["table_name"] == TABLE and r["source_id"] == SOURCE_ACT)
    ]
    result = calm(store, {"occupation": "managers"})
    assert [
        (row["period"], row["status"], row.get("reason_key")) for row in others(result)
    ] == [
        *((year, "NO_DATA", "not_published") for year in NOT_PUBLISHED),
        *((year, "NO_DATA", "chain_refused") for year in OTHER_MEANS),
    ]
    for row in others(result):
        assert set(row) == {"kind", "table", "period", "status", "reason_key"}
    plain = card(PayStore(), {"occupation": "managers"})
    assert present(result) == present(plain)
    assert [fact.fact_id for fact in result.facts] == [f.fact_id for f in plain.facts]
    assert (result.status, result.source_id, result.other_source_id) == (
        "OK",
        SOURCE_OCC,
        None,
    )
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert set(mount.emitted) == {fact.fact_id for fact in plain.facts}
    # A year that has no figure anyway keeps its own reason beside the cut.
    store.tables[TABLE] = _drop(store.tables[TABLE], _k(2, 0))
    gone = {row["period"]: row.get("reason_key") for row in others(calm(store, {}))}
    assert (gone["2023"], gone["2024"], gone["2025"]) == (
        "chain_refused",
        "missing_input",
        "chain_refused",
    )


@pytest.mark.parametrize("cut", [SOURCE_OCC, SOURCE_ACT])
def test_second_t4_a_broken_chain_of_the_table_withholds_both(cut: str) -> None:
    store = BothStore()
    store.tables["source_registry"] = [
        r for r in store.tables["source_registry"] if r["source_id"] != cut
    ]
    result = calm(store, {"occupation": "managers"})
    assert [(row["period"], row.get("reason_key")) for row in others(result)] == [
        *((year, "not_published") for year in NOT_PUBLISHED),
        *((year, "chain_refused") for year in OTHER_MEANS),
    ]
    assert (result.status, result.facts, result.bindings) == ("NO_DATA", (), {})
    assert (result.source_id, result.other_source_id) == (None, None)
    assert {row["reason_key"] for row in own(result)} == {"chain_refused"}


# One fault each in a fact of an answer that holds both tables: which fact,
# then what is changed. `whole` gives the fact the identity of its changed
# binding, so the identity alone cannot tell.
SECOND_FAULTS: dict[str, tuple[str, dict[str, Any]]] = {
    "the_new_fact_under_the_source_of_the_first": ("new", {"source": SOURCE_OCC}),
    "the_new_fact_under_an_unregistered_source": ("new", {"source": "SYN-unlisted"}),
    "the_new_fact_under_no_source": ("new", {"source": None}),
    "the_new_fact_under_the_table_code_of_the_first": ("new", {"code": "wage_occ"}),
    "the_whole_new_fact_under_the_table_code_of_the_first": (
        "new",
        {"code": "wage_occ", "whole": True},
    ),
    "the_new_fact_under_a_group_of_occupations": ("new", {"group": "clerks"}),
    "the_whole_new_fact_under_a_group_of_occupations": (
        "new",
        {"group": "clerks", "whole": True},
    ),
    "the_whole_new_fact_under_all_occupations": ("new", {"group": ALL, "whole": True}),
    "a_fact_of_the_first_under_the_source_of_the_other": (
        "first",
        {"source": SOURCE_ACT},
    ),
    "a_fact_of_the_first_under_all_activities": ("first", {"group": ALL_ACT}),
    "a_whole_fact_of_the_first_under_all_activities": (
        "first",
        {"group": ALL_ACT, "whole": True},
    ),
    "a_whole_fact_of_the_first_under_the_table_code_of_the_other": (
        "first",
        {"code": OTHER, "whole": True},
    ),
    # The paid workers of the other table are compared and never sent.
    "the_whole_workers_of_the_first_as_those_of_the_other": (
        "count",
        {"code": OTHER, "group": ALL_ACT, "whole": True},
    ),
}


def _both_answer() -> tuple[PayStore, Any, dict[str, Fact]]:
    """A good answer with both tables and three of its facts: the newest mean
    of the other table, and the country's newest mean with its workers."""
    store = BothStore()
    good = card(store, {"occupation": "managers"})
    assert [row["status"] for row in others(good)] == ["NO_DATA"] * 3 + ["OK"] * 3
    facts = facts_by_id(good)
    country = of_kind(good, "country")[-1]
    picked = {
        "new": facts[others(good)[-1]["fact_id"]],
        "first": facts[country["fact_id"]],
        "count": facts[country["exact_fact_id"]],
    }
    assert good.bindings[picked["new"].fact_id]["table_code"] == OTHER
    return store, good, picked


def _changed_binding(
    bound: dict[str, str], code: str | None = None, group: str | None = None
) -> dict[str, str]:
    changes = {"table_code": code, "breakdown_key": group}
    return {**bound, **{k: v for k, v in changes.items() if v is not None}}


@pytest.mark.parametrize("fault", list(SECOND_FAULTS))
def test_second_t5_a_fact_of_one_table_under_the_other_is_not_admitted(
    fault: str,
) -> None:
    store, good, picked = _both_answer()
    which, change = SECOND_FAULTS[fault]
    fact = picked[which]
    bound = _changed_binding(
        good.bindings[fact.fact_id], change.get("code"), change.get("group")
    )
    changed = good
    if change.get("whole"):
        metric = PAY if fact.unit == "qar_per_month" else WORKERS
        changed = _whole_fact_of_group(
            good, fact, bound["breakdown_key"], bound["table_code"], metric
        )
    elif bound != good.bindings[fact.fact_id]:
        changed = _rebound(good, fact, **bound)
    if "source" in change:
        name = "other_source_id" if which == "new" else "source_id"
        changed = dataclasses.replace(changed, **{name: change["source"]})
    assert changed != good
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}
    # The unchanged answer is admitted by the same mount.
    mount.prepare_card(good)()
    assert set(mount.emitted) == {f.fact_id for f in good.facts}


@pytest.mark.parametrize("fault", list(SECOND_FAULTS))
def test_second_t5_the_same_fact_is_refused_when_it_is_opened(fault: str) -> None:
    """The same at a later opening, had such a fact ever been let in."""
    store, good, picked = _both_answer()
    which, change = SECOND_FAULTS[fault]
    mount = mount_for(store)
    mount.prepare_card(good)()
    fact, declared = mount.emitted[picked[which].fact_id]
    # The unchanged fact opens on its own publication.
    opened = mount.opened(fact.fact_id, None)
    assert opened is not None
    assert opened["lineage"]["sourceIds"] == [
        SOURCE_ACT if which == "new" else SOURCE_OCC
    ]
    bound = _changed_binding(
        dict(declared.qualifiers), change.get("code"), change.get("group")
    )
    update: dict[str, Any] = {"qualifiers": bound}
    if "source" in change:
        update["rowSourceId"] = change["source"]
    elif change.get("code"):
        # A whole fact of the other table code comes under that code's source.
        update["rowSourceId"] = SOURCE_ACT if change["code"] == OTHER else SOURCE_OCC
    moved = fact
    if change.get("whole"):
        moved = fact.model_copy(
            update={
                "fact_id": fact_id(
                    release_id=fact.release_id,
                    metric_key=declared.metricKey,
                    geography=fact.geography,
                    period=fact.period,
                    qualifiers={k: bound[k] for k in ("table_code", "breakdown_key")},
                )
            }
        )
    mount.emitted[moved.fact_id] = (moved, declared.model_copy(update=update))
    with pytest.raises(ValueError) as caught:
        mount.opened(moved.fact_id, None)
    assert caught.value.args == ("chain_refused",)


def test_second_t6_keys_as_the_release_writes_them() -> None:
    rows = other_rows()
    store = store_with(rows_of(t1_cells()) + rows)
    result = card(store, {})
    assert others(result) == expected_others(store)
    # Names in sorted order, each label with its percent signs.
    assert sorted(
        {row["breakdown_key"] for row in rows if row["period"] == "2024"}
    ) == [
        "economic_activity=SYN-Alphaworks%2C%20retail%20%26%20repair&gender=Females",
        "economic_activity=SYN-Alphaworks%2C%20retail%20%26%20repair&gender=Males",
        "economic_activity=SYN-Betaworks%20%3D%2050%25%20hire&gender=Females",
        "economic_activity=SYN-Betaworks%20%3D%2050%25%20hire&gender=Males",
        "economic_activity=SYN-Gammaworks&gender=Females",
        "economic_activity=SYN-Gammaworks&gender=Males",
    ]
    assert {quote(label, safe="") for label in ACTIVITIES} == {
        row["breakdown_key"].split("&")[0].split("=")[1] for row in rows
    }
    assert facts_by_id(result)[other_id(store, "2024")].value == 5514
    # Letter case and doubled spaces do not make another activity.
    loud = [
        {
            **row,
            "breakdown_key": other_key(
                "  ".join(ACTIVITIES[0].upper().split(" ")), FIRST[0]
            ),
        }
        if row["breakdown_key"] == _k(0, 0)
        else row
        for row in rows
    ]
    assert loud != rows
    same_store = store_with(rows_of(t1_cells()) + loud)
    assert others(card(same_store, {})) == expected_others(same_store)
    # The whole year in the order of the first table's keys: an unknown form.
    turned = [
        {**row, "breakdown_key": "&".join(reversed(row["breakdown_key"].split("&")))}
        if row["period"] == "2024"
        else row
        for row in rows
    ]
    assert turned[-1] == rows[-1] and turned != rows
    odd_store = store_with(rows_of(t1_cells()) + turned)
    _one_year_withheld(calm(odd_store, {}), odd_store, "table_form_unknown")


def test_second_t7_both_stores_and_the_closed_lists() -> None:
    owned = {item.key: item for item in public_card_descriptors(context())}
    for args in ({}, {"occupation": "elementary"}):
        left = BothStore(engine="embedded")
        right = BothStore(engine="postgres")
        results = (card(left, args), card(right, args))
        assert others(results[0]) == expected_others(left)
        assert answer(results[0]) == answer(results[1])
        assert left.asked == right.asked
        # The other table comes through the card's own packaged read: the
        # closed list of its reads is the same, and one read more is made.
        assert {name for name, _ in left.asked} == set(owned[TOOL].queries)
        assert [
            params["table_code"]
            for name, params in left.asked
            if name == "sector_facts_wages"
        ] == ["wage_occ", OTHER]
        runs = [owned[TOOL].run(store, args) for store in (left, right)]
        assert runs[0].engine != runs[1].engine
        assert dataclasses.replace(runs[0], engine="") == dataclasses.replace(
            runs[1], engine=""
        )
        assert len(runs[0].facts) == len(results[0].facts) == (40 if args else 30) + 3
    # A store that forgets the code hands every row to both reads.
    leaky = store_with(rows_of(t1_cells()) + other_rows(), leaky=True)
    assert answer(card(leaky, {})) == answer(card(BothStore(), {}))
    kinds = [
        row["kind"]
        for row in card(BothStore(), {"occupation": "clerks"}).payload["entries"]
    ]
    assert kinds == (
        ["country"] * 6
        + ["occupation"] * 9
        + ["occupation_year"] * 6
        + ["other_table"] * 6
    )


def _wire(result: Any, mount: Any = None) -> str:
    return json.dumps(
        {
            "status": result.status,
            "reason": result.reason,
            "payload": result.payload,
            "facts": [wire_fact(fact) for fact in result.facts],
            "bindings": {key: dict(value) for key, value in result.bindings.items()},
            "sources": [result.source_id, getattr(result, "other_source_id", None)],
            "chains": []
            if mount is None
            else [mount.opened(fact.fact_id, None) for fact in result.facts],
        },
        ensure_ascii=False,
        default=str,
    )


def test_second_t8_no_sex_and_no_activity_leave_the_module() -> None:
    store = BothStore()
    mount = mount_for(store)
    texts = []
    for args in ({}, *({"occupation": key} for key in LABELS)):
        result = card(store, args)
        mount.prepare_card(result)()
        texts.append(_wire(result, mount))
    for fault in (*OTHER_FAULTS, *TWO_FAULTS):
        texts.append(_wire(calm(_faulty(*TWO_FAULTS.get(fault, (fault,))), {})))
    text = "\n".join(texts)
    assert text.count('"kind": "other_table"') == 6 * (
        10 + len(OTHER_FAULTS) + len(TWO_FAULTS)
    )
    words = set(re.findall(r"[a-z]+", text.lower()))
    assert words & SEX_WORDS == set()
    assert words & ACTIVITY_WORDS == set()
    for label in (*FIRST, *SECOND, "SYN-third", *ACTIVITIES):
        assert label.lower() not in text.lower()
    assert "%" not in text
    for arabic in ("ذكور", "إناث", "الجنس", "ذكر", "أنثى", "النشاط"):
        assert arabic not in text
