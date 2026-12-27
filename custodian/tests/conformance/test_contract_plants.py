"""Plants for the contract findings. Each refusal is one defect on a clean specimen."""

import json
from pathlib import Path

from builders import (
    ESTABLISHMENT,
    GROUPS,
    PERSON,
    SALARY_FILE,
    employment_row,
    write_bundle,
    write_parquet,
    write_release,
)
from release_builders import table_markers

from eii_custodian.conformance import check_feed, check_release
from eii_custodian.conformance.constants import RELEASE_CATALOGUE
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.release_tables import KEYS
from eii_custodian.conformance.report import Report

Row = dict[str, str]


def _reasons(report: Report) -> set[str]:
    return {entry.reason for entry in report.entries}


def _employment_dependencies(*months: str) -> FeedDependencies:
    chosen = months or ("2026-01",)
    return FeedDependencies(
        register_months=tuple(
            RegisterMonth(month, frozenset({ESTABLISHMENT})) for month in chosen
        ),
        occupation_release=(("stand in title", "unmapped"),),
    )


def _check_employment(bundle: Path, tmp_path: Path, dependencies: FeedDependencies):
    return check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        dependencies,
        GROUPS,
    )


def _wage_rows(person_id: str = PERSON, file_id: str = SALARY_FILE) -> Row:
    return {
        "file_id": file_id,
        "record_sequence": "1",
        "person_id": person_id,
        "payment_frequency": "M",
        "working_days": "20",
        "net_salary": "3000.00",
        "basic_salary": "2500.00",
        "extra_hours": "0.00",
        "extra_income": "0.00",
        "deductions": "0.00",
        "payment_type": "normal",
    }


def _wage_file(**overrides: str) -> Row:
    row = {
        "file_id": SALARY_FILE,
        "employer_establishment_id": ESTABLISHMENT,
        "salary_month": "2026-01",
        "file_created_at": "2026-01-31T00:00:00Z",
        "total_salaries": "3000.00",
        "record_count": "1",
        "sif_version": "1",
    }
    row.update(overrides)
    return row


def _check_wages(
    bundle: Path, tmp_path: Path, dependencies: FeedDependencies | None = None
):
    supplied = dependencies or FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),)
    )
    return check_feed(
        bundle, "wages.v1", tmp_path / "a.csv", tmp_path / "b.csv", None, supplied
    )


def _worker(**overrides: str) -> Row:
    row = {
        "unit_id": "unit-alpha",
        "period": "2026-01",
        "measure": "net",
        "band_from": "B01",
        "band_to": "B01",
        "earner_count": "4",
        "wage_bill": "100",
        "deployed_elsewhere_count": "0",
        "irregular_count": "0",
    }
    row.update(overrides)
    return row


def _presence(hour: str = "8", estimate: str = "2", **overrides: str) -> list[Row]:
    rows = []
    for segment in ("resident", "worker", "visitor"):
        row = {
            "unit_id": "unit-alpha",
            "day_type": "weekday",
            "hour": hour,
            "summer": "false",
            "segment": segment,
            "status": "published",
            "estimate": estimate,
            "low": "1",
            "high": "3",
            "suppression_reason_code": "",
        }
        row.update(overrides)
        rows.append(row)
    return rows


def test_the_key_registry_covers_the_release_catalogue() -> None:
    assert set(KEYS) == RELEASE_CATALOGUE


def test_a_worker_pay_row_without_a_period_is_refused(tmp_path: Path) -> None:
    row = _worker()
    del row["period"]
    release = write_release(
        tmp_path / "release", "protected", {"worker_pay": [row]}, complete=True
    )
    reasons = _reasons(check_release(release))
    assert "PERIOD_MISSING" in reasons


def test_presence_shape_rejects_each_closed_value(tmp_path: Path) -> None:
    plants = {
        "HOUR_RANGE": _presence(hour="25"),
        "DAY_TYPE": _presence(day_type="brunch"),
        "SUMMER_TYPE": _presence(summer="yes"),
        "COUNT_TYPE": _presence(estimate="1.5"),
    }
    for reason, rows in plants.items():
        release = write_release(
            tmp_path / reason, "protected", {"presence_count": rows}, complete=True
        )
        assert reason in _reasons(check_release(release))


def test_a_published_split_without_a_count_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "presence_count": _presence(),
            "presence_split": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "split_kind": "age_band",
                    "split_value": "25-34",
                    "status": "published",
                    "count": "",
                    "suppression_reason_code": "",
                }
            ],
        },
        complete=True,
    )
    assert "PUBLISHED_SPLIT_COUNT" in _reasons(check_release(release))


