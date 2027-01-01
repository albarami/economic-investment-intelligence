"""Stay lengths from invented labels, years and counts, with the registry shape."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError, asdict, fields, replace
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.series.stay_length import mean_length_of_stay

KEY = "hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month"
MONTHS = tuple(f"Invented-{letter}" for letter in "abcdefghijkl")
GUESTS = "Invented guests (a+b)"
NIGHTS = "Invented nights [x]"


@pytest.fixture(scope="module")
def entry() -> Entry:
    return next(item for item in load_registry() if item.key == KEY)


def year_rows(
    year: int = 2035,
    guests: tuple[int, ...] = (1,) * 11 + (101,),
    nights: tuple[int, ...] = (9,) * 11 + (103,),
) -> list[dict[str, object]]:
    return [
        {
            "month": month,
            "month_ar": "Invented translation",
            "year": f"{year} {label}",
            "sn": "Invented serial",
            "value": value,
        }
        for label, values in ((GUESTS, guests), (NIGHTS, nights))
        for month, value in zip(MONTHS, values, strict=True)
    ]


def calculate(entry: Entry, rows: list[dict[str, object]]):
    body = json.dumps(rows).encode()
    return mean_length_of_stay(entry, body, sha256_hex(body), MONTHS, GUESTS, NIGHTS)


def test_latest_year_ratio_of_annual_sums(entry: Entry) -> None:
    # Later year: (11*9 + 103) / (11*1 + 101) = 202/112 = 101/56.
    rows = year_rows(2034, (7,) * 12, (21,) * 12) + year_rows()
    result = calculate(entry, rows)
    assert result.ratio == Fraction(101, 56)
    assert result.year == 2035
    assert result.key == KEY
    assert result.sha256 == sha256_hex(json.dumps(rows).encode())
    assert isinstance(result.ratio, Fraction)


@pytest.mark.parametrize("measure", [GUESTS, NIGHTS])
def test_later_incomplete_year_is_not_used(entry: Entry, measure: str) -> None:
    later = year_rows(2036, (7,) * 12, (21,) * 12)
    later = [
        row
        for row in later
        if not (row["year"] == f"2036 {measure}" and row["month"] == MONTHS[-1])
    ]
    assert calculate(entry, year_rows() + later).year == 2035


@pytest.mark.parametrize(
    "guests,nights,expected",
    [
        ((0,) + (1,) * 11, (0,) + (2,) * 11, Fraction(2)),
        ((1,) * 12, (0,) + (2,) * 11, Fraction(11, 6)),
        ((0,) + (1,) * 11, (2,) * 12, Fraction(24, 11)),
        ((1,) * 12, (1,) * 12, Fraction(1)),
    ],
)
def test_zero_month_and_equal_totals_are_valid(entry, guests, nights, expected):
    assert calculate(entry, year_rows(guests=guests, nights=nights)).ratio == expected


def test_result_is_immutable_and_contains_no_counts(entry: Entry) -> None:
    result = calculate(entry, year_rows())
    assert tuple(field.name for field in fields(result)) == (
        "year",
        "ratio",
        "key",
        "sha256",
    )
    assert set(asdict(result)) == {"year", "ratio", "key", "sha256"}
    assert not hasattr(result, "__dict__")
    public = repr(result)
    # Annual sums are absent even as substrings in repr; exclude the opaque hash.
    public = public.replace(result.sha256, "HASH")
    for count in ("112", "202"):
        assert count not in public
    with pytest.raises(FrozenInstanceError):
        result.year = 2039


def test_row_order_does_not_matter(entry: Entry) -> None:
    rows = year_rows(2034, (7,) * 12, (21,) * 12) + year_rows()
    original = calculate(entry, rows)
    reordered = calculate(entry, rows[1::2] + rows[::2])
    assert (original.year, original.ratio, original.key) == (
        reordered.year,
        reordered.ratio,
        reordered.key,
    )
    assert original.sha256 != reordered.sha256


@given(
    st.lists(
        st.tuples(st.integers(1, 10000), st.integers(1, 20)), min_size=12, max_size=12
    )
)
def test_ratio_between_monthly_extremes(entry: Entry, pairs) -> None:
    guests = tuple(count for count, _ in pairs)
    nights = tuple(count * stay for count, stay in pairs)
    result = calculate(entry, year_rows(guests=guests, nights=nights))
    monthly = [
        Fraction(night, guest) for guest, night in zip(guests, nights, strict=True)
    ]
    assert min(monthly) <= result.ratio <= max(monthly)


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"entry_key": "invented/other"}, "stay_entry"),
        ({"sha256": "f" * 64}, "stay_hash"),
        ({"body": "not bytes"}, "stay_body"),
        ({"body": b"not JSON"}, "stay_json"),
        ({"body": b"\xff"}, "stay_json"),
        ({"body": b"NaN"}, "stay_json"),
        ({"body": b'[{"value": 1, "value": 2}]'}, "stay_json"),
        ({"body": b"[" * 2000}, "stay_json"),
        ({"body": b"{}"}, "stay_rows"),
        ({"body": b"[3]"}, "stay_rows"),
        ({"months": MONTHS[:-1]}, "stay_months"),
        ({"months": (*MONTHS, "extra")}, "stay_months"),
        ({"months": (MONTHS[0],) * 12}, "stay_months"),
        ({"months": (" ", *MONTHS[1:])}, "stay_months"),
        ({"months": (None, *MONTHS[1:])}, "stay_months"),
        ({"months": "abcdefghijkl"}, "stay_months"),
        ({"months": None}, "stay_months"),
        ({"guests_label": " "}, "stay_guests_label"),
        ({"guests_label": None}, "stay_guests_label"),
        ({"nights_label": "\n"}, "stay_nights_label"),
        ({"nights_label": 3}, "stay_nights_label"),
        ({"nights_label": GUESTS}, "stay_measure_labels"),
    ],
)
def test_call_refusals_are_closed(entry: Entry, change, reason: str) -> None:
    body = json.dumps(year_rows()).encode()
    args = dict(
        entry=entry,
        body=body,
        sha256=sha256_hex(body),
        months=MONTHS,
        guests_label=GUESTS,
        nights_label=NIGHTS,
    )
    if "entry_key" in change:
        args["entry"] = replace(entry, key=change["entry_key"])
    else:
        args.update(change)
    if "body" in change and isinstance(args["body"], bytes):
        args["sha256"] = sha256_hex(args["body"])
    with pytest.raises(Exception) as refused:
        mean_length_of_stay(**args)
    assert type(refused.value) is ValueError
    assert str(refused.value) == reason
    assert repr(refused.value) == f"ValueError('{reason}')"
    assert refused.value.__suppress_context__ or refused.value.__context__ is None


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("extra", "REFUSED_SENTINEL", "stay_columns"),
        ("month_ar", None, "stay_columns"),
        ("sn", 13, "stay_columns"),
        ("year", None, "stay_columns"),
        ("month", 1, "stay_columns"),
        ("value", True, "stay_columns"),
        ("value", "74125", "stay_columns"),
        ("value", None, "stay_columns"),
        ("year", "2035 Other", "stay_year"),
        ("year", "2035 " + GUESTS + "Extra", "stay_year"),
        ("year", "2035 Pre" + GUESTS, "stay_year"),
        ("year", "2034 " + NIGHTS + "Extra", "stay_year"),
        ("year", "2034 Pre" + NIGHTS, "stay_year"),
        ("year", "2035  " + GUESTS, "stay_year"),
        ("year", "2035\t" + GUESTS, "stay_year"),
        ("year", "2035 " + GUESTS + "\n", "stay_year"),
        ("year", " 2035 " + GUESTS, "stay_year"),
        ("year", "203 " + GUESTS, "stay_year"),
        ("year", "20350 " + GUESTS, "stay_year"),
        ("year", "٢٠٣٥ " + GUESTS, "stay_year"),
        ("year", "\uff12\uff10\uff13\uff15 " + GUESTS, "stay_year"),
        ("month", "REFUSED_SENTINEL", "stay_month"),
        ("value", 74125.25, "stay_fraction"),
        ("value", -74125, "stay_negative"),
    ],
)
def test_row_refusals_are_closed_for_unused_years(entry, field, value, reason):
    # Only the older, incomplete year is malformed; the usable year is valid.
    unused = dict(year_rows(2034)[0], **{field: value})
    with pytest.raises(Exception) as refused:
        calculate(entry, [*year_rows(), unused])
    assert type(refused.value) is ValueError
    assert str(refused.value) == reason
    assert repr(refused.value) == f"ValueError('{reason}')"
    assert "74125" not in str(refused.value)
    assert "REFUSED_SENTINEL" not in str(refused.value)


def test_missing_column_refused(entry: Entry) -> None:
    rows = year_rows()
    del rows[0]["sn"]
    with pytest.raises(ValueError, match=r"^stay_columns$"):
        calculate(entry, rows)


def test_duplicate_refused(entry: Entry) -> None:
    rows = year_rows()
    with pytest.raises(ValueError, match=r"^stay_duplicate$"):
        calculate(entry, [*rows, rows[0]])


def test_no_complete_year_refused(entry: Entry) -> None:
    with pytest.raises(ValueError, match=r"^stay_incomplete$"):
        calculate(entry, year_rows()[:-1])


def test_empty_table_refused(entry: Entry) -> None:
    with pytest.raises(ValueError, match=r"^stay_incomplete$"):
        calculate(entry, [])


def test_zero_guests_refused(entry: Entry) -> None:
    with pytest.raises(Exception) as refused:
        calculate(entry, year_rows(guests=(0,) * 12))
    assert type(refused.value) is ValueError
    assert str(refused.value) == "stay_zero_guests"


def test_fewer_nights_refused(entry: Entry) -> None:
    with pytest.raises(ValueError, match=r"^stay_fewer_nights$"):
        calculate(entry, year_rows(nights=(1,) * 12))


def test_does_not_fall_back_from_invalid_latest_totals(entry: Entry) -> None:
    rows = year_rows() + year_rows(2036, (0,) * 12)
    with pytest.raises(ValueError, match=r"^stay_zero_guests$"):
        calculate(entry, rows)


def test_integral_decimal_and_large_integer_are_exact(entry: Entry) -> None:
    rows = year_rows(guests=(10**40,) * 12, nights=(3 * 10**40,) * 12)
    body = json.dumps(rows).encode().replace(str(3 * 10**40).encode(), b"3e40")
    result = mean_length_of_stay(entry, body, sha256_hex(body), MONTHS, GUESTS, NIGHTS)
    assert result.ratio == Fraction(3)


def test_duplicate_in_unused_year_refused(entry: Entry) -> None:
    unused = year_rows(2034)[0]
    with pytest.raises(ValueError, match=r"^stay_duplicate$"):
        calculate(entry, [*year_rows(), unused, unused])


def test_twelve_lead_labels_can_be_a_list(entry: Entry) -> None:
    body = json.dumps(year_rows()).encode()
    result = mean_length_of_stay(
        entry, body, sha256_hex(body), list(MONTHS), GUESTS, NIGHTS
    )
    assert result.ratio == Fraction(101, 56)
