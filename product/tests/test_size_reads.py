"""The business size card: establishments and employees by activity and size.

All rows, sources and figures are invented. An establishment is a site.
"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
import json
import logging
from collections.abc import Callable
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path
from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from product.tests.market_reads_support import (
    SOURCE_A,
    context,
    facts_by_id,
    lineage_row,
)
from product.tests.public_http_support import Client
from product.tests.size_reads_support import (
    CODES,
    ENERGY,
    HOTELS,
    QUERY,
    SERVICES,
    T1_SIZES,
    TABLE,
    TRANSPORT,
    TWO,
    WORDS,
    SizeStore,
    Year,
    band_rows,
    cell_rows,
    size_row,
    sized,
    source_of,
    store_with,
    t1_rows,
    without,
)
from product.tests.test_market_reads import mount_for
from pydantic import ValidationError

from eii_core.facts import Fact, fact_id, validate_chain
from eii_product.api.app import create_app
from eii_product.api.release import Artefact
from eii_product.api.results import wire_fact
from eii_product.ledger.local import LocalLedger
from eii_product.store.registry import PACKAGED, require_query
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.public_context_tools import CARD_MODELS, run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys

TOOL = "business_size_sheet"
EST = "size_establishments"
EMP = "size_employees"
EST_SHARE = "size_establishments_share"
EMP_SHARE = "size_employees_share"
RATIO = "size_employees_per_establishment"
UNIT_OF = {
    EST: "count",
    EMP: "count",
    EST_SHARE: "percent",
    EMP_SHARE: "percent",
    RATIO: "ratio",
}
RATIO_KIND = "per_establishment"
PAIR = {"table_code": HOTELS, "activity": "561"}
# The newest year of the hotels pair, as the stored rows name it.
Y2022 = dict(table_code=HOTELS, activity_key="561", period="2022")
BANDS = ["under_10", "10_or_more"]
WORKED = ["calculated", "named_table"]
STORED = ["named_table"]
NUMBER_KEYS = {
    "fact_id",
    "exact_fact_id",
    "establishments_share_fact_id",
    "employees_share_fact_id",
    "bar",
}


def reads() -> Any:
    assert importlib.util.find_spec("eii_product.tools.size_reads") is not None, (
        "the size card is not there"
    )
    return importlib.import_module("eii_product.tools.size_reads")


def card(store: SizeStore, args: dict[str, Any]) -> Any:
    assert TOOL in CARD_MODELS, "the size card is not bound"
    parsed = CARD_MODELS[TOOL].model_validate(args).model_dump(exclude_none=True)
    return run_card(store, TOOL, parsed, context())


def calm(store: SizeStore, args: dict[str, Any]) -> Any:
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


def shown(result: Any, entry: dict[str, Any]) -> dict[str, Any]:
    """What an entry shows: its kind, where it stands and every value it holds."""
    facts = facts_by_id(result)
    out: dict[str, Any] = {
        key: entry[key]
        for key in ("kind", "table_code", "activity", "band", "period", "status")
        if key in entry
    }
    names = (
        {"fact_id": "ratio"}
        if entry.get("kind") == RATIO_KIND
        else {
            "fact_id": "establishments",
            "exact_fact_id": "employees",
            "establishments_share_fact_id": "establishments_share",
            "employees_share_fact_id": "employees_share",
        }
    )
    for key, name in names.items():
        if key in entry:
            out[name] = facts[entry[key]].value
    for key in ("bar", "reason_key"):
        if key in entry:
            out[key] = entry[key]
    return out


def answer(result: Any) -> tuple[Any, ...]:
    return (
        result.status,
        result.reason,
        result.payload,
        tuple((f.fact_id, str(f.value), f.unit, f.period) for f in result.facts),
    )


def serialised(result: Any) -> str:
    """Everything of an answer that could be sent or kept, as one text."""
    return json.dumps(
        {
            "status": result.status,
            "reason": result.reason,
            "payload": result.payload,
            "facts": [wire_fact(fact) for fact in result.facts],
            "bindings": {
                key: dataclasses.asdict(bound)
                for key, bound in getattr(result, "bindings", {}).items()
            },
        },
        ensure_ascii=False,
        default=str,
    )


def withheld(result: Any, reason: str, *, kinds: list[str]) -> None:
    """Every entry is withheld for one reason and shows no number."""
    assert (result.status, result.reason) == ("NO_DATA", reason)
    assert result.facts == ()
    assert result.bindings == {}
    assert [row["kind"] for row in result.payload["entries"]] == kinds
    for row in result.payload["entries"]:
        assert (row["status"], row["reason_key"]) == ("NO_DATA", reason)
        assert NUMBER_KEYS & set(row) == set()


# --- T1: hand figures -------------------------------------------------------


def test_t1_hand_figures_of_a_chosen_pair() -> None:
    result = card(SizeStore(), PAIR)
    assert result.status == "OK" and result.reason is None
    payload = result.payload
    assert (payload["table_code"], payload["activity"], payload["period"]) == (
        HOTELS,
        "561",
        "2022",
    )
    assert set(payload) == {"table_code", "activity", "period", "entries"}
    assert [shown(result, row) for row in payload["entries"]] == [
        # 351 of 400 establishments is 87.75 percent and 49 of 400 is 12.25
        # percent: each half of a tenth goes up. The scale ends at the 500
        # establishments of 2019: 351 / 500 and 49 / 500 of a thousand.
        dict(
            kind="size",
            band="under_10",
            period="2022",
            status="OK",
            establishments=351,
            employees=1470,
            establishments_share=D("87.8"),
            employees_share=D("30.0"),
            bar=702,
        ),
        dict(
            kind="size",
            band="10_or_more",
            period="2022",
            status="OK",
            establishments=49,
            employees=3430,
            establishments_share=D("12.3"),
            employees_share=D("70.0"),
            bar=98,
        ),
        dict(kind="year", period="2018", status="OK")
        | dict(establishments=400, employees=4000, bar=800),
        dict(kind="year", period="2019", status="OK")
        | dict(establishments=500, employees=4500, bar=1000),
        dict(kind="year", period="2020", status="OK")
        | dict(establishments=360, employees=3200, bar=720),
        dict(kind="year", period="2021", status="OK")
        | dict(establishments=400, employees=4000, bar=800),
        dict(kind="year", period="2022", status="OK")
        | dict(establishments=400, employees=4900, bar=800),
        # 4900 employees in 400 establishments is 12.25 for each: 12.3.
        dict(kind="per_establishment", period="2022", status="OK")
        | dict(ratio=D("12.3")),
    ]
    under, over = of_kind(result, "size")
    assert set(under) == {
        "kind",
        "band",
        "period",
        "status",
        *NUMBER_KEYS,
    }
    assert set(of_kind(result, "year")[0]) == {
        "kind",
        "period",
        "status",
        "fact_id",
        "exact_fact_id",
        "bar",
    }
    assert set(of_kind(result, "per_establishment")[0]) == {
        "kind",
        "period",
        "status",
        "fact_id",
    }
    assert len(result.facts) == len(facts_by_id(result)) == 19
    facts = facts_by_id(result)
    # What each id of an entry is: its metric, its unit and how it came about.
    expected = {
        under["fact_id"]: (EST, "under_10", STORED, "Establishments"),
        under["exact_fact_id"]: (EMP, "under_10", STORED, "Employees"),
        over["establishments_share_fact_id"]: (
            EST_SHARE,
            "10_or_more",
            WORKED,
            "Share of establishments",
        ),
        over["employees_share_fact_id"]: (
            EMP_SHARE,
            "10_or_more",
            WORKED,
            "Share of employees",
        ),
        of_kind(result, "year")[-1]["fact_id"]: (EST, "all", WORKED, "Establishments"),
        of_kind(result, "year")[-1]["exact_fact_id"]: (EMP, "all", WORKED, "Employees"),
        of_kind(result, "per_establishment")[0]["fact_id"]: (
            RATIO,
            "all",
            WORKED,
            "Employees per establishment",
        ),
    }
    for key, (metric, band, caveats, label) in expected.items():
        fact = facts[key]
        assert fact.unit == UNIT_OF[metric]
        assert fact.caveat_keys == caveats
        assert fact.label_en == label
        assert fact.geography == {"kind": "national"}
        assert (fact.provenance, fact.evidence_status) == ("public", "observed")
        assert fact.period == "2022"
        assert fact.fact_id == fact_id(
            release_id=fact.release_id,
            metric_key=metric,
            geography={"kind": "national"},
            period="2022",
            qualifiers={"table_code": HOTELS, "activity": "561", "size_class": band},
        )
    for fact in result.facts:
        assert "named_table" in fact.caveat_keys
        assert fact.geography == {"kind": "national"}


def test_t1_hand_figures_without_a_pair() -> None:
    result = card(SizeStore(), {})
    assert result.status == "OK" and result.reason is None
    payload = result.payload
    assert (payload["table_code"], payload["activity"], payload["period"]) == (
        None,
        None,
        None,
    )
    # By table and then by activity; all sizes together in the newest complete
    # year of each pair. The bulletin without sizes stores its totals itself.
    assert [shown(result, row) for row in payload["entries"]] == [
        dict(kind="activity", table_code=code, activity=activity, period=period)
        | dict(status="OK", establishments=establishments, employees=employees)
        for code, activity, period, establishments, employees in (
            (SERVICES, "SYN-69", "2021", 50, 625),
            (TWO, "561", "2021", 10, 100),
            (TWO, "SYN-10", "2021", 30, 200),
            (HOTELS, "551", "2022", 18, 660),
            (HOTELS, "561", "2022", 400, 4900),
            (HOTELS, "SYN-87", "2022", 160, 2000),
        )
    ]
    assert set(payload["entries"][0]) == {
        "kind",
        "table_code",
        "activity",
        "period",
        "status",
        "fact_id",
        "exact_fact_id",
    }
    facts = facts_by_id(result)
    assert len(result.facts) == len(facts) == 12
    stored = payload["entries"][0]
    assert facts[stored["fact_id"]].caveat_keys == STORED
    assert facts[payload["entries"][1]["fact_id"]].caveat_keys == WORKED
    # The total of a pair is one fact, whichever answer shows it.
    chosen = card(SizeStore(), PAIR)
    assert payload["entries"][4]["fact_id"] == of_kind(chosen, "year")[-1]["fact_id"]


def test_t1_the_other_pairs_by_hand() -> None:
    # 2020 has no row: it stands between its neighbours as not published.
    result = card(SizeStore(), {"table_code": TWO, "activity": "SYN-10"})
    assert result.payload["period"] == "2021"
    assert [shown(result, row) for row in result.payload["entries"]] == [
        dict(kind="size", band="under_10", period="2021", status="OK")
        | dict(establishments=25, employees=75)
        | dict(establishments_share=D("83.3"), employees_share=D("37.5"), bar=833),
        dict(kind="size", band="10_or_more", period="2021", status="OK")
        | dict(establishments=5, employees=125)
        | dict(establishments_share=D("16.7"), employees_share=D("62.5"), bar=167),
        dict(kind="year", period="2019", status="OK")
        | dict(establishments=25, employees=200, bar=833),
        dict(kind="year", period="2020", status="NO_DATA", reason_key="not_published"),
        dict(kind="year", period="2021", status="OK")
        | dict(establishments=30, employees=200, bar=1000),
        # 200 employees in 30 establishments is 6.67 for each.
        dict(kind="per_establishment", period="2021", status="OK")
        | dict(ratio=D("6.7")),
    ]


def test_t1_the_fixture_of_mth_87_through_the_card_and_its_functions() -> None:
    size = importlib.import_module("eii_core.calc.size_reads")
    employees = [D(200), D(260), D(330), D(1210)]
    assert [size.share_percent(part, size.total(employees)) for part in employees] == [
        D("10.0"),
        D("13.0"),
        D("16.5"),
        D("60.5"),
    ]
    sites = size.total([D(100), D(40), D(15), D(5)])
    assert size.per_establishment(size.total(employees), sites) == D("12.5")
    # The same totals through the card: 2000 employees in 160 establishments,
    # 1210 of them in the band of ten and more.
    result = card(SizeStore(), {"table_code": HOTELS, "activity": "SYN-87"})
    under, over = (shown(result, row) for row in of_kind(result, "size"))
    assert (under["employees_share"], over["employees_share"]) == (
        D("39.5"),
        D("60.5"),
    )
    assert (under["establishments_share"], over["establishments_share"]) == (
        D("96.9"),
        D("3.1"),
    )
    ratio = of_kind(result, "per_establishment")[0]
    assert facts_by_id(result)[ratio["fact_id"]].value == D("12.5")


# --- T2: a random table -----------------------------------------------------


def _half_up(value: F, places: int) -> D:
    """The oracle of the test: integer arithmetic only."""
    scaled = value * 10**places
    whole = (2 * scaled.numerator + scaled.denominator) // (2 * scaled.denominator)
    return D(whole).scaleb(-places)


_SITES = st.one_of(st.sampled_from([0, 0, 1, 2, 49, 351]), st.integers(0, 10**6))
_STAFF = st.one_of(st.sampled_from([0, 0, 1, 10]), st.integers(0, 10**7))
_CELL = st.one_of(
    st.none(),
    st.tuples(st.one_of(st.none(), _SITES), _STAFF),
    st.tuples(_SITES, _STAFF),
    st.tuples(_SITES, _STAFF),
    st.tuples(_SITES, _STAFF),
)
_YEARS = st.dictionaries(
    st.sampled_from([str(year) for year in range(2015, 2023)]),
    st.tuples(_CELL, _CELL),
    min_size=1,
    max_size=5,
)


@given(_YEARS)
def test_t2_a_random_table_adds_up_rounds_once_and_keeps_its_order(
    years: dict[str, Year],
) -> None:
    rows = sized({(HOTELS, "SYN-r"): years})
    assume(rows)
    result = calm(store_with(rows), {"table_code": HOTELS, "activity": "SYN-r"})
    facts = facts_by_id(result)
    held = sorted({row["period"] for row in rows})
    complete = [
        year
        for year in held
        if all(cell is not None and None not in cell for cell in years[year])
    ]
    newest = complete[-1] if complete else None
    assert result.payload["period"] == newest
    assert (result.status == "OK") == bool(result.facts)
    totals = {
        year: tuple(sum(cell[index] for cell in years[year]) for index in (0, 1))
        for year in complete
    }
    barred: list[tuple[int, int]] = []
    spans = [str(year) for year in range(int(held[0]), int(held[-1]) + 1)]
    year_rows = of_kind(result, "year")
    assert [row["period"] for row in year_rows] == spans
    for row in year_rows:
        year = row["period"]
        if year not in complete:
            reason = "period_incomplete" if year in held else "not_published"
            assert (row["status"], row["reason_key"]) == ("NO_DATA", reason)
        elif totals[year][0] == 0 and totals[year][1] > 0:
            assert (row["status"], row["reason_key"]) == ("NO_DATA", "no_denominator")
        else:
            # The bands add up to the total of the year.
            assert facts[row["fact_id"]].value == totals[year][0]
            assert facts[row["exact_fact_id"]].value == totals[year][1]
            barred.append((totals[year][0], row["bar"]))
    sizes = of_kind(result, "size")
    ratio = of_kind(result, "per_establishment")[0]
    assert [row["band"] for row in sizes] == BANDS
    if newest is None:
        for row in (*sizes, ratio):
            assert (row["status"], row["reason_key"], row["period"]) == (
                "NO_DATA",
                "period_incomplete",
                None,
            )
    else:
        sites, staff = totals[newest]
        for row, cell in zip(sizes, years[newest], strict=True):
            assert row["period"] == newest
            if sites == 0 or staff == 0 or (cell[0] == 0 and cell[1] > 0):
                assert (row["status"], row["reason_key"]) == (
                    "NO_DATA",
                    "no_denominator",
                )
                continue
            assert facts[row["fact_id"]].value == cell[0]
            assert facts[row["exact_fact_id"]].value == cell[1]
            # Each share is the exact part of the pair's own total, rounded once.
            assert facts[row["establishments_share_fact_id"]].value == _half_up(
                F(cell[0], sites) * 100, 1
            )
            assert facts[row["employees_share_fact_id"]].value == _half_up(
                F(cell[1], staff) * 100, 1
            )
            barred.append((cell[0], row["bar"]))
        if sites == 0:
            assert (ratio["status"], ratio["reason_key"]) == (
                "NO_DATA",
                "no_denominator",
            )
        else:
            assert facts[ratio["fact_id"]].value == _half_up(F(staff, sites), 1)
    # The bars keep the order of the exact values, on one scale.
    for row in result.payload["entries"]:
        assert ("bar" in row) == (row["status"] == "OK" and row["kind"] != RATIO_KIND)
    end = max((value for value, _ in barred), default=0)
    for value, bar in barred:
        assert bar == (0 if end == 0 else _half_up(F(value, end) * 1000, 0))
        for other, other_bar in barred:
            if value <= other:
                assert bar <= other_bar


# --- T3: the edges of the bands ---------------------------------------------


@pytest.mark.parametrize("code", list(WORDS), ids=[c[-12:] for c in WORDS])
def test_t3_every_stored_text_reads_into_its_band(code: str) -> None:
    rows = band_rows(code, "SYN-a", "2021", ((7, 30), (3, 70)))
    assert [row["size_class"] for row in rows] == [
        WORDS[code][0],
        WORDS[code][0],
        WORDS[code][1],
        WORDS[code][1],
    ]
    result = card(store_with(rows), {"table_code": code, "activity": "SYN-a"})
    assert [shown(result, row) for row in of_kind(result, "size")] == [
        dict(kind="size", band="under_10", period="2021", status="OK")
        | dict(establishments=7, employees=30)
        | dict(establishments_share=D("70.0"), employees_share=D("30.0"), bar=700),
        dict(kind="size", band="10_or_more", period="2021", status="OK")
        | dict(establishments=3, employees=70)
        | dict(establishments_share=D("30.0"), employees_share=D("70.0"), bar=300),
    ]


def test_t3_ten_employees_belong_to_ten_or_more_and_to_nothing_else() -> None:
    table = reads().BANDS
    assert set(table) == set(CODES)
    for code, (fewer, ten_and_more) in WORDS.items():
        # One text for each band and no third: ten is in the upper band alone.
        assert table[code] == {fewer: "under_10", ten_and_more: "10_or_more"}
        assert "10" in ten_and_more
        assert [text for text, band in table[code].items() if band == "10_or_more"] == [
            ten_and_more
        ]
    assert table[SERVICES] == {"all": "all"}
    assert reads().ROW_SOURCES == {code: source_of(code) for code in CODES}
    assert reads().ROW_SOURCES[HOTELS] == "sec_hr_size"
    assert reads().ROW_SOURCES[TWO] == "est_size_act/" + TWO


# A near miss of each kind: another case, a space, a text of another wording,
# a text that holds a known one, the word of another table, an unknown code.
UNKNOWN_TEXTS = {
    "another_case": (TWO, "establishments with less than 10 employees"),
    "a_space_after": (TWO, "Establishments with Less than 10 Employees "),
    "the_wording_of_another_bulletin": (TWO, "Less than 10 Employees"),
    "a_text_that_holds_a_known_one": (
        ENERGY,
        "Establishments with Less than 10 Employees",
    ),
    "the_sign_wording_elsewhere": (ENERGY, "Establishments with <10 Employee"),
    "the_key_of_the_hotels_table": (TRANSPORT, "under_10"),
    "all_in_a_table_with_sizes": (HOTELS, "all"),
    "a_size_in_the_table_without": (SERVICES, "under_10"),
    "a_third_class": (HOTELS, "50_or_more"),
    "an_empty_text": (HOTELS, ""),
}


@pytest.mark.parametrize("name", list(UNKNOWN_TEXTS))
def test_t3_an_unknown_text_ends_the_pair_closed(name: str) -> None:
    code, text = UNKNOWN_TEXTS[name]
    # A complete year in the texts of the table, and one more row beside it.
    rows = (
        cell_rows(code, "SYN-a", "all", "2021", (9, 90))
        if code == SERVICES
        else band_rows(code, "SYN-a", "2021", ((7, 30), (3, 70)))
    )
    good = card(store_with(rows), {"table_code": code, "activity": "SYN-a"})
    assert good.status == "OK"
    rows = [*rows, *t1_rows(), size_row(code, "SYN-a", text, "2021", "employees", 5)]
    result = calm(store_with(rows), {"table_code": code, "activity": "SYN-a"})
    kinds = ["size", "year", "per_establishment"]
    withheld(
        result,
        "size_class_unknown",
        kinds=kinds if code == SERVICES else ["size", *kinds],
    )
    assert result.payload["period"] is None
    # The other pairs of the table are answered as before.
    listed = calm(store_with(rows), {})
    mine = [
        row
        for row in listed.payload["entries"]
        if (row["table_code"], row["activity"]) == (code, "SYN-a")
    ]
    assert mine == [
        dict(kind="activity", table_code=code, activity="SYN-a", period=None)
        | dict(status="NO_DATA", reason_key="size_class_unknown")
    ]
    assert len(listed.facts) == 12


def test_t3_a_table_code_that_the_card_does_not_know_ends_closed() -> None:
    rows = [
        *t1_rows(),
        size_row("SYN-new-bulletin", "SYN-a", "under_10", "2021", "employees", 5),
    ]
    result = calm(
        store_with(rows), {"table_code": "SYN-new-bulletin", "activity": "SYN-a"}
    )
    withheld(
        result,
        "size_class_unknown",
        kinds=["size", "size", "year", "per_establishment"],
    )


# --- T4: what is missing ----------------------------------------------------


@pytest.mark.parametrize(
    "gone",
    [
        dict(size_class="10_or_more"),
        dict(size_class="under_10", indicator="employees"),
        dict(size_class="10_or_more", indicator="establishments"),
    ],
    ids=["a_band", "an_indicator", "the_other_indicator"],
)
def test_t4_an_incomplete_year_has_no_total_and_is_not_the_newest(
    gone: dict[str, str],
) -> None:
    result = card(store_with(without(t1_rows(), **Y2022, **gone)), PAIR)
    assert result.payload["period"] == "2021"
    assert [shown(result, row) for row in result.payload["entries"]] == [
        dict(kind="size", band="under_10", period="2021", status="OK")
        | dict(establishments=320, employees=1000)
        | dict(establishments_share=D("80.0"), employees_share=D("25.0"), bar=640),
        dict(kind="size", band="10_or_more", period="2021", status="OK")
        | dict(establishments=80, employees=3000)
        | dict(establishments_share=D("20.0"), employees_share=D("75.0"), bar=160),
        dict(kind="year", period="2018", status="OK")
        | dict(establishments=400, employees=4000, bar=800),
        dict(kind="year", period="2019", status="OK")
        | dict(establishments=500, employees=4500, bar=1000),
        dict(kind="year", period="2020", status="OK")
        | dict(establishments=360, employees=3200, bar=720),
        dict(kind="year", period="2021", status="OK")
        | dict(establishments=400, employees=4000, bar=800),
        dict(kind="year", period="2022", status="NO_DATA")
        | dict(reason_key="period_incomplete"),
        dict(kind="per_establishment", period="2021", status="OK")
        | dict(ratio=D("10.0")),
    ]
    listed = card(store_with(without(t1_rows(), **Y2022, **gone)), {})
    assert shown(listed, listed.payload["entries"][4]) == dict(
        kind="activity", table_code=HOTELS, activity="561", period="2021"
    ) | dict(status="OK", establishments=400, employees=4000)


def test_t4_a_missing_year_is_not_published_and_no_year_is_complete() -> None:
    rows = without(t1_rows(), table_code=HOTELS, activity_key="561", period="2020")
    result = card(store_with(rows), PAIR)
    assert [shown(result, row) for row in of_kind(result, "year")][2] == dict(
        kind="year", period="2020", status="NO_DATA", reason_key="not_published"
    )
    assert result.payload["period"] == "2022"
    # Every year of the pair lacks a band: nothing is the newest complete year.
    rows = without(t1_rows(), table_code=HOTELS, activity_key="551")
    rows += band_rows(HOTELS, "551", "2021", ((10, 40), None))
    rows += band_rows(HOTELS, "551", "2022", ((12, None), (6, 610)))
    result = calm(store_with(rows), {"table_code": HOTELS, "activity": "551"})
    assert (result.status, result.reason) == ("NO_DATA", "period_incomplete")
    assert result.facts == ()
    assert result.payload["period"] is None
    assert result.payload["entries"] == [
        dict(kind="size", band="under_10", period=None, status="NO_DATA")
        | dict(reason_key="period_incomplete"),
        dict(kind="size", band="10_or_more", period=None, status="NO_DATA")
        | dict(reason_key="period_incomplete"),
        dict(kind="year", period="2021", status="NO_DATA")
        | dict(reason_key="period_incomplete"),
        dict(kind="year", period="2022", status="NO_DATA")
        | dict(reason_key="period_incomplete"),
        dict(kind="per_establishment", period=None, status="NO_DATA")
        | dict(reason_key="period_incomplete"),
    ]
    listed = card(store_with(rows), {})
    assert listed.payload["entries"][3] == dict(
        kind="activity", table_code=HOTELS, activity="551", period=None
    ) | dict(status="NO_DATA", reason_key="period_incomplete")


def test_t4_a_bulletin_with_all_alone_has_no_size() -> None:
    result = card(SizeStore(), {"table_code": SERVICES, "activity": "SYN-69"})
    assert result.status == "OK"
    assert result.payload["period"] == "2021"
    assert [shown(result, row) for row in result.payload["entries"]] == [
        dict(kind="size", band="all", period="2021", status="NO_DATA")
        | dict(reason_key="no_size_published"),
        dict(kind="year", period="2020", status="OK")
        | dict(establishments=40, employees=500, bar=800),
        dict(kind="year", period="2021", status="OK")
        | dict(establishments=50, employees=625, bar=1000),
        dict(kind="per_establishment", period="2021", status="OK")
        | dict(ratio=D("12.5")),
    ]
    facts = facts_by_id(result)
    newest = of_kind(result, "year")[-1]
    # The stored total is not worked out; the ratio is.
    assert facts[newest["fact_id"]].caveat_keys == STORED
    ratio = of_kind(result, "per_establishment")[0]
    assert facts[ratio["fact_id"]].caveat_keys == WORKED
    # Without its employees the year is incomplete, also without sizes.
    rows = without(t1_rows(), table_code=SERVICES, period="2021", indicator="employees")
    result = card(store_with(rows), {"table_code": SERVICES, "activity": "SYN-69"})
    assert result.payload["period"] == "2020"
    assert of_kind(result, "year")[-1] == dict(
        kind="year", period="2021", status="NO_DATA", reason_key="period_incomplete"
    )


def test_t4_establishments_of_nought_give_no_share_and_no_ratio() -> None:
    # No establishment at all, and employees all the same.
    rows = [*t1_rows(), *band_rows(HOTELS, "SYN-0", "2022", ((0, 30), (0, 70)))]
    result = calm(store_with(rows), {"table_code": HOTELS, "activity": "SYN-0"})
    withheld(
        result,
        "no_denominator",
        kinds=["size", "size", "year", "per_establishment"],
    )
    assert result.payload["period"] == "2022"
    listed = card(store_with(rows), {})
    assert listed.payload["entries"][-2] == dict(
        kind="activity", table_code=HOTELS, activity="SYN-0", period="2022"
    ) | dict(status="NO_DATA", reason_key="no_denominator")
    # Establishments without any employee: the counts stand, no share of
    # employees can, and the ratio is nought.
    rows = [*t1_rows(), *band_rows(HOTELS, "SYN-0", "2022", ((4, 0), (1, 0)))]
    result = card(store_with(rows), {"table_code": HOTELS, "activity": "SYN-0"})
    assert [shown(result, row) for row in result.payload["entries"]] == [
        dict(kind="size", band="under_10", period="2022", status="NO_DATA")
        | dict(reason_key="no_denominator"),
        dict(kind="size", band="10_or_more", period="2022", status="NO_DATA")
        | dict(reason_key="no_denominator"),
        dict(kind="year", period="2022", status="OK")
        | dict(establishments=5, employees=0, bar=1000),
        dict(kind="per_establishment", period="2022", status="OK")
        | dict(ratio=D("0.0")),
    ]
    # One band holds employees and no establishment: that band alone is withheld.
    rows = [*t1_rows(), *band_rows(HOTELS, "SYN-0", "2022", ((0, 30), (2, 70)))]
    result = card(store_with(rows), {"table_code": HOTELS, "activity": "SYN-0"})
    assert [shown(result, row) for row in of_kind(result, "size")] == [
        dict(kind="size", band="under_10", period="2022", status="NO_DATA")
        | dict(reason_key="no_denominator"),
        dict(kind="size", band="10_or_more", period="2022", status="OK")
        | dict(establishments=2, employees=70)
        | dict(establishments_share=D("100.0"), employees_share=D("70.0"), bar=1000),
    ]
    # Nought of both in a whole year is a published count of nought.
    rows = [*t1_rows(), *band_rows(HOTELS, "SYN-0", "2022", ((0, 0), (0, 0)))]
    result = card(store_with(rows), {"table_code": HOTELS, "activity": "SYN-0"})
    assert [shown(result, row) for row in result.payload["entries"]] == [
        dict(kind="size", band="under_10", period="2022", status="NO_DATA")
        | dict(reason_key="no_denominator"),
        dict(kind="size", band="10_or_more", period="2022", status="NO_DATA")
        | dict(reason_key="no_denominator"),
        dict(kind="year", period="2022", status="OK")
        | dict(establishments=0, employees=0, bar=0),
        dict(kind="per_establishment", period="2022", status="NO_DATA")
        | dict(reason_key="no_denominator"),
    ]


ODD_ROWS = {
    "a_second_row_for_one_cell": size_row(
        HOTELS, "561", "under_10", "2022", "employees", 5
    ),
    "a_period_that_is_no_year": size_row(
        HOTELS, "561", "under_10", "2022-01", "employees", 5
    ),
    "a_count_with_a_fraction": size_row(
        HOTELS, "SYN-b", "under_10", "2022", "employees", D("5.5")
    ),
    "a_count_below_nought": size_row(
        HOTELS, "SYN-b", "under_10", "2022", "employees", -5
    ),
    "a_value_that_is_no_number": {
        **size_row(HOTELS, "SYN-b", "under_10", "2022", "employees", 5),
        "value": "5",
    },
}


@pytest.mark.parametrize("name", list(ODD_ROWS))
def test_t4_a_table_outside_the_stored_form_ends_the_whole_answer(name: str) -> None:
    store = store_with([*t1_rows(), ODD_ROWS[name]])
    for args in ({}, PAIR):
        result = calm(store, args)
        assert (result.status, result.reason) == ("NO_DATA", "table_form_unknown")
        assert result.facts == ()
        assert result.payload["entries"] == [
            {"status": "NO_DATA", "reason_key": "table_form_unknown"}
        ]
        assert result.payload["period"] is None


# --- T5: two tables with one activity code ----------------------------------


def test_t5_two_tables_with_the_same_activity_code_are_never_mixed() -> None:
    both = SizeStore()
    assert {
        row["table_code"]
        for row in both.tables[TABLE]
        if row["activity_key"] == "561" and row["period"] == "2021"
    } == {HOTELS, TWO}
    hotels = card(both, PAIR)
    bulletin = card(both, {"table_code": TWO, "activity": "561"})
    # 2021 by hand, each from its own table: 320 + 80 and 7 + 3 establishments.
    assert shown(hotels, of_kind(hotels, "year")[3]) == dict(
        kind="year", period="2021", status="OK"
    ) | dict(establishments=400, employees=4000, bar=800)
    assert [shown(bulletin, row) for row in bulletin.payload["entries"]] == [
        dict(kind="size", band="under_10", period="2021", status="OK")
        | dict(establishments=7, employees=30)
        | dict(establishments_share=D("70.0"), employees_share=D("30.0"), bar=700),
        dict(kind="size", band="10_or_more", period="2021", status="OK")
        | dict(establishments=3, employees=70)
        | dict(establishments_share=D("30.0"), employees_share=D("70.0"), bar=300),
        dict(kind="year", period="2021", status="OK")
        | dict(establishments=10, employees=100, bar=1000),
        dict(kind="per_establishment", period="2021", status="OK")
        | dict(ratio=D("10.0")),
    ]
    # Without the rows of the other table each answer is the same answer.
    alone = store_with(without(t1_rows(), table_code=TWO))
    assert answer(card(alone, PAIR)) == answer(hotels)
    alone = store_with(without(t1_rows(), table_code=HOTELS))
    assert answer(card(alone, {"table_code": TWO, "activity": "561"})) == answer(
        bulletin
    )
    # The facts of the two pairs are different facts, each under its own table.
    assert set(facts_by_id(hotels)) & set(facts_by_id(bulletin)) == set()
    for result, code in ((hotels, HOTELS), (bulletin, TWO)):
        for bound in result.bindings.values():
            assert bound.qualifiers["table_code"] == code
            assert bound.source == source_of(code)
    listed = card(both, {})
    assert [
        (row["table_code"], shown(listed, row)["establishments"])
        for row in listed.payload["entries"]
        if row["activity"] == "561"
    ] == [(TWO, 10), (HOTELS, 400)]


def test_t5_compensation_is_not_read() -> None:
    asked = SizeStore()
    plain = card(asked, PAIR)
    assert [params for name, params in asked.asked if name == QUERY] == [
        {"indicators": ["establishments", "employees"]}
    ]
    # A store that hands over the compensation rows changes nothing.
    rows = [
        *t1_rows(),
        size_row(HOTELS, "561", "under_10", "2022", "compensation", 999),
        size_row(HOTELS, "561", "all", "2022", "compensation", 999, unit="qar"),
    ]
    leaky = store_with(rows, leaky=True)
    assert answer(card(leaky, PAIR)) == answer(plain)
    assert answer(card(leaky, {})) == answer(card(SizeStore(), {}))


# --- T6: the unit decides ---------------------------------------------------

# Values that stand nowhere else in an answer.
SECRET_SITES = 7654321
SECRET_STAFF = 9876543


def _unit_rows(unit: str, *, every: bool = True) -> list[dict[str, Any]]:
    """The first table and one bulletin pair whose rows carry another unit."""
    pair = band_rows(
        TWO,
        "SYN-u",
        "2021",
        ((SECRET_SITES, SECRET_STAFF), (SECRET_SITES + 1, SECRET_STAFF + 1)),
        unit=unit,
    )
    if not every:
        pair = [{**row, "unit": "count"} for row in pair[:-1]] + pair[-1:]
    earlier = band_rows(TWO, "SYN-u", "2019", ((11, 22), (33, 44)))
    return [*t1_rows(), *earlier, *pair]


@pytest.mark.parametrize(
    "unit",
    ["to_be_confirmed", "SYN-unit", "persons", "establishments", "Count", "count ", ""],
)
@pytest.mark.parametrize("every", [True, False], ids=["every_row", "one_row"])
def test_t6_another_unit_shows_no_count_no_share_and_no_bar(
    unit: str, every: bool
) -> None:
    store = store_with(_unit_rows(unit, every=every))
    result = calm(store, {"table_code": TWO, "activity": "SYN-u"})
    withheld(
        result,
        "unit_unconfirmed",
        kinds=["size", "size", "year", "year", "year", "per_establishment"],
    )
    assert [row["period"] for row in of_kind(result, "year")] == [
        "2019",
        "2020",
        "2021",
    ]
    listed = calm(store, {})
    assert [row for row in listed.payload["entries"] if row["activity"] == "SYN-u"] == [
        dict(kind="activity", table_code=TWO, activity="SYN-u", period="2021")
        | dict(status="NO_DATA", reason_key="unit_unconfirmed")
    ]
    # The other pairs are shown; the withheld value stands nowhere.
    assert len(listed.facts) == 12
    for sent in (result, listed):
        text = serialised(sent)
        for secret in (SECRET_SITES, SECRET_STAFF, SECRET_SITES + 1, SECRET_STAFF + 1):
            assert str(secret) not in text
    # Not the years with a confirmed unit either: the pair is withheld whole.
    assert "bar" not in json.dumps(result.payload)
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert mount.emitted == {}


def test_t6_the_real_units_of_the_release_as_the_build_stores_them() -> None:
    """The hotels table stores `count`; every bulletin stores `to_be_confirmed`."""
    unit = "to_be_confirmed"
    rows = sized({k: v for k, v in T1_SIZES.items() if k[0] == HOTELS})
    rows += sized({k: v for k, v in T1_SIZES.items() if k[0] != HOTELS}, unit=unit)
    rows += cell_rows(SERVICES, "SYN-69", "all", "2021", (50, 625), unit=unit)
    listed = card(store_with(rows), {})
    assert [
        (row["table_code"], row["status"], row.get("reason_key"))
        for row in listed.payload["entries"]
    ] == [
        (SERVICES, "NO_DATA", "unit_unconfirmed"),
        (TWO, "NO_DATA", "unit_unconfirmed"),
        (TWO, "NO_DATA", "unit_unconfirmed"),
        (HOTELS, "OK", None),
        (HOTELS, "OK", None),
        (HOTELS, "OK", None),
    ]
    # The bulletin without sizes is withheld for its unit, in each entry.
    result = card(store_with(rows), {"table_code": SERVICES, "activity": "SYN-69"})
    withheld(result, "unit_unconfirmed", kinds=["size", "year", "per_establishment"])
    assert of_kind(result, "size")[0]["band"] == "all"


# --- T7: the chain of each fact ---------------------------------------------


def _metric_of(result: Any) -> dict[str, str]:
    """The metric that each fact id of an answer stands for, by its entry key."""
    metrics: dict[str, str] = {}
    for row in result.payload["entries"]:
        if row["status"] != "OK":
            continue
        if row["kind"] == RATIO_KIND:
            metrics[row["fact_id"]] = RATIO
            continue
        metrics[row["fact_id"]] = EST
        metrics[row["exact_fact_id"]] = EMP
        if row["kind"] == "size":
            metrics[row["establishments_share_fact_id"]] = EST_SHARE
            metrics[row["employees_share_fact_id"]] = EMP_SHARE
    return metrics


@pytest.mark.parametrize(
    "args",
    [PAIR, {"table_code": TWO, "activity": "SYN-10"}, {}],
    ids=["hotels", "a_bulletin", "every_pair"],
)
def test_t7_each_fact_resolves_to_the_source_of_its_own_rows_and_is_admitted(
    args: dict[str, str],
) -> None:
    store = SizeStore()
    result = card(store, args)
    lines = [r for r in store.tables["fact_lineage"] if r["table_name"] == TABLE]
    # Eight publications stand under the table; the hotels table is the last.
    assert [r["source_id"] for r in sorted(lines, key=lambda r: r["source_id"])] == (
        sorted(source_of(code) for code in CODES)
    )
    assert sorted(source_of(code) for code in CODES)[-1] == source_of(HOTELS)
    sources = [
        r
        for r in store.tables["source_registry"]
        if r["source_id"] in {source_of(code) for code in CODES}
    ]
    metrics = _metric_of(result)
    assert set(metrics) == set(facts_by_id(result)) == set(result.bindings)
    assert len(result.facts) == {2: 19 if args == PAIR else 13, 0: 12}[len(args)]
    # What the read binds, before anything is admitted.
    for fact in result.facts:
        bound = result.bindings[fact.fact_id]
        code = bound.qualifiers["table_code"]
        assert bound.source == source_of(code)
        assert bound.metric == metrics[fact.fact_id]
        assert set(bound.qualifiers) == {
            "table_code",
            "activity",
            "size_class",
            "period",
        }
        assert bound.qualifiers["period"] == fact.period
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert set(mount.emitted) == set(metrics)
    for fact in result.facts:
        code = result.bindings[fact.fact_id].qualifiers["table_code"]
        assert fact.lineage_ref == "lin_" + TABLE
        assert validate_chain(fact.lineage_ref, lines, sources) is None
        chain = mount.opened(fact.fact_id, None)
        assert chain is not None
        assert chain["lineage"]["tableName"] == TABLE
        assert chain["lineage"]["sourceIds"] == [source_of(code)]
        assert [s["sourceId"] for s in chain["sources"]] == [source_of(code)]
        assert chain["binding"]["metricKey"] == metrics[fact.fact_id]
        assert chain["binding"]["qualifiers"] == dict(
            result.bindings[fact.fact_id].qualifiers
        )
        assert chain["binding"]["qualifiers"]["period"] == fact.period
        assert UNIT_OF[metrics[fact.fact_id]] == fact.unit
        # The declared table and source are not sent with the binding.
        assert set(chain["binding"]) == {"metricKey", "presentation", "qualifiers"}


@pytest.mark.parametrize("cut", [HOTELS, TWO], ids=["its_own", "another_of_the_table"])
def test_t7_a_cut_chain_withholds_every_entry(cut: str) -> None:
    store = SizeStore()
    store.tables["source_registry"] = [
        r for r in store.tables["source_registry"] if r["source_id"] != source_of(cut)
    ]
    result = calm(store, PAIR)
    withheld(
        result,
        "chain_refused",
        kinds=["size", "size", *["year"] * 5, "per_establishment"],
    )
    # A withheld entry keeps its kind, its band and its year.
    assert [(r.get("band"), r["period"]) for r in result.payload["entries"]] == [
        ("under_10", "2022"),
        ("10_or_more", "2022"),
        *((None, str(year)) for year in range(2018, 2023)),
        (None, "2022"),
    ]
    listed = calm(store, {})
    assert listed.facts == ()
    assert {row["reason_key"] for row in listed.payload["entries"]} == {"chain_refused"}
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert mount.emitted == {}


def test_t7_a_chain_that_names_another_source_of_the_table_is_refused() -> None:
    store = SizeStore()
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if not (r["table_name"] == TABLE and r["source_id"] == source_of(HOTELS))
    ]
    # The chain of the table is whole, and names seven other publications.
    result = calm(store, PAIR)
    withheld(
        result,
        "chain_refused",
        kinds=["size", "size", *["year"] * 5, "per_establishment"],
    )
    # The pairs whose own publication the chain names are answered.
    listed = calm(store, {})
    assert [
        (row["table_code"], row["status"], row.get("reason_key"))
        for row in listed.payload["entries"]
    ] == [
        (SERVICES, "OK", None),
        (TWO, "OK", None),
        (TWO, "OK", None),
        (HOTELS, "NO_DATA", "chain_refused"),
        (HOTELS, "NO_DATA", "chain_refused"),
        (HOTELS, "NO_DATA", "chain_refused"),
    ]
    # A good answer of another release is not admitted under this chain.
    good = card(SizeStore(), PAIR)
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(good)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


@pytest.mark.parametrize("metric", [EST, EMP, EST_SHARE, EMP_SHARE, RATIO])
def test_t7_a_fact_that_cannot_be_built_withholds_its_entry(
    metric: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_product.tools import fact_builder

    assert metric in fact_builder.LABELS, "the size card has no labels"
    monkeypatch.delitem(fact_builder.LABELS, metric)
    result = calm(SizeStore(), PAIR)
    reasons = [row.get("reason_key") for row in result.payload["entries"]]
    shares = metric in (EST_SHARE, EMP_SHARE)
    assert reasons == [
        *(["chain_refused"] * 2 if metric != RATIO else [None] * 2),
        *([None] * 5 if shares or metric == RATIO else ["chain_refused"] * 5),
        "chain_refused" if metric == RATIO else None,
    ]
    for row in result.payload["entries"]:
        if row["status"] == "NO_DATA":
            assert NUMBER_KEYS & set(row) == set()
    # No fact of a withheld entry is left over, and none is bound.
    assert set(facts_by_id(result)) == set(_metric_of(result)) == set(result.bindings)


def test_t7_a_table_without_lineage_is_a_missing_input() -> None:
    bare = SizeStore()
    bare.tables["fact_lineage"] = [
        r for r in bare.tables["fact_lineage"] if r["table_name"] != TABLE
    ]
    with pytest.raises(ValueError, match=r"^missing_input$"):
        card(bare, {})


# --- T8: what is sent -------------------------------------------------------

REFUSED: list[dict[str, Any]] = [
    {"table_code": HOTELS},
    {"activity": "561"},
    {"table_code": HOTELS, "activity": 561},
    {"table_code": 7, "activity": "561"},
    {"table_code": [HOTELS], "activity": "561"},
    {"table_code": HOTELS, "activity": ["561"]},
    {"table_code": "", "activity": "561"},
    {"table_code": HOTELS, "activity": ""},
    {"table_code": HOTELS, "activity": "561", "place": "SYN-place-secret"},
    {"table_code": HOTELS, "activity": "561", "name": "SYN-name-secret"},
    {"table_code": HOTELS, "activity": "561", "size_class": "SYN-size-secret"},
    {"table_code": HOTELS, "activity": "561", "band": "SYN-band-secret"},
    {"table_code": HOTELS, "activity": "561", "period": "SYN-2031"},
    {"municipality_code": "SYN-m1-secret"},
    {"company": "SYN-company-secret"},
    {"size": "SYN-size-secret"},
]
KNOWN = {HOTELS, "561", ""}


@pytest.mark.parametrize(
    "args", REFUSED, ids=[",".join(a) + str(i) for i, a in enumerate(REFUSED)]
)
def test_t8_refusals_are_closed_and_do_not_repeat_the_sent_value(
    args: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    assert TOOL in CARD_MODELS, "the size card is not bound"
    size_reads = reads()
    caplog.set_level(logging.DEBUG)
    store = SizeStore()
    with pytest.raises(ValidationError):
        CARD_MODELS[TOOL].model_validate(args)
    # The closed input refuses by itself, before any lookup of what was sent.
    with pytest.raises(ArgumentError) as chosen:
        size_reads._chosen(args)
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    # The card refuses by itself as well, whoever calls it.
    with pytest.raises(ArgumentError) as caught:
        size_reads.run_size(store, args)
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for value in args.values():
        sent = value[0] if isinstance(value, list) else value
        if sent not in KNOWN:
            assert str(sent) not in text
    assert "SYN-" not in text


UNHELD = [
    {"table_code": "SYN-unknown-code", "activity": "561"},
    {"table_code": HOTELS, "activity": "SYN-unknown-activity"},
    {"table_code": TWO, "activity": "551"},
    {"table_code": "561", "activity": HOTELS},
]


@pytest.mark.parametrize("args", UNHELD, ids=["code", "activity", "apart", "turned"])
def test_t8_a_pair_that_the_table_does_not_hold_is_a_closed_refusal(
    args: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    size_reads = reads()
    caplog.set_level(logging.DEBUG)
    store = SizeStore()
    held = {(row["table_code"], row["activity_key"]) for row in store.tables[TABLE]}
    assert (args["table_code"], args["activity"]) not in held
    # The input itself is well formed: the table decides.
    assert TOOL in CARD_MODELS, "the size card is not bound"
    assert CARD_MODELS[TOOL].model_validate(args).model_dump(exclude_none=True) == args
    assert size_reads._chosen(args) == (args["table_code"], args["activity"])
    with pytest.raises(ArgumentError) as caught:
        size_reads.run_size(store, args)
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert str(caught.value) == "INVALID_ARGUMENT"
    text = repr(caught.value) + caplog.text
    assert "SYN-unknown" not in text
    for sent in args.values():
        assert sent not in text
    # Nothing but the manifest and the rows of the table was read for it.
    assert [name for name, _ in store.asked] == ["public_release_manifest", QUERY]


def test_t8_an_unheld_pair_is_refused_over_http_without_its_value(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = SizeStore()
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
        for args in (
            UNHELD[0],
            UNHELD[1],
            {"table_code": HOTELS, "activity": "561", "place": "SYN-place-secret"},
        ):
            response = client.post("/api/tools/" + TOOL, json=args)
            assert response.status_code == 422, response.status_code
            body = response.json()
            assert set(body) == {"error"}
            assert body["error"]["code"] == "INVALID_ARGUMENT"
        assert ledger.rows() == []
        captured = capsys.readouterr()
        output = response.text + captured.out + captured.err + caplog.text
        assert "SYN-" not in output
        # The same route answers the pair that the table holds, and sends
        # neither the bindings of the read nor the name of a publication.
        good = client.post(
            "/api/tools/" + TOOL, json={"table_code": TWO, "activity": "SYN-10"}
        )
        assert good.status_code == 200, good.status_code
        sent = good.json()
        assert sent["status"] == "OK"
        assert sent["payload"]["table_code"] == TWO
        assert set(sent) == {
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
        assert len(sent["facts"]) == 13
        for word in ("est_size_act", "rowSourceId", "bindings", "source"):
            assert word not in good.text
    finally:
        ledger.close()


def test_t8_a_release_without_the_table_answers_closed() -> None:
    gone = SizeStore()
    gone.tables["release_manifest"] = [
        r for r in gone.tables["release_manifest"] if r["table_name"] != TABLE
    ]
    for args in ({}, PAIR, UNHELD[0]):
        gone.asked.clear()
        result = card(gone, args)
        assert (result.status, result.reason) == ("NO_DATA", "missing_input")
        assert result.facts == ()
        # A pair that nothing could check against the table is not repeated.
        assert result.payload == {
            "table_code": None,
            "activity": None,
            "period": None,
            "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}],
        }
        assert all(sent not in serialised(result) for sent in args.values())
        assert [name for name, _ in gone.asked] == ["public_release_manifest"]
        mount_for(gone).prepare_card(result)()
    # A table that holds no row of the two indicators has nothing to list.
    empty = card(
        store_with([size_row(HOTELS, "561", "all", "2022", "compensation", 9)]), {}
    )
    assert (empty.status, empty.reason) == ("NO_DATA", "missing_input")
    assert empty.payload["entries"] == [
        {"status": "NO_DATA", "reason_key": "missing_input"}
    ]


# --- T9: both stores and the closed lists -----------------------------------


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
    assert QUERY in {query.name for query in PACKAGED.queries}
    spec = require_query(PACKAGED, PACKAGED.lookup(QUERY))
    assert [column.name for column in spec.returns] == [
        "table_code",
        "activity_key",
        "size_class",
        "period",
        "indicator",
        "value",
        "unit",
        "source_id",
    ]
    for args in ({}, PAIR, {"table_code": SERVICES, "activity": "SYN-69"}):
        left = SizeStore(engine="embedded")
        right = SizeStore(engine="postgres")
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


def test_t9_the_closed_input_takes_a_pair_or_nothing() -> None:
    assert TOOL in CARD_MODELS, "the size card is not bound"
    model = CARD_MODELS[TOOL]
    assert model.model_validate({}).model_dump(exclude_none=True) == {}
    assert model.model_validate(PAIR).model_dump(exclude_none=True) == PAIR
    assert reads()._chosen({}) is None
    assert reads()._chosen(PAIR) == (HOTELS, "561")
    assert set(model.model_fields) == {"table_code", "activity"}


# --- T10: the source is held twice ------------------------------------------


def _resourced(
    rows: list[dict[str, Any]], source: str, marked: Any
) -> list[dict[str, Any]]:
    """The rows of the hotels pair, some or all of them under another source."""
    out = []
    index = 0
    for row in rows:
        if (row["table_code"], row["activity_key"]) == (HOTELS, "561"):
            if marked is None or index in marked:
                row = {**row, "source_id": source}
            index += 1
        out.append(row)
    return out


@pytest.mark.parametrize(
    "source",
    [source_of(TWO), source_of(SERVICES), SOURCE_A, "est_size_act", "SYN-unlisted"],
    ids=[
        "a_publication_of_the_same_table",
        "the_first_publication_of_the_table",
        "a_registered_source_of_another_table",
        "the_family_word",
        "an_unregistered_source",
    ],
)
@pytest.mark.parametrize("marked", [None, {0}, {19}], ids=["all", "first", "last"])
def test_t10_rows_under_another_source_withhold_the_pair(
    source: str, marked: set[int] | None
) -> None:
    store = store_with(_resourced(t1_rows(), source, marked))
    # Every publication stays registered and in the checked chain of the table.
    lines = {
        r["source_id"] for r in store.tables["fact_lineage"] if r["table_name"] == TABLE
    }
    assert lines == {source_of(code) for code in CODES}
    result = calm(store, PAIR)
    withheld(
        result,
        "chain_refused",
        kinds=["size", "size", *["year"] * 5, "per_establishment"],
    )
    listed = calm(store, {})
    assert [
        (row["activity"], row["status"], row.get("reason_key"))
        for row in listed.payload["entries"]
        if row["table_code"] == HOTELS
    ] == [
        ("551", "OK", None),
        ("561", "NO_DATA", "chain_refused"),
        ("SYN-87", "OK", None),
    ]
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert mount.emitted == {}


@given(st.data())
def test_t10_any_row_of_another_source_withholds_the_pair(data: st.DataObject) -> None:
    wrong = data.draw(
        st.sampled_from(
            (*(source_of(c) for c in CODES if c != HOTELS), SOURCE_A, "SYN-unlisted")
        )
    )
    marked = data.draw(st.frozensets(st.integers(0, 19), min_size=1))
    result = calm(store_with(_resourced(t1_rows(), wrong, marked)), PAIR)
    assert (result.status, result.reason) == ("NO_DATA", "chain_refused")
    assert result.facts == () and result.bindings == {}
    assert {row["reason_key"] for row in result.payload["entries"]} == {"chain_refused"}


@pytest.mark.parametrize(
    "source",
    [source_of(TWO), source_of(SERVICES), "est_size_act", "SYN-unregistered"],
    ids=[
        "a_publication_of_the_same_table",
        "the_first_publication_of_the_table",
        "the_family_word",
        "an_unregistered_source",
    ],
)
def test_t10_a_good_answer_that_names_another_source_is_not_admitted(
    source: str,
) -> None:
    store = SizeStore()
    good = card(store, PAIR)
    assert (good.status, len(good.facts)) == ("OK", 19)
    registered = {r["source_id"] for r in store.tables["source_registry"]}
    assert {source_of(TWO), source_of(SERVICES), source_of(HOTELS)} <= registered
    mount = mount_for(store)
    for fact in good.facts:
        # Nothing but the source that one fact names is replaced.
        old = good.bindings[fact.fact_id]
        assert old.source == source_of(HOTELS)
        replaced = dataclasses.replace(
            good,
            bindings={
                **good.bindings,
                fact.fact_id: dataclasses.replace(old, source=source),
            },
        )
        assert (replaced.facts, replaced.payload) == (good.facts, good.payload)
        with pytest.raises(ValueError) as caught:
            mount.prepare_card(replaced)
        assert caught.value.args == ("chain_refused",)
        assert mount.emitted == {}
    # The unchanged answer is admitted by the same mount: the source alone was
    # the fault.
    mount.prepare_card(good)()
    assert set(mount.emitted) == {fact.fact_id for fact in good.facts}


def test_t10_an_answer_that_does_not_bind_a_fact_is_not_admitted() -> None:
    store = SizeStore()
    good = card(store, PAIR)
    mount = mount_for(store)
    for fact in (good.facts[0], good.facts[-1]):
        bindings = {k: v for k, v in good.bindings.items() if k != fact.fact_id}
        with pytest.raises(ValueError) as caught:
            mount.prepare_card(dataclasses.replace(good, bindings=bindings))
        assert caught.value.args == ("chain_refused",)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(dataclasses.replace(good, bindings={}))
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


OTHER_TABLE = "pub_hotel_monthly"


def _fact_changed(result: Any, fact: Fact, **changes: Any) -> Any:
    """The answer with one field of one fact changed and nothing else."""
    changed = fact.model_copy(update=changes)
    return dataclasses.replace(
        result, facts=tuple(changed if f is fact else f for f in result.facts)
    )


def _rebound(result: Any, fact: Fact, **changes: str | None) -> Any:
    """The answer with one qualifier of one fact changed; None takes it away."""
    old = result.bindings[fact.fact_id]
    qualifiers = {
        k: v for k, v in {**old.qualifiers, **changes}.items() if v is not None
    }
    return dataclasses.replace(
        result,
        bindings={
            **result.bindings,
            fact.fact_id: dataclasses.replace(old, qualifiers=qualifiers),
        },
    )


def _remetric(result: Any, fact: Fact, metric: str) -> Any:
    old = result.bindings[fact.fact_id]
    return dataclasses.replace(
        result,
        bindings={
            **result.bindings,
            fact.fact_id: dataclasses.replace(old, metric=metric),
        },
    )


def _whole_fact(
    result: Any,
    fact: Fact,
    *,
    geography: dict[str, str] | None = None,
    **changes: str,
) -> Any:
    """One fact with the identity and the binding of another table code, band
    or place: the two agree with each other, so the identity alone cannot tell."""
    old = result.bindings[fact.fact_id]
    qualifiers = {**old.qualifiers, **changes}
    place = fact.geography if geography is None else geography
    identity = fact_id(
        release_id=fact.release_id,
        metric_key=old.metric,
        geography=place,
        period=fact.period,
        qualifiers={k: v for k, v in qualifiers.items() if k != "period"},
    )
    bindings = {k: v for k, v in result.bindings.items() if k != fact.fact_id}
    bindings[identity] = dataclasses.replace(old, qualifiers=qualifiers)
    changed = fact.model_copy(update={"fact_id": identity, "geography": place})
    return dataclasses.replace(
        result,
        facts=tuple(changed if f is fact else f for f in result.facts),
        bindings=bindings,
    )


# One fault each, in the newest year's establishments of the chosen pair (or
# in its employees, its share or its ratio): everything else stays as answered.
Fault = Callable[[Any, dict[str, Fact]], Any]
BINDING_FAULTS: dict[str, Fault] = {
    "another_unit": lambda good, f: _fact_changed(good, f[EST], unit="ratio"),
    "the_unit_of_a_share": lambda good, f: _fact_changed(good, f[EMP], unit="percent"),
    "a_share_as_a_count": lambda good, f: _fact_changed(
        good, f[EST_SHARE], unit="count"
    ),
    "a_ratio_as_a_share": lambda good, f: _fact_changed(good, f[RATIO], unit="percent"),
    "the_metric_of_the_employees": lambda good, f: _remetric(good, f[EST], EMP),
    "the_metric_of_another_card": lambda good, f: _remetric(
        good, f[EST], "pay_paid_workers"
    ),
    "another_table_code": lambda good, f: _rebound(good, f[EST], table_code=TWO),
    "a_table_code_that_does_not_exist": lambda good, f: _whole_fact(
        good, f[EST], table_code="SYN-new-bulletin"
    ),
    "another_activity": lambda good, f: _rebound(good, f[EST], activity="551"),
    "another_band": lambda good, f: _rebound(good, f[EST], size_class="under_10"),
    "a_band_that_does_not_exist": lambda good, f: _whole_fact(
        good, f[EST], size_class="SYN-50-or-more"
    ),
    "the_year_of_another_fact": lambda good, f: _rebound(good, f[EST], period="2021"),
    "no_table_code": lambda good, f: _rebound(good, f[EST], table_code=None),
    "no_activity": lambda good, f: _rebound(good, f[EST], activity=None),
    "no_band": lambda good, f: _rebound(good, f[EST], size_class=None),
    "no_period": lambda good, f: _rebound(good, f[EST], period=None),
    "a_further_qualifier": lambda good, f: _rebound(
        good, f[EST], indicator="establishments"
    ),
    "a_place": lambda good, f: _whole_fact(
        good, f[EST], geography={"kind": "public", "public_code": "municipality:SYN-m1"}
    ),
    "the_chain_of_another_table": lambda good, f: _fact_changed(
        good, f[EST], lineage_ref="lin_" + OTHER_TABLE
    ),
}


def _newest(result: Any) -> dict[str, Fact]:
    """One fact of each metric of the chosen pair."""
    facts = facts_by_id(result)
    year = of_kind(result, "year")[-1]
    size = of_kind(result, "size")[0]
    return {
        EST: facts[year["fact_id"]],
        EMP: facts[year["exact_fact_id"]],
        EST_SHARE: facts[size["establishments_share_fact_id"]],
        EMP_SHARE: facts[size["employees_share_fact_id"]],
        RATIO: facts[of_kind(result, RATIO_KIND)[0]["fact_id"]],
    }


@pytest.mark.parametrize("fault", list(BINDING_FAULTS))
def test_t10_a_binding_that_is_not_its_facts_own_is_refused(fault: str) -> None:
    store = SizeStore()
    # Another table of the release whose checked chain names the same source.
    store.tables["fact_lineage"].append(lineage_row(OTHER_TABLE, source_of(HOTELS)))
    good = card(store, PAIR)
    named = _newest(good)
    assert good.bindings[named[EST].fact_id].qualifiers == {
        "table_code": HOTELS,
        "activity": "561",
        "size_class": "all",
        "period": "2022",
    }
    assert [named[m].unit for m in (EST, EMP, EST_SHARE, EMP_SHARE, RATIO)] == [
        "count",
        "count",
        "percent",
        "percent",
        "ratio",
    ]
    # The unchanged answer passes on this store, and its chains open.
    passing = mount_for(store)
    passing.prepare_card(good)()
    assert set(passing.emitted) == set(facts_by_id(good))
    for fact in named.values():
        opened = passing.opened(fact.fact_id, None)
        assert opened is not None
        assert opened["lineage"]["sourceIds"] == [source_of(HOTELS)]
    changed = BINDING_FAULTS[fault](good, named)
    assert {b.source for b in changed.bindings.values()} == {source_of(HOTELS)}
    mount = mount_for(store)
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


@given(
    st.dictionaries(
        st.sampled_from(
            ("table_code", "activity", "size_class", "period", "indicator", "sex")
        ),
        st.sampled_from(
            (HOTELS, TWO, "561", "551", "all", "under_10", "2022", "2021", "")
        ),
    )
)
def test_t10_only_the_facts_own_qualifiers_are_admitted(
    qualifiers: dict[str, str],
) -> None:
    store = SizeStore()
    good = card(store, PAIR)
    newest = of_kind(good, "year")[-1]["fact_id"]
    old = good.bindings[newest]
    changed = dataclasses.replace(
        good,
        bindings={
            **good.bindings,
            newest: dataclasses.replace(old, qualifiers=qualifiers),
        },
    )
    mount = mount_for(store)
    own = dict(table_code=HOTELS, activity="561", size_class="all", period="2022")
    if qualifiers == own:
        mount.prepare_card(changed)()
        assert set(mount.emitted) == {fact.fact_id for fact in good.facts}
        return
    with pytest.raises(ValueError) as caught:
        mount.prepare_card(changed)
    assert caught.value.args == ("chain_refused",)
    assert mount.emitted == {}


NULLS: list[dict[str, Any]] = [
    {"table_code": None, "activity": "561"},
    {"table_code": HOTELS, "activity": None},
    {"table_code": None, "activity": None},
    {"table_code": None},
    {"activity": None},
]


@pytest.mark.parametrize("args", NULLS, ids=["code", "activity", "both", "c", "a"])
def test_t10_a_supplied_null_is_not_an_absent_field(
    args: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    size_reads = reads()
    caplog.set_level(logging.DEBUG)
    store = SizeStore()
    assert TOOL in CARD_MODELS, "the size card is not bound"
    with pytest.raises(ValidationError):
        CARD_MODELS[TOOL].model_validate(args)
    with pytest.raises(ArgumentError) as chosen:
        size_reads._chosen(args)
    assert chosen.value.args == ("INVALID_ARGUMENT",)
    with pytest.raises(ArgumentError) as caught:
        size_reads.run_size(store, args)
    assert caught.value.args == ("INVALID_ARGUMENT",)
    assert store.asked == []
    text = repr(chosen.value) + repr(caught.value) + caplog.text
    for sent in ("table_code", "activity", "None", "null"):
        assert sent not in text
    # No field at all stays the request for every pair.
    assert size_reads._chosen({}) is None
    every = size_reads.run_size(store, {})
    assert (every.status, every.payload["table_code"]) == ("OK", None)
    assert answer(every) == answer(card(SizeStore(), {}))


@pytest.mark.parametrize("args", NULLS, ids=["code", "activity", "both", "c", "a"])
def test_t10_a_supplied_null_is_refused_over_http(
    args: dict[str, Any],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    store = SizeStore()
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
        assert "table_code" not in output and "activity" not in output
        # No field at all stays the request for every pair, and is answered.
        every = client.post("/api/tools/" + TOOL, json={})
        assert every.status_code == 200, every.status_code
        assert every.json()["status"] == "OK"
        assert every.json()["payload"]["table_code"] is None
        assert {json.dumps(row["arguments"]) for row in ledger.rows()} == {"{}"}
    finally:
        ledger.close()


# --- T11: the common rule of the cards --------------------------------------


def _moved(result: Any, fact: Fact, lineage_ref: str) -> tuple[Any, Fact]:
    moved = fact.model_copy(update={"lineage_ref": lineage_ref})
    return _fact_changed(result, fact, lineage_ref=lineage_ref), moved


def _with_a_file(store: SizeStore) -> Any:
    """A mount whose release also holds a file with a whole chain of its own."""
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
            "source_id": source_of(HOTELS),
        }
    ]
    return mount


@pytest.mark.parametrize("args", [PAIR, {}], ids=["a_pair", "every_pair"])
def test_t11_each_figure_under_another_table_or_a_file_is_refused(
    args: dict[str, str],
) -> None:
    store = SizeStore()
    # Another registered table, under the very publication of the hotels table.
    store.tables["pub_invented_table"] = []
    store.tables["fact_lineage"].append(
        lineage_row("pub_invented_table", source_of(HOTELS))
    )
    good = card(store, args)
    assert good.status == "OK" and len(good.facts) >= 12
    for fact in good.facts:
        for ref in ("lin_pub_invented_table", "lin_syn_file"):
            changed, moved = _moved(good, fact, ref)
            # At the admission.
            mount = _with_a_file(store)
            with pytest.raises(ValueError) as caught:
                mount.prepare_card(changed)
            assert caught.value.args == ("chain_refused",)
            assert mount.emitted == {}
            # At a later opening, had such a figure ever been let in.
            mount.prepare_card(good)()
            _, declared = mount.emitted[fact.fact_id]
            mount.emitted[fact.fact_id] = (moved, declared)
            with pytest.raises(ValueError) as caught:
                mount.opened(fact.fact_id, None)
            assert caught.value.args == ("chain_refused",)
    # The unchanged answer is admitted on the same release, and nothing that
    # is sent of a chain holds the declared table or the declared source.
    mount = _with_a_file(store)
    mount.prepare_card(good)()
    for fact in good.facts:
        _, declared = mount.emitted[fact.fact_id]
        assert declared.table == TABLE
        assert declared.rowSourceId == source_of(
            good.bindings[fact.fact_id].qualifiers["table_code"]
        )
        opened = mount.opened(fact.fact_id, None)
        assert set(opened["binding"]) == {"metricKey", "presentation", "qualifiers"}
        assert "rowSourceId" not in json.dumps(opened, default=str)
        assert set(opened) == {"fact_id", "release_id", "lineage", "sources", "binding"}


def test_t11_each_metric_of_the_card_has_its_one_table() -> None:
    from eii_core.facts import METRIC_KEYS
    from eii_product.api.release import CARD_TABLES, card_binding

    for metric in UNIT_OF:
        assert metric in METRIC_KEYS
        assert CARD_TABLES.get(metric) == TABLE
        assert card_binding(metric, {}).table == TABLE
