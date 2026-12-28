"""Plants for the release registry: one break, one named reason."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from builders import write_parquet, write_release
from release_builders import finish_manifest, rule_value, table_markers

from eii_custodian.conformance.constants import PARAMETER_SET_RULES, SHARED_RULES
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.release_bind import (
    protected_sha256_of,
    release_id_of,
    schema_sha256,
)
from eii_custodian.conformance.release_tables import REGISTRY


def _reasons(
    release: Path,
    dependencies: ReleaseDependencies | None = None,
    nationality_groups: Sequence[str] | None = None,
) -> set[str]:
    report = check_release(release, dependencies, nationality_groups)
    return {entry.reason for entry in report.entries}


def _presence(estimate: str = "2") -> list[dict[str, str]]:
    return [
        {
            "unit_id": "unit-alpha",
            "day_type": "weekday",
            "hour": "8",
            "summer": "false",
            "segment": segment,
            "status": "published",
            "estimate": estimate,
            "low": estimate,
            "high": estimate,
            "suppression_reason_code": "",
        }
        for segment in ("resident", "worker", "visitor")
    ]


def _rewrite(release: Path) -> None:
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    finish_manifest(document)
    path.write_text(json.dumps(document), encoding="utf-8")


def _rules(base: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    groups = (
        ("A", PARAMETER_SET_RULES),
        ("B", PARAMETER_SET_RULES),
        ("shared", SHARED_RULES),
    )
    for parameter_set, codes in groups:
        for code in sorted(codes):
            value, unit = rule_value(code)
            if code == "round_movement":
                value = base
            rows.append(
                {
                    "rules_version_id": "stand-in-rules",
                    "parameter_set": parameter_set,
                    "rule_code": code,
                    "value": value,
                    "unit": unit,
                    "description_en": "stand-in",
                }
            )
    return rows


CLOSED = tuple(
    sorted(
        name
        for name, table in REGISTRY.items()
        if not table.open and name != "release_manifest"
    )
)


@pytest.mark.parametrize("name", CLOSED)
def test_an_unlisted_column_is_refused(tmp_path: Path, name: str) -> None:
    header = (*(column.name for column in REGISTRY[name].columns), "not_a_column")
    release = write_release(
        tmp_path / name,
        "protected",
        {name: []},
        empty_columns={name: header},
    )
    assert "COLUMN_NOT_ALLOWED" in _reasons(release)


def test_an_open_table_may_carry_a_further_column(tmp_path: Path) -> None:
    header = (
        *(column.name for column in REGISTRY["pub_register_company"].columns),
        "further_field",
    )
    release = write_release(
        tmp_path / "open",
        "public_only",
        {"pub_register_company": []},
        empty_columns={"pub_register_company": header},
    )
    assert "COLUMN_NOT_ALLOWED" not in _reasons(release)


def test_a_missing_column_is_refused(tmp_path: Path) -> None:
    header = tuple(
        column.name
        for column in REGISTRY["suppression_reason"].columns
        if column.name != "label_en"
    )
    release = write_release(
        tmp_path / "short",
        "protected",
        {"suppression_reason": []},
        empty_columns={"suppression_reason": header},
    )
    assert "MISSING_COLUMN" in _reasons(release)


def test_an_all_text_presence_file_is_refused(tmp_path: Path) -> None:
    rows = _presence()
    release = write_release(
        tmp_path / "text", "protected", {"presence_count": rows}, complete=True
    )
    columns = tuple(rows[0])
    path = release / "tables" / "presence_count.parquet"
    write_parquet(path, columns, rows, metadata=table_markers("presence_count"))
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in document["tables"]:
        if item["name"] == "presence_count":
            item["sha256"] = digest
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "PARQUET_TYPE" in _reasons(release)


def test_a_typed_release_passes(tmp_path: Path) -> None:
    release = write_release(tmp_path / "typed", "protected", {}, complete=True)
    assert check_release(release).verdict == "pass"


def test_a_public_source_category_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "labour",
        "public_only",
        {
            "pub_labour_sex_municipality": [
                {
                    "municipality_code": "area-alpha",
                    "period": "2026",
                    "sex": "source-category",
                    "indicator": "employed",
                    "value": "12.5000",
                    "unit": "persons",
                    "source_id": "source-alpha",
                }
            ]
        },
        complete=True,
    )
    assert "CLOSED_VALUE" in _reasons(release)


def test_hour_24_on_flow_hourly_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "flow",
        "protected",
        {
            "flow_hourly": [
                {
                    "origin_unit_id": "unit-alpha",
                    "destination_unit_id": "unit-beta",
                    "day_type": "weekday",
                    "hour": "24",
                    "summer": "false",
                    "estimate": "2",
                }
            ]
        },
        complete=True,
    )
    assert "HOUR_RANGE" in _reasons(release)


def test_a_withheld_split_day_type_outside_the_list_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "split",
        "protected",
        {
            "presence_split": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "brunch",
                    "hour": "8",
                    "summer": "false",
                    "split_kind": "gender",
                    "split_value": "female",
                    "status": "withheld",
                    "count": "",
                    "suppression_reason_code": "BELOW_PANEL_MINIMUM",
                }
            ]
        },
        complete=True,
    )
    assert "DAY_TYPE" in _reasons(release)


def test_arabic_digits_are_not_a_count(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "digits",
        "protected",
        {"presence_count": _presence("١٢")},
        complete=True,
    )
    assert "COUNT_TYPE" in _reasons(release)


def test_two_names_cannot_share_one_file(tmp_path: Path) -> None:
    release = write_release(tmp_path / "file", "protected", {}, complete=True)
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    first = document["tables"][0]
    second = dict(first)
    second["name"] = "grid_cell" if first["name"] != "grid_cell" else "release_unit"
    document["tables"].append(second)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "DUPLICATE_FILE" in _reasons(release)


def test_a_table_file_must_be_named_for_its_table(tmp_path: Path) -> None:
    release = write_release(tmp_path / "path", "protected", {}, complete=True)
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["tables"][0]["file"] = "tables/other.parquet"
    document["release_id"] = release_id_of(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "TABLE_PATH" in _reasons(release)


def test_a_file_outside_the_manifest_is_refused(tmp_path: Path) -> None:
    release = write_release(tmp_path / "extra", "protected", {}, complete=True)
    (release / "notes.txt").write_text("stand-in", encoding="utf-8")
    assert "EXTRA_FILE" in _reasons(release)


def test_an_artefact_hash_and_a_missing_artefact_are_refused(tmp_path: Path) -> None:
    release = write_release(tmp_path / "art", "protected", {}, complete=True)
    folder = release / "artefacts"
    folder.mkdir(exist_ok=True)
    target = folder / "note.txt"
    target.write_text("stand-in", encoding="utf-8")
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["artefacts"] = [{"path": "artefacts/note.txt", "sha256": "ab" * 32}]
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "ARTEFACT_HASH" in _reasons(release)
    document["artefacts"] = [{"path": "artefacts/missing.txt", "sha256": "ab" * 32}]
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "ARTEFACT_MISSING" in _reasons(release)


def test_provenance_schema_grain_and_identities_are_recomputed(tmp_path: Path) -> None:
    release = write_release(tmp_path / "ids", "protected", {}, complete=True)
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["tables"][0]["provenance_class"] = "public"
    document["release_id"] = release_id_of(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "PROVENANCE_CLASS" in _reasons(release)
    document["tables"][0]["provenance_class"] = REGISTRY[
        document["tables"][0]["name"]
    ].release_class
    document["tables"][0]["schema_sha256"] = "ab" * 32
    document["release_id"] = release_id_of(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "SCHEMA_SHA" in _reasons(release)
    document["tables"][0]["schema_sha256"] = schema_sha256(
        document["tables"][0]["name"]
    )
    document["tables"][0]["grain"] = "not-the-grain"
    document["release_id"] = release_id_of(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "GRAIN" in _reasons(release)
    document["tables"][0]["grain"] = REGISTRY[document["tables"][0]["name"]].grain
    document["window_key"] = "cd" * 32
    document["release_id"] = release_id_of(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "WINDOW_KEY_MISMATCH" in _reasons(release)
    _rewrite(release)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["protected_sha256"] = "ef" * 32
    document["release_id"] = release_id_of(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "PROTECTED_SHA_MISMATCH" in _reasons(release)
    document["protected_sha256"] = protected_sha256_of(document)
    document["release_id"] = "12" * 32
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "RELEASE_ID_MISMATCH" in _reasons(release)


def test_a_count_off_the_movement_base_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "base",
        "protected",
        {"rules_version": _rules("10"), "presence_count": _presence("7")},
        complete=True,
    )
    assert "ROUND_BASE" in _reasons(release)


def test_a_band_outside_b01_to_b12_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "band",
        "protected",
        {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "band_from": "B13",
                    "band_to": "B13",
                    "earner_count": "4",
                    "wage_bill": "",
                    "deployed_elsewhere_count": "",
                    "irregular_count": "",
                }
            ]
        },
        complete=True,
    )
    assert "BAND_VALUE" in _reasons(release)


def test_a_speed_ratio_outside_its_range_is_refused(tmp_path: Path) -> None:
    row = {
        "link_id": "link-alpha",
        "day_type": "weekday",
        "hour": "8",
        "summer": "false",
        "speed_ratio": "0",
        "volume_band": "vb1",
    }
    release = write_release(
        tmp_path / "speed", "protected", {"traffic_hourly": [row]}, complete=True
    )
    assert "RANGE_VALUE" in _reasons(release)
    row["speed_ratio"] = "7.500"
    release = write_release(
        tmp_path / "fast", "protected", {"traffic_hourly": [row]}, complete=True
    )
    assert "RANGE_VALUE" in _reasons(release)


def test_a_window_that_does_not_span_the_protected_months_is_refused(
    tmp_path: Path,
) -> None:
    release = write_release(
        tmp_path / "span",
        "protected",
        {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                    "wage_bill": "",
                    "deployed_elsewhere_count": "",
                    "irregular_count": "",
                }
            ]
        },
        window_period="2026-01/2026-03",
        complete=True,
    )
    assert "WINDOW_ENDS_MISMATCH" in _reasons(release)


def test_named_columns_keep_their_named_reasons(tmp_path: Path) -> None:
    registration = write_release(
        tmp_path / "registration",
        "public_only",
        {"pub_place": []},
        empty_columns={"pub_place": ("registration_number",)},
    )
    assert "REGISTRATION_COLUMN" in _reasons(registration)
    nationality = write_release(
        tmp_path / "nationality",
        "protected",
        {"release_unit": []},
        empty_columns={"release_unit": ("nationality_group",)},
    )
    assert "NATIONALITY_COLUMN" in _reasons(nationality)
    zone = write_release(
        tmp_path / "zone",
        "protected",
        {"worker_pay": []},
        empty_columns={"worker_pay": ("zone_code",)},
    )
    assert "ZONE_ON_PROTECTED" in _reasons(zone)
    company = write_release(
        tmp_path / "company",
        "protected",
        {
            "register_company_list": [
                {
                    "registration_number": "MAIN-REG-TOKEN",
                    "period": "2026-01",
                    "employee_count": "4",
                    "suppression_reason_code": "",
                }
            ]
        },
    )
    report = check_release(
        company, ReleaseDependencies(register_numbers=frozenset({"OTHER-REG-TOKEN"}))
    )
    assert "REGISTRATION_ABSENT" in {entry.reason for entry in report.entries}


def test_a_wage_bill_on_a_band_row_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "wage",
        "protected",
        {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                    "wage_bill": "100",
                    "deployed_elsewhere_count": "",
                    "irregular_count": "",
                }
            ]
        },
        complete=True,
    )
    assert "WAGE_PLACEMENT" in _reasons(release)


def test_a_company_row_off_the_last_month_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "company",
        "protected",
        {
            "register_company_list": [
                {
                    "registration_number": "MAIN-REG-TOKEN",
                    "period": "2026-01",
                    "employee_count": "4",
                    "suppression_reason_code": "",
                }
            ]
        },
        window_period="2026-01/2026-03",
        complete=True,
    )
    assert "COMPANY_PERIOD" in _reasons(
        release,
        dependencies=ReleaseDependencies(
            register_numbers=frozenset({"MAIN-REG-TOKEN"})
        ),
    )


def test_a_symlink_in_the_release_is_refused(tmp_path: Path) -> None:
    release = write_release(tmp_path / "link", "protected", {}, complete=True)
    (release / "alias.txt").symlink_to(release / "manifest.json")
    assert "SYMLINK" in _reasons(release)


def test_smaller_b_and_a_wrong_situation_value_are_refused(tmp_path: Path) -> None:
    rows = _rules("1")
    for row in rows:
        if row["parameter_set"] == "B" and row["rule_code"] == "round_movement":
            row["value"] = "1"
        if row["parameter_set"] == "A" and row["rule_code"] == "round_movement":
            row["value"] = "10"
        if row["rule_code"] == "situation_windows":
            row["value"] = "{}"
    release = write_release(
        tmp_path / "rules", "protected", {"rules_version": rows}, complete=True
    )
    reasons = _reasons(release)
    assert "RULE_VALUE" in reasons
