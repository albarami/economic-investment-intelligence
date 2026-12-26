"""Fourth-pass feed plants: one clean feed per contract, one defect per test.

Each test starts from a conforming specimen and breaks exactly one thing, so the
named reason is the only new refusal. The reason codes planted here are named by
the verification points V15-V101; the remaining plants cover every feed guard
that had no test (AGENTS.md rule 37).
"""

import json
from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    employment_row,
    ident,
    person,
    write_bundle,
    write_catalogue,
    write_register,
)
from feed_builders import (
    activity,
    catalogue,
    establishment,
    legal_entity,
    mobility_catalogue,
    mobility_feed,
    occupation_map,
    od_row,
    od_splits,
    parquet_feed,
    presence_row,
    presence_splits,
    presence_table,
    residence_feed,
    residence_row,
    split_row,
    write_coverage,
)
from test_contract_plants import _reasons, _wage_file, _wage_rows

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.constants import IDENTIFIER_COLUMNS
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.schema_check import value_defect


def _deps(
    *months: str,
    occupation_map: Path | None = None,
    occupation_release: tuple[tuple[str, str], ...] | None = None,
) -> FeedDependencies:
    chosen = months or ("2026-01",)
    released = (
        (("stand in title", "unmapped"),)
        if occupation_release is None
        else occupation_release
    )
    return FeedDependencies(
        register_months=tuple(
            RegisterMonth(month, frozenset({ESTABLISHMENT})) for month in chosen
        ),
        occupation_map=occupation_map,
        occupation_release=released,
    )


def _employment(bundle: Path, tmp_path: Path, dependencies: FeedDependencies):
    return check_feed(
        bundle,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        dependencies,
        GROUPS,
    )


def _wages(bundle: Path, tmp_path: Path, dependencies: FeedDependencies | None = None):
    return check_feed(
        bundle,
        "wages.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        dependencies or _deps(),
    )


def _residence(bundle: Path, tmp_path: Path, cells: Path | None = None):
    return check_feed(
        bundle,
        "residence.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        cells,
        None,
        GROUPS,
    )


def _mobility(bundle: Path, cells: Path | None):
    root = cells.parent if cells is not None else Path("/")
    return check_feed(
        bundle,
        "mobility.v1",
        root / "a.csv",
        root / "b.csv",
        cells,
        None,
        GROUPS,
    )


def _register(
    bundle: Path,
    tmp_path: Path,
    activity_map: Path | None = None,
    isic_classes: frozenset[str] | None = None,
):
    main, centre = tmp_path / "main.csv", tmp_path / "centre.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ())
    return check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        catalogue(tmp_path / "cells"),
        FeedDependencies(activity_map=activity_map, isic_classes=isic_classes),
        GROUPS,
    )


# F1: valid-input-refused points.


_WAGE_TYPES = {
    "salary_file": {
        "file_created_at": "TIMESTAMPTZ",
        "total_salaries": "DECIMAL(18,2)",
        "record_count": "BIGINT",
    },
    "salary_record": {
        "record_sequence": "BIGINT",
        "working_days": "BIGINT",
        "net_salary": "DECIMAL(18,2)",
        "basic_salary": "DECIMAL(18,2)",
        "extra_hours": "DECIMAL(5,2)",
        "extra_income": "DECIMAL(18,2)",
        "deductions": "DECIMAL(18,2)",
        "housing_allowance": "DECIMAL(18,2)",
        "food_allowance": "DECIMAL(18,2)",
        "transport_allowance": "DECIMAL(18,2)",
        "overtime_allowance": "DECIMAL(18,2)",
    },
}


def test_v20_a_typed_parquet_wages_feed_passes(tmp_path: Path) -> None:
    bundle = parquet_feed(
        tmp_path / "parquet",
        "wages.v1",
        _WAGE_TYPES,
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    report = _wages(bundle, tmp_path)
    assert "PARQUET_TYPE" not in _reasons(report)
    assert "SCHEMA_REJECTED" not in _reasons(report)
    assert report.verdict == "pass"


def test_v20_a_naive_timestamp_column_is_refused(tmp_path: Path) -> None:
    types = {name: dict(columns) for name, columns in _WAGE_TYPES.items()}
    types["salary_file"]["file_created_at"] = "TIMESTAMP"
    bundle = parquet_feed(
        tmp_path / "naive",
        "wages.v1",
        types,
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    assert "PARQUET_TYPE" in _reasons(_wages(bundle, tmp_path))


def test_v37_v38_dedup_and_merge_accept_the_records_the_contract_allows(
    tmp_path: Path,
) -> None:
    other = ident("E", "CD8N3P")
    deps = FeedDependencies(
        register_months=(
            RegisterMonth(
                "2026-01",
                frozenset({ESTABLISHMENT, other}),
                linked_groups=(frozenset({ESTABLISHMENT, other}),),
            ),
        ),
        occupation_release=(("stand in title", "unmapped"),),
    )
    dedup = write_bundle(
        tmp_path / "dedup",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(),
                employment_row(spell_start="2026-01-10", spell_end="2026-01-20"),
                employment_row(establishment_id=other),
            ]
        },
    )
    report = _employment(dedup, tmp_path, deps)
    assert report.verdict == "pass"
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
    merged = _employment(overlap, tmp_path, _deps())
    assert "SPELL_OVERLAP" not in _reasons(merged)
    assert merged.verdict == "pass"


