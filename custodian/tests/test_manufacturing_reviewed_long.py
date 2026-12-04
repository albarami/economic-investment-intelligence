"""Invented exports matching the reviewed long manufacturing shapes; no real values."""

import json
from decimal import Decimal
from functools import cache

import pytest
from custodian.tests.test_additions_industry import (
    RECEIPT,
    _coverage,
    _entry,
    _lineage,
    _map,
)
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

PAPER = LONG[2]
LICENCES = (
    ("Industrial License", "ترخيص صناعي"),
    ("Industrial Registration", "ترخيص تشغيل"),
)


def records(slug):
    paper = slug == PAPER
    labels = (
        (
            "Investment (Qatari Riyals)"
            if paper
            else "Investment (Million Qatari Riyals)",
            "الاستثمار (ريال قطري)" if paper else "الاستثمار (مليون ريال قطري)",
        ),
        ("Number of Firms", "عدد المنشآت"),
        ("Number of Labour" if paper else "Number of Labourers", "عدد العمال"),
    )
    rows = []
    for year in range(2019, 2026):
        for licence_index, (licence, arabic) in enumerate(LICENCES):
            for measure_index, (label, twin) in enumerate(labels):
                value = (year - 2018) * 100 + licence_index * 10 + measure_index + 1
                if not paper:
                    value = float(value) + (0.125 if measure_index == 0 else 0)
                rows.append(
                    dict(
                        year=str(year),
                        license_type=licence,
                        nw_ltrkhys=arabic,
                        indicator=label,
                        lbyn=twin,
                        value=value,
                    )
                )
    return json.loads(json.dumps(rows))


@cache
def entry_for(slug):
    return _entry("mfg_industry", slug)


@cache
def review():
    return _map()


def parse(slug, rows):
    return parse_manufacturing(entry_for(slug), rows, RECEIPT, review(), {})


@pytest.mark.parametrize("slug", LONG)
def test_reviewed_export_fetch_and_transform(slug):
    rows = records(slug)
    entry = entry_for(slug)
    assert count_failure(entry, rows, entry.url) is None
    assert schema_failure(entry, rows, entry.url) is None
    assert period_failure(entry, rows, entry.url) is None
    result = parse(slug, rows)
    assert result.table == "pub_manufacturing"
    assert (result.period_first, result.period_last) == ("2019", "2025")
    expected = {}
    for source in rows:
        indicator = {"Investment": "investment", "Firms": "firms", "Labour": "labour"}
        measure = next(
            value for label, value in indicator.items() if label in source["indicator"]
        )
        key = (slug, source["year"], "licence_type=" + source["license_type"], measure)
        expected[key] = (
            Decimal(str(source["value"])),
            ("qar" if slug == PAPER else "qar_million")
            if measure == "investment"
            else "to_be_confirmed",
        )
    actual = {}
    for row in result.rows:
        key = tuple(
            row[field]
            for field in ("table_code", "period", "breakdown_key", "indicator")
        )
        assert key not in actual
        actual[key] = (row["value"], row["unit"])
        assert {
            field: row[field]
            for field in _lineage(
                entry.key,
                entry.publisher,
                "eii_custodian.publicdata.additions.industry.parse_manufacturing@1",
            )
        } == _lineage(
            entry.key,
            entry.publisher,
            "eii_custodian.publicdata.additions.industry.parse_manufacturing@1",
        )
    assert actual == expected
    assert len(actual) == 42
    assert not result.coverage


@pytest.mark.parametrize("slug", LONG)
@pytest.mark.parametrize("count", (14, 41, 43))
def test_other_counts_refused(slug, count):
    rows = records(slug)
    rows = (rows + rows[:1])[:count]
    entry = entry_for(slug)
    failure = count_failure(entry, rows, entry.url)
    assert failure is not None
    assert (failure.check, failure.expected, failure.observed) == (
        "row_count",
        "42..42",
        str(count),
    )


@pytest.mark.parametrize("slug", LONG)
def test_missing_triple_replaced_by_repeated_triple_refused(slug):
    rows = records(slug)
    rows[:3] = [dict(row) for row in rows[3:6]]
    assert len(rows) == 42
    with pytest.raises(AdditionError, match=r"^indicator_duplicate$"):
        parse(slug, rows)


@pytest.mark.parametrize("slug", (PAPER, LONG[0]))
def test_other_dataset_label_refused(slug):
    rows = records(slug)
    other = LONG[0] if slug == PAPER else PAPER
    rows[0]["indicator"] = records(other)[0]["indicator"]
    with pytest.raises(AdditionError, match=r"^indicator_unknown$"):
        parse(slug, rows)


@pytest.mark.parametrize("slug,missing", zip(LONG, (3, 9, 1), strict=True))
def test_published_null_pattern_is_coverage(slug, missing):
    rows = records(slug)
    for row in rows:
        first_three = int(row["year"]) < 2022
        licence = row["license_type"] == "Industrial License"
        labour = row["indicator"].startswith("Number of Labour")
        null = (
            (first_three and licence and labour)
            if slug == LONG[0]
            else (
                first_three
                and (labour or (licence and row["indicator"].startswith("Investment")))
            )
            if slug == LONG[1]
            else (row["year"] == "2019" and licence and labour)
        )
        if null:
            row["value"] = None
    entry = entry_for(slug)
    assert schema_failure(entry, rows, entry.url) is None
    result = parse(slug, rows)
    assert len(result.rows) == 42 - missing
    assert _coverage(result, "measure_missing") == missing
    assert all(row["value"] != 0 for row in result.rows)


@pytest.mark.parametrize("slug", LONG)
@given(order=st.permutations(tuple(range(42))))
@settings(max_examples=8, derandomize=True, database=None, deadline=None)
def test_order_preserves_keyed_output(slug, order):
    rows = records(slug)
    assert parse(slug, [rows[index] for index in order]) == parse(slug, rows)


def test_paper_published_labels_and_riyal_value_unchanged():
    result = parse(PAPER, records(PAPER))
    investment = next(row for row in result.rows if row["indicator"] == "investment")
    assert investment["unit"] == "qar"
    assert investment["value"] == Decimal(101)
    assert {row["indicator"] for row in result.rows} == {
        "investment",
        "firms",
        "labour",
    }
