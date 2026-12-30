"""Planted defects for the eight contract design requirements and the review's inputs."""

from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    FC_NUMBER,
    GROUPS,
    LEGAL,
    MAIN_NUMBER,
    PERSON,
    SALARY_FILE,
    employment_row,
    ident,
    person,
    token,
    write_bundle,
    write_catalogue,
    write_register,
)

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth, WageMonth
from eii_custodian.conformance.rules_employment import deduped_counts


def _registers(directory: Path) -> tuple[Path, Path]:
    main = directory / "main.csv"
    centre = directory / "centre.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(centre, (FC_NUMBER,))
    return main, centre


def _snapshot(month: str = "2026-01") -> FeedDependencies:
    return FeedDependencies(
        register_months=(
            RegisterMonth(month=month, establishment_ids=frozenset({ESTABLISHMENT})),
        ),
        occupation_release=(("stand in title", "unmapped"),),
    )


def test_ambiguous_registration_is_refused(tmp_path: Path) -> None:
    main, centre = _registers(tmp_path)
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {
            "salary_file": [
                {
                    "file_id": SALARY_FILE,
                    "employer_establishment_id": LEGAL,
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
                    "extra_income": "0",
                    "deductions": "0",
                    "payment_type": "normal",
                }
            ],
        },
    )
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth(
                month="2026-01",
                establishment_ids=frozenset({ESTABLISHMENT, ident("E", "CD8N3P")}),
                legal_entity_establishments=(
                    (LEGAL, frozenset({ESTABLISHMENT, ident("E", "CD8N3P")})),
                ),
            ),
        )
    )
    report = check_feed(bundle, "wages.v1", main, centre, None, dependencies)
    assert any(entry.reason == "AMBIGUOUS_REGISTRATION" for entry in report.entries)


def test_placeholder_identifier_is_refused(tmp_path: Path) -> None:
    main, centre = _registers(tmp_path)
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(person_id="N/A")]},
    )
    report = check_feed(
        bundle, "employment.v1", main, centre, None, _snapshot(), GROUPS
    )
    assert any(entry.reason == "PLACEHOLDER" for entry in report.entries)


def _mapped_register(tmp_path: Path, status: str, reviewed_on: str):
    main, centre = _registers(tmp_path)
    mapping = tmp_path / "activity_map.csv"
    mapping.write_text(
        "raw_normalised,target_code,status,reviewed_on\n"
        f"stand in title,5610,{status},{reviewed_on}\n",
        encoding="utf-8",
    )
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [{"as_of_date": "2026-01-31", "legal_entity_id": LEGAL}],
            "establishment": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "legal_entity_id": LEGAL,
                    "registration_number": FC_NUMBER,
                    "trade_name": token("STAND", "IN", "FIRM"),
                    "address_status": "resolved",
                    "registered_cell": CELL,
                    "licence_status": "active",
                }
            ],
            "establishment_activity": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "activity_code": "5610000",
                    "activity_text": "stand in title",
                    "is_primary": "true",
                    "activity_basis": "register",
                }
            ],
        },
    )
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    return check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        cells,
        FeedDependencies(activity_map=mapping, isic_classes=frozenset({"5610"})),
    )


def test_a_reviewed_mapping_is_not_an_unreviewed_promotion(tmp_path: Path) -> None:
    report = _mapped_register(tmp_path, "mapped", "2026-01-15")
    assert {entry.reason for entry in report.entries} == set()


def test_a_mapped_row_without_a_review_date_is_unreviewed(tmp_path: Path) -> None:
    report = _mapped_register(tmp_path, "mapped", "")
    assert {entry.reason for entry in report.entries} == {"UNREVIEWED_MAPPING"}


def test_a_pending_row_with_a_review_date_is_unreviewed(tmp_path: Path) -> None:
    report = _mapped_register(tmp_path, "pending", "2026-01-15")
    assert {entry.reason for entry in report.entries} == {"UNREVIEWED_MAPPING"}


def test_repeated_records_of_one_job_deduplicate_and_the_count_is_two_jobs(
    tmp_path: Path,
) -> None:
    main, centre = _registers(tmp_path)
    other = ident("E", "CD8N3P")
    spells = [
        employment_row(),
        employment_row(spell_start="2026-01-02"),
        employment_row(establishment_id=other),
    ]
    bundle = write_bundle(
        tmp_path / "employment", "employment.v1", {"employment_spell": spells}
    )
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth(
                month="2026-01",
                establishment_ids=frozenset({ESTABLISHMENT, other}),
                linked_groups=frozenset({frozenset({ESTABLISHMENT})}),
            ),
        )
    )
    report = check_feed(
        bundle, "employment.v1", main, centre, None, dependencies, GROUPS
    )
    assert report.verdict == "pass"
    jobs, residents = deduped_counts(
        tuple(spells),
        {("2026-01", ESTABLISHMENT): "one", ("2026-01", other): "two"},
        (
            WageMonth(
                person_id=PERSON,
                establishment_id=ESTABLISHMENT,
                month="2026-01",
                net="10",
            ),
        ),
    )
    assert (jobs, residents) == (2, 1)


def test_missing_coverage_is_refused(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    (bundle / "coverage.json").unlink()
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
    )
    assert any(entry.reason == "COVERAGE_MISSING" for entry in report.entries)


