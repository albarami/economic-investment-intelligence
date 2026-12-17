"""Invented values in the reviewed long-form manufacturing exports with lmw_shr."""

from decimal import Decimal
from itertools import product
from operator import itemgetter

import pytest
from custodian.tests.test_additions_industry import (
    MFG_METHOD,
    RECEIPT,
    _coverage,
    _entry,
    _lineage,
    _map,
)
from custodian.tests.test_manufacturing_reviewed_long import entry_for, parse
from custodian.tests.test_manufacturing_reviewed_long import records as earlier_records
from custodian.tests.test_portal_field_update import LONG
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.industry import parse_manufacturing
from eii_custodian.publicdata.fetch.checks import (
    count_failure,
    period_failure,
    schema_failure,
)

LMW = (
    "manufacture-of-chemicals-and-chemical-products",
    "manufacture-of-electrical-equipment",
)
LICENCES = (
    ("Industrial License", "ترخيص صناعي"),
    ("Industrial Registration", "تسجيل صناعي"),
)
INDICATORS = {
    "Investment in Million Qatari Riyals": (
        "الاستثمار بالمليون ريال قطري",
        "investment",
    ),
    "Number of Firms": ("عدد المنشآت", "firms"),
    "Number of Workers": ("عدد العمال", "labour"),
}


def records(slug):
    combinations = product(range(2019, 2026), LICENCES, INDICATORS)
    return [
        {
            "year": str(year),
            "license_type": licence,
            "nw_ltrkhys": arabic,
            "indicator": label,
            "lmw_shr": INDICATORS[label][0],
            "value": value,
        }
        for value, (year, (licence, arabic), label) in enumerate(
            combinations, start=1 + 100 * LMW.index(slug)
        )
    ]


@pytest.mark.parametrize("slug", LMW)
def test_long_export(slug):
    rows = records(slug)
    entry = entry_for(slug)
    assert schema_failure(entry, rows, entry.url) is None
    assert count_failure(entry, rows, entry.url) is None
    assert period_failure(entry, rows, entry.url) is None

    result = parse(slug, rows)
    assert result.table == "pub_manufacturing"
    assert (result.period_first, result.period_last) == ("2019", "2025")
    assert len(result.rows) == 42
    assert _coverage(result, "measure_missing") == 0
    assert not result.coverage
    expected = {}
    for source in rows:
        indicator = INDICATORS[source["indicator"]][1]
        breakdown = "licence_type=" + source["license_type"]
        unit = "qar_million" if indicator == "investment" else "to_be_confirmed"
        expected[slug, source["year"], breakdown, indicator] = (
            Decimal(source["value"]),
            unit,
        )
    key = itemgetter("table_code", "period", "breakdown_key", "indicator")
    assert len({key(row) for row in result.rows}) == 42
    assert {key(row): (row["value"], row["unit"]) for row in result.rows} == expected
    lineage = _lineage(entry.key, entry.publisher, MFG_METHOD)
    for row in result.rows:
        assert isinstance(row["value"], Decimal)
        assert lineage.items() <= row.items()


@pytest.mark.parametrize("slug", LMW)
def test_wide_export_refused(slug):
    wide = {
        "year": "2023",
        "license_type": "Industrial Registration",
        "no_of_firms": 11,
        "investment_qar_mil": 21.5,
        "no_of_labour": 37,
    }
    entry = entry_for(slug)
    failure = schema_failure(entry, [wide], entry.url)
    assert failure is not None and failure.check == "schema_missing"
    with pytest.raises(AdditionError, match=r"^unknown_source_field$"):
        parse(slug, [wide])


@pytest.mark.parametrize(
    "slug,original,replacement,reason",
    [
        (LMW[0], "lmw_shr", "lbyn", "unknown_source_field"),
        (LMW[0], "lmw_shr", None, "source_field_absent"),
        (LONG[0], "lbyn", "lmw_shr", "unknown_source_field"),
    ],
)
def test_indicator_field_pinned(slug, original, replacement, reason):
    rows = records(slug) if slug in LMW else earlier_records(slug)
    twin = rows[0].pop(original)
    if replacement:
        rows[0][replacement] = twin
    with pytest.raises(AdditionError, match=f"^{reason}$"):
        parse(slug, rows)


@pytest.mark.parametrize("field", ("lmw_shr", "nw_ltrkhys"))
@pytest.mark.parametrize("value", ("", None, 5), ids=("empty", "null", "number"))
def test_arabic_text_required(field, value):
    rows = records(LMW[0])
    rows[0][field] = value
    with pytest.raises(AdditionError, match=r"^arabic_twin_missing$"):
        parse(LMW[0], rows)


@pytest.mark.parametrize(
    "field,name",
    [
        ("indicator_ar", "lbyn"),
        ("indicator_ar", "nw_ltrkhys"),
        ("indicator_ar", None),
        ("licence_ar", "lbyn"),
        ("licence_ar", None),
    ],
)
def test_invalid_twin_mapping(field, name):
    slug = LMW[0]
    field_map = _map()
    spec = field_map["schemas"][field_map["slugs"][slug]["schema"]]
    if name is None:
        spec.pop(field, None)
    else:
        spec[field] = name
    entry = _entry("mfg_industry", slug)
    with pytest.raises(AdditionError, match=r"^field_map_unreadable$"):
        parse_manufacturing(entry, records(slug), RECEIPT, field_map, {})


@pytest.mark.parametrize("slug", LMW)
@pytest.mark.parametrize("count", (14, 41, 43))
def test_count_refused(slug, count):
    entry = entry_for(slug)
    rows = records(slug)
    failure = count_failure(entry, (rows + rows[:1])[:count], entry.url)
    assert failure is not None
    assert (failure.check, failure.expected, failure.observed) == (
        "row_count",
        "42..42",
        str(count),
    )


@pytest.mark.parametrize("slug", LMW)
@given(order=st.permutations(range(42)))
@settings(max_examples=8, derandomize=True, database=None, deadline=None)
def test_keyed_output_in_any_order(slug, order):
    rows = records(slug)
    shuffled = [rows[i] for i in order]
    assert parse(slug, shuffled) == parse(slug, rows)
