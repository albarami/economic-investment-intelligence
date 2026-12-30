"""Plants for the round-2 findings F15 to F20. Each refusal is one defect."""

import hashlib
import json
from pathlib import Path

import duckdb
from builders import (
    CELL,
    ESTABLISHMENT,
    LEGAL,
    MAIN_NUMBER,
    SALARY_FILE,
    employment_row,
    ident,
    person,
    token,
    write_bundle,
    write_catalogue,
    write_register,
    write_release,
)
from release_builders import finish_manifest
from test_contract_plants import (
    _check_employment,
    _check_wages,
    _employment_dependencies,
    _wage_file,
    _wage_rows,
)
from test_fifth_specimen import COMPANY_A, COMPANY_B, _protected_tables

from eii_custodian.conformance import check_feed, check_release
from eii_custodian.conformance.models import (
    FeedDependencies,
    NationalityList,
    RegisterMonth,
    ReleaseDependencies,
)
from eii_custodian.conformance.readers import read_parquet_table
from eii_custodian.conformance.release import _values
from eii_custodian.conformance.release_bind import file_schema_sha256
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.tally import Tally

DEPS = ReleaseDependencies(register_numbers=frozenset({COMPANY_A, COMPANY_B}))
REVERSED = "2026-02/2026-01"
LONG = "2001-01/2026-01"
ONE = "2026-01/2026-01"
TWO = "2026-01/2026-02"
SOURCE_FIELDS = ("source_id", "url", "licence", "retrieved_on", "sha256")
VALID_SOURCE = {
    "source_id": "src-stand-in",
    "url": "https://example.invalid/stand-in",
    "licence": "stand-in licence",
    "retrieved_on": "2026-01-15",
    "sha256": "ab" * 32,
    "publisher": "stand-in publisher",
    "title": "stand-in dataset",
    "licence_basis": "owner_decision",
}


def _reasons(report: Report) -> set[str]:
    return {entry.reason for entry in report.entries}


def _release_reasons(release: Path) -> set[str]:
    return _reasons(check_release(release, DEPS))


def _source_release(tmp_path: Path, label: str, item: dict[str, object]) -> Path:
    release = write_release(
        tmp_path / label,
        "protected",
        _protected_tables(),
        window_period=TWO,
        complete=True,
    )
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["sources"] = [item]
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    return release


def _lineage(table: str, **overrides: str) -> dict[str, str]:
    row = {
        "lineage_id": f"lin_{table}",
        "table_name": table,
        "partition_id": "",
        "measure": "",
        "breakdown": "",
        "family_role": "",
        "source_id": "src-stand-in",
        "input_class": "simulated",
        "transform": "module.function@1",
        "rules_version_id": "",
    }
    row.update(overrides)
    return row


def _with_lineage(tmp_path: Path, label: str, row: dict[str, str]) -> Path:
    tables = _protected_tables()
    tables["fact_lineage"] = [row]
    return write_release(
        tmp_path / label,
        "protected",
        tables,
        window_period=TWO,
        complete=True,
    )


def _cover(contract: str, period: str, months: tuple[str, ...]) -> dict[str, object]:
    return {
        "contract": contract,
        "reference_period": period,
        "in_scope": "Invented stand-in coverage for the conformance suite.",
        "exclusions": [
            {
                "code": "outside",
                "description": "Not in the stand-in.",
                "estimated_share": None,
            }
        ],
        "exclusions_none_reason": None,
        "known_gaps": ["Employment gender: not drawn"]
        if contract == "employment.v1"
        else [],
        "months": [{"month": month, "status": "complete"} for month in months],
    }


def _employment_set(
    tmp_path: Path,
    label: str,
    period: str,
    months: tuple[str, ...],
    coverage_months: tuple[str, ...] | None = None,
) -> set[str]:
    rows = [employment_row(reference_month=month) for month in months]
    coverage = None
    if coverage_months is not None:
        coverage = _cover("employment.v1", period, coverage_months)
    bundle = write_bundle(
        tmp_path / label,
        "employment.v1",
        {"employment_spell": rows},
        reference_period=period,
        coverage=coverage,
    )
    report = _check_employment(bundle, tmp_path, _employment_dependencies(*months))
    return _reasons(report)