def test_v17_precision_counts_significant_whole_digits() -> None:
    extra = {
        "type": "string",
        "pattern": "^-?[0-9]+(\\.[0-9]+)?$",
        "minimum": 0,
        "maximum": 999.99,
        "precision": 5,
        "scale": 2,
    }
    assert value_defect(extra, "0999.99") is None
    assert value_defect(extra, "999.99") is None
    net = {
        "type": "string",
        "pattern": "^-?[0-9]+(\\.[0-9]+)?$",
        "precision": 18,
        "scale": 2,
    }
    assert value_defect(net, "0" * 17 + "1.00") is None
    assert value_defect(net, "1" * 17 + ".00") == "precision"


def test_v44_a_pending_map_row_with_an_unused_target_passes(tmp_path: Path) -> None:
    mapping = occupation_map(
        tmp_path / "occ.csv", (("stand in title", "1111", "pending", ""),)
    )
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    report = _employment(bundle, tmp_path, _deps(occupation_map=mapping))
    assert "UNREVIEWED_MAPPING" not in _reasons(report)
    assert report.verdict == "pass"
    activity_map = occupation_map(
        tmp_path / "activity.csv", (("stand in", "9999", "pending", ""),)
    )
    main, centre = tmp_path / "a.csv", tmp_path / "b.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ())
    register = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [activity()],
        },
    )
    register_report = check_feed(
        register,
        "business_register.v1",
        main,
        centre,
        catalogue(tmp_path / "cells"),
        FeedDependencies(activity_map=activity_map),
        GROUPS,
    )
    assert "UNREVIEWED_MAPPING" not in _reasons(register_report)


# F2: not-fixed, new-gap and contract-rule-unenforced points, by number.


def test_v15_a_timestamp_time_of_day_is_validated(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {
            "salary_file": [_wage_file(file_created_at="2026-01-31T25:61:99Z")],
            "salary_record": [_wage_rows()],
        },
    )
    assert "IMPOSSIBLE_DATE" in _reasons(_wages(bundle, tmp_path))


def test_v16_integers_and_cells_stay_inside_64_bits(tmp_path: Path) -> None:
    assert value_defect({"type": "integer"}, "9" * 20) == "maximum"
    assert value_defect({"type": "integer"}, "-" + "9" * 20) == "minimum"
    cell = {"type": "integer", "format": "cell"}
    assert value_defect(cell, "9" * 20) == "maximum"
    assert value_defect(cell, "-5") == "minimum"
    assert value_defect(cell, "42") is None
    sequence = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [{**_wage_rows(), "record_sequence": "9" * 20}],
        },
    )
    assert "VALUE_RANGE" in _reasons(_wages(sequence, tmp_path))


def test_v22_v23_coverage_months_and_exclusion_shape(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    path = bundle / "coverage.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["months"] = [
        {"month": "2026-01", "status": "complete"},
        {"month": "2030-01", "status": "complete"},
    ]
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "COVERAGE_PERIOD" in _reasons(_wages(bundle, tmp_path))
    document["months"] = [{"month": "2026-01", "status": "complete"}]
    document["exclusions"] = [{"code": "x", "description": "y"}]
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "COVERAGE_INVALID" in _reasons(_wages(bundle, tmp_path))
    document["exclusions"] = [
        {"code": "x", "description": "y", "estimated_share": "lots"}
    ]
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "COVERAGE_INVALID" in _reasons(_wages(bundle, tmp_path))
    document["exclusions"] = [{"code": "x", "description": "y", "estimated_share": 1.5}]
    path.write_text(json.dumps(document), encoding="utf-8")
    assert "COVERAGE_INVALID" in _reasons(_wages(bundle, tmp_path))
    employment = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    write_coverage(employment, [])
    report = _employment(employment, tmp_path, _deps())
    assert "COVERAGE_PERIOD" in _reasons(report)


