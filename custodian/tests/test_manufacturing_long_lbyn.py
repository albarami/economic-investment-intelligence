"""Invented measures for the three lbyn exports labelled Number of Laborers."""

from decimal import Decimal
from itertools import product
from operator import itemgetter

import pytest
from custodian.tests.test_additions_industry import (
    MFG_METHOD,
    PHARMA,
    RECEIPT,
    _coverage,
    _entry,
    _lineage,
    _map,
)
from custodian.tests.test_manufacturing_long_lmw import LMW
from custodian.tests.test_manufacturing_long_lmw import records as lmw_records
from custodian.tests.test_manufacturing_reviewed_long import entry_for, parse
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.industry import parse_manufacturing
from eii_custodian.publicdata.fetch.checks import (
    count_failure,
    period_failure,
    schema_failure,
)

LBYN = (
    PHARMA,
    "manufacture-of-fabricated-metal-products-except-machinery-and-equipment",
    "manufacture-of-other-non-metallic-mineral-products",
)
LICENCES = (
    ("Industrial License", "رخصة صناعية"),
    ("Industrial Registration", "تسجيل صناعي"),
)
INVESTMENT = "Investment in Million Qatari Riyals"
LABOUR = "Number of Laborers"
MEASURES = {
    INVESTMENT: ("الاستثمار بالمليون ريال قطري", "investment", "qar_million"),
    "Number of Firms": ("عدد المنشآت", "firms", "to_be_confirmed"),
    LABOUR: ("عدد العمال", "labour", "to_be_confirmed"),
}
KEY = itemgetter("table_code", "period", "breakdown_key", "indicator")


def records(slug, nulls=0):
    rows = []
    groups = product(range(2019, 2026), LICENCES)
    for index, (year, (licence, twin)) in enumerate(groups):
        for label, (arabic, _, _) in MEASURES.items():
            missing = label == LABOUR and index < nulls
            rows.append(
                {
                    "year": str(year),
                    "license_type": licence,
                    "nw_ltrkhys": twin,
                    "indicator": label,
                    "lbyn": arabic,
                    "value": None
                    if missing
                    else 100 * (LBYN.index(slug) + 1) + len(rows),
                }
            )
    return rows


def assert_measures(entry, sources, parsed):
    expected = {}
    for source in sources:
        if source["value"] is None:
            continue
        _, code, unit = MEASURES[source["indicator"]]
        licence = "licence_type=" + source["license_type"]
        key = (entry.slug, source["year"], licence, code)
        expected[key] = Decimal(source["value"]), unit

    lineage = _lineage(entry.key, entry.publisher, MFG_METHOD)
    actual = {}
    for row in parsed.rows:
        assert KEY(row) not in actual
        assert isinstance(row["value"], Decimal)
        assert lineage.items() <= row.items()
        actual[KEY(row)] = row["value"], row["unit"]
    assert actual == expected


@pytest.mark.parametrize("slug", LBYN)
def test_long_export(slug):
    entry = entry_for(slug)
    rows = records(slug)
    assert schema_failure(entry, rows, entry.url) is None
    assert count_failure(entry, rows, entry.url) is None
    assert period_failure(entry, rows, entry.url) is None

    parsed = parse(slug, rows)
    assert parsed.table == "pub_manufacturing"
    assert (parsed.period_first, parsed.period_last) == ("2019", "2025")
    assert len(parsed.rows) == 42
    assert not parsed.coverage
    assert_measures(entry, rows, parsed)


def test_missing_labour_is_coverage():
    entry = entry_for(PHARMA)
    rows = records(PHARMA, nulls=6)
    assert schema_failure(entry, rows, entry.url) is None
    parsed = parse(PHARMA, rows)
    assert len(parsed.rows) == 36
    assert len(parsed.coverage) == 1
    assert _coverage(parsed, "measure_missing") == 6
    assert_measures(entry, rows, parsed)


@pytest.mark.parametrize("slug", LBYN)
def test_wide_row_refused(slug):
    entry = entry_for(slug)
    rows = [
        {
            "year": "2021",
            "license_type": "Industrial License",
            "no_of_firms": 6,
            "investment_qar_mil": 12.5,
            "no_of_labour": 53,
        }
    ]
    failure = schema_failure(entry, rows, entry.url)
    assert failure is not None and failure.check == "schema_missing"
    with pytest.raises(AdditionError, match=r"^unknown_source_field$"):
        parse(slug, rows)


@pytest.mark.parametrize("slug", (PHARMA, LMW[0]))
def test_swapped_arabic_field_refused(slug):
    rows = records(slug) if slug == PHARMA else lmw_records(slug)
    old, new = ("lbyn", "lmw_shr") if slug == PHARMA else ("lmw_shr", "lbyn")
    rows[0][new] = rows[0].pop(old)
    with pytest.raises(AdditionError, match=r"^unknown_source_field$"):
        parse(slug, rows)


def test_absent_indicator_twin_refused():
    rows = records(PHARMA)
    del rows[0]["lbyn"]
    with pytest.raises(AdditionError, match=r"^source_field_absent$"):
        parse(PHARMA, rows)


@pytest.mark.parametrize("value", ("", None), ids=("empty", "null"))
def test_missing_indicator_text_refused(value):
    rows = records(PHARMA)
    rows[0]["lbyn"] = value
    with pytest.raises(AdditionError, match=r"^arabic_twin_missing$"):
        parse(PHARMA, rows)


@pytest.mark.parametrize(
    "label,other",
    [
        (LABOUR, "Number of Workers"),
        (LABOUR, "Number of Labourers"),
        (INVESTMENT, "Investment (Million Qatari Riyals)"),
    ],
    ids=("workers", "labourers", "parentheses"),
)
def test_other_schema_label_refused(label, other):
    rows = records(PHARMA)
    row = next(row for row in rows if row["indicator"] == label)
    row["indicator"] = other
    with pytest.raises(AdditionError, match=r"^indicator_unknown$"):
        parse(PHARMA, rows)


def test_unlisted_indicator_mapping_refused():
    field_map = _map()
    assert field_map["slugs"][PHARMA]["schema"] == "long_lbyn"
    field_map["schemas"]["long_lbyn"]["indicator_ar"] = "lmw_shr"
    entry = _entry("mfg_industry", PHARMA)
    with pytest.raises(AdditionError, match=r"^field_map_unreadable$"):
        parse_manufacturing(entry, records(PHARMA), RECEIPT, field_map, {})


@pytest.mark.parametrize("count", (14, 41, 43))
@pytest.mark.parametrize("slug", LBYN)
def test_wrong_count_refused(slug, count):
    entry = entry_for(slug)
    rows = records(slug)
    sample = (rows + rows[:1])[:count]
    failure = count_failure(entry, sample, entry.url)
    assert failure is not None
    assert failure.check == "row_count"
    assert failure.expected == "42..42"
    assert failure.observed == str(count)


@pytest.mark.parametrize("slug", LBYN)
@settings(max_examples=8, derandomize=True, database=None, deadline=None)
@given(order=st.permutations(range(42)))
def test_permutation_preserves_measures(slug, order):
    rows = records(slug)
    parsed = parse(slug, [rows[i] for i in order])
    assert_measures(entry_for(slug), rows, parsed)
