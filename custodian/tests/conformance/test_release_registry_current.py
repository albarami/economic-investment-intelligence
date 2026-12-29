"""Document 03 sections 7.2 and 7.3, read against the parser and the registry.

Each expected value is the document row's own type, null rule, closed list,
range or pattern. A comment names the table whose row the value is copied from.
"""

import json
from pathlib import Path

from custodian.tests.repository_root import repository_root

from eii_custodian.conformance.release_parse import (
    parse_catalogue,
    parse_release_contract,
)

ROOT = repository_root(Path(__file__).parent)
DOCUMENT = ROOT / "docs" / "03_DATA_CONTRACTS.md"
SNAPSHOT = (
    ROOT
    / "custodian"
    / "src"
    / "eii_custodian"
    / "conformance"
    / "release_registry.json"
)

_YEAR = r"^[0-9]{4}$"
_YEAR_OR_MONTH = r"^([0-9]{4}|[0-9]{4}-(0[1-9]|1[0-2]))$"
_DAY = r"^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$"
_HEX64 = r"^[0-9a-f]{64}$"
_VENUE = r"^venue:[a-z0-9_]+:[1-9][0-9]{0,5}$"
_LEN_1_3 = r"^.{1,3}$"
_LEN_3 = r"^.{3}$"
_LEN_6 = r"^.{6}$"
_LEN_3_OR_5 = r"^(.{3}|.{5})$"
_LEN_1_6 = r"^.{1,6}$"
_ISO3 = r"^(?:[A-Z]{3}|S19|R20|ZA1)$"
_STATUS = ("present", "source_missing")
_PUBLISHER_STATUS = (
    "historical",
    "publisher_estimate",
    "publisher_forecast",
    "unclassified",
)
_CENSUS = (
    "residents",
    "households",
    "establishments",
    "employees",
    "private_employed_residents",
    "employed_residents",
)

Form = dict[str, object]


def _form(
    logical: str,
    null: str = "never",
    closed: tuple[str, ...] = (),
    low: str | None = None,
    high: str | None = None,
    pattern: str = "",
) -> Form:
    return {
        "logical": logical,
        "null": null,
        "closed": list(closed),
        "low": low,
        "high": high,
        "pattern": pattern,
    }


def _string(closed: tuple[str, ...] = (), **kwargs: object) -> Form:
    return _form("string", closed=closed, **kwargs)  # type: ignore[arg-type]


# Section 7.3, the one shared row of the ten extension tables.
_EXT = {
    "source_key": _string(),
    "slug": _string(),
    "row_index": _form("int"),
    "period_label": _string(null="nullable"),
    "field_name": _string(),
    "field_value": _string(),
    "source_id": _string(),
    "publisher": _string(),
    "licence_id": _string(),
    "licence_basis": _string(),
    "retrieved_utc": _string(),
    "sha256": _string(),
}
_EXT_TABLES = (
    "pub_completions_ext",
    "pub_coverage_ext",
    "pub_fdi_stats",
    "pub_hotel_ext",
    "pub_jobseekers",
    "pub_price_ext",
    "pub_survey_ext",
    "pub_talent_ext",
    "pub_trade_ext",
    "pub_utilities_ext",
)

# Section 7.3 pub_comtrade_trade.
_COMTRADE = {
    "source_id": _string(),
    "series_role": _string(("reporter", "mirror")),
    "reporter_code": _string(),
    "partner_code": _string(),
    "partner2_code": _string(),
    "frequency": _string(("annual", "monthly")),
    "period": _string(pattern=_YEAR_OR_MONTH),
    "flow_code": _string(),
    "classification": _string(),
    "classification_revision": _string(),
    "product_code": _string(),
    "aggregation_level": _form("int"),
    "customs_code": _string(),
    "transport_mode_code": _string(),
    "valuation_basis": _string(),
    "measure": _string(),
    "unit": _string(),
    "value": _form("number", null="nullable"),
    "source_flags": _string(),
    "source_version": _string(),
    "receipt_sha256": _string(),
}

