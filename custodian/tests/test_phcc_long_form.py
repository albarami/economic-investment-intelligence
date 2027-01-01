"""Publisher shapes from PORTAL-E1/E3; every measure and fixture centre is invented."""

from __future__ import annotations

import csv
import hashlib
import io
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from custodian.tests.test_additions_property_venues import (
    RECEIPT,
    REVIEW,
    _entry,
    _field_map,
    _venues,
)
from custodian.tests.test_additions_splits import _comp_row
from custodian.tests.test_census_long_form import (
    digest,
    restore_census_people_declaration,
    restore_dated_event_declaration,
    restore_grid_cell_declaration,
    restore_health_areas_row,
    restore_weekly_property_count_2026_12_18,
    restore_weekly_property_counts_2026_12_18,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.additions import property_venues
from eii_custodian.publicdata.additions.common import (
    AdditionError,
    Coverage,
    MeasureKind,
    MeasureRead,
)
from eii_custodian.publicdata.additions.property_venues import (
    _bounds,
    load_venue_crosswalk,
    parse_health_centres,
)
from eii_custodian.publicdata.additions.splits import parse_splits
from eii_custodian.publicdata.fetch.checks import count_failure, schema_failure
from eii_custodian.publicdata.fetch.registry import load_registry

ROOT = Path(__file__).resolve().parents[2]
PHCC_BASE_FIXTURE_SHA256 = (
    "c1d5d08ec1740ef39686dba1e331017206b0479cb5d5a7321050f2b544cb6a46"
)
COMP_BASE_FIXTURE_SHA256 = (
    "4aaf7cad05987ea6c33575e85a324ea86c32d868c25c291b76319a4b6586d1e8"
)
EST_CENSUS_BASE_FIXTURE_SHA256 = (
    "308e3a7e53ee88ce1260c378421d574ed27914e5ae7fff5e3f9e0cb194019b0f"
)
LANDMARK_BASE_FIXTURE_SHA256 = (
    "d21370397c59e70245acc57eab921e8d3b246274ca5df229e976b5b1da23adf3"
)
PROP_RESI = "prop_resi_units/weekly-residential-units-sales-bulletin"
PROP_RESI_BASE_FIXTURE_SHA256 = (
    "52dc3d5a68db216d6220f1515e2f435b50d9e7e550472d14d6b5a3c1d7e3ccaf"
)
PROP_RESI_BASE_FIXTURE = "prop_resi_units_row_before_period_repin.yaml"
PROP_RESI_PERIOD_LAST = "2026-11-26"
PROP_RESI_APPROVED_ROW_SHA256 = (
    "8af699c5b8c71993695c5a6cf1556ae5c6885807e3b5e14909f1055ea1e90426"
)
GRADUATES = "talent_ext/education-statistics-number-of-graduates-of-public-colleges-and-universities-by-academic-degree"
GRADUATES_BASE_FIXTURE_SHA256 = (
    "fdbf022d587660cac2605730f3995ac16463f47cf7a451a8dacdaf3ad70d7056"
)
GRADUATES_APPROVED_ROW_SHA256 = (
    "84d7e20db966612ebd3852e258bdf4cce289bc1952ae469a9b0e245d1e3bebcc"
)
MFG_CHEMICALS = "mfg_industry/manufacture-of-chemicals-and-chemical-products"
MFG_CHEMICALS_BASE_FIXTURE_SHA256 = (
    "294498ada464549254b8d4467ae29b668ea236b3482d0db6ee8abe549c8e010c"
)
MFG_ELECTRICAL = "mfg_industry/manufacture-of-electrical-equipment"
MFG_ELECTRICAL_BASE_FIXTURE_SHA256 = (
    "f3a3cc59dd41ca0f095e8101531f2b1fc2d888fdfbb5b4ba254bc055245f2bba"
)
MFG_PHARMA = "mfg_industry/manufacture-of-basic-pharmaceutical-products-and-pharmaceutical-preparations"
MFG_PHARMA_BASE_FIXTURE_SHA256 = (
    "1ecab649dd2a7d05fbc09a5369384c8347b6749bf8624dc3b1f9d3cb04c8d849"
)
MFG_FABRICATED_METAL = "mfg_industry/manufacture-of-fabricated-metal-products-except-machinery-and-equipment"
MFG_FABRICATED_METAL_BASE_FIXTURE_SHA256 = (
    "063bc141c826ed60cdc3406da5d5531aec964f5a544fc0608c07818cf5a2de33"
)
MFG_NON_METALLIC = "mfg_industry/manufacture-of-other-non-metallic-mineral-products"
MFG_NON_METALLIC_BASE_FIXTURE_SHA256 = (
    "81d8cd6ab392afb2a639558c852ae4fe45d96fe3d819be85d2fd7a54bbbe7cb9"
)
MFG_APPROVED_ROW_SHA256 = {
    MFG_CHEMICALS: "1a66090d3c4bfd87f1f3e34f989b294c09a698031f0f0dea102436a8a1a8fe68",
    MFG_ELECTRICAL: "e2b453c14305c5ee0a8c7ff6cb01f032756a5fdcac18b7b3163ac5b34131815c",
    MFG_PHARMA: "5ac5b6fd31f9c7a4af2fb8bfb68c7ac05ebbbfe4ee77ff5fb94c046907e69799",
    MFG_FABRICATED_METAL: "ebb99b12835806dbdb4e06b2b5342eda4c1183522276150e9c5c67e2853cf614",
    MFG_NON_METALLIC: "5f38d8f185e26384b209362a42a7dc427df0f9abfa9de86a55f71141359077fb",
}
SECTORAL = "utilities_ext/sectoral-electricity-consumption-mwh"
SECTORAL_BASE_FIXTURE_SHA256 = (
    "eedf8cf4e339ed2e5ae5bdf2206e1e734b309e32f5e9fc704c3188237af8743c"
)
SECTORAL_APPROVED_ROW_SHA256 = (
    "f0b25a108e0c1d3f1d47bb317acc8dea525e44342b06bfa0febb9182afcee82b"
)
EVENT_CALENDAR = "events_visit_qatar"
EVENT_CALENDAR_BASE_FIXTURE_SHA256 = (
    "7f30dc17f43bdebf3127aeb38cc5c2ffd4abecbbd822e7ee1212a96f10b53003"
)
EVENT_CALENDAR_APPROVED_ROW_SHA256 = (
    "0945a7ab7cdf8f9128cc0e8337b89bafb8e895d3c0bfcfaca7d5e0cfc1341ff9"
)
BASE_REGISTRY_ROWS_SHA256 = (
    "bd61b0050f1a3f52a6213b670ee919cbae094338a5310920cf45790996380fb1"
)
# S2-T29 box 11: assert the reviewed accident activation, then restore its base row.
ACCIDENT_ROW = "accident"
ACCIDENT_REVIEWED = {"skip_reason": "", "caveat_keys": []}
ACCIDENT_BASE = {
    "skip_reason": "partition_byte_bound_unconfirmed",
    "caveat_keys": ["accident_partition_bound_unconfirmed"],
}
CROSSWALK_BASE_FIXTURE_SHA256 = (
    "aa21ba2d48f877ee466136292550ce5d500de3492d916e7b6b3259d8e71607c1"
)
BASE_CROSSWALK_SHA256 = (
    "798e13455e3d8e8f04764256438ee3848f17bee03da411ba7e5b01af2c3f7f54"
)
BASE_SPLITS_SHA256 = "7edb10c10e9fe8569ce219276fee0b3479eee1d6305dd01888f3ee2e32b001f8"
AGES_POPULATION_ALIASES = {
    "80 and Over": "80 +",
    "80 فأكثر": "80 +",
}
PHCC = "visits_phcc/phcc-patient-visits-by-health-center-and-region"
COMP = "comp_nat_act/number-of-employees-and-compensation-of-employees-by-nationality-and-main-economic-activity"
EST_CENSUS = "est_census"
LANDMARK = "landmark_nabk_mast_climber_rental_qatar/page-bbecec4d5c89a45c793952b5e91ca157ef12245aba1548dd0e7a4abe04cb782c"
LANDMARK_CITATION_UNAVAILABLE = "landmark_wikiarquitectura/page-67f4180d60901c86184deefc7fd019ceae2f3cc04e38d6cba6af8e2431462e4a"
LANDMARK_CITATION_UNAVAILABLE_NMOQ = "landmark_wikiarquitectura/page-d58c524f37b99a713c1becfa9c6fb1c60621a264d48082a7b0b14934b562efe4"
PHCC_COLUMNS = (
    ("year", "string"),
    ("region", "string"),
    ("lmntq", "string"),
    ("health_center_code", "string"),
    ("health_center", "string"),
    ("lmrkz_lshy", "string"),
    ("number_of_patient_visits", "integer"),
)
PHCC_ENTRY = _entry("visits_phcc")

COMP_COLUMNS = (
    ("year", "string"),
    ("activity_code", "string"),
    ("main_economic_activity", "string"),
    ("main_economic_activity_ar", "string"),
    ("economic_activity", "string"),
    ("economic_activity_ar", "string"),
    ("labor_indicator", "string"),
    ("labor_indicator_ar", "string"),
    ("nationality", "string"),
    ("nationality_ar", "string"),
    ("value", "integer"),
)


def _raw_rows(path: str) -> list[dict[str, object]]:
    return yaml.safe_load((ROOT / path).read_bytes())["sources"]


def _long_row(
    code: str = "SYA", name: str = "Alpha", year: str = "2020", value: object = 4
) -> dict[str, object]:
    return dict(
        zip(
            (name for name, _ in PHCC_COLUMNS),
            (year, "SYN Region", "SYN Region AR", code, name, "SYN Centre AR", value),
            strict=True,
        )
    )


def _grid() -> list[dict[str, object]]:
    # Invented codes and names only: 35 centres, five years and 12 nulls.
    return [
        _long_row(
            "S" + chr(65 + i // 26) + chr(65 + i % 26),
            f"Invented {i}",
            str(year),
            None if i * 5 + year - 2020 < 12 else i + year - 2020,
        )
        for i in range(35)
        for year in range(2020, 2025)
    ]


def _links(tmp_path: Path, raw: list[dict[str, object]]) -> tuple[dict[str, str], ...]:
    names = list(
        dict.fromkeys(
            f"{row['health_center_code']} {row['health_center']}" for row in raw
        )
    )
    return _venues(
        tmp_path,
        "".join(
            f"{PHCC},{name},venue:visits_phcc:{i},,reviewer,2026-01-02\n"
            for i, name in enumerate(names, 1)
        ),
    )


def _parse(
    tmp_path: Path,
    raw: list[dict[str, object]],
    links: tuple[dict[str, str], ...] | None = None,
):
    return parse_health_centres(
        _entry("visits_phcc"),
        raw,
        RECEIPT,
        _field_map(),
        {"venues": _links(tmp_path, raw) if links is None else links},
    )


def test_n1_exact_registry_shape_and_unchanged_other_rows() -> None:
    entry = _entry("visits_phcc")
    assert entry.columns == PHCC_COLUMNS
    assert entry.period_field == "sit=row;form=year_text;field=year"
    assert (entry.row_count_min, entry.row_count_max) == (175, 175)
    path = "custodian/publicdata/sources.yaml"
    current = _raw_rows(path)
    restore_grid_cell_declaration(current)
    restore_dated_event_declaration(current)
    restore_census_people_declaration(current)
    restore_health_areas_row(current)
    old = deepcopy(current)
    restore_weekly_property_counts_2026_12_18(current)
    restore_weekly_property_counts_2026_12_18(old)
    for key, fixture, fixture_sha256 in (
        (PHCC, "visits_phcc_row_before_long_form.yaml", PHCC_BASE_FIXTURE_SHA256),
        (COMP, "comp_nat_act_row_before_activity_code.yaml", COMP_BASE_FIXTURE_SHA256),
        (
            EST_CENSUS,
            "est_census_row_before_long_form.yaml",
            EST_CENSUS_BASE_FIXTURE_SHA256,
        ),
        (
            LANDMARK,
            "landmark_nabk_row_before_caveat_key.yaml",
            LANDMARK_BASE_FIXTURE_SHA256,
        ),
        (
            LANDMARK_CITATION_UNAVAILABLE,
            "landmark_wikiarquitectura_museum_row_before_unavailable.yaml",
            "11c70dc73981c8b03f75e1b351eb2abc72f5d12975aa02f866915020ced2fef8",
        ),
        (
            LANDMARK_CITATION_UNAVAILABLE_NMOQ,
            "landmark_wikiarquitectura_national_museum_row_before_unavailable.yaml",
            "d81315026a57a8568815f5711a95a9d0dd32a3eb88b3288ff3d749cfa3ef2d21",
        ),
        (
            PROP_RESI,
            "prop_resi_units_row_before_period_repin.yaml",
            PROP_RESI_BASE_FIXTURE_SHA256,
        ),
        (
            GRADUATES,
            "talent_ext_row_before_long_form.yaml",
            GRADUATES_BASE_FIXTURE_SHA256,
        ),
        (
            MFG_CHEMICALS,
            "mfg_chemicals_row_before_long_form.yaml",
            MFG_CHEMICALS_BASE_FIXTURE_SHA256,
        ),
        (
            MFG_ELECTRICAL,
            "mfg_electrical_row_before_long_form.yaml",
            MFG_ELECTRICAL_BASE_FIXTURE_SHA256,
        ),
        (
            SECTORAL,
            "utilities_ext_sectoral_row_before_long_form.yaml",
            SECTORAL_BASE_FIXTURE_SHA256,
        ),
        (
            MFG_PHARMA,
            "mfg_pharma_row_before_long_form.yaml",
            MFG_PHARMA_BASE_FIXTURE_SHA256,
        ),
        (
            MFG_FABRICATED_METAL,
            "mfg_fabricated_metal_row_before_long_form.yaml",
            MFG_FABRICATED_METAL_BASE_FIXTURE_SHA256,
        ),
        (
            MFG_NON_METALLIC,
            "mfg_non_metallic_row_before_long_form.yaml",
            MFG_NON_METALLIC_BASE_FIXTURE_SHA256,
        ),
        (
            EVENT_CALENDAR,
            "events_visit_qatar_row_before_copy_reason.yaml",
            EVENT_CALENDAR_BASE_FIXTURE_SHA256,
        ),
    ):
        base_bytes = (Path(__file__).parent / "fixtures" / fixture).read_bytes()
        assert hashlib.sha256(base_bytes).hexdigest() == fixture_sha256, (
            f"{key}: base fixture sha256 differs"
        )
        index = next(i for i, row in enumerate(old) if row["key"] == key)
        old[index] = yaml.safe_load(base_bytes)[0]
    accident_at = [index for index, row in enumerate(old) if row["key"] == ACCIDENT_ROW]
    assert len(accident_at) == 1
    accident_index = accident_at[0]
    assert current[accident_index]["key"] == ACCIDENT_ROW
    for field, value in ACCIDENT_REVIEWED.items():
        assert old[accident_index][field] == value
    for row in (old[accident_index], current[accident_index]):
        row["skip_reason"] = ACCIDENT_BASE["skip_reason"]
        row["caveat_keys"] = list(ACCIDENT_BASE["caveat_keys"])
    assert digest(old) == BASE_REGISTRY_ROWS_SHA256, "base registry rows sha256 differs"
    assert [row["key"] for row in current] == [row["key"] for row in old]
    for row, before in zip(current, old, strict=True):
        if row["key"] == PHCC:
            assert set(row) == set(before) | {"basis_note"}
            row = {
                **row,
                **{
                    key: before[key]
                    for key in (
                        "columns",
                        "period_field",
                        "row_count_min",
                        "row_count_max",
                    )
                },
            }
            del row["basis_note"]
        elif row["key"] == COMP:
            assert set(row) == set(before) | {"basis_note"}
            row = {**row, "columns": before["columns"]}
            del row["basis_note"]
        elif row["key"] == EST_CENSUS:
            assert set(row) == set(before) | {"basis_note"}
            row = {**row, "columns": before["columns"]}
            del row["basis_note"]
        elif row["key"] == LANDMARK:
            assert set(row) == set(before)
            assert row["caveat_keys"] == ["citation_page_not_served"], (
                f"{LANDMARK}: approved caveat_keys differs"
            )
            row = {**row, "caveat_keys": before["caveat_keys"]}
        elif row["key"] == LANDMARK_CITATION_UNAVAILABLE:
            assert (
                digest(row)
                == "2231b6ba53f3a94ebd89ae743f9376e82818f27d8330c2ff1123e5492caca46b"
            ), f"{LANDMARK_CITATION_UNAVAILABLE}: approved row sha256 differs"
            row = before
        elif row["key"] == LANDMARK_CITATION_UNAVAILABLE_NMOQ:
            assert (
                digest(row)
                == "4e9f3af5e260476461c9b715092256bb34e80b0835fe278796d7074eb55523d4"
            ), f"{LANDMARK_CITATION_UNAVAILABLE_NMOQ}: approved row sha256 differs"
            row = before
        elif row["key"] == PROP_RESI:
            row = _restore_prop_resi(row, before)
        elif row["key"] == GRADUATES:
            assert digest(row) == GRADUATES_APPROVED_ROW_SHA256, (
                f"{GRADUATES}: approved row sha256 differs"
            )
            row = {
                **row,
                "columns": before["columns"],
                "row_count_min": before["row_count_min"],
                "row_count_max": before["row_count_max"],
                "basis_note": before["basis_note"],
            }
        elif row["key"] in MFG_APPROVED_ROW_SHA256:
            assert digest(row) == MFG_APPROVED_ROW_SHA256[row["key"]], (
                f"{row['key']}: approved row sha256 differs"
            )
            row = {
                **row,
                "columns": before["columns"],
                "row_count_min": before["row_count_min"],
                "row_count_max": before["row_count_max"],
            }
            del row["basis_note"]
        elif row["key"] == SECTORAL:
            assert digest(row) == SECTORAL_APPROVED_ROW_SHA256, (
                f"{SECTORAL}: approved row sha256 differs"
            )
            row = {
                **row,
                "columns": before["columns"],
                "row_count_min": before["row_count_min"],
                "row_count_max": before["row_count_max"],
                "basis_note": before["basis_note"],
            }
        elif row["key"] == EVENT_CALENDAR:
            assert digest(row) == EVENT_CALENDAR_APPROVED_ROW_SHA256, (
                f"{EVENT_CALENDAR}: approved row sha256 differs"
            )
            row = {
                **row,
                "skip_reason": before["skip_reason"],
                "caveat_keys": before["caveat_keys"],
            }
        assert row == before


def _restore_prop_resi(
    row: dict[str, object], before: dict[str, object]
) -> dict[str, object]:
    """Check the whole approved row, then give back its base period and note."""
    assert set(row) == set(before)
    assert row["period_last"] == PROP_RESI_PERIOD_LAST, (
        f"{PROP_RESI}: approved period_last differs"
    )
    assert str(row["basis_note"]).startswith(str(before["basis_note"])), (
        f"{PROP_RESI}: approved basis_note differs"
    )
    assert digest(row) == PROP_RESI_APPROVED_ROW_SHA256, (
        f"{PROP_RESI}: approved row sha256 differs"
    )
    return {
        **row,
        "period_last": before["period_last"],
        "basis_note": before["basis_note"],
    }


def _prop_resi_rows() -> tuple[dict[str, object], dict[str, object]]:
    current = yaml.safe_load(
        (Path(__file__).parents[1] / "publicdata" / "sources.yaml").read_bytes()
    )["sources"]
    row = next(item for item in current if item["key"] == PROP_RESI)
    fixture = Path(__file__).parent / "fixtures" / PROP_RESI_BASE_FIXTURE
    return row, yaml.safe_load(fixture.read_bytes())[0]


def test_n1_prop_resi_approved_row_restores_to_base() -> None:
    row, before = _prop_resi_rows()
    restore_weekly_property_count_2026_12_18(row)
    assert _restore_prop_resi(row, before) == before


@pytest.mark.parametrize("plant", ["suffix_missing", "suffix_changed"])
def test_n1_prop_resi_note_suffix_is_exact(plant: str) -> None:
    row, before = _prop_resi_rows()
    restore_weekly_property_count_2026_12_18(row)
    note = str(row["basis_note"])
    assert len(note) > len(str(before["basis_note"]))
    planted = {
        **row,
        "basis_note": str(before["basis_note"])
        if plant == "suffix_missing"
        else note[:-1] + ("X" if note[-1] != "X" else "Y"),
    }
    with pytest.raises(AssertionError, match="approved row sha256 differs"):
        _restore_prop_resi(planted, before)


@pytest.mark.parametrize("count", [174, 175, 176])
def test_n2a_exact_fetch_count(count: int) -> None:
    rows = [*_grid(), _long_row()][:count]
    failure = count_failure(_entry("visits_phcc"), rows, "https://invented.invalid")
    if count == 175:
        assert failure is None
    else:
        assert failure is not None
        assert (failure.check, failure.expected, failure.observed) == (
            "row_count",
            "175..175",
            str(count),
        )


def test_n2_fetch_schema() -> None:
    raw = _grid()
    assert len(raw) == 175
    assert sum(row["number_of_patient_visits"] is None for row in raw) == 12
    assert all(tuple(row) == tuple(name for name, _ in PHCC_COLUMNS) for row in raw)
    entry = _entry("visits_phcc")
    assert count_failure(entry, raw, entry.url) is None
    assert schema_failure(entry, raw, entry.url) is None
    for wrong in ("12", 12.5):
        changed = deepcopy(raw)
        changed[-1]["number_of_patient_visits"] = wrong
        failure = schema_failure(entry, changed, entry.url)
        assert failure is not None
        assert (failure.check, failure.expected) == (
            "schema_retyped",
            "number_of_patient_visits:integer",
        )
    failure = schema_failure(
        entry,
        [{"region": "SYN Region", "health_center_name": "SYA Alpha", "2020": 4}],
        entry.url,
    )
    assert failure is not None
    assert (failure.check, failure.expected) == ("schema_missing", "year")


# Literal outputs captured from the base parsers on invented wide/code fixtures.
N3_ROWS = (
    {
        "venue_key": "venue:visits_phcc:1",
        "venue_kind": "health_centre",
        "name_en": "SYA Alpha",
        "name_ar": None,
        "region": "SYN Region",
        "place_id": None,
        "indicator": "patient_visits",
        "value": 4,
        "unit": "visits",
        "source_key": "visits_phcc/phcc-patient-visits-by-health-center-and-region",
        "publisher": "Primary Health Care Corporation",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2020",
        "method": "eii_custodian.publicdata.additions.property_venues.parse_visits@1",
    },
    {
        "venue_key": "venue:visits_phcc:2",
        "venue_kind": "health_centre",
        "name_en": "SYB Beta",
        "name_ar": None,
        "region": "SYN Region",
        "place_id": None,
        "indicator": "patient_visits",
        "value": 9,
        "unit": "visits",
        "source_key": "visits_phcc/phcc-patient-visits-by-health-center-and-region",
        "publisher": "Primary Health Care Corporation",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2020",
        "method": "eii_custodian.publicdata.additions.property_venues.parse_visits@1",
    },
    {
        "venue_key": "venue:visits_phcc:2",
        "venue_kind": "health_centre",
        "name_en": "SYB Beta",
        "name_ar": None,
        "region": "SYN Region",
        "place_id": None,
        "indicator": "patient_visits",
        "value": 12,
        "unit": "visits",
        "source_key": "visits_phcc/phcc-patient-visits-by-health-center-and-region",
        "publisher": "Primary Health Care Corporation",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2021",
        "method": "eii_custodian.publicdata.additions.property_venues.parse_visits@1",
    },
    {
        "venue_key": "venue:visits_phcc:3",
        "venue_kind": "health_centre",
        "name_en": "SYC Gamma",
        "name_ar": None,
        "region": "SYN Region",
        "place_id": None,
        "indicator": "patient_visits",
        "value": 0,
        "unit": "visits",
        "source_key": "visits_phcc/phcc-patient-visits-by-health-center-and-region",
        "publisher": "Primary Health Care Corporation",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2020",
        "method": "eii_custodian.publicdata.additions.property_venues.parse_visits@1",
    },
    {
        "venue_key": "venue:visits_phcc:3",
        "venue_kind": "health_centre",
        "name_en": "SYC Gamma",
        "name_ar": None,
        "region": "SYN Region",
        "place_id": None,
        "indicator": "patient_visits",
        "value": 7,
        "unit": "visits",
        "source_key": "visits_phcc/phcc-patient-visits-by-health-center-and-region",
        "publisher": "Primary Health Care Corporation",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2021",
        "method": "eii_custodian.publicdata.additions.property_venues.parse_visits@1",
    },
)
N8_ROWS = (
    {
        "table_code": "bulletin",
        "activity_key": "06",
        "nationality_group": "qatari",
        "indicator": "employees",
        "value": Decimal("4"),
        "unit": "to_be_confirmed",
        "source_key": "comp_nat_act/number-of-employees-and-compensation-of-employees-by-nationality-and-main-economic-activity",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2018",
        "method": "eii_custodian.publicdata.additions.splits.parse@1",
    },
    {
        "table_code": "bulletin",
        "activity_key": "08",
        "nationality_group": "non_qatari",
        "indicator": "compensation",
        "value": Decimal("9"),
        "unit": "annual",
        "source_key": "comp_nat_act/number-of-employees-and-compensation-of-employees-by-nationality-and-main-economic-activity",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2018",
        "method": "eii_custodian.publicdata.additions.splits.parse@1",
    },
)


def _small() -> list[dict[str, object]]:
    return [
        _long_row(code, name, year, value)
        for code, name, a, b in (
            ("SYA", "Alpha", 4, None),
            ("SYB", "Beta", 9, 12),
            ("SYC", "Gamma", 0, 7),
        )
        for year, value in (("2020", a), ("2021", b))
    ]


def _assert_identical(actual, expected) -> None:
    assert actual == expected
    assert [tuple(row) for row in actual] == [tuple(row) for row in expected]
    assert [{key: type(value) for key, value in row.items()} for row in actual] == [
        {key: type(value) for key, value in row.items()} for row in expected
    ]


def test_n3_base_release_rows(tmp_path: Path) -> None:
    parsed = _parse(tmp_path, _small())
    assert parsed.table == "pub_venue_visits"
    _assert_identical(parsed.rows, N3_ROWS)


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("health_center", "Unknown", "unmapped_venue_name"),
        ("number_of_patient_visits", 12.5, "measure_not_integral"),
        ("number_of_patient_visits", -1, "measure_negative"),
        ("year", "2019", "period_bounds"),
        ("year", "2025", "period_bounds"),
        ("year", "2021-01-01", "period_form"),
        ("year", 2021, "period_form"),
        *(
            (field, None, "measure_unparsed")
            for field in ("health_center_code", "health_center", "region")
        ),
        *(
            (field, "", "key_part_missing")
            for field in ("health_center_code", "health_center", "region")
        ),
        ("year", None, "period_form"),
        ("year", "", "period_form"),
    ],
)
def test_n4_one_invalid_field(
    tmp_path: Path, field: str, value: object, reason: str
) -> None:
    raw = _grid()
    links = _links(tmp_path, raw)
    # A measured pair keeps the raw key unique for both bounds tests.
    raw[-1][field] = value
    assert len(raw) == 175
    with pytest.raises(AdditionError, match=r"^" + reason + "$"):
        _parse(tmp_path, raw, links)


