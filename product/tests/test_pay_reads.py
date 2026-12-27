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
    FIRST,
    LABELS,
    SECOND,
    SOURCE_ACT,
    SOURCE_OCC,
    TABLE,
    YEARS,
    Cell,
    PayStore,
    breakdown,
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
    assert len(payload["entries"]) == 15
    facts = facts_by_id(result)
    for row in payload["entries"]:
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
    assert all(0 <= row["bar"] <= 1000 for row in result.payload["entries"])
    assert max(row["bar"] for row in result.payload["entries"]) == 1000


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
    assert {row["reason_key"] for row in nothing.payload["entries"]} == {
        "period_incomplete"
    }


def test_t5_rows_of_other_table_codes_change_nothing() -> None:
    plain = card(PayStore(), {"occupation": "clerks"})
    other = t1_cells()
    for year in other:
        other[year] = {key: (7, 99000, 7, 99000) for key in other[year]}
    rows = rows_of(t1_cells())
    for code in ("wage_act", "wage_sector"):
        rows.extend(rows_of(other, code=code, source=SOURCE_ACT))
    for leaky in (False, True):
        mixed = card(store_with(rows, leaky=leaky), {"occupation": "clerks"})
        assert answer(mixed) == answer(plain), leaky
        assert mixed.source_id == SOURCE_OCC
    store = PayStore()
    card(store, {})
    asked = [params for name, params in store.asked if name == "sector_facts_wages"]
    assert len(asked) == 1
    assert asked[0]["table_code"] == "wage_occ"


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
    assert len(result.payload["entries"]) == 21
    for row in result.payload["entries"]:
        assert (row["status"], row["reason_key"]) == ("NO_DATA", "chain_refused")
        assert "fact_id" not in row and "exact_fact_id" not in row and "bar" not in row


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
    assert {row["reason_key"] for row in result.payload["entries"]} == {"chain_refused"}
    # Rows of two sources name no single source of their own.
    two = rows_of(t1_cells())
    two[0] = {**two[0], "source_id": SOURCE_ACT}
    split = card(store_with(two), {})
    assert split.facts == ()
    assert {row["reason_key"] for row in split.payload["entries"]} == {"chain_refused"}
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
    assert len(result.payload["entries"]) == 21
    for row in result.payload["entries"]:
        assert (row["status"], row["reason_key"]) == ("NO_DATA", "chain_refused")
        assert "fact_id" not in row and "exact_fact_id" not in row and "bar" not in row
    # A withheld entry keeps its kind, its group and its year.
    assert [
        (row["kind"], row.get("occupation"), row["period"])
        for row in result.payload["entries"]
    ] == [
        *(("country", None, year) for year in YEARS),
        *(("occupation", group[0], "2025") for group in GROUPS_2025),
        *(("occupation_year", "managers", year) for year in YEARS),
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
    assert {row["reason_key"] for row in result.payload["entries"]} == {"chain_refused"}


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
    assert {row["reason_key"] for row in result.payload["entries"]} == {"chain_refused"}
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


def _whole_fact_of_group(result: Any, fact: Fact, group: str) -> Any:
    """One fact with the identity and the binding of another group: the two
    agree with each other, so the identity alone cannot tell."""
    identity = fact_id(
        release_id=fact.release_id,
        metric_key=PAY,
        geography=fact.geography,
        period=fact.period,
        qualifiers={"table_code": "wage_occ", "breakdown_key": group},
    )
    bindings = {k: v for k, v in result.bindings.items() if k != fact.fact_id}
    bindings[identity] = {**result.bindings[fact.fact_id], "breakdown_key": group}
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