def _wage_set(
    tmp_path: Path,
    label: str,
    period: str,
    months: tuple[str, ...],
    coverage_months: tuple[str, ...] | None = None,
) -> set[str]:
    files: list[dict[str, str]] = []
    records: list[dict[str, str]] = []
    for index, month in enumerate(months):
        file_id = SALARY_FILE if index == 0 else ident("F", "ZT8KQ4WX")
        files.append(_wage_file(file_id=file_id, salary_month=month))
        records.append(_wage_rows(file_id=file_id))
    coverage = None
    if coverage_months is not None:
        coverage = _cover("wages.v1", period, coverage_months)
    bundle = write_bundle(
        tmp_path / label,
        "wages.v1",
        {"salary_file": files, "salary_record": records},
        reference_period=period,
        coverage=coverage,
    )
    dependencies = FeedDependencies(
        register_months=tuple(
            RegisterMonth(month, frozenset({ESTABLISHMENT})) for month in months
        )
    )
    return _reasons(_check_wages(bundle, tmp_path, dependencies))


def _residence_set(
    tmp_path: Path,
    label: str,
    period: str,
    dates: tuple[str, ...],
) -> set[str]:
    rows = [
        {
            "as_of_date": day,
            "person_id": person(index),
            "residence_cell": CELL,
            "cell_status": "resolved",
            "housing_class": "family_housing",
        }
        for index, day in enumerate(dates)
    ]
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    bundle = write_bundle(
        tmp_path / label,
        "residence.v1",
        {"residence": rows},
        reference_period=period,
    )
    return _reasons(
        check_feed(
            bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", cells
        )
    )


def _register_rows(day: str) -> dict[str, list[dict[str, str]]]:
    return {
        "legal_entity": [{"as_of_date": day, "legal_entity_id": LEGAL}],
        "establishment": [
            {
                "as_of_date": day,
                "establishment_id": ESTABLISHMENT,
                "legal_entity_id": LEGAL,
                "registration_number": MAIN_NUMBER,
                "trade_name": token("STAND", "IN", "FIRM"),
                "address_status": "resolved",
                "registered_cell": CELL,
                "licence_status": "active",
            }
        ],
        "establishment_activity": [
            {
                "as_of_date": day,
                "establishment_id": ESTABLISHMENT,
                "activity_code": "561000",
                "activity_text": "stand in",
                "is_primary": "true",
                "activity_basis": "register",
            }
        ],
    }


def _register_set(
    tmp_path: Path, label: str, period: str, days: tuple[str, ...]
) -> set[str]:
    tables: dict[str, list[dict[str, str]]] = {
        "legal_entity": [],
        "establishment": [],
        "establishment_activity": [],
    }
    for day in days:
        rows = _register_rows(day)
        for name, items in rows.items():
            tables[name].extend(items)
    main = tmp_path / "main.csv"
    centre = tmp_path / "centre.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(centre, ())
    cells = tmp_path / "register-cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    bundle = write_bundle(
        tmp_path / label,
        "business_register.v1",
        tables,
        reference_period=period,
    )
    return _reasons(check_feed(bundle, "business_register.v1", main, centre, cells))


def _drop(release: Path, table: str, column: str, value: str) -> None:
    source = release / "tables" / f"{table}.parquet"
    target = source.with_suffix(".next.parquet")
    escaped_source = str(source).replace("'", "''")
    escaped_target = str(target).replace("'", "''")
    duckdb.connect().execute(
        f"COPY (SELECT * FROM read_parquet('{escaped_source}') "
        f"WHERE {column} <> '{value}') TO '{escaped_target}' (FORMAT parquet)"
    )
    target.replace(source)
    header, rows, physical = read_parquet_table(source)
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    for item in document["tables"]:
        if item.get("name") != table:
            continue
        item["sha256"] = digest
        item["row_count"] = len(rows)
        item["schema_sha256"] = file_schema_sha256(table, header, physical)
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")


