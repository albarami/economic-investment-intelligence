"""National establishment census long form. Activity names and measures are invented."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from custodian.tests.test_assembly_section10_producers import (
    ENTRIES,
    INSIDE,
    PLACES_KEY,
    _write_cached_source,
    address,
    places_file,
    production,
    regression,
    write_places,
)
from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.checks import schema_failure
from eii_custodian.publicdata.fetch.registry import load_registry, registry_path
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.frame.mapping import inspect_source
from eii_custodian.publicdata.series.section10 import pub73

KEY = "est_census"
COLUMNS = (
    ("year", "string"),
    ("economic_activity", "string"),
    ("economic_activity_ar", "string"),
    ("indicator", "string"),
    ("lmw_shr", "string"),
    ("value", "number"),
)
BASIS_NOTE = (
    "Publisher long-form reading: data_processed 2026-12-07T17:11:55.736Z; "
    "catalogue retrieved 2026-12-08T05:13:23Z, response SHA-256 "
    "cc837707cc5e5324840a5d5235ca6a40e2aaa23e505f0e209b19315627866721; "
    "export retrieved 2026-12-08T05:13:23Z, response SHA-256 "
    "d7e01de47d1d334c9031b0eabc1466e174f0f7fff4f4d9bf84513fd0288bea55; "
    "85 rows, one per activity and bilingual indicator pair and year "
    "(review/s2_t08_source_review.yaml, est_census_long_form_review)."
)
# Digests of the base registry with this row's columns and basis_note left out.
OTHER_ROWS_SHA256 = "231b6e86a0aeadf5405d9b10ce8a33f33f753b28d70b5f21de990de1994ca7aa"
ROW_REST_SHA256 = "485a3a0c82f097bbed3aa00cfad628e3500d38ee9d702d868af17a8b6ae116be"
COUNT = "Number of Establishments"
COUNT_AR = "عدد المنشآت"
SHARE = "Percentage of Establishments"
SHARE_AR = "نسبة المنشآت"
CHANGE = "Percentage Change from 2010 to 2020"
CHANGE_AR = "نسبة التغير من 2010 إلى 2020"
CELLS = (
    ("2010", COUNT, COUNT_AR),
    ("2020", COUNT, COUNT_AR),
    ("2010", SHARE, SHARE_AR),
    ("2020", SHARE, SHARE_AR),
    ("2020", CHANGE, CHANGE_AR),
)
ACTIVITIES = (("Invented kiln", 11, 4), ("Invented loom", 6, 9))
# Base wide reader on the same counts, captured before this change.
BASE_ROWS = [
    {
        "period": "2020",
        "indicator": "establishments",
        "unit": "establishments",
        "value": 17,
    },
    {
        "period": "2010",
        "indicator": "establishments",
        "unit": "establishments",
        "value": 13,
    },
]
SECTION_ACTIVITIES = (("invented activity 0", 40, 3), ("invented activity 1", 2, 3))
SECTION_VALUES = {"places_qa": "1", "establishments_2020": "42"}
WIDE_MESSAGE = (
    "est_census: missing fields ['indicator', 'lmw_shr', 'value', 'year']; "
    "unknown fields ['census_2010_2010', 'census_2020', 'percent_census_2010', "
    "'percent_census_2020', 'percent_change']"
)


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def long_rows(
    activities: tuple[tuple[str, int, int], ...] = ACTIVITIES,
    *,
    share_2010: object = 2.5,
    share_2020: object = 1.5,
    change: object = -1.5,
    counts: str = "int",
) -> list[dict[str, object]]:
    """Five long rows per invented activity, in the export's cell order."""
    rows: list[dict[str, object]] = []
    for name, now, old in activities:
        counted = {
            "int": (old, now),
            "float": (float(old), float(now)),
            "decimal": (Decimal(old), Decimal(now)),
        }[counts]
        values = {
            (COUNT, "2010"): counted[0],
            (COUNT, "2020"): counted[1],
            (SHARE, "2010"): share_2010,
            (SHARE, "2020"): share_2020,
            (CHANGE, "2020"): change,
        }
        for year, indicator, arabic in CELLS:
            rows.append(
                {
                    "year": year,
                    "economic_activity": name,
                    "economic_activity_ar": "تجريبي",
                    "indicator": indicator,
                    "lmw_shr": arabic,
                    "value": values[(indicator, year)],
                }
            )
    return rows


