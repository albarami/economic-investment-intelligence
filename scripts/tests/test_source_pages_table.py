"""Decision 0304. Check every publisher page against the source list."""

import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[2]
PAGES = ROOT / "product/src/eii_product/api/source_pages.json"
REGISTRY = ROOT / "custodian/publicdata/sources.yaml"
# Closed release families, independent of the product table.
FAMILIES = set(
    """
accident active_nat_occ_act active_sex_age_act atlas_complexity awards_owner_scrape
bank_credit_act bldg_3dglobfp bldg_gba bldg_ovt bldg_wsf3d bnd_district_2020 bnd_geob bnd_hdx
bnd_muni_2025 bnd_zone_2020 census_2020_workbook census_district_pop census_hh_type_2020
census_zone_hh census_zone_lab census_zone_occ census_zone_sector cepii_baci cepii_gravity
cls_isic4 comp_nat_act completions_ext coverage_ext cpi_group cus_imp_2019 cus_imp_2025
dcool_capacity est_census est_census_2015_muni est_size_act fdi_projects fdi_stats gis_address
gis_boundaries gis_context gis_districts gis_land_price gis_landmarks gis_locator
gis_municipalities gis_parcels gis_phcc gis_poi_comm gis_rail gis_zoning hotel_ext
hotel_segment hotels_muni investqa_pages jobseekers landmark_business_destinations
landmark_dezzzme landmark_fifa landmark_megatalls landmark_qatar_museums
landmark_scraperbase_com landmark_stadiumdb_com landmark_the_national
landmark_the_skyscraper_center_council_on_vertical_urbanism landmark_visit_qatar
landmark_werner_sobek_ag landmark_wikipedia lf_muni_sex lic_active lic_cancelled lic_issued
mfg_industry ntl_blackmarble permits_muni places_fsq places_ovt pop_muni pop_muni_age
pop_muni_age_sex price_ext prop_resi_units prop_sales ref_expansion_method ref_friday_closure
ref_gov_hours ref_min_wage ref_ramadan_private_hours ref_ramadan_public_hours
ref_ramadan_transit_hours ref_summer_work ref_traffic_index ref_transit_hours ref_truck_hours
ref_wps_report roads_osm sec_hr_comp_occ sec_hr_goods sec_hr_ind sec_hr_serv sec_hr_size
showcase_place_vendome showcase_visit_qatar students_muni survey_ext talent_ext trade_ext
trade_logistics trade_wr transit_monthly util_elec util_water utilities_ext verified_places
visitors_markets visits_museum visits_phcc wage_act wage_bands_priv wage_occ wage_sector
weather_openmeteo work_hours_act worldpop_qat_2020 worldpop_qat_agesex zone_population
""".split()
)
SERVICE_HOSTS = {"services.gisqatar.org.qa", "services7.arcgis.com"}
# Item 6. Address to reason, after the lead's separate opening check.
EXCEPTIONS: dict[str, str] = {
    "https://data.source.coop/fused/fsq-os-places/": (
        "opened on 2027-01-01: a listing of files, no page to read"
    ),
}


# These query parameters identify readable catalogue or news pages.
PAGE_PARAMETERS = {
    ("www.cepii.fr", "/CEPII/en/bdd_modele/bdd_modele_item.asp"): {"id"},
    ("hub.worldpop.org", "/geodata/listing"): {"id"},
    ("qna.org.qa", "/en/news/news-details"): {"id", "date"},
}
SERVICES = {"mapserver", "featureserver", "geocodeserver"}


def _page(address: str) -> str | None:
    page = urlsplit(address)
    if page.scheme != "https" or not page.hostname or address in EXCEPTIONS:
        return None
    path = unquote(page.path).lower().rstrip("/")
    if path.endswith((".json", ".csv", ".xlsx", ".pbf", ".pdf", ".zip", ".parquet")):
        return None
    parts = path.split("/")
    if {"api", "wp-json", "query", "export", "exports"}.intersection(parts):
        return None
    if page.query and set(
        parse_qs(page.query, keep_blank_values=True)
    ) != PAGE_PARAMETERS.get((page.hostname, page.path)):
        return None
    if SERVICES.intersection(parts) and (
        parts[-1] not in SERVICES or page.hostname not in SERVICE_HOSTS
    ):
        return None
    return address


def _expected() -> dict[str, str | None]:
    families: dict[str, dict[str, str | None]] = {}
    for row in yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))["sources"]:
        key = row["key"]
        family = key.partition("/")[0]
        if family in FAMILIES:
            families.setdefault(family, {})[key] = _page(row["landing_url"])
    assert families.keys() == FAMILIES - {"verified_places"}
    expected: dict[str, str | None] = {"verified_places": None}
    for family, rows in families.items():
        pages = set(rows.values())
        if len(pages) == 1:
            expected[family] = pages.pop()
        else:
            assert family not in rows, family
            expected.update(rows)
    return expected


def _check(actual: dict[str, str | None], expected: dict[str, str | None]) -> None:
    wrong = actual.keys() ^ expected.keys()
    wrong.update(
        key for key in actual.keys() & expected.keys() if actual[key] != expected[key]
    )
    assert not wrong, sorted(wrong)
    assert list(actual) == sorted(actual)


def test_source_pages_table() -> None:
    assert PAGES.is_file(), "missing source_pages.json"
    _check(json.loads(PAGES.read_text(encoding="utf-8")), _expected())


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("one", "https://invented.invalid/changed"),
        ("one", None),
        ("extra", None),
        ("many", "https://invented.invalid/a"),
    ],
)
def test_difference_names_the_key(key: str, value: str | None) -> None:
    expected: dict[str, str | None] = {
        "many/a": "https://invented.invalid/a",
        "many/b": "https://invented.invalid/b",
        "one": "https://invented.invalid/page",
    }
    with pytest.raises(AssertionError, match=key):
        _check({**expected, key: value}, expected)


@pytest.mark.parametrize(
    "address",
    [
        "",
        "http://invented.invalid/page",
        "https:///page",
        "https://invented.invalid/data.json",
        "https://invented.invalid/table.xlsx",
        "https://invented.invalid/map.osm.pbf",
        "https://invented.invalid/document.pdf",
        "https://invented.invalid/api/data",
        "https://invented.invalid/wp-json/example",
        "https://invented.invalid/query",
        "https://services.gisqatar.org.qa/MapServer/0",
        "https://invented.invalid/exports/json",
        "https://invented.invalid/data?f=json",
        "https://invented.invalid/MapServer",
        "https://services.gisqatar.org.qa.invalid/MapServer",
        "https://services.gisqatar.org.qa/MapServer/0/query",
        "https://services.gisqatar.org.qa/MapServer?f=json",
    ],
)
def test_no_data_address(address: str) -> None:
    assert _page(address) is None


@given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1))
def test_only_a_page(slug: str) -> None:
    page = f"https://invented.invalid/guide/{slug}"
    assert _page(page) == page
    assert _page(page + ".json") is None


def test_lead_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    page = "https://invented.invalid/guide"
    monkeypatch.setitem(EXCEPTIONS, page, "no readable page")
    assert _page(page) is None


def test_guide_service_page() -> None:
    assert _expected()["gis_land_price"] == (
        "https://services.gisqatar.org.qa/server/rest/services/Vector/LandPricing2026/MapServer"
    )
