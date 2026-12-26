"""Closed age grammar and exact fractional arithmetic."""

from decimal import Decimal, localcontext
from importlib.util import find_spec

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st


@pytest.mark.parametrize(
    "texts,expected",
    [
        (
            ("0", "1 - 4", "5 \u2013 9", "10 +"),
            (("0", 0, 0), ("1 - 4", 1, 4), ("5 \u2013 9", 5, 9), ("10 +", 10, None)),
        ),
        (
            (" 0 ", "1-9", "10—79", "80+"),
            ((" 0 ", 0, 0), ("1-9", 1, 9), ("10—79", 10, 79), ("80+", 80, None)),
        ),
    ],
)
def test_t5_published_text_is_preserved_and_bounds_are_numeric(texts, expected):
    assert find_spec("eii_core.calc.residents_reads") is not None
    from eii_core.calc.residents_reads import age_bounds

    assert age_bounds(reversed(texts)) == expected


@pytest.mark.parametrize(
    "texts",
    [
        (),
        ("0 +", "1 +"),
        ("0 - 9", "9 +"),
        ("0", "2 +"),
        ("1 +",),
        ("0 - 9",),
        ("0", "age 1+"),
        ("0", "1+suffix"),
        ("0", "9 - 1", "10 +"),
        ("0", "1.5 +"),
        ("0", "-1 +"),
        (0,),
        ("0", "9" * 5000 + " +"),
    ],
)
def test_t5_malformed_or_incomplete_partitions_refuse(texts):
    assert find_spec("eii_core.calc.residents_reads") is not None
    from eii_core.calc.residents_reads import age_bounds

    try:
        with pytest.raises(ValueError, match=r"^age_groups_unknown$"):
            age_bounds(texts)
    except TypeError as error:
        raise AssertionError(
            "age_groups_unknown is required for an invalid age text"
        ) from error


def test_t2_exact_share_does_not_depend_on_decimal_context():
    assert find_spec("eii_core.calc.residents_reads") is not None
    from eii_core.calc.residents_reads import share_percent

    with localcontext() as ctx:
        ctx.prec = 6
        assert share_percent(Decimal("2"), Decimal("160")) == Decimal("1.3")
        assert share_percent(Decimal("0.0001"), Decimal("0.0008")) == Decimal("12.5")


def test_t2_fractional_rows_keep_exact_sums_and_shares_in_core():
    assert find_spec("eii_core.calc.residents_reads") is not None
    import random
    from decimal import ROUND_HALF_UP

    from product.tests.residents_reads_support import (
        MUNICIPALITIES,
        TABLES,
        population_tables,
    )

    from eii_core.calc.residents_reads import age_entries, survey_entries

    rng = random.Random(26_122_026)
    for _ in range(12):
        tables = population_tables()
        for table in TABLES:
            for row in tables[table]:
                row["value"] = Decimal(rng.randint(1, 99999)) / Decimal(10000)
        _, years = survey_entries(tables[TABLES[0]], MUNICIPALITIES, None)
        assert [r["value"] for r in years if r["kind"] == "country_year"] == [
            sum(r["value"] for r in tables[TABLES[0]] if r["period"] == str(y))
            for y in range(2020, 2026)
        ]
        _, ages = age_entries(tables[TABLES[1]], MUNICIPALITIES, sex=False)
        _, sexes = age_entries(tables[TABLES[2]], MUNICIPALITIES, sex=True)
        total = sum(r["value"] for r in ages)
        assert [r["share"] for r in ages] == [
            (r["value"] * 100 / total).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            for r in ages
        ]
        for rows in (
            [r for r in years if r["kind"] == "country_year"],
            [r for r in years if r["kind"] == "municipality"],
            ages,
            sexes,
        ):
            ordered = sorted((r["value"], r["bar"]) for r in rows)
            assert [bar for _, bar in ordered] == sorted(bar for _, bar in ordered)
            assert max(r["bar"] for r in rows) == 1000


@settings(database=None, derandomize=True)
@given(
    st.lists(
        st.integers(min_value=1, max_value=120), min_size=1, max_size=12, unique=True
    )
)
def test_t5_generated_gapless_partitions_preserve_every_published_label(cuts):
    assert find_spec("eii_core.calc.residents_reads") is not None
    from eii_core.calc.residents_reads import age_bounds

    cuts = sorted(cuts)
    lows = [0, *cuts]
    highs = [*(cut - 1 for cut in cuts), None]
    texts = [
        f"{low}+" if high is None else str(low) if low == high else f"{low} - {high}"
        for low, high in zip(lows, highs, strict=True)
    ]
    result = age_bounds(reversed(texts))
    assert [text for text, _, _ in result] == texts
    assert [low for _, low, _ in result] == lows
    assert [high for _, _, high in result] == highs
    with pytest.raises(ValueError, match=r"^age_groups_unknown$"):
        age_bounds([*texts[:-1], texts[-1] + "suffix"])


@pytest.mark.parametrize(
    "field,bad",
    [
        ("value", True),
        ("value", -1),
        ("value", Decimal("Infinity")),
        ("unit", "households"),
        ("indicator", "employed"),
        ("period", "bad-year"),
        ("sex", "SYN-third"),
    ],
)
def test_t8_each_table_guard_has_a_single_invalid_input(field, bad):
    assert find_spec("eii_core.calc.residents_reads") is not None
    from eii_core.calc.residents_reads import _validate

    row = dict(
        value=1, unit="persons", indicator="residents", period="2024", sex="female"
    )
    row[field] = bad
    with pytest.raises(ValueError, match=r"^table_form_unknown$"):
        _validate([row], sex=True)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("survey_empty", "missing_input"),
        ("age_empty", "missing_input"),
        ("age_incomplete", "period_incomplete"),
        ("age_zero", "not_published"),
    ],
)
def test_t8_missing_part_protocol_is_a_reason_without_a_number(case, reason):
    assert find_spec("eii_core.calc.residents_reads") is not None
    from eii_core.calc.residents_reads import age_entries, survey_entries

    rows = [
        dict(
            municipality_code="SYN-m1",
            period="2024",
            age_group=age,
            indicator="residents",
            unit="persons",
            value=0 if case == "age_zero" else 1,
        )
        for age in ("0", "1 +")
    ]
    try:
        if case == "survey_empty":
            period, result = survey_entries([], ["SYN-m1"], None)
        else:
            period, result = age_entries(
                [] if case == "age_empty" else rows,
                ["SYN-m1", "SYN-m2"] if case == "age_incomplete" else ["SYN-m1"],
                sex=False,
            )
    except (IndexError, ZeroDivisionError) as error:
        raise AssertionError("Expected closed NO_DATA/" + reason) from error
    kind = "country_year" if case == "survey_empty" else "age"
    assert period == ""
    assert result == [{"kind": kind, "status": "NO_DATA", "reason_key": reason}]