def schema_export() -> list[dict[str, object]]:
    """Seventeen invented activities, eighty-five float rows, export key order."""
    rows: list[dict[str, object]] = []
    for index in range(17):
        for year, indicator, arabic in CELLS:
            if indicator == COUNT:
                value = float(10 + index)
            elif indicator == SHARE:
                value = 1.25 + index / 100
            else:
                value = 0.0 if index == 0 else 0.5 + index / 100
            rows.append(
                {
                    "year": year,
                    "economic_activity": f"Invented activity {index:02d}",
                    "economic_activity_ar": "تجريبي",
                    "indicator": indicator,
                    "lmw_shr": arabic,
                    "value": value,
                }
            )
    return rows


def _entry():
    return next(item for item in load_registry() if item.source_id == KEY)


def _refuse(payload: object, reason: str) -> None:
    with pytest.raises(FrameError) as caught:
        inspect_source(KEY, payload)
    assert str(caught.value) == reason


def _sixth(rows: list[dict[str, object]]) -> object:
    rows.append({**rows[0], "indicator": "Invented headcount", "lmw_shr": "عدد تجريبي"})
    return rows


def _mismatched(rows: list[dict[str, object]]) -> object:
    rows[0]["lmw_shr"] = SHARE_AR
    return rows


def _bad_year(rows: list[dict[str, object]]) -> object:
    rows.append({**rows[0], "indicator": CHANGE, "lmw_shr": CHANGE_AR, "year": "2010"})
    return rows


def _duplicate(rows: list[dict[str, object]]) -> object:
    rows.append(dict(rows[0]))
    return rows


def _drop(
    rows: list[dict[str, object]], name: str, indicator: str, year: str
) -> object:
    index = next(
        i
        for i, row in enumerate(rows)
        if row["economic_activity"] == name
        and row["indicator"] == indicator
        and row["year"] == year
    )
    del rows[index]
    return rows


def _missing(rows: list[dict[str, object]]) -> object:
    return _drop(rows, "Invented kiln", CHANGE, "2020")


def _four(rows: list[dict[str, object]]) -> object:
    return _drop(rows, "Invented loom", COUNT, "2010")


def _six(rows: list[dict[str, object]]) -> object:
    match = next(
        row
        for row in rows
        if row["economic_activity"] == "Invented loom"
        and row["indicator"] == COUNT
        and row["year"] == "2020"
    )
    rows.append(dict(match))
    return rows


def _label(rows: list[dict[str, object]]) -> object:
    rows[1]["economic_activity_ar"] = "اسم آخر"
    return rows


def _fraction(rows: list[dict[str, object]]) -> object:
    rows[0]["value"] = 1.5
    return rows


def _decimal_fraction(rows: list[dict[str, object]]) -> object:
    rows[0]["value"] = Decimal("1.5")
    return rows


def _decimal_infinity(rows: list[dict[str, object]]) -> object:
    rows[0]["value"] = Decimal("Infinity")
    return rows


def _decimal_snan(rows: list[dict[str, object]]) -> object:
    rows[0]["value"] = Decimal("sNaN")
    return rows


def _negative(rows: list[dict[str, object]]) -> object:
    rows[0]["value"] = -1
    return rows


def _boolean(rows: list[dict[str, object]]) -> object:
    rows[0]["value"] = True
    return rows


def _english_near(rows: list[dict[str, object]]) -> object:
    rows[0]["indicator"] = "Number of Establishments extra"
    return rows


def _arabic_near(rows: list[dict[str, object]]) -> object:
    rows[0]["lmw_shr"] = "بعدد المنشآت"
    return rows


def _year_near(rows: list[dict[str, object]]) -> object:
    rows.append({**rows[0], "year": "20200"})
    return rows


