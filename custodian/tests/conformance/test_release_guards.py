"""One plant for each release reason that no earlier test names."""

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

import duckdb
from builders import write_release
from release_builders import finish_manifest, table_markers

from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.release_bind import release_id_of


def _reasons(
    release: Path,
    dependencies: ReleaseDependencies | None = None,
    nationality_groups: Sequence[str] | None = None,
) -> set[str]:
    report = check_release(release, dependencies, nationality_groups)
    return {entry.reason for entry in report.entries}


def _save(release: Path, document: dict[str, object]) -> None:
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")


def test_breakdown_carried_cohort_and_index(tmp_path: Path) -> None:
    breakdown = write_release(
        tmp_path / "breakdown",
        "protected",
        {"fact_lineage": [{"breakdown_key": "sex=female"}]},
    )
    assert "BREAKDOWN_DIMENSION" in _reasons(breakdown)
    carried = write_release(
        tmp_path / "carried",
        "protected",
        {
            "month_change": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01/2026-02",
                    "table_name": "resident_pay",
                    "measure": "net",
                    "status": "carried_forward",
                    "stayers": "1",
                    "joiners": "",
                    "leavers": "",
                    "stayer_wage_index": "",
                }
            ]
        },
    )
    assert "CARRIED_VALUE" in _reasons(carried)
    cohort = write_release(
        tmp_path / "cohort",
        "protected",
        {
            "month_change": [
                {
                    "table_name": "occupation_pay",
                    "status": "published",
                    "stayers": "1",
                }
            ]
        },
    )
    assert "COHORT_TABLE" in _reasons(cohort)
    zero = write_release(
        tmp_path / "zero",
        "protected",
        {
            "month_change": [
                {
                    "table_name": "resident_pay",
                    "status": "published",
                    "stayers": "0",
                    "joiners": "0",
                    "leavers": "0",
                }
            ]
        },
    )
    assert "COHORT_ZERO" in _reasons(zero)
    index = write_release(
        tmp_path / "index",
        "protected",
        {
            "release_unit": [{"unit_id": "unit-alpha", "unit_kind": "cell"}],
            "month_change": [
                {
                    "unit_id": "unit-alpha",
                    "table_name": "resident_pay",
                    "status": "published",
                    "stayer_wage_index": "1.0",
                }
            ],
        },
    )
    assert "INDEX_UNIT" in _reasons(index)


def test_manifest_item_shapes(tmp_path: Path) -> None:
    release = write_release(tmp_path / "manifest", "protected", {"grid_cell": []})
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["contracts"][0]["extra"] = "stand-in"
    _save(release, document)
    assert "CONTRACT_ITEM" in _reasons(release)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["contracts"] = document["contracts"][1:]
    _save(release, document)
    assert "CONTRACT_SET" in _reasons(release)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["engine_versions"] = {
        "duckdb": "2.0.0",
        "postgis_target": "3",
        "python": "3.11",
        "extra": "no",
    }
    _save(release, document)
    assert "ENGINE_VERSIONS" in _reasons(release)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["tables"][0]["extra"] = "stand-in"
    document["release_id"] = release_id_of(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "TABLE_ITEM" in _reasons(release)


def test_company_null_home_side_and_rule_rows(tmp_path: Path) -> None:
    company = write_release(
        tmp_path / "company",
        "protected",
        {
            "register_company_list": [
                {
                    "registration_number": "MAIN-REG-TOKEN",
                    "period": "2026-01",
                    "employee_count": "",
                    "suppression_reason_code": "",
                }
            ]
        },
    )
    assert "COUNT_REASON" in _reasons(
        company,
        dependencies=ReleaseDependencies(
            register_numbers=frozenset({"MAIN-REG-TOKEN"})
        ),
    )
    home = write_release(
        tmp_path / "home",
        "protected",
        {
            "release_unit": [{"unit_id": "unit-alpha", "unit_kind": "cell"}],
            "home_area_share": [
                {
                    "work_unit_id": "unit-alpha",
                    "home_unit_id": "unit-alpha",
                    "period": "2026-01",
                    "earner_count": "4",
                }
            ],
        },
    )
    assert "HOME_UNIT" in _reasons(home)
    side = write_release(
        tmp_path / "side",
        "protected",
        {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "band_from": "B01",
                    "band_to": "B01",
                    "irregular_count": "1",
                }
            ]
        },
    )
    assert "SIDE_COUNT" in _reasons(side)
    empty_rules = write_release(tmp_path / "rules", "protected", {"rules_version": []})
    assert "RULE_SET" in _reasons(empty_rules)
    wrong_version = write_release(
        tmp_path / "version",
        "protected",
        {
            "rules_version": [
                {
                    "rules_version_id": "other-rules",
                    "parameter_set": "shared",
                    "rule_code": "export_parameter_set",
                    "value": "B",
                    "unit": "set",
                    "description_en": "stand-in",
                }
            ]
        },
    )
    reasons = _reasons(wrong_version)
    assert "RULE_VERSION" in reasons
    assert "PARAMETER_SET_MISMATCH" in reasons


