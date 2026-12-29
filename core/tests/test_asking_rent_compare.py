"""MTH-128: published asking rents side by side, nothing computed.

Every name, month and amount here is invented; none comes from a source.
"""

from __future__ import annotations

import ast
from dataclasses import fields
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_core.calc import asking_rent_compare
from eii_core.calc.asking_rent_compare import (
    AreaFigures,
    RentCompareError,
    RentComparison,
    compare_asking_rents,
)

HOME_TYPES = (
    "All homes",
    "Studio apartment",
    "1-bedroom apartment",
    "2-bedroom apartment",
    "2-bedroom apartment, furnished",
    "2-bedroom apartment, unfurnished",
    "3-bedroom apartment",
    "Apartment, 4+ bedrooms",
    "Villa",
)
COUNTRY = "Invented Country"
A = "Invented Area A"
B = "Invented Area B"
B_OTHER_SPELLING = "Invented-Area B"
TWO_BEDROOM = "2-bedroom apartment"
RESULT_FIELDS = [
    "period",
    "home_type",
    "price_basis",
    "fact_label",
    "area_relation",
    "areas",
]
AREA_FIELDS = [
    "area_label",
    "status",
    "rent_median_qar_month",
    "rent_low_qar_month",
    "rent_high_qar_month",
    "listing_count",
    "source_key",
    "source_id",
]


def row(
    period: str,
    area: str,
    home_type: str,
    median: object,
    low: object,
    high: object,
    count: object,
    kind: str = "not_reviewed",
) -> dict[str, object]:
    """One row of the table, with the fields the release holds."""
    return {
        "area_label": area,
        "area_label_ar": None,
        "area_kind": kind,
        "area_match": "not_reviewed",
        "period": period,
        "home_type": home_type,
        "rent_median_qar_month": median,
        "rent_low_qar_month": low,
        "rent_high_qar_month": high,
        "listing_count": count,
        "fact_label": "asking rents from listings",
        "source_key": f"invented_rents/{period}",
        "source_id": "invented_rents",
    }


def january(*, country: str = "country") -> list[dict[str, object]]:
    """The fourteen rent rows of file A; review file V1 marks the country."""
    month = "2031-01"
    return [
        row(month, COUNTRY, "All homes", 5000, 4000, 7000, 90, country),
        row(month, A, "All homes", 4800, 3900, 6600, 40),
        row(month, A, "Studio apartment", 2100, 1900, 2400, 6),
        row(month, A, "1-bedroom apartment", 3300, 3000, 3700, 9),
        row(month, A, TWO_BEDROOM, 4700, 4100, 5600, 14),
        row(month, A, "2-bedroom apartment, furnished", 5200, 4900, 6100, 7),
        row(month, A, "2-bedroom apartment, unfurnished", 4300, 3900, 4800, 7),
        row(month, A, "3-bedroom apartment", 6400, 5800, 7300, 5),
        row(month, B, TWO_BEDROOM, 5900, 5000, 6900, 11),
        row(month, B, "Apartment, 4+ bedrooms", 9100, 8000, 9900, 5),
        row(month, B, "Villa", 12500, 11000, 15000, 8),
        row(month, B_OTHER_SPELLING, TWO_BEDROOM, 6100, 5500, 7000, 5),
        row(month, "Invented Street 1", TWO_BEDROOM, 4500, 4500, 4500, 5),
        row(month, "Invented Compound C", "Villa", 14000, 13000, 15500, 6),
    ]


def february() -> list[dict[str, object]]:
    """The two rows of file B: no row of the country."""
    return [
        row("2031-02", A, TWO_BEDROOM, 4750, 4150, 5700, 16),
        row("2031-02", B, TWO_BEDROOM, 5850, 5000, 6800, 10),
    ]


def published(
    area: str, median: object, low: object, high: object, count: object
) -> AreaFigures:
    return AreaFigures(
        area_label=area,
        status="published",
        rent_median_qar_month=median,
        rent_low_qar_month=low,
        rent_high_qar_month=high,
        listing_count=count,
        source_key="invented_rents/2031-01",
        source_id="invented_rents",
    )


