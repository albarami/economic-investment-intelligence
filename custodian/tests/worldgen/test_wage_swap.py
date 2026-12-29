"""S4-T15 Part A: existing wage stages only, with no generated-feed claim."""

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from linkage_fixtures import E_A, P_STAYER, salary_file, salary_record
from wage_swap_fixture import SEED, base_request, baseline, change_row, read_rows

from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.quality import band_month_total
from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.worldgen.adapters.residence_swap import compare_generated_and_swap
from eii_custodian.worldgen.adapters.wage_swap import RawWageFixture, inject_wage_swap


def test_swap_keeps_keys_coverage_and_changes_pay(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    left = inject_wage_swap(baseline(request))
    right = inject_wage_swap(request)
    for table, keys in (
        ("salary_file", ("file_id", "employer_establishment_id", "salary_month")),
        ("salary_record", ("file_id", "person_id", "record_sequence")),
    ):
        first = read_rows(left.bundle / f"{table}.csv")
        second = read_rows(right.bundle / f"{table}.csv")
        compared = compare_generated_and_swap(first, second)
        assert compared.same_schema
        assert compared.same_shape
        assert compared.records_differ
        assert {tuple(row[key] for key in keys) for row in first} == {
            tuple(row[key] for key in keys) for row in second
        }
    assert json.loads((left.bundle / "coverage.json").read_text()) == request.coverage
    assert (left.bundle / "coverage.json").read_bytes() == (
        right.bundle / "coverage.json"
    ).read_bytes()
    assert left.linkage_report == right.linkage_report
    for name, keys in (
        (
            "linked_job_month",
            (
                "month",
                "person_token",
                "group_token",
                "establishment_token",
                "wage_status",
            ),
        ),
        ("linked_resident_month", ("month", "person_token", "establishment_token")),
    ):
        first = read_rows(left.link_output / f"{name}.csv")
        second = read_rows(right.link_output / f"{name}.csv")
        assert first and second
        assert {tuple(row[key] for key in keys) for row in first} == {
            tuple(row[key] for key in keys) for row in second
        }
        assert first[0]["net_salary"] != second[0]["net_salary"]


def test_wage_contract_and_marker(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    request = change_row(request, "salary_files", sif_version=None)
    request = change_row(request, "salary_records", payment_type=None)
    result = inject_wage_swap(replace(request, file_ceiling=1, record_ceiling=1))
    assert result.conformance.verdict == "pass"
    counts = {entry.reason: entry.count for entry in result.conformance.entries}
    assert counts["NORMALISATION_SIF_VERSION"] == 1
    assert counts["NORMALISATION_PAYMENT_TYPE"] == 1
    for table in ("salary_file", "salary_record"):
        rows = read_rows(result.bundle / f"{table}.csv")
        assert tuple(rows[0]) == header_names(load_schema("wages.v1", table))
    assert read_rows(result.bundle / "salary_file.csv")[0]["sif_version"] == "0"
    row = read_rows(result.bundle / "salary_record.csv")[0]
    assert row["payment_type"] == "normal"
    assert row["basic_salary"] == "4000.00"
    assert row["net_salary"] == "4999.50"
    assert band_month_total((Decimal(row["basic_salary"]),)) == "B02"
    assert band_month_total((Decimal(row["net_salary"]),)) == "B03"
    manifest = json.loads(result.adapter_manifest.read_text())
    assert manifest == {
        "seed": SEED,
        "origin": "synthetic",
        "provenance": "Synthetic",
        "generator_name": "wage_swap",
        "generator_version": "1",
        "method": "wage_swap",
        "method_version": "1",
        "fixture_name": "invented_wage_swap",
        "feed_sha256": feed_sha256(result.bundle, "wages.v1"),
        "declarations": {
            name: hashlib.sha256((result.bundle / name).read_bytes()).hexdigest()
            for name in ("coverage.json", "feed_manifest.json")
        },
        "tables": {
            table: hashlib.sha256(
                (result.bundle / f"{table}.csv").read_bytes()
            ).hexdigest()
            for table in ("salary_file", "salary_record")
        },
    }
    assert result.adapter_manifest.parent == result.bundle.parent
    assert {path.name for path in result.bundle.iterdir()} == {
        "salary_file.csv",
        "salary_record.csv",
        "coverage.json",
        "feed_manifest.json",
    }


def test_existing_wage_stages_repeat_under_one_seed(tmp_path: Path) -> None:
    first = inject_wage_swap(base_request(tmp_path / "first"))
    second = inject_wage_swap(base_request(tmp_path / "second"))
    for name in (
        "salary_file.csv",
        "salary_record.csv",
        "coverage.json",
        "feed_manifest.json",
    ):
        assert (first.bundle / name).read_bytes() == (second.bundle / name).read_bytes()
    assert first.adapter_manifest.read_bytes() == second.adapter_manifest.read_bytes()
    for name in (
        "linked_job_month.csv",
        "linked_resident_month.csv",
        "linkage_report.json",
    ):
        assert (first.link_output / name).read_bytes() == (
            second.link_output / name
        ).read_bytes()


@pytest.mark.parametrize(
    "net,basic,extra,deductions,band",
    [
        ("4999.49", "4000.00", "999.49", "0.00", "B02"),
        ("4999.50", "4000.00", "999.50", "0.00", "B03"),
        ("50000.00", "50000.00", "0.00", "0.00", "B12"),
        ("0.00", "1000.00", "0.00", "1000.00", "B01"),
        ("900.00", "1000.00", "0.00", "100.00", "B01"),
    ],
)
def test_exact_pay_and_contract_bands(
    tmp_path: Path, net: str, basic: str, extra: str, deductions: str, band: str
) -> None:
    request = base_request(tmp_path)
    row = salary_record(
        1, "1", P_STAYER, net=net, basic=basic, extra=extra, deductions=deductions
    )
    row["deduction_reason_code"] = "01"
    request = replace(
        request, raw=RawWageFixture((salary_file(1, E_A, "2026-01", net, "1"),), (row,))
    )
    result = inject_wage_swap(request)
    emitted = read_rows(result.bundle / "salary_record.csv")[0]
    assert emitted["net_salary"] == net
    assert emitted["basic_salary"] == basic
    assert emitted["housing_allowance"] == ""
    assert band_month_total((Decimal(net),)) == band


def test_biweekly_net_across_separate_files(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    files = tuple(
        salary_file(index, E_A, "2026-01", "2600.00", "1") for index in (1, 2)
    )
    records = tuple(
        salary_record(
            index,
            "1",
            P_STAYER,
            frequency="B",
            days="10",
            net="2600.00",
            basic="2000.00",
            extra="600.00",
        )
        for index in (1, 2)
    )
    result = inject_wage_swap(replace(request, raw=RawWageFixture(files, records)))
    jobs = read_rows(result.link_output / "linked_job_month.csv")
    assert len(jobs) == 1
    assert jobs[0]["net_salary"] == "5200.00"
    assert band_month_total((Decimal(jobs[0]["net_salary"]),)) == "B03"
    assert result.linkage_report.combined_biweekly == 2
    # OI-n3: no assertion of the monthly basic until the owning linkage fix lands.


@pytest.mark.parametrize("missing", [None, "", "absent"])
def test_normalisation_only_missing_values(tmp_path: Path, missing: str | None) -> None:
    request = base_request(tmp_path)
    files = dict(request.raw.salary_files[0])
    records = dict(request.raw.salary_records[0])
    if missing == "absent":
        del files["sif_version"]
        del records["payment_type"]
    else:
        files["sif_version"] = missing
        records["payment_type"] = missing
    result = inject_wage_swap(
        replace(request, raw=RawWageFixture((files,), (records,)))
    )
    counts = {entry.reason: entry.count for entry in result.conformance.entries}
    assert counts == {"NORMALISATION_SIF_VERSION": 1, "NORMALISATION_PAYMENT_TYPE": 1}
    assert read_rows(result.bundle / "salary_file.csv")[0]["sif_version"] == "0"
    assert read_rows(result.bundle / "salary_record.csv")[0]["payment_type"] == "normal"


def test_supplied_defaults_and_metadata_are_preserved(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    request = change_row(request, "salary_files", sif_version="fixture-version")
    request = change_row(request, "salary_records", payment_type="partial")
    request = replace(
        request,
        seed="other-invented-seed",
        marker=replace(
            request.marker,
            generator_name="other-fixture",
            generator_version="other-version",
        ),
        lineage=replace(
            request.lineage,
            method="other-method",
            method_version="other-version",
            fixture_name="other-fixture",
        ),
    )
    result = inject_wage_swap(request)
    counts = {entry.reason: entry.count for entry in result.conformance.entries}
    assert counts == {"NORMALISATION_SIF_VERSION": 0, "NORMALISATION_PAYMENT_TYPE": 0}
    assert (
        read_rows(result.bundle / "salary_file.csv")[0]["sif_version"]
        == "fixture-version"
    )
    assert (
        read_rows(result.bundle / "salary_record.csv")[0]["payment_type"] == "partial"
    )
    manifest = json.loads(result.adapter_manifest.read_text())
    assert manifest["seed"] == request.seed
    assert manifest["generator_name"] == request.marker.generator_name
    assert manifest["generator_version"] == request.marker.generator_version
    assert manifest["method"] == request.lineage.method
    assert manifest["method_version"] == request.lineage.method_version
    assert manifest["fixture_name"] == request.lineage.fixture_name


@pytest.mark.parametrize(
    "field",
    [
        "housing_allowance",
        "food_allowance",
        "transport_allowance",
        "overtime_allowance",
    ],
)
def test_partial_components_remain_unknown(tmp_path: Path, field: str) -> None:
    request = change_row(base_request(tmp_path), "salary_records", **{field: None})
    result = inject_wage_swap(request)
    assert read_rows(result.bundle / "salary_record.csv")[0][field] == ""
    assert result.conformance.verdict == "pass"


def test_contract_total_tolerance_is_not_repaired(tmp_path: Path) -> None:
    from eii_custodian.conformance.constants import WAGE_TOTAL_TOLERANCE

    request = base_request(tmp_path)
    stated = str(Decimal("4999.50") + WAGE_TOTAL_TOLERANCE)
    request = change_row(request, "salary_files", total_salaries=stated)
    result = inject_wage_swap(request)
    assert read_rows(result.bundle / "salary_file.csv")[0]["total_salaries"] == stated
    assert result.conformance.verdict == "pass"


def test_incomplete_outside_release_window_stays_declared(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    coverage = {
        **request.coverage,
        "months": [{"month": "2026-01", "status": "incomplete"}],
    }
    result = inject_wage_swap(replace(request, coverage=coverage, release_window=()))
    assert json.loads((result.bundle / "coverage.json").read_text()) == coverage
