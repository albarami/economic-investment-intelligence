"""Publisher-long census shape; all measure and geometry values are invented."""

import hashlib
import json
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import pytest
import yaml
from custodian.tests.test_additions_fetch import (
    RESI_READING_2026_12_18,
    SALES_READING_2026_12_18,
)
from custodian.tests.test_additions_municipal import (
    CENSUS,
    RECEIPT,
    REVIEW,
    _census_rows,
    _coverage,
    _entry,
    _frame,
    _map,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.municipal import parse_census
from eii_custodian.publicdata.fetch.checks import count_failure, schema_failure
from eii_custodian.publicdata.fetch.registry import load_registry, registry_path

KEY = "est_census_2015_muni/" + CENSUS
LANDMARK = "landmark_nabk_mast_climber_rental_qatar/page-bbecec4d5c89a45c793952b5e91ca157ef12245aba1548dd0e7a4abe04cb782c"
COLUMNS = (
    ("year", "string"),
    ("municipality", "string"),
    ("lbldy", "string"),
    ("geo_point", "object"),
    ("geo_shape", "object"),
    ("indicator", "string"),
    ("lmw_shr", "string"),
    ("value", "number"),
)
MUNICIPALITIES = (
    ("Al-Daayen", "الظعاين"),
    ("Al-Khor and Al-Thakhira", "الخور والذخيرة"),
    ("Al-Rayyan", "الريان"),
    ("Al-Shamal", "الشمال"),
    ("Al-Sheehaniya", "الشيحانية"),
    ("Al-Wakra", "الوكرة"),
    ("Doha", "الدوحة"),
    ("Umm Salal", "أم صلال"),
)
BASE_OTHER_ROWS_SHA256 = (
    "1060e0023b1e97a1905073763617bed7c1ba5638daab85aa9ec0ac28245b1ac3"
)
# S2-T29 box 11: assert the reviewed accident activation, then restore its base row.
ACCIDENT_ROW = "accident"
ACCIDENT_REVIEWED = {"skip_reason": "", "caveat_keys": []}
ACCIDENT_BASE = {
    "skip_reason": "partition_byte_bound_unconfirmed",
    "caveat_keys": ["accident_partition_bound_unconfirmed"],
}


class ApprovedFieldChange(NamedTuple):
    row_key: str
    field: str
    base_sha256: str
    approved_sha256: str
    reason: str
    base_fixture: str


APPROVED_FIELD_CHANGES = (
    ApprovedFieldChange(
        "un_comtrade",
        "basis_note",
        "226cd47848013841f55558a81b2238f4aeb6647bf74f36673f1537578d0e2533",
        "c0acde946a9407f7d215f4f390491d7d97e6c8a3353e2761f58a5801299ce5a6",
        "S2-T24 box 4 approved account-type table reading",
        "un_comtrade_basis_note_before_box4.txt",
    ),
    ApprovedFieldChange(
        "atlas_complexity",
        "landing_url",
        "f1aa5052f9370e1958b2e43146952442b5fef9a132ef7a5709c409e1421bf9ff",
        "88b4a617051853b679a158adea57465688a05e61fb670b3f52495c210a549ed9",
        "S2-T25 reviewed publisher page trailing-slash HTTPS address",
        "atlas_landing_url_before_trailing_slash.txt",
    ),
    ApprovedFieldChange(
        "atlas_complexity",
        "terms_url",
        "f1aa5052f9370e1958b2e43146952442b5fef9a132ef7a5709c409e1421bf9ff",
        "88b4a617051853b679a158adea57465688a05e61fb670b3f52495c210a549ed9",
        "S2-T25 reviewed publisher page trailing-slash HTTPS address",
        "atlas_terms_url_before_trailing_slash.txt",
    ),
)


class ApprovedRowChange(NamedTuple):
    row_key: str
    base_row_sha256: str
    approved_row_sha256: str
    base_fixture_sha256: str
    reason: str
    base_fixture: str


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
        "visits_phcc/phcc-patient-visits-by-health-center-and-region",
        "ee81db6f3f713e2af54ddf9e0f70962093f5d5228412d4e0201135cd58194539",
        "e6b091da402a6c1015021138e81027482abcbc2bcc94cb77e2bcfe02e00b6d4a",
        "c1d5d08ec1740ef39686dba1e331017206b0479cb5d5a7321050f2b544cb6a46",
        "Reviewed health-centre visits read in the publisher's long form",
        "visits_phcc_row_before_long_form.yaml",
    ),
    ApprovedRowChange(
        "comp_nat_act/number-of-employees-and-compensation-of-employees-by-nationality-and-main-economic-activity",
        "1e52a1200df2c06264c1c1ac64f89490780173c19b4de7cf40820d544f593d35",
        "1478739176aeaec5ae0e0a4ab815553998926637b259de287883cd5800cbe846",
        "4aaf7cad05987ea6c33575e85a324ea86c32d868c25c291b76319a4b6586d1e8",
        "Reviewed compensation bulletin's code field renamed to activity_code",
        "comp_nat_act_row_before_activity_code.yaml",
    ),
    ApprovedRowChange(
        "est_census",
        "c1cc767ea41923fdbd7362c5e02caedcbd6d0acfaa17dde337c8d15dba630173",
        "33eced2e2f4e15063956b998e13132d383ec28b2d7eda54558c534066b955a0a",
        "308e3a7e53ee88ce1260c378421d574ed27914e5ae7fff5e3f9e0cb194019b0f",
        "Reviewed national establishment census read in the publisher's long form",
        "est_census_row_before_long_form.yaml",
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

BASE_CENSUS_REST_SHA256 = (
    "b797d53f5c0c156cac9a4cce1b0ab75428cc4e47dae8bfc9b42597b7a182939a"
)
# Literal output captured from base_is in .overnight/tmp/base-output.py.
BASE_EXPECTED = (
    {
        "municipality_code": "syn_muni_0",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_0",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_1",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_1",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_2",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_2",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_3",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_3",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_4",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_4",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_5",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_5",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_6",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_6",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_7",
        "indicator": "employees",
        "value": Decimal("20.0000"),
        "unit": "persons",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
    {
        "municipality_code": "syn_muni_7",
        "indicator": "establishments",
        "value": Decimal("9.0000"),
        "unit": "establishments",
        "source_key": "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015",
        "publisher": "National Planning Council",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "dataset",
        "retrieved_utc": "2026-03-04T05:06:07Z",
        "sha256": "abababababababababababababababababababababababababababababababab",
        "period": "2015",
        "method": "eii_custodian.publicdata.additions.municipal.parse_census@1",
    },
)


def long_rows():
    rows = []
    for english, arabic in MUNICIPALITIES:
        for row in _census_rows("2015", 9, 12.5, 20, 40.5, 9.25, 1.25):
            row.update(municipality=english, lbldy=arabic)
            rows.append(row)
    return rows


def run_census(rows, folder, rules=None):
    frame = _frame(folder)
    (frame / "municipality_names.csv").write_text(
        "name,municipality_code\n"
        + "".join(
            f"{name},syn_muni_{index}\n"
            for index, pair in enumerate(MUNICIPALITIES)
            for name in pair
        ),
        encoding="utf-8",
    )
    return parse_census(
        _entry(CENSUS),
        rows,
        RECEIPT,
        _map() if rules is None else rules,
        {"frame": frame, "review": REVIEW},
    )


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def restore_weekly_property_count_2026_12_18(row: dict) -> dict:
    """Assert one 2026-12-18 pin, then put its 2026-12-06 pin and note back."""
    if row["key"] == "prop_sales":
        new_count, old_count, sentence = (30564, 30527, SALES_READING_2026_12_18)
    else:
        new_count, old_count, sentence = (1717, 1685, RESI_READING_2026_12_18)
    assert (row["row_count_min"], row["row_count_max"]) == (new_count, new_count)
    suffix = " " + sentence
    assert str(row["basis_note"]).endswith(suffix)
    row["row_count_min"] = old_count
    row["row_count_max"] = old_count
    row["basis_note"] = str(row["basis_note"]).removesuffix(suffix)
    return row


def restore_weekly_property_counts_2026_12_18(rows) -> None:
    """Assert both 2026-12-18 pins, then restore the 2026-12-06 values."""
    keys = (
        "prop_sales",
        "prop_resi_units/weekly-residential-units-sales-bulletin",
    )
    selected = []
    for key in keys:
        matches = [row for row in rows if row["key"] == key]
        assert len(matches) == 1, key
        selected.append(matches[0])

    sales, residential = selected
    assert sales["row_count_min"] == sales["row_count_max"] == 30564
    assert sales["basis_note"].endswith(" " + SALES_READING_2026_12_18)
    assert residential["row_count_min"] == residential["row_count_max"] == 1717
    assert residential["basis_note"].endswith(" " + RESI_READING_2026_12_18)

    for row in selected:
        restore_weekly_property_count_2026_12_18(row)


def restore_dated_event_declaration(rows) -> None:
    """Assert the one event-table declaration before the historical comparison."""
    calendars = [row for row in rows if row["key"] == EVENT_CALENDAR]
    assert len(calendars) == 1
    assert calendars[0]["release_tables"] == ["pub_dated_event"]
    calendars[0]["release_tables"] = []


def restore_census_people_declaration(rows) -> None:
    """Assert the census-night table declaration before the historical comparison."""
    matches = [row for row in rows if row["key"] == "census_hh_type_2020"]
    assert len(matches) == 1
    assert matches[0]["release_tables"] == ["pub_census_night_people"]
    matches[0]["release_tables"] = []


def restore_grid_cell_declaration(rows) -> None:
    """Verify the one grid declaration before comparing with the pre-grid registry."""
    hdx = [row for row in rows if row["key"] == "bnd_hdx"]
    assert len(hdx) == 1
    prior_tables = ["zone", "municipality", "gazetteer", "district"]
    assert hdx[0]["release_tables"] == [*prior_tables, "grid_cell"]
    hdx[0]["release_tables"] = prior_tables


def restore_health_areas_row(rows) -> None:
    """Assert the one row of the health service areas, then take it out.

    The row is the row of the centres with eight fields of its own, among
    them its one skip reason, and the note of the centres gains one sentence
    that names it. Both are asserted exactly; then the row is left out and
    the note put back for the comparison with the registry before it.
    """
    from custodian.tests.test_citation_page_not_served import (
        HEALTH_AREAS_FIELDS,
        HEALTH_AREAS_ROW,
        HEALTH_CENTRES_HELD_NOTE,
        HEALTH_CENTRES_NOTE,
    )

    centres = [row for row in rows if row["key"] == "gis_phcc"]
    assert len(centres) == 1
    assert [row for row in rows if row["key"] == HEALTH_AREAS_ROW] == [
        dict(centres[0], **HEALTH_AREAS_FIELDS)
    ]
    assert centres[0]["basis_note"] == HEALTH_CENTRES_NOTE + HEALTH_CENTRES_HELD_NOTE
    centres[0]["basis_note"] = HEALTH_CENTRES_NOTE
    rows[:] = [row for row in rows if row["key"] != HEALTH_AREAS_ROW]


def test_n1_registry_exact_long_shape_and_other_rows_unchanged():
    rows = yaml.safe_load(registry_path().read_text())["sources"]
    restore_weekly_property_counts_2026_12_18(rows)
    restore_grid_cell_declaration(rows)
    restore_dated_event_declaration(rows)
    restore_census_people_declaration(rows)
    restore_health_areas_row(rows)
    for change in APPROVED_FIELD_CHANGES:
        label = f"{change.row_key}.{change.field}"
        matches = [row for row in rows if row["key"] == change.row_key]
        assert len(matches) == 1, f"{label}: row must exist exactly once"
        row = matches[0]
        assert (
            hashlib.sha256(row[change.field].encode()).hexdigest()
            == change.approved_sha256
        ), f"{label}: approved text sha256 differs"
        base_text = (
            Path(__file__).parent / "fixtures" / change.base_fixture
        ).read_bytes()
        assert hashlib.sha256(base_text).hexdigest() == change.base_sha256, (
            f"{label}: base fixture sha256 differs"
        )
        row[change.field] = base_text.decode("utf-8")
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
    assert (
        digest([row for row in rows if row["key"] != KEY]) == BASE_OTHER_ROWS_SHA256
    ), "other registry rows differ after restoring approved fields to their base text"
    entries = load_registry()
    entry = next(item for item in entries if item.key == KEY)
    assert entry.columns == COLUMNS
    assert (entry.row_count_min, entry.row_count_max) == (32, 32)
    row = next(row for row in rows if row["key"] == KEY)
    assert (
        digest(
            {
                k: v
                for k, v in row.items()
                if k not in {"columns", "row_count_min", "row_count_max", "basis_note"}
            }
        )
        == BASE_CENSUS_REST_SHA256
    )


def test_n2_fetch_long_json_types_and_wide_refusal():
    rows = long_rows()
    entry = _entry(CENSUS)
    assert all(tuple(row) == tuple(name for name, _ in COLUMNS) for row in rows)
    assert all(type(row["value"]) is float for row in rows)
    assert count_failure(entry, rows, entry.url) is None
    assert schema_failure(entry, rows, entry.url) is None
    rows[0]["value"] = "9.0"
    failure = schema_failure(entry, rows, entry.url)
    assert failure is not None
    assert failure.check == "schema_retyped"
    wide = [
        {
            "year": "2015",
            "municipality": english,
            "lbldy": arabic,
            "establishments_number_dd_lmnshat": 9,
            "establishments_lmnshat": 12.5,
            "employees_number_dd_lmshtglwn": 20,
            "employees_lmshtglwn": 40.5,
            "geo_point": {"lat": 9.25, "lon": 1.25},
            "geo_shape": {"geometry": {}, "properties": {}, "type": "Feature"},
        }
        for english, arabic in MUNICIPALITIES
    ]
    failure = count_failure(entry, wide, entry.url)
    assert failure is not None
    assert (failure.check, failure.expected, failure.observed) == (
        "row_count",
        "32..32",
        "8",
    )
    failure = schema_failure(entry, wide, entry.url)
    assert failure is not None
    assert (failure.check, failure.expected) == ("schema_missing", "indicator")


@pytest.mark.parametrize("integral_type", [float, int])
def test_n3_release_rows_equal_literal_base_output(tmp_path, integral_type):
    rows = long_rows()
    for row in rows:
        if row["indicator"].startswith("Number of"):
            row["value"] = integral_type(row["value"])
    result = run_census(rows, tmp_path)
    assert result.rows == BASE_EXPECTED
    # repr also distinguishes Decimal scale and the insertion order of the keys.
    assert repr(result.rows) == repr(BASE_EXPECTED)
    for row, expected in zip(result.rows, BASE_EXPECTED, strict=True):
        assert {k: type(v) for k, v in row.items()} == {
            k: type(v) for k, v in expected.items()
        }


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("indicator", "Unknown", "census_indicator_unknown"),
        ("indicator", "Number of EstablishmentsExtra", "census_indicator_unknown"),
        ("lmw_shr", "عدد المشتغلين", "census_indicator_unknown"),
        ("lmw_shr", "وعدد المنشآت", "census_indicator_unknown"),
        ("indicator", None, "census_indicator_unknown"),
        ("value", 9.5, "measure_not_integral"),
        ("value", -1.0, "measure_negative"),
        ("value", True, "measure_unparsed"),
        ("value", {}, "measure_unparsed"),
        ("value", float("inf"), "measure_unparsed"),
    ],
)
def test_n4_one_bad_input_refuses(tmp_path, field, value, reason):
    rows = long_rows()
    rows[0][field] = value
    with pytest.raises(AdditionError) as caught:
        run_census(rows, tmp_path)
    assert caught.value.name == reason


