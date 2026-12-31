"""S2-P81, decision 0107 (proposed): a landmark citation page the publisher no
longer serves is a registered SKIP by one closed word; every other FAIL refuses.

Invented hosts only (``*.invalid``); the transport is a stub, so no request can
leave the machine even when a guard is deleted.
"""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from custodian.tests.test_census_long_form import (
    restore_grid_cell_declaration,
    restore_health_areas_row,
    restore_weekly_property_counts_2026_12_18,
)
from custodian.tests.test_production_adapters import context
from custodian.tests.test_registry_terms_record import (
    GIS_TERMS_KEYS,
    _assert_gis_terms_reading,
)
from custodian.tests.test_s2_t19_registry import (
    PORTAL_DECLARATIONS,
    SECTORAL_BASE_SCHEMA,
    SECTORAL_RESHAPE_KEY,
    TALENT_BASE_SCHEMA,
    TALENT_RESHAPE_KEY,
    TALENT_RESHAPE_NOTE,
)
from hypothesis import example, given
from hypothesis import strategies as st

import landmark_citation_rows as generator
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.fetch import allowlist, page_records, registry
from eii_custodian.publicdata.fetch.build import run_build
from eii_custodian.publicdata.fetch.transport import Response

WORD = "page_not_served"
ROW = (
    "landmark_skyscraperpage_com/"
    "page-a4474c164d99fd530665e2e45c1419e2e7872e9ba8cefe248e372243c595d794"
)
ACQ39_ROW = (
    "landmark_wikiarquitectura/"
    "page-67f4180d60901c86184deefc7fd019ceae2f3cc04e38d6cba6af8e2431462e4a"
)
ACQ39_ABSENCE_NOTE = (
    " ACQ39 observed HTTP 403 on 2026-12-19; this citation is recorded as "
    "unavailable pending an approved publisher refresh."
)
ACQ40_ROW = (
    "landmark_wikiarquitectura/"
    "page-d58c524f37b99a713c1becfa9c6fb1c60621a264d48082a7b0b14934b562efe4"
)
ACQ40_ABSENCE_NOTE = (
    " ACQ40 observed HTTP 403 on 2026-12-20; this citation is recorded as "
    "unavailable pending an approved publisher refresh."
)
# SHA-256 of the canonical JSON of every committed registry row at base
# 1dba941bcf; this row's two changed fields are restored before hashing, and
# only the reviewed per-row byte ceiling added later by S2-P84
# (`stream_max_bytes`, absent at that base) is left out of every row.
BASE_ROWS_SHA256 = "771b96a4afb3ffca7e914ab783663cfd2fca4542ce0b478aaab48b1627e69593"
LATER_REVIEWED_FIELDS = frozenset({"stream_max_bytes"})
# S2-ABSCAV set one catalogue caveat on each skipped row. The pin restores
# those lists to the empty value it was taken against.
ABSENCE_CAVEAT_KEYS = frozenset(
    {
        "accident",
        "places_fsq",
        "weather_openmeteo",
        "bldg_ovt/part-00288",
        "gis_boundaries",
        "gis_municipalities",
        "gis_districts",
        "gis_imagery_history",
        "insurance_tables",
        "events_visit_qatar",
        "events_qncc",
        "suppliers_tawteen",
        "manateq_tariffs",
        "monaqasat_classified",
        "schools_private_directory",
        "satellite_cdse_backup",
        "fc_register",
        ROW,
    }
)
BASE_ROW_COUNT = 891
# The one added row is the centres' row with these fields of its own, among
# them its one skip reason; the centres' note gains one sentence that names it.
HEALTH_AREAS_ROW = "gis_phcc_areas"
_HEALTH_AREAS_URL = "https://services.gisqatar.org.qa/server/rest/services/Vector/PHCC_CATCHMENT_2026_Q/MapServer"
HEALTH_AREAS_FIELDS = {
    "key": HEALTH_AREAS_ROW,
    "source_id": HEALTH_AREAS_ROW,
    "title_en": "PHCC_CATCHMENT_2026_Q",
    "url": _HEALTH_AREAS_URL,
    "landing_url": _HEALTH_AREAS_URL,
    "columns": [
        {"name": "HC_CODE", "type": "string"},
        {"name": "ENAME", "type": "string"},
        {"name": "ANAME", "type": "string"},
        {"name": "NAME", "type": "string"},
        {"name": "HC_REGION", "type": "integer"},
        {"name": "REGION_NAM", "type": "string"},
        {"name": "DIST_KEY", "type": "integer"},
        {"name": "SHAPE", "type": "object"},
    ],
    "skip_reason": "held_with_gis_phcc",
    "basis_note": "Never fetched by itself: its one layer is read with gis_phcc and held in that body, whose receipt covers it (HELD_LAYERS in fetch/registry.py); per-layer declarations in gis_layer_fields.yaml under gis_phcc.",
}
HEALTH_CENTRES_NOTE = "B2: also Vector/PHCC_CATCHMENT_2026_Q/MapServer layer 1; per-layer declarations in gis_layer_fields.yaml."
HEALTH_CENTRES_HELD_NOTE = (
    " That layer is the source gis_phcc_areas; it is held in this body."
)
# S2-T06 venue citation rows are asserted, then left out of the historical hash.
VENUE_ROWS = {
    "showcase_visit_qatar/page-31e08ad6b5dd36afe18f7b632dfcdd666150f8ce46b38f3f2ea13f84803b3bce": {
        "source_id": "showcase_visit_qatar",
        "kind": "public_page",
        "publisher": "Visit Qatar / Qatar Tourism",
        "url": "https://visitqatar.com/intl-en/things-to-do/shopping/malls/place-vendome",
        "terms_url": "https://visitqatar.com/intl-en/legal/terms-and-conditions",
        "terms_words": (
            "reproduce any Content from our Website(s) without our express "
            "written permission,"
        ),
        "terms_read_on": "2026-12-01",
        "licence_basis": "owner_decision",
        "decision_record": "0026",
        "commit_allowed": False,
        "nightly_live_fetch": False,
        "release_tables": [],
        "basis_note": (
            "The publisher's published conditions are recorded as read and "
            "are not an unrestricted licence."
        ),
    },
    "showcase_place_vendome/page-e3d379e46455b0a40eb815bd0ca521530378fbb3de79facd8ddeb8971a7cfd81": {
        "source_id": "showcase_place_vendome",
        "kind": "public_page",
        "publisher": "Place Vendôme / United Developers",
        "url": "https://placevendomeqatar.com/dine/category/restaurants",
        "terms_url": "https://placevendomeqatar.com/terms",
        "terms_words": (
            "The material may not be copied, modified, reproduced, downloaded "
            "or distributed in any way, in whole or in part, without the "
            "express prior written permission of Place Vendôme,"
        ),
        "terms_read_on": "2026-12-01",
        "licence_basis": "owner_decision",
        "decision_record": "0026",
        "commit_allowed": False,
        "nightly_live_fetch": False,
        "release_tables": [],
        "basis_note": (
            "The publisher's published conditions are recorded as read and "
            "are not an unrestricted licence."
        ),
    },
}
# S2-P86 (ruling L-1724 item 1) rewrote the last sentence of the prop_sales
# basis note after this pin was taken. That row's note must equal the reviewed
# text exactly, and its base text is restored before hashing, so no other byte
# of any row may change.
P86_ROW = "prop_sales"
# S2-P92 reviewed the publisher's revised counts; restore only those two fields
# to their base values before hashing, as for S2-P86's reviewed note.
P92_ROW = "trade_logistics/annual-certificates-of-origin-by-type-and-importing-country"
# S3-T12 (train S3-E1) gave the accident row its release table and its NO_DATA
# caveat; both must equal the reviewed values exactly and are restored to the
# base's empty lists before hashing, as for S2-P86 and S2-P92.
S3_T12_ROW = "accident"
S3_T12_FIELDS = {
    "release_tables": ["pub_accident_zone"],
    "caveat_keys": ["accident_source_missing"],
}

# S2-T24 reviewed the first-read counts and basis note; restore only these
# four fields to their base values before hashing, as for S2-P92.
BACI_ROW = "cepii_baci"
BACI_BASIS_NOTE = (
    "Lead publisher-page reading of 2026-11-20, recorded in document 04 "
    "S2-T21 part B terms readings; page SHA-256 "
    "0689cf69a963eb0ca6ef05731482b04898bcef215a90127edeb2a78ff4990c60. The "
    "saved publisher page links Etalab 2.0 to this licence_url: it is the "
    "publisher-link target supplied by the lead. HS 2017, release 202601, "
    "period 2017-2024. Lead byte-range archive reading confirms native "
    "headers, all eleven member names and exact compressed/uncompressed byte "
    "bounds in baci.yaml; inventory evidence SHA-256 "
    "c05558932651ca22915f5fca081f8c5ce30697ffcc845553e15763e84226d49f. Native "
    "row counts are measured by the lead\u2019s first read of 2026-11-29, record "
    "SHA-256 "
    "be0657713c2df2bf083e8a6a8195fe7a4da99b17b148496f12d075b8454b9674. PUB-03 "
    "host admission is this reviewed registry/URL change, not the earlier "
    "page listing. The first read answered the target and country "
    "representation, the missing-quantity token, the decimal limits and the "
    "row accounting, as recorded in baci.yaml; no archive or member checksum "
    "is inferred from the inventory digest. Lead access reading 2026-11-21 at "
    "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37: no "
    "registration, no key, no paid tier; free direct download under Etalab "
    "2.0. Anonymous archive HEAD returned HTTP 200 with no sign-in redirect. "
    "Exact page words: Licence: Etalab 2.0 Download. Earlier P18 metadata "
    "reading (incomplete; superseded by the lead reading for the page and "
    "archive): review/trade_publisher_readings.yaml#cepii_baci."
)
BACI_BASE_BASIS_NOTE = (
    "Lead publisher-page reading of 2026-11-20, recorded in document 04 "
    "S2-T21 part B terms readings; page SHA-256 "
    "0689cf69a963eb0ca6ef05731482b04898bcef215a90127edeb2a78ff4990c60. The "
    "saved publisher page links Etalab 2.0 to this licence_url: it is the "
    "publisher-link target supplied by the lead. HS 2017, release 202601, "
    "period 2017-2024. Lead byte-range archive reading confirms native "
    "headers, all eleven member names and exact compressed/uncompressed byte "
    "bounds in baci.yaml; inventory evidence SHA-256 "
    "c05558932651ca22915f5fca081f8c5ce30697ffcc845553e15763e84226d49f. Native "
    "row counts remain pending and are recorded at first fetch. PUB-03 host "
    "admission is this reviewed registry/URL change, not the earlier page "
    "listing. Fetch remains baci_metadata_unconfirmed: confirmed "
    "target/country representation, missing-quantity tokens, decimal limits "
    "and bounded first-fetch row accounting remain unresolved; no archive or "
    "member checksum is inferred from the inventory digest. Lead access "
    "reading 2026-11-21 at "
    "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37: no "
    "registration, no key, no paid tier; free direct download under Etalab "
    "2.0. Anonymous archive HEAD returned HTTP 200 with no sign-in redirect. "
    "Exact page words: Licence: Etalab 2.0 Download. Earlier P18 metadata "
    "reading (incomplete; superseded by the lead reading for the page and "
    "archive): review/trade_publisher_readings.yaml#cepii_baci."
)
BACI_ROWS = 89_207_221
# S2-GLFILL confirmed cell units and DOI on the 40 file rows of this source
# (its parent row carries neither field); restore both before hashing.
GLFILL_SOURCE = "worldpop_qat_agesex"
P86_BASE_BASIS_NOTE = (
    "Columns are the observed export fields (S2-T08 part B source "
    "review, mismatch 3; "
    "custodian/publicdata/review/s2_t08_source_review.yaml). The shape "
    "pack shows names only: the types of lstkhdm and of the four "
    "numeric fields first declared there await the lead's live run. "
    "Share fields refuse by name until their meaning is confirmed."
)
P86_BASIS_NOTE = (
    "Columns are the observed export fields (S2-T08 part B source "
    "review, mismatch 3; "
    "custodian/publicdata/review/s2_t08_source_review.yaml). The shape "
    "pack shows names only: the types of lstkhdm and of the four "
    "numeric fields first declared there await the lead's live run. "
    "Ruling L-1724 item 1 keeps whole-property deals only; "
    "partial_share_deal and share_fields_inconsistent rows are excluded "
    "and counted per row, never priced; share-field meaning remains "
    "unconfirmed."
)

