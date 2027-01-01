"""Planted violations for predicates the acceptance fixtures do not already name."""

import json
from decimal import Decimal
from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    LEGAL,
    MAIN_NUMBER,
    PERSON,
    SALARY_FILE,
    employment_row,
    person,
    token,
    write_bundle,
    write_catalogue,
    write_register,
    write_release,
)

from eii_custodian.conformance import check_feed, check_release
from eii_custodian.conformance.identifiers import classify
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.quality import share_below, share_exceeds, share_reaches
from eii_custodian.conformance.report import refuse, scrub


def test_share_comparisons_keep_their_boundaries() -> None:
    limit = Decimal("0.01")
    assert share_exceeds(1, 100, limit) is False
    assert share_exceeds(2, 100, limit) is True
    assert share_reaches(1, 100, limit) is True
    assert share_reaches(0, 100, limit) is False
    assert share_below(97, 100, Decimal("0.98")) is True
    assert share_below(98, 100, Decimal("0.98")) is False


def test_a_leaked_token_suppresses_the_report() -> None:
    leaked = scrub(
        [refuse("DAT-12", "IDENTIFIER_KIND")],
        "feed",
        (token("MAIN", "REG", "TOKEN"),),
    )
    planted = scrub(
        [refuse("DAT-12", token("MAIN", "REG", "TOKEN"))],
        "feed",
        (token("MAIN", "REG", "TOKEN"),),
    )
    assert leaked.verdict == "refuse"
    assert leaked.entries[0].reason == "IDENTIFIER_KIND"
    assert planted.entries[0].reason == "REPORT_VALUE_SUPPRESSED"
    assert token("MAIN", "REG", "TOKEN") not in planted.text()


def test_arabic_indic_digits_normalise_before_the_identifier_check() -> None:
    noisy = "SYN-E-AB" + "\u0667" + "K2Q"
    assert classify("E", noisy) is None


def _employment(directory: Path) -> Path:
    return write_bundle(
        directory, "employment.v1", {"employment_spell": [employment_row()]}
    )


def _employment_dependencies() -> FeedDependencies:
    return FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        occupation_release=(("stand in title", "unmapped"),),
    )


def test_a_wrong_hash_is_named_on_its_own(tmp_path: Path) -> None:
    bundle = _employment(tmp_path / "hash")
    manifest_path = bundle / "feed_manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    document["tables"][0]["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(document), encoding="utf-8")
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        _employment_dependencies(),
        GROUPS,
    )
    assert {entry.reason for entry in report.entries} == {"HASH_MISMATCH"}


def test_a_wrong_row_count_is_named_on_its_own(tmp_path: Path) -> None:
    bundle = _employment(tmp_path / "count")
    manifest_path = bundle / "feed_manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    document["tables"][0]["row_count"] = 9
    manifest_path.write_text(json.dumps(document), encoding="utf-8")
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        _employment_dependencies(),
        GROUPS,
    )
    assert {entry.reason for entry in report.entries} == {"ROW_COUNT_MISMATCH"}


def test_a_missing_seed_is_named_on_its_own(tmp_path: Path) -> None:
    bundle = _employment(tmp_path / "seed")
    manifest_path = bundle / "feed_manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    del document["seed"]
    manifest_path.write_text(json.dumps(document), encoding="utf-8")
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        _employment_dependencies(),
        GROUPS,
    )
    assert {entry.reason for entry in report.entries} == {"SEED_MISSING"}


def test_reversed_spells_fail_and_overlapping_spells_merge(tmp_path: Path) -> None:
    dependencies = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),)
    )
    reversed_bundle = write_bundle(
        tmp_path / "reversed",
        "employment.v1",
        {"employment_spell": [employment_row(spell_end="2025-12-01")]},
    )
    reversed_report = check_feed(
        reversed_bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        dependencies,
        GROUPS,
    )
    overlap = write_bundle(
        tmp_path / "overlap",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(spell_end="2026-06-01"),
                employment_row(spell_start="2026-01-15", spell_end="2026-09-01"),
            ]
        },
    )
    overlap_report = check_feed(
        overlap,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        dependencies,
        GROUPS,
    )
    assert any(entry.reason == "SPELL_REVERSED" for entry in reversed_report.entries)
    assert not any(entry.reason == "SPELL_OVERLAP" for entry in overlap_report.entries)
    assert overlap_report.verdict == "pass"


