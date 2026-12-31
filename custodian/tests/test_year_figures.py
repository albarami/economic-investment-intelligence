"""Invented source-shaped rows only; no held Public table is read."""

import json
from dataclasses import FrozenInstanceError, asdict, fields, replace
from fractions import Fraction

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.series.parse import MONTHS
from eii_custodian.publicdata.series.year_figures import (
    summer_rider_ratio,
    weekly_hours_by_activity,
)

ACTIVITIES = frozenset({"Invented workshop", "Invented studio"})
CATEGORIES = frozenset({"Invented category violet", "Invented category amber"})


@pytest.fixture(scope="module")
def entries():
    return {
        e.key: e
        for e in load_registry()
        if e.key in {"work_hours_act", "transit_monthly"}
    }


def encoded(rows):
    body = json.dumps(rows, ensure_ascii=False).encode()
    return body, sha256_hex(body)


def hour_row(activity, category, persons, hours, year="2023"):
    return {
        "year": year,
        "gender": category,
        "ljns": "Invented source label",
        "economic_activity": activity,
        "lnsht_lqtsdy": "Invented activity label",
        "employed_persons": persons,
        "average_work_hours": hours,
    }


def hours_rows():
    first, second = sorted(CATEGORIES)
    return [
        hour_row("Invented workshop", first, 103, 14),
        hour_row("Invented workshop", second, 7, 69),
        hour_row("Invented studio", first, 211, 11),
        hour_row("Invented studio", second, 3, 83),
        hour_row("Invented workshop", first, 31, 2, "2022"),
        hour_row("Invented workshop", second, 97, 5, "2022"),
        hour_row("Invented studio", first, 61, 3, "2022"),
        hour_row("Invented studio", second, 89, 6, "2022"),
    ]


def hours(entry, rows=None, activities=ACTIVITIES, categories=CATEGORIES):
    body, digest = encoded(hours_rows() if rows is None else rows)
    return weekly_hours_by_activity(entry, body, digest, activities, categories)


def transit_rows():
    return [
        {
            "year": str(year),
            "month": month,
            "lshhr": "Invented month label",
            "doha_metro": number if year == 2025 else 121,
            "public_transport_buses": 73,
            "lusail_tram": 157,
        }
        for year in (2024, 2025)
        for number, month in enumerate(MONTHS, 1)
    ]


def riders(entry, rows=None):
    body, digest = encoded(transit_rows() if rows is None else rows)
    return summer_rider_ratio(entry, body, digest)


def no_split(value):
    if isinstance(value, BaseException):
        assert type(value) is ValueError
    text = repr(value)
    for forbidden in (*CATEGORIES, "103", "211", "employed_persons"):
        assert forbidden not in text


def test_hours_weighted_literal_fractions(entries):
    result = hours(entries["work_hours_act"])
    assert result.hours_by_activity == (
        ("Invented studio", Fraction(1285, 107)),
        ("Invented workshop", Fraction(385, 22)),
    )
    assert result.year == 2023
    assert result.source_id == "work_hours_act"
    assert result.sha256 == encoded(hours_rows())[1]


def test_zero_category_contributes_nothing(entries):
    rows = hours_rows()
    rows[1]["employed_persons"] = 0
    rows[1]["average_work_hours"] = 168
    assert dict(hours(entries["work_hours_act"], rows).hours_by_activity)[
        "Invented workshop"
    ] == Fraction(14)


def test_zero_activity_refused(entries):
    rows = hours_rows()
    rows[0]["employed_persons"] = rows[1]["employed_persons"] = 0
    with pytest.raises(Exception, match=r"^hours_no_persons$") as error:
        hours(entries["work_hours_act"], rows)
    no_split(error.value)


HOUR_FAULTS = (
    ("missing_pair", "hours_incomplete"),
    ("duplicate_pair", "hours_duplicate"),
    ("outside_activity", "hours_activity"),
    ("outside_category", "hours_category"),
    ("negative_persons", "hours_persons"),
    ("negative_hours", "hours_range"),
    ("excess_hours", "hours_range"),
    ("no_target_year", "hours_year_missing"),
    ("bad_year", "hours_period"),
)