def test_v24_coverage_month_shape_and_wage_period(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    write_coverage(
        bundle,
        [
            {"month": "2026-1", "status": "complete"},
            {"month": "2026-01", "status": "complete"},
        ],
    )
    assert "COVERAGE_MONTH" in _reasons(_wages(bundle, tmp_path))
    write_coverage(
        bundle,
        [
            {"month": "2026-01", "status": "complete"},
            {"month": "2026-01", "status": "complete"},
        ],
    )
    assert "COVERAGE_MONTH" in _reasons(_wages(bundle, tmp_path))
    write_coverage(bundle, [])
    assert "WAGE_PERIOD_UNCOVERED" in _reasons(_wages(bundle, tmp_path))


def test_v26_record_sequence_compares_as_an_integer(tmp_path: Path) -> None:
    second = _wage_rows(person_id=person(2))
    second["record_sequence"] = "01"
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {
            "salary_file": [_wage_file(record_count="2", total_salaries="6000.00")],
            "salary_record": [_wage_rows(), second],
        },
    )
    assert "DUPLICATE_SEQUENCE" in _reasons(_wages(bundle, tmp_path))


def test_v30_a_look_alike_letter_is_refused(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [_wage_rows(person_id=ident("P", "K7Q2M9X\u017f"))],
        },
    )
    assert "IDENTIFIER_ALPHABET" in _reasons(_wages(bundle, tmp_path))


def test_v32_catalogue_fields_and_duplicate_cells(tmp_path: Path) -> None:
    maybe = tmp_path / "maybe.csv"
    write_catalogue(maybe, ((CELL, "8", "maybe"),))
    bundle = residence_feed(tmp_path / "feed", [residence_row()])
    assert "CATALOGUE_RESOLUTION_MISSING" in _reasons(
        _residence(bundle, tmp_path, maybe)
    )
    doubled = tmp_path / "doubled.csv"
    write_catalogue(doubled, ((CELL, "9", "true"), (CELL, "", "")))
    assert "CATALOGUE_DUPLICATE_CELL" in _reasons(_residence(bundle, tmp_path, doubled))


def test_v78_as_of_date_is_the_last_day_of_its_month(tmp_path: Path) -> None:
    register = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [legal_entity("2026-01-15")],
            "establishment": [establishment("2026-01-15")],
            "establishment_activity": [activity("2026-01-15")],
        },
    )
    assert "AS_OF_NOT_MONTH_END" in _reasons(_register(register, tmp_path))
    residence = residence_feed(tmp_path / "residence", [residence_row("2026-01-10")])
    assert "AS_OF_NOT_MONTH_END" in _reasons(
        _residence(residence, tmp_path, catalogue(tmp_path / "cells"))
    )


def test_v79_a_feed_holds_every_month_and_no_row_outside_it(tmp_path: Path) -> None:
    missing = write_bundle(
        tmp_path / "missing",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [activity()],
        },
        reference_period="2026-01/2026-02",
    )
    assert "PERIOD_MONTH_MISSING" in _reasons(_register(missing, tmp_path))
    outside = write_bundle(
        tmp_path / "outside",
        "employment.v1",
        {"employment_spell": [employment_row(reference_month="2026-05")]},
    )
    assert "PERIOD_OUTSIDE" in _reasons(_employment(outside, tmp_path, _deps()))
    residence = residence_feed(tmp_path / "residence", [residence_row("2026-05-31")])
    assert "PERIOD_OUTSIDE" in _reasons(
        _residence(residence, tmp_path, catalogue(tmp_path / "cells"))
    )


def _established(establishment_id: str, **overrides: str) -> dict[str, str]:
    return establishment(establishment_id=establishment_id, **overrides)


def test_v80_v81_register_cells_follow_the_residence_rule(tmp_path: Path) -> None:
    main, centre = tmp_path / "a.csv", tmp_path / "b.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ())
    cells = catalogue(tmp_path / "cells")
    rows = [_established(ident("E", f"AB{index:04d}")) for index in range(200)]
    activities = [activity(establishment_id=row["establishment_id"]) for row in rows]
    placed = [
        *rows,
        _established(ident("E", "ZZ99QW"), address_status="unresolved"),
    ]
    feed = write_bundle(
        tmp_path / "placed",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": placed,
            "establishment_activity": activities,
        },
    )
    reasons = _reasons(
        check_feed(feed, "business_register.v1", main, centre, cells, None, GROUPS)
    )
    assert "REGISTER_UNRESOLVED_PLACED" in reasons
    assert "QUALITY_SHARE_MISMATCH" not in reasons
    missing = [
        *rows,
        _established(ident("E", "ZZ98QV"), registered_cell=""),
    ]
    feed = write_bundle(
        tmp_path / "missing",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": missing,
            "establishment_activity": activities,
        },
    )
    reasons = _reasons(
        check_feed(feed, "business_register.v1", main, centre, cells, None, GROUPS)
    )
    assert "REGISTER_RESOLVED_NO_CELL" in reasons
    assert "QUALITY_SHARE_MISMATCH" not in reasons
    uncatalogued = write_bundle(
        tmp_path / "uncatalogued",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment(registered_cell="99")],
            "establishment_activity": [activity()],
        },
    )
    reasons = _reasons(
        check_feed(
            uncatalogued, "business_register.v1", main, centre, cells, None, GROUPS
        )
    )
    assert "CELL_NOT_IN_CATALOGUE" in reasons
    no_catalogue = write_bundle(
        tmp_path / "bare",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [activity()],
        },
    )
    reasons = _reasons(
        check_feed(
            no_catalogue, "business_register.v1", main, centre, None, None, GROUPS
        )
    )
    assert "MISSING_CELL_CATALOGUE" in reasons