def test_presence_nulls_format_and_register_code(tmp_path: Path) -> None:
    published = write_release(
        tmp_path / "published",
        "protected",
        {
            "presence_count": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "segment": "resident",
                    "status": "published",
                    "estimate": "",
                    "low": "",
                    "high": "",
                    "suppression_reason_code": "",
                }
            ]
        },
    )
    reasons = _reasons(published)
    assert "PUBLISHED_PRESENCE" in reasons
    assert "PUBLISHED_VALUE" in reasons
    withheld = write_release(
        tmp_path / "withheld",
        "protected",
        {
            "presence_count": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "segment": "resident",
                    "status": "withheld",
                    "estimate": "1",
                    "low": "",
                    "high": "",
                    "suppression_reason_code": "BELOW_PANEL_MINIMUM",
                }
            ]
        },
    )
    assert "WITHHELD_VALUE" in _reasons(withheld)
    blank = write_release(
        tmp_path / "blank",
        "protected",
        {"suppression_reason": [{"code": "CARRIED_FORWARD", "label_en": ""}]},
    )
    assert "NULL_COLUMN" in _reasons(blank)
    foreign = write_release(tmp_path / "format", "protected", {"grid_cell": []})
    document = json.loads((foreign / "manifest.json").read_text(encoding="utf-8"))
    document["tables"][0]["file"] = "tables/grid_cell.csv"
    document["release_id"] = release_id_of(document)
    (foreign / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "FORMAT_NOT_PARQUET" in _reasons(foreign)
    coded = write_release(
        tmp_path / "graph",
        "protected",
        {"graph_node": [{"node_id": "node-alpha", "code": "MAIN-REG-TOKEN"}]},
    )
    report = check_release(
        coded, ReleaseDependencies(register_numbers=frozenset({"MAIN-REG-TOKEN"}))
    )
    assert "REGISTER_CODE" in {entry.reason for entry in report.entries}
    split = write_release(
        tmp_path / "split",
        "protected",
        {
            "presence_split": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "split_kind": "gender",
                    "split_value": "female",
                    "status": "published",
                    "count": "2",
                    "low": "1",
                }
            ]
        },
    )
    assert "SPLIT_RELEASE_COLUMN" in _reasons(split)
    traffic = write_release(
        tmp_path / "traffic",
        "protected",
        {"access_score": [{"mode": "walk", "traffic": "hourly"}]},
    )
    assert "TRAFFIC_MODE" in _reasons(traffic)


def test_a_split_nationality_outside_the_list_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "nationality",
        "protected",
        {
            "presence_split": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "split_kind": "nationality_group",
                    "split_value": "invented_group_missing",
                    "status": "published",
                    "count": "2",
                    "suppression_reason_code": "",
                }
            ]
        },
    )
    assert "NATIONALITY_NOT_IN_LIST" in _reasons(
        release, nationality_groups=("invented_group_alpha",)
    )


def test_a_nested_wage_bill_is_refused(tmp_path: Path) -> None:
    release = write_release(tmp_path / "nested", "protected", {"worker_pay": []})
    path = release / "tables" / "worker_pay.parquet"
    marks = table_markers("worker_pay")
    target = str(path).replace("'", "''")
    duckdb.connect().execute(
        "COPY (SELECT 'unit-alpha' AS unit_id, '2026-01' AS period, 'net' AS measure, "
        "'ALL' AS band_from, 'ALL' AS band_to, 4::BIGINT AS earner_count, "
        "[{'worker': 'worker-alpha', 'net': 3000}] AS wage_bill, "
        "CAST(NULL AS BIGINT) AS deployed_elsewhere_count, "
        "CAST(NULL AS BIGINT) AS irregular_count, "
        f"'{marks['origin']}' AS origin, "
        f"'{marks['generator_name']}' AS generator_name, "
        f"'{marks['generator_version']}' AS generator_version) TO '{target}' "
        "(FORMAT parquet, KV_METADATA {"
        f"origin: '{marks['origin']}', "
        f"generator_name: '{marks['generator_name']}', "
        f"generator_version: '{marks['generator_version']}'"
        "})"
    )
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in document["tables"]:
        if item["name"] == "worker_pay":
            item["sha256"] = digest
            item["row_count"] = 1
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "PARQUET_TYPE" in _reasons(release)


def test_a_source_or_artefact_item_with_an_extra_key_is_refused(tmp_path: Path) -> None:
    release = write_release(tmp_path / "items", "protected", {"grid_cell": []})
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["sources"] = [
        {
            "source_id": "source-alpha",
            "url": "https://example.invalid/page",
            "licence": "stand-in",
            "retrieved_on": "2026-01-01",
            "sha256": "ab" * 32,
            "publisher": "stand-in publisher",
            "title": "stand-in dataset",
            "licence_basis": "owner_decision",
            "extra": "no",
        }
    ]
    _save(release, document)
    assert "SOURCE_ITEM" in _reasons(release)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["sources"] = []
    document["artefacts"] = [
        {"path": "artefacts/note.txt", "sha256": "ab" * 32, "extra": "no"}
    ]
    _save(release, document)
    assert "ARTEFACT_ITEM" in _reasons(release)