def none_published(area: str) -> AreaFigures:
    return AreaFigures(
        area_label=area,
        status="no_published_figure",
        rent_median_qar_month=None,
        rent_low_qar_month=None,
        rent_high_qar_month=None,
        listing_count=None,
        source_key=None,
        source_id=None,
    )


def ask(
    rows: list[dict[str, object]],
    areas: tuple[str, ...] | list[str] | str,
    *,
    period: str = "2031-01",
    home_type: str = TWO_BEDROOM,
) -> RentComparison:
    return compare_asking_rents(rows, period=period, home_type=home_type, areas=areas)


def refused(
    rows: list[dict[str, object]],
    areas: tuple[str, ...] | list[str] | str,
    *,
    period: str = "2031-01",
    home_type: str = TWO_BEDROOM,
) -> str:
    with pytest.raises(RentCompareError) as caught:
        ask(rows, areas, period=period, home_type=home_type)
    assert str(caught.value) == caught.value.reason
    return caught.value.reason


K1 = (published(B, 5900, 5000, 6900, 11), published(A, 4700, 4100, 5600, 14))


# C8 ------------------------------------------------------------------------


def test_c8_k1_two_areas_in_the_order_asked() -> None:
    result = ask(january(), (B, A))
    assert result == RentComparison(
        period="2031-01",
        home_type=TWO_BEDROOM,
        price_basis="median asking rent per month",
        fact_label="asking rents from listings",
        area_relation="not_reviewed",
        areas=K1,
    )
    assert [area.area_label for area in result.areas] == [B, A]
    turned = ask(january(), (A, B))
    assert [area.area_label for area in turned.areas] == [A, B]
    assert turned.areas == (K1[1], K1[0])


def test_c8_k2_an_area_without_the_group_has_no_published_figure() -> None:
    result = ask(january(), (A, B), home_type="Villa")
    assert result.areas == (
        none_published(A),
        published(B, 12500, 11000, 15000, 8),
    )
    assert result.home_type == "Villa"


def test_c8_k3_one_area_alone_is_too_few() -> None:
    assert refused(january(), (A,)) == "areas_too_few"
    assert refused(january(), ()) == "areas_too_few"
    assert refused(january(), A) == "areas_too_few"
    assert ask(january(), (A, B)).areas == (K1[1], K1[0])


def test_c8_k4_one_area_asked_twice_is_refused() -> None:
    assert refused(january(), (A, A)) == "area_repeated"
    assert refused(january(), (A, B, A)) == "area_repeated"


def test_c8_k5_the_country_never_stands_beside_an_area() -> None:
    assert refused(january(), (COUNTRY, A)) == "area_contains_other"
    assert refused(january(), (A, B, COUNTRY)) == "area_contains_other"
    assert refused(january(), (COUNTRY, A), home_type="All homes") == (
        "area_contains_other"
    )


def test_c8_k6_an_unknown_home_type_is_refused() -> None:
    assert refused(january(), (B, A), home_type="Penthouse") == "home_type_unknown"
    assert refused(january(), (B, A), home_type="villa") == "home_type_unknown"
    assert refused(january(), (B, A), home_type="Villa ") == "home_type_unknown"
    assert refused(january(), (B, A), home_type="Villas") == "home_type_unknown"
    assert refused(january(), (B, A), home_type="") == "home_type_unknown"
    for home_type in HOME_TYPES:
        assert ask(january(), (B, A), home_type=home_type).home_type == home_type


def test_c8_k7_an_area_that_stands_in_no_row_has_no_published_figure() -> None:
    result = ask(january(), (A, "Invented Area Z"))
    assert result.areas == (K1[1], none_published("Invented Area Z"))
    assert ask(january(), ("Invented Area Y", "Invented Area Z")).areas == (
        none_published("Invented Area Y"),
        none_published("Invented Area Z"),
    )


def test_c8_k8_only_the_asked_month_answers() -> None:
    both = [*february(), *january()]
    result = ask(both, (B, A))
    assert result.areas == K1
    assert result.period == "2031-01"
    figures = {
        figure
        for area in result.areas
        for figure in (
            area.rent_median_qar_month,
            area.rent_low_qar_month,
            area.rent_high_qar_month,
            area.listing_count,
        )
    }
    assert not figures & {4750, 4150, 5700, 16, 5850, 6800, 10}
    assert {area.source_key for area in result.areas} == {"invented_rents/2031-01"}