# S2-PROPPIN: assert the publisher-count reading before restoring historical fields.
PROPERTY_SALES_COUNT_NOTE = (
    "Publisher catalogue reading 2026-12-06: records_count 30527 equals "
    "records total_count 30527; update_frequency WEEKLY; modified "
    "2026-12-06T17:23:35.036000+00:00; catalogue response SHA-256 "
    "22b9405f112a233a891c3314fac8820bf8d32ec2f5cba88029b47478d2bc3abf. "
    "Publisher describes a weekly transaction bulletin; period not "
    "re-measured. The live fetch refusal of 2026-12-07 observed the same "
    "30527 rows."
)
PROPERTY_RESI_COUNT_NOTE = (
    "Publisher catalogue reading 2026-12-06: records_count 1685 equals "
    "records total_count 1685; update_frequency WEEKLY; modified "
    "2026-12-06T17:27:41.453000+00:00; catalogue response SHA-256 "
    "e2fb30085a3c447aa2ec426f86e090f7f7dbbf3e10bf9fd2799e634e69510ff4. "
    "Publisher describes a weekly transaction bulletin; period not "
    "re-measured."
)
# S2-PROPTYPE.b1: assert only the reviewed fields, then restore their base
# values before the historical digest. No historical assertion is removed.
PROPERTY_FIELD_TYPE_REVIEW = {
    "prop_sales": (
        ("price_per_square_meter",),
        P86_BASIS_NOTE + " " + PROPERTY_SALES_COUNT_NOTE,
        "Publisher catalogue field-type reading 2026-12-06T22:52:15Z: price_per_square_meter is declared double, admitted as number; catalogue response SHA-256 22b9405f112a233a891c3314fac8820bf8d32ec2f5cba88029b47478d2bc3abf (review/s2_t08_source_review.yaml, weekly_property_field_type_review).",
    ),
    "prop_resi_units/weekly-residential-units-sales-bulletin": (
        ("area_square_meters", "price_per_square_meter"),
        PROPERTY_RESI_COUNT_NOTE,
        "Publisher catalogue field-type reading 2026-12-06T22:52:29Z: area_square_meters and price_per_square_meter are declared double, admitted as number; catalogue response SHA-256 e2fb30085a3c447aa2ec426f86e090f7f7dbbf3e10bf9fd2799e634e69510ff4 (review/s2_t08_source_review.yaml, weekly_property_field_type_review).",
    ),
}


# S2-PROPPER: the residential bulletin's period_last is re-pinned to the
# observed period of its selected receipt. Assert the reviewed value and note,
# then restore the base values before the historical comparisons.
PROPERTY_RESI_PERIOD_NOTE = (
    "Period re-measured 2026-12-11: period_last is the observed period of the "
    "selected receipt of the live run of 2026-12-07 (payload SHA-256 prefix "
    "44d86eb8e4ae); period_first and the row count agree with that receipt "
    "unchanged."
)


def _restore_talent_reshape(rows):
    matches = [row for row in rows if row["key"] == TALENT_RESHAPE_KEY]
    assert len(matches) == 1
    row = matches[0]
    _, count, schema = PORTAL_DECLARATIONS[row["slug"]]
    assert row["row_count_min"] == row["row_count_max"] == count
    assert row["columns"] == [
        {"name": name, "type": kind}
        for name, kind in (field.split(":") for field in schema.split())
    ]
    assert row["basis_note"] == TALENT_RESHAPE_NOTE
    row.update(
        columns=[
            {"name": name, "type": kind}
            for name, kind in (field.split(":") for field in TALENT_BASE_SCHEMA.split())
        ],
        row_count_min=635,
        row_count_max=635,
        basis_note="School years with a slash.",
    )


def _restore_manufacturing_reshape(rows):
    for key, approved in (
        (
            "mfg_industry/manufacture-of-chemicals-and-chemical-products",
            "f41c6384549607949616ab02d87ee2c49b3dcee12842a9e731db26d7b1cffd50",
        ),
        (
            "mfg_industry/manufacture-of-electrical-equipment",
            "135bf426c9d90254012adb462dc16c7816f9369cfb1eeb09814d7b9f819c1f99",
        ),
        (
            "mfg_industry/manufacture-of-basic-pharmaceutical-products-and-pharmaceutical-preparations",
            "6dfbfcfb0e5a84c383165031afa87a2b7929ac9231c250f0c68e9b444f3cea24",
        ),
        (
            "mfg_industry/manufacture-of-fabricated-metal-products-except-machinery-and-equipment",
            "899f27031fe95966e47b43c7c8a2ffa263175631a071b7965889e19ea48f3530",
        ),
        (
            "mfg_industry/manufacture-of-other-non-metallic-mineral-products",
            "d671a6a5a4e998d6a4053bafb536da3fb65530d9c1c093c2686686ef0e15cbc0",
        ),
    ):
        matches = [row for row in rows if row["key"] == key]
        assert len(matches) == 1
        assert _canonical_rows(matches) == approved, f"{key}: approved row differs"
        row = matches[0]
        row.update(
            columns=[
                {"name": "year", "type": "string"},
                {"name": "license_type", "type": "string"},
                {"name": "no_of_firms", "type": "integer"},
                {"name": "investment_qar_mil", "type": "number"},
                {"name": "no_of_labour", "type": "integer"},
            ],
            row_count_min=14,
            row_count_max=14,
        )
        del row["basis_note"]


def _restore_sectoral_reshape(rows):
    matches = [row for row in rows if row["key"] == SECTORAL_RESHAPE_KEY]
    assert len(matches) == 1
    row = matches[0]
    _, count, schema = PORTAL_DECLARATIONS[row["slug"]]
    assert row["row_count_min"] == row["row_count_max"] == count
    assert row["columns"] == [
        {"name": name, "type": kind}
        for name, kind in (field.split(":") for field in schema.split())
    ]
    assert sha256(row["basis_note"].encode()).hexdigest() == (
        "2460802c673ef7f302ae800ad6b581a3dda2cfeab38d5d9acd57a3dbf4949322"
    )
    base_fields = SECTORAL_BASE_SCHEMA.split()
    row.update(
        columns=[
            {"name": name, "type": kind}
            for name, kind in (field.split(":") for field in base_fields)
        ],
        row_count_min=2,
        row_count_max=2,
        basis_note=(
            "Period rule year_text: every exported year value is "
            "four-digit text (S2-T08 part B source review, mismatch 2; "
            "custodian/publicdata/review/s2_t08_source_review.yaml)."
        ),
    )


def _restore_property_resi_period(rows):
    matches = [
        row
        for row in rows
        if row["key"] == "prop_resi_units/weekly-residential-units-sales-bulletin"
    ]
    assert len(matches) == 1
    row = matches[0]
    assert row["period_first"] == "2025-08-24"
    assert row["period_last"] == "2026-11-26"
    suffix = " " + PROPERTY_RESI_PERIOD_NOTE
    assert row["basis_note"].endswith(suffix)
    row["period_last"] = "2025-12-31"
    row["basis_note"] = row["basis_note"].removesuffix(suffix)


def _restore_property_field_types(rows):
    for key, (fields, base_note, type_note) in PROPERTY_FIELD_TYPE_REVIEW.items():
        matches = [row for row in rows if row["key"] == key]
        assert len(matches) == 1
        row = matches[0]
        assert row["basis_note"] == base_note + " " + type_note
        for field in fields:
            columns = [col for col in row["columns"] if col["name"] == field]
            assert columns == [{"name": field, "type": "number"}]
            columns[0]["type"] = "integer"
        row["basis_note"] = base_note


# S2-CWEB (decision 0076, reviewed in S2-CWEB.rv) added one caveat key to the
# company-web row after this pin was taken. That row's caveat keys must equal
# the reviewed value exactly, and the base value is restored before hashing,
# as for S2-P86 and S2-P92, so no other byte of any row may change.
CWEB_ROW = "company_web"
CWEB_CAVEAT_KEYS = ["company_web_lead_shell_only"]
# S2-OUTFIX D2 reviewed these two places verification lineage declarations.
PLACES_LINEAGE_KEYS = frozenset({"places_ovt", "places_ovt/part-00014"})
BASE_BASIS_NOTE = (
    "Document 04 S2-P53 landmark hand-list placement and citation snapshots; "
    "decision 0093 item 3. Publisher's restriction recorded as a record; "
    "no reuse permission inferred."
)


