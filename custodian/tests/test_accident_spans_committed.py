"""Offline proof that the reviewed accident bounds reach the shared reader."""

import json
from pathlib import Path

import pytest
from custodian.tests.test_publicdata_behaviour import _ok, _sleep

from eii_custodian.publicdata.assembly_intake import write_intake_evidence
from eii_custodian.publicdata.fetch import registry
from eii_custodian.publicdata.fetch.page_records import REVIEW
from eii_custodian.publicdata.fetch.partitions import (
    PartitionError,
    bounded_partition_reader,
    load_partition_spans,
)

EXPECTED = {
    2020: (54_014_005, 54_014_005),
    2021: (76_036_699, 76_036_699),
    2022: (83_790_020, 83_790_020),
    2023: (79_959_910, 79_959_910),
    2024: (84_361_091, 84_361_091),
    2025: (14_966_214, 14_966_214),
}
EXPORT = (
    "https://www.data.gov.qa/api/explore/v2.1/catalog/datasets/"
    "accident/exports/json?where=year%28accident_year%29%3D"
)


def test_s1_committed_spans() -> None:
    assert load_partition_spans() == EXPECTED


def test_s2_committed_intake(tmp_path: Path) -> None:
    document = registry.read_yaml(REVIEW)
    assert isinstance(document, dict)
    write_intake_evidence(
        tmp_path,
        {"sources": {}, "accident_spans": document["accident_spans"]},
        17,
        "2026-11-17T00:00:00Z",
    )
    record = json.loads((tmp_path / "assembly/intake_evidence.json").read_text())
    assert record["accident"]["state"] == "accepted"
    assert record["accident"]["spans"] == {
        str(year): list(span) for year, span in EXPECTED.items()
    }


def test_s3_committed_reader() -> None:
    spans = load_partition_spans()
    requested = []
    body = b"x" * 14_966_214

    def transport(url):
        requested.append(url)
        return _ok(url, body)

    read = bounded_partition_reader(transport, spans, _sleep)
    url = EXPORT + "2025"
    assert read(url).body == body
    assert requested == [url]
    for size in (14_966_215, 14_966_213):
        body = b"x" * size
        with pytest.raises(PartitionError, match=r"^metadata_bytes$"):
            read(url)
    requested.clear()
    with pytest.raises(PartitionError, match=r"^partition_byte_bound_unconfirmed$"):
        read(EXPORT + "2019")
    assert requested == []


def test_s4_registry_stays_pending() -> None:
    entry = next(row for row in registry.load_registry() if row.key == "accident")
    assert entry.skip_reason == "partition_byte_bound_unconfirmed"