@pytest.mark.parametrize(
    "field", ["health_center_code", "health_center", "region", "year"]
)
@pytest.mark.parametrize("value", [None, ""])
def test_n4_invalid_identity_on_missing_count(
    tmp_path: Path, field: str, value: object
) -> None:
    raw = _grid()
    links = _links(tmp_path, raw)
    raw[0][field] = value
    reason = (
        "period_form"
        if field == "year"
        else "measure_unparsed"
        if value is None
        else "key_part_missing"
    )
    with pytest.raises(AdditionError, match=r"^" + reason + "$"):
        _parse(tmp_path, raw, links)


def test_n4_present_duplicate(tmp_path: Path) -> None:
    raw = _grid()
    links = _links(tmp_path, raw)
    raw[-1]["year"] = raw[-2]["year"]
    with pytest.raises(AdditionError, match=r"^duplicate_key$"):
        _parse(tmp_path, raw, links)


def test_n4_distinct_raw_keys_same_release_key(tmp_path: Path) -> None:
    raw = [_long_row(), _long_row("SYB", "Beta")]
    links = _links(tmp_path, raw)
    links[1]["venue_key"] = links[0]["venue_key"]
    with pytest.raises(AdditionError, match=r"^duplicate_key$"):
        _parse(tmp_path, raw, links)


