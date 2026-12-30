"""Pinned identifier forms, and the independent letter and register cases."""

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
    token,
    write_bundle,
    write_catalogue,
    write_register,
)

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.identifiers import classify
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth


def test_each_pinned_form_passes_and_the_independent_defects_fail() -> None:
    assert classify("E", ESTABLISHMENT) is None
    assert classify("L", LEGAL) is None
    assert classify("G", ident("G", "H2MX7R")) is None
    assert classify("P", PERSON) is None
    assert classify("F", SALARY_FILE) is None
    assert classify("E", ident("P", "AB7K2Q")) == "IDENTIFIER_KIND"
    assert classify("E", ident("E", "AB7K2")) == "IDENTIFIER_LENGTH"
    assert classify("E", ident("E", "AB7KIQ")) == "IDENTIFIER_ALPHABET"
    assert classify("P", ident("P", "AB12345C")) == "IDENTIFIER_DIGIT_RUN"
    assert classify("E", ident("E", "1234A5")) == "IDENTIFIER_LETTERS"


def test_insufficient_letters_fail_on_every_identifier_column(tmp_path: Path) -> None:
    short = {
        "legal_entity_id": ident("L", "1234A5"),
        "group_id": ident("G", "1234A5"),
        "establishment_id": ident("E", "1234A5"),
        "person_id": ident("P", "1234A567"),
        "file_id": ident("F", "1234A567"),
    }
    reasons: set[str] = set()
    for column, value in short.items():
        if column == "person_id":
            bundle = write_bundle(
                tmp_path / column,
                "employment.v1",
                {"employment_spell": [employment_row(person_id=value)]},
            )
            report = check_feed(
                bundle, "employment.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
            )
        elif column == "file_id":
            bundle = write_bundle(
                tmp_path / column,
                "wages.v1",
                {
                    "salary_file": [
                        {
                            "file_id": value,
                            "employer_establishment_id": ESTABLISHMENT,
                            "salary_month": "2026-01",
                            "file_created_at": "2026-01-31T00:00:00Z",
                            "total_salaries": "1.00",
                            "record_count": "0",
                            "sif_version": "1",
                        }
                    ],
                    "salary_record": [],
                },
            )
            report = check_feed(
                bundle, "wages.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
            )
        else:
            row = {
                "as_of_date": "2026-01-31",
                "legal_entity_id": LEGAL,
                "establishment_id": ESTABLISHMENT,
                "registration_number": MAIN_NUMBER,
                "trade_name": token("STAND", "IN", "FIRM"),
                "address_status": "resolved",
            }
            row[column] = value
            bundle = write_bundle(
                tmp_path / column,
                "business_register.v1",
                {
                    "legal_entity": [
                        {
                            "as_of_date": "2026-01-31",
                            "legal_entity_id": LEGAL,
                            "group_id": value if column == "group_id" else "",
                        }
                    ],
                    "establishment": [row],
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
            main, centre = tmp_path / "main.csv", tmp_path / "centre.csv"
            write_register(main, (MAIN_NUMBER,))
            write_register(centre, (FC_NUMBER,))
            report = check_feed(bundle, "business_register.v1", main, centre, None)
        assert any(entry.reason == "IDENTIFIER_LETTERS" for entry in report.entries)
        reasons.add(column)
    assert reasons == set(short)


def test_financial_centre_only_registration_passes_and_an_absent_number_fails(
    tmp_path: Path,
) -> None:
    main, centre = tmp_path / "main.csv", tmp_path / "centre.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(centre, (FC_NUMBER,))
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))

    def bundle_for(number: str, folder: str) -> Path:
        return write_bundle(
            tmp_path / folder,
            "business_register.v1",
            {
                "legal_entity": [
                    {"as_of_date": "2026-01-31", "legal_entity_id": LEGAL}
                ],
                "establishment": [
                    {
                        "as_of_date": "2026-01-31",
                        "establishment_id": ESTABLISHMENT,
                        "legal_entity_id": LEGAL,
                        "registration_number": number,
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
                        "activity_code": "1234",
                        "activity_text": "stand in",
                        "is_primary": "true",
                        "activity_basis": "register",
                    }
                ],
            },
        )

    passed = check_feed(
        bundle_for(FC_NUMBER, "centre-only"),
        "business_register.v1",
        main,
        centre,
        cells,
    )
    refused = check_feed(
        bundle_for(token("NEITHER", "REG", "TOKEN"), "neither"),
        "business_register.v1",
        main,
        centre,
        cells,
    )
    assert passed.verdict == "pass"
    assert any(entry.reason == "REGISTRATION_ABSENT" for entry in refused.entries)


def test_a_missing_register_file_refuses_the_number(tmp_path: Path) -> None:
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
        tmp_path / "missing.csv",
        tmp_path / "also-missing.csv",
        None,
    )
    assert any(entry.reason == "MISSING_REGISTER_FILE" for entry in report.entries)


def test_a_noisy_identifier_normalises_to_the_canonical_form(tmp_path: Path) -> None:
    noisy = " " + ESTABLISHMENT.lower() + " "
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(establishment_id=noisy)]},
    )
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth(
                month="2026-01", establishment_ids=frozenset({ESTABLISHMENT})
            ),
        )
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        dependencies,
        GROUPS,
    )
    assert not any(
        entry.rule_id == "DAT-12" and entry.verdict == "refuse"
        for entry in report.entries
    )