def test_v97_v98_mobility_cells_and_windows(tmp_path: Path) -> None:
    cells = mobility_catalogue(tmp_path / "cells")
    od_res_nine = mobility_feed(tmp_path / "od-res", flows=[od_row(origin_cell=CELL)])
    assert "CELL_RESOLUTION" in _reasons(_mobility(od_res_nine, cells))
    wrong_presence = tmp_path / "wrong.csv"
    write_catalogue(
        wrong_presence,
        ((CELL, "7", "false"), ("43", "7", "false"), ("44", "7", "false")),
    )
    assert "CELL_RESOLUTION" in _reasons(
        _mobility(mobility_feed(tmp_path / "pres-res"), wrong_presence)
    )
    reversed_window = mobility_feed(
        tmp_path / "reversed",
        presence=[
            presence_row(
                segment,
                observation_start="2026-01-31",
                observation_end="2026-01-01",
            )
            for segment in ("resident", "worker", "visitor")
        ],
    )
    assert "OBSERVATION_REVERSED" in _reasons(_mobility(reversed_window, cells))
    two_windows = mobility_feed(
        tmp_path / "two",
        flows=[od_row(observation_start="2026-02-01", observation_end="2026-02-28")],
    )
    assert "OBSERVATION_WINDOWS" in _reasons(_mobility(two_windows, cells))
    bare = mobility_feed(tmp_path / "bare")
    assert "MISSING_CELL_CATALOGUE" in _reasons(_mobility(bare, None))
    no_dest = tmp_path / "nodest.csv"
    write_catalogue(no_dest, ((CELL, "9", "true"), ("43", "7", "false")))
    assert "CELL_NOT_IN_CATALOGUE" in _reasons(
        _mobility(mobility_feed(tmp_path / "nodest"), no_dest)
    )
    bad_gd = tmp_path / "badgd.csv"
    write_catalogue(
        bad_gd, ((CELL, "9", "true"), ("43", "maybe", "false"), ("44", "7", "false"))
    )
    assert "CATALOGUE_RESOLUTION_MISSING" in _reasons(
        _mobility(mobility_feed(tmp_path / "badgd"), bad_gd)
    )


def test_v99_one_row_per_declared_grain(tmp_path: Path) -> None:
    cells = mobility_catalogue(tmp_path / "cells")
    register = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [legal_entity(), legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [activity()],
        },
    )
    assert "DUPLICATE_GRAIN" in _reasons(_register(register, tmp_path))
    register = write_bundle(
        tmp_path / "register2",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment(), establishment()],
            "establishment_activity": [activity()],
        },
    )
    assert "DUPLICATE_GRAIN" in _reasons(_register(register, tmp_path))
    register = write_bundle(
        tmp_path / "register3",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [activity(), activity(is_primary="false")],
        },
    )
    assert "DUPLICATE_GRAIN" in _reasons(_register(register, tmp_path))
    for label, tables in (
        ("presence", {"presence": [*presence_table(), presence_row("resident")]}),
        ("flow", {"flows": [od_row(), od_row()]}),
        (
            "split",
            {
                "presence_split": [
                    *presence_splits(),
                    split_row("age_band", "other", "0"),
                ]
            },
        ),
        (
            "flow-split",
            {
                "od_split": [
                    *od_splits(),
                    split_row("age_band", "other", "0", flow=True),
                ]
            },
        ),
    ):
        bundle = mobility_feed(tmp_path / label, **tables)
        assert "DUPLICATE_GRAIN" in _reasons(_mobility(bundle, cells)), label