def test_manifest_window_and_metadata_plants(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "window", "protected", {"worker_pay": [_worker()]}, complete=True
    )
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    del document["window_period"]
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "WINDOW_MISSING" in _reasons(check_release(release))

    malformed = write_release(
        tmp_path / "bad", "protected", {"worker_pay": []}, complete=True
    )
    _set_window(malformed, "2026-13/2026-14")
    assert "WINDOW_MALFORMED" in _reasons(check_release(malformed))

    reversed_window = write_release(
        tmp_path / "reversed", "protected", {"worker_pay": []}, complete=True
    )
    _set_window(reversed_window, "2026-03/2026-01")
    assert "WINDOW_REVERSED" in _reasons(check_release(reversed_window))

    missing = write_release(
        tmp_path / "meta", "protected", {"worker_pay": []}, complete=True
    )
    meta = json.loads((missing / "manifest.json").read_text(encoding="utf-8"))
    del meta["rules_version_id"]
    (missing / "manifest.json").write_text(json.dumps(meta), encoding="utf-8")
    assert "MANIFEST_FIELD" in _reasons(check_release(missing))

    public = write_release(tmp_path / "public", "public_only", {}, complete=True)
    public_manifest = json.loads((public / "manifest.json").read_text(encoding="utf-8"))
    public_manifest["window_period"] = "2026-01/2026-01"
    (public / "manifest.json").write_text(json.dumps(public_manifest), encoding="utf-8")
    assert "PROTECTED_FIELD_ON_PUBLIC" in _reasons(check_release(public))


def _set_window(release: Path, value: str) -> None:
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["window_period"] = value
    path.write_text(json.dumps(document), encoding="utf-8")


def test_a_missing_required_table_and_a_duplicate_name_are_refused(
    tmp_path: Path,
) -> None:
    release = write_release(
        tmp_path / "missing", "protected", {"worker_pay": [_worker()]}, complete=True
    )
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["tables"] = [
        item for item in document["tables"] if item["name"] != "worker_pay"
    ]
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "MISSING_TABLE" in _reasons(check_release(release))

    duplicate = write_release(
        tmp_path / "duplicate", "protected", {"worker_pay": [_worker()]}, complete=True
    )
    first = tmp_path / "duplicate" / "tables" / "worker_pay_first.parquet"
    marks = table_markers("worker_pay")
    bad = {**_worker(unit_id=""), **marks}
    write_parquet(first, tuple(bad.keys()), [bad], metadata=marks)
    payload = first.read_bytes()
    manifest = json.loads((duplicate / "manifest.json").read_text(encoding="utf-8"))
    import hashlib

    manifest["tables"].insert(
        0,
        {
            "name": "worker_pay",
            "file": "tables/worker_pay_first.parquet",
            "provenance_class": "validator_specimen",
            "sha256": hashlib.sha256(payload).hexdigest(),
            "row_count": 1,
        },
    )
    (duplicate / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    reasons = _reasons(check_release(duplicate))
    assert "DUPLICATE_TABLE" in reasons
    assert "NULL_KEY" in reasons


def test_duplicate_and_null_keys_on_worker_pay_and_flow_split(tmp_path: Path) -> None:
    repeated = write_release(
        tmp_path / "worker",
        "protected",
        {"worker_pay": [_worker(), _worker()]},
        complete=True,
    )
    assert "DUPLICATE_KEY" in _reasons(check_release(repeated))
    blank = write_release(
        tmp_path / "blank",
        "protected",
        {"worker_pay": [_worker(unit_id="")]},
        complete=True,
    )
    assert "NULL_KEY" in _reasons(check_release(blank))
    flow = {
        "origin_unit_id": "unit-alpha",
        "destination_unit_id": "unit-beta",
        "day_type": "weekday",
        "hour": "8",
        "summer": "false",
        "split_kind": "age_band",
        "split_value": "25-34",
        "status": "published",
        "count": "1",
        "suppression_reason_code": "",
    }
    copied = write_release(
        tmp_path / "flow",
        "protected",
        {"flow_split": [flow, dict(flow)]},
        complete=True,
    )
    assert "DUPLICATE_KEY" in _reasons(check_release(copied))
    flow["origin_unit_id"] = ""
    missing = write_release(
        tmp_path / "flow-null", "protected", {"flow_split": [flow]}, complete=True
    )
    assert "NULL_KEY" in _reasons(check_release(missing))


def test_unit_reference_and_public_separation(tmp_path: Path) -> None:
    absent = write_release(
        tmp_path / "absent",
        "protected",
        {
            "presence_count": _presence(),
            "release_unit": [{"unit_id": "unit-other", "status": "published"}],
        },
        complete=True,
    )
    assert "UNIT_ABSENT" in _reasons(check_release(absent))
    withheld = write_release(
        tmp_path / "withheld",
        "protected",
        {
            "presence_count": _presence(),
            "release_unit": [{"unit_id": "unit-alpha", "status": "withheld"}],
        },
        complete=True,
    )
    assert "UNIT_WITHHELD" in _reasons(check_release(withheld))
    public = write_release(
        tmp_path / "public",
        "public_only",
        {
            "pub_wage_table": [
                {
                    "table_code": "stand-in",
                    "period": "2026-01",
                    "breakdown_key": "all",
                    "indicator": "persons",
                    "unit_id": "unit-alpha",
                }
            ]
        },
        complete=True,
    )
    assert "UNIT_ON_PUBLIC" in _reasons(check_release(public))


def test_schema_ranges_dates_and_parquet_types(tmp_path: Path) -> None:
    days = write_bundle(
        tmp_path / "days",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [{**_wage_rows(), "working_days": "100"}],
        },
    )
    assert "WORKING_DAYS_RANGE" in _reasons(_check_wages(days, tmp_path))
    hours = write_bundle(
        tmp_path / "hours",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [{**_wage_rows(), "extra_hours": "1000"}],
        },
    )
    assert "EXTRA_HOURS_RANGE" in _reasons(_check_wages(hours, tmp_path))
    scale = write_bundle(
        tmp_path / "scale",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [{**_wage_rows(), "extra_hours": "1.001"}],
        },
    )
    assert "DECIMAL_SCALE" in _reasons(_check_wages(scale, tmp_path))
    dated = write_bundle(
        tmp_path / "date",
        "employment.v1",
        {"employment_spell": [employment_row(spell_end="2026-02-31")]},
    )
    assert "IMPOSSIBLE_DATE" in _reasons(
        _check_employment(dated, tmp_path, _employment_dependencies())
    )


