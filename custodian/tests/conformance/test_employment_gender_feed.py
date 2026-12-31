"""Employment-only gender admission, using invented codes and bundles."""

import json
from dataclasses import replace

import pytest
from custodian.tests.conformance.builders import (
    CELL,
    ESTABLISHMENT,
    FC_NUMBER,
    GROUPS,
    MAIN_NUMBER,
    employment_row,
    write_bundle,
    write_catalogue,
    write_register,
)
from custodian.tests.worldgen.test_employment_gender import invented_gender

from eii_custodian.conformance.feed import _columns, check_feed
from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.conformance.schema_check import load_schema, row_errors
from eii_custodian.conformance.tally import Tally


def test_T1_nullable_contract():
    schema = load_schema("employment.v1", "employment_spell")
    assert "gender" in schema["properties"]
    assert schema["properties"]["gender"] == {"type": ["string", "null"]}
    assert "gender" not in schema["required"]
    for value in ("g1", ""):
        assert not any(
            "gender" in error for error in row_errors(schema, {"gender": value})
        )
    assert not any("gender" in error for error in row_errors(schema, {}))


@pytest.mark.parametrize("field", ["employment_gender", "worker_gender", "sex", "age"])
def test_T1_other_spellings(field):
    schema = load_schema("employment.v1", "employment_spell")
    assert f"additional:{field}" in row_errors(schema, {field: "g1"})


@pytest.mark.parametrize(
    "contract,table",
    [
        ("employment.v1", "employment_spell"),
        ("residence.v1", "residence"),
        ("wages.v1", "salary_record"),
        ("business_register.v1", "establishment"),
    ],
)
def test_T1_only_employment(contract, table):
    tally = Tally()
    _columns(contract, table, ("gender",), "synthetic", tally)
    assert bool(tally.entries()) == (contract != "employment.v1")
    if contract != "employment.v1":
        assert "additional:gender" in row_errors(
            load_schema(contract, table), {"gender": "g1"}
        )


@pytest.mark.parametrize(
    "place", ["grain", "identifier", "release", "release_registry", "join_note"]
)
def test_T9_never_a_key(monkeypatch, tmp_path, place):
    from dataclasses import replace

    from eii_custodian.conformance import constants, release_tables, schema_check

    assert hasattr(schema_check, "gender_structure_reason"), (
        "gender key guard is required"
    )
    schema = {"properties": {"gender": {"type": ["string", "null"]}}}
    if place == "grain":
        monkeypatch.setitem(constants.GRAIN_KEYS, "employment_spell", ("gender",))
    elif place == "identifier":
        monkeypatch.setitem(constants.IDENTIFIER_COLUMNS, "gender", "P")
    elif place == "release":
        monkeypatch.setitem(release_tables.KEYS, "invented", ("gender",))
    elif place == "release_registry":
        name = next(iter(release_tables.REGISTRY))
        monkeypatch.setitem(
            release_tables.REGISTRY,
            name,
            replace(release_tables.REGISTRY[name], key=("gender",)),
        )
    else:
        schema["joinNotes"] = ["person_id", "gender"]
    assert schema_check.gender_structure_reason(schema) == "GENDER_JOIN_FORBIDDEN"
    if place != "join_note":
        report = checked(
            tmp_path, [employment_row()], gaps=["Employment gender: not drawn"]
        )
        assert any(entry.reason == "GENDER_JOIN_FORBIDDEN" for entry in report.entries)