def test_v100_spells_stay_in_their_month_and_codes_are_unit_groups(
    tmp_path: Path,
) -> None:
    for kwargs, reason in (
        ({"spell_start": "2026-06-01"}, "SPELL_OUTSIDE_MONTH"),
        (
            {"spell_start": "2025-06-01", "spell_end": "2025-06-30"},
            "SPELL_OUTSIDE_MONTH",
        ),
        ({"occupation_code": "ZZZZ"}, "SCHEMA_REJECTED"),
    ):
        bundle = write_bundle(
            tmp_path / reason,
            "employment.v1",
            {"employment_spell": [employment_row(**kwargs)]},
        )
        assert reason in _reasons(_employment(bundle, tmp_path, _deps())), reason


def test_v101_register_wage_and_residence_guards(tmp_path: Path) -> None:
    orphan = write_bundle(
        tmp_path / "orphan",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment(legal_entity_id=ident("L", "ZZ99QN"))],
            "establishment_activity": [activity()],
        },
    )
    assert "LEGAL_ENTITY_ABSENT" in _reasons(_register(orphan, tmp_path))
    both_null = write_bundle(
        tmp_path / "both",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [
                activity(),
                activity(is_primary="false", activity_text="", activity_code=""),
            ],
        },
    )
    assert "ACTIVITY_BOTH_NULL" in _reasons(_register(both_null, tmp_path))
    counted = write_bundle(
        tmp_path / "counted",
        "wages.v1",
        {
            "salary_file": [_wage_file(record_count="2")],
            "salary_record": [_wage_rows()],
        },
    )
    assert "RECORD_COUNT" in _reasons(_wages(counted, tmp_path))
    reasoned = write_bundle(
        tmp_path / "reasoned",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [{**_wage_rows(), "deductions": "10.00"}],
        },
    )
    assert "DEDUCTION_REASON" in _reasons(_wages(reasoned, tmp_path))
    doubled = write_bundle(
        tmp_path / "doubled",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [
                _wage_rows(),
                {**_wage_rows(), "person_id": "syn-p-k7q2m9xd"},
            ],
        },
    )
    assert "DUPLICATE_PERSON_FILE" in _reasons(_wages(doubled, tmp_path))
    months = residence_feed(
        tmp_path / "months",
        [residence_row(), residence_row(person_id="SYN-P-K7Q2 M9XD")],
    )
    assert "DUPLICATE_PERSON_MONTH" in _reasons(
        _residence(months, tmp_path, catalogue(tmp_path / "cells"))
    )


def test_v18_value_range_plants(tmp_path: Path) -> None:
    salary = write_bundle(
        tmp_path / "salary",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [{**_wage_rows(), "net_salary": "1" * 17 + ".00"}],
        },
    )
    assert "VALUE_RANGE" in _reasons(_wages(salary, tmp_path))
    cells = mobility_catalogue(tmp_path / "cells")
    hourly = mobility_feed(
        tmp_path / "hour", presence=[presence_row("resident", hour="24")]
    )
    assert "VALUE_RANGE" in _reasons(_mobility(hourly, cells))


def test_v33_resolved_empty_cells_do_not_count(tmp_path: Path) -> None:
    cells = catalogue(tmp_path / "cells")
    rows = [residence_row(person_id=person(index)) for index in range(96)]
    rows.extend(
        residence_row(person_id=person(96 + index), residence_cell="")
        for index in range(4)
    )
    bundle = residence_feed(tmp_path / "feed", rows)
    assert "QUALITY_SHARE_MISMATCH" in _reasons(_residence(bundle, tmp_path, cells))


def test_v35_an_activity_without_an_establishment_fails(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [
                activity(),
                activity(establishment_id=ident("E", "ZZ97QT")),
            ],
        },
    )
    assert "ACTIVITY_WITHOUT_ESTABLISHMENT" in _reasons(_register(bundle, tmp_path))


