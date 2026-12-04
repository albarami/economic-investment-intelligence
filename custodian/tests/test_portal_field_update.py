"""Invented portal drift cases; supplied exhibit sections 1 through 4."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_additions_industry import RECEIPT, WOOD, _entry, _map
from custodian.tests.test_additions_splits import _parse, _population_age_sex_row

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.industry import parse_manufacturing
from eii_custodian.publicdata.fetch.checks import schema_failure
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.series.parse import confirmed_rows

FIXTURE = Path(__file__).parent / "fixtures/series/confirmed_shapes.json"


@pytest.mark.parametrize(
    "feed,count",
    [
        ("lic_cancelled", "number_of_canceled_certificates"),
        ("lic_issued", "number_of_issued_certificates"),
    ],
)
def test_current_licence_shape(feed, count):
    sample = json.loads(FIXTURE.read_text())[feed][0]
    row = {
        "year": "2020",
        "month": 7,
        "municipality": "Invented municipality",
        "lbldy": sample["lbldy"],
        "business_activity_code": "invented-code",
        "sm_lnsht_ltjry": sample["sm_lnsht_ltjry"],
        count: 3,
    }
    entry = next(item for item in load_registry() if item.source_id == feed)
    assert schema_failure(entry, [row], entry.url) is None
    assert confirmed_rows(entry, [row]) == [row]


LONG = (
    "manufacture-of-coke-and-refined-petroleum-products",
    "manufacture-of-leather-and-related-products",
    "manufacture-of-paper-and-paper-products",
)
MACHINE = "manufacture-of-machinery-and-equipment-nec"


def manufacturing_rows(slug):
    ar = json.loads(FIXTURE.read_text())["lic_cancelled"][0]["sm_lnsht_ltjry"]
    base = {"year": "2020", "license_type": "Industrial License", "nw_ltrkhys": ar}
    if slug in LONG:
        return [
            dict(base, indicator=label, lbyn=ar, value=value)
            for label, value in (
                (
                    "Investment (Qatari Riyals)"
                    if slug == LONG[2]
                    else "Investment (Million Qatari Riyals)",
                    2 if slug == LONG[2] else 2.5,
                ),
                ("Number of Firms", 3 if slug == LONG[2] else 3.0),
                (
                    "Number of Labour" if slug == LONG[2] else "Number of Labourers",
                    7 if slug == LONG[2] else 7.0,
                ),
            )
        ]
    base.update(
        number_of_firms=3, investment_million_qatari_riyals=2.5, number_of_labour=7
    )
    if slug == WOOD:
        base["value_of_production_million_qatari_riyals"] = 9.5
    return [base]


@pytest.mark.parametrize("slug", (*LONG, MACHINE, WOOD))
def test_current_manufacturing_shape(slug):
    result = parse_manufacturing(
        _entry("mfg_industry", slug), manufacturing_rows(slug), RECEIPT, _map(), {}
    )
    assert {row["indicator"]: row["value"] for row in result.rows} == {
        "investment": Decimal(2) if slug == LONG[2] else Decimal("2.5"),
        "firms": Decimal(3),
        "labour": Decimal(7),
    }


def test_current_male_population_shape(tmp_path):
    entry = next(
        item
        for item in load_registry()
        if item.source_id == "pop_muni_age_sex" and item.slug.startswith("males-")
    )
    row = _population_age_sex_row(entry)
    row["year"] = row.pop("years", "2016")
    result = _parse(entry, [row], tmp_path)
    assert result.rows[0]["value"] == 6


@pytest.mark.parametrize("feed", ("lic_cancelled", "lic_issued"))
def test_old_licence_shape_refused(feed):
    entry = next(item for item in load_registry() if item.source_id == feed)
    old = {"sn_llg" if feed == "lic_cancelled" else "sn_lsdr": "2020"}
    failure = schema_failure(entry, [old], entry.url)
    assert failure is not None and failure.check == "schema_missing"
    with pytest.raises(ValueError, match=feed + " source fields:"):
        confirmed_rows(entry, [old])


@pytest.mark.parametrize("slug", (*LONG, MACHINE, WOOD))
def test_old_manufacturing_shape_refused(slug):
    row = {
        "year": "2020",
        "license_type": "Industrial License",
        "no_of_firms": 3,
        "investment_qar_mil": 2.5,
        "no_of_labour": 7,
    }
    entry = _entry("mfg_industry", slug)
    with pytest.raises(AdditionError, match=r"^unknown_source_field$"):
        parse_manufacturing(entry, [row], RECEIPT, _map(), {})
    failure = schema_failure(entry, [row], entry.url)
    assert failure is not None and failure.check == "schema_missing"


def test_old_male_population_shape_refused(tmp_path):
    entry = next(
        item
        for item in load_registry()
        if item.source_id == "pop_muni_age_sex" and item.slug.startswith("males-")
    )
    row = _population_age_sex_row(entry)
    if "year" in row:
        row["years"] = row.pop("year")
    with pytest.raises(AdditionError, match=r"^unknown_source_field$"):
        _parse(entry, [row], tmp_path)
    failure = schema_failure(entry, [row], entry.url)
    assert failure is not None and failure.check == "schema_missing"


@pytest.mark.parametrize(
    "change,reason",
    (
        ("unknown", "indicator_unknown"),
        ("duplicate", "indicator_duplicate"),
        ("missing", "indicator_missing"),
        ("fraction_firms", "measure_not_integral"),
        ("fraction_labour", "measure_not_integral"),
        ("licence", "unknown_licence_type"),
        ("extra", "unknown_source_field"),
        ("absent", "source_field_absent"),
        ("twin_licence_empty", "arabic_twin_missing"),
        ("twin_indicator_empty", "arabic_twin_missing"),
    ),
)
def test_long_refusals(change, reason):
    rows = manufacturing_rows(LONG[0])
    if change == "unknown":
        rows[0]["indicator"] = "Invented unreviewed indicator"
    elif change == "duplicate":
        rows.append(dict(rows[0]))
    elif change == "missing":
        rows.pop()
    elif change == "fraction_firms":
        rows[1]["value"] = 3.5
    elif change == "fraction_labour":
        rows[2]["value"] = 7.5
    elif change == "licence":
        rows[0]["license_type"] = "Invented unreviewed licence"
    elif change == "extra":
        rows[0]["invented_extra"] = "invented"
    elif change == "twin_licence_empty":
        rows[0]["nw_ltrkhys"] = ""
    elif change == "twin_indicator_empty":
        rows[0]["lbyn"] = ""
    else:
        rows[0].pop("lbyn")
    with pytest.raises(AdditionError, match="^" + reason + "$"):
        parse_manufacturing(_entry("mfg_industry", LONG[0]), rows, RECEIPT, _map(), {})


@pytest.mark.parametrize("feed", ("lic_cancelled", "lic_issued"))
@pytest.mark.parametrize("year", ("20", "٢٠٢٠", "20200", " 2020", 2020))
def test_licence_year_refused(feed, year):
    row = json.loads(FIXTURE.read_text())[feed][-1]
    row.update(year=year)
    entry = next(item for item in load_registry() if item.source_id == feed)
    reason = "field type: year" if type(year) is int else "year: four digits required"
    with pytest.raises(ValueError, match=feed + " " + reason):
        confirmed_rows(entry, [row])


@pytest.mark.parametrize(
    "legacy",
    (
        "sn_llg",
        "shhr_llg",
        "sn_lsdr",
        "shhr_lsdr",
        "rmz_lnsht_ltjry",
        "dd_lrkhs_lmlg",
        "dd_lrkhs_lsdr",
    ),
)
@pytest.mark.parametrize("feed", ("lic_cancelled", "lic_issued"))
def test_legacy_extra_refused(feed, legacy):
    row = json.loads(FIXTURE.read_text())[feed][-1]
    row[legacy] = "invented"
    entry = next(item for item in load_registry() if item.source_id == feed)
    failure = schema_failure(entry, [row], entry.url)
    assert failure is not None and failure.check == "schema_missing"
    with pytest.raises(ValueError, match=feed + " source fields: " + legacy):
        confirmed_rows(entry, [row])


def test_unlisted_evidence_only_mapping_refused(monkeypatch):
    from custodian.tests.test_public_series import (
        test_mapping_targets_are_contract_columns_or_explicit_gaps,
    )

    from eii_custodian.publicdata.series.parse import FIELD_MAP

    monkeypatch.setitem(
        FIELD_MAP,
        "lic_cancelled",
        dict(
            FIELD_MAP["lic_cancelled"],
            municipality=(
                "pub_licence_cancelled",
                "EVIDENCE_ONLY:invented_unlisted_field",
            ),
        ),
    )
    with pytest.raises(AssertionError):
        test_mapping_targets_are_contract_columns_or_explicit_gaps()


def test_wood_evidence_field_shape_refused():
    rows = manufacturing_rows(WOOD)
    rows[0]["value_of_production_million_qatari_riyals"] = "invented-invalid"
    with pytest.raises(AdditionError, match=r"^measure_unparsed$"):
        parse_manufacturing(_entry("mfg_industry", WOOD), rows, RECEIPT, _map(), {})


def test_issued_empty_year_refused():
    row = json.loads(FIXTURE.read_text())["lic_issued"][-1]
    row["year"] = ""
    entry = next(item for item in load_registry() if item.source_id == "lic_issued")
    with pytest.raises(ValueError, match="lic_issued year: four digits required"):
        confirmed_rows(entry, [row])