# L-2326: exact licence fills; restore only their formerly empty ids.
RCPTDRIFT_LICENCES = {
    **dict.fromkeys(
        "gis_municipalities gis_districts "
        "gis_address gis_boundaries gis_context gis_imagery_history gis_land_price "
        "gis_landmarks gis_locator gis_parcels gis_phcc gis_poi_comm gis_rail "
        "gis_zoning tenders_pub un_comtrade satellite_cdse_backup".split(),
        "not_stated",
    ),
    "price_ext/producer-price-index-ppi": "CC-BY-4.0",
}


# S2-T26REG: restore the reviewed trade reconciliation states before hashing.
TRADE_RECONCILIATION_KEYS = (
    "cepii_baci",
    "cepii_gravity",
    "atlas_complexity",
    "un_comtrade",
)

# The two Atlas publisher dictionary readings are appended to the atlas_complexity
# basis note and stripped exactly before the historical rows are hashed.
ATLAS_ROW = "atlas_complexity"
ATLAS_DICTIONARY_NOTE = (
    " https://dataverse.harvard.edu/api/access/datafile/13685113 body SHA-256 "
    "c8cbf90b676b3f9417d265751dde6f8e8c7f698f56ca521f038e5ebd91a331a1. Exact words: "
    "Product code using HS 1992 Augmented version of UN M49 codes. Augmented version of "
    "ISO 3166-1 alpha-3 codes. Augmented version of UN M49 codes. Values correspond to "
    "identical countries as country ID field. Product IDs are valid only within their "
    "classification. The same product IDs are used in different classifications to refer "
    "to different products. Export value in current USD Import value in current USD "
    "https://dataverse.harvard.edu/api/access/datafile/13438091 body SHA-256 "
    "3116dbe1bd202c8d57132174de26e52a454393b0af1a5ca3fcfc2381cc9363b9. Exact words: "
    "Product code using HS 1992 Augmented version of UN M49 codes. Augmented version of "
    "ISO 3166-1 alpha-3 codes."
    " https://dataverse.harvard.edu/api/access/datafile/13809180 body SHA-256 e855d6bd3790234bf66cb20b5de0fec179e58d19623a77d652f9e53ac2216ddc. Exact words: country_id,country_iso3_code,country_name,country_name_short,in_rankings,former_country 634,QAT,Qatar,Qatar,True,False"
)

# S2-T25 box 1 (L-3905 item 2 step c): the reading of 2026-12-05 is appended after the
# dictionary readings and stripped exactly before them.
ATLAS_READING_NOTE = (
    " S2-T25 reading of 2026-12-05"
    " (review/trade_publisher_readings.yaml#atlas_complexity): source version"
    " 18 of doi:10.7910/DVN/T4CHWJ, the stated period 1995 to 2023 with a"
    " narrower year selection, and the integer type of year, export_value and"
    " import_value are read; the configured Qatar key, the column mappings,"
    " the native finished-measure schema and the publisher mapping remain"
    " unverified; row bounds are lead_counted on 2026-12-04 and do not enter"
    " the registry row-count bounds. Exact words: year,integer,Year of record,"
    " export_value,integer,Export value in current USD,"
    " import_value,integer,Import value in current USD,"
    " https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:10.7910/DVN/T4CHWJ"
    " body SHA-256"
    " cec0177bfcf6786606f866f050e7b3b06a124d8d27dc7a0e157b85df230b2b4f. Exact"
    ' words: "versionNumber":18 "versionMinorNumber":0'
    ' "releaseTime":"2026-04-22T16:48:45Z" Coverages starts in 1995'
    ' "timePeriodCoveredStart":{"typeName":"timePeriodCoveredStart","multiple":false,"typeClass":"primitive","value":"1995-01-01"}'
    ' "timePeriodCoveredEnd":{"typeName":"timePeriodCoveredEnd","multiple":false,"typeClass":"primitive","value":"2023-12-31"}'
    " https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:10.7910/DVN/3BAL1O"
    " body SHA-256"
    " 8a58567006d483dac907607bf839c77ec893c3e3db01f43b25e4dafe82b346d7. Exact"
    ' words: "versionNumber":12 "versionMinorNumber":0'
    ' "releaseTime":"2026-05-04T18:04:13Z"'
)

# The Comtrade table reading is appended to its basis note and stripped
# exactly before the historical rows are hashed.
COMTRADE_TABLE_READING_NOTE = (
    " Table reading 2026-12-07 (a cell-and-header parse; the policy of this row is "
    "unchanged by it): the Data API per-call cells bind to the account types Basic "
    "Individual, Premium Individual and Premium Institutional, and the 500-record preview "
    "line to Public. https://uncomtrade.org/docs/subscriptions/ body SHA-256 "
    "b43a313f94d9b2c99d3e15184340910824c7e7f12a767a6bbb62d656f1823403. Exact words: max "
    "100K records per call max of 250k records per call Limited to 500 records and 1 "
    "single period and product per call"
)

# S2-T29 box 11: assert the reviewed accident activation before restoring its base row.
ACCIDENT_ROW = "accident"
ACCIDENT_REVIEWED = {"skip_reason": "", "caveat_keys": []}

# S2-T25: assert the reviewed Gravity activation before restoring its base row.
# The historical digest continues to cover every other registry field.
GRAV_ROW = "cepii_gravity"
GRAV_REVIEWED = {
    "skip_reason": "",
    "url": "https://www.cepii.fr/DATA_DOWNLOAD/gravity/data/Gravity_csv_V202211.zip",
    "fetch_host": "www.cepii.fr",
    "extension": "zip",
    "row_count_min": 4699296,
    "row_count_max": 4699296,
    "period_first": "1948",
    "period_last": "2021",
    "columns": [
        {"name": "year", "type": "integer"},
        {"name": "country_id_o", "type": "string"},
        {"name": "country_id_d", "type": "string"},
        {"name": "distw_harmonic", "type": "number"},
        {"name": "contig", "type": "integer"},
        {"name": "comlang_off", "type": "integer"},
        {"name": "col_dep_ever", "type": "integer"},
        {"name": "gdp_o", "type": "number"},
        {"name": "gdp_d", "type": "number"},
        {"name": "fta_wto", "type": "integer"},
    ],
    "basis_note": "Counts measured by the lead first read of 2026-11-29 (record SHA-256 "
    "cd5757fcd0c797837680bc0ec8a0421d1f8fd8a9beb4784070be64ff344aec2f); units "
    "and columns from the publisher documentation (SHA-256 "
    "98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53). "
    "S2-P35 lead access reading 2026-11-21; "
    "review/trade_publisher_readings.yaml#cepii_gravity. "
    "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8 body "
    "SHA-256 "
    "7d9a401b1714f633fecc8bf35b66bb81f9bd1ade15ee3d5ea8d1747cf87da6e6. Exact "
    'words: Scroll down to the "Archives" section to download legacy '
    "versions. Licence: Etalab 2.0 Download. Version 202211. no registration, "
    "no key, no paid tier; free direct download under Etalab 2.0. Anonymous "
    "HEAD of Gravity_csv_V202211.zip returned HTTP 200 with no sign-in "
    "redirect. Document 04's former presentation.asp URL returned HTTP 404. "
    "https://www.cepii.fr/DATA_DOWNLOAD/gravity/doc/Gravity_documentation.pdf "
    "body SHA-256 98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53. "
    "Exact words: in the first revision of the SITC product nomenclature which combines "
    "a country's alphabetic ISO3 code with a number identifying potential territorial "
    "transformations of the country associates each country_id with the corresponding "
    "ISO3 country codes population-weighted average distance between the most populated "
    "cities of each country, harmonic mean, in km, bilateral All final distance measures "
    "are rounded to the nearest km. GDP (current thousands US$) gdp: GDP, in current "
    "thousands US$ (source WDI / Barbieri), unilateral current thousands US$ when either "
    "the destination or the origin country do not exist, variables are set to missing, "
    "and dummy variables allow to easily identify these observations Some countries are "
    "missing from Geodist and therefore have missing values for the corresponding "
    "variables. Activation remains unconfirmed for the HS revision (an absence; no "
    "publisher sentence states one), the Qatar row (observed in the lead's shell, not a "
    "publisher sentence), the missing-cell token (the publisher does not name one), "
    "schema, rows, members, year selection, digits and exact bounds; no fetch "
    "host is admitted.",
}
GRAV_BASE = {
    "skip_reason": "gravity_metadata_unconfirmed",
    "url": "",
    "fetch_host": "",
    "extension": "bin",
    "row_count_min": None,
    "row_count_max": None,
    "period_first": "",
    "period_last": "",
    "columns": [],
    "basis_note": "S2-P35 lead access reading 2026-11-21; "
    "review/trade_publisher_readings.yaml#cepii_gravity. "
    "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8 body "
    "SHA-256 "
    "7d9a401b1714f633fecc8bf35b66bb81f9bd1ade15ee3d5ea8d1747cf87da6e6. Exact "
    'words: Scroll down to the "Archives" section to download legacy '
    "versions. Licence: Etalab 2.0 Download. Version 202211. no registration, "
    "no key, no paid tier; free direct download under Etalab 2.0. Anonymous "
    "HEAD of Gravity_csv_V202211.zip returned HTTP 200 with no sign-in "
    "redirect. Document 04's former presentation.asp URL returned HTTP 404. "
    "Activation remains unconfirmed for country keys, units, coverage, "
    "schema, rows, members, year selection, digits and exact bounds; no fetch "
    "host is admitted.",
}


def _invented(monkeypatch, skip_reason=""):
    output = generator.generate(
        {
            "publishers": [
                {
                    "publisher": "SYN Publisher",
                    "terms_url": None,
                    "terms_words": "SYN all rights reserved",
                    "checked_on": "2026-11-24",
                    "note": "SYN reading only",
                }
            ],
            "landmarks": [
                {
                    "page_url": "https://syn.example.invalid/one",
                    "publisher": "SYN Publisher",
                }
            ],
        }
    )
    monkeypatch.setattr(
        allowlist, "ALLOWED_HOSTS", allowlist.ALLOWED_HOSTS | set(output["hosts"])
    )
    row = dict(output["sources"][0], skip_reason=skip_reason)
    declaration = output["declarations"][row["key"]]
    monkeypatch.setattr(
        page_records,
        "load_declaration",
        lambda key, *_args: declaration if key == row["key"] else pytest.fail(key),
    )
    return row


def _build(tmp_path: Path, entry: registry.Entry):
    cache = tmp_path / "data" / "public_cache"
    cache.mkdir(parents=True)
    seen: list[str] = []

    def transport(url: str) -> Response:
        seen.append(url)
        assert url.startswith("https://syn.example.invalid/")
        return Response(url, b"<p>SYN not found</p>", (), status=404)

    # The fetch seam that assembly's fetch_archive calls.
    outcome = run_build(
        (entry,),
        transport,
        cache,
        lambda: "2026-11-24T04:00:00Z",
        lambda _s: None,
        _fetch_only=True,
    )
    return outcome, seen