def test_v40_v41_v43_occupation_map_plants(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    ambiguous = occupation_map(
        tmp_path / "ambiguous.csv",
        (
            ("stand in title", "1111", "mapped", "2026-01-15"),
            ("stand in title", "2211", "mapped", "2026-01-15"),
        ),
    )
    assert "AMBIGUOUS_MAPPING" in _reasons(
        _employment(bundle, tmp_path, _deps(occupation_map=ambiguous))
    )
    invalid = occupation_map(
        tmp_path / "invalid.csv",
        (("stand in title", "ABCD", "mapped", "2026-01-15"),),
    )
    assert "INVALID_OCCUPATION_TARGET" in _reasons(
        _employment(bundle, tmp_path, _deps(occupation_map=invalid))
    )
    zeros = occupation_map(
        tmp_path / "zeros.csv",
        (("stand in title", "0000", "mapped", "2026-01-15"),),
    )
    assert "INVALID_OCCUPATION_TARGET" in _reasons(
        _employment(bundle, tmp_path, _deps(occupation_map=zeros))
    )
    for status, reviewed in (("mapped", ""), ("pending", "2026-01-15")):
        path = occupation_map(
            tmp_path / f"review-{status}.csv",
            (("stand in title", "1111", status, reviewed),),
        )
        report = _employment(
            bundle,
            tmp_path,
            _deps(
                occupation_map=path,
                occupation_release=(("stand in title", "1"),),
            ),
        )
        assert "UNREVIEWED_MAPPING" in _reasons(report), status
    never = occupation_map(
        tmp_path / "never.csv",
        (("stand in title", "1111", "mapped", "never"),),
    )
    report = _employment(
        bundle,
        tmp_path,
        _deps(
            occupation_map=never,
            occupation_release=(("stand in title", "1"),),
        ),
    )
    assert "UNREVIEWED_MAPPING" in _reasons(report)
    unmapped = _employment(
        bundle,
        tmp_path,
        _deps(occupation_release=(("stand in title", "1"),)),
    )
    assert "UNMAPPED_COUNTED" in _reasons(unmapped)


def test_v27_v29_canonical_duplicate_plants(tmp_path: Path) -> None:
    doubled = write_bundle(
        tmp_path / "doubled",
        "wages.v1",
        {
            "salary_file": [
                _wage_file(),
                _wage_file(file_id="syn-f-zt8kq4wn"),
            ],
            "salary_record": [],
        },
    )
    assert "DUPLICATE_FILE" in _reasons(_wages(doubled, tmp_path))


# F3: plants for feed reason codes that had none.


def test_unknown_contract_and_contract_mismatch(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    unknown = check_feed(
        bundle,
        "stand_in_contract.v9",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
    )
    assert "UNKNOWN_CONTRACT" in _reasons(unknown)
    mismatched = check_feed(
        bundle, "wages.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert "CONTRACT_MISMATCH" in _reasons(mismatched)


def test_unreadable_csv_and_an_unknown_member_format(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    (bundle / "employment_spell.csv").write_bytes(b"\xff\xfe\xfe")
    report = _employment(bundle, tmp_path, _deps())
    assert "UNREADABLE" in _reasons(report)
    formatted = write_bundle(
        tmp_path / "formatted",
        "employment.v1",
        {"employment_spell": [employment_row()]},
        file_override={"employment_spell": "employment_spell.json"},
    )
    report = _employment(formatted, tmp_path, _deps())
    assert "FORMAT" in _reasons(report)


def test_linked_group_unapproved_and_header_map_plants(tmp_path: Path) -> None:
    group = ident("G", "H2MX7R")
    other = ident("E", "CD8N3P")
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [legal_entity(group_id=group)],
            "establishment": [establishment()],
            "establishment_activity": [activity()],
        },
    )
    deps = FeedDependencies(
        register_months=(
            RegisterMonth(
                "2026-01",
                frozenset({ESTABLISHMENT}),
                linked_groups=(frozenset({other}),),
            ),
        )
    )
    main = tmp_path / "main.csv"
    centre = tmp_path / "centre.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ())
    report = check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        catalogue(tmp_path / "cells"),
        deps,
        GROUPS,
    )
    assert "UNLINKED_GROUP" in _reasons(report)
    promoted = occupation_map(
        tmp_path / "promoted.csv", (("5610000", "5610", "mapped", "2026-01-15"),)
    )
    mapped = write_bundle(
        tmp_path / "mapped",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [
                activity(activity_code="5610000", activity_text="")
            ],
        },
    )
    assert "MISSING_ISIC_CLASSES" in _reasons(
        _register(mapped, tmp_path, activity_map=promoted)
    )
    assert "UNAPPROVED_ACTIVITY_MAP" in _reasons(
        _register(
            mapped,
            tmp_path,
            activity_map=promoted,
            isic_classes=frozenset({"9999"}),
        )
    )
    wrong_header = tmp_path / "wrong.csv"
    wrong_header.write_text("raw,target\nstand in,5610\n", encoding="utf-8")
    assert "MAP_HEADER" in _reasons(
        _register(mapped, tmp_path, activity_map=wrong_header)
    )


def test_register_deny_columns_and_missing_establishment(tmp_path: Path) -> None:
    denied = write_bundle(
        tmp_path / "denied",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [_wage_rows()],
        },
        extra_columns={"salary_file": ("worker_name",)},
    )
    assert "WAGE_DENY_COLUMN" in _reasons(_wages(denied, tmp_path))
    residence = write_bundle(
        tmp_path / "residence",
        "residence.v1",
        {"residence": [residence_row()]},
        extra_columns={"residence": ("street",)},
    )
    assert "ADDRESS_COLUMN" in _reasons(
        _residence(residence, tmp_path, catalogue(tmp_path / "cells"))
    )
    other_deps = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ident("E", "CD8N3P")})),),
        occupation_release=(("stand in title", "unmapped"),),
    )
    report = _employment(
        write_bundle(
            tmp_path / "away",
            "employment.v1",
            {"employment_spell": [employment_row()]},
        ),
        tmp_path,
        other_deps,
    )
    assert "ESTABLISHMENT_ABSENT" in _reasons(report)


