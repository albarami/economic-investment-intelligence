"""Feed plants for the contract findings. Helpers live with the release plants."""

from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    LEGAL,
    PERSON,
    employment_row,
    ident,
    person,
    write_bundle,
    write_catalogue,
    write_register,
)
from test_contract_plants import (
    _check_employment,
    _check_wages,
    _employment_dependencies,
    _reasons,
    _wage_file,
    _wage_rows,
)

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.schema_check import document_errors, value_defect


def test_coverage_months_are_validated_before_the_wage_window(tmp_path: Path) -> None:
    absent = write_bundle(
        tmp_path / "absent",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
        coverage=_coverage_without("months"),
    )
    assert "COVERAGE_MONTHS_ABSENT" in _reasons(_check_wages(absent, tmp_path))
    invalid = write_bundle(
        tmp_path / "status",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
        coverage=_coverage_with_status("pending"),
    )
    reasons = _reasons(
        _check_wages(
            invalid,
            tmp_path,
            FeedDependencies(
                register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
                release_window=frozenset({"2026-01"}),
            ),
        )
    )
    assert "COVERAGE_STATUS" in reasons
    assert "INCOMPLETE_MONTH_IN_WINDOW" not in reasons
    uncovered = write_bundle(
        tmp_path / "uncovered",
        "wages.v1",
        {
            "salary_file": [_wage_file(salary_month="2026-02")],
            "salary_record": [_wage_rows()],
        },
        reference_period="2026-01/2026-02",
        coverage=_coverage_with_status("complete"),
    )
    assert "WAGE_MONTH_UNCOVERED" in _reasons(
        _check_wages(
            uncovered,
            tmp_path,
            FeedDependencies(
                register_months=(
                    RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),
                    RegisterMonth("2026-02", frozenset({ESTABLISHMENT})),
                )
            ),
        )
    )


def _coverage_without(field: str) -> dict[str, object]:
    document = _coverage_with_status("complete")
    del document[field]
    return document


def _coverage_with_status(status: str) -> dict[str, object]:
    return {
        "contract": "wages.v1",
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
        "months": [{"month": "2026-01", "status": status}],
    }


def test_an_orphan_record_and_a_repeated_sequence_are_separate(tmp_path: Path) -> None:
    other = ident("F", "AB7K2QZZ")
    orphan = write_bundle(
        tmp_path / "orphan",
        "wages.v1",
        {
            "salary_file": [_wage_file(record_count="0", total_salaries="0.00")],
            "salary_record": [_wage_rows(file_id=other)],
        },
    )
    assert "ORPHAN_RECORD" in _reasons(_check_wages(orphan, tmp_path))
    first = _wage_rows()
    second = _wage_rows(person_id=person(2))
    second["record_sequence"] = "1"
    repeated = write_bundle(
        tmp_path / "sequence",
        "wages.v1",
        {
            "salary_file": [_wage_file(record_count="2", total_salaries="6000.00")],
            "salary_record": [first, second],
        },
    )
    assert "DUPLICATE_SEQUENCE" in _reasons(_check_wages(repeated, tmp_path))


def test_canonical_and_noisy_identifiers_join_and_then_deduplicate(
    tmp_path: Path,
) -> None:
    noisy = "syn-e-ab7k2q"
    joined = write_bundle(
        tmp_path / "join",
        "employment.v1",
        {"employment_spell": [employment_row(establishment_id=noisy)]},
    )
    report = _check_employment(joined, tmp_path, _employment_dependencies())
    assert "ESTABLISHMENT_ABSENT" not in _reasons(report)
    repeated = write_bundle(
        tmp_path / "repeated",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(),
                employment_row(person_id="syn-p-k7q2m9xd"),
            ]
        },
    )
    deduplicated = _check_employment(repeated, tmp_path, _employment_dependencies())
    assert "DUPLICATE_PERSON" not in _reasons(deduplicated)
    assert deduplicated.verdict == "pass"


def test_a_resolved_residence_needs_a_catalogued_cell(tmp_path: Path) -> None:
    catalogue = tmp_path / "cells.csv"
    write_catalogue(catalogue, ((CELL, "9", "true"),))
    bundle = write_bundle(
        tmp_path / "empty",
        "residence.v1",
        {
            "residence": [
                {
                    "as_of_date": "2026-01-31",
                    "person_id": PERSON,
                    "residence_cell": "",
                    "cell_status": "resolved",
                    "housing_class": "family_housing",
                }
            ]
        },
    )
    reasons = _reasons(
        check_feed(
            bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", catalogue
        )
    )
    assert "RESOLVED_WITHOUT_CELL" in reasons
    blank = tmp_path / "blank.csv"
    write_catalogue(blank, ((CELL, "", ""),))
    placed = write_bundle(
        tmp_path / "placed",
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
    assert "CATALOGUE_RESOLUTION_MISSING" in _reasons(
        check_feed(
            placed, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", blank
        )
    )


def test_an_establishment_with_no_activity_is_refused(tmp_path: Path) -> None:
    main = tmp_path / "main.csv"
    centre = tmp_path / "centre.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ("FC-ONLY-TOKEN",))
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
                    "registration_number": "FC-ONLY-TOKEN",
                    "trade_name": "STAND-IN-FIRM",
                    "address_status": "resolved",
                }
            ],
            "establishment_activity": [],
        },
    )
    assert "PRIMARY_ACTIVITY" in _reasons(
        check_feed(bundle, "business_register.v1", main, centre, None)
    )