def test_a_valid_manifest_source_item_passes(tmp_path: Path) -> None:
    release = _source_release(tmp_path, "source-ok", dict(VALID_SOURCE))
    assert _release_reasons(release) == set()


def test_a_null_manifest_source_field_is_refused(tmp_path: Path) -> None:
    expected = {
        "source_id": {"MANIFEST_INVALID"},
        "url": {"MANIFEST_INVALID"},
        "licence": {"MANIFEST_INVALID"},
        "retrieved_on": {"MANIFEST_INVALID", "SOURCE_DATE"},
        "sha256": {"MANIFEST_INVALID", "SOURCE_SHA"},
    }
    for field in SOURCE_FIELDS:
        item = dict(VALID_SOURCE)
        item[field] = None
        release = _source_release(tmp_path, f"null-{field}", item)
        assert _release_reasons(release) == expected[field], field


def test_an_int_manifest_source_field_is_refused(tmp_path: Path) -> None:
    expected = {
        "source_id": {"MANIFEST_INVALID"},
        "url": {"MANIFEST_INVALID"},
        "licence": {"MANIFEST_INVALID"},
        "retrieved_on": {"MANIFEST_INVALID", "SOURCE_DATE"},
        "sha256": {"MANIFEST_INVALID", "SOURCE_SHA"},
    }
    for field in SOURCE_FIELDS:
        item = dict(VALID_SOURCE)
        item[field] = 4
        release = _source_release(tmp_path, f"int-{field}", item)
        assert _release_reasons(release) == expected[field], field


def test_presence_count_lineage_with_home_fields_is_refused(tmp_path: Path) -> None:
    release = _with_lineage(
        tmp_path,
        "presence-home",
        _lineage(
            "presence_count",
            partition_id="px_base",
            breakdown="none",
            family_role="single",
        ),
    )
    assert _release_reasons(release) == {"LINEAGE_FORM"}


def test_worker_pay_lineage_without_home_fields_is_refused(tmp_path: Path) -> None:
    release = _with_lineage(
        tmp_path,
        "worker-null",
        _lineage("worker_pay", measure="net", input_class="synthetic"),
    )
    assert _release_reasons(release) == {"LINEAGE_FORM"}


def test_simulated_lineage_with_null_home_fields_passes(tmp_path: Path) -> None:
    presence = _with_lineage(tmp_path, "presence-ok", _lineage("presence_count"))
    traffic = _with_lineage(tmp_path, "traffic-ok", _lineage("traffic_hourly"))
    assert _release_reasons(presence) == set()
    assert _release_reasons(traffic) == set()


def test_worker_pay_lineage_with_home_fields_passes(tmp_path: Path) -> None:
    release = _with_lineage(
        tmp_path,
        "worker-ok",
        _lineage(
            "worker_pay",
            partition_id="px_base",
            breakdown="none",
            family_role="single",
            measure="net",
            input_class="synthetic",
        ),
    )
    assert _release_reasons(release) == set()


def test_simulated_lineage_with_public_input_passes(tmp_path: Path) -> None:
    release = _with_lineage(
        tmp_path,
        "presence-public",
        _lineage("presence_count", input_class="public"),
    )
    assert _release_reasons(release) == set()


def test_protected_lineage_with_public_input_is_refused(tmp_path: Path) -> None:
    release = _with_lineage(
        tmp_path,
        "worker-public",
        _lineage(
            "worker_pay",
            partition_id="px_base",
            breakdown="none",
            family_role="single",
            measure="net",
            input_class="public",
        ),
    )
    assert _release_reasons(release) == {"LINEAGE_CLASS"}