@pytest.mark.parametrize("count_value", [9.0, None])
def test_n4_duplicate_count_key_refuses(tmp_path, count_value):
    rows = long_rows()
    rows[0]["value"] = count_value
    rows.append(dict(rows[0]))
    with pytest.raises(AdditionError) as caught:
        run_census(rows, tmp_path)
    assert caught.value.name == "duplicate_key"


def test_n4_wide_source_field_refuses(tmp_path):
    rows = long_rows()
    rows[0]["establishments_number_dd_lmnshat"] = rows[0].pop("value")
    with pytest.raises(AdditionError) as caught:
        run_census(rows, tmp_path)
    assert caught.value.name == "unknown_source_field"


def test_n5_missing_employee_is_not_invented(tmp_path):
    rows = long_rows()
    del rows[1]
    result = run_census(rows, tmp_path)
    assert _coverage(result, "missing_measure") == 1
    assert result.rows == tuple(
        row
        for row in BASE_EXPECTED
        if not (
            row["municipality_code"] == "syn_muni_0" and row["indicator"] == "employees"
        )
    )


def test_n5_share_and_geometry_counts_equal_wide_base(tmp_path):
    result = run_census(long_rows(), tmp_path)
    assert _coverage(result, "percent_share_unheld") == 16
    # Captured from base parse of the same invented geometry, one wide row per municipality.
    assert _coverage(result, "geometry_discarded") == 16
    assert _coverage(result, "missing_measure") == 0