# Section 7.3 pub_baci_trade. source_version configured 202601; hs_revision HS17.
_BACI_TRADE = {
    "source_version": _string(("202601",)),
    "hs_revision": _string(("HS17",)),
    "year": _form("int", low="2017", high="2024"),
    "exporter_code": _string(pattern=_LEN_1_3),
    "importer_code": _string(pattern=_LEN_1_3),
    "hs_code": _string(pattern=_LEN_6),
    "value": _string(),
    "quantity": _string(null="nullable"),
    "value_unit": _string(("thousand USD",)),
    "quantity_unit": _string(("metric tons",)),
    "currency": _string(("USD",)),
    "valuation_basis": _string(),
    "quantity_status": _string(_STATUS),
    "source_id": _string(("cepii_baci",)),
    "member_sha256": _string(),
}

# Section 7.3 pub_baci_country.
_BACI_COUNTRY = {
    "source_id": _string(("cepii_baci",)),
    "source_version": _string(("202601",)),
    "country_code": _string(pattern=_LEN_1_3),
    "source_name": _string(),
    "iso3": _string(null="nullable", pattern=_ISO3),
}

# Section 7.3 pub_baci_product.
_BACI_PRODUCT = {
    "source_id": _string(("cepii_baci",)),
    "source_version": _string(("202601",)),
    "hs_revision": _string(("HS17",)),
    "hs_code": _string(pattern=_LEN_6),
    "source_description": _string(),
}

# Section 7.3 pub_gravity_country.
_GRAVITY_COUNTRY = {
    "source_id": _string(("cepii_gravity",)),
    "source_version": _string(("202211",)),
    "country_code": _string(pattern=_LEN_3_OR_5),
    "source_name": _string(),
}

# Section 7.3 pub_gravity_bilateral. Flags marked disagreement D1 stay open (OI-556).
_GRAVITY = {
    "source_version": _string(("202211",)),
    "hs_revision": _string(("not_applicable",)),
    "hs_detail": _string(("recorded marker; no revision inferred",)),
    "year": _form("int", low="1948", high="2021", pattern=_YEAR),
    "origin_code": _string(pattern=_LEN_3_OR_5),
    "destination_code": _string(pattern=_LEN_3_OR_5),
    "distance": _string(null="nullable"),
    "distance_unit": _string(("km",)),
    "distance_status": _string(_STATUS),
    "contig": _string(null="nullable"),
    "common_language": _string(null="nullable"),
    "colonial_link": _string(null="nullable"),
    "trade_agreement": _string(null="nullable"),
    "gdp_origin": _string(null="nullable"),
    "gdp_origin_unit": _string(("current thousands US$",)),
    "gdp_origin_status": _string(_STATUS),
    "gdp_destination": _string(null="nullable"),
    "gdp_destination_unit": _string(("current thousands US$",)),
    "gdp_destination_status": _string(_STATUS),
    "source_id": _string(("cepii_gravity",)),
    "member_sha256": _string(),
}

# Decision 0200 item 4: 12 and 0 digits bound the publisher's input, 12 and 6 the
# finished measure. The row states both and adds no closed list, range or pattern.
_ATLAS_MEASURE = _string(null="nullable")


def _atlas_trade(
    grain: str, measure: tuple[str, ...], codes: tuple[str, ...]
) -> dict[str, Form]:
    """Shared facets of the two Atlas trade rows; grain and codes are the row's."""
    columns = {
        "source_id": _string(("atlas_complexity",)),
        "source_version": _string(("18",)),
        "grain": _string((grain,)),
        "hs_revision": _string(("HS92",)),
        "hs_detail": _string(("configured revision only; no concordance inferred",)),
        "year": _form("int", low="1995", high="2023", pattern=_YEAR),
        "product_code": _string(pattern=_LEN_6),
        "measure_key": _string(measure),
        "finished_measure": _ATLAS_MEASURE,
        "measure_unit": _string(("current USD",)),
        "measure_status": _string(_STATUS),
        "member_sha256": _string(),
    }
    for name in codes:
        columns[name] = _string(pattern=_LEN_3)
    return columns


# Section 7.3 pub_atlas_country_product_year and pub_atlas_country_partner_product_year.
_ATLAS_CPY = _atlas_trade(
    "country_product_year",
    ("export_value", "import_value", "global_market_share"),
    ("country_code",),
)
_ATLAS_CPPY = _atlas_trade(
    "country_partner_product_year",
    ("export_value", "import_value"),
    ("reporter_code", "partner_code"),
)