def test_n4_reader_without_number_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retain the existing defensive refusal if a numeric reader loses its number."""
    raw = _small()
    links = _links(tmp_path, raw)
    monkeypatch.setattr(
        property_venues,
        "read_measure",
        lambda *args, **kwargs: MeasureRead(MeasureKind.NUMBER, None),
    )
    with pytest.raises(AdditionError, match=r"^measure_unparsed$"):
        _parse(tmp_path, raw, links)


def test_n4_repeated_null_duplicate(tmp_path: Path) -> None:
    raw = _grid()
    links = _links(tmp_path, raw)
    control = _parse(tmp_path, raw, links)
    changed = deepcopy(raw)
    changed[1] = dict(changed[0])
    assert len(changed) == len(raw) == 175
    assert sum(row["number_of_patient_visits"] is None for row in changed) == 12
    assert [row for row in changed if row["number_of_patient_visits"] is not None] == [
        row for row in raw if row["number_of_patient_visits"] is not None
    ]
    assert len(control.rows) == 163
    with pytest.raises(AdditionError, match=r"^duplicate_key$"):
        _parse(tmp_path, changed, links)


@pytest.mark.parametrize("swap", [False, True])
def test_n4_code_and_name_pair(tmp_path: Path, swap: bool) -> None:
    raw = _small()
    links = _links(tmp_path, raw)
    if swap:
        raw[0]["health_center_code"], raw[2]["health_center_code"] = (
            raw[2]["health_center_code"],
            raw[0]["health_center_code"],
        )
    else:
        raw[0]["health_center"] = raw[2]["health_center"]
    with pytest.raises(AdditionError, match=r"^unmapped_venue_name$"):
        _parse(tmp_path, raw, links)


def test_n4_wide_form_refused(tmp_path: Path) -> None:
    raw = _small()
    links = _links(tmp_path, raw)
    with pytest.raises(AdditionError, match=r"^unknown_source_field$"):
        _parse(
            tmp_path,
            [{"region": "SYN Region", "health_center_name": "SYA Alpha", "2020": 4}],
            links,
        )


def test_n4_column_sit_refused(tmp_path: Path) -> None:
    entry = replace(_entry("visits_phcc"), period_field="sit=columns;form=year_header")
    raw = _small()
    with pytest.raises(AdditionError, match=r"^period_sit$"):
        parse_health_centres(
            entry, raw, RECEIPT, _field_map(), {"venues": _links(tmp_path, raw)}
        )


def test_n5_missing_coverage_and_bounds(tmp_path: Path) -> None:
    raw = _grid()
    parsed = _parse(tmp_path, raw)
    assert len(parsed.rows) == 163
    assert parsed.coverage == (Coverage("missing_value", 12),)
    assert _bounds(_entry("visits_phcc"), raw) == ("2020", "2024")
    assert (parsed.period_first, parsed.period_last) == ("2020", "2024")
    assert {(row["name_en"], row["period"]) for row in parsed.rows} == {
        (f"{row['health_center_code']} {row['health_center']}", row["year"])
        for row in raw
        if row["number_of_patient_visits"] is not None
    }


def test_n5_absent_count_is_missing(tmp_path: Path) -> None:
    raw = _small()
    links = _links(tmp_path, raw)
    del raw[0]["number_of_patient_visits"]
    parsed = _parse(tmp_path, raw, links)
    assert len(parsed.rows) == 4
    assert parsed.coverage == (Coverage("missing_value", 2),)


@settings(deadline=None)
@given(
    st.lists(
        st.one_of(st.none(), st.integers(min_value=0, max_value=2**31 - 1)),
        min_size=1,
        max_size=5,
    )
)
@example([None, None])
@example([0, 2**31 - 1])
def test_n5_generated_measure_conservation(values: list[int | None]) -> None:
    raw = [_long_row(year=str(2020 + i), value=value) for i, value in enumerate(values)]
    link = {
        "source_key": PHCC,
        "published_name": "SYA Alpha",
        "venue_key": "venue:visits_phcc:1",
        "place_id": "",
    }
    parsed = parse_health_centres(
        PHCC_ENTRY, raw, RECEIPT, _field_map(), {"venues": (link,)}
    )
    assert [row["value"] for row in parsed.rows] == [
        value for value in values if value is not None
    ]
    assert sum(item.count for item in parsed.coverage) == values.count(None)
    assert len(parsed.rows) + sum(item.count for item in parsed.coverage) == len(values)


def test_n6_committed_crosswalk() -> None:
    # The only fixture using E1's real public centre labels.
    published = (
        "ABN Abu Nakhla",
        "ABS Abu Baker",
        "ARP Airport",
        "DYN Al Daayen",
        "GHR Gharrafat",
        "GHW Leghwairiya",
        "JUM Jumailiya",
        "KAR Al Karaana",
        "KBN Al Kaaban",
        "KHR Al Khor",
        "LBB Leabaib",
        "MES Mesaimeer",
        "MKH Madinat Khalifa",
        "MSH Al Mashaf",
        "MSU Mobile Service Units",
        "MUA Muaither",
        "OBK Al Khatab",
        "PSC Primary Staff Clinic",
        "QUN Qatar University",
        "RAK Rawdat",
        "RUW Al Ruwais",
        "RYN Al Rayyan",
        "SDD Al Sadd",
        "SHN Sheehaniya",
        "SHS School Health Services",
        "SWK South Wakra",
        "THM Al Thumama",
        "UMG Um Ghwalina",
        "UMS Umm Slal",
        "USN Umm Al Seneem",
        "VCS Virtual Care Services",
        "WAB Al Waab",
        "WAJ Al Wajbah",
        "WAK Al Wakra",
        "WBC West Bay",
    )
    path = "custodian/publicdata/review/venue_crosswalk.csv"
    current = load_venue_crosswalk(ROOT / path)
    fixture_bytes = (
        Path(__file__).parent
        / "fixtures"
        / "venue_crosswalk_phcc_rows_before_code_match.csv"
    ).read_bytes()
    assert hashlib.sha256(fixture_bytes).hexdigest() == CROSSWALK_BASE_FIXTURE_SHA256, (
        "crosswalk base fixture sha256 differs"
    )
    fixture_lines = fixture_bytes.splitlines(keepends=True)
    codes = [line.split(b",")[1].split(b" ", 1)[0] for line in fixture_lines]
    assert sorted(codes) == [b"MKH", b"QUN", b"WAJ"], (
        "crosswalk fixture must contain MKH, QUN and WAJ exactly once"
    )
    replacements = dict(zip(codes, fixture_lines, strict=True))
    before_bytes = b"".join(
        replacements.get(line.split(b",")[1].split(b" ", 1)[0], line)
        if line.startswith(PHCC.encode() + b",")
        else line
        for line in (ROOT / path).read_bytes().splitlines(keepends=True)
    )
    assert hashlib.sha256(before_bytes).hexdigest() == BASE_CROSSWALK_SHA256, (
        "rebuilt crosswalk bytes sha256 differs"
    )
    before = tuple(csv.DictReader(io.StringIO(before_bytes.decode())))
    health = [row for row in current if row["source_key"] == PHCC]
    assert len(health) == 35
    assert {row["published_name"] for row in health} == set(published)
    assert len(current) == len(before)
    changed = []
    for row, old in zip(current, before, strict=True):
        assert row["venue_key"] == old["venue_key"]
        assert row["place_id"] == old["place_id"]
        if row != old:
            assert row["source_key"] == PHCC
            code = old["published_name"].split(" ", 1)[0]
            changed.append(code)
            assert row["published_name"].split(" ", 1)[0] == code
            assert {key for key in row if row[key] != old[key]} == {
                "published_name",
                "reviewer_role",
                "reviewed_on",
            }
            assert row["reviewer_role"] == "model:gpt-6.1-sol-health-centre-code-match"
            assert row["reviewed_on"] == "2026-12-07"
    assert set(changed) == {"MKH", "QUN", "WAJ"}
    new_lines = (ROOT / path).read_bytes().splitlines(keepends=True)
    old_lines = before_bytes.splitlines(keepends=True)
    assert len(new_lines) == len(old_lines)
    for new, old in zip(new_lines, old_lines, strict=True):
        if new != old:
            assert old.startswith(PHCC.encode() + b",")
            assert new.endswith(b"\r\n") == old.endswith(b"\r\n")
            assert old.split(b",")[1].split(b" ")[0].decode() in changed


def _comp_entry():
    return next(entry for entry in load_registry() if entry.key == COMP)


def test_n7_compensation_declarations_and_fetch() -> None:
    entry = _comp_entry()
    assert entry.columns == COMP_COLUMNS
    path = "custodian/publicdata/review/additions_splits.yaml"
    current = yaml.safe_load((ROOT / path).read_bytes())
    assert current["roles"][COMP]["code_field"] == "activity_code"
    assert current["vocab"]["ages_population_aliases"] == AGES_POPULATION_ALIASES
    restored = deepcopy(current)
    restored["roles"][COMP]["code_field"] = "code"
    del restored["vocab"]["ages_population_aliases"]
    assert digest(restored) == BASE_SPLITS_SHA256, "base splits mapping sha256 differs"
    raw = [
        _comp_row(
            str(year), code, nationality, indicator, 4, "activity_code", bulletin=True
        )
        for code in ("06", "08", "09")
        for year in range(2016, 2022)
        for nationality in ("Qataris", "Non Qataris")
        for indicator in ("Number of Employees", "Compensation of Employees")
    ]
    assert len(raw) == 72
    assert all(tuple(row) == tuple(name for name, _ in COMP_COLUMNS) for row in raw)
    assert schema_failure(entry, raw, entry.url) is None
    raw[0]["code"] = raw[0].pop("activity_code")
    failure = schema_failure(entry, raw, entry.url)
    assert failure is not None
    assert (failure.check, failure.expected) == ("schema_missing", "activity_code")


def test_n8_base_compensation_rows_and_legacy_refusal() -> None:
    raw = [
        _comp_row(
            "2018",
            "06",
            "Qatari",
            "Number of Employees",
            4,
            "activity_code",
            bulletin=True,
        ),
        _comp_row(
            "2018",
            "08",
            "Non-Qatari",
            "Compensation of Employees",
            9,
            "activity_code",
            bulletin=True,
        ),
    ]
    parsed = parse_splits(_comp_entry(), raw, RECEIPT, {}, {"review": REVIEW})
    assert parsed.table == "pub_compensation_nationality"
    _assert_identical(parsed.rows, N8_ROWS)
    raw[0]["code"] = raw[0].pop("activity_code")
    with pytest.raises(AdditionError, match=r"^unknown_source_field$"):
        parse_splits(_comp_entry(), raw, RECEIPT, {}, {"review": REVIEW})


def test_n5_unapproved_registry_row_still_fails(tmp_path, monkeypatch):
    raw = (ROOT / "custodian/publicdata/sources.yaml").read_text()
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
    monkeypatch.setattr(
        __name__ + "._raw_rows",
        lambda path: yaml.safe_load(scratch.read_text())["sources"],
    )
    with pytest.raises(AssertionError, match="base registry rows sha256 differs"):
        test_n1_exact_registry_shape_and_unchanged_other_rows()
    assert (
        sum(
            a != b
            for a, b in zip(raw.splitlines(), scratch_text.splitlines(), strict=True)
        )
        == 1
    )


def test_n5_landmark_extra_caveat_key_is_refused(tmp_path, monkeypatch):
    raw = (ROOT / "custodian/publicdata/sources.yaml").read_text()
    head, marker, tail = raw.partition(f"  - key: {LANDMARK}\n")
    row, boundary, rest = tail.partition("\n  - key:")
    assert marker and boundary
    assert row.count("    caveat_keys: [citation_page_not_served]\n") == 1
    changed = row.replace(
        "    caveat_keys: [citation_page_not_served]\n",
        "    caveat_keys: [citation_page_not_served, syn_extra_key]\n",
    )
    scratch_text = head + marker + changed + boundary + rest
    assert (
        sum(
            a != b
            for a, b in zip(raw.splitlines(), scratch_text.splitlines(), strict=True)
        )
        == 1
    )
    scratch = tmp_path / "sources.yaml"
    scratch.write_text(scratch_text)
    monkeypatch.setattr(
        __name__ + "._raw_rows",
        lambda path: yaml.safe_load(scratch.read_text())["sources"],
    )
    with pytest.raises(
        AssertionError, match=rf"{LANDMARK}: approved caveat_keys differs"
    ):
        test_n1_exact_registry_shape_and_unchanged_other_rows()