@pytest.mark.parametrize("missing", ["null", "absent"])
def test_missing_count_value_is_counted_once(tmp_path, missing):
    rows = long_rows()
    if missing == "null":
        rows[0]["value"] = None
    else:
        del rows[0]["value"]
    result = run_census(rows, tmp_path)
    assert _coverage(result, "missing_measure") == 1
    assert len(result.rows) == 15


def test_uncoded_rows_count_only_count_rows(tmp_path):
    rules = deepcopy(_map())
    rules["geography"][KEY]["name_fields"] = []
    result = run_census(long_rows(), tmp_path, rules)
    assert result.rows == ()
    assert _coverage(result, "missing_measure") == 16


@pytest.mark.parametrize("bad_value", [True, {}, float("inf"), "unreadable"])
def test_share_value_is_validated(tmp_path, bad_value):
    rows = long_rows()
    rows[2]["value"] = bad_value
    with pytest.raises(AdditionError) as caught:
        run_census(rows, tmp_path)
    assert caught.value.name == "measure_unparsed"


@pytest.mark.parametrize(
    "change", ["unknown_key", "wrong_type", "not_list", "empty", "not_mapping"]
)
def test_count_rules_are_closed(tmp_path, change):
    rules = deepcopy(_map())
    if change == "unknown_key":
        rules["census_counts"][0]["unexpected"] = "value"
    elif change == "wrong_type":
        rules["census_counts"][0]["label_ar"] = None
    elif change == "not_list":
        rules["census_counts"] = {}
    elif change == "empty":
        rules["census_counts"] = []
    else:
        rules["census_counts"][0] = None
    with pytest.raises(AdditionError) as caught:
        run_census(long_rows(), tmp_path, rules)
    assert caught.value.name == "field_map_unreadable"


