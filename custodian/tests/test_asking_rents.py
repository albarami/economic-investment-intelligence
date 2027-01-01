"""Monthly asking rents as one source publishes them (S6-T40).

The strict reader of one file, the review file of the whole country, the rows
of the table and one month from its snapshot. Every name, month and amount
here is invented; none comes from the source.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_core.calc.asking_rent_compare import RentCompareError, compare_asking_rents
from eii_custodian.publicdata.fetch import fingerprint
from eii_custodian.publicdata.fetch.registry import Cadence, Entry
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.review.cache_fixture import write_cached
from eii_custodian.publicdata.singles.asking_rents import (
    AskingRentError,
    RentRow,
    asking_rent_rows,
    load_country_labels,
    parse_asking_rents,
    read_rent_month,
)

HEADER = (
    "month,purpose,area,area_ar,home_type,median_qar,middle_half_low_qar,"
    "middle_half_high_qar,listings_counted,price_basis"
)
RENT = "median asking rent per month"
SALE = "median asking price"
AR_COUNTRY = "بلد مخترع"
AR_A = "منطقة مخترعة أ"
AR_B = "منطقة مخترعة ب"
AR_OTHER = "منطقة مخترعة ج"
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
# File A of the packet, line for line; index 0 is line 1 of the file.
FILE_A = (
    HEADER,
    f"2031-01,rent,Invented Country,{AR_COUNTRY},All homes,5000,4000,7000,90,{RENT}",
    f"2031-01,rent,Invented Area A,{AR_A},All homes,4800,3900,6600,40,{RENT}",
    f"2031-01,rent,Invented Area A,{AR_A},Studio apartment,2100,1900,2400,6,{RENT}",
    f"2031-01,rent,Invented Area A,{AR_A},1-bedroom apartment,3300,3000,3700,9,{RENT}",
    f"2031-01,rent,Invented Area A,{AR_A},2-bedroom apartment,4700,4100,5600,14,{RENT}",
    f'2031-01,rent,Invented Area A,{AR_A},"2-bedroom apartment, furnished",'
    f"5200,4900,6100,7,{RENT}",
    f'2031-01,rent,Invented Area A,{AR_A},"2-bedroom apartment, unfurnished",'
    f"4300,3900,4800,7,{RENT}",
    f"2031-01,rent,Invented Area A,{AR_A},3-bedroom apartment,6400,5800,7300,5,{RENT}",
    f"2031-01,rent,Invented Area B,,2-bedroom apartment,5900,5000,6900,11,{RENT}",
    f'2031-01,rent,Invented Area B,,"Apartment, 4+ bedrooms",9100,8000,9900,5,{RENT}',
    f"2031-01,rent,Invented Area B,,Villa,12500,11000,15000,8,{RENT}",
    f"2031-01,rent,Invented-Area B,,2-bedroom apartment,6100,5500,7000,5,{RENT}",
    f"2031-01,rent,Invented Street 1,,2-bedroom apartment,4500,4500,4500,5,{RENT}",
    f"2031-01,rent,Invented Compound C,,Villa,14000,13000,15500,6,{RENT}",
    f"2031-01,sale,Invented Area A,{AR_A},2-bedroom apartment,"
    f"910000,800000,990000,12,{SALE}",
    f"2031-01,sale,Invented Area B,,Villa,3100000,2900000,3600000,5,{SALE}",
)
FILE_B = (
    HEADER,
    f"2031-02,rent,Invented Area A,{AR_A},2-bedroom apartment,4750,4150,5700,16,{RENT}",
    f"2031-02,rent,Invented Area B,{AR_B},2-bedroom apartment,5850,5000,6800,10,{RENT}",
)
# The fourteen rent rows of file A, written out by hand: area, Arabic name,
# home type, median, lower and upper end of the middle half, listings counted.
EXPECTED_A = (
    ("Invented Country", AR_COUNTRY, "All homes", 5000, 4000, 7000, 90),
    ("Invented Area A", AR_A, "All homes", 4800, 3900, 6600, 40),
    ("Invented Area A", AR_A, "Studio apartment", 2100, 1900, 2400, 6),
    ("Invented Area A", AR_A, "1-bedroom apartment", 3300, 3000, 3700, 9),
    ("Invented Area A", AR_A, "2-bedroom apartment", 4700, 4100, 5600, 14),
    ("Invented Area A", AR_A, "2-bedroom apartment, furnished", 5200, 4900, 6100, 7),
    ("Invented Area A", AR_A, "2-bedroom apartment, unfurnished", 4300, 3900, 4800, 7),
    ("Invented Area A", AR_A, "3-bedroom apartment", 6400, 5800, 7300, 5),
    ("Invented Area B", None, "2-bedroom apartment", 5900, 5000, 6900, 11),
    ("Invented Area B", None, "Apartment, 4+ bedrooms", 9100, 8000, 9900, 5),
    ("Invented Area B", None, "Villa", 12500, 11000, 15000, 8),
    ("Invented-Area B", None, "2-bedroom apartment", 6100, 5500, 7000, 5),
    ("Invented Street 1", None, "2-bedroom apartment", 4500, 4500, 4500, 5),
    ("Invented Compound C", None, "Villa", 14000, 13000, 15500, 6),
)
EXPECTED_B = (
    ("Invented Area A", AR_A, "2-bedroom apartment", 4750, 4150, 5700, 16),
    ("Invented Area B", AR_B, "2-bedroom apartment", 5850, 5000, 6800, 10),
)
TABLE_FIELDS = [
    "area_label",
    "area_label_ar",
    "area_kind",
    "area_match",
    "period",
    "home_type",
    "rent_median_qar_month",
    "rent_low_qar_month",
    "rent_high_qar_month",
    "listing_count",
    "fact_label",
    "source_key",
    "source_id",
]
# Every label and every amount of file A: none may stand in the text of an error.
SILENT = (
    "Invented",
    "Country",
    "Area",
    "Street",
    "Compound",
    AR_COUNTRY,
    AR_A,
    AR_B,
    AR_OTHER,
    *HOME_TYPES,
    RENT,
    SALE,
    *(str(figure) for row in EXPECTED_A for figure in row[3:6]),
    "910000",
    "800000",
    "990000",
    "3100000",
    "2900000",
    "3600000",
)
COMMITTED = (
    Path(__file__).resolve().parents[1] / "publicdata/review/asking_rent_areas.csv"
)


def body(lines: tuple[str, ...] | list[str]) -> bytes:
    """The bytes of one file: UTF-8, no byte order mark, every line ended CR LF."""
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def changed(line: int, old: str, new: str) -> bytes:
    """File A with one change on one line; the old text must stand there once."""
    lines = list(FILE_A)
    assert lines[line - 1].count(old) == 1, (line, old)
    lines[line - 1] = lines[line - 1].replace(old, new)
    return body(lines)


def entry(month: str) -> Entry:
    """One row of the invented registry of these tests, built as an Entry."""
    return Entry(
        refetch=Cadence("none", "frequency_unconfirmed", ""),
        key=f"invented_rents/{month}",
        source_id="invented_rents",
        slug="",
        kind="https_file",
        title_en=f"Invented rent statistics, {month}",
        publisher="Invented publisher",
        licence_id="CC-BY-4.0",
        licence_basis="dataset",
        decision_record="",
        fetch_host="rents.invalid",
        url=f"https://rents.invalid/invented-{month}.csv",
        terms_url="https://rents.invalid/terms",
        nightly_live_fetch=False,
        public_splits=(),
        commit_allowed=False,
        release_tables=(),
        caveat_keys=(),
        columns=(),
        row_count_min=None,
        row_count_max=None,
        period_first="",
        period_last="",
        period_field="",
        reconciliation="none",
        skip_reason="",
        extension="csv",
        landing_url="https://rents.invalid/",
        terms_words="Invented terms",
        terms_read_on="2026-12-29",
    )


JANUARY = entry("2031-01")
FEBRUARY = entry("2031-02")


def review_file(folder: Path, *lines: str, header: str = "area,area_kind") -> Path:
    path = folder / "asking_rent_areas.csv"
    path.write_text("\n".join((header, *lines)) + "\n", encoding="utf-8")
    return path


def released(row: RentRow) -> tuple[object, ...]:
    """The cells of one released row, in the order of EXPECTED_A."""
    return (
        row.area,
        row.area_ar,
        row.home_type,
        row.median_qar,
        row.middle_half_low_qar,
        row.middle_half_high_qar,
        row.listings_counted,
    )


# C1 ------------------------------------------------------------------------


def test_c1_file_a_is_read_and_its_sale_rows_are_left_out_and_counted() -> None:
    parsed = parse_asking_rents(body(FILE_A), "2031-01")
    assert parsed.month == "2031-01"
    assert (parsed.rows_read, parsed.rows_released, parsed.sale_rows_left_out) == (
        16,
        14,
        2,
    )
    assert parsed.rows_read == parsed.rows_released + parsed.sale_rows_left_out
    assert len(parsed.rows) == parsed.rows_released
    assert tuple(released(row) for row in parsed.rows) == EXPECTED_A
    for row in parsed.rows:
        assert row.month == "2031-01"
        assert row.price_basis == RENT
        assert row.area_match == "not_reviewed"
        assert type(row.median_qar) is int
        assert type(row.middle_half_low_qar) is int
        assert type(row.middle_half_high_qar) is int
        assert type(row.listings_counted) is int
    sale_amounts = {910000, 800000, 990000, 3100000, 2900000, 3600000}
    assert not sale_amounts & {
        figure for row in parsed.rows for figure in released(row)
    }


def test_c1_file_b_has_no_sale_row() -> None:
    parsed = parse_asking_rents(body(FILE_B), "2031-02")
    assert (parsed.rows_read, parsed.rows_released, parsed.sale_rows_left_out) == (
        2,
        2,
        0,
    )
    assert tuple(released(row) for row in parsed.rows) == EXPECTED_B


# C2 ------------------------------------------------------------------------


def both_months() -> list[dict[str, object]]:
    january = parse_asking_rents(body(FILE_A), "2031-01")
    february = parse_asking_rents(body(FILE_B), "2031-02")
    return asking_rent_rows([(JANUARY, january), (FEBRUARY, february)], frozenset())


def test_c2_two_months_make_one_table_and_each_row_has_the_key_of_its_month() -> None:
    table = both_months()
    assert len(table) == 16
    assert [
        (
            row["period"],
            row["source_key"],
            row["source_id"],
            row["area_label"],
            row["area_label_ar"],
            row["home_type"],
            row["rent_median_qar_month"],
            row["rent_low_qar_month"],
            row["rent_high_qar_month"],
            row["listing_count"],
        )
        for row in table
    ] == [
        ("2031-01", "invented_rents/2031-01", "invented_rents", *cells)
        for cells in EXPECTED_A
    ] + [
        ("2031-02", "invented_rents/2031-02", "invented_rents", *cells)
        for cells in EXPECTED_B
    ]
    assert {row["fact_label"] for row in table} == {"asking rents from listings"}


def test_c2_january_keeps_its_empty_arabic_name() -> None:
    table = both_months()
    names = {
        (row["period"], row["area_label_ar"])
        for row in table
        if row["area_label"] == "Invented Area B"
    }
    assert names == {("2031-01", None), ("2031-02", AR_B)}
    january = [
        row
        for row in table
        if row["period"] == "2031-01" and row["area_label"] == "Invented Area B"
    ]
    assert len(january) == 3
    assert all(row["area_label_ar"] is None for row in january)


def test_c2_an_empty_arabic_name_is_not_filled_from_another_row_of_its_file() -> None:
    lines = list(FILE_A)
    lines[11] = lines[11].replace(
        "Invented Area B,,Villa", f"Invented Area B,{AR_B},Villa"
    )
    parsed = parse_asking_rents(body(lines), "2031-01")
    names = [row.area_ar for row in parsed.rows if row.area == "Invented Area B"]
    assert names == [None, None, AR_B]


def test_c2_a_month_under_the_key_of_another_month_refuses() -> None:
    january = parse_asking_rents(body(FILE_A), "2031-01")
    with pytest.raises(AskingRentError) as caught:
        asking_rent_rows([(FEBRUARY, january)], frozenset())
    assert (caught.value.reason, caught.value.line) == ("month", None)
    assert asking_rent_rows([(JANUARY, january)], frozenset())


def test_c2_one_month_handed_in_twice_refuses() -> None:
    january = parse_asking_rents(body(FILE_A), "2031-01")
    with pytest.raises(AskingRentError) as caught:
        asking_rent_rows([(JANUARY, january), (JANUARY, january)], frozenset())
    assert (caught.value.reason, caught.value.line) == ("repeated", None)


# C3 ------------------------------------------------------------------------

SECOND_VILLA = f"2031-01,rent,Invented Area B,,Villa,12000,10000,14000,9,{RENT}"
ROW_6 = "2-bedroom apartment,4700,4100,5600,14,"
REFUSED = {
    "F1 byte order mark": (b"\xef\xbb\xbf" + body(FILE_A), "encoding", 1),
    "F2 not UTF-8": (
        body(FILE_A).replace(b"Invented Area A", b"Invented\xff Area A", 1),
        "encoding",
        3,
    ),
    "F3 line ends LF alone": (body(FILE_A).replace(b"\r\n", b"\n"), "line_ends", 1),
}


def _without_count(line: str) -> str:
    head, basis = line.rsplit(",", 1)
    return head.rsplit(",", 1)[0] + "," + basis


REFUSED["F4 column listings_counted missing"] = (
    body([_without_count(line) for line in FILE_A]),
    "header",
    1,
)
REFUSED.update(
    {
        "F5 an eleventh column agent": (
            body(
                [HEADER + ",agent", *(line + ",Invented Agent" for line in FILE_A[1:])]
            ),
            "header",
            1,
        ),
        "F6 two columns changed over": (
            body(
                [
                    HEADER.replace(
                        "median_qar,middle_half_low_qar",
                        "middle_half_low_qar,median_qar",
                    ),
                    *FILE_A[1:],
                ]
            ),
            "header",
            1,
        ),
        "F7 a row with nine cells": (changed(6, "14," + RENT, "14"), "row_shape", 6),
        "F8 home type Penthouse": (changed(12, "Villa", "Penthouse"), "home_type", 12),
        "F9 home type villa in small letters": (
            changed(12, "Villa", "villa"),
            "home_type",
            12,
        ),
        "F10 purpose lease": (changed(6, ",rent,", ",lease,"), "purpose", 6),
        "F11 a rent row with the basis of a sale": (
            changed(6, RENT, SALE),
            "price_basis",
            6,
        ),
        "F12 basis agreed rent": (
            changed(6, RENT, "median agreed rent per month"),
            "price_basis",
            6,
        ),
        "F13 one row of another month": (changed(6, "2031-01", "2031-02"), "month", 6),
        "F14 month 2031-13": (changed(6, "2031-01", "2031-13"), "month", 6),
        "F15 median 4700.5": (changed(6, ",4700,", ",4700.5,"), "amount", 6),
        "F15 median 4,700": (changed(6, ",4700,", ',"4,700",'), "amount", 6),
        "F15 median with a space": (changed(6, ",4700,", ", 4700,"), "amount", 6),
        "F15 median -1": (changed(6, ",4700,", ",-1,"), "amount", 6),
        "F15 median 0": (changed(6, ",4700,", ",0,"), "amount", 6),
        "F15 median empty": (changed(6, ",4700,", ",,"), "amount", 6),
        "F16 low above the median": (changed(6, ",4100,", ",4800,"), "order", 6),
        "F17 high below the median": (changed(6, ",5600,", ",4600,"), "order", 6),
        "F18 count empty": (changed(6, ",5600,14,", ",5600,,"), "count", 6),
        "F18 count 0": (changed(6, ",5600,14,", ",5600,0,"), "count", 6),
        "F18 count 5.0": (changed(6, ",5600,14,", ",5600,5.0,"), "count", 6),
        "F19 count 4": (changed(6, ",5600,14,", ",5600,4,"), "count_small", 6),
        "F20 a group a second time with other amounts": (
            body([*FILE_A[:12], SECOND_VILLA, *FILE_A[12:]]),
            "repeated",
            13,
        ),
        "F21 area empty": (changed(6, ",Invented Area A,", ",,"), "area", 6),
        "F22 the header alone": (body([HEADER]), "empty", 1),
        "F23 a sale row with an unknown home type": (
            changed(17, "Villa", "Penthouse"),
            "home_type",
            17,
        ),
        "F24 one area label with two Arabic names": (
            changed(6, AR_A, AR_OTHER),
            "area_ar",
            6,
        ),
    }
)
# Beyond the packet: one more fault for each refusal branch, one input changed.
SHARP = {
    "a bare line feed inside a line": (
        changed(6, "Invented Area A", "Invented\nArea A"),
        "line_ends",
        6,
    ),
    "a bare carriage return inside a line": (
        changed(6, "Invented Area A", "Invented\rArea A"),
        "line_ends",
        6,
    ),
    "the last line not ended": (body(FILE_A)[:-2], "line_ends", 17),
    "a NUL inside a label": (
        changed(6, "Invented Area A", "Invented\x00Area A"),
        "encoding",
        6,
    ),
    "a tab inside a label": (
        changed(6, "Invented Area A", "Invented\tArea A"),
        "encoding",
        6,
    ),
    "no bytes at all": (b"", "header", 1),
    "an empty line between rows": (
        body([*FILE_A[:6], "", *FILE_A[6:]]),
        "row_shape",
        7,
    ),
    "an empty line at the end": (body([*FILE_A, ""]), "row_shape", 18),
    "a quote that never closes": (
        changed(
            7, '"2-bedroom apartment, furnished"', '"2-bedroom apartment, furnished'
        ),
        "row_shape",
        7,
    ),
    "text after a closed quote": (
        changed(7, 'furnished",', 'furnished"x,'),
        "row_shape",
        7,
    ),
    "an eleventh cell in one row": (
        changed(6, "14," + RENT, "14," + RENT + ",x"),
        "row_shape",
        6,
    ),
    "area of spaces alone": (changed(6, ",Invented Area A,", ",  ,"), "area", 6),
    "Arabic name of spaces alone": (
        changed(10, "Area B,,", "Area B, ,"),
        "area_ar",
        10,
    ),
    "low 0": (changed(6, ",4100,", ",0,"), "amount", 6),
    "high with a point": (changed(6, ",5600,", ",5600.0,"), "amount", 6),
    "median with a leading nought": (changed(6, ",4700,", ",04700,"), "amount", 6),
    "median in other digits": (
        changed(6, ",4700,", ",\u0664\u0667\u0660\u0660,"),
        "amount",
        6,
    ),
    "median with a plus sign": (changed(6, ",4700,", ",+4700,"), "amount", 6),
    "median as a power": (changed(6, ",4700,", ",47e2,"), "amount", 6),
    "median of very many digits": (
        changed(6, ",4700,", "," + "9" * 5000 + ","),
        "amount",
        6,
    ),
    "count in other digits": (
        changed(6, ",5600,14,", ",5600,\u0661\u0664,"),
        "count",
        6,
    ),
    "count -5": (changed(6, ",5600,14,", ",5600,-5,"), "count", 6),
    "count of very many digits": (
        changed(6, ",5600,14,", ",5600," + "9" * 5000 + ","),
        "count",
        6,
    ),
    "count 1": (changed(6, ",5600,14,", ",5600,1,"), "count_small", 6),
    "purpose in capitals": (changed(6, ",rent,", ",Rent,"), "purpose", 6),
    "home type with a letter more": (changed(12, "Villa", "Villas"), "home_type", 12),
    "home type with a space after it": (
        changed(12, "Villa", "Villa "),
        "home_type",
        12,
    ),
    "home type with a word more": (
        changed(6, ",2-bedroom apartment,", ',"2-bedroom apartment, semi-furnished",'),
        "home_type",
        6,
    ),
    "purpose with a space after it": (changed(6, ",rent,", ",rent ,"), "purpose", 6),
    "basis with a word more": (changed(6, RENT, RENT + " net"), "price_basis", 6),
    "a sale row with the basis of a rent": (changed(17, SALE, RENT), "price_basis", 17),
    "a sale row with a count below the floor": (
        changed(17, ",3600000,5,", ",3600000,4,"),
        "count_small",
        17,
    ),
    "a sale row a second time": (body([*FILE_A, FILE_A[16]]), "repeated", 18),
    "a row a second time, cell for cell": (body([*FILE_A, FILE_A[5]]), "repeated", 18),
    "the header in capitals": (body([HEADER.upper(), *FILE_A[1:]]), "header", 1),
    "the header twice": (body([HEADER, *FILE_A]), "month", 2),
}


def test_c3_file_a_is_the_lawful_neighbour_of_every_refused_file() -> None:
    parsed = parse_asking_rents(body(FILE_A), "2031-01")
    assert (parsed.rows_read, parsed.rows_released, parsed.sale_rows_left_out) == (
        16,
        14,
        2,
    )


@pytest.mark.parametrize("name", [*REFUSED, *SHARP])
def test_c3_a_refused_file_is_refused_whole_with_its_reason_word(name: str) -> None:
    refused, reason, line = {**REFUSED, **SHARP}[name]
    assert refused != body(FILE_A)
    with pytest.raises(AskingRentError) as caught:
        parse_asking_rents(refused, "2031-01")
    assert (caught.value.reason, caught.value.line) == (reason, line)
    text = str(caught.value)
    assert text == f"{reason} line {line}"
    assert not [word for word in SILENT if word in text]
    assert (caught.value.__cause__, caught.value.__context__) == (None, None)


def test_c3_every_packet_number_from_f1_to_f24_is_run() -> None:
    numbers = {name.split()[0] for name in REFUSED}
    assert numbers == {f"F{number}" for number in range(1, 25)}
    assert len(REFUSED) == 31


@pytest.mark.parametrize("month", ["2031-13", "2031-00", "2031", "31-01", "2031-1", ""])
def test_c3_a_month_handed_in_that_is_no_real_month_refuses(month: str) -> None:
    with pytest.raises(AskingRentError) as caught:
        parse_asking_rents(body(FILE_A), month)
    assert (caught.value.reason, caught.value.line) == ("month", None)
    assert str(caught.value) == "month"


def test_c3_a_file_of_an_unreal_month_refuses_though_every_row_agrees() -> None:
    unreal = body([line.replace("2031-01", "2031-13") for line in FILE_A])
    with pytest.raises(AskingRentError) as caught:
        parse_asking_rents(unreal, "2031-13")
    assert (caught.value.reason, caught.value.line) == ("month", None)
    december = body([line.replace("2031-01", "2031-12") for line in FILE_A])
    assert parse_asking_rents(december, "2031-12").rows_read == 16


def test_c3_the_month_of_the_file_must_be_the_month_handed_in() -> None:
    with pytest.raises(AskingRentError) as caught:
        parse_asking_rents(body(FILE_A), "2031-02")
    assert (caught.value.reason, caught.value.line) == ("month", 2)
    assert parse_asking_rents(body(FILE_B), "2031-02").rows_read == 2


# C4 and C5 -----------------------------------------------------------------


def january_table(country: frozenset[str] = frozenset()) -> list[dict[str, object]]:
    parsed = parse_asking_rents(body(FILE_A), "2031-01")
    return asking_rent_rows([(JANUARY, parsed)], country)


def test_c4_two_spellings_stay_two_labels() -> None:
    table = january_table()
    labels = [row["area_label"] for row in table]
    assert labels.count("Invented Area B") == 3
    assert labels.count("Invented-Area B") == 1
    assert len(set(labels)) == 6
    two_bedroom = {
        row["area_label"]: (
            row["rent_median_qar_month"],
            row["rent_low_qar_month"],
            row["rent_high_qar_month"],
            row["listing_count"],
        )
        for row in table
        if row["home_type"] == "2-bedroom apartment"
        and row["area_label"] in {"Invented Area B", "Invented-Area B"}
    }
    assert two_bedroom == {
        "Invented Area B": (5900, 5000, 6900, 11),
        "Invented-Area B": (6100, 5500, 7000, 5),
    }


def test_c4_a_street_and_a_compound_are_matched_to_nothing() -> None:
    table = january_table(frozenset({"Invented Country"}))
    for label in ("Invented Street 1", "Invented Compound C"):
        rows = [row for row in table if row["area_label"] == label]
        assert len(rows) == 1
        assert rows[0]["area_kind"] == "not_reviewed"
        assert rows[0]["area_match"] == "not_reviewed"
    assert {row["area_match"] for row in table} == {"not_reviewed"}


def test_c5_the_fields_of_a_row_as_one_complete_list() -> None:
    table = both_months()
    assert len(table) == 16
    for row in table:
        assert list(row) == TABLE_FIELDS
        assert type(row["listing_count"]) is int
        assert type(row["rent_median_qar_month"]) is int
        assert type(row["rent_low_qar_month"]) is int
        assert type(row["rent_high_qar_month"]) is int
    held = {field for field in TABLE_FIELDS for word in JOIN_WORDS if word in field}
    assert held == set()


# No key of a district, zone, place, building or company, and no coordinate.
JOIN_WORDS = (
    "district",
    "zone",
    "place",
    "building",
    "company",
    "lat",
    "lon",
    "geometry",
    "cell",
)


# C6 ------------------------------------------------------------------------


def test_c6_the_committed_review_file_has_its_header_alone() -> None:
    assert load_country_labels(COMMITTED) == frozenset()
    assert COMMITTED.read_bytes() == b"area,area_kind\n"


def test_c6_the_review_file_is_declared_as_a_shared_fetch_input() -> None:
    """The FDI crosswalk reader may open it during a fetch (decision 0114 item 3)."""
    assert fingerprint.INPUT_PARTITION.get("review/asking_rent_areas.csv") == (
        "shared fetch-pass"
    )


def test_c6_v1_the_country_row_is_marked_and_the_other_thirteen_are_not(
    tmp_path: Path,
) -> None:
    labels = load_country_labels(review_file(tmp_path, "Invented Country,country"))
    assert labels == frozenset({"Invented Country"})
    table = january_table(labels)
    kinds = [(row["area_label"], row["area_kind"]) for row in table]
    assert kinds == [("Invented Country", "country")] + [
        (cells[0], "not_reviewed") for cells in EXPECTED_A[1:]
    ]
    assert len(kinds) == 14


def test_c6_v2_no_line_marks_no_row(tmp_path: Path) -> None:
    labels = load_country_labels(review_file(tmp_path))
    assert labels == frozenset()
    assert [row["area_kind"] for row in january_table(labels)] == ["not_reviewed"] * 14


def test_c6_a_label_is_matched_letter_for_letter(tmp_path: Path) -> None:
    labels = load_country_labels(review_file(tmp_path, "invented country,country"))
    assert [row["area_kind"] for row in january_table(labels)] == ["not_reviewed"] * 14


def test_c6_country_labels_are_the_set_of_the_review_file_never_a_text() -> None:
    parsed = parse_asking_rents(body(FILE_A), "2031-01")
    for labels in ("Invented Country", ["Invented Country"], ("Invented Country",)):
        with pytest.raises(AskingRentError) as caught:
            asking_rent_rows([(JANUARY, parsed)], labels)
        assert (caught.value.reason, caught.value.line) == ("review_file", None)
    marked = asking_rent_rows([(JANUARY, parsed)], frozenset({"Invented Country"}))
    assert [row["area_kind"] for row in marked].count("country") == 1


def test_c6_a_comment_line_is_no_line_of_the_review_file(tmp_path: Path) -> None:
    path = review_file(
        tmp_path, "# checked by another maker", "Invented Country,country"
    )
    assert load_country_labels(path) == frozenset({"Invented Country"})


@pytest.mark.parametrize(
    ("lines", "header", "reason"),
    [
        (("Invented Area A,district",), "area,area_kind", "area_kind"),
        (("Invented Country,Country",), "area,area_kind", "area_kind"),
        (("Invented Country,",), "area,area_kind", "area_kind"),
        (
            ("Invented Country,country", "Invented Country,country"),
            "area,area_kind",
            "area_repeated",
        ),
        (("Invented Country,country",), "area,kind", "review_file"),
        (("Invented Country,country",), "area_kind,area", "review_file"),
        (("Invented Country,country",), "area,area_kind,note", "review_file"),
        ((",country",), "area,area_kind", "review_file"),
        (("  ,country",), "area,area_kind", "review_file"),
        (("Invented Country,country,x",), "area,area_kind", "review_file"),
        (("Invented Country",), "area,area_kind", "review_file"),
        (('"Invented Country,country',), "area,area_kind", "review_file"),
    ],
    ids=[
        "V3 unknown kind",
        "kind in capitals",
        "kind empty",
        "V4 a label twice",
        "V5 another header",
        "V5 header changed over",
        "V5 a third column",
        "V5 an empty area",
        "area of spaces alone",
        "a row of three cells",
        "a row of one cell",
        "a quote that never closes",
    ],
)
def test_c6_a_faulty_review_file_refuses(
    tmp_path: Path, lines: tuple[str, ...], header: str, reason: str
) -> None:
    good = load_country_labels(review_file(tmp_path, "Invented Country,country"))
    assert good == frozenset({"Invented Country"})
    with pytest.raises(AskingRentError) as caught:
        load_country_labels(review_file(tmp_path, *lines, header=header))
    assert (caught.value.reason, caught.value.line) == (reason, None)
    assert str(caught.value) == reason
    assert (caught.value.__cause__, caught.value.__context__) == (None, None)


def test_c6_a_review_file_that_is_absent_refuses(tmp_path: Path) -> None:
    with pytest.raises(AskingRentError) as caught:
        load_country_labels(tmp_path / "absent.csv")
    assert caught.value.reason == "review_file"
    assert (caught.value.__cause__, caught.value.__context__) == (None, None)


def test_c6_a_review_file_that_is_not_utf8_refuses_and_keeps_no_byte(
    tmp_path: Path,
) -> None:
    path = tmp_path / "asking_rent_areas.csv"
    path.write_bytes(b"area,area_kind\nInvented\xff Country,country\n")
    with pytest.raises(AskingRentError) as caught:
        load_country_labels(path)
    assert caught.value.reason == "review_file"
    assert (caught.value.__cause__, caught.value.__context__) == (None, None)


# C7 ------------------------------------------------------------------------


def test_c7_a_month_from_an_invented_snapshot(tmp_path: Path) -> None:
    digest = write_cached(tmp_path, JANUARY, body(FILE_A)).stem
    parsed, receipt = read_rent_month(tmp_path, JANUARY, digest)
    assert parsed.month == "2031-01"
    assert (parsed.rows_read, parsed.rows_released, parsed.sale_rows_left_out) == (
        16,
        14,
        2,
    )
    assert tuple(released(row) for row in parsed.rows) == EXPECTED_A
    assert receipt["sha256"] == digest
    assert receipt["bytes"] == len(body(FILE_A))
    assert receipt["key"] == "invented_rents/2031-01"
    assert receipt["source_id"] == "invented_rents"
    assert receipt["licence_id"] == "CC-BY-4.0"
    assert receipt["fetch_url"] == "https://rents.invalid/invented-2031-01.csv"
    assert receipt["retrieved_utc"] == "2026-11-01T00:00:00Z"


def test_c7_the_month_is_taken_from_the_end_of_the_registry_key(tmp_path: Path) -> None:
    digest = write_cached(tmp_path, FEBRUARY, body(FILE_A)).stem
    with pytest.raises(AskingRentError) as caught:
        read_rent_month(tmp_path, FEBRUARY, digest)
    assert (caught.value.reason, caught.value.line) == ("month", 2)
    digest = write_cached(tmp_path, FEBRUARY, body(FILE_B)).stem
    parsed, receipt = read_rent_month(tmp_path, FEBRUARY, digest)
    assert (parsed.month, parsed.rows_read) == ("2031-02", 2)
    assert receipt["key"] == "invented_rents/2031-02"


def test_c7_a_changed_byte_refuses(tmp_path: Path) -> None:
    stored = write_cached(tmp_path, JANUARY, body(FILE_A))
    digest = stored.stem
    assert read_rent_month(tmp_path, JANUARY, digest)[0].rows_read == 16
    lawful = body(FILE_A).replace(b",5000,4000,7000,", b",5001,4000,7000,")
    assert parse_asking_rents(lawful, "2031-01").rows_read == 16
    assert len(lawful) == len(body(FILE_A))
    stored.write_bytes(lawful)
    with pytest.raises(FrameError, match=r"^invented_rents: snapshot_hash_mismatch$"):
        read_rent_month(tmp_path, JANUARY, digest)


def test_c7_a_wrong_sum_refuses(tmp_path: Path) -> None:
    stored = write_cached(tmp_path, JANUARY, body(FILE_A))
    digest = stored.stem
    assert read_rent_month(tmp_path, JANUARY, digest)[0].rows_read == 16
    receipts = sorted(stored.parent.glob(digest + ".meta.json"))
    assert len(receipts) == 1
    receipt = json.loads(receipts[0].read_text(encoding="utf-8"))
    assert receipt["sha256"] == digest
    receipt["sha256"] = "0" * 64
    receipts[0].write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(FrameError, match=r"^invented_rents: snapshot_hash_mismatch$"):
        read_rent_month(tmp_path, JANUARY, digest)
    with pytest.raises(FrameError, match=r"^invented_rents: snapshot_index_invalid$"):
        read_rent_month(tmp_path, JANUARY, "0" * 64)


def test_c7_a_missing_selection_refuses(tmp_path: Path) -> None:
    digest = write_cached(tmp_path, JANUARY, body(FILE_A)).stem
    assert read_rent_month(tmp_path, JANUARY, digest)[0].rows_read == 16
    with pytest.raises(FrameError, match=r"^invented_rents: snapshot_path_invalid$"):
        read_rent_month(tmp_path, JANUARY, "")
    with pytest.raises(FrameError, match=r"^invented_rents: snapshot_index_invalid$"):
        read_rent_month(tmp_path, FEBRUARY, digest)


# The two halves fit: the rows of the table answer the comparison of the core.


def test_the_rows_of_the_table_answer_the_comparison(tmp_path: Path) -> None:
    labels = load_country_labels(review_file(tmp_path, "Invented Country,country"))
    table = january_table(labels)
    result = compare_asking_rents(
        table,
        period="2031-01",
        home_type="2-bedroom apartment",
        areas=("Invented Area B", "Invented Area A"),
    )
    assert [
        (
            area.area_label,
            area.rent_median_qar_month,
            area.rent_low_qar_month,
            area.rent_high_qar_month,
            area.listing_count,
            area.source_key,
        )
        for area in result.areas
    ] == [
        ("Invented Area B", 5900, 5000, 6900, 11, "invented_rents/2031-01"),
        ("Invented Area A", 4700, 4100, 5600, 14, "invented_rents/2031-01"),
    ]
    with pytest.raises(RentCompareError, match=r"^country_unconfirmed$"):
        compare_asking_rents(
            january_table(load_country_labels(COMMITTED)),
            period="2031-01",
            home_type="2-bedroom apartment",
            areas=("Invented Area B", "Invented Area A"),
        )


# Drawn files ---------------------------------------------------------------

DRAWN_AREAS = (
    "Invented Area A",
    "Invented Area B",
    "Invented-Area B",
    "Invented Street 1",
    "Invented Compound C",
    "Invented Country",
)
BASIS = {"rent": RENT, "sale": SALE}


def quoted(cell: str) -> str:
    return '"' + cell + '"' if "," in cell else cell


@st.composite
def lawful_rows(draw: st.DrawFn) -> list[tuple[str, ...]]:
    """Rows of one lawful invented file of month 2031-01, as ten cells each."""
    groups = draw(
        st.lists(
            st.tuples(
                st.sampled_from(("rent", "sale")),
                st.sampled_from(DRAWN_AREAS),
                st.sampled_from(HOME_TYPES),
            ),
            min_size=1,
            max_size=12,
            unique=True,
        )
    )
    name = {area: draw(st.sampled_from((AR_A, AR_B))) for area in DRAWN_AREAS}
    rows = []
    for purpose, area, home_type in groups:
        low = draw(st.integers(min_value=1, max_value=90000))
        median = low + draw(st.integers(min_value=0, max_value=90000))
        high = median + draw(st.integers(min_value=0, max_value=90000))
        count = draw(st.integers(min_value=5, max_value=4000))
        shown = name[area] if draw(st.booleans()) else ""
        rows.append(
            (
                "2031-01",
                purpose,
                area,
                shown,
                home_type,
                str(median),
                str(low),
                str(high),
                str(count),
                BASIS[purpose],
            )
        )
    return rows


def rendered(rows: list[tuple[str, ...]]) -> bytes:
    return body([HEADER, *(",".join(quoted(cell) for cell in row) for row in rows)])


@given(rows=lawful_rows())
def test_a_drawn_lawful_file_is_read_back_cell_for_cell(
    rows: list[tuple[str, ...]],
) -> None:
    parsed = parse_asking_rents(rendered(rows), "2031-01")
    rent = [row for row in rows if row[1] == "rent"]
    assert parsed.rows_read == len(rows)
    assert parsed.rows_released == len(rent) == len(parsed.rows)
    assert parsed.sale_rows_left_out == len(rows) - len(rent)
    assert [
        (
            row.month,
            row.area,
            row.area_ar or "",
            row.home_type,
            str(row.median_qar),
            str(row.middle_half_low_qar),
            str(row.middle_half_high_qar),
            str(row.listings_counted),
            row.price_basis,
        )
        for row in parsed.rows
    ] == [(row[0], *row[2:]) for row in rent]


# One unlawful cell: its column, its token and the reason word it must give.
UNLAWFUL = (
    (0, "2031-02", "month"),
    (0, "", "month"),
    (1, "lease", "purpose"),
    (1, "", "purpose"),
    (2, "", "area"),
    (4, "Penthouse", "home_type"),
    (4, "villa", "home_type"),
    (4, "", "home_type"),
    (5, "0", "amount"),
    (5, "1.5", "amount"),
    (6, "-1", "amount"),
    (6, "", "amount"),
    (7, "1 000", "amount"),
    (7, "\u0661\u0660\u0660", "amount"),
    (8, "0", "count"),
    (8, "5.0", "count"),
    (8, "", "count"),
    (8, "4", "count_small"),
    (9, "median agreed rent per month", "price_basis"),
    (9, "", "price_basis"),
)


@given(
    rows=lawful_rows(),
    fault=st.sampled_from(UNLAWFUL),
    choice=st.integers(min_value=0, max_value=11),
)
def test_one_drawn_unlawful_cell_refuses_the_whole_file(
    rows: list[tuple[str, ...]], fault: tuple[int, str, str], choice: int
) -> None:
    index = choice % len(rows)
    column, token, reason = fault
    cells = list(rows[index])
    cells[column] = token
    spoiled = [*rows[:index], tuple(cells), *rows[index + 1 :]]
    assert parse_asking_rents(rendered(rows), "2031-01").rows_read == len(rows)
    with pytest.raises(AskingRentError) as caught:
        parse_asking_rents(rendered(spoiled), "2031-01")
    assert (caught.value.reason, caught.value.line) == (reason, index + 2)


@settings(deadline=None)
@given(rows=lawful_rows(), country=st.sets(st.sampled_from(DRAWN_AREAS), max_size=2))
def test_drawn_rows_of_the_table_hold_only_what_the_file_holds(
    rows: list[tuple[str, ...]], country: set[str]
) -> None:
    parsed = parse_asking_rents(rendered(rows), "2031-01")
    table = asking_rent_rows([(JANUARY, parsed)], frozenset(country))
    rent = [row for row in rows if row[1] == "rent"]
    assert [
        (
            row["area_label"],
            row["area_label_ar"] or "",
            row["home_type"],
            str(row["rent_median_qar_month"]),
            str(row["rent_low_qar_month"]),
            str(row["rent_high_qar_month"]),
            str(row["listing_count"]),
        )
        for row in table
    ] == [row[2:9] for row in rent]
    for row in table:
        assert list(row) == TABLE_FIELDS
        assert row["area_kind"] == (
            "country" if row["area_label"] in country else "not_reviewed"
        )
        assert row["area_match"] == "not_reviewed"
        assert row["period"] == "2031-01"
        assert row["source_key"] == "invented_rents/2031-01"