def _wide(rows: list[dict[str, object]]) -> object:
    del rows
    return [
        {
            "economic_activity": "Invented kiln",
            "economic_activity_ar": "تجريبي",
            "census_2020": 11,
            "percent_census_2020": 1.5,
            "census_2010_2010": 4,
            "percent_census_2010": 2.5,
            "percent_change": -1.5,
        }
    ]


REFUSALS = (
    ("sixth_indicator", _sixth, "est_census: indicator_unknown"),
    ("mismatched_pair", _mismatched, "est_census: indicator_unknown"),
    ("english_near_miss", _english_near, "est_census: indicator_unknown"),
    ("arabic_prefix_near_miss", _arabic_near, "est_census: indicator_unknown"),
    ("cell_unknown", _bad_year, "est_census: cell_unknown"),
    ("year_near_miss", _year_near, "est_census: cell_unknown"),
    ("duplicate_activity", _duplicate, "est_census: duplicate_activity"),
    ("six_rows", _six, "est_census: duplicate_activity"),
    ("missing_indicator", _missing, "est_census: incomplete_activity"),
    ("four_rows", _four, "est_census: incomplete_activity"),
    ("activity_label_mismatch", _label, "est_census: activity_label_mismatch"),
    ("count_not_integral", _fraction, "est_census: count_not_integral"),
    ("decimal_fraction", _decimal_fraction, "est_census: count_not_integral"),
    ("decimal_infinity", _decimal_infinity, "est_census: count_not_integral"),
    ("decimal_snan", _decimal_snan, "est_census: count_not_integral"),
    ("negative_count", _negative, "est_census: negative_count"),
    ("bool_value", _boolean, "est_census: field value must be Decimal"),
    ("wide_row", _wide, WIDE_MESSAGE),
)


def test_n1_registry_long_form_and_other_rows_unchanged() -> None:
    rows = yaml.safe_load(registry_path().read_text())["sources"]
    own = next(row for row in rows if row["key"] == KEY)
    assert own["columns"] == [{"name": name, "type": kind} for name, kind in COLUMNS]
    assert (own["row_count_min"], own["row_count_max"]) == (None, None)
    assert own["basis_note"] == BASIS_NOTE
    rest = {
        key: value for key, value in own.items() if key not in {"columns", "basis_note"}
    }
    assert digest(rest) == ROW_REST_SHA256
    assert digest([row for row in rows if row["key"] != KEY]) == OTHER_ROWS_SHA256
    entry = _entry()
    assert entry.columns == COLUMNS
    assert (entry.row_count_min, entry.row_count_max) == (None, None)


def test_n2_schema_accepts_long_floats_and_refuses_text_and_wide() -> None:
    rows = schema_export()
    assert len(rows) == 85
    assert all(tuple(row) == tuple(name for name, _kind in COLUMNS) for row in rows)
    assert all(type(row["value"]) is float for row in rows)
    assert all(type(row["year"]) is str for row in rows)
    entry = _entry()
    assert schema_failure(entry, rows, entry.url) is None
    rows[0]["value"] = "1.0"
    failure = schema_failure(entry, rows, entry.url)
    assert failure is not None
    assert (failure.check, failure.expected, failure.observed) == (
        "schema_retyped",
        "value:number",
        "string",
    )
    wide = [
        {
            "economic_activity": f"Invented activity {index:02d}",
            "economic_activity_ar": "تجريبي",
            "census_2020": index + 1,
            "percent_census_2020": 1.5,
            "census_2010_2010": index,
            "percent_census_2010": 2.5,
            "percent_change": -1.5,
        }
        for index in range(17)
    ]
    failure = schema_failure(entry, wide, entry.url)
    assert failure is not None
    assert (failure.check, failure.expected, failure.observed) == (
        "schema_missing",
        "year",
        "missing",
    )