def _one_residence(directory: Path, **overrides: str) -> Path:
    row = {
        "as_of_date": "2026-01-31",
        "person_id": PERSON,
        "residence_cell": CELL,
        "cell_status": "resolved",
        "housing_class": "family_housing",
    }
    row.update(overrides)
    return write_bundle(directory, "residence.v1", {"residence": [row]})


def test_an_unresolved_residence_with_a_cell_fails_on_its_own(tmp_path: Path) -> None:
    catalogue = tmp_path / "cells.csv"
    write_catalogue(catalogue, ((CELL, "9", "true"),))
    placed = _one_residence(tmp_path / "placed", cell_status="unresolved")
    report = check_feed(
        placed, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", catalogue
    )
    assert "UNRESOLVED_PLACED" in {entry.reason for entry in report.entries}
    assert "CELL_RESOLUTION" not in {entry.reason for entry in report.entries}


def test_a_base_cell_of_resolution_8_inside_greater_doha_is_not_a_resolution_error(
    tmp_path: Path,
) -> None:
    catalogue = tmp_path / "cells.csv"
    write_catalogue(catalogue, ((CELL, "8", "true"),))
    placed = _one_residence(tmp_path / "resolved")
    report = check_feed(
        placed, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", catalogue
    )
    reasons = {entry.reason for entry in report.entries}
    # Decision record 0030 item 5.
    assert "CELL_RESOLUTION" not in reasons
    assert "UNRESOLVED_PLACED" not in reasons


def test_expansion_below_one_and_a_summer_event_day_fail(tmp_path: Path) -> None:
    catalogue = tmp_path / "cells.csv"
    write_catalogue(catalogue, ((CELL, "9", "true"),))
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": [
                {
                    "observation_start": "2026-01-01",
                    "observation_end": "2026-01-31",
                    "cell": CELL,
                    "day_type": "national_day",
                    "summer": "true",
                    "hour": "8",
                    "segment": "resident",
                    "panel_devices": "20",
                    "expansion_factor": "0",
                    "expanded_presence": "20",
                }
            ],
            "od_hourly": [],
            "presence_split_hourly": [],
            "od_split_hourly": [],
        },
    )
    report = check_feed(
        bundle,
        "mobility.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        catalogue,
        None,
        GROUPS,
    )
    ordinary = write_bundle(
        tmp_path / "ordinary",
        "mobility.v1",
        {
            "presence_hourly": [
                {
                    "observation_start": "2026-01-01",
                    "observation_end": "2026-01-31",
                    "cell": CELL,
                    "day_type": "weekday",
                    "summer": "true",
                    "hour": "8",
                    "segment": "resident",
                    "panel_devices": "20",
                    "expansion_factor": "1",
                    "expanded_presence": "20",
                }
            ],
            "od_hourly": [],
            "presence_split_hourly": [],
            "od_split_hourly": [],
        },
    )
    ordinary_report = check_feed(
        ordinary,
        "mobility.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        catalogue,
        None,
        GROUPS,
    )
    assert any(entry.reason == "EXPANSION_FACTOR" for entry in report.entries)
    assert any(entry.reason == "SUMMER_EVENT_DAY" for entry in report.entries)
    assert not any(
        entry.reason == "SUMMER_EVENT_DAY" for entry in ordinary_report.entries
    )


def test_international_visitors_on_a_company_fail(tmp_path: Path) -> None:
    main = tmp_path / "main.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(tmp_path / "centre.csv", ())
    bundle = write_bundle(
        tmp_path / "feed",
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
                    "establishment_nationality": "international_visitors",
                }
            ],
            "establishment_activity": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "activity_text": "stand in",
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
        tmp_path / "centre.csv",
        None,
        None,
        GROUPS,
    )
    assert any(
        entry.reason == "INTERNATIONAL_VISITORS_ON_COMPANY" for entry in report.entries
    )


def _wage_bundle(
    directory: Path,
    *,
    total: str = "3000.00",
    basic: str = "2500.00",
    net: str = "3000.00",
    payment: str = "normal",
    extra_hours: str = "0.00",
    extra_income: str = "0.00",
    deductions: str = "0.00",
) -> Path:
    return write_bundle(
        directory,
        "wages.v1",
        {
            "salary_file": [
                {
                    "file_id": SALARY_FILE,
                    "employer_establishment_id": ESTABLISHMENT,
                    "salary_month": "2026-01",
                    "file_created_at": "2026-01-31T00:00:00Z",
                    "total_salaries": total,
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
                    "working_days": "20",
                    "net_salary": net,
                    "basic_salary": basic,
                    "extra_hours": extra_hours,
                    "extra_income": extra_income,
                    "deductions": deductions,
                    "payment_type": payment,
                }
            ],
        },
    )


