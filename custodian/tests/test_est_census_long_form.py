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
from custodian.tests.test_census_long_form import (
    ApprovedRowChange,
    restore_dated_event_declaration,
    restore_grid_cell_declaration,
    restore_weekly_property_counts_2026_12_18,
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
LANDMARK = "landmark_nabk_mast_climber_rental_qatar/page-bbecec4d5c89a45c793952b5e91ca157ef12245aba1548dd0e7a4abe04cb782c"
LANDMARK_CITATION_UNAVAILABLE = "landmark_wikiarquitectura/page-67f4180d60901c86184deefc7fd019ceae2f3cc04e38d6cba6af8e2431462e4a"
LANDMARK_CITATION_UNAVAILABLE_NMOQ = "landmark_wikiarquitectura/page-d58c524f37b99a713c1becfa9c6fb1c60621a264d48082a7b0b14934b562efe4"
EVENT_CALENDAR = "events_visit_qatar"
APPROVED_ROW_CHANGES = (
    ApprovedRowChange(
        LANDMARK_CITATION_UNAVAILABLE,
        "c84c3e38b9d2cdb9308cc4b2c4c5c47a5b8197dd4aa4e853b0ca30cf0327a9d1",
        "2231b6ba53f3a94ebd89ae743f9376e82818f27d8330c2ff1123e5492caca46b",
        "11c70dc73981c8b03f75e1b351eb2abc72f5d12975aa02f866915020ced2fef8",
        "ACQ39 Museum of Islamic Art citation recorded as page_not_served",
        "landmark_wikiarquitectura_museum_row_before_unavailable.yaml",
    ),
    ApprovedRowChange(
        LANDMARK_CITATION_UNAVAILABLE_NMOQ,
        "3ef31129b305b6cce6dc4122ca30ec187fef61ecf1e59687ea58bc53cdfcf608",
        "4e9f3af5e260476461c9b715092256bb34e80b0835fe278796d7074eb55523d4",
        "d81315026a57a8568815f5711a95a9d0dd32a3eb88b3288ff3d749cfa3ef2d21",
        "ACQ40 National Museum of Qatar citation recorded as page_not_served",
        "landmark_wikiarquitectura_national_museum_row_before_unavailable.yaml",
    ),
    ApprovedRowChange(
        LANDMARK,
        "b1e64f7d5fff91be829309249669d68149fbaf51fcabbbb4ac90b3e2809fb32b",
        "703b715f068d8a3cf65c695f9c9019818e0d5a7b19726f23d63e2ec755f46c9e",
        "d21370397c59e70245acc57eab921e8d3b246274ca5df229e976b5b1da23adf3",
        "Landmark citation page served as NO_DATA after go-live: caveat key citation_page_not_served",
        "landmark_nabk_row_before_caveat_key.yaml",
    ),
    ApprovedRowChange(
        "prop_resi_units/weekly-residential-units-sales-bulletin",
        "f2101008b5ff9efbf6bbdf7b2ace2d842fe511b4f65734a2df654e8f696d42e0",
        "8af699c5b8c71993695c5a6cf1556ae5c6885807e3b5e14909f1055ea1e90426",
        "52dc3d5a68db216d6220f1515e2f435b50d9e7e550472d14d6b5a3c1d7e3ccaf",
        "Weekly residential units bulletin period_last re-pinned to its selected receipt",
        "prop_resi_units_row_before_period_repin.yaml",
    ),
    ApprovedRowChange(
        "talent_ext/education-statistics-number-of-graduates-of-public-colleges-and-universities-by-academic-degree",
        "855aeefc69c0b0d245db9e68491b0d9eca4d20672631136881b330e3ec64e78b",
        "84d7e20db966612ebd3852e258bdf4cce289bc1952ae469a9b0e245d1e3bebcc",
        "fdbf022d587660cac2605730f3995ac16463f47cf7a451a8dacdaf3ad70d7056",
        "Reviewed graduates by academic degree read in the publisher's long form",
        "talent_ext_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        "mfg_industry/manufacture-of-chemicals-and-chemical-products",
        "59d95993eba917f8377fd96fbba19141c26276366e3f9ef8ef9ec06dee2f02c0",
        "1a66090d3c4bfd87f1f3e34f989b294c09a698031f0f0dea102436a8a1a8fe68",
        "294498ada464549254b8d4467ae29b668ea236b3482d0db6ee8abe549c8e010c",
        "Reviewed chemicals indicators in the publisher's long form",
        "mfg_chemicals_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        "mfg_industry/manufacture-of-electrical-equipment",
        "56cb0986dd3cbedae5077dabe5f563a1684e861df382457963821cc907ca3671",
        "e2b453c14305c5ee0a8c7ff6cb01f032756a5fdcac18b7b3163ac5b34131815c",
        "f3a3cc59dd41ca0f095e8101531f2b1fc2d888fdfbb5b4ba254bc055245f2bba",
        "Reviewed electrical equipment indicators in the publisher's long form",
        "mfg_electrical_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        "utilities_ext/sectoral-electricity-consumption-mwh",
        "fe30cf255765696a5f426ee1e39a3591509317fe03b2724232dac0231f2c4287",
        "f0b25a108e0c1d3f1d47bb317acc8dea525e44342b06bfa0febb9182afcee82b",
        "eedf8cf4e339ed2e5ae5bdf2206e1e734b309e32f5e9fc704c3188237af8743c",
        "Reviewed sectoral electricity consumption in the publisher's long form",
        "utilities_ext_sectoral_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        "mfg_industry/manufacture-of-basic-pharmaceutical-products-and-pharmaceutical-preparations",
        "9acef826320909bd59a6b9499322c5649d78fb505efc44c4c88cefe3eb50a3df",
        "5ac5b6fd31f9c7a4af2fb8bfb68c7ac05ebbbfe4ee77ff5fb94c046907e69799",
        "1ecab649dd2a7d05fbc09a5369384c8347b6749bf8624dc3b1f9d3cb04c8d849",
        "Reviewed basic pharmaceutical indicators in the publisher's long form",
        "mfg_pharma_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        "mfg_industry/manufacture-of-fabricated-metal-products-except-machinery-and-equipment",
        "7476bf27288a0602884301ecfad106ecbaaac109cff2123a8d20a52d78dc0126",
        "ebb99b12835806dbdb4e06b2b5342eda4c1183522276150e9c5c67e2853cf614",
        "063bc141c826ed60cdc3406da5d5531aec964f5a544fc0608c07818cf5a2de33",
        "Reviewed fabricated metal indicators in the publisher's long form",
        "mfg_fabricated_metal_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        "mfg_industry/manufacture-of-other-non-metallic-mineral-products",
        "6976e80200897774ea78abc2274fb9a4f74d770d4e53e553bdceb1275df13d1f",
        "5f38d8f185e26384b209362a42a7dc427df0f9abfa9de86a55f71141359077fb",
        "81d8cd6ab392afb2a639558c852ae4fe45d96fe3d819be85d2fd7a54bbbe7cb9",
        "Reviewed other non-metallic mineral indicators in the publisher's long form",
        "mfg_non_metallic_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        EVENT_CALENDAR,
        "5d8eb4cd89730f64d4f89c43c26940cb0b41cffdee303934b98ae96440cb3b05",
        "0945a7ab7cdf8f9128cc0e8337b89bafb8e895d3c0bfcfaca7d5e0cfc1341ff9",
        "7f30dc17f43bdebf3127aeb38cc5c2ffd4abecbbd822e7ee1212a96f10b53003",
        "Decision 0255 event calendar absence reason and caveat, one row only",
        "events_visit_qatar_row_before_copy_reason.yaml",
    ),
)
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
# S2-T29 box 11: assert the reviewed accident activation, then restore its base row.
ACCIDENT_ROW = "accident"
ACCIDENT_REVIEWED = {"skip_reason": "", "caveat_keys": []}
ACCIDENT_BASE = {
    "skip_reason": "partition_byte_bound_unconfirmed",
    "caveat_keys": ["accident_partition_bound_unconfirmed"],
}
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
    from custodian.tests.test_household_spending_sources import (
        remove_household_additions,
    )

    rows = remove_household_additions(rows)
    restore_weekly_property_counts_2026_12_18(rows)
    restore_grid_cell_declaration(rows)
    restore_dated_event_declaration(rows)
    own = next(row for row in rows if row["key"] == KEY)
    assert own["columns"] == [{"name": name, "type": kind} for name, kind in COLUMNS]
    assert (own["row_count_min"], own["row_count_max"]) == (None, None)
    assert own["basis_note"] == BASIS_NOTE
    rest = {
        key: value for key, value in own.items() if key not in {"columns", "basis_note"}
    }
    assert digest(rest) == ROW_REST_SHA256
    for change in APPROVED_ROW_CHANGES:
        indexes = [i for i, row in enumerate(rows) if row["key"] == change.row_key]
        assert len(indexes) == 1, f"{change.row_key}: row must exist exactly once"
        index = indexes[0]
        assert digest(rows[index]) == change.approved_row_sha256, (
            f"{change.row_key}: approved row sha256 differs"
        )
        base_bytes = (
            Path(__file__).parent / "fixtures" / change.base_fixture
        ).read_bytes()
        assert hashlib.sha256(base_bytes).hexdigest() == change.base_fixture_sha256, (
            f"{change.row_key}: base fixture sha256 differs"
        )
        base_rows = yaml.safe_load(base_bytes)
        assert isinstance(base_rows, list) and len(base_rows) == 1, (
            f"{change.row_key}: base fixture must contain exactly one row"
        )
        base_row = base_rows[0]
        assert isinstance(base_row, dict) and base_row["key"] == change.row_key, (
            f"{change.row_key}: base fixture row key differs"
        )
        assert digest(base_row) == change.base_row_sha256, (
            f"{change.row_key}: base row sha256 differs"
        )
        rows[index] = base_row
    accident = [row for row in rows if row["key"] == ACCIDENT_ROW]
    assert len(accident) == 1
    for field, value in ACCIDENT_REVIEWED.items():
        assert accident[0][field] == value
    accident[0]["skip_reason"] = ACCIDENT_BASE["skip_reason"]
    accident[0]["caveat_keys"] = list(ACCIDENT_BASE["caveat_keys"])
    assert digest([row for row in rows if row["key"] != KEY]) == OTHER_ROWS_SHA256, (
        "other registry rows differ after restoring approved rows to their base value"
    )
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


@pytest.mark.parametrize("plant", ["removed", "wrong_fixture"])
def test_n5_landmark_approved_row_record_is_required(monkeypatch, plant):
    changes = APPROVED_ROW_CHANGES
    matches = [change for change in changes if change.row_key == LANDMARK]
    assert len(matches) == 1
    target = matches[0]
    if plant == "removed":
        changed = tuple(change for change in changes if change != target)
        reason = "other registry rows differ after restoring approved rows to their base value"
    else:
        changed = tuple(
            change._replace(base_fixture="est_census_row_before_long_form.yaml")
            if change == target
            else change
            for change in changes
        )
        reason = rf"{LANDMARK}: base fixture sha256 differs"
    monkeypatch.setattr(__name__ + ".APPROVED_ROW_CHANGES", changed)
    with pytest.raises(AssertionError, match=reason):
        test_n1_registry_long_form_and_other_rows_unchanged()


def test_n5_unapproved_registry_row_still_fails(tmp_path, monkeypatch):
    raw = registry_path().read_text()
    head, marker, tail = raw.partition("  - key: landmark_business_destinations/")
    row, boundary, rest = tail.partition("\n  - key:")
    assert marker and boundary
    assert row.count("    caveat_keys: []\n") == 1
    changed = row.replace(
        "    caveat_keys: []\n", "    caveat_keys: [citation_page_not_served]\n"
    )
    scratch_text = head + marker + changed + boundary + rest
    scratch = tmp_path / "sources.yaml"
    scratch.write_text(scratch_text)
    monkeypatch.setattr(__name__ + ".registry_path", lambda: scratch)
    with pytest.raises(
        AssertionError,
        match="other registry rows differ after restoring approved rows to their base value",
    ):
        test_n1_registry_long_form_and_other_rows_unchanged()
    assert (
        sum(
            a != b
            for a, b in zip(raw.splitlines(), scratch_text.splitlines(), strict=True)
        )
        == 1
    )