@pytest.mark.parametrize("fault,word", HOUR_FAULTS)
def test_hours_refusals(entries, fault, word):
    rows = hours_rows()
    if fault == "missing_pair":
        rows.pop(0)
    elif fault == "duplicate_pair":
        rows.append(dict(rows[0]))
    elif fault == "outside_activity":
        rows[0]["economic_activity"] = "Invented outside activity"
    elif fault == "outside_category":
        rows.append(dict(rows[0], gender="Invented outside category"))
    elif fault == "negative_persons":
        rows[0]["employed_persons"] = -103
    elif fault == "negative_hours":
        rows[0]["average_work_hours"] = -1
    elif fault == "excess_hours":
        rows[0]["average_work_hours"] = 169
    elif fault == "no_target_year":
        rows = rows[4:]
    elif fault == "bad_year":
        rows[0]["year"] = "2023x"
    with pytest.raises(Exception, match=f"^{word}$") as error:
        hours(entries["work_hours_act"], rows)
    no_split(error.value)
    assert "Invented outside" not in str(error.value)


@pytest.mark.parametrize(
    "field",
    [
        "year",
        "gender",
        "ljns",
        "economic_activity",
        "lnsht_lqtsdy",
        "employed_persons",
        "average_work_hours",
    ],
)
@pytest.mark.parametrize("fault", ["missing", "retyped"])
def test_hours_every_column_checked_in_both_years(entries, field, fault):
    for index in (0, 4):
        rows = hours_rows()
        if fault == "missing":
            rows[index].pop(field)
        else:
            rows[index][field] = True
        with pytest.raises(Exception, match=r"^source_schema$") as error:
            hours(entries["work_hours_act"], rows)
        no_split(error.value)


@pytest.mark.parametrize("key", ["work_hours_act", "transit_monthly"])
@pytest.mark.parametrize(
    "fault,word",
    [
        ("wrong_key", "source_entry"),
        ("wrong_id", "source_entry"),
        ("wrong_hash", "source_hash"),
        ("bad_json", "source_json"),
        ("bad_utf8", "source_json"),
        ("duplicate_json_key", "source_json"),
        ("nonfinite_json", "source_json"),
        ("deep_json", "source_rows"),
        ("not_array", "source_rows"),
        ("not_row", "source_rows"),
        ("unknown_field", "source_schema"),
        ("bad_columns", "source_schema"),
    ],
)
def test_source_refusals(entries, key, fault, word):
    entry = entries[key]
    rows = hours_rows() if key == "work_hours_act" else transit_rows()
    if fault == "unknown_field":
        rows[0]["Invented unknown field"] = "Invented category violet"
    if fault == "wrong_key":
        entry = replace(entry, key="invented_other")
    if fault == "wrong_id":
        entry = replace(entry, source_id="invented_other")
    if fault == "bad_columns":
        entry = replace(entry, columns=())
    body, digest = encoded(rows)
    bodies = {
        "bad_json": b"[",
        "bad_utf8": b"[\xff]",
        "duplicate_json_key": b'[{"year":"2023","year":"2023"}]',
        "nonfinite_json": b"[NaN]",
        "deep_json": b"[" * 2000 + b"]" * 2000,
        "not_array": b"{}",
        "not_row": b"[null]",
    }
    if fault in bodies:
        body = bodies[fault]
        digest = sha256_hex(body)
    if fault == "wrong_hash":
        digest = "0" * 64
    with pytest.raises(Exception, match=f"^{word}$") as error:
        if key == "work_hours_act":
            weekly_hours_by_activity(entry, body, digest, ACTIVITIES, CATEGORIES)
        else:
            summer_rider_ratio(entry, body, digest)
    no_split(error.value)
    assert "Invented unknown field" not in str(error.value)
    assert error.value.__suppress_context__ or error.value.__context__ is None


