"""A withheld residents figure gives no length to its peers. Invented rows only."""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

import pytest
from product.tests.market_reads_support import M1, M3
from product.tests.residents_reads_support import (
    TABLES,
    ResidentsStore,
    answer,
    entries,
    population_tables,
)

from eii_product.store.protocol import EngineName
from eii_product.tools.residents_reads import ResidentsResult

ENGINES = ("embedded", "postgres")
# table, the refused row, the question, how many entries of the card are withheld
CASES: dict[str, tuple[str, dict[str, str], str | None, int]] = {
    "country year": (TABLES[0], {"municipality_code": M3, "period": "2022"}, None, 1),
    "town year": (TABLES[0], {"municipality_code": M3, "period": "2022"}, M3, 1),
    "town of the last year": (
        TABLES[0],
        {"municipality_code": M3, "period": "2025"},
        None,
        2,
    ),
    "age by sex": (
        TABLES[2],
        {
            "municipality_code": M3,
            "period": "2023",
            "age_group": "80 +",
            "sex": "male",
        },
        None,
        1,
    ),
    "age by sex of a town": (
        TABLES[2],
        {
            "municipality_code": M3,
            "period": "2023",
            "age_group": "80 +",
            "sex": "male",
        },
        M3,
        1,
    ),
}
# the same questions, and one age, whose entry holds an amount and a share
MIXED = CASES | {
    "age": (
        TABLES[1],
        {"municipality_code": M3, "period": "2024", "age_group": "80 +"},
        None,
        1,
    )
}


def served(
    engine: EngineName,
    table: str,
    where: dict[str, str],
    town: str | None,
    amount: int | Decimal,
    source: str | None,
) -> ResidentsResult:
    tables = population_tables()
    (row,) = [
        r for r in tables[table] if all(r[key] == part for key, part in where.items())
    ]
    row["value"] = amount
    if source is not None:
        row["source_id"] = source
    args = {"municipality_code": town} if town else {}
    result = answer(ResidentsStore(tables, engine), **args)
    assert isinstance(result, ResidentsResult)
    return result


def shown(
    result: ResidentsResult,
) -> list[tuple[dict[str, Any], list[tuple[object, str, tuple[str, ...]]]]]:
    """Every surviving entry in its order, with its amounts and its files."""
    facts = {f.fact_id: f for f in result.facts}
    return [
        (
            entry,
            [
                (
                    facts[entry[key]].value,
                    facts[entry[key]].unit,
                    result.sources[entry[key]],
                )
                for key in ("fact_id", "share_fact_id")
                if key in entry
            ],
        )
        for entry in entries(result)
        if entry["status"] == "OK"
    ]


def refused_entries_keep_nothing(result: ResidentsResult) -> None:
    """No number, amount, share or length; no fact leaves without its shown entry."""
    rows = entries(result)
    for entry in rows:
        if entry["status"] != "OK":
            kept = {"bar", "value", "share", "fact_id", "share_fact_id"} & entry.keys()
            assert not kept
            assert all(type(part) is str for part in entry.values())
    named = [
        entry[key]
        for entry in rows
        for key in ("fact_id", "share_fact_id")
        if key in entry
    ]
    assert sorted(f.fact_id for f in result.facts) == sorted(named)