def _assembly(tmp_path: Path, outcome):
    build = context(tmp_path / "assembly")
    build.fetcher = lambda: outcome
    return build


def test_row_with_the_word_parses_and_is_reported_skip(tmp_path, monkeypatch):
    entry = registry._entry(_invented(monkeypatch, WORD))
    assert entry.skip_reason == WORD
    outcome, seen = _build(tmp_path, entry)
    assert seen == []
    assert outcome.failure is None
    assert outcome.lines == (f"SKIP {entry.key} {WORD}",)
    build = _assembly(tmp_path, outcome)
    build.fetch_archive()
    assert build.lines == [f"SKIP {entry.key} {WORD}"]
    assert (tmp_path / "assembly/assembly/fetch_archive.json").is_file()


def test_same_404_without_the_word_fails_and_refuses_assembly(tmp_path, monkeypatch):
    entry = registry._entry(_invented(monkeypatch))
    assert entry.skip_reason == ""
    outcome, seen = _build(tmp_path, entry)
    assert seen == [entry.url]
    assert outcome.failure is not None
    assert outcome.failure.check == "http_status"
    assert outcome.lines[-1].startswith(f"FAIL {entry.key} ")
    assert "http_status" in outcome.lines[-1]
    build = _assembly(tmp_path, outcome)
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        build.fetch_archive()


@given(st.text(min_size=1, max_size=40).filter(lambda word: word != WORD))
@example("page_not_served ")
@example("Page_not_served")
@example("page_not_served;page_not_served")
@example("publisher_or_schema_unconfirmed")
@example("schema_unconfirmed")
@example("page_gone")
def test_unknown_word_on_a_citation_row_is_refused(word):
    with pytest.MonkeyPatch.context() as monkeypatch:
        row = _invented(monkeypatch)
        assert registry._entry(row).skip_reason == ""
        row["skip_reason"] = word
        with pytest.raises(
            registry.RegistryError,
            match=r"^(citation_skip_reason|skip_reason names a licence or terms)$",
        ):
            registry._entry(row)


def test_closed_set_holds_exactly_one_word():
    assert registry.CITATION_SKIP_REASONS == frozenset({WORD})
    assert WORD not in registry.TECHNICAL_SKIP_REASONS


def _canonical_rows(rows) -> str:
    return sha256(
        json.dumps(rows, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def _glfill_confirmed(row) -> bool:
    return (
        row["source_id"] == GLFILL_SOURCE
        and row.get("cell_units") == "people_per_cell"
        and row.get("doi_confirmed") is True
    )


PORTAL_REVIEWED_FIELDS = {
    "lic_cancelled": {
        "columns": [
            {"name": "municipality", "type": "string"},
            {"name": "year", "type": "string"},
            {"name": "month", "type": "integer"},
            {"name": "lbldy", "type": "string"},
            {"name": "business_activity_code", "type": "string"},
            {"name": "sm_lnsht_ltjry", "type": "string"},
            {"name": "number_of_canceled_certificates", "type": "integer"},
        ]
    },
    "lic_issued": {
        "columns": [
            {"name": "municipality", "type": "string"},
            {"name": "year", "type": "string"},
            {"name": "month", "type": "integer"},
            {"name": "lbldy", "type": "string"},
            {"name": "business_activity_code", "type": "string"},
            {"name": "sm_lnsht_ltjry", "type": "string"},
            {"name": "number_of_issued_certificates", "type": "integer"},
        ]
    },
    "mfg_industry/manufacture-of-coke-and-refined-petroleum-products": {
        "row_count_min": 42,
        "row_count_max": 42,
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "nw_ltrkhys", "type": "string"},
            {"name": "indicator", "type": "string"},
            {"name": "lbyn", "type": "string"},
            {"name": "value", "type": "number"},
        ],
    },
    "mfg_industry/manufacture-of-leather-and-related-products": {
        "row_count_min": 42,
        "row_count_max": 42,
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "nw_ltrkhys", "type": "string"},
            {"name": "indicator", "type": "string"},
            {"name": "lbyn", "type": "string"},
            {"name": "value", "type": "number"},
        ],
    },
    "mfg_industry/manufacture-of-machinery-and-equipment-nec": {
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "nw_ltrkhys", "type": "string"},
            {"name": "number_of_firms", "type": "integer"},
            {"name": "investment_million_qatari_riyals", "type": "number"},
            {"name": "number_of_labour", "type": "integer"},
        ]
    },
    "mfg_industry/manufacture-of-manufacture-of-wood-and-of-products-of-wood-and-cork-except-furniture-manufacture": {
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "nw_ltrkhys", "type": "string"},
            {"name": "number_of_firms", "type": "integer"},
            {"name": "investment_million_qatari_riyals", "type": "number"},
            {"name": "number_of_labour", "type": "integer"},
            {"name": "value_of_production_million_qatari_riyals", "type": "number"},
        ]
    },
    "mfg_industry/manufacture-of-paper-and-paper-products": {
        "row_count_min": 42,
        "row_count_max": 42,
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "nw_ltrkhys", "type": "string"},
            {"name": "indicator", "type": "string"},
            {"name": "lbyn", "type": "string"},
            {"name": "value", "type": "integer"},
        ],
    },
    "pop_muni_age_sex/males-population-by-municipality-and-age-groups-december-2020": {
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "fy_t_l_mr_blsnwt", "type": "string"},
            {"name": "age_groups_in_years", "type": "string"},
            {"name": "lbldy", "type": "string"},
            {"name": "municipality", "type": "string"},
            {"name": "value", "type": "number"},
        ],
        "period_field": "sit=row;form=year_text;field=year",
    },
}

PORTAL_BASE_FIELDS = {
    "lic_cancelled": {
        "columns": [
            {"name": "sn_llg", "type": "string"},
            {"name": "shhr_llg", "type": "integer"},
            {"name": "lbldy", "type": "string"},
            {"name": "rmz_lnsht_ltjry", "type": "string"},
            {"name": "sm_lnsht_ltjry", "type": "string"},
            {"name": "dd_lrkhs_lmlg", "type": "integer"},
        ]
    },
    "lic_issued": {
        "columns": [
            {"name": "sn_lsdr", "type": "integer"},
            {"name": "shhr_lsdr", "type": "integer"},
            {"name": "lbldy", "type": "string"},
            {"name": "rmz_lnsht_ltjry", "type": "string"},
            {"name": "sm_lnsht_ltjry", "type": "string"},
            {"name": "dd_lrkhs_lsdr", "type": "integer"},
        ]
    },
    "mfg_industry/manufacture-of-coke-and-refined-petroleum-products": {
        "row_count_min": 14,
        "row_count_max": 14,
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "no_of_firms", "type": "integer"},
            {"name": "investment_qar_mil", "type": "number"},
            {"name": "no_of_labour", "type": "integer"},
        ],
    },
    "mfg_industry/manufacture-of-leather-and-related-products": {
        "row_count_min": 14,
        "row_count_max": 14,
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "no_of_firms", "type": "integer"},
            {"name": "investment_qar_mil", "type": "number"},
            {"name": "no_of_labour", "type": "integer"},
        ],
    },
    "mfg_industry/manufacture-of-machinery-and-equipment-nec": {
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "no_of_firms", "type": "integer"},
            {"name": "investment_qar_mil", "type": "number"},
            {"name": "no_of_labour", "type": "integer"},
        ]
    },
    "mfg_industry/manufacture-of-manufacture-of-wood-and-of-products-of-wood-and-cork-except-furniture-manufacture": {
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "no_of_firms", "type": "integer"},
            {"name": "investment_qar_mil", "type": "number"},
            {"name": "no_of_labour", "type": "integer"},
        ]
    },
    "mfg_industry/manufacture-of-paper-and-paper-products": {
        "row_count_min": 14,
        "row_count_max": 14,
        "columns": [
            {"name": "year", "type": "string"},
            {"name": "license_type", "type": "string"},
            {"name": "no_of_firms", "type": "integer"},
            {"name": "investment_qar_mil", "type": "number"},
            {"name": "no_of_labour", "type": "integer"},
        ],
    },
    "pop_muni_age_sex/males-population-by-municipality-and-age-groups-december-2020": {
        "columns": [
            {"name": "years", "type": "string"},
            {"name": "fy_t_l_mr_blsnwt", "type": "string"},
            {"name": "age_groups_in_years", "type": "string"},
            {"name": "lbldy", "type": "string"},
            {"name": "municipality", "type": "string"},
            {"name": "value", "type": "number"},
        ],
        "period_field": "sit=row;form=year_text;field=years",
    },
}