def test_legacy_spare_parts_code_is_not_mapped_as_a_class(tmp_path: Path) -> None:
    main, centre = _registers(tmp_path)
    mapping = tmp_path / "activity_map.csv"
    mapping.write_text(
        "raw_normalised,target_code,status,reviewed_on\n561000,5610,mapped,2026-01-01\n",
        encoding="utf-8",
    )
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [{"as_of_date": "2026-01-31", "legal_entity_id": LEGAL}],
            "establishment": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "legal_entity_id": LEGAL,
                    "registration_number": MAIN_NUMBER,
                    "trade_name": token("STAND", "IN", "FIRM"),
                    "address_status": "resolved",
                    "licence_status": "active",
                }
            ],
            "establishment_activity": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "activity_code": "561000",
                    "activity_text": "parts",
                    "is_primary": "true",
                    "activity_basis": "register",
                }
            ],
        },
    )
    report = check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        None,
        FeedDependencies(activity_map=mapping),
    )
    assert any(entry.reason == "LEGACY_PREFIX_MAPPED" for entry in report.entries)
    named = tmp_path / "named_map.csv"
    named.write_text(
        "raw_normalised,target_code,status,reviewed_on\n561000,5620,mapped,2026-01-01\n",
        encoding="utf-8",
    )
    named_report = check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        None,
        FeedDependencies(activity_map=named),
    )
    assert any(entry.reason == "LEGACY_PREFIX_MAPPED" for entry in named_report.entries)
    other = tmp_path / "other_map.csv"
    other.write_text(
        "raw_normalised,target_code,status,reviewed_on\n123456,1234,mapped,2026-01-01\n",
        encoding="utf-8",
    )
    activity = bundle / "establishment_activity.csv"
    activity.write_text(
        activity.read_text(encoding="utf-8").replace("561000", "123456"),
        encoding="utf-8",
    )
    prefix_report = check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        None,
        FeedDependencies(activity_map=other),
    )
    assert any(
        entry.reason == "LEGACY_PREFIX_MAPPED" for entry in prefix_report.entries
    )


def test_quarantine_above_one_percent_fails_the_feed(tmp_path: Path) -> None:
    rows = [employment_row(person_id=person(index)) for index in range(98)]
    rows.append(employment_row(person_id="N/A"))
    rows.append(employment_row(person_id="UNKNOWN", spell_start="2026-01-02"))
    bundle = write_bundle(
        tmp_path / "employment", "employment.v1", {"employment_spell": rows}
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
    )
    assert any(entry.reason == "QUARANTINE_THRESHOLD" for entry in report.entries)


def test_report_text_holds_no_identifier(tmp_path: Path) -> None:
    main, centre = _registers(tmp_path)
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(person_id="N/A")]},
    )
    report = check_feed(
        bundle, "employment.v1", main, centre, None, _snapshot(), GROUPS
    )
    rendered = report.text()
    assert "SYN-" not in rendered
    assert PERSON.split("-")[-1] not in rendered


def test_missing_register_snapshot_is_named(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
        None,
        GROUPS,
    )
    assert any(entry.reason == "MISSING_REGISTER_SNAPSHOT" for entry in report.entries)


def test_wrong_month_is_refused(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth(
                month="2026-02", establishment_ids=frozenset({ESTABLISHMENT})
            ),
        )
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
        dependencies,
        GROUPS,
    )
    assert any(entry.reason == "WRONG_MONTH" for entry in report.entries)


def test_a_path_outside_the_bundle_is_not_read(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    manifest = (
        (bundle / "feed_manifest.json")
        .read_text(encoding="utf-8")
        .replace("employment_spell.csv", "../outside.csv")
    )
    (bundle / "feed_manifest.json").write_text(manifest, encoding="utf-8")
    outside = tmp_path / "outside.csv"
    outside.write_text("secret\n", encoding="utf-8")
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
    )
    assert any(entry.reason == "PATH_OUTSIDE_BUNDLE" for entry in report.entries)
    assert "secret" not in report.text()


def test_a_bundle_inside_the_vault_is_refused(tmp_path: Path) -> None:
    bundle = tmp_path / "data" / "vault" / "feed"
    write_bundle(bundle, "employment.v1", {"employment_spell": [employment_row()]})
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
    )
    assert any(entry.reason == "VAULT_PATH" for entry in report.entries)


def test_synthetic_non_private_sector_is_refused_and_another_adapter_is_not(
    tmp_path: Path,
) -> None:
    main, centre = _registers(tmp_path)
    synthetic = write_bundle(
        tmp_path / "synthetic",
        "employment.v1",
        {"employment_spell": [employment_row(employer_sector="government_department")]},
        adapter="synthetic",
    )
    other = write_bundle(
        tmp_path / "other",
        "employment.v1",
        {"employment_spell": [employment_row(employer_sector="government_department")]},
        adapter="custodian",
    )
    synthetic_report = check_feed(
        synthetic, "employment.v1", main, centre, None, _snapshot(), GROUPS
    )
    other_report = check_feed(
        other, "employment.v1", main, centre, None, _snapshot(), GROUPS
    )
    assert any(entry.reason == "EMPLOYER_SECTOR" for entry in synthetic_report.entries)
    assert not any(entry.reason == "EMPLOYER_SECTOR" for entry in other_report.entries)