def test_n3_output_matches_base_wide_reader(tmp_path: Path) -> None:
    assert inspect_source(KEY, long_rows()).rows == BASE_ROWS
    assert inspect_source(KEY, long_rows(counts="float")).rows == BASE_ROWS
    assert inspect_source(KEY, long_rows(counts="decimal")).rows == BASE_ROWS
    assert all(type(row["value"]) is int for row in BASE_ROWS)
    path = places_file(tmp_path / "places.parquet", [(INSIDE, [address("QA")])])
    values = pub73(
        (ENTRIES[PLACES_KEY], path, {}),
        (ENTRIES[KEY], long_rows(), {}),
    )
    assert values["establishments_2020"] == "17"
    assert values == {"places_qa": "1", "establishments_2020": "17"}


@pytest.mark.parametrize(
    ("name", "mutate", "reason"), REFUSALS, ids=[row[0] for row in REFUSALS]
)
def test_n4_one_input_refuses_by_name(name: str, mutate, reason: str) -> None:
    del name
    _refuse(mutate(long_rows()), reason)


def test_n5_share_cells_are_not_summed() -> None:
    changed = long_rows(share_2010=9.0, share_2020=8.0, change=4.0)
    assert inspect_source(KEY, changed).rows == BASE_ROWS
    decimal_shares = long_rows(
        share_2010=Decimal("9"),
        share_2020=Decimal("8.5"),
        change=Decimal("-3"),
    )
    assert inspect_source(KEY, decimal_shares).rows == BASE_ROWS


def test_n6_section10_matches_base_and_uses_only_2020_counts(tmp_path: Path) -> None:
    payload = long_rows(SECTION_ACTIVITIES, share_2010=1, share_2020=1, change=0)
    path = places_file(tmp_path / "places.parquet", [(INSIDE, [address("QA")])])
    places = (ENTRIES[PLACES_KEY], path, {})
    assert pub73(places, (ENTRIES[KEY], payload, {})) == SECTION_VALUES
    later = long_rows(SECTION_ACTIVITIES, share_2010=1, share_2020=1, change=0)
    later[0]["value"] = 9
    assert pub73(places, (ENTRIES[KEY], later, {})) == SECTION_VALUES
    shared = long_rows(SECTION_ACTIVITIES, share_2010=80.0, share_2020=3.0, change=7)
    assert pub73(places, (ENTRIES[KEY], shared, {})) == SECTION_VALUES
    bumped = long_rows(SECTION_ACTIVITIES, share_2010=1, share_2020=1, change=0)
    count = next(
        row
        for row in bumped
        if row["economic_activity"] == "invented activity 0"
        and row["indicator"] == COUNT
        and row["year"] == "2020"
    )
    count["value"] = 45
    assert pub73(places, (ENTRIES[KEY], bumped, {})) == {
        "places_qa": "1",
        "establishments_2020": "47",
    }
    cache = tmp_path / "cache"
    build = production(cache)
    build.selected.update(
        {
            PLACES_KEY: write_places(cache, path),
            KEY: _write_cached_source(cache, KEY, payload),
        }
    )
    assert "PUB-73" in build.section10()
    record = regression(cache, "PUB-73")
    assert record["values"] == SECTION_VALUES
    assert json.dumps(record["values"], sort_keys=True) == json.dumps(
        SECTION_VALUES, sort_keys=True
    )


@hypothesis_settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=30),
            st.integers(min_value=0, max_value=30),
            st.floats(
                min_value=-5,
                max_value=5,
                allow_nan=False,
                allow_infinity=False,
            ),
        ),
        min_size=1,
        max_size=3,
    )
)
def test_generated_counts_ignore_shares(
    draws: list[tuple[int, int, float]],
) -> None:
    activities = tuple(
        (f"Invented {index}", now, old)
        for index, (now, old, _share) in enumerate(draws)
    )
    share = draws[0][2]
    rows = long_rows(activities, share_2010=share, share_2020=share, change=share)
    result = inspect_source(KEY, rows).rows
    assert [row["value"] for row in result] == [
        sum(now for _name, now, _old in activities),
        sum(old for _name, _now, old in activities),
    ]
    assert [type(row["value"]) for row in result] == [int, int]
