"""A Public release holds no table of the privacy engine (document 03, DAT-70).

The five names are written out here and are never read from the suite: the
tables that the privacy engine writes and whose class is neither Protected nor
Simulated. The suite derives them from the writer that section 7.2 names.
"""

import json
from pathlib import Path

import pytest
from builders import write_release
from release_builders import FROM_RECORDS

from eii_custodian.conformance.constants import RELEASE_CATALOGUE
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.readers import read_parquet_table
from eii_custodian.conformance.release import _membership, check_release
from eii_custodian.conformance.release_checks import required_tables
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.tally import Tally

FIVE = (
    "release_unit",
    "unit_member",
    "rules_version",
    "suppression_reason",
    "survival_report",
)
# Document 03, DAT-70: held once named (DAT-154) or once built (DAT-157).
CONDITIONAL = frozenset(
    {
        "access_score_grid",
        "pub_venue_busyness",
        "pub_night_lights",
        "pub_place_fsq",
        "pub_pop_agesex_grid",
    }
)
FORBIDDEN = ("DAT-70", "PUBLIC_ONLY_FORBIDDEN_TABLE")
MISSING = ("DAT-70", "MISSING_TABLE")
LOADER_REASONS = frozenset({"forbidden_table_class", "privacy_written_table"})


def _pairs(report: Report) -> set[tuple[str, str]]:
    return {(entry.rule_id, entry.reason) for entry in report.entries}


def _manifest(release: Path) -> dict[str, object]:
    loaded = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _listed(release: Path) -> set[str]:
    tables = _manifest(release)["tables"]
    assert isinstance(tables, list)
    return {str(item["name"]) for item in tables}


def _lineage_tables(release: Path) -> set[str]:
    _header, rows, _physical = read_parquet_table(
        release / "tables" / "fact_lineage.parquet"
    )
    return {row["table_name"] for row in rows}


def _others(name: str) -> tuple[str, ...]:
    return tuple(other for other in FIVE if other != name)


def _loader_reason(document: dict[str, object]) -> str | None:
    """The reason main's loader refuses the manifest with, or None when it does not."""
    from eii_product.store.release_check import ReleaseRefusal, refuse_document

    try:
        refuse_document(document)
    except ReleaseRefusal as refusal:
        return refusal.reason
    return None


def test_the_public_only_specimen_holds_none_of_the_five_and_passes(
    tmp_path: Path,
) -> None:
    release = write_release(tmp_path / "public", "public_only", {}, complete=True)
    assert _pairs(check_release(release)) == set()
    assert _listed(release) & set(FIVE) == set()
    assert _lineage_tables(release) & set(FIVE) == set()


def test_a_public_only_release_without_the_five_passes(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "public", "public_only", {}, complete=True, omit=FIVE
    )
    assert _listed(release) & set(FIVE) == set()
    assert _pairs(check_release(release)) == set()


@pytest.mark.parametrize("name", FIVE)
def test_each_of_the_five_alone_is_refused_in_a_public_only_release(
    tmp_path: Path, name: str
) -> None:
    """One table of the privacy engine, with its lineage row; nothing else changes."""
    release = write_release(
        tmp_path / "public",
        "public_only",
        {name: []},
        complete=True,
        omit=_others(name),
    )
    assert _listed(release) & set(FIVE) == {name}
    assert name in _lineage_tables(release)
    assert _pairs(check_release(release)) == {FORBIDDEN}
    assert _loader_reason(_manifest(release)) == "privacy_written_table"


@pytest.mark.parametrize("name", FIVE)
def test_a_protected_release_without_one_of_the_five_is_refused(
    tmp_path: Path, name: str
) -> None:
    """One table taken away, with its lineage row; nothing else changes."""
    release = write_release(
        tmp_path / "protected", "protected", {}, complete=True, omit=(name,)
    )
    assert _listed(release) & set(FIVE) == set(_others(name))
    assert name not in _lineage_tables(release)
    assert _pairs(check_release(release)) == {MISSING}


def test_what_each_release_kind_must_hold() -> None:
    """Protected stays whole: every catalogue table but the conditional five."""
    public = required_tables("public_only", ReleaseDependencies())
    protected = required_tables("protected", ReleaseDependencies())
    assert public & set(FIVE) == frozenset()
    assert RELEASE_CATALOGUE - protected == CONDITIONAL
    assert set(FIVE) <= protected
    assert public < protected


def _suite_refuses(name: str) -> bool:
    tally = Tally()
    _membership(
        "public_only",
        {name: ()},
        ReleaseDependencies(access_score_grid_named=True),
        tally,
    )
    pairs = {(entry.rule_id, entry.reason) for entry in tally.entries()}
    assert pairs <= {FORBIDDEN}, name
    return bool(pairs)


def _loader_document(name: str, manifest_class: str) -> dict[str, object]:
    """A public_only manifest of one table, in the closed shape the loader reads."""
    return {
        "artefacts": [],
        "build_id": "stand-in-build",
        "built_at": "2026-01-31T00:00:00Z",
        "code_version": "cd" * 20,
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3",
            "python": "3.11",
        },
        "release_contract_version": "release.v1",
        "release_id": "ab" * 32,
        "release_kind": "public_only",
        "rules_version_id": "stand-in-rules",
        "sources": [],
        "tables": [
            {
                "file": f"tables/{name}.parquet",
                "grain": "stand-in",
                "name": name,
                "provenance_class": manifest_class,
                "row_count": 0,
                "schema_sha256": "00" * 32,
                "sha256": "00" * 32,
            }
        ],
    }


def _loader_refuses(name: str, manifest_class: str) -> bool:
    reason = _loader_reason(_loader_document(name, manifest_class))
    assert reason is None or reason in LOADER_REASONS, (name, reason)
    return reason is not None


def test_the_suite_and_the_loader_refuse_the_same_tables_in_a_public_only_release() -> (
    None
):
    """Main's rule beside the suite's, each computed from its own code."""
    from eii_core.manifest import CATALOGUE

    loader = {
        table.name
        for table in CATALOGUE
        if _loader_refuses(table.name, table.manifest_class)
    }
    suite = {name for name in sorted(RELEASE_CATALOGUE) if _suite_refuses(name)}
    assert suite == loader
    assert set(FIVE) <= suite


def test_the_loader_accepts_the_manifest_of_the_public_only_specimen(
    tmp_path: Path,
) -> None:
    """The suite's passing specimen is in the shape main's loader reads."""
    release = write_release(tmp_path / "public", "public_only", {}, complete=True)
    assert _loader_reason(_manifest(release)) is None


def test_the_protected_specimen_calls_no_lineage_of_the_record_tables_public(
    tmp_path: Path,
) -> None:
    """DAT-105: a lineage row lists the input class that fed the table.

    The privacy engine writes these three tables from the generated records,
    so their lineage in the `protected` specimen is `synthetic`, not `public`.
    """
    release = write_release(tmp_path / "protected", "protected", {}, complete=True)
    _header, lineage, _physical = read_parquet_table(
        release / "tables" / "fact_lineage.parquet"
    )
    classes = {
        row["table_name"]: row["input_class"]
        for row in lineage
        if row["table_name"] in FROM_RECORDS
    }
    assert classes == dict.fromkeys(FROM_RECORDS, "synthetic")
    assert _pairs(check_release(release)) == set()