def _atlas_dict(grain: str, *, product: bool) -> dict[str, Form]:
    """Section 7.3 Atlas dictionary rows. A product code is as wide as its level."""
    columns = {
        "source_id": _string(("atlas_complexity",)),
        "source_version": _string(("18",)),
        "grain": _string((grain,)),
        "member_sha256": _string(),
    }
    if product:
        columns["hs_revision"] = _string(("HS92",))
        columns["product_code"] = _string(pattern=_LEN_1_6)
        columns["source_description"] = _string()
    else:
        columns["country_code"] = _string(pattern=_LEN_3)
        columns["source_name"] = _string()
    return columns


def _benchmark(
    source_id: str, *, stated: dict[str, Form] | None = None
) -> dict[str, Form]:
    """Section 7.3 benchmark rows. currency and price_basis mark disagreement D3 (OI-557)."""
    columns = {
        "source_id": _string((source_id,)),
        "source_version": _string(),
        "country_code": _string(),
        "indicator_code": _string(),
        "dimension_key": _string(),
        "frequency": _string(),
        "period": _string(),
        "unit": _string(),
        "currency": _string(null="nullable"),
        "scale": _string(),
        "price_basis": _string(null="nullable"),
        "publisher_status": _string(_PUBLISHER_STATUS),
        "historical_value": _string(null="nullable"),
        "publisher_estimate_value": _string(null="nullable"),
        "publisher_forecast_value": _string(null="nullable"),
        "unclassified_value": _string(null="nullable"),
        "value_status": _string(_STATUS),
        "source_flags": _string(),
        "receipt_sha256": _string(pattern=_HEX64),
        "source_row_key": _string(),
    }
    if stated:
        columns.update(stated)
    return columns


# Section 7.3 pub_wdi_benchmark states these inactive configured values.
_WDI = _benchmark(
    "wb_wdi",
    stated={
        "source_version": _string(("WDI Update: November 2026",)),
        "country_code": _string(("QAT",)),
        "indicator_code": _string(
            ("NY.GDP.MKTP.CD", "NY.GDP.PCAP.CD", "IC.BUS.NDNS.ZS")
        ),
        "dimension_key": _string(("total",)),
        "frequency": _string(("Annual",)),
        "period": _string(low="1960", high="2025"),
        "unit": _string(("current US$", "Share (proportion) [SHARE]")),
        "scale": _string(("as_published",)),
    },
)

# Columns the rejected read names on tables that are already in the catalogue.
_NAMED = {
    # access_score and access_score_grid: walk and drive 5, 10 and 15 minutes.
    "access_score": {"cutoff": _form("int", closed=("5", "10", "15"))},
    "access_score_grid": {"cutoff": _form("int", closed=("5", "10", "15"))},
    # pub_census_national cites DAT-128 and the two C8 pairs.
    "pub_census_national": {"indicator": _string(_CENSUS)},
    # pub_price_index: the base value is 2018 through period 2026-06.
    "pub_price_index": {"base_period": _string(("2018",))},
    # pub_property_sale.as_of is a nullable date.
    "pub_property_sale": {"as_of": _form("date", null="nullable")},
    # pub_property_quarter: three nullable ISO dates.
    "pub_property_quarter": {
        "as_of": _form("date", null="nullable", pattern=_DAY),
        "as_of_prop_sales": _form("date", null="nullable", pattern=_DAY),
        "as_of_prop_resi_units": _form("date", null="nullable", pattern=_DAY),
    },
    # pub_land_price: ISO date, and price_basis is only per_ft2.
    "pub_land_price": {
        "as_of": _form("date", pattern=_DAY),
        "price_basis": _string(("per_ft2",)),
    },
    # pub_venue_visits.venue_key states the full-match form.
    "pub_venue_visits": {"venue_key": _string(pattern=_VENUE)},
    # pub_establishment_size.size_class states its tokens only under conditions.
    "pub_establishment_size": {"size_class": _string()},
    # pub_manufacturing.value is decimal(18,6).
    "pub_manufacturing": {"value": _form("decimal(18,6)")},
    # pub_labour_sex_municipality.indicator lists the six names.
    "pub_labour_sex_municipality": {
        "indicator": _string(
            (
                "population",
                "population_15_plus",
                "labour_force",
                "economically_inactive",
                "employed",
                "unemployed",
            )
        )
    },
    # fdi_projects.company is nullable. pub_investqa_page states the extractor and hash.
    "fdi_projects": {"company": _string(null="nullable")},
    "pub_investqa_page": {
        "extractor": _string(("investqa_page_text@2",)),
        "page_sha256": _string(pattern=_HEX64),
    },
}