def test_a_banded_record_and_a_wrong_coverage_contract(tmp_path: Path) -> None:
    banded = write_bundle(
        tmp_path / "banded",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [{**_wage_rows(), "payment_frequency": "B"}],
        },
    )
    assert "BAND_MISSING" not in _reasons(_wages(banded, tmp_path))
    wrong = write_bundle(
        tmp_path / "wrong",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [_wage_rows()],
        },
    )
    write_coverage(
        wrong,
        [{"month": "2026-01", "status": "complete"}],
        contract="residence.v1",
    )
    assert "COVERAGE_CONTRACT" in _reasons(_wages(wrong, tmp_path))


def test_wage_register_sites_for_month_and_employer(tmp_path: Path) -> None:
    other = ident("E", "CD8N3P")
    wrong_month = write_bundle(
        tmp_path / "month",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [_wage_rows()],
        },
    )
    report = _wages(
        wrong_month,
        tmp_path,
        _deps("2026-02"),
    )
    assert "WRONG_MONTH" in _reasons(report)
    absent = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({other})),)
    )
    bundle = write_bundle(
        tmp_path / "absent",
        "wages.v1",
        {
            "salary_file": [_wage_file()],
            "salary_record": [_wage_rows()],
        },
    )
    assert "ESTABLISHMENT_ABSENT" in _reasons(_wages(bundle, tmp_path, absent))


def test_a_person_at_two_establishments_needs_the_snapshot(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(),
                employment_row(establishment_id=ident("E", "CD8N3P")),
            ]
        },
    )
    reasons = _reasons(_employment(bundle, tmp_path, _deps()))
    assert "MISSING_REGISTER_SNAPSHOT" in reasons
    assert "ESTABLISHMENT_ABSENT" in reasons


def test_register_catalogue_resolution_and_ambiguous_map(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    write_catalogue(bad, ((CELL, "8", "maybe"),))
    main, centre = tmp_path / "a.csv", tmp_path / "b.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ())
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": [establishment()],
            "establishment_activity": [activity()],
        },
    )
    report = check_feed(bundle, "business_register.v1", main, centre, bad, None, GROUPS)
    assert "CATALOGUE_RESOLUTION_MISSING" in _reasons(report)
    wrong = tmp_path / "wrong.csv"
    write_catalogue(wrong, ((CELL, "8", "true"),))
    report = check_feed(
        bundle, "business_register.v1", main, centre, wrong, None, GROUPS
    )
    # Decision record 0030 item 5.
    assert "CELL_RESOLUTION" not in _reasons(report)
    ambiguous = occupation_map(
        tmp_path / "ambiguous.csv",
        (
            ("stand in", "5610", "mapped", "2026-01-15"),
            ("stand in", "2211", "mapped", "2026-01-15"),
        ),
    )
    report = check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        catalogue(tmp_path / "cells"),
        FeedDependencies(activity_map=ambiguous),
        GROUPS,
    )
    assert "AMBIGUOUS_MAPPING" in _reasons(report)


def test_quality_shares_for_register_and_occupation(tmp_path: Path) -> None:
    main, centre = tmp_path / "a.csv", tmp_path / "b.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ())
    rows = [_established(ident("E", f"AB{index:04d}")) for index in range(97)]
    rows.extend(
        _established(
            ident("E", f"CD{index:04d}"),
            address_status="unresolved",
            registered_cell="",
        )
        for index in range(3)
    )
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [legal_entity()],
            "establishment": rows,
            "establishment_activity": [
                activity(establishment_id=row["establishment_id"]) for row in rows
            ],
        },
    )
    reasons = _reasons(
        check_feed(
            bundle,
            "business_register.v1",
            main,
            centre,
            catalogue(tmp_path / "cells"),
            None,
            GROUPS,
        )
    )
    assert "QUALITY_SHARE_MISMATCH" in reasons
    spells = [employment_row(person_id=person(index)) for index in range(18)]
    spells.extend(
        employment_row(
            person_id=person(18 + index), occupation_text="", occupation_code=""
        )
        for index in range(2)
    )
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": spells},
    )
    assert "QUALITY_SHARE_MISMATCH" in _reasons(_employment(bundle, tmp_path, _deps()))


