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


@pytest.mark.parametrize(
    "raw,entries,expected",
    [
        ([], [], []),
        ([{"value": Decimal(7)}], [{"kind": "age", "status": "OK", "bar": 2}], [1000]),
        (
            [{"value": Decimal("0.5")}],
            [{"kind": "age", "status": "OK", "bar": 2}],
            [1000],
        ),
        (
            [{"value": Decimal(v)} for v in (1, 4, 10, 20)],
            [
                {"kind": kind, "status": "OK", "bar": 2}
                for kind in ("year", "year", "municipality", "municipality")
            ],
            [250, 1000, 500, 1000],
        ),
        (
            [{"value": Decimal(0)}, {"value": Decimal(0)}],
            [{"kind": "age", "status": "OK", "bar": 2} for _ in range(2)],
            [0, 0],
        ),
    ],
)
def test_shown_bars_empty_single_grouped_and_zero(raw, entries, expected):
    from copy import deepcopy

    from eii_core.calc.residents_reads import shown_bars

    original = deepcopy((raw, entries))
    result = shown_bars(raw, entries)
    assert [entry["bar"] for entry in result] == expected
    assert (raw, entries) == original
    assert [tuple(entry) for entry in result] == [tuple(entry) for entry in entries]


def test_shown_bars_exact_half_rounds_up():
    from eii_core.calc.residents_reads import shown_bars

    raw = [{"value": Decimal(1)}, {"value": Decimal(16)}]
    entries = [{"kind": "age", "status": "OK", "bar": 0} for _ in raw]
    assert [e["bar"] for e in shown_bars(raw, entries)] == [63, 1000]


@settings(database=None, derandomize=True)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(("year", "country_year", "municipality", "age", "age_sex")),
            st.decimals(min_value=0, max_value=10**12, places=3),
            st.booleans(),
        ),
        max_size=30,
    )
)
def test_shown_bars_match_exact_fraction_and_keep_refusals(rows):
    from fractions import Fraction

    from eii_core.calc.residents_reads import shown_bars

    raw = [{"kind": kind, "value": Decimal(value)} for kind, value, _ in rows]
    entries = [
        {"kind": kind, "bar": -1, "status": "OK"}
        if admitted
        else {"kind": kind, "status": "NO_DATA", "reason_key": "chain_refused"}
        for kind, _, admitted in rows
    ]
    result = shown_bars(raw, entries)
    assert len(result) == len(entries)
    for (kind, value, admitted), before, after in zip(
        rows, entries, result, strict=True
    ):
        if not admitted:
            assert after == before
            continue
        maximum = max(v for k, v, ok in rows if ok and k == kind)
        exact = Fraction(value) * 1000 / Fraction(maximum) if maximum else Fraction(0)
        nearest = exact + Fraction(1, 2)
        assert after == {**before, "bar": nearest.numerator // nearest.denominator}
        assert tuple(after) == tuple(before)


@pytest.mark.parametrize("raw,entries", [([], [{}]), ([{}], [])])
def test_shown_bars_require_matching_internal_rows(raw, entries):
    from eii_core.calc.residents_reads import shown_bars

    with pytest.raises(ValueError, match=r"^zip\(\) argument 2 is (longer|shorter)"):
        shown_bars(raw, entries)


def _years(changes=None, *, sex=False):
    """Two places, two age groups; the same count in 2020 to 2023, another in 2019."""
    cells = {}
    for year in range(2018, 2024):
        for place in ("one", "two"):
            for age in ("0", "1 +"):
                for each in ("female", "male") if sex else (None,):
                    cells[str(year), place, age, each] = 5 if year == 2019 else 7
    for key, value in (changes or {}).items():
        if value is None:
            del cells[key]
        else:
            cells[key] = value
    return [
        dict(
            period=period,
            municipality_code=place,
            age_group=age,
            value=Decimal(value),
            unit="persons",
            indicator="residents",
            **({"sex": each} if sex else {}),
        )
        for (period, place, age, each), value in cells.items()
    ]


def _since(rows, period="2023", places=("one", "two"), *, sex=False):
    from eii_core.calc.residents_reads import repeated_since

    return repeated_since(rows, places, period, sex=sex)


@pytest.mark.parametrize("sex", [False, True])
def test_t11_first_year_of_the_same_count(sex):
    # 2018 holds the count of 2020 too, but 2019 stands between them.
    assert _since(_years(sex=sex), sex=sex) == "2020"
    assert _since(_years(sex=sex)[::-1], sex=sex) == "2020"
    assert _since(_years(sex=sex), "2021", sex=sex) == "2020"
    for alone in ("2020", "2019", "2018"):
        assert _since(_years(sex=sex), alone, sex=sex) == ""


@pytest.mark.parametrize("sex", [False, True])
@pytest.mark.parametrize(
    "year,expected", [("2023", ""), ("2022", ""), ("2021", "2022"), ("2020", "2021")]
)
@pytest.mark.parametrize("value", [8, None], ids=["one cell differs", "one is missing"])
def test_t11_one_cell_ends_the_run(sex, year, expected, value):
    cell = (year, "two", "1 +", "male" if sex else None)
    assert _since(_years({cell: value}, sex=sex), sex=sex) == expected


def test_t11_the_sexes_exchanged_are_another_count():
    change = {("2022", "one", "0", "female"): 6, ("2022", "one", "0", "male"): 8}
    same = {("2023", "one", "0", "female"): 8, ("2023", "one", "0", "male"): 6}
    assert _since(_years({**change, **same}, sex=True), sex=True) == ""


def test_t11_another_place_does_not_count():
    rows = _years({("2022", "two", "0", None): 9})
    assert _since(rows, places=("one",)) == "2020"
    assert _since(rows, places=("two",)) == ""