def lengths_are_right(result: ResidentsResult) -> None:
    """Each drawn length against the largest amount that is itself shown."""
    facts = {f.fact_id: f for f in result.facts}
    groups = defaultdict(list)
    for entry in entries(result):
        if entry["status"] == "OK":
            value = facts[entry["fact_id"]].value
            assert isinstance(value, Decimal)
            amount = Fraction(value)
            groups[entry["kind"]].append((amount, entry["bar"]))
    assert groups
    for kind, pairs in groups.items():
        end = max(amount for amount, _ in pairs)
        for amount, bar in pairs:
            exact = amount * 1000 / end
            whole = Decimal(exact.numerator) / Decimal(exact.denominator)
            assert bar == int(whole.quantize(Decimal(1), ROUND_HALF_UP)), kind


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("name", CASES)
def test_a_withheld_amount_moves_no_surviving_figure(
    engine: EngineName, name: str
) -> None:
    table, where, town, withheld = CASES[name]
    seen = []
    for amount in (1, 5000, 90000):
        result = served(engine, table, where, town, amount, "SYN-undeclared")
        gone = [e for e in entries(result) if e["status"] != "OK"]
        assert [(e["status"], e["reason_key"]) for e in gone] == [
            ("NO_DATA", "source_missing")
        ] * withheld
        if name == "town of the last year":
            assert [e["kind"] for e in gone] == ["country_year", "municipality"]
        refused_entries_keep_nothing(result)
        assert len(shown(result)) >= 2
        seen.append(shown(result))
    assert seen[0] == seen[1] == seen[2]


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("name", CASES)
def test_a_length_is_measured_against_a_shown_amount(
    engine: EngineName, name: str
) -> None:
    table, where, town, _ = CASES[name]
    lengths_are_right(served(engine, table, where, town, 5000, "SYN-undeclared"))


@pytest.mark.parametrize("engine", ENGINES)
def test_an_amount_that_is_no_whole_count_gives_no_length_either(
    engine: EngineName,
) -> None:
    table, where, town, _ = CASES["town of the last year"]
    result = served(engine, table, where, town, Decimal("5000.25"), None)
    gone = [e for e in entries(result) if e["status"] != "OK"]
    assert [e["reason_key"] for e in gone] == ["chain_refused"] * 2
    lengths_are_right(result)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("name", MIXED)
def test_a_refused_entry_beside_sound_ones_carries_no_number_and_no_length(
    engine: EngineName, name: str
) -> None:
    table, where, town, withheld = MIXED[name]
    result = served(engine, table, where, town, Decimal("5000.25"), None)
    rows = entries(result)
    gone = [e for e in rows if e["status"] != "OK"]
    assert [(e["status"], e["reason_key"]) for e in gone] == [
        ("NO_DATA", "chain_refused")
    ] * withheld
    refused_entries_keep_nothing(result)
    kinds = {e["kind"] for e in gone}
    assert all(any(e["kind"] == kind for e in rows if e not in gone) for kind in kinds)
    assert all(f.unit == "percent" or f.value % 1 == 0 for f in result.facts)
    lengths_are_right(result)


@pytest.mark.parametrize("engine", ENGINES)
def test_a_refused_part_of_a_whole_takes_every_age_with_it(engine: EngineName) -> None:
    where = {"municipality_code": M3, "period": "2024", "age_group": "80 +"}
    for amount in (1, 5000):
        result = served(engine, TABLES[1], where, None, amount, "SYN-undeclared")
        ages = entries(result, "age")
        assert [(e["status"], e["reason_key"]) for e in ages] == [
            ("NO_DATA", "source_missing")
        ] * 4
        refused_entries_keep_nothing(result)
        other = served(engine, TABLES[1], where, M1, amount, "SYN-undeclared")
        assert all(e["status"] == "OK" for e in entries(other))


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("name", CASES)
def test_sound_rows_keep_their_lengths(engine: EngineName, name: str) -> None:
    from eii_core.calc.residents_reads import age_entries, survey_entries

    table, where, town, _ = CASES[name]
    result = served(engine, table, where, town, 5000, None)
    tables = population_tables()
    for row in tables[table]:
        if all(row[key] == part for key, part in where.items()):
            row["value"] = 5000
    places = [town] if town else sorted({r["municipality_code"] for r in tables[table]})
    _, survey = survey_entries(tables[TABLES[0]], places, town)
    _, ages = age_entries(tables[TABLES[1]], places, sex=False)
    _, sexes = age_entries(tables[TABLES[2]], places, sex=True)
    rows = entries(result)
    assert all(e["status"] == "OK" for e in rows)
    expected = (*survey, *ages, *sexes)
    assert [e["bar"] for e in rows] == [e["bar"] for e in expected]
    facts = {f.fact_id: f.value for f in result.facts}
    for slot, key in (("value", "fact_id"), ("share", "share_fact_id")):
        assert [facts[e[key]] if key in e else None for e in rows] == [
            e.get(slot) for e in expected
        ]
    lengths_are_right(result)