def checked(
    tmp_path,
    rows,
    *,
    status="not_drawn",
    gaps=None,
    declaration=None,
    omit_column=False,
):
    from eii_custodian.conformance import models

    assert hasattr(models.FeedDependencies, "gender_status"), (
        "employment coverage status is required"
    )
    bundle = write_bundle(
        tmp_path / "bundle", "employment.v1", {"employment_spell": rows}
    )
    if omit_column:
        import csv

        from eii_custodian.conformance.readers import sha256_file

        path = bundle / "employment_spell.csv"
        with path.open(newline="") as handle:
            reader = csv.DictReader(handle)
            fields = [name for name in reader.fieldnames if name != "gender"]
            values = [{k: v for k, v in row.items() if k != "gender"} for row in reader]
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fields)
            writer.writeheader()
            writer.writerows(values)
        manifest = json.loads((bundle / "feed_manifest.json").read_text())
        manifest["tables"][0]["sha256"] = sha256_file(path)
        (bundle / "feed_manifest.json").write_text(json.dumps(manifest))
    document = json.loads((bundle / "coverage.json").read_text())
    if gaps == "missing":
        document.pop("known_gaps", None)
    else:
        document["known_gaps"] = gaps
    (bundle / "coverage.json").write_text(json.dumps(document))
    main, fc, cells = (tmp_path / name for name in ("main.csv", "fc.csv", "cells.csv"))
    write_register(main, (MAIN_NUMBER,))
    write_register(fc, (FC_NUMBER,))
    write_catalogue(cells, ((CELL, "8", "true"),))
    deps = models.FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        gender_status=status,
        gender_declaration=declaration,
    )
    return check_feed(bundle, "employment.v1", main, fc, cells, deps, GROUPS)


@pytest.mark.parametrize("status", ["drawn", "not_drawn"])
def test_T8_missing_column_is_refused(tmp_path, status):
    """The field stands in every employment file, empty without a draw (0037)."""
    _state, declaration = invented_gender(tmp_path / "input")
    report = checked(
        tmp_path,
        [employment_row()],
        status=status,
        gaps=[] if status == "drawn" else ["Employment gender: not drawn"],
        declaration=declaration,
        omit_column=True,
    )
    assert ("DAT-08", "HEADER_MISSING") in {
        (entry.rule_id, entry.reason) for entry in report.entries
    }


@pytest.mark.parametrize("empty", [False, True])
def test_T8_confirmation_even_when_empty(tmp_path, empty):
    report = checked(
        tmp_path,
        [] if empty else [employment_row(gender="g1")],
        status="drawn",
        gaps=[],
    )
    assert any(
        entry.rule_id == "DAT-170" and entry.reason == "GENDER_DECLARATION_REQUIRED"
        for entry in report.entries
    )


def test_T8_unknown_status(tmp_path):
    report = checked(tmp_path, [employment_row()], status="invented", gaps=[])
    assert any(
        entry.rule_id == "DAT-170" and entry.reason == "GENDER_COVERAGE_MISMATCH"
        for entry in report.entries
    )


def test_T8_row_status_guard_empty():
    from eii_custodian.conformance import models, rules_employment

    assert hasattr(models.FeedDependencies, "gender_status")
    tally = Tally()
    rules_employment._gender(
        tally, (), models.FeedDependencies(gender_status="invented")
    )
    assert any(entry.reason == "GENDER_COVERAGE_MISMATCH" for entry in tally.entries())


@pytest.mark.parametrize("place", ["enum", "breakdown"])
def test_T9_codebook_proxy(place):
    from eii_custodian.conformance import schema_check

    assert hasattr(schema_check, "gender_structure_reason")
    reason = schema_check.gender_structure_reason
    for codes, answer in ((["g1"], "SCHEMA_REJECTED"), (["other"], None)):
        schema = {"properties": {"invented_proxy": {place: codes}}}
        assert reason(schema, ("g1",)) == answer


def test_T9_annotation_tokens_are_whole():
    from eii_custodian.conformance import schema_check

    assert hasattr(schema_check, "gender_structure_reason")
    reason = schema_check.gender_structure_reason
    for term in ("key", "keys", "join", "joins", "identifier", "identifiers"):
        assert reason({term: ["gender"]}) == "GENDER_JOIN_FORBIDDEN"
        for near in ("prefix" + term + "suffix", "و" + term):
            assert reason({near: ["gender"]}) is None
    for near in ("agendered", "gendered", "وgender"):
        assert reason({"join": [near]}) is None