def test_a_reversed_reference_period_is_refused(tmp_path: Path) -> None:
    assert _employment_set(tmp_path, "emp-rev", REVERSED, ("2026-01",)) == {
        "PERIOD_REVERSED"
    }
    assert _residence_set(tmp_path, "res-rev", REVERSED, ("2026-01-31",)) == {
        "PERIOD_REVERSED"
    }
    assert _register_set(tmp_path, "reg-rev", REVERSED, ("2026-01-31",)) == {
        "PERIOD_REVERSED"
    }
    assert _wage_set(tmp_path, "wage-rev", REVERSED, ("2026-01",)) == {
        "PERIOD_REVERSED"
    }


def test_a_long_span_with_january_only_is_refused(tmp_path: Path) -> None:
    assert _employment_set(tmp_path, "emp-long", LONG, ("2026-01",), ("2026-01",)) == {
        "PERIOD_MONTH_MISSING",
        "COVERAGE_PERIOD",
    }
    assert _wage_set(tmp_path, "wage-long", LONG, ("2026-01",), ("2026-01",)) == {
        "WAGE_PERIOD_UNCOVERED",
        "COVERAGE_PERIOD",
    }


def test_ordered_reference_periods_pass(tmp_path: Path) -> None:
    assert _employment_set(tmp_path, "emp-one", ONE, ("2026-01",)) == set()
    assert _employment_set(tmp_path, "emp-two", TWO, ("2026-01", "2026-02")) == set()
    assert _residence_set(tmp_path, "res-one", ONE, ("2026-01-31",)) == set()
    assert (
        _residence_set(tmp_path, "res-two", TWO, ("2026-01-31", "2026-02-28")) == set()
    )
    assert _register_set(tmp_path, "reg-one", ONE, ("2026-01-31",)) == set()
    assert (
        _register_set(tmp_path, "reg-two", TWO, ("2026-01-31", "2026-02-28")) == set()
    )
    assert _wage_set(tmp_path, "wage-one", ONE, ("2026-01",)) == set()
    assert _wage_set(tmp_path, "wage-two", TWO, ("2026-01", "2026-02")) == set()


def test_situation_key_on_a_simulated_row(tmp_path: Path) -> None:
    del tmp_path

    def reasons(key: str) -> set[str]:
        tally = Tally()
        _values(
            "traffic_hourly",
            (
                {
                    "link_id": "link-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "speed_ratio": "0.500",
                    "volume_band": "vb1",
                    "situation_key": key,
                },
            ),
            NationalityList(values=()),
            None,
            tally,
        )
        return {entry.reason for entry in tally.entries()}

    assert reasons("brunch") == {"SITUATION_KEY"}
    assert reasons("weekday_lunch") == set()


def test_a_deleted_lineage_row_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "drop-lineage",
        "protected",
        _protected_tables(),
        window_period=TWO,
        complete=True,
    )
    _drop(release, "fact_lineage", "table_name", "worker_pay")
    assert _release_reasons(release) == {"LINEAGE_ABSENT"}


def test_an_unlisted_lineage_table_is_refused(tmp_path: Path) -> None:
    release = _with_lineage(
        tmp_path,
        "unlisted",
        _lineage("not_a_table", lineage_id="lin_not_a_table", input_class="public"),
    )
    assert _release_reasons(release) == {"LINEAGE_TABLE"}


def test_a_public_source_missing_from_the_registry_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "drop-public",
        "protected",
        _protected_tables(),
        window_period=TWO,
        complete=True,
    )
    _drop(release, "source_registry", "source_id", "src-alpha")
    assert _release_reasons(release) == {"SOURCE_REFERENCE"}


def test_a_lineage_source_missing_from_the_registry_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "drop-lineage-source",
        "protected",
        _protected_tables(),
        window_period=TWO,
        complete=True,
    )
    _drop(release, "source_registry", "source_id", "src-stand-in")
    assert _release_reasons(release) == {"SOURCE_REFERENCE"}


def test_the_completed_specimens_pass(tmp_path: Path) -> None:
    protected = write_release(
        tmp_path / "protected",
        "protected",
        _protected_tables(),
        window_period=TWO,
        complete=True,
    )
    public = write_release(tmp_path / "public", "public_only", {}, complete=True)
    assert _release_reasons(protected) == set()
    assert {entry.reason for entry in check_release(public).entries} == set()