T26_REVIEWED_FIELDS = {
    "wb_wdi": {
        "landing_url": "https://datatopics.worldbank.org/world-development-indicators/release-note/nov-2026.html",
        "basis_note": 'S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#wb_wdi. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). https://databank.worldbank.org/source/world-development-indicators body SHA-256 2f2b0be5f75bf1fe36fb15c60abba03c330e3cbf0452075b9193ac450a9376fd. Exact words: World Development Indicators | DataBank https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators body SHA-256 421b331f7faab68162209d65b3725dc13dbcbe017cf0c3f3c9b373653b18caa5. Exact words: Metadata last updated on Nov 18, 2026 Version : 132 (Latest) Creative Commons Attribution 4.0 https://www.worldbank.org/ext/en/legal/terms-conditions/datasets body SHA-256 bf7646ed7077968b0652c8ab2a7b91893275ab282dc9a2b769bd85d21b6ce828. Exact words: Unless specifically labeled otherwise, these Datasets are provided to you under a Creative Commons Attribution 4.0 International License (CC BY 4.0), with the additional terms below. Some datasets and indicators are provided by third parties, and may not be redistributed or reused without the consent of the original data provider, or may be subject to terms and conditions that are different from those described above. Qatar country page returned HTTP 403. Country key, selected indicators/history, status boundaries, units and native schema remain unverified. Catalog metadata version does not establish selected data vintage, raw row counts or download byte bounds. S2-T26 publisher readings, read 2026-12-04; https://api.worldbank.org/v2/sources/2?format=json body SHA-256 7196c4bf58e63a75c4576fef063b0fd96cba99c118f9c112dadc4afbbd2a0476. Exact words: "lastupdated":"2026-11-11","name":"World Development Indicators","code":"WDI" https://api.worldbank.org/v2/sources/2/indicators?format=json&per_page=1 body SHA-256 cfffd017de18f737f6fcb25b9a871b27e609b19508f323726ce1d3b0c1c4a6a6. Exact words: "per_page":"1","total":1498 https://api.worldbank.org/v2/country/QAT?format=json body SHA-256 cf824d96a396cd8c76f5a1dc1c20211ad26104a48e23d6dff9e5cea5794a9fc0. Exact words: "id":"QAT","iso2Code":"QA","name":"Qatar" https://api.worldbank.org/v2/sources/2/concepts?format=json body SHA-256 fd5e02ceb61666467ad28cb6559314ee502ed17d848396edd0ae860bf6fb9661. Exact words: "concept":[{"id":"Country","value":"Country"},{"id":"Series","value":"Series"},{"id":"Time","value":"Time"}] https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators body SHA-256 06dfa1dbb32c6538cae394a2388da788edba29d46aa041871411d484a7158c4c. Exact words: Version : 132 (Latest) Metadata last updated on Nov 18, 2026 "url":"https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip","ext_url":null,"website_url":null,"distribution_description":null,"distribution_format":"zip","distribution_size":"282495540","is_directory":false,"is_large_dataset":null,"file_name":"WDI_CSV_2026_11_11.zip"',
        "url": "https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip",
        "fetch_host": "datacatalogfiles.worldbank.org",
    },
    "unctad_fdi": {
        "basis_note": 'S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#unctad_fdi. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). https://unctadstat.unctad.org/EN/ body SHA-256 5cbb1dd81b736354559d55dcf168f58c76609a1dbd737df2ee1bc17b86c3d6d3. Exact words: All statistical indicators compiled by the Statistics Service according to common rules, ensuring comparability between the various datasets. https://unctadstat.unctad.org/EN/About.html body SHA-256 8b2dd2e2778a670f62b0b4b21535bac3f1e2d759e6a358c511c3d076d6ee74fb. Exact words: All materials provided on this website are copyrighted under the Creative Commons Attribution 3.0 IGO license. All data and metadata provided on the UNCTAD Data Hub may be copied freely, duplicated and further distributed provided that United Nations Trade and Development Data Hub is cited as the source. https://unctadstat.unctad.org/EN/FAQ.html body SHA-256 926a1fd94a5aa8980de3913f4656b28a91d6e5fc259ce9f103097f00578596a4. Exact words: Access to data is free and there is no registration required. FDI inflows and outflows comprise capital provided (either directly or through other related enterprises) by a foreign direct investor to a FDI enterprise, or capital received by a foreign direct investor from a FDI enterprise. Selected FDI dataset/version, Qatar key, years, units, historical/estimate/forecast flags, schema and row/byte bounds remain unverified. Portal-level free access and licence statements do not establish selected FDI coverage. The indicators-explained page describes concentration and CPI, not the selected FDI metadata. S2-T26 publisher readings, read 2026-12-04; https://unctadstat.unctad.org/datacentre/config/config.js body SHA-256 fff9cd936711f7f24b19e4b1a320af1e35c5aa8c2410eb0d80375a026e06411c. Exact words: STATS_API: "https://unctadstat-api.unctad.org"',
    },
    "imf_weo": {
        "basis_note": "S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#imf_weo. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). Dataset and database documentation pages returned HTTP 403; no challenge was bypassed. Identity remains a lead; vintage, Qatar coverage, historical/forecast boundaries, terms, tier, schema and bounds remain unverified. S2-T26 publisher readings, read 2026-12-04; https://data.imf.org/en/datasets/IMF.RES:WEO body SHA-256 ac6ad4419488cf5e9a65468b1570dedb297b81a4e93333c8909286633c5f3760. Exact words: October 2026 World Economic Outlook. Data are available from 1980 to the present, and projections for most data series are provided for the next five years.",
    },
    "ilostat_qat": {
        "basis_note": 'S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#ilostat_qat. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). Dataset and concepts pages returned HTTP 403. The original page redirects to an unreviewed host and was not followed. Qatar coverage, identity, source-native indicators, vintage, terms, tier, schema and bounds remain unverified; unavailable without substitution. S2-T26 publisher readings, read 2026-12-04; https://rplumber.ilo.org/metadata/toc/ref_area?lang=en&format=.csv body SHA-256 4d951f11bb0e67e41ded90221a8dd7c9be3c304c8c527035bc40ff973f55975d. Exact words: "QAT_A","QAT","Qatar","A","Annual",1986,2030,"30/11/2026 07:10:16",102823,102876,200, https://rplumber.ilo.org/openapi.json body SHA-256 7333df6f0920a9cef495af5685e8ec2eb9043b48b0d63b3e41c72c8f3c14bce7. Exact words: "title": "ILOSTAT API" "version": "1.1.0" https://www.ilo.org/rights-and-permissions body SHA-256 2b080e12cbe55eeb03700c0f19676f4079a78ca48bc6c40e58f11dcac2f510ed. Exact words: As of 3 May 2023, databases and datasets together with the accompanying referential metadata are covered by the Creative Commons CC BY 4.0 licence. S2-T26 licence fields, carried 2026-12-04 from the rights-and-permissions reading above: terms address, terms words and reading date of that page; licence CC-BY-4.0 on portal terms. Publisher identity, the selected Qatar series, vintage, tier, schema and bounds remain unverified; no URL, byte ceiling or fetch host is recorded; the hold above stands, without substitution.',
        "terms_url": "https://www.ilo.org/rights-and-permissions",
        "terms_words": "As of 3 May 2023, databases and datasets together with the accompanying referential metadata are covered by the Creative Commons CC BY 4.0 licence.",
        "terms_read_on": "2026-12-04",
        "licence_id": "CC-BY-4.0",
        "licence_basis": "portal_terms",
        "decision_record": "",
    },
}


T26_BASE_FIELDS = {
    "wb_wdi": {
        "landing_url": "https://data.worldbank.org/",
        "basis_note": "S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#wb_wdi. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). https://databank.worldbank.org/source/world-development-indicators body SHA-256 2f2b0be5f75bf1fe36fb15c60abba03c330e3cbf0452075b9193ac450a9376fd. Exact words: World Development Indicators | DataBank https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators body SHA-256 421b331f7faab68162209d65b3725dc13dbcbe017cf0c3f3c9b373653b18caa5. Exact words: Metadata last updated on Nov 18, 2026 Version : 132 (Latest) Creative Commons Attribution 4.0 https://www.worldbank.org/ext/en/legal/terms-conditions/datasets body SHA-256 bf7646ed7077968b0652c8ab2a7b91893275ab282dc9a2b769bd85d21b6ce828. Exact words: Unless specifically labeled otherwise, these Datasets are provided to you under a Creative Commons Attribution 4.0 International License (CC BY 4.0), with the additional terms below. Some datasets and indicators are provided by third parties, and may not be redistributed or reused without the consent of the original data provider, or may be subject to terms and conditions that are different from those described above. Qatar country page returned HTTP 403. Country key, selected indicators/history, status boundaries, units and native schema remain unverified. Catalog metadata version does not establish selected data vintage, raw row counts or download byte bounds.",
        "url": "",
        "fetch_host": "",
    },
    "unctad_fdi": {
        "basis_note": "S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#unctad_fdi. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). https://unctadstat.unctad.org/EN/ body SHA-256 5cbb1dd81b736354559d55dcf168f58c76609a1dbd737df2ee1bc17b86c3d6d3. Exact words: All statistical indicators compiled by the Statistics Service according to common rules, ensuring comparability between the various datasets. https://unctadstat.unctad.org/EN/About.html body SHA-256 8b2dd2e2778a670f62b0b4b21535bac3f1e2d759e6a358c511c3d076d6ee74fb. Exact words: All materials provided on this website are copyrighted under the Creative Commons Attribution 3.0 IGO license. All data and metadata provided on the UNCTAD Data Hub may be copied freely, duplicated and further distributed provided that United Nations Trade and Development Data Hub is cited as the source. https://unctadstat.unctad.org/EN/FAQ.html body SHA-256 926a1fd94a5aa8980de3913f4656b28a91d6e5fc259ce9f103097f00578596a4. Exact words: Access to data is free and there is no registration required. FDI inflows and outflows comprise capital provided (either directly or through other related enterprises) by a foreign direct investor to a FDI enterprise, or capital received by a foreign direct investor from a FDI enterprise. Selected FDI dataset/version, Qatar key, years, units, historical/estimate/forecast flags, schema and row/byte bounds remain unverified. Portal-level free access and licence statements do not establish selected FDI coverage. The indicators-explained page describes concentration and CPI, not the selected FDI metadata.",
    },
    "imf_weo": {
        "basis_note": "S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#imf_weo. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). Dataset and database documentation pages returned HTTP 403; no challenge was bypassed. Identity remains a lead; vintage, Qatar coverage, historical/forecast boundaries, terms, tier, schema and bounds remain unverified.",
    },
    "ilostat_qat": {
        "basis_note": "S2-P18, read 2026-11-20; review/trade_publisher_readings.yaml#ilostat_qat. Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059). Dataset and concepts pages returned HTTP 403. The original page redirects to an unreviewed host and was not followed. Qatar coverage, identity, source-native indicators, vintage, terms, tier, schema and bounds remain unverified; unavailable without substitution.",
        "terms_url": "",
        "terms_words": "terms to be read",
        "terms_read_on": "2026-11-16",
        "licence_id": "unconfirmed",
        "licence_basis": "owner_decision",
        "decision_record": "0026",
    },
}