def test_count_representation_preserves_rows_and_scale(tmp_path):
    run_census(long_rows(), tmp_path)
    entry = _entry(CENSUS)
    rules = _map()
    crosswalks = {"frame": tmp_path, "review": REVIEW}

    @settings(deadline=None)
    @given(st.integers(min_value=0, max_value=2**53))
    @example(1500)
    @example(0)
    @example(29269)
    def check(value):
        rows = long_rows()
        rows[0]["value"] = value
        integer = parse_census(entry, rows, RECEIPT, rules, crosswalks)
        rows[0]["value"] = float(value)
        floating = parse_census(entry, rows, RECEIPT, rules, crosswalks)
        assert repr(integer.rows) == repr(floating.rows)
        assert integer.rows[1]["value"] == Decimal(value)
        assert integer.rows[1]["value"].as_tuple().exponent == -4

    check()


@pytest.mark.parametrize("field", ["landing_url", "terms_url"])
@pytest.mark.parametrize("plant", ["removed", "wrong_fixture"])
def test_n5_atlas_approved_field_record_is_required(monkeypatch, field, plant):
    changes = APPROVED_FIELD_CHANGES
    matches = [
        change
        for change in changes
        if (change.row_key, change.field) == ("atlas_complexity", field)
    ]
    assert len(matches) == 1
    target = matches[0]
    if plant == "removed":
        changed = tuple(change for change in changes if change != target)
        reason = "other registry rows differ after restoring approved fields"
    else:
        other = next(change for change in changes if change.row_key == "un_comtrade")
        changed = tuple(
            change._replace(base_fixture=other.base_fixture)
            if change == target
            else change
            for change in changes
        )
        reason = rf"atlas_complexity\.{field}: base fixture sha256 differs"
    monkeypatch.setattr(__name__ + ".APPROVED_FIELD_CHANGES", changed)
    with pytest.raises(AssertionError, match=reason):
        test_n1_registry_exact_long_shape_and_other_rows_unchanged()