_TABLES: dict[str, dict[str, Form]] = {name: _EXT for name in _EXT_TABLES}
_TABLES["pub_comtrade_trade"] = _COMTRADE
_TABLES["pub_baci_trade"] = _BACI_TRADE
_TABLES["pub_baci_country"] = _BACI_COUNTRY
_TABLES["pub_baci_product"] = _BACI_PRODUCT
_TABLES["pub_gravity_bilateral"] = _GRAVITY
_TABLES["pub_gravity_country"] = _GRAVITY_COUNTRY
_TABLES["pub_atlas_country_product_year"] = _ATLAS_CPY
_TABLES["pub_atlas_country_partner_product_year"] = _ATLAS_CPPY
_TABLES["pub_atlas_cpy_country"] = _atlas_dict("country_product_year", product=False)
_TABLES["pub_atlas_cpy_product"] = _atlas_dict("country_product_year", product=True)
_TABLES["pub_atlas_cppy_country"] = _atlas_dict(
    "country_partner_product_year", product=False
)
_TABLES["pub_atlas_cppy_product"] = _atlas_dict(
    "country_partner_product_year", product=True
)
_TABLES["pub_wdi_benchmark"] = _WDI
_TABLES["pub_unctad_fdi_benchmark"] = _benchmark("unctad_fdi")
_TABLES["pub_weo_benchmark"] = _benchmark("imf_weo")
_TABLES["pub_ilostat_benchmark"] = _benchmark("ilostat_qat")
for _name, _columns in _NAMED.items():
    _TABLES.setdefault(_name, {}).update(_columns)


def _column(table: dict[str, object], name: str) -> dict[str, object]:
    columns = table["columns"]
    assert isinstance(columns, list)
    found = next(
        column
        for column in columns
        if isinstance(column, dict) and column.get("name") == name
    )
    assert isinstance(found, dict)
    return found


def _seen(column: dict[str, object]) -> Form:
    closed = column.get("closed") or []
    assert isinstance(closed, list)
    low = column.get("low")
    high = column.get("high")
    return {
        "logical": column.get("logical"),
        "null": column.get("null"),
        "closed": list(closed),
        "low": None if low is None else low,
        "high": None if high is None else high,
        "pattern": column.get("pattern") or "",
    }


def test_named_rows_match_the_document_in_the_parser_and_the_registry() -> None:
    """Every named table is in the catalogue, the reading and the registry."""
    text = DOCUMENT.read_text(encoding="utf-8")
    catalogue = parse_catalogue(text)
    parsed = parse_release_contract(text)
    registry = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    from eii_custodian.conformance.constants import RELEASE_CATALOGUE

    for name, columns in _TABLES.items():
        assert name in catalogue, name
        assert name in parsed, name
        assert name in registry, name
        assert name in RELEASE_CATALOGUE, name
        for column, expected in columns.items():
            assert _seen(_column(parsed[name], column)) == expected, (name, column)
            assert _seen(_column(registry[name], column)) == expected, (name, column)


def test_the_writer_keeps_the_one_escaped_grain_token() -> None:
    """The registry file round-trips with `agency page \\u00d7 language` kept escaped."""
    from eii_custodian.conformance.release_parse import write_release_registry

    raw = SNAPSHOT.read_text(encoding="utf-8")
    assert raw.count("\\u00d7") == 1
    loaded = json.loads(raw)
    written = write_release_registry(loaded)
    assert json.loads(written) == loaded
    assert written == raw


def test_price_ground_columns():
    columns = json.loads(SNAPSHOT.read_text())["pub_land_price"]["columns"]
    types = {c["name"]: (c["logical"], c["null"]) for c in columns}
    assert types.get("geometry") == ("geometry", "never")
    assert types.get("outline_meets_district") == ("bool", "never")
