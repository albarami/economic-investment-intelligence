"""Invented rows for the seven series keys of S2-ROWS22B.

Each behaviour test asserts the complete contract rows. Values are the
invented cells, copied, never scaled.
"""

import importlib
from decimal import Decimal

import pytest

from eii_custodian.publicdata.series.figures import contract_rows

SHARE = Decimal("0.12345678901234567")
LESS_THAN_10 = "Establishments with less than 10 Employees"
TEN_OR_MORE = "Establishments with 10 Employees or more"


def _establishment(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    try:
        module = importlib.import_module(
            "eii_custodian.publicdata.series.establishment"
        )
    except ModuleNotFoundError:
        return []
    convert = getattr(module, "sec_hr_size_establishment_rows", None)
    if convert is None:
        return []
    return convert(rows)


def test_wage_sector_rows_copy_workers_and_wage() -> None:
    row = {
        "year": "2021",
        "sector": "Non profit",
        "lqt": "غير ربحي",
        "gender": "Females",
        "lnw": "إناث",
        "paid_employment_workers": 42,
        "monthly_average_wage_qr": 9001,
    }
    assert contract_rows("wage_sector", [row]) == [
        {
            "table_code": "wage_sector",
            "period": "2021",
            "breakdown_key": "gender=Females&sector=Non%20profit",
            "indicator": "paid_workers",
            "value": 42,
            "unit": "persons",
        },
        {
            "table_code": "wage_sector",
            "period": "2021",
            "breakdown_key": "gender=Females&sector=Non%20profit",
            "indicator": "monthly_average_wage",
            "value": 9001,
            "unit": "QAR",
        },
    ]


def test_wage_bands_priv_copies_percentage_unrounded() -> None:
    row = {
        "year": "2024",
        "wage_group": "1000 Riyals",
        "fy_l_jr": "فئة تجريبية",
        "number_of_occupations": 7,
        "percentage": SHARE,
    }
    assert contract_rows("wage_bands_priv", [row]) == [
        {
            "table_code": "wage_bands_priv",
            "period": "2024",
            "breakdown_key": "wage_group=1000%20Riyals",
            "indicator": "occupations",
            "value": 7,
            "unit": "count",
        },
        {
            "table_code": "wage_bands_priv",
            "period": "2024",
            "breakdown_key": "wage_group=1000%20Riyals",
            "indicator": "share_of_occupations",
            "value": SHARE,
            "unit": "percent",
        },
    ]


def test_sec_hr_comp_occ_copies_compensation_in_thousands() -> None:
    row = {
        "year": "2023",
        "type_of_compensation": "Payments In-kind",
        "nw_lt_wyd": "المزايا العينية",
        "occupation": "Clerks",
        "lmhn": "كتبة",
        "compensation_of_employees_value_in_1_000_qr": 8800,
    }
    assert contract_rows("sec_hr_comp_occ", [row]) == [
        {
            "table_code": "sec_hr_comp_occ",
            "period": "2023",
            "breakdown_key": "occupation=Clerks&type_of_compensation=Payments%20In-kind",
            "indicator": "compensation",
            "value": 8800,
            "unit": "QAR_thousand",
        }
    ]


def test_util_water_rows_use_cubic_metres() -> None:
    assert contract_rows(
        "util_water",
        [
            {"year": "2025", "zone_number": "7", "value": 15},
            {"year": "2026", "zone_number": "69", "value": 16},
        ],
    ) == [
        {
            "zone_code": "7",
            "period": "2025",
            "utility": "water",
            "value": 15,
            "unit": "m3",
            "partial_year": False,
            "caveat_keys": [],
        },
        {
            "zone_code": "69",
            "period": "2026",
            "utility": "water",
            "value": 16,
            "unit": "m3",
            "partial_year": True,
            "caveat_keys": ["partial_year_january_august"],
        },
    ]


def test_hotel_segment_copies_five_indicators() -> None:
    row = {
        "segment": "1 & 2 Star Hotels+",
        "date": "2014-01",
        "supply": 100,
        "demand": 40,
        "occupancy_rate": Decimal("64.5"),
        "average_daily_rate": Decimal("501.25"),
        "revenue_per_available_room": Decimal("320.1"),
        "sample_properties": 3,
        "sample_rooms": 30,
        "census_properties": 4,
        "census_rooms": 40,
    }
    assert contract_rows("hotel_segment", [row]) == [
        {
            "period": "2014-01",
            "star_class": "1 & 2 Star Hotels+",
            "indicator": "occupancy",
            "value": Decimal("64.5"),
            "unit": "percent",
        },
        {
            "period": "2014-01",
            "star_class": "1 & 2 Star Hotels+",
            "indicator": "adr",
            "value": Decimal("501.25"),
            "unit": "QAR",
        },
        {
            "period": "2014-01",
            "star_class": "1 & 2 Star Hotels+",
            "indicator": "revpar",
            "value": Decimal("320.1"),
            "unit": "QAR",
        },
        {
            "period": "2014-01",
            "star_class": "1 & 2 Star Hotels+",
            "indicator": "supply",
            "value": 100,
            "unit": "room_nights",
        },
        {
            "period": "2014-01",
            "star_class": "1 & 2 Star Hotels+",
            "indicator": "demand",
            "value": 40,
            "unit": "room_nights",
        },
    ]


def test_cpi_group_copies_index_and_bounds_the_base() -> None:
    early = {
        "year": "2020",
        "month": "Jan",
        "lshhr": "يناير",
        "group_code": "7",
        "group": "Tobacco",
        "lmjmw": "التبغ",
        "cpi_index": Decimal("101.25"),
    }
    wide = {
        **early,
        "month": "Sep",
        "lshhr": "سبتمبر",
        "group_code": "012",
        "group": "CPI- General Index",
        "lmjmw": "الرقم القياسي العام",
        "cpi_index": Decimal("99.1"),
    }
    assert contract_rows("cpi_group", [early, wide]) == [
        {
            "period": "2020-01",
            "group_code": "7",
            "index_value": Decimal("101.25"),
            "base_period": "2018",
        },
        {
            "period": "2020-09",
            "group_code": "012",
            "index_value": Decimal("99.1"),
            "base_period": "2018",
        },
    ]
    last = {**early, "year": "2026", "month": "Jun", "lshhr": "يونيو"}
    assert contract_rows("cpi_group", [last]) == [
        {
            "period": "2026-06",
            "group_code": "7",
            "index_value": Decimal("101.25"),
            "base_period": "2018",
        }
    ]
    refused = {**early, "year": "2026", "month": "Jul", "lshhr": "يوليو"}
    with pytest.raises(ValueError, match=r"^price_index_base_unconfirmed$"):
        contract_rows("cpi_group", [refused])


def test_sec_hr_size_establishment_rows_copy_both_counts() -> None:
    source = {
        "year": "2022",
        "activity_code": 561,
        "main_economic_activity": "invented-activity",
        "lnsht_lqtsdy_lry_ysy": "نشاط تجريبي",
        "size_of_establishment": LESS_THAN_10,
        "hjm_lmnsh": "المنشآت التي يعمل بها أقل من 10 المشتغلين",
        "number_of_employees": 11,
        "number_of_establishments": 12,
    }
    larger = {
        **source,
        "size_of_establishment": TEN_OR_MORE,
        "hjm_lmnsh": "المنشآت التي يعمل بها 10 المشتغلين فأكثر",
        "number_of_employees": 21,
        "number_of_establishments": 2,
        "activity_code": 551,
    }
    assert _establishment([source, larger]) == [
        {
            "table_code": "sec_hr_size",
            "activity_key": "561",
            "size_class": "under_10",
            "period": "2022",
            "indicator": "employees",
            "value": 11,
            "unit": "count",
        },
        {
            "table_code": "sec_hr_size",
            "activity_key": "561",
            "size_class": "under_10",
            "period": "2022",
            "indicator": "establishments",
            "value": 12,
            "unit": "count",
        },
        {
            "table_code": "sec_hr_size",
            "activity_key": "551",
            "size_class": "10_or_more",
            "period": "2022",
            "indicator": "employees",
            "value": 21,
            "unit": "count",
        },
        {
            "table_code": "sec_hr_size",
            "activity_key": "551",
            "size_class": "10_or_more",
            "period": "2022",
            "indicator": "establishments",
            "value": 2,
            "unit": "count",
        },
    ]


def test_hotel_date_refuses_a_month_outside_01_to_12() -> None:
    row = {
        "segment": "Qatar+",
        "date": "2014-13",
        "supply": 1,
        "demand": 1,
        "occupancy_rate": Decimal("1.0"),
        "average_daily_rate": Decimal("1.0"),
        "revenue_per_available_room": Decimal("1.0"),
        "sample_properties": 1,
        "sample_rooms": 1,
        "census_properties": 1,
        "census_rooms": 1,
    }
    with pytest.raises(
        ValueError,
        match=(
            r"^hotel_segment date: four digits, a hyphen and a month "
            r"from 01 to 12 required$"
        ),
    ):
        contract_rows("hotel_segment", [row])


def test_cpi_month_refuses_a_label_that_contains_a_closed_token() -> None:
    row = {
        "year": "2020",
        "month": "Jane",
        "lshhr": "يناير",
        "group_code": "7",
        "group": "Tobacco",
        "lmjmw": "التبغ",
        "cpi_index": Decimal("1.0"),
    }
    with pytest.raises(
        ValueError, match=r"^cpi_group month: English month label required$"
    ):
        contract_rows("cpi_group", [row])


def test_cpi_year_refuses_a_short_year() -> None:
    row = {
        "year": "20",
        "month": "Jan",
        "lshhr": "يناير",
        "group_code": "7",
        "group": "Tobacco",
        "lmjmw": "التبغ",
        "cpi_index": Decimal("1.0"),
    }
    with pytest.raises(ValueError, match=r"^cpi_group year: four digits required$"):
        contract_rows("cpi_group", [row])


def test_sec_hr_size_refuses_a_size_label_that_only_contains_the_bound() -> None:
    row = {
        "year": "2022",
        "activity_code": 561,
        "main_economic_activity": "invented-activity",
        "lnsht_lqtsdy_lry_ysy": "نشاط تجريبي",
        "size_of_establishment": LESS_THAN_10 + " extra",
        "hjm_lmnsh": "حجم تجريبي",
        "number_of_employees": 11,
        "number_of_establishments": 12,
    }
    with pytest.raises(ValueError, match=r"^size_class_unmapped$"):
        _establishment([row])