def test_c8_k9_a_month_without_a_row_of_the_country_is_not_compared() -> None:
    both = [*january(), *february()]
    assert refused(both, (A, B), period="2031-02") == "country_unconfirmed"
    assert ask(both, (A, B)).areas == (K1[1], K1[0])
    confirmed = [
        *both,
        row("2031-02", COUNTRY, "Villa", 9000, 8000, 9500, 30, "country"),
    ]
    assert [area.status for area in ask(confirmed, (A, B), period="2031-02").areas] == [
        "published",
        "published",
    ]


def test_c8_k10_nothing_is_compared_while_no_country_is_confirmed() -> None:
    assert refused(january(country="not_reviewed"), (B, A)) == "country_unconfirmed"
    assert refused([], (B, A)) == "country_unconfirmed"
    assert refused(january(), (B, A), period="2031-03") == "country_unconfirmed"
    assert ask(january(), (B, A)).areas == K1


def test_c8_k11_two_spellings_are_two_labels() -> None:
    result = ask(january(), (B, B_OTHER_SPELLING))
    assert result.areas == (
        published(B, 5900, 5000, 6900, 11),
        published(B_OTHER_SPELLING, 6100, 5500, 7000, 5),
    )
    assert result.area_relation == "not_reviewed"
    said = {field.name for field in fields(result)} | {
        field.name for field in fields(result.areas[0])
    }
    assert not [name for name in said if "same" in name or "place" in name]


def test_c8_the_fields_of_the_result_as_one_complete_list() -> None:
    result = ask(january(), (B, A))
    assert [field.name for field in fields(result)] == RESULT_FIELDS
    assert [field.name for field in fields(result.areas[0])] == AREA_FIELDS
    assert [field.name for field in fields(RentComparison)] == RESULT_FIELDS
    assert [field.name for field in fields(AreaFigures)] == AREA_FIELDS
    assert type(result.areas) is tuple


def test_c8_a_country_of_another_month_never_stands_beside_an_area() -> None:
    other = "Invented-Country"
    both = [
        *january(),
        *february(),
        row("2031-02", other, "All homes", 5100, 4100, 7100, 95, "country"),
    ]
    assert refused(both, (other, A)) == "area_contains_other"
    assert refused(both, (A, COUNTRY), period="2031-02") == "area_contains_other"
    assert refused(both, (COUNTRY, other)) == "area_contains_other"
    assert ask(both, (B, A)).areas == K1
    # The asked month is confirmed first, whatever another month holds.
    unconfirmed = [*january(country="not_reviewed"), both[-1]]
    assert refused(unconfirmed, (other, A)) == "country_unconfirmed"


def test_c8_two_rows_for_one_area_month_and_home_type_are_refused() -> None:
    twice = [*january(), row("2031-01", A, TWO_BEDROOM, 4600, 4000, 5500, 12)]
    assert refused(twice, (B, A)) == "rows_repeated"
    assert refused([*january(), january()[4]], (B, A)) == "rows_repeated"
    other_month = [*january(), row("2031-02", A, TWO_BEDROOM, 4600, 4000, 5500, 12)]
    assert ask(other_month, (B, A)).areas == K1


def test_c8_the_refusals_come_in_their_order() -> None:
    unmarked = january(country="not_reviewed")
    twice = [*january(), january()[4]]
    assert refused(unmarked, (A,), home_type="Penthouse") == "areas_too_few"
    assert refused(unmarked, (A, A), home_type="Penthouse") == "area_repeated"
    assert refused(unmarked, (B, A), home_type="Penthouse") == "home_type_unknown"
    both = [*january(), *february()]
    assert refused(both, (COUNTRY, A), period="2031-02") == "country_unconfirmed"
    assert refused(twice, (COUNTRY, A)) == "area_contains_other"
    assert refused(twice, (B, A)) == "rows_repeated"
    spoiled = [*twice[:4], {**twice[4], "listing_count": 14.0}, *twice[5:]]
    assert refused(spoiled, (B, A)) == "rows_repeated"