@pytest.mark.parametrize("plant", ["removed", "wrong_fixture"])
@pytest.mark.parametrize(
    "row_key",
    [
        LANDMARK,
        LANDMARK_CITATION_UNAVAILABLE,
        LANDMARK_CITATION_UNAVAILABLE_NMOQ,
        EVENT_CALENDAR,
    ],
)
def test_n5_landmark_approved_row_record_is_required(monkeypatch, plant, row_key):
    changes = APPROVED_ROW_CHANGES
    matches = [change for change in changes if change.row_key == row_key]
    assert len(matches) == 1
    target = matches[0]
    if plant == "removed":
        changed = tuple(change for change in changes if change != target)
        reason = "other registry rows differ after restoring approved fields"
    else:
        changed = tuple(
            change._replace(base_fixture="est_census_row_before_long_form.yaml")
            if change == target
            else change
            for change in changes
        )
        reason = rf"{row_key}: base fixture sha256 differs"
    monkeypatch.setattr(__name__ + ".APPROVED_ROW_CHANGES", changed)
    with pytest.raises(AssertionError, match=reason):
        test_n1_registry_exact_long_shape_and_other_rows_unchanged()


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
        match="other registry rows differ after restoring approved fields",
    ):
        test_n1_registry_exact_long_shape_and_other_rows_unchanged()
    assert (
        sum(
            a != b
            for a, b in zip(raw.splitlines(), scratch_text.splitlines(), strict=True)
        )
        == 1
    )