def test_an_all_text_parquet_file_is_refused_for_its_logical_type(
    tmp_path: Path,
) -> None:
    from eii_custodian.conformance.schema_check import load_schema

    schema = load_schema("employment.v1", "employment_spell")
    columns = tuple(schema["properties"].keys())
    row = {column: "" for column in columns}
    row.update(employment_row())
    bundle = tmp_path / "text"
    bundle.mkdir()
    path = bundle / "employment_spell.parquet"
    write_parquet(path, columns, [row])
    _write_feed_manifest(bundle, path)
    report = _check_employment(bundle, tmp_path, _employment_dependencies())
    matched = [entry for entry in report.entries if entry.reason == "PARQUET_TYPE"]
    assert matched
    assert matched[0].count == 2


def _write_feed_manifest(bundle: Path, table: Path) -> None:
    import hashlib

    payload = table.read_bytes()
    document = {
        "contract": "employment.v1",
        "contract_revision": "1",
        "reference_period": "2026-01/2026-01",
        "adapter": "synthetic",
        "produced_at": "2026-02-01T00:00:00Z",
        "seed": "stand-in",
        "tables": [
            {
                "name": "employment_spell",
                "file": table.name,
                "format": "parquet",
                "row_count": 1,
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    }
    (bundle / "feed_manifest.json").write_text(json.dumps(document), encoding="utf-8")
    (bundle / "coverage.json").write_text(
        json.dumps(
            {
                "contract": "employment.v1",
                "reference_period": "2026-01/2026-01",
                "in_scope": "Invented stand-in coverage for the conformance suite.",
                "exclusions": [
                    {
                        "code": "outside",
                        "description": "Not in the stand-in.",
                        "estimated_share": None,
                    }
                ],
                "exclusions_none_reason": None,
                "known_gaps": [],
                "months": [{"month": "2026-01", "status": "complete"}],
            }
        ),
        encoding="utf-8",
    )


def test_an_unknown_rule_code_on_a_valid_parameter_set_is_refused(
    tmp_path: Path,
) -> None:
    from eii_custodian.conformance.constants import PARAMETER_SET_RULES, SHARED_RULES

    rows: list[Row] = []
    groups = (
        ("A", PARAMETER_SET_RULES),
        ("B", PARAMETER_SET_RULES),
        ("shared", SHARED_RULES),
    )
    for parameter_set, codes in groups:
        for code in sorted(codes):
            used = (
                "not_a_rule"
                if parameter_set == "A" and code == "min_earners_count"
                else code
            )
            full_month = used == "min_full_month_days"
            rows.append(
                {
                    "rules_version_id": "stand-in-rules",
                    "parameter_set": parameter_set,
                    "rule_code": used,
                    "value": "20" if full_month else "stand-in",
                    "unit": "days" if full_month else "stand-in",
                }
            )
    release = write_release(
        tmp_path / "rules", "protected", {"rules_version": rows}, complete=True
    )
    assert "RULE_CODE" in _reasons(check_release(release))
    control = write_release(tmp_path / "control", "protected", {}, complete=True)
    assert check_release(control).verdict == "pass"