def test_c8_a_missing_group_is_never_made_from_other_groups() -> None:
    rows = [
        item
        for item in january()
        if (item["area_label"], item["home_type"]) != (A, TWO_BEDROOM)
    ]
    assert len(rows) == 13
    result = ask(rows, (A, B))
    assert result.areas == (none_published(A), published(B, 5900, 5000, 6900, 11))
    without_all = [
        item
        for item in january()
        if (item["area_label"], item["home_type"]) != (A, "All homes")
    ]
    assert ask(without_all, (A, B), home_type="All homes").areas == (
        none_published(A),
        none_published(B),
    )


@pytest.mark.parametrize(
    "figure",
    [
        "rent_median_qar_month",
        "rent_low_qar_month",
        "rent_high_qar_month",
        "listing_count",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        4700.0,
        "4700",
        True,
        None,
        0,
        -4700,
        Decimal("4700.5"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal(0),
    ],
    ids=repr,
)
def test_c8_a_figure_that_is_no_whole_number_above_nought_is_refused(
    figure: str, value: object
) -> None:
    rows = january()
    rows[4] = {**rows[4], figure: value}
    assert refused(rows, (B, A)) == "row_invalid"
    assert ask(rows, (B, B_OTHER_SPELLING)).areas[0] == published(
        B, 5900, 5000, 6900, 11
    )


def test_c8_a_whole_figure_passes_as_it_stands_in_its_row() -> None:
    rows = january()
    rows[4] = row(
        "2031-01", A, TWO_BEDROOM, Decimal("4700.00"), Decimal(4100), 5600, 14
    )
    area = ask(rows, (B, A)).areas[1]
    assert area.rent_median_qar_month is rows[4]["rent_median_qar_month"]
    assert area.rent_low_qar_month is rows[4]["rent_low_qar_month"]
    assert (area.rent_high_qar_month, area.listing_count) == (5600, 14)


def test_c8_rows_of_another_label_are_refused() -> None:
    rows = january()
    rows[4] = {**rows[4], "fact_label": "agreed rents"}
    assert refused(rows, (B, A)) == "row_invalid"


@pytest.mark.parametrize("field", ["source_key", "source_id"])
@pytest.mark.parametrize("value", ["", None, 7, " ", " \t\n", "\u00a0"], ids=repr)
def test_c8_a_figure_without_its_source_is_refused(field: str, value: object) -> None:
    rows = january()
    rows[4] = {**rows[4], field: value}
    assert refused(rows, (B, A)) == "row_invalid"
    assert ask(rows, (B, B_OTHER_SPELLING)).areas[0] == K1[0]


@pytest.mark.parametrize("field", ["source_key", "source_id"])
def test_c8_a_row_whose_source_field_is_missing_is_refused(field: str) -> None:
    rows = january()
    del rows[4][field]
    with pytest.raises((RentCompareError, KeyError)) as caught:
        ask(rows, (B, A))
    assert getattr(caught.value, "reason", None) == "row_invalid"
    assert ask(rows, (B, B_OTHER_SPELLING)).areas[0] == K1[0]


@pytest.mark.parametrize(
    "key",
    [
        "invented_rents/2031-02",
        "invented_rents/2031-01/2031-02",
        "invented_rents/2031-01 ",
        "invented_rents/12031-01",
        "invented_rents",
    ],
)
def test_c8_a_source_key_of_another_month_is_refused(key: str) -> None:
    rows = january()
    rows[4] = {**rows[4], "source_key": key}
    assert refused(rows, (B, A)) == "row_invalid"
    assert ask(rows, (B, B_OTHER_SPELLING)).areas[0] == K1[0]


# Never pooled ---------------------------------------------------------------

ARITHMETIC = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.MatMult,
)
POOLING_CALLS = {
    "sum",
    "fsum",
    "mean",
    "fmean",
    "median",
    "sorted",
    "sort",
    "min",
    "max",
    "round",
    "abs",
    "divmod",
    "reduce",
    "accumulate",
}


