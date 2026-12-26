"""Feed bundle, manifest and column plants from the internal review."""

import hashlib
import json
from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    PERSON,
    SALARY_FILE,
    employment_row,
    write_bundle,
)
from test_review_feed import (
    _bundle,
    _catalogue,
    _kinds,
    _mobility,
    _presence,
    _reasons,
    _split,
)

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth


def _manifest(bundle: Path) -> dict[str, object]:
    return json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))


def _write_manifest(bundle: Path, manifest: dict[str, object]) -> None:
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_a_listed_fifth_table_is_an_extra_file(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    path = bundle / "device_trace.csv"
    path.write_text("device_id\nDEVICE-7731-AAQ\n", encoding="utf-8")
    manifest = _manifest(bundle)
    tables = manifest["tables"]
    assert isinstance(tables, list)
    tables.append(
        {
            "name": "device_trace",
            "file": "device_trace.csv",
            "format": "csv",
            "row_count": 1,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    )
    _write_manifest(bundle, manifest)
    assert "EXTRA_FILE" in _reasons(_mobility(bundle, catalogue))


def test_a_same_stem_second_file_is_an_extra_file(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    (bundle / "od_hourly.bak").write_text(
        "device_id\nDEVICE-7731-AAQ\n", encoding="utf-8"
    )
    assert "EXTRA_FILE" in _reasons(_mobility(bundle, catalogue))


def test_a_subfolder_is_an_extra_file(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    (bundle / "raw").mkdir()
    (bundle / "raw" / "trace.csv").write_text(
        "device_id\nDEVICE-7731-AAQ\n", encoding="utf-8"
    )
    assert "EXTRA_FILE" in _reasons(_mobility(bundle, catalogue))


def test_an_unlisted_file_is_an_extra_file(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    (bundle / "notes.txt").write_text("stand in\n", encoding="utf-8")
    assert "EXTRA_FILE" in _reasons(_mobility(bundle, catalogue))


def test_a_table_missing_from_manifest_and_folder_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    manifest = _manifest(bundle)
    item = next(item for item in manifest["tables"] if item["name"] == "od_hourly")
    (bundle / item["file"]).unlink()
    tables = manifest["tables"]
    assert isinstance(tables, list)
    manifest["tables"] = [
        item
        for item in tables
        if isinstance(item, dict) and item.get("name") != "od_hourly"
    ]
    _write_manifest(bundle, manifest)
    assert "MISSING_FILE" in _reasons(_mobility(bundle, catalogue))


def test_a_manifest_without_sha256_or_row_count_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    for field in ("sha256", "row_count"):
        bundle = _bundle(tmp_path / field, _presence(), [])
        manifest = _manifest(bundle)
        tables = manifest["tables"]
        assert isinstance(tables, list)
        for item in tables:
            assert isinstance(item, dict)
            del item[field]
        _write_manifest(bundle, manifest)
        assert "MANIFEST_INVALID" in _reasons(_mobility(bundle, catalogue))


def _retouch(bundle: Path, name: str, line: str) -> None:
    path = bundle / name
    rows = path.read_text(encoding="utf-8").splitlines()
    rows[1] = line
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    manifest = _manifest(bundle)
    tables = manifest["tables"]
    assert isinstance(tables, list)
    for item in tables:
        assert isinstance(item, dict)
        if item.get("file") == name:
            payload = path.read_bytes()
            item["sha256"] = hashlib.sha256(payload).hexdigest()
    _write_manifest(bundle, manifest)


def test_an_over_long_csv_row_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    path = bundle / "presence_hourly.csv"
    first = path.read_text(encoding="utf-8").splitlines()[1]
    _retouch(bundle, "presence_hourly.csv", first + ",DEVICE-7731-AAQ")
    assert "ROW_WIDTH" in _reasons(_mobility(bundle, catalogue))


def test_a_short_csv_row_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    path = bundle / "presence_hourly.csv"
    cells = path.read_text(encoding="utf-8").splitlines()[1].split(",")
    _retouch(bundle, "presence_hourly.csv", ",".join(cells[:-1]))
    assert "ROW_WIDTH" in _reasons(_mobility(bundle, catalogue))


def test_a_non_numeric_split_count_is_a_schema_refusal(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    splits = _kinds("age_band", "15-24")
    splits[0]["count"] = "abc"
    bundle = _bundle(tmp_path / "feed", _presence(), splits)
    report = _mobility(bundle, catalogue)
    assert report.verdict == "refuse"
    assert "SCHEMA_REJECTED" in _reasons(report)


def test_a_non_numeric_expanded_presence_is_a_schema_refusal(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    presence = _presence()
    presence[0]["expanded_presence"] = "n/a"
    bundle = _bundle(tmp_path / "feed", presence, [])
    report = _mobility(bundle, catalogue)
    assert report.verdict == "refuse"
    assert "SCHEMA_REJECTED" in _reasons(report)


def test_a_listed_file_that_is_absent_is_a_missing_file(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "residence",
        "residence.v1",
        {
            "residence": [
                {
                    "as_of_date": "2026-01-31",
                    "person_id": PERSON,
                    "residence_cell": CELL,
                    "cell_status": "resolved",
                    "housing_class": "family_housing",
                }
            ]
        },
    )
    (bundle / "residence.csv").unlink()
    report = check_feed(
        bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert report.verdict == "refuse"
    assert "MISSING_FILE" in _reasons(report)


def test_a_folded_adapter_name_is_an_invalid_manifest(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(employer_sector="government_department")]},
        adapter="Synthetic",
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        FeedDependencies(
            register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),)
        ),
        GROUPS,
    )
    assert "MANIFEST_INVALID" in _reasons(report)


def test_an_empty_adapter_is_an_invalid_manifest(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    manifest = _manifest(bundle)
    manifest["adapter"] = ""
    _write_manifest(bundle, manifest)
    report = check_feed(
        bundle, "employment.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert "MANIFEST_INVALID" in _reasons(report)


def test_a_nullable_money_zero_with_a_decimal_is_an_omission(
    tmp_path: Path,
) -> None:
    dependencies = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),)
    )
    for allowance in ("0.00", "0.0"):
        bundle = write_bundle(
            tmp_path / allowance,
            "wages.v1",
            {
                "salary_file": [
                    {
                        "file_id": SALARY_FILE,
                        "employer_establishment_id": ESTABLISHMENT,
                        "salary_month": "2026-01",
                        "file_created_at": "2026-01-31T00:00:00Z",
                        "total_salaries": "3000.00",
                        "record_count": "1",
                        "sif_version": "1",
                    }
                ],
                "salary_record": [
                    {
                        "file_id": SALARY_FILE,
                        "record_sequence": "1",
                        "person_id": PERSON,
                        "payment_frequency": "M",
                        "working_days": "22",
                        "net_salary": "3000.00",
                        "basic_salary": "2500.00",
                        "extra_hours": "0",
                        "extra_income": "500.00",
                        "deductions": "0",
                        "payment_type": "normal",
                        "housing_allowance": allowance,
                    }
                ],
            },
        )
        report = check_feed(
            bundle,
            "wages.v1",
            tmp_path / "a.csv",
            tmp_path / "b.csv",
            None,
            dependencies,
        )
        assert "OMISSION_AS_ZERO" in _reasons(report)


def test_an_empty_reference_period_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    manifest = _manifest(bundle)
    manifest["reference_period"] = ""
    _write_manifest(bundle, manifest)
    assert "NO_REFERENCE_PERIOD" in _reasons(_mobility(bundle, catalogue))


def test_a_malformed_reference_period_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    manifest = _manifest(bundle)
    manifest["reference_period"] = "2026-13"
    _write_manifest(bundle, manifest)
    assert "NO_REFERENCE_PERIOD" in _reasons(_mobility(bundle, catalogue))


def test_a_null_contract_revision_is_an_invalid_manifest(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), [])
    manifest = _manifest(bundle)
    manifest["contract_revision"] = None
    _write_manifest(bundle, manifest)
    assert "MANIFEST_INVALID" in _reasons(_mobility(bundle, catalogue))


def test_a_worker_nationality_outside_the_injected_list_is_refused(
    tmp_path: Path,
) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(nationality_group="group_unknown")]},
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        FeedDependencies(
            register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),)
        ),
        GROUPS,
    )
    assert "NATIONALITY_NOT_IN_LIST" in _reasons(report)


def test_a_movement_nationality_outside_the_injected_list_is_refused(
    tmp_path: Path,
) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(
        tmp_path / "feed", _presence(), _kinds("nationality_group", "group_unknown")
    )
    assert "NATIONALITY_NOT_IN_LIST" in _reasons(_mobility(bundle, catalogue))


def test_a_kept_cell_with_one_segment_below_the_floor_is_an_orphan(
    tmp_path: Path,
) -> None:
    catalogue = _catalogue(tmp_path)
    presence = _presence("25", "20")
    presence[0]["panel_devices"] = "19"
    splits = [
        _split("age_band", "15-24"),
        _split("gender", "male"),
        _split("nationality_group", GROUPS[0]),
    ]
    bundle = _bundle(tmp_path / "feed", presence, splits)
    assert "SPLIT_ORPHAN_CELL" in _reasons(_mobility(bundle, catalogue))