def test_only_this_row_changes_and_only_by_the_word_and_its_note():
    rows = registry.read_yaml(registry.registry_path())["sources"]
    calendar = next(row for row in rows if row["key"] == "events_visit_qatar")
    assert calendar["release_tables"] == ["pub_dated_event"]
    calendar["release_tables"] = []
    census_people = next(row for row in rows if row["key"] == "census_hh_type_2020")
    assert census_people["release_tables"] == ["pub_census_night_people"]
    census_people["release_tables"] = []
    assert calendar["skip_reason"] == "event_copy_unselected"
    assert calendar["caveat_keys"] == ["event_list_not_complete"]
    # Decision 0255 changes only this calendar's absence reason and caveat.
    # ABSENCE_CAVEAT_KEYS already restores its caveat for the historical pin.
    calendar["skip_reason"] = "acquisition_bound_unconfirmed"
    acq39 = next(row for row in rows if row["key"] == ACQ39_ROW)
    assert acq39["skip_reason"] == WORD
    assert acq39["caveat_keys"] == ["citation_page_not_served"]
    assert acq39["basis_note"].endswith(ACQ39_ABSENCE_NOTE)
    acq39.update(
        skip_reason="",
        caveat_keys=[],
        basis_note=acq39["basis_note"].removesuffix(ACQ39_ABSENCE_NOTE),
    )
    acq40 = next(row for row in rows if row["key"] == ACQ40_ROW)
    assert acq40["skip_reason"] == WORD
    assert acq40["caveat_keys"] == ["citation_page_not_served"]
    assert acq40["basis_note"].endswith(ACQ40_ABSENCE_NOTE)
    acq40.update(
        skip_reason="",
        caveat_keys=[],
        basis_note=acq40["basis_note"].removesuffix(ACQ40_ABSENCE_NOTE),
    )
    # Decision 0168 adds only this absence caveat; preserve the historical pin.
    deferred = next(
        row
        for row in rows
        if row["source_id"] == "landmark_nabk_mast_climber_rental_qatar"
    )
    assert deferred["caveat_keys"] == ["citation_page_not_served"]
    deferred["caveat_keys"] = []
    # S2-T26WDI.b5: assert the reviewed pending declarations, then restore
    # only these fields before the existing historical comparisons.
    wdi = next(row for row in rows if row["key"] == "wb_wdi")
    wdi_reviewed = {
        "columns": [
            {"name": "Country Code", "type": "string"},
            {"name": "Indicator Code", "type": "string"},
            {"name": "year_column", "type": "string"},
            {"name": "year_cell", "type": "string"},
        ],
        "row_count_min": 26_298_888,
        "row_count_max": 26_298_888,
        "period_first": "1960",
        "period_last": "2025",
        "basis_note": T26_REVIEWED_FIELDS["wb_wdi"]["basis_note"].replace(
            "Metadata readings only; activation remains unconfirmed for missing technical metadata, never for pending terms (decision 0059).",
            "Update 2026-12-05 (S2-T26WDI.b5): The page and body-hash pair is recorded in benchmarks.yaml; the registry columns, row bounds and period ends align with that policy. The policy stays unconfirmed and benchmark_metadata_unconfirmed is kept while access-tier gap G8 is open (decision 0159 item 2); a later round confirms it after that reading, followed by the ordinary build receipt. Box 1 stays unticked (L-4061). Pending terms never block activation (decision 0059). Earlier metadata readings follow.",
        ),
    }
    assert {field: wdi[field] for field in wdi_reviewed} == wdi_reviewed
    wdi.update(
        columns=[],
        row_count_min=None,
        row_count_max=None,
        period_first="",
        period_last="",
        basis_note=T26_REVIEWED_FIELDS["wb_wdi"]["basis_note"],
    )
    found = set()
    for row in rows:
        if row["key"] in T26_REVIEWED_FIELDS:
            expected = T26_REVIEWED_FIELDS[row["key"]]
            assert {field: row[field] for field in expected} == expected
            row.update(T26_BASE_FIELDS[row["key"]])
            found.add(row["key"])
    assert found == set(T26_REVIEWED_FIELDS)
    for row in rows:
        if row["key"] in PORTAL_REVIEWED_FIELDS:
            expected = PORTAL_REVIEWED_FIELDS[row["key"]]
            assert {field: row[field] for field in expected} == expected
            row.update(PORTAL_BASE_FIELDS[row["key"]])
    from custodian.tests.test_gis_case_round_trip import NEW_METADATA, expected_new_row

    # The service areas of the health centres are a row of their own that is
    # held in the body of the centres. Assert the exact reviewed row and the
    # centres' note, then restore the historical rows.
    restore_health_areas_row(rows)
    venues = [row for row in rows if row["key"] in VENUE_ROWS]
    assert {row["key"] for row in venues} == set(VENUE_ROWS)
    for row in venues:
        expected = VENUE_ROWS[row["key"]]
        assert {name: row[name] for name in expected} == expected
    rows = [row for row in rows if row["key"] not in VENUE_ROWS]
    reviewed_keys = {
        "ref_min_wage": "ref_min_wage/page-e55d859e6a853b4ec03e59cb29c1488c405a1e9135cf291071913c5ac2dbf07b",
        "ref_wps_report": "ref_wps_report/page-4c51b616dd041abab71583d3393df30a315ca6ed56232057c30ecaf1530bb934",
        "ref_expansion_method": "ref_expansion_method/page-a7bebae20a50d5e8fdaf58a1db92fdf7bec961072d79e3a6353126bd2a16aee0",
        "ref_gov_hours": "ref_gov_hours/page-ccec9450f1b0308227755624ffd54694e1fe61fe415508ce11ae108e2119313c",
        "ref_friday_closure": "ref_friday_closure/page-e7412618a505931667a29fe7735b9ac5bab0361baa8c06865098ef3109245b30",
        "ref_transit_hours": "ref_transit_hours/page-9bb139edbacc251b3a08d8220c51f9fa4c43579479a19e52acdb7ba37be5c4cf",
        "ref_summer_work": "ref_summer_work/page-382f965bf4a670f0ab2cddb32e78c051782792f8e6cdc1f858e4760f8bb95c60",
        "ref_truck_hours": "ref_truck_hours/page-98f0f474f623ab429bb788b8c4380b07f93ae2c92e7b88e50c8834f57168de84",
        "ref_ramadan_public_hours": "ref_ramadan_public_hours/page-26dc931718b6750f613b767542e9b86795f1944606c73785cb1d030ff021a69b",
        "ref_ramadan_private_hours": "ref_ramadan_private_hours/page-c1562d1efbe6969605aa6c2bd4a85057e01362aedaacf72286a41228f73653d5",
        "ref_ramadan_transit_hours": "ref_ramadan_transit_hours/page-ab423654562390b2a37f1e71009ec34a8ba9fb7da409da3d69f42d20ad70ff28",
        "ref_traffic_index": "ref_traffic_index/page-baa9e1c87ab9b2292ff7f85d03fcaebd7895d71a4c57ec30f754fefbc85d0973",
    }
    sibling_keys = set(reviewed_keys.values())
    assert (
        "ref_transit_hours/page-"
        "9c0656c784344b752f4509db8af1c18e2753f7291b104bfcacabd13f3279141d"
        not in sibling_keys
    )
    assert set(reviewed_keys) == set(registry.CITATION_PARENTS)
    assert len(sibling_keys) == 12
    for key in registry.CITATION_PARENTS:
        assert (
            registry.citation_sibling(key, registry.load_registry()).key
            == reviewed_keys[key]
        )
        parent = next(row for row in rows if row["key"] == key)
        sibling = next(
            row
            for row in rows
            if row["key"] in sibling_keys and row["source_id"] == key
        )
        expected = dict(parent)
        expected.update(
            key=reviewed_keys[key],
            kind="https_file" if parent["url"].endswith(".pdf") else "public_page",
            extension="pdf" if parent["url"].endswith(".pdf") else "html",
            fetch_host=urlsplit(parent["url"]).hostname,
            title_en=parent["title_en"] + ", citation snapshot",
            release_tables=[],
            columns=[],
            caveat_keys=[],
            commit_allowed=False,
            refetch={
                "value": "none",
                "reason": "frequency_unconfirmed",
                "evidence": "Document 04 S2-T27 reference citation snapshots; decision 0064 item 24",
            },
            basis_note="Document 04 S2-T27 reference citation snapshots; decision 0064 item 24.",
            period_first="",
            period_last="",
            period_field="",
        )
        assert sibling == expected
    assert len(rows) == BASE_ROW_COUNT + len(NEW_METADATA) + 12
    boundaries = next(row for row in rows if row["key"] == "gis_boundaries")
    for key in NEW_METADATA:
        assert [row for row in rows if row["key"] == key] == [
            expected_new_row(boundaries, key)
        ]
    locator = [row for row in rows if row["key"] == "gis_locator"]
    assert len(locator) == 1
    assert locator[0]["kind"] == "https_file"
    locator[0]["kind"] = "citation_only"
    assert (
        locator[0]["url"]
        == "https://services.gisqatar.org.qa/server/rest/services/Vector/QARS_Custom_Locator/GeocodeServer?f=json"
    )
    locator[0]["url"] = locator[0]["url"].removesuffix("?f=json")
    matches = [row for row in rows if row["key"] == ROW]
    assert len(matches) == 1
    row = matches[0]
    assert row["skip_reason"] == WORD
    assert row["basis_note"].startswith(BASE_BASIS_NOTE + " ")
    assert "2026-11-24" in row["basis_note"]
    assert "0107" in row["basis_note"]
    # S2-PORTALSHAPE.b2: exact reviewed shapes, then restore historical fields.
    phcc = next(
        row
        for row in rows
        if row["key"] == "visits_phcc/phcc-patient-visits-by-health-center-and-region"
    )
    assert phcc["columns"] == [
        {"name": "year", "type": "string"},
        {"name": "region", "type": "string"},
        {"name": "lmntq", "type": "string"},
        {"name": "health_center_code", "type": "string"},
        {"name": "health_center", "type": "string"},
        {"name": "lmrkz_lshy", "type": "string"},
        {"name": "number_of_patient_visits", "type": "integer"},
    ]
    assert (
        phcc["basis_note"]
        == "Publisher long-form reading: data_processed 2026-12-07T11:08:07.692000+00:00; catalogue retrieved 2026-12-07T13:38:07Z, response SHA-256 7db7c811a546679ac993e44c7924150a90f54b8f59dcf214c8238cff36bb8528; export retrieved 2026-12-07T13:34:53Z, response SHA-256 1b49c4ad13dd4ea661bc1a476ad59ab59d3f30bfdd323c4a037cdee9ac2f6d6e; 175 rows, one per centre and year (review/s2_t08_source_review.yaml, phcc_visits_long_form_review)."
    )
    assert phcc["period_field"] == "sit=row;form=year_text;field=year"
    assert (phcc["row_count_min"], phcc["row_count_max"]) == (175, 175)
    phcc.update(
        period_field="sit=columns;form=year_header", row_count_min=35, row_count_max=35
    )
    phcc["columns"] = [
        {"name": "region", "type": "string"},
        {"name": "health_center_name", "type": "string"},
        {"name": "2020", "type": "number"},
        {"name": "2021", "type": "number"},
        {"name": "2022", "type": "number"},
        {"name": "2023", "type": "number"},
        {"name": "2024", "type": "number"},
    ]
    del phcc["basis_note"]
    compensation = next(
        row
        for row in rows
        if row["key"]
        == "comp_nat_act/number-of-employees-and-compensation-of-employees-by-nationality-and-main-economic-activity"
    )
    assert compensation["columns"] == [
        {"name": "year", "type": "string"},
        {"name": "activity_code", "type": "string"},
        {"name": "main_economic_activity", "type": "string"},
        {"name": "main_economic_activity_ar", "type": "string"},
        {"name": "economic_activity", "type": "string"},
        {"name": "economic_activity_ar", "type": "string"},
        {"name": "labor_indicator", "type": "string"},
        {"name": "labor_indicator_ar", "type": "string"},
        {"name": "nationality", "type": "string"},
        {"name": "nationality_ar", "type": "string"},
        {"name": "value", "type": "integer"},
    ]
    assert (
        compensation["basis_note"]
        == "Publisher renamed-field reading: code is now activity_code; data_processed 2026-12-07T12:39:31.891000+00:00; catalogue retrieved 2026-12-07T13:41:10Z, response SHA-256 53e90bb21b7738c18be9cb044f6d4b0a30d34760d13fc827315666308b5d4f2d; export retrieved 2026-12-07T13:41:11Z, response SHA-256 1d59f412f5c15ccaa5e3d8dc48e7f930d5f2d15af0a47e8c0f7fd1b50a058589; 72 rows (review/s2_t08_source_review.yaml, comp_nat_act_activity_code_review)."
    )
    compensation["columns"] = [
        {"name": "year", "type": "string"},
        {"name": "main_economic_activity", "type": "string"},
        {"name": "main_economic_activity_ar", "type": "string"},
        {"name": "economic_activity", "type": "string"},
        {"name": "economic_activity_ar", "type": "string"},
        {"name": "labor_indicator", "type": "string"},
        {"name": "labor_indicator_ar", "type": "string"},
        {"name": "nationality", "type": "string"},
        {"name": "nationality_ar", "type": "string"},
        {"name": "code", "type": "string"},
        {"name": "value", "type": "integer"},
    ]
    del compensation["basis_note"]
    # S2-CENSUSLONG.b2: exact reviewed shape, then restore historical fields.
    census = next(
        row
        for row in rows
        if row["key"]
        == "est_census_2015_muni/distribution-of-business-establishments-and-employees-by-municipalities-according-to-census-2015"
    )
    assert census["columns"] == [
        {"name": "year", "type": "string"},
        {"name": "municipality", "type": "string"},
        {"name": "lbldy", "type": "string"},
        {"name": "geo_point", "type": "object"},
        {"name": "geo_shape", "type": "object"},
        {"name": "indicator", "type": "string"},
        {"name": "lmw_shr", "type": "string"},
        {"name": "value", "type": "number"},
    ]
    assert (census["row_count_min"], census["row_count_max"]) == (32, 32)
    assert (
        census["basis_note"]
        == "Publisher long-form reading: data_processed 2026-12-06T21:18:38.488000+00:00; catalogue retrieved 2026-12-07T01:55:03Z, response SHA-256 4133547b9d1eca5263f745759b2b816d1d9b98885b3826e8e18df540f908f8d5; export retrieved 2026-12-07T02:02:05Z, response SHA-256 91c30f9d5cdfbd77ba390fdd6d72053560b3a926aa2298c9c1ac1d0875e7d6d4; 32 rows, one per municipality and bilingual indicator pair (review/s2_t08_source_review.yaml, municipal_census_long_form_review)."
    )
    census.update(
        columns=[
            {"name": "year", "type": "string"},
            {"name": "municipality", "type": "string"},
            {"name": "lbldy", "type": "string"},
            {"name": "establishments_number_dd_lmnshat", "type": "integer"},
            {"name": "establishments_lmnshat", "type": "number"},
            {"name": "employees_number_dd_lmshtglwn", "type": "integer"},
            {"name": "employees_lmshtglwn", "type": "number"},
            {"name": "geo_point", "type": "object"},
            {"name": "geo_shape", "type": "object"},
        ],
        row_count_min=8,
        row_count_max=8,
    )
    del census["basis_note"]
    # S2L2-ESTCENSUS.b1: exact reviewed shape, then restore historical fields.
    national = next(row for row in rows if row["key"] == "est_census")
    assert national["columns"] == [
        {"name": "year", "type": "string"},
        {"name": "economic_activity", "type": "string"},
        {"name": "economic_activity_ar", "type": "string"},
        {"name": "indicator", "type": "string"},
        {"name": "lmw_shr", "type": "string"},
        {"name": "value", "type": "number"},
    ]
    assert (national["row_count_min"], national["row_count_max"]) == (None, None)
    assert (
        national["basis_note"]
        == "Publisher long-form reading: data_processed 2026-12-07T17:11:55.736Z; catalogue retrieved 2026-12-08T05:13:23Z, response SHA-256 cc837707cc5e5324840a5d5235ca6a40e2aaa23e505f0e209b19315627866721; export retrieved 2026-12-08T05:13:23Z, response SHA-256 d7e01de47d1d334c9031b0eabc1466e174f0f7fff4f4d9bf84513fd0288bea55; 85 rows, one per activity and bilingual indicator pair and year (review/s2_t08_source_review.yaml, est_census_long_form_review)."
    )
    national.update(
        columns=[
            {"name": "economic_activity", "type": "string"},
            {"name": "economic_activity_ar", "type": "string"},
            {"name": "census_2020", "type": "integer"},
            {"name": "percent_census_2020", "type": "number"},
            {"name": "census_2010_2010", "type": "integer"},
            {"name": "percent_census_2010", "type": "number"},
            {"name": "percent_change", "type": "number"},
        ]
    )
    del national["basis_note"]
    # Keep the historical digest: only the exact reviewed pins and notes move.
    _restore_talent_reshape(rows)
    _restore_manufacturing_reshape(rows)
    _restore_sectoral_reshape(rows)
    restore_weekly_property_counts_2026_12_18(rows)
    restore_grid_cell_declaration(rows)
    _restore_property_resi_period(rows)
    _restore_property_field_types(rows)
    property_sales = next(item for item in rows if item["key"] == "prop_sales")
    assert property_sales["row_count_min"] == 30527
    assert property_sales["row_count_max"] == 30527
    assert (
        property_sales["basis_note"] == P86_BASIS_NOTE + " " + PROPERTY_SALES_COUNT_NOTE
    )
    property_sales.update(
        row_count_min=26719, row_count_max=26719, basis_note=P86_BASIS_NOTE
    )
    property_resi = next(
        item
        for item in rows
        if item["key"] == "prop_resi_units/weekly-residential-units-sales-bulletin"
    )
    assert property_resi["row_count_min"] == 1685
    assert property_resi["row_count_max"] == 1685
    assert property_resi["basis_note"] == PROPERTY_RESI_COUNT_NOTE
    property_resi.update(row_count_min=570, row_count_max=570)
    del property_resi["basis_note"]
    p86 = [row for row in rows if row["key"] == P86_ROW]
    assert len(p86) == 1
    assert p86[0]["basis_note"] == P86_BASIS_NOTE
    p92 = [row for row in rows if row["key"] == P92_ROW]
    assert len(p92) == 1
    assert p92[0]["row_count_min"] == 1142
    assert p92[0]["row_count_max"] == 1142
    baci = [row for row in rows if row["key"] == BACI_ROW]
    assert len(baci) == 1
    assert baci[0]["skip_reason"] == ""
    assert baci[0]["row_count_min"] == BACI_ROWS
    assert baci[0]["row_count_max"] == BACI_ROWS
    assert baci[0]["basis_note"] == BACI_BASIS_NOTE
    cweb = [row for row in rows if row["key"] == CWEB_ROW]
    assert len(cweb) == 1
    assert cweb[0]["caveat_keys"] == CWEB_CAVEAT_KEYS
    rows22b_columns = {
        "sec_hr_comp_occ": [
            {"name": "year", "type": "string"},
            {"name": "type_of_compensation", "type": "string"},
            {"name": "nw_lt_wyd", "type": "string"},
            {"name": "occupation", "type": "string"},
            {"name": "lmhn", "type": "string"},
            {"name": "compensation_of_employees_value_in_1_000_qr", "type": "integer"},
        ],
        "util_water": [
            {"name": "year", "type": "string"},
            {"name": "zone_number", "type": "string"},
            {"name": "value", "type": "integer"},
        ],
        "hotel_segment": [
            {"name": "segment", "type": "string"},
            {"name": "date", "type": "string"},
            {"name": "supply", "type": "integer"},
            {"name": "demand", "type": "integer"},
            {"name": "occupancy_rate", "type": "number"},
            {"name": "average_daily_rate", "type": "number"},
            {"name": "revenue_per_available_room", "type": "number"},
            {"name": "sample_properties", "type": "integer"},
            {"name": "sample_rooms", "type": "integer"},
            {"name": "census_properties", "type": "integer"},
            {"name": "census_rooms", "type": "integer"},
        ],
    }
    for key, columns in rows22b_columns.items():
        matches = [row for row in rows if row["key"] == key]
        assert len(matches) == 1
        assert matches[0]["columns"] == columns
        matches[0]["columns"] = []
    for key in PLACES_LINEAGE_KEYS:
        places = [row for row in rows if row["key"] == key]
        assert len(places) == 1
        assert places[0]["release_tables"] == ["pub_place", "pub_place_verification"]
        places[0]["release_tables"] = ["pub_place"]
    # S2-LICREC: check reviewed values before restoring only these base fields.
    _assert_gis_terms_reading(rows)
    for key, licence in RCPTDRIFT_LICENCES.items():
        matches = [item for item in rows if item["key"] == key]
        assert len(matches) == 1
        assert matches[0]["licence_id"] == licence
        matches[0]["licence_id"] = ""
    rows = [
        row
        for row in rows
        if row["key"] not in NEW_METADATA and row["key"] not in sibling_keys
    ]
    # S2-T27PGFIX.b1: exact reviewed parent URLs, then historical restoration.
    citation_moves = {
        "ref_summer_work": (
            "https://thepeninsulaqatar.com/article/31/05/2026/regulated-outdoor-summer-working-hours-come-into-force-on-june-1-in-qatar",
            "https://www.thepeninsulaqatar.com/article/31/05/2026/regulated-outdoor-summer-working-hours-come-into-force-on-june-1-in-qatar",
        ),
        "ref_ramadan_public_hours": (
            "https://qna.org.qa/en/news/news-details?id=qatar-sets-reduced-working-hours-for-public-sector-during-ramadan&date=16/02/2026",
            "https://qna.org.qa/en/News-Area/News/2026-2/16/qatar-sets-reduced-working-hours-for-public-sector-during-ramadan",
        ),
    }
    for key, (reviewed_url, base_url) in citation_moves.items():
        parent = next(row for row in rows if row["key"] == key)
        assert parent["url"] == reviewed_url
        assert parent["landing_url"] == reviewed_url
        parent.update(url=base_url, landing_url=base_url)
    assert len(rows) == BASE_ROW_COUNT
    gravity = [row for row in rows if row["key"] == GRAV_ROW]
    assert len(gravity) == 1
    for field, value in GRAV_REVIEWED.items():
        assert gravity[0][field] == value
    gravity[0].update(GRAV_BASE)
    accident = [row for row in rows if row["key"] == ACCIDENT_ROW]
    assert len(accident) == 1
    for field, value in ACCIDENT_REVIEWED.items():
        assert accident[0][field] == value
    accident[0]["skip_reason"] = "partition_byte_bound_unconfirmed"
    from custodian.tests.test_gis_boundaries_registered import COLUMNS

    boundaries = next(row for row in rows if row["key"] == "gis_boundaries")
    reviewed = {
        "title_en": "ZonesA",
        "nightly_live_fetch": True,
        "caveat_keys": [],
        "columns": [{"name": name, "type": kind} for name, kind in COLUMNS],
        "skip_reason": "",
        "layer": 0,
        "basis_note": "Zone boundary polygons; 15 of 19 published fields kept from the service metadata read on 2026-12-01 without sign-in; EMP_NUM, GFCODE, GLOBALID and the service row id OBJECTID left out.",
    }
    assert {key: boundaries[key] for key in reviewed} == reviewed
    boundaries.update(
        title_en="gis_boundaries",
        nightly_live_fetch=False,
        caveat_keys=["gis_schema_unconfirmed"],
        columns=[],
        skip_reason="schema_unconfirmed",
    )
    del boundaries["layer"]
    del boundaries["basis_note"]
    rows = [
        dict(
            item,
            terms_url="",
            terms_words="terms to be read",
            terms_read_on="2026-11-15",
        )
        if item["key"] in GIS_TERMS_KEYS
        else item
        for item in rows
    ]
    assert sum(_glfill_confirmed(row) for row in rows) == 40
    geob = [row for row in rows if row["key"] == "bnd_geob"]
    assert len(geob) == 1
    assert geob[0]["release_tables"] == []
    geob[0]["release_tables"] = ["zone"]
    for key in TRADE_RECONCILIATION_KEYS:
        matches = [item for item in rows if item["key"] == key]
        assert len(matches) == 1, key
        assert matches[0]["reconciliation"] == "none", key
        matches[0]["reconciliation"] = "open"
    atlas = [item for item in rows if item["key"] == ATLAS_ROW]
    assert len(atlas) == 1
    # S2-T25ATLASACT.b4: check activation, then restore the historical fields.
    atlas_reviewed = {
        "landing_url": "https://atlas.hks.harvard.edu/data-downloads/",
        "terms_url": "https://atlas.hks.harvard.edu/data-downloads/",
        "skip_reason": "",
        "url": "https://dataverse.harvard.edu/api/access/datafile/13685115",
        "fetch_host": "dataverse.harvard.edu",
        "period_first": "1995",
        "period_last": "2023",
        "columns": [
            {"name": "country_iso3_code", "type": "string"},
            {"name": "product_hs92_code", "type": "string"},
            {"name": "year", "type": "integer"},
            {"name": "export_value", "type": "integer"},
            {"name": "import_value", "type": "integer"},
        ],
    }
    assert {field: atlas[0][field] for field in atlas_reviewed} == atlas_reviewed
    atlas_activation = (
        "Registry row activated under decision 0064 item 22; "
        "publisher_mapping stays pending."
    )
    assert atlas[0]["basis_note"].count(atlas_activation) == 1
    atlas[0].update(
        landing_url="https://atlas.hks.harvard.edu/data-downloads",
        terms_url="https://atlas.hks.harvard.edu/data-downloads",
        skip_reason="atlas_metadata_unconfirmed",
        url="",
        fetch_host="",
        period_first="",
        period_last="",
        columns=[],
        basis_note=atlas[0]["basis_note"].replace(
            atlas_activation,
            "Metadata readings only; activation remains unconfirmed for missing technical metadata.",
        ),
    )
    assert atlas[0]["basis_note"].endswith(ATLAS_READING_NOTE)
    atlas[0]["basis_note"] = atlas[0]["basis_note"][: -len(ATLAS_READING_NOTE)]
    assert atlas[0]["basis_note"].endswith(ATLAS_DICTIONARY_NOTE)
    atlas[0]["basis_note"] = atlas[0]["basis_note"][: -len(ATLAS_DICTIONARY_NOTE)]
    comtrade = [item for item in rows if item["key"] == "un_comtrade"]
    assert len(comtrade) == 1
    assert comtrade[0]["basis_note"].endswith(COMTRADE_TABLE_READING_NOTE)
    comtrade[0]["basis_note"] = comtrade[0]["basis_note"][
        : -len(COMTRADE_TABLE_READING_NOTE)
    ]
    transit = next(row for row in rows if row["key"] == "ref_transit_hours")
    transit_www = (
        "https://www.qatar-tribune.com/article/156642/front/"
        "metro-tram-service-hours-extended-from-january-1"
    )
    transit_bare = (
        "https://qatar-tribune.com/article/156642/front/"
        "metro-tram-service-hours-extended-from-january-1"
    )
    assert transit["url"] == transit_www
    assert transit["landing_url"] == transit_www
    # S2-T21G1: check the reviewed business-register reading, then restore
    # only those fields so the historical row digest is unchanged.
    biz = [item for item in rows if item["key"] == "biz_register"]
    assert len(biz) == 1
    biz_reviewed = {
        "publisher": (
            "Ministry of Commerce and Industry (Qatar Business Map, "
            "https://businessmap.moci.gov.qa/)"
        ),
        "landing_url": "https://businessmap.moci.gov.qa/",
        "terms_words": "Ministry of Commerce and Industry © 2026. All rights are reserved.",
        "terms_read_on": "2026-12-05",
        "basis_note": (
            "owner_decision under decision 0026 (personal, local use). "
            "no separate terms page published. Real use would need the "
            "publisher's written permission, so document 17 lists this source "
            "under PUB-12. This reading does not attest the endpoint of the "
            "historical capture or which terms applied on its date."
        ),
    }
    assert {field: biz[0][field] for field in biz_reviewed} == biz_reviewed
    biz[0].update(
        publisher="Lead receipt required for public business register publisher",
        landing_url="",
        terms_words="terms to be read",
        terms_read_on="pending",
        basis_note=(
            "Decision 0026; personal local use. Attribution and terms as read "
            "come from the lead's key-scoped file receipt."
        ),
    )
    t12 = [row for row in rows if row["key"] == S3_T12_ROW]
    assert len(t12) == 1
    # The committed accident row stays the activated registry row. The pending
    # shape is checked on an invented copy and is not written back.
    pending = dict(t12[0])
    pending.update(S3_T12_FIELDS)
    assert {field: pending[field] for field in S3_T12_FIELDS} == S3_T12_FIELDS
    restored = [
        {
            field: value
            for field, value in (
                dict(
                    item,
                    skip_reason="",
                    basis_note=BASE_BASIS_NOTE,
                    caveat_keys=[],
                )
                if item["key"] == ROW
                else dict(item, basis_note=P86_BASE_BASIS_NOTE)
                if item["key"] == P86_ROW
                else dict(item, row_count_min=1162, row_count_max=1162)
                if item["key"] == P92_ROW
                else dict(
                    item,
                    skip_reason="baci_metadata_unconfirmed",
                    row_count_min=None,
                    row_count_max=None,
                    basis_note=BACI_BASE_BASIS_NOTE,
                )
                if item["key"] == BACI_ROW
                else dict(item, release_tables=[], caveat_keys=[])
                if item["key"] == S3_T12_ROW
                else dict(item, caveat_keys=[])
                if item["key"] == CWEB_ROW or item["key"] in ABSENCE_CAVEAT_KEYS
                else dict(item, cell_units="unconfirmed", doi_confirmed=False)
                if _glfill_confirmed(item)
                else dict(item, url=transit_bare, landing_url=transit_bare)
                if item["key"] == "ref_transit_hours"
                else item
            ).items()
            if field not in LATER_REVIEWED_FIELDS
        }
        for item in rows
    ]
    assert _canonical_rows(restored) == BASE_ROWS_SHA256
    entries = registry.load_registry()
    # The twelve citation siblings and the one row of the health service areas.
    assert len(entries) == BASE_ROW_COUNT + len(NEW_METADATA) + len(VENUE_ROWS) + 12 + 1
    assert [entry.key for entry in entries].count(HEALTH_AREAS_ROW) == 1
    assert {entry.key for entry in entries if entry.key in VENUE_ROWS} == set(
        VENUE_ROWS
    )
    landmark = [e for e in entries if e.source_id.startswith("landmark_")]
    assert [e.key for e in landmark if e.skip_reason] == [ROW, ACQ39_ROW, ACQ40_ROW]