def test_two_months_of_one_open_spell_pass_and_a_same_month_overlap_merges(
    tmp_path: Path,
) -> None:
    continuing = write_bundle(
        tmp_path / "continuing",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(),
                employment_row(reference_month="2026-02"),
            ]
        },
        reference_period="2026-01/2026-02",
    )
    passed = _check_employment(
        continuing, tmp_path, _employment_dependencies("2026-01", "2026-02")
    )
    assert passed.verdict == "pass"
    overlap = write_bundle(
        tmp_path / "overlap",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(spell_end="2026-06-30"),
                employment_row(spell_start="2026-01-15", spell_end="2026-09-30"),
            ]
        },
    )
    merged = _check_employment(overlap, tmp_path, _employment_dependencies())
    assert "SPELL_OVERLAP" not in _reasons(merged)
    assert merged.verdict == "pass"


def test_establishment_groups_do_not_carry_into_the_next_month(tmp_path: Path) -> None:
    other = ident("E", "CD8N3P")
    bundle = write_bundle(
        tmp_path / "groups",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(),
                employment_row(reference_month="2026-02"),
                employment_row(reference_month="2026-02", establishment_id=other),
            ]
        },
        reference_period="2026-01/2026-02",
    )
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth(
                "2026-01",
                frozenset({ESTABLISHMENT, other}),
                linked_groups=(frozenset({ESTABLISHMENT, other}),),
            ),
            RegisterMonth("2026-02", frozenset({ESTABLISHMENT, other})),
        ),
        occupation_release=(("stand in title", "unmapped"),),
    )
    reasons = _reasons(_check_employment(bundle, tmp_path, dependencies))
    assert "DUPLICATE_PERSON" not in reasons
    assert "SPELL_OVERLAP" not in reasons


def test_a_reviewed_occupation_must_match_its_major_group(tmp_path: Path) -> None:
    mapping = tmp_path / "occupation.csv"
    mapping.write_text(
        "raw_normalised,target_code,status,reviewed_on\nstand in title,1111,mapped,2026-01-15\n",
        encoding="utf-8",
    )
    bundle = write_bundle(
        tmp_path / "occupation",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )

    def report(group: str):
        return _check_employment(
            bundle,
            tmp_path,
            FeedDependencies(
                register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
                occupation_map=mapping,
                occupation_release=(("stand in title", group),),
            ),
        )

    assert "INVALID_MAJOR_GROUP" in _reasons(report("ZZ"))
    assert "MAJOR_GROUP_MISMATCH" in _reasons(report("2"))
    assert "MAJOR_GROUP_MISMATCH" not in _reasons(report("1"))
    assert "INVALID_MAJOR_GROUP" not in _reasons(report("1"))


def test_named_release_guards_have_their_own_plants(tmp_path: Path) -> None:
    incomplete = write_bundle(
        tmp_path / "incomplete",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
        coverage=_coverage_with_status("incomplete"),
    )
    assert "MISSING_RELEASE_WINDOW" in _reasons(_check_wages(incomplete, tmp_path))
    inside = _check_wages(
        incomplete,
        tmp_path,
        FeedDependencies(
            register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
            release_window=frozenset({"2026-01"}),
        ),
    )
    assert "INCOMPLETE_MONTH_IN_WINDOW" in _reasons(inside)
    catalogue = tmp_path / "missing-cells.csv"
    write_catalogue(catalogue, ())
    residence = write_bundle(
        tmp_path / "cell",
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
    assert "CELL_NOT_IN_CATALOGUE" in _reasons(
        check_feed(
            residence, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", catalogue
        )
    )
    bare = write_bundle(
        tmp_path / "bare",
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
    assert "MISSING_CELL_CATALOGUE" in _reasons(
        check_feed(bare, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", None)
    )


def test_employer_establishment_id_rejects_the_wrong_identifier_kind(
    tmp_path: Path,
) -> None:
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {
            "salary_file": [_wage_file(employer_establishment_id=LEGAL)],
            "salary_record": [_wage_rows()],
        },
    )
    assert "IDENTIFIER_KIND" in _reasons(_check_wages(bundle, tmp_path))


def test_schema_keywords_each_refuse_their_own_plant() -> None:
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["count"],
        "properties": {
            "count": {"type": "integer", "minimum": 0, "maximum": 9},
            "label": {"type": "string", "enum": ["A"], "pattern": "^[A-Z]$"},
        },
    }
    assert document_errors(schema, {"count": 1, "extra": 1}) == ("additional:extra",)
    assert "required:count" in document_errors(schema, {})
    assert (
        value_defect({"type": "integer", "minimum": 0, "maximum": 9}, "-1") == "minimum"
    )
    assert (
        value_defect({"type": "integer", "minimum": 0, "maximum": 9}, "10") == "maximum"
    )
    assert (
        value_defect({"type": "string", "enum": ["A"], "pattern": "^[A-Z]$"}, "B")
        == "enum"
    )
    assert value_defect({"type": "string", "pattern": "^[A-Z]$"}, "AA") == "pattern"
    assert value_defect({"type": "integer"}, "no") == "type"
