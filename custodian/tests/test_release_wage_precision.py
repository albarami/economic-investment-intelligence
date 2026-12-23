"""The reviewed wage column carries the published percent as written."""

import json

import pytest
from custodian.tests.test_release_producer import as_table, refuses_without_candidate
from public_assembly_fixture import approve
from public_release_fixture import _column_index

from eii_core.manifest import schema_document
from eii_custodian.release import producer

TABLE = "pub_wage_table"


def wage_input(cache, value, indicator="share_of_occupations", unit="percent"):
    row = dict(
        table_code="wage_bands_priv",
        period="2026",
        breakdown_key="wage_group=INVENTED",
        indicator=indicator,
        value=value,
        unit=unit,
    )
    # The operator supplies the reviewed type. Use the same document 03
    # columns as the two-store release fixture, including the decimal scale.
    as_table(cache, TABLE, row, schema_document(_column_index()[TABLE]))
    return dict(row, source_id="INVENTED-source")


def test_wage_share_keeps_published_digits(tmp_path):
    expected = wage_input(tmp_path, "12.34567890123456789")
    approve(tmp_path)
    producer.produce(tmp_path)
    written = json.loads((tmp_path / "assembly/release.json").read_bytes())
    table = next(item for item in written["tables"] if item["name"] == TABLE)
    assert table["rows"] == [expected]


def test_wage_count_keeps_all_sixteen_integral_digits(tmp_path):
    expected = wage_input(tmp_path, "1234567890123456", "occupations", "count")
    candidate = producer.prepare(tmp_path)
    table = next(item for item in candidate["tables"] if item["name"] == TABLE)
    assert table["rows"] == [expected]


@pytest.mark.parametrize("value", ["12.345678901234567891", "12345678901234567"])
def test_wage_capacity_refuses_an_extra_digit(tmp_path, value):
    wage_input(tmp_path, value)
    refuses_without_candidate(tmp_path, "producer_schema_refused")
