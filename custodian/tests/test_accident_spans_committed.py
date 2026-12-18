"""Offline proof that the reviewed accident bounds reach the shared reader."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.support.fetch_build import run_build
from custodian.tests.test_publicdata_behaviour import _clock, _ok, _portal_meta, _sleep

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


def test_s4_registry_is_active() -> None:
    entry = next(row for row in registry.load_registry() if row.key == "accident")
    assert entry.skip_reason == ""
    assert "accident_partition_bound_unconfirmed" not in entry.caveat_keys


def test_s5_build_uses_committed_spans(tmp_path: Path) -> None:
    entry = replace(
        next(row for row in registry.load_registry() if row.key == "accident"),
        skip_reason="",
        terms_url="",
        columns=(("accident_year", "string"),),
        row_count_min=1,
        row_count_max=1,
    )
    span = EXPECTED[2025][1]
    assert load_partition_spans()[2025] == (span, span)
    row = json.dumps([{"accident_year": "2025"}]).encode()
    exact_body = row + b" " * (span - len(row))
    meta_url = entry.url.removesuffix("/exports/json")
    plan_url = (
        meta_url
        + "/records?select=count%28%2A%29+as+n&group_by=year%28accident_year%29&limit=50"
    )

    def run(year: int, page_body: bytes, cache: Path):
        requested = []
        page_url = EXPORT + str(year)
        meta = _portal_meta(entry.publisher)
        meta["metas"]["default"]["records_count"] = 1
        plan = {
            "total_count": 1,
            "results": [{"year(accident_year)": year, "n": 1}],
        }
        bodies = {
            meta_url: json.dumps(meta).encode(),
            plan_url: json.dumps(plan).encode(),
            page_url: page_body,
        }

        def transport(url: str):
            requested.append(url)
            if url not in bodies:
                pytest.fail(f"unexpected invented transport request: {url}")
            return _ok(url, bodies[url])

        cache.mkdir(parents=True)
        outcome = run_build(
            (entry,), transport, cache, _clock, _sleep, _fetch_only=True
        )
        return outcome, requested, page_url

    passed, _, _ = run(2025, exact_body, tmp_path / "pass")
    assert passed.failure is None
    assert (tmp_path / "pass" / "accident").is_dir()

    over, _, _ = run(2025, exact_body + b" ", tmp_path / "over")
    assert over.failure is not None and over.failure.check == "metadata_bytes"
    assert any(
        line.startswith("FAIL accident ") and " metadata_bytes" in line
        for line in over.lines
    )
    assert not (tmp_path / "over" / "accident").exists()

    missing, requested, page_url = run(2019, row, tmp_path / "missing")
    assert (
        missing.failure is not None
        and missing.failure.check == "partition_byte_bound_unconfirmed"
    )
    assert page_url not in requested
    assert not (tmp_path / "missing" / "accident").exists()