@pytest.mark.parametrize(
    "values",
    [
        frozenset(),
        frozenset({""}),
        frozenset({" "}),
        frozenset({13}),
        ("Invented studio",),
        None,
    ],
)
@pytest.mark.parametrize("target", ["activities", "categories"])
def test_reviewed_sets_required(entries, values, target):
    kwargs = {target: values}
    with pytest.raises(Exception, match=r"^hours_reviewed_sets$") as error:
        hours(entries["work_hours_act"], **kwargs)
    no_split(error.value)


def test_hours_result_contains_only_combined_values(entries):
    result = hours(entries["work_hours_act"])
    assert {field.name for field in fields(result)} == {
        "year",
        "source_id",
        "sha256",
        "hours_by_activity",
    }
    no_split(result)
    no_split(asdict(result))
    assert not hasattr(result, "__dict__")
    with pytest.raises(FrozenInstanceError):
        result.year = 2024
    with pytest.raises(TypeError):
        result.hours_by_activity[0] = ("Invented", Fraction(1))


def test_summer_literal_fraction(entries):
    result = riders(entries["transit_monthly"])
    assert result.ratio == Fraction(15, 13)
    assert result.year == 2025
    assert result.source_id == "transit_monthly"
    assert result.sha256 == encoded(transit_rows())[1]


@pytest.mark.parametrize(
    "fault,word",
    [
        ("missing_month", "riders_incomplete"),
        ("duplicate_month", "riders_duplicate"),
        ("negative_riders", "riders_negative"),
        ("zero_year", "riders_zero_year"),
        ("bad_year", "riders_period"),
        ("bad_month", "riders_period"),
    ],
)
def test_rider_refusals(entries, fault, word):
    rows = transit_rows()
    if fault == "missing_month":
        rows.pop(12)
    elif fault == "duplicate_month":
        rows.append(dict(rows[12]))
    elif fault == "negative_riders":
        rows[12]["doha_metro"] = -1
    elif fault == "zero_year":
        for row in rows[12:]:
            row["doha_metro"] = 0
    elif fault == "bad_year":
        rows[0]["year"] = "2024x"
    elif fault == "bad_month":
        rows[0]["month"] = "Invented nonmonth"
    with pytest.raises(Exception, match=f"^{word}$") as error:
        riders(entries["transit_monthly"], rows)
    no_split(error.value)


@pytest.mark.parametrize(
    "field",
    ["year", "month", "lshhr", "public_transport_buses", "doha_metro", "lusail_tram"],
)
@pytest.mark.parametrize("fault", ["missing", "retyped"])
def test_transit_every_column_checked(entries, field, fault):
    for index in (0, 12):
        rows = transit_rows()
        if fault == "missing":
            rows[index].pop(field)
        else:
            rows[index][field] = True
        with pytest.raises(Exception, match=r"^source_schema$") as error:
            riders(entries["transit_monthly"], rows)
        no_split(error.value)


@pytest.mark.parametrize(
    "field", ["public_transport_buses", "doha_metro", "lusail_tram"]
)
@pytest.mark.parametrize("index", [0, 12])
def test_negative_transit_row_refused_in_every_year(entries, field, index):
    rows = transit_rows()
    rows[index][field] = -1
    with pytest.raises(Exception, match=r"^riders_negative$") as error:
        riders(entries["transit_monthly"], rows)
    no_split(error.value)


def test_ratio_above_one_is_not_cut(entries):
    rows = transit_rows()
    for row in rows[12:]:
        row["doha_metro"] = 17 if row["month"] in ("July", "August") else 0
    assert riders(entries["transit_monthly"], rows).ratio == Fraction(6)


def test_zero_summer_is_valid(entries):
    rows = transit_rows()
    rows[18]["doha_metro"] = rows[19]["doha_metro"] = 0
    assert riders(entries["transit_monthly"], rows).ratio == Fraction(0)


@pytest.mark.parametrize("year", ["2023", "2022"])
@pytest.mark.parametrize(
    "field,value,word",
    [
        ("employed_persons", -103, "hours_persons"),
        ("average_work_hours", -1, "hours_range"),
        ("average_work_hours", 169, "hours_range"),
    ],
)
def test_hours_ranges_checked_before_year_selection(entries, year, field, value, word):
    rows = hours_rows()
    rows[0 if year == "2023" else 4][field] = value
    with pytest.raises(Exception, match=f"^{word}$") as error:
        hours(entries["work_hours_act"], rows)
    no_split(error.value)