def test_committed_row_is_reported_skip_without_a_request(tmp_path):
    committed = next(e for e in registry.load_registry() if e.key == ROW)
    # Invented address: a deleted skip guard can never reach the real host.
    entry = replace(
        committed,
        url="https://syn.example.invalid/one",
        landing_url="https://syn.example.invalid/one",
        terms_url="",
    )

    def transport(url: str) -> Response:
        raise AssertionError("no request for a registered skip")

    cache = tmp_path / "data" / "public_cache"
    cache.mkdir(parents=True)
    outcome = run_build(
        (entry,),
        transport,
        cache,
        lambda: "2026-11-24T04:00:00Z",
        lambda _s: None,
        _fetch_only=True,
    )
    assert outcome.failure is None
    assert outcome.lines == (f"SKIP {ROW} {WORD}",)


def test_retained_snapshot_of_a_skipped_page_refuses_its_height(tmp_path, monkeypatch):
    """S2-P81.rv1 finding 1: a valid snapshot kept from an earlier build cannot
    carry a height once the cited page's registry row is skipped."""
    from custodian.tests.test_publicdata_heights import _cited_page

    from eii_custodian.publicdata.heights import landmarks
    from eii_custodian.publicdata.heights.model import HeightError

    cache, row, _digest, rows, verify = _cited_page(tmp_path, monkeypatch)
    verify()  # positive control: the unskipped row and its snapshot verify
    skipped = replace(row, skip_reason=WORD)
    monkeypatch.setattr(landmarks, "_registry_by_url", lambda: {row.url: skipped})
    with pytest.raises(HeightError) as error:
        landmarks.verify_landmark_receipts(cache, rows)
    assert (error.value.name, error.value.detail) == (
        "landmark_heights_citation",
        "registry_skipped",
    )
