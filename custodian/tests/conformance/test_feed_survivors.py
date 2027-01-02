"""Feed refusals and counts missing from the S4-T01 mutation baseline.

Empty invented movement bundles isolate bundle checks from row predicates. All
report entries, including requirement, reason, count and verdict, are compared.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from builders import GROUPS, write_parquet
from feed_builders import mobility_feed, rehash

from eii_custodian.conformance import feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.readers import ParquetReader
from eii_custodian.conformance.report import Entry, Report
from eii_custodian.conformance.tally import Tally


def assert_report(report: Report, expected: list[Entry]) -> None:
    assert report.entries == tuple(expected)
    dropped = expected == [Entry("DAT-10", "REPORT_VALUE_SUPPRESSED", 1, "refuse")]
    assert report.evidence_class == ("suppressed" if dropped else "feed")
    assert report.verdict == ("refuse" if expected else "pass")


def empty_bundle(
    directory: Path, *, file_override: dict[str, str] | None = None
) -> Path:
    return mobility_feed(
        directory,
        presence=[],
        flows=[],
        presence_split=[],
        od_split=[],
        file_override=file_override,
    )


def manifest(bundle: Path) -> dict[str, Any]:
    return json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))


def save_manifest(bundle: Path, document: object) -> None:
    (bundle / "feed_manifest.json").write_text(json.dumps(document), encoding="utf-8")


def checked(bundle: Path, contract: str = "mobility.v1") -> Report:
    return feed.check_feed(
        bundle,
        contract,
        bundle.parent / "main.csv",
        bundle.parent / "fc.csv",
        None,
        nationality_groups=GROUPS,
    )


@pytest.mark.parametrize(
    ("location", "contract", "reason"),
    [
        ("data/vault/invented", "mobility.v1", "VAULT_PATH"),
        ("absent", "invented.v1", "UNKNOWN_CONTRACT"),
        ("absent", "mobility.v1", "MISSING_FILE"),
    ],
)
def test_early_refusals_have_exact_report_envelope(
    tmp_path: Path, location: str, contract: str, reason: str
) -> None:
    # The vault-shaped path is never created or read: the guard must refuse it.
    assert_report(
        checked(tmp_path / location, contract), [Entry("DAT-09", reason, 1, "refuse")]
    )


@pytest.mark.parametrize("payload", ["{", "[]", "null", '"invented"'])
def test_unparseable_and_nonobject_manifests(tmp_path: Path, payload: str) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    (bundle / "feed_manifest.json").write_text(payload, encoding="utf-8")
    assert_report(checked(bundle), [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")])


@pytest.mark.parametrize(
    ("changes", "removed", "expected"),
    [
        (
            {"contract": "invented.v1"},
            (),
            [Entry("DAT-09", "CONTRACT_MISMATCH", 1, "refuse")],
        ),
        (
            {},
            ("contract_revision",),
            [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")],
        ),
        (
            {"reference_period": ""},
            ("contract_revision",),
            [
                Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse"),
                Entry("DAT-05", "NO_REFERENCE_PERIOD", 1, "refuse"),
                Entry("DAT-06", "COVERAGE_PERIOD", 1, "refuse"),
            ],
        ),
        ({"produced_at": ""}, (), [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")]),
        (
            {"contract_revision": ""},
            (),
            [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")],
        ),
        ({"contract_revision": "XXXX"}, (), []),
        (
            {"reference_period": "2026-02/2026-01"},
            (),
            [
                Entry("DAT-05", "PERIOD_REVERSED", 1, "refuse"),
                Entry("DAT-06", "COVERAGE_PERIOD", 1, "refuse"),
            ],
        ),
        (
            {"reference_period": None},
            (),
            [
                Entry("DAT-05", "NO_REFERENCE_PERIOD", 1, "refuse"),
                Entry("DAT-06", "COVERAGE_PERIOD", 1, "refuse"),
            ],
        ),
        (
            {"adapter": " Synthetic "},
            (),
            [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")],
        ),
        ({"adapter": None}, (), [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")]),
        ({"adapter": ""}, (), [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")]),
        ({}, ("seed",), [Entry("DAT-09", "SEED_MISSING", 1, "refuse")]),
        (
            {},
            ("reference_period",),
            [
                Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse"),
                Entry("DAT-06", "COVERAGE_PERIOD", 1, "refuse"),
            ],
        ),
    ],
)
def test_manifest_fields_report_exact_defects(
    tmp_path: Path,
    changes: dict[str, object],
    removed: tuple[str, ...],
    expected: list[Entry],
) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    document.update(changes)
    for field in removed:
        del document[field]
    save_manifest(bundle, document)
    assert_report(checked(bundle), expected)


@pytest.mark.parametrize(
    ("tables", "expected"),
    [
        (
            None,
            [
                Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse"),
                Entry("DAT-09", "MISSING_FILE", 1, "refuse"),
            ],
        ),
        (
            ["invented"],
            [
                Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse"),
                Entry("DAT-09", "MISSING_FILE", 1, "refuse"),
            ],
        ),
    ],
)
def test_table_list_shape_is_reported(
    tmp_path: Path, tables: object, expected: list[Entry]
) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    document["tables"] = tables
    save_manifest(bundle, document)
    assert_report(checked(bundle), expected)


@pytest.mark.parametrize("mode", ["duplicate", "unknown", "nameless"])
def test_listed_extra_and_duplicate_tables(tmp_path: Path, mode: str) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    extra = dict(document["tables"][0])
    if mode == "unknown":
        extra["name"] = "invented"
    elif mode == "nameless":
        del extra["name"]
    document["tables"].append(extra)
    save_manifest(bundle, document)
    assert_report(checked(bundle), [Entry("DAT-09", "EXTRA_FILE", 1, "refuse")])


@pytest.mark.parametrize("mode", ["unlisted", "absent", "unreadable", "short"])
def test_table_read_failures_keep_their_requirement(tmp_path: Path, mode: str) -> None:
    bundle = empty_bundle(
        tmp_path / "feed",
        file_override={"presence_hourly": "presence_hourly.csv"}
        if mode != "unlisted"
        else None,
    )
    document = manifest(bundle)
    path = bundle / document["tables"][0]["file"]
    if mode == "unlisted":
        document["tables"] = document["tables"][1:]
        save_manifest(bundle, document)
    elif mode == "absent":
        path.unlink()
    elif mode == "unreadable":
        path.write_bytes(b"\xff")
    else:
        path.write_text(
            path.read_text(encoding="utf-8") + "invented\n", encoding="utf-8"
        )
    rule, reason = {
        "unlisted": ("DAT-09", "MISSING_FILE"),
        "absent": ("DAT-09", "MISSING_FILE"),
        "unreadable": ("DAT-08", "UNREADABLE"),
        "short": ("DAT-08", "ROW_WIDTH"),
    }[mode]
    assert_report(checked(bundle), [Entry(rule, reason, 1, "refuse")])


def test_a_failed_table_does_not_hide_later_defects(tmp_path: Path) -> None:
    bundle = empty_bundle(
        tmp_path / "feed",
        file_override={
            "presence_hourly": "presence_hourly.csv",
            "od_hourly": "od_hourly.csv",
        },
    )
    document = manifest(bundle)
    (bundle / document["tables"][0]["file"]).unlink()
    (bundle / document["tables"][1]["file"]).write_bytes(b"\xff")
    assert_report(
        checked(bundle),
        [
            Entry("DAT-09", "MISSING_FILE", 1, "refuse"),
            Entry("DAT-08", "UNREADABLE", 1, "refuse"),
        ],
    )


def test_an_unlocated_table_does_not_hide_later_defects(tmp_path: Path) -> None:
    bundle = empty_bundle(
        tmp_path / "feed",
        file_override={
            "presence_hourly": "presence_hourly.csv",
            "od_hourly": "od_hourly.csv",
        },
    )
    document = manifest(bundle)
    missing, unreadable = (bundle / item["file"] for item in document["tables"][:2])
    document["tables"] = document["tables"][1:]
    save_manifest(bundle, document)
    missing.unlink()
    unreadable.write_bytes(b"\xff")
    assert_report(
        checked(bundle),
        [
            Entry("DAT-09", "MISSING_FILE", 1, "refuse"),
            Entry("DAT-08", "UNREADABLE", 1, "refuse"),
        ],
    )


@pytest.mark.parametrize(
    ("relative", "expected"),
    [
        (
            None,
            [
                Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse"),
                Entry("DAT-09", "EXTRA_FILE", 1, "refuse"),
            ],
        ),
        (
            "../invented.csv",
            [
                Entry("DAT-09", "PATH_OUTSIDE_BUNDLE", 1, "refuse"),
                Entry("DAT-09", "EXTRA_FILE", 1, "refuse"),
            ],
        ),
    ],
)
def test_locating_a_bad_listed_path(
    tmp_path: Path, relative: object, expected: list[Entry]
) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    document["tables"][0]["file"] = relative
    save_manifest(bundle, document)
    assert_report(checked(bundle), expected)


@pytest.mark.parametrize("suffix", [".csv", ".parquet"])
def test_unlisted_fallback_reads_both_formats(tmp_path: Path, suffix: str) -> None:
    # check_feed refuses the missing manifest item; direct _locate also proves
    # the discovered path, which is deliberately not exposed in a report.
    path = tmp_path / ("presence_hourly" + suffix)
    path.write_bytes(b"")
    tally = Tally()
    assert feed._locate(tmp_path, "presence_hourly", (), tally) == (path, None)
    assert tally.entries() == []


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("sha256", None, "MANIFEST_INVALID"),
        ("sha256", "invented-mismatch", "HASH_MISMATCH"),
        ("row_count", None, "MANIFEST_INVALID"),
        ("row_count", True, "MANIFEST_INVALID"),
        ("row_count", 2, "ROW_COUNT_MISMATCH"),
    ],
)
def test_hash_and_count_defects_are_exact(
    tmp_path: Path, field: str, value: object, reason: str
) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    document["tables"][0][field] = value
    save_manifest(bundle, document)
    assert_report(checked(bundle), [Entry("DAT-09", reason, 1, "refuse")])


@pytest.mark.parametrize(
    ("header", "reason"),
    [
        ("invented", "HEADER_MISSING"),
        (
            "observation_end,observation_start,cell,day_type,summer,hour,segment,panel_devices,expansion_factor,expanded_presence",
            "HEADER_MISMATCH",
        ),
        (
            "invented,observation_end,cell,day_type,summer,hour,segment,panel_devices,expansion_factor,expanded_presence",
            "HEADER_MISSING",
        ),
    ],
)
def test_csv_header_refusals(tmp_path: Path, header: str, reason: str) -> None:
    bundle = empty_bundle(
        tmp_path / "feed", file_override={"presence_hourly": "presence_hourly.csv"}
    )
    if reason == "HEADER_MISMATCH":
        header += ",origin,generator_name,generator_version"
    (bundle / "presence_hourly.csv").write_text(header + "\n", encoding="utf-8")
    rehash(bundle, "presence_hourly")
    assert_report(
        checked(bundle),
        [
            Entry("DAT-173", "MARKER_MISSING", 1, "refuse"),
            Entry("DAT-173", "MARKER_MISSING_FILE", 1, "refuse"),
            Entry("DAT-08", reason, 1, "refuse"),
        ],
    )


def test_parquet_missing_header_has_mismatch_reason(tmp_path: Path) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    (bundle / manifest(bundle)["tables"][0]["file"]).unlink()
    write_parquet(
        bundle / "presence_hourly.parquet",
        ("invented",),
        [],
        metadata=CONTRACT_MARKERS["mobility.v1"],
    )
    document = manifest(bundle)
    document["tables"][0]["file"] = "presence_hourly.parquet"
    save_manifest(bundle, document)
    assert_report(checked(bundle), [Entry("DAT-08", "HEADER_MISMATCH", 1, "refuse")])


def test_unknown_parquet_column_does_not_hide_known_type_defect(tmp_path: Path) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    (bundle / manifest(bundle)["tables"][0]["file"]).unlink()
    write_parquet(
        bundle / "presence_hourly.parquet",
        ("invented", "hour"),
        [],
        {"hour": "BOOLEAN"},
        metadata=CONTRACT_MARKERS["mobility.v1"],
    )
    document = manifest(bundle)
    document["tables"][0]["file"] = "presence_hourly.parquet"
    save_manifest(bundle, document)
    assert_report(
        checked(bundle),
        [
            Entry("DAT-08", "PARQUET_TYPE", 1, "refuse"),
            Entry("DAT-08", "HEADER_MISMATCH", 1, "refuse"),
        ],
    )


def test_parquet_type_zip_accepts_an_empty_physical_tuple() -> None:
    # Public CSV dispatch never calls _parquet_types. This helper's declared
    # tuple inputs allow unequal lengths; it checks their common columns.
    tally = Tally()
    feed._parquet_types({"properties": {}}, ("invented",), (), tally)
    assert tally.entries() == []


def test_an_empty_table_with_its_header_is_a_table_of_no_row(tmp_path: Path) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    tally = Tally()
    with ParquetReader() as reader:
        counts = feed._walk_feeds(
            bundle,
            "mobility.v1",
            manifest(bundle),
            "synthetic",
            tally,
            reader,
            None,
            None,
            frozenset(),
            frozenset(),
            "",
        )
    assert counts == {
        "presence_hourly": 0,
        "od_hourly": 0,
        "presence_split_hourly": 0,
        "od_split_hourly": 0,
    }
    assert tally.entries() == []