def _wage_report(bundle: Path, tmp_path: Path):
    dependencies = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),)
    )
    return check_feed(
        bundle, "wages.v1", tmp_path / "a.csv", tmp_path / "b.csv", None, dependencies
    )


def test_a_wage_total_gap_fails_on_its_own(tmp_path: Path) -> None:
    report = _wage_report(_wage_bundle(tmp_path / "total", total="10.00"), tmp_path)
    reasons = {entry.reason for entry in report.entries}
    assert "WAGE_TOTAL" in reasons
    assert "BASIC_NOT_POSITIVE" not in reasons
    assert "SCHEMA_REJECTED" not in reasons


def test_a_non_positive_basic_fails_on_its_own(tmp_path: Path) -> None:
    report = _wage_report(_wage_bundle(tmp_path / "basic", basic="0"), tmp_path)
    reasons = {entry.reason for entry in report.entries}
    assert "BASIC_NOT_POSITIVE" in reasons
    assert "WAGE_TOTAL" not in reasons


def test_an_invalid_payment_type_fails_on_its_own(tmp_path: Path) -> None:
    report = _wage_report(_wage_bundle(tmp_path / "payment", payment="bank"), tmp_path)
    reasons = {entry.reason for entry in report.entries}
    assert "SCHEMA_REJECTED" in reasons
    assert "WAGE_TOTAL" not in reasons
    assert "BASIC_NOT_POSITIVE" not in reasons


def test_a_worksite_column_other_than_the_basis_fails(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(worksite_name="invented")]},
        extra_columns={"employment_spell": ("worksite_name",)},
    )
    report = check_feed(
        bundle, "employment.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert any(entry.reason == "WORKSITE_COLUMN" for entry in report.entries)


def test_release_range_parameter_and_unnamed_grid_fail(tmp_path: Path) -> None:
    ranged = write_release(
        tmp_path / "range",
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
                    "estimate": "2",
                    "low": "5",
                    "high": "9",
                    "suppression_reason_code": "",
                }
            ]
        },
    )
    rules = write_release(
        tmp_path / "rules",
        "protected",
        {
            "rules_version": [
                {"parameter_set": "C", "rule_code": "min_panel_devices", "value": "20"}
            ]
        },
    )
    grid = write_release(
        tmp_path / "grid",
        "protected",
        {"access_score_grid": [{"unit_id": "unit-alpha", "score": "1"}]},
    )
    assert any(
        entry.reason == "PRESENCE_RANGE" for entry in check_release(ranged).entries
    )
    assert any(
        entry.reason == "PARAMETER_SET" for entry in check_release(rules).entries
    )
    assert any(
        entry.reason == "ACCESS_GRID_UNNAMED" for entry in check_release(grid).entries
    )


def test_unknown_housing_at_the_threshold_fails(tmp_path: Path) -> None:
    catalogue = tmp_path / "cells.csv"
    write_catalogue(catalogue, ((CELL, "9", "true"),))
    rows = [
        {
            "as_of_date": "2026-01-31",
            "person_id": person(index),
            "residence_cell": CELL,
            "cell_status": "resolved",
            "housing_class": "unknown" if index < 2 else "family_housing",
        }
        for index in range(100)
    ]
    bundle = write_bundle(tmp_path / "residence", "residence.v1", {"residence": rows})
    report = check_feed(
        bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", catalogue
    )
    assert any(entry.reason == "QUALITY_SHARE_MISMATCH" for entry in report.entries)


def test_a_group_without_linkage_input_fails(tmp_path: Path) -> None:
    from builders import ident

    main = tmp_path / "main.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(tmp_path / "centre.csv", ())
    bundle = write_bundle(
        tmp_path / "register-group",
        "business_register.v1",
        {
            "legal_entity": [
                {
                    "as_of_date": "2026-01-31",
                    "legal_entity_id": LEGAL,
                    "group_id": ident("G", "H2MX7R"),
                }
            ],
            "establishment": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "legal_entity_id": LEGAL,
                    "registration_number": MAIN_NUMBER,
                    "trade_name": token("STAND", "IN", "FIRM"),
                    "address_status": "resolved",
                }
            ],
            "establishment_activity": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "activity_text": "stand in",
                    "is_primary": "true",
                    "activity_basis": "register",
                }
            ],
        },
    )
    report = check_feed(
        bundle, "business_register.v1", main, tmp_path / "centre.csv", None
    )
    assert any(entry.reason == "MISSING_REGISTER_LINKS" for entry in report.entries)