@pytest.mark.parametrize("key", ["work_hours_act", "transit_monthly"])
@pytest.mark.parametrize("value", [None, "13", 13.0, False, [], {}])
def test_numeric_columns_are_not_coerced(entries, key, value):
    rows = hours_rows() if key == "work_hours_act" else transit_rows()
    field = "employed_persons" if key == "work_hours_act" else "doha_metro"
    rows[0][field] = value
    with pytest.raises(Exception, match=r"^source_schema$") as error:
        if key == "work_hours_act":
            hours(entries[key], rows)
        else:
            riders(entries[key], rows)
    no_split(error.value)


@pytest.mark.parametrize("index", range(12))
def test_every_required_month_is_indispensable(entries, index):
    rows = transit_rows()
    rows.pop(12 + index)
    with pytest.raises(Exception, match=r"^riders_incomplete$") as error:
        riders(entries["transit_monthly"], rows)
    no_split(error.value)


@pytest.mark.parametrize("index", range(12))
def test_every_required_month_is_unique(entries, index):
    rows = transit_rows()
    rows.append(dict(rows[12 + index]))
    with pytest.raises(Exception, match=r"^riders_duplicate$") as error:
        riders(entries["transit_monthly"], rows)
    no_split(error.value)


@pytest.mark.parametrize(
    "key,word",
    [
        ("work_hours_act", "hours_year_missing"),
        ("transit_monthly", "riders_incomplete"),
    ],
)
def test_empty_exports_refused(entries, key, word):
    with pytest.raises(Exception, match=f"^{word}$") as error:
        if key == "work_hours_act":
            hours(entries[key], [])
        else:
            riders(entries[key], [])
    no_split(error.value)


def test_outside_category_defence(entries):
    rows = hours_rows()
    rows.append(dict(rows[0], gender="Invented outside category"))
    with pytest.raises(Exception) as error:
        hours(entries["work_hours_act"], rows)
    assert type(error.value) is ValueError
    assert str(error.value) in ("hours_category", "hours_incomplete")


def test_empty_year_defence(entries):
    with pytest.raises(Exception) as error:
        hours(entries["work_hours_act"], hours_rows()[4:])
    assert type(error.value) is ValueError
    assert str(error.value) in (
        "hours_year_missing",
        "hours_incomplete",
        "hours_no_persons",
    )


def test_rider_result_is_immutable(entries):
    result = riders(entries["transit_monthly"])
    assert {field.name for field in fields(result)} == {
        "year",
        "source_id",
        "sha256",
        "ratio",
    }
    assert not hasattr(result, "__dict__")
    with pytest.raises(FrozenInstanceError):
        result.ratio = Fraction(0)


def test_order_independent_values(entries):
    first = hours(entries["work_hours_act"])
    second = hours(entries["work_hours_act"], list(reversed(hours_rows())))
    assert first.hours_by_activity == second.hours_by_activity
    assert first.sha256 != second.sha256
    assert (
        riders(entries["transit_monthly"]).ratio
        == riders(entries["transit_monthly"], list(reversed(transit_rows()))).ratio
    )


@given(
    persons=st.tuples(st.integers(0, 10000), st.integers(1, 10000)),
    averages=st.tuples(st.integers(0, 168), st.integers(0, 168)),
)
@example(persons=(0, 1), averages=(0, 168))
@example(persons=(1, 1), averages=(168, 0))
def test_combined_hours_between_activity_extremes(entries, persons, averages):
    entry = entries["work_hours_act"]
    rows = [
        hour_row("Invented studio", category, n, h)
        for category, n, h in zip(sorted(CATEGORIES), persons, averages, strict=True)
    ]
    combined = dict(
        hours(entry, rows, activities=frozenset({"Invented studio"})).hours_by_activity
    )["Invented studio"]
    assert min(averages) <= combined <= max(averages)