def pooling(source: str) -> list[str]:
    """Every sum, difference, mean, order or extreme the source text holds."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(
            node.op, ARITHMETIC
        ):
            found.append(type(node.op).__name__)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            found.append("USub")
        elif isinstance(node, ast.Call):
            name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else node.func.attr
                if isinstance(node.func, ast.Attribute)
                else ""
            )
            if name in POOLING_CALLS:
                found.append(name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = {alias.name for alias in node.names} | {
                getattr(node, "module", None) or ""
            }
            if names & {"statistics", "math", "fractions", "functools", "itertools"}:
                found.append("import")
    return found


def test_the_comparison_adds_orders_and_pools_nothing() -> None:
    source = Path(asking_rent_compare.__file__).read_text(encoding="utf-8")
    assert pooling(source) == []
    for plant, word in (
        ("total = first['listing_count'] + second['listing_count']", "Add"),
        (
            "gap = first['rent_median_qar_month'] - second['rent_median_qar_month']",
            "Sub",
        ),
        ("middle = (low + high) / 2", "Add"),
        ("count += 1", "Add"),
        ("areas = sorted(areas, key=amount)", "sorted"),
        ("areas.sort(key=amount)", "sort"),
        ("best = max(areas, key=amount)", "max"),
        ("cheapest = min(areas, key=amount)", "min"),
        ("pooled = statistics.median(medians)", "median"),
        ("pooled = sum(counts)", "sum"),
        ("from statistics import median", "import"),
        ("import math", "import"),
        ("lower = -amount", "USub"),
    ):
        assert word in pooling(plant), plant


# C9 ------------------------------------------------------------------------

DRAWN_AREAS = (A, B, B_OTHER_SPELLING, "Invented Street 1", "Invented Compound C")


@st.composite
def drawn_tables(draw: st.DrawFn) -> list[dict[str, object]]:
    """Rows of two invented months; one row of the first marks the country."""
    groups = draw(
        st.lists(
            st.tuples(
                st.sampled_from(("2031-01", "2031-02")),
                st.sampled_from(DRAWN_AREAS),
                st.sampled_from(HOME_TYPES),
            ),
            max_size=30,
            unique=True,
        )
    )
    rows = [row("2031-01", COUNTRY, "All homes", 5000, 4000, 7000, 90, "country")]
    for period, area, home_type in groups:
        low = draw(st.integers(min_value=1, max_value=90000))
        median = draw(st.integers(min_value=low, max_value=180000))
        high = draw(st.integers(min_value=median, max_value=270000))
        count = draw(st.integers(min_value=5, max_value=4000))
        rows.append(row(period, area, home_type, median, low, high, count))
    return rows


@given(
    rows=drawn_tables(),
    data=st.data(),
    home_type=st.sampled_from(HOME_TYPES),
    areas=st.lists(
        st.sampled_from((*DRAWN_AREAS, "Invented Area Z")),
        min_size=2,
        max_size=6,
        unique=True,
    ),
)
def test_c9_rows_in_any_order_give_the_same_comparison(
    rows: list[dict[str, object]],
    data: st.DataObject,
    home_type: str,
    areas: list[str],
) -> None:
    result = ask(rows, areas, home_type=home_type)
    shuffled = data.draw(st.permutations(rows))
    assert ask(shuffled, areas, home_type=home_type) == result
    assert [area.area_label for area in result.areas] == areas
    held = {
        item["area_label"]: (
            item["rent_median_qar_month"],
            item["rent_low_qar_month"],
            item["rent_high_qar_month"],
            item["listing_count"],
            item["source_key"],
            item["source_id"],
        )
        for item in rows
        if item["period"] == "2031-01" and item["home_type"] == home_type
    }
    for area in result.areas:
        shown = (
            area.rent_median_qar_month,
            area.rent_low_qar_month,
            area.rent_high_qar_month,
            area.listing_count,
            area.source_key,
            area.source_id,
        )
        if area.area_label in held:
            assert area.status == "published"
            assert shown == held[area.area_label]
        else:
            assert area.status == "no_published_figure"
            assert shown == (None, None, None, None, None, None)
