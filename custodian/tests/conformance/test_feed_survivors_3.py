"""Catalogue parsing and public report wiring for the remaining feed groups."""

import io
import json
from pathlib import Path

import pytest
from builders import (
    CELL,
    GROUPS,
    MAIN_NUMBER,
    write_bundle,
    write_catalogue,
    write_register,
)
from feed_builders import (
    catalogue,
    establishment,
    register_feed,
    residence_feed,
    residence_row,
)
from test_feed_survivors import (
    assert_report,
    checked,
    empty_bundle,
    manifest,
    save_manifest,
)
from walk_support import semantics

from eii_custodian.conformance import feed
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.tally import Tally


def ascii_default(encoding: str | None, _stacklevel: int = 2) -> str:
    """Model an ASCII locale without changing the process or its environment."""
    return "ascii" if encoding is None else encoding


def test_manifest_uses_utf8_even_with_an_ascii_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    document["contract_revision"] = "invented-révision"
    (bundle / "feed_manifest.json").write_text(
        json.dumps(document, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setattr(io, "text_encoding", ascii_default)
    assert_report(checked(bundle), [])


@pytest.mark.parametrize("newline", ["\r", "\r\n"])
def test_catalogue_preserves_embedded_newlines(tmp_path: Path, newline: str) -> None:
    # Values reach _catalogue's typed string inputs, even on a malformed
    # catalogue; the later resolution check refuses such a cell for release.
    path = tmp_path / "cells.csv"
    write_catalogue(
        path, ((CELL, "9", "true"), ("invented" + newline + "cell", "7", "false"))
    )
    tally = Tally()
    assert feed._catalogue(path, tally) == {
        CELL: ("9", "true"),
        "invented" + newline + "cell": ("7", "false"),
    }
    assert tally.entries() == []


def test_catalogue_uses_utf8_with_an_ascii_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "cells.csv"
    write_catalogue(path, (("invented-é", "9", "true"),))
    monkeypatch.setattr(io, "text_encoding", ascii_default)
    tally = Tally()
    assert feed._catalogue(path, tally) == {"invented-é": ("9", "true")}
    assert tally.entries() == []


@pytest.mark.parametrize(
    ("header", "line", "expected"),
    [
        ("resolution,in_greater_doha", "9,true", {"": ("9", "true")}),
        ("cell,in_greater_doha", "42,true", {"42": ("", "true")}),
        ("cell,resolution", "42,9", {"42": ("9", "")}),
    ],
)
def test_catalogue_absent_columns_have_blank_defaults(
    tmp_path: Path, header: str, line: str, expected: dict[str, tuple[str, str]]
) -> None:
    path = tmp_path / "cells.csv"
    path.write_text(header + "\n" + line + "\n", encoding="utf-8")
    tally = Tally()
    assert feed._catalogue(path, tally) == expected
    assert tally.entries() == []


def test_duplicate_catalogue_cell_keeps_original_and_reads_later_cell(
    tmp_path: Path,
) -> None:
    path = tmp_path / "cells.csv"
    write_catalogue(
        path, ((CELL, "9", "true"), (CELL, "7", "false"), ("43", "7", "false"))
    )
    tally = Tally()
    assert feed._catalogue(path, tally) == {CELL: ("9", "true"), "43": ("7", "false")}
    assert tally.entries() == [Entry("DAT-51", "CATALOGUE_DUPLICATE_CELL", 1, "refuse")]
    bundle = residence_feed(tmp_path / "feed", [residence_row()])
    assert_report(
        feed.check_feed(
            bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", path
        ),
        [Entry("DAT-51", "CATALOGUE_DUPLICATE_CELL", 1, "refuse")],
    )


@pytest.mark.parametrize(
    ("contract", "table", "column", "rule", "reason"),
    [
        ("residence.v1", "residence", "age", "DAT-141", "SEX_OR_GENDER_COLUMN"),
        ("residence.v1", "residence", "citizenship", "DAT-141", "NATIONALITY_COLUMN"),
        ("wages.v1", "salary_record", "worker_bank", "DAT-40", "WAGE_DENY_COLUMN"),
        ("residence.v1", "residence", "street", "DAT-50", "ADDRESS_COLUMN"),
        (
            "mobility.v1",
            "presence_hourly",
            "person_id",
            "DAT-61",
            "MOVEMENT_IDENTIFIER",
        ),
        (
            "employment.v1",
            "employment_spell",
            "worksite_cell",
            "DAT-33",
            "WORKSITE_COLUMN",
        ),
        ("mobility.v1", "presence_hourly", "invented_share", "DAT-169", "STORED_SHARE"),
    ],
)
def test_public_column_guard_reports_requirement_and_header_defect(
    tmp_path: Path, contract: str, table: str, column: str, rule: str, reason: str
) -> None:
    names = {
        "residence.v1": ("residence",),
        "employment.v1": ("employment_spell",),
        "wages.v1": ("salary_file", "salary_record"),
        "mobility.v1": (
            "presence_hourly",
            "od_hourly",
            "presence_split_hourly",
            "od_split_hourly",
        ),
    }
    bundle = write_bundle(
        tmp_path / "feed",
        contract,
        {name: [] for name in names[contract]},
        extra_columns={table: (column,)},
        file_override={table: table + ".csv"},
    )
    report = checked(bundle, contract)
    expected = [
        Entry("DAT-173", "MARKER_MISSING", 1, "refuse"),
        Entry("DAT-173", "MARKER_MISSING_FILE", 1, "refuse"),
        Entry(rule, reason, 1, "refuse"),
        Entry("DAT-08", "HEADER_MISSING", 1, "refuse"),
    ]
    assert_report(report, expected)


@pytest.mark.parametrize("source", ["main", "centre"])
def test_register_tokens_are_scrubbed_including_six_character_boundary(
    tmp_path: Path, source: str
) -> None:
    # These are invented stand-in register tokens, chosen to overlap a report
    # word. DAT-10 suppresses that report instead of leaking the token.
    write_register(tmp_path / "main.csv", ("PERIOD",) if source == "main" else ())
    write_register(tmp_path / "fc.csv", ("PERIOD",) if source == "centre" else ())
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    document["reference_period"] = ""
    save_manifest(bundle, document)
    assert_report(
        checked(bundle), [Entry("DAT-10", "REPORT_VALUE_SUPPRESSED", 1, "refuse")]
    )


def test_empty_reference_period_is_not_inferred_from_file_date(tmp_path: Path) -> None:
    bundle = residence_feed(tmp_path / "feed", [residence_row(as_of_date="")])
    cells = catalogue(tmp_path / "cells")
    report = feed.check_feed(
        bundle,
        "residence.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        cells,
        nationality_groups=GROUPS,
    )
    assert_report(
        report,
        [
            Entry("DAT-08", "SCHEMA_REJECTED", 2, "refuse"),
            Entry("DAT-05", "NO_REFERENCE_PERIOD", 1, "refuse"),
            Entry("DAT-05", "PERIOD_MONTH_MISSING", 1, "refuse"),
            Entry("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"),
        ],
    )


def test_missing_manifest_period_uses_a_blank_coverage_comparison(
    tmp_path: Path,
) -> None:
    bundle = empty_bundle(tmp_path / "feed")
    document = manifest(bundle)
    del document["reference_period"]
    save_manifest(bundle, document)
    coverage_path = bundle / "coverage.json"
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    coverage["reference_period"] = ""
    coverage_path.write_text(json.dumps(coverage), encoding="utf-8")
    assert_report(checked(bundle), [Entry("DAT-09", "MANIFEST_INVALID", 1, "refuse")])


@pytest.mark.parametrize(
    ("person_id", "rule", "reason"),
    [("N/A", "DAT-02", "PLACEHOLDER"), ("invented", "DAT-12", "IDENTIFIER_KIND")],
)
def test_public_identifier_refusals(
    tmp_path: Path, person_id: str, rule: str, reason: str
) -> None:
    bundle = residence_feed(tmp_path / "feed", [residence_row(person_id=person_id)])
    cells = catalogue(tmp_path / "cells")
    assert_report(
        feed.check_feed(
            bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", cells
        ),
        [
            Entry(rule, reason, 1, "refuse"),
            Entry("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"),
        ],
    )


@pytest.mark.parametrize(
    ("value", "absent", "expected"),
    [
        (
            "N/A",
            False,
            [
                Entry("DAT-02", "PLACEHOLDER", 1, "refuse"),
                Entry("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"),
            ],
        ),
        (
            MAIN_NUMBER,
            False,
            [
                Entry("DAT-12", "REGISTRATION_ABSENT", 1, "refuse"),
                Entry("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"),
            ],
        ),
        (MAIN_NUMBER, True, [Entry("DAT-12", "MISSING_REGISTER_FILE", 1, "refuse")]),
    ],
)
def test_public_registration_refusals(
    tmp_path: Path, value: str, absent: bool, expected: list[Entry]
) -> None:
    main, centre = tmp_path / "main.csv", tmp_path / "centre.csv"
    write_register(centre, ())
    if not absent:
        write_register(main, ())
    bundle = register_feed(
        tmp_path / "feed", establishment_rows=[establishment(registration_number=value)]
    )
    cells = catalogue(tmp_path / "cells")
    assert_report(
        feed.check_feed(
            bundle,
            "business_register.v1",
            main,
            centre,
            cells,
            nationality_groups=GROUPS,
        ),
        expected,
    )


def test_schema_defect_alone_quarantines_its_row() -> None:
    tally = Tally()
    row = residence_row(housing_class="invented")
    semantics(
        "residence.v1",
        "synthetic",
        {"residence": (row,)},
        {},
        FeedDependencies(),
        NationalityList(values=GROUPS),
        {CELL: ("9", "true")},
        frozenset(),
        frozenset(),
        (),
        "2026-01",
        tally,
    )
    assert tally.entries() == [Entry("DAT-08", "SCHEMA_REJECTED", 1, "refuse")]
    assert tally.quarantine == {("residence", 0)}