def test_v48_every_identifier_column_table_and_defect(tmp_path: Path) -> None:
    correct = {
        "E": "AB7K2Q",
        "L": "Q4W8NB",
        "G": "H2MX7R",
        "P": "K7Q2M9XD",
        "F": "ZT8KQ4WN",
    }

    def body(kind: str, defect: str) -> str:
        short = len(correct[kind]) == 6
        if defect == "kind":
            other = "P" if kind != "P" else "E"
            return ident(other, correct[other])
        if defect == "length":
            body_text = correct[kind][:-1] if short else "A" + correct[kind]
            return ident(kind, body_text)
        if defect == "alphabet":
            return ident(kind, "AB7KIQ" if short else "AB7KIQZZ")
        if defect == "digit_run":
            return ident(kind, "A12345" if short else "A1234567")
        return ident(kind, "1234A5" if short else "1234A567")

    expected = {
        "kind": "IDENTIFIER_KIND",
        "length": "IDENTIFIER_LENGTH",
        "alphabet": "IDENTIFIER_ALPHABET",
        "digit_run": "IDENTIFIER_DIGIT_RUN",
        "letters": "IDENTIFIER_LETTERS",
    }
    tables = {
        "legal_entity_id": ("legal_entity", "establishment"),
        "group_id": ("legal_entity",),
        "establishment_id": (
            "establishment",
            "establishment_activity",
            "employment_spell",
        ),
        "employer_establishment_id": ("salary_file",),
        "person_id": ("employment_spell", "salary_record", "residence"),
        "file_id": ("salary_file", "salary_record"),
    }
    assert set(tables) == set(IDENTIFIER_COLUMNS)
    for column, kind in IDENTIFIER_COLUMNS.items():
        for table in tables[column]:
            for defect, reason in expected.items():
                report = _identifier_report(tmp_path, table, column, body(kind, defect))
                assert reason in _reasons(report), (table, column, defect)


def _identifier_report(tmp_path: Path, table: str, column: str, value: str):
    folder = tmp_path / f"{table}-{column}-{value[-4:]}"
    if table in {"salary_file", "salary_record"}:
        file_row = _wage_file()
        record_row = _wage_rows()
        (file_row if table == "salary_file" else record_row)[column] = value
        bundle = write_bundle(
            folder,
            "wages.v1",
            {"salary_file": [file_row], "salary_record": [record_row]},
        )
        return _wages(bundle, tmp_path)
    if table == "employment_spell":
        bundle = write_bundle(
            folder,
            "employment.v1",
            {"employment_spell": [employment_row(**{column: value})]},
        )
        return _employment(bundle, tmp_path, _deps())
    if table == "residence":
        bundle = residence_feed(folder, [residence_row(**{column: value})])
        return _residence(bundle, tmp_path, catalogue(tmp_path / f"{column}-cells"))
    main = tmp_path / f"{table}-{column}-main.csv"
    centre = tmp_path / f"{table}-{column}-centre.csv"
    write_register(main, ("MAIN-REG-TOKEN",))
    write_register(centre, ())
    rows = {
        "legal_entity": [legal_entity()],
        "establishment": [establishment()],
        "establishment_activity": [activity()],
    }
    rows[table][0][column] = value
    bundle = write_bundle(folder, "business_register.v1", rows)
    return check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        catalogue(tmp_path / f"{table}-{column}-cells"),
        None,
        GROUPS,
    )


def _rule_reasons(report: Report) -> set[tuple[str, str]]:
    return {(entry.rule_id, entry.reason) for entry in report.entries}


def test_a_missing_gap_list_refuses(tmp_path: Path) -> None:
    """A coverage file whose known_gaps is missing is refused; a list passes."""
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    path = bundle / "coverage.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    del document["known_gaps"]
    path.write_text(json.dumps(document), encoding="utf-8")
    refused = _wages(bundle, tmp_path)
    assert ("DAT-06", "COVERAGE_INVALID") in _rule_reasons(refused)
    document["known_gaps"] = []
    path.write_text(json.dumps(document), encoding="utf-8")
    passed = _wages(bundle, tmp_path)
    assert passed.verdict == "pass"
    assert ("DAT-06", "COVERAGE_INVALID") not in _rule_reasons(passed)


def test_a_gap_list_that_is_no_list_refuses(tmp_path: Path) -> None:
    """A coverage file whose known_gaps is a text is refused; a list passes."""
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": [_wage_rows()]},
    )
    path = bundle / "coverage.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["known_gaps"] = "none"
    path.write_text(json.dumps(document), encoding="utf-8")
    refused = _wages(bundle, tmp_path)
    assert ("DAT-06", "COVERAGE_INVALID") in _rule_reasons(refused)
    document["known_gaps"] = []
    path.write_text(json.dumps(document), encoding="utf-8")
    passed = _wages(bundle, tmp_path)
    assert passed.verdict == "pass"
    assert ("DAT-06", "COVERAGE_INVALID") not in _rule_reasons(passed)