@pytest.mark.parametrize("empty", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        "gap_absent",
        "gap_not_list",
        "gap_as_text",
        "gap_missing",
        "drawn_gap",
        "unknown_code",
        "empty_drawn",
        "filled_absent",
    ],
)
def test_T8_disagreements(tmp_path, empty, fault):
    _state, declaration = invented_gender(tmp_path / "input")
    rows = [] if empty else [employment_row(gender="")]
    status = "not_drawn"
    gaps = ["Employment gender: not drawn"]
    reason = "GENDER_COVERAGE_MISMATCH"
    if fault == "gap_absent":
        gaps = []
    elif fault == "gap_not_list":
        gaps = "invented"
    elif fault == "gap_as_text":
        gaps = "Employment gender: not drawn"
    elif fault == "gap_missing":
        gaps = "missing"
    elif fault == "drawn_gap":
        status = "drawn"
        rows = [] if empty else [employment_row(gender="g1")]
    elif fault == "unknown_code":
        status, gaps, reason = "drawn", [], "GENDER_CODE_UNCONFIRMED"
        rows = [employment_row(gender="invented_unknown")]
    elif fault == "empty_drawn":
        status, gaps, rows = "drawn", [], [employment_row()]
    elif fault == "filled_absent":
        rows = [employment_row(gender="g1")]
    report = checked(tmp_path, rows, status=status, gaps=gaps, declaration=declaration)
    assert any(
        entry.rule_id == "DAT-170" and entry.reason == reason
        for entry in report.entries
    )


@pytest.mark.parametrize("status", ["drawn", "not_drawn"])
def test_T7_feed_writer(tmp_path, status):
    from custodian.tests.worldgen.test_month_feed import document, rows, write
    from custodian.tests.worldgen.test_month_spells import DEFAULT, GROUPS, SEED, world

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.spells import derive_spells

    state, declaration = invented_gender(tmp_path / "input")
    december, companies = world(300)
    from eii_custodian.worldgen.calibration.further import GenderState

    prepare_gender(GenderState("not_drawn", None))
    kwargs = {}
    if status == "drawn":
        december = replace(
            december,
            stock=tuple({**row, "gender": "g1"} for row in december.stock),
            sidecar={**december.sidecar, "gender": {"status": "drawn"}},
        )
        kwargs = {"gender": prepare_gender(state, declaration)}
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED, **kwargs)
    result = write(
        walk,
        tmp_path,
        gender_status=status,
        gender_declaration=declaration if status == "drawn" else None,
    )
    assert result.report.verdict == "pass"
    with (tmp_path / "feed/employment_spell.csv").open() as handle:
        assert handle.readline().strip().split(",") == list(
            load_schema("employment.v1", "employment_spell")["properties"]
        )
    assert all(bool(row["gender"]) == (status == "drawn") for row in rows(tmp_path))
    coverage = document(tmp_path, "coverage.json")
    expected = [
        "Starts before January 2024 are not known; January starts mark the window boundary.",
        "Ends after December 2025 are not known.",
        "No occupation code is recorded.",
        *(["Employment gender: not drawn"] if status == "not_drawn" else []),
        f"{walk.companies_without_date} companies have no registration date.",
    ]
    assert coverage["known_gaps"] == expected


@pytest.mark.parametrize("empty", [False, True])
@pytest.mark.parametrize("status", ["drawn", "not_drawn"])
def test_T8_agreement_passes(tmp_path, empty, status):
    """The harmless form of the cases above: rows, status and gap list agree."""
    _state, declaration = invented_gender(tmp_path / "input")
    drawn = status == "drawn"
    rows = [] if empty else [employment_row(gender="g1" if drawn else "")]
    gaps = [] if drawn else ["Employment gender: not drawn"]
    report = checked(tmp_path, rows, status=status, gaps=gaps, declaration=declaration)
    assert not [entry for entry in report.entries if entry.rule_id == "DAT-170"]
    if not empty:
        assert report.verdict == "pass", report.text()
