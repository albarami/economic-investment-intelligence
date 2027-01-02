"""Invented multi-fault feeds pin arrival order before the one-pass conversion."""

import inspect
import json
import random
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    PERSON,
    SALARY_FILE,
    employment_row,
    ident,
    write_bundle,
    write_catalogue,
)
from feed_builders import (
    activity,
    catalogue,
    establishment,
    legal_entity,
    mobility_catalogue,
    occupation_map,
    od_row,
    od_splits,
    presence_row,
    presence_splits,
    registers,
    residence_row,
    split_row,
)
from whole_feed import check_feed as whole_check

from eii_custodian.conformance import constants, feed
from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.models import (
    FeedDependencies,
    GenderDeclaration,
    NationalityList,
)
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.rules_employment import check_employment
from eii_custodian.conformance.rules_mobility import check_mobility
from eii_custodian.conformance.rules_register import check_register
from eii_custodian.conformance.rules_residence import check_residence
from eii_custodian.conformance.rules_wages import check_wages
from eii_custodian.conformance.tally import Tally

CONTRACTS = tuple(CONTRACT_TABLES)
VARIANTS = ("absent", "catalogue", "mapping", "legacy", "isic")


def _once(tally: Tally, reason: str, index: int) -> None:
    # Reach behaviour assertions on the base, whose once has no row argument.
    if "index" in inspect.signature(Tally.once).parameters:
        tally.once("DAT-09", reason, index=index)
    else:
        tally.once("DAT-09", reason)


def test_once_at_a_row_sorts_without_marking_and_keeps_counts() -> None:
    tally = Tally()
    tally.at(1, 0)
    tally.hit("DAT-09", "LAST", "table", 2)
    _once(tally, "MIDDLE", 1)
    tally.hit("DAT-09", "FIRST", "table", 0)
    _once(tally, "MIDDLE", 1)
    assert tally.entries() == [
        Entry("DAT-09", "FIRST", 1, "refuse"),
        Entry("DAT-09", "MIDDLE", 1, "refuse"),
        Entry("DAT-09", "LAST", 1, "refuse"),
    ]
    assert tally.quarantine == {("table", 0), ("table", 2)}
    assert tally.marked("table") == 2
    assert tally.marked("MIDDLE") == 0
    before = tally.entries(), tally.quarantine
    with pytest.raises(ValueError, match=r"^the row index must be nonnegative$"):
        _once(tally, "NEGATIVE", -1)
    assert (tally.entries(), tally.quarantine) == before


def test_once_rejects_a_negative_row_before_changing_state() -> None:
    tally = Tally()
    before = tally.entries(), tally.quarantine
    with pytest.raises(ValueError, match=r"^the row index must be nonnegative$"):
        _once(tally, "NEGATIVE", -1)
    assert (tally.entries(), tally.quarantine) == before


class RecordingTally(Tally):
    """Keep the actual sayings, including their assigned place, for replay."""

    def __init__(self) -> None:
        super().__init__()
        self.sayings: list[
            tuple[tuple[int, int] | None, bool, str, str, int | None]
        ] = []
        self.visits: list[tuple[int, int]] = []
        self.sites: dict[tuple[int, int], set[tuple[str, int]]] = defaultdict(set)

    def at(self, step: int, table: int, part: int = 0) -> None:
        self.visits.append((step, table))
        caller = inspect.currentframe()
        assert caller is not None and caller.f_back is not None
        caller = caller.f_back
        self.sites[step, table].add((caller.f_code.co_filename, caller.f_lineno))
        super().at(step, table, part)

    def take(self, draft: Tally) -> None:
        recorded = getattr(draft, "sayings", None)
        if recorded is not None:
            self.sayings.extend(recorded)
        super().take(draft)

    def _say(self, key: tuple[str, str], once: bool, index: int | None) -> None:
        self.sayings.append((self._place, once, *key, index))
        super()._say(key, once, index)


def _tables(contract: str, variant: str) -> dict[str, list[dict[str, str]]]:
    if contract == "business_register.v1":
        code = "561000" if variant == "legacy" else "1234567"
        return {
            "legal_entity": [
                legal_entity(),
                legal_entity(),
                legal_entity(as_of_date=""),
            ],
            "establishment": [
                establishment(address_status="unresolved", registered_cell=CELL),
                establishment(establishment_id=ident("E", "BC7K2Q")),
                establishment(address_status="resolved", registered_cell=""),
            ],
            "establishment_activity": [
                activity(activity_text="", activity_code=""),
                activity(activity_code=code, activity_text="mapped"),
                activity(activity_code="123456", activity_text="pending"),
                activity(activity_code="7654321", activity_text="pending"),
            ],
        }
    if contract == "employment.v1":
        return {
            "employment_spell": [
                employment_row(
                    employer_sector="public",
                    spell_start="2026-03-01",
                    spell_end="2025-12-01",
                ),
                employment_row(
                    establishment_id=ident("E", "BC7K2Q"),
                    occupation_code="",
                    occupation_text="",
                    nationality_group="absent",
                ),
                employment_row(nationality_group="international_visitors"),
            ]
        }
    if contract == "wages.v1":
        file = {
            "file_id": SALARY_FILE,
            "salary_month": "2026-02",
            "employer_establishment_id": ESTABLISHMENT,
            "record_count": "9",
            "total_salaries": "9000",
        }
        record = {
            "file_id": ident("F", "AT8KQ4WN"),
            "person_id": PERSON,
            "record_sequence": "1",
            "basic_salary": "0",
            "net_salary": "10",
            "working_days": "30",
            "deductions": "2",
            "deduction_reason_code": "",
        }
        return {
            "salary_file": [file, dict(file)],
            "salary_record": [record, {**record, "record_sequence": "01"}],
        }
    if contract == "residence.v1":
        return {
            "residence": [
                residence_row(cell_status="resolved", residence_cell=""),
                residence_row(housing_class="unknown"),
                residence_row(cell_status="unresolved"),
            ]
        }
    return {
        "presence_hourly": [
            presence_row("resident", panel_devices="1"),
            *[
                presence_row(s, expanded_presence="-1")
                for s in ("resident", "worker", "visitor")
            ],
            presence_row(
                "resident",
                hour="25",
                expansion_factor="0.5",
                summer="true",
                day_type="match_day",
            ),
            *[presence_row(s, hour="9") for s in ("resident", "worker", "visitor")],
        ],
        "od_hourly": [
            od_row(panel_devices="1"),
            od_row(),
            od_row(
                hour="26",
                expansion_factor="0.5",
                summer="true",
                day_type="match_day",
                observation_start="2026-02-01",
            ),
        ],
        "presence_split_hourly": [
            split_row("gender", "invalid", "-1", hour="23"),
            *presence_splits(),
            split_row("nationality_group", "absent", "1", hour="9"),
        ],
        "od_split_hourly": [
            split_row("gender", "invalid", "-1", flow=True, hour="23"),
            *od_splits(),
            split_row("nationality_group", "absent", "1", flow=True),
        ],
    }


def _dependencies(root: Path, variant: str) -> FeedDependencies:
    code = "561000" if variant == "legacy" else "1234567"
    mapping = occupation_map(
        root / "mapping.csv",
        (
            (code, "1234", "mapped", "2026-01-01"),
            (code, "5678", "mapped", "2026-01-01"),
            ("123456", "1234", "pending", ""),
            ("7654321", "7654", "pending", ""),
            ("1111", "invalid", "mapped", "2026-01-01"),
        ),
    )
    return FeedDependencies(
        activity_map=mapping,
        occupation_map=mapping,
        isic_classes=frozenset() if variant == "isic" else None,
        occupation_release=(("1111", "1"), ("unknown", "2")),
    )


def _run_alone(contract: str, tally: Tally, root: Path, variant: str) -> None:
    tables = {name: tuple(rows) for name, rows in _tables(contract, variant).items()}
    dependencies = _dependencies(root, variant)
    nationality = (
        NationalityList(GROUPS)
        if variant != "absent"
        else NationalityList(refusal="MISSING_NATIONALITY_LIST")
    )
    cells = None if variant == "absent" else {CELL: ("6", "invalid")}
    if contract == "business_register.v1":
        check_register(tally, tables, dependencies, nationality, cells)
    elif contract == "employment.v1":
        check_employment(
            tally, tables["employment_spell"], dependencies, nationality, "synthetic"
        )
    elif contract == "wages.v1":
        check_wages(
            tally,
            tables["salary_file"],
            tables["salary_record"],
            dependencies,
            (("2026-01", "incomplete"),),
            "2026-01/2026-02",
        )
    elif contract == "residence.v1":
        check_residence(tally, tables["residence"], cells)
    else:
        check_mobility(tally, tables, cells, nationality)


def _run_feed(
    root: Path, contract: str, variant: str, monkeypatch: pytest.MonkeyPatch
) -> RecordingTally:
    tables = _tables(contract, variant)
    # Row-marker faults occur after all semantic rules and must name that step.
    if contract in {"business_register.v1", "residence.v1"}:
        next(iter(tables.values()))[0]["origin"] = "simulated"
    bundle = write_bundle(root / "bundle", contract, tables)
    document = json.loads((bundle / "feed_manifest.json").read_text())
    document.pop("seed")
    document["tables"][0]["sha256"] = "wrong"
    (bundle / "feed_manifest.json").write_text(json.dumps(document))
    (bundle / "unexpected").write_text("invented")
    main, centre = registers(root)
    if variant == "absent":
        main.unlink()
        cells = None
    else:
        cells = (
            mobility_catalogue(root) if contract == "mobility.v1" else catalogue(root)
        )
        if contract == "mobility.v1" and variant == "catalogue":
            write_catalogue(
                cells,
                ((CELL, "7", "true"), ("43", "9", "true"), ("44", "6", "invalid")),
            )
        if variant == "catalogue":
            with cells.open("a") as handle:
                handle.write(f"{CELL},9,true\n")
    tally = RecordingTally()
    monkeypatch.setattr(feed, "Tally", lambda: tally)
    report = feed.check_feed(
        bundle, contract, main, centre, cells, _dependencies(root, variant), GROUPS
    )
    assert report.entries == tuple(tally.entries())
    return tally


@pytest.mark.parametrize("contract", CONTRACTS)
@pytest.mark.parametrize("variant", VARIANTS)
def test_oracle_matches_the_order_of_arrival(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contract: str, variant: str
) -> None:
    placed = _run_feed(tmp_path, contract, variant, monkeypatch)
    with monkeypatch.context() as patch:
        patch.setattr(Tally, "at", lambda self, step, table, part=0: None)
        arrival = _run_feed(tmp_path, contract, variant, patch)
    main, centre = tmp_path / "main.csv", tmp_path / "centre.csv"
    cells = None if variant == "absent" else tmp_path / "cells.csv"
    whole = whole_check(
        tmp_path / "bundle",
        contract,
        main,
        centre,
        cells,
        _dependencies(tmp_path, variant),
        GROUPS,
    )
    assert tuple(placed.entries()) == whole.entries
    assert placed.quarantine == arrival.quarantine


def _replay(tally: RecordingTally, seed: int) -> list[Entry]:
    groups: dict[tuple[tuple[int, int] | None, int | None], list[Any]] = defaultdict(
        list
    )
    for saying in tally.sayings:
        groups[(saying[0], saying[-1])].append(saying)
    keys = list(groups)
    random.Random(seed).shuffle(keys)
    replay = Tally()
    for key in keys:
        for place, once, rule, reason, index in groups[key]:
            if place is not None:
                replay.at(*place)
            if once:
                if "index" in inspect.signature(Tally.once).parameters:
                    replay.once(rule, reason, index=index)
                else:
                    replay.once(rule, reason)
            else:
                replay.hit(rule, reason, index=index)
    return replay.entries()


@pytest.mark.parametrize("contract", CONTRACTS)
@pytest.mark.parametrize("variant", VARIANTS)
def test_places_carry_the_order_in_seeded_replays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contract: str, variant: str
) -> None:
    tally = _run_feed(tmp_path, contract, variant, monkeypatch)
    assert tally.sayings and all(s[0] is not None for s in tally.sayings), (
        "every saying needs a place"
    )
    row_steps = {
        "CATALOGUE",
        "SEMANTICS",
        "REGISTER_ACTIVITY_ROWS",
        "REGISTER_CELL_ROWS",
        "EMPLOYMENT_DATES",
        "RESIDENCE_ROWS",
        "MOBILITY_CELL_DETAILS",
        "MOBILITY_RANGE_PRESENCE",
        "MOBILITY_RANGE_FLOW",
        "MOBILITY_PRESENCE_SPLIT_ROWS",
        "MOBILITY_FLOW_SPLIT_ROWS",
    }
    for place, once, _rule, reason, index in tally.sayings:
        assert place is not None
        if once and constants.Step(place[0]).name in row_steps:
            assert index is not None, (place, reason, "row-loop once needs its row")
    for seed in range(40):
        assert _replay(tally, seed) == tally.entries(), (contract, variant, seed)


@pytest.mark.parametrize("contract", CONTRACTS)
def test_no_saying_precedes_at_and_steps_never_go_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contract: str
) -> None:
    tally = _run_feed(tmp_path, contract, "absent", monkeypatch)
    assert all(s[0] is not None for s in tally.sayings), "nothing may be said before at"
    steps = getattr(constants, "Step", None)
    assert steps is not None, "feed steps need one named declaration"
    assert any(place[0] == steps.MARKERS for place in tally.visits), (
        "row markers need their own place"
    )


def test_named_step_and_walk_numbers_are_unique() -> None:
    steps = getattr(constants, "Step", None)
    assert steps is not None, "all feed steps and rule walks must be named together"
    members = list(steps.__members__.values())
    assert len(members) == len(set(members)), "two walks may not share a number"
    assert [int(step) for step in members] == sorted(int(step) for step in members)


@pytest.mark.parametrize("contract", CONTRACTS)
def test_rule_walk_places_are_distinct_and_in_order(
    tmp_path: Path, contract: str
) -> None:
    tally = RecordingTally()
    _run_alone(contract, tally, tmp_path, "mapping")
    assert tally.visits, "standalone rules must name each walk"
    assert tally.visits == sorted(tally.visits)
    assert all(len(sites) == 1 for sites in tally.sites.values()), tally.sites


# Captured from the unchanged base before assigning any place. Never refreshed.
ALONE_EXPECTED: dict[tuple[str, str], list[tuple[str, str, int, str]]] = {
    ("business_register.v1", "absent"): [
        ("DAT-12", "REGISTRATION_REPEATED", 3, "refuse"),
        ("DAT-21", "ACTIVITY_BOTH_NULL", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-24", "MISSING_ISIC_CLASSES", 1, "refuse"),
        ("DAT-22", "LEGACY_PREFIX_MAPPED", 1, "refuse"),
        ("DAT-03", "UNREVIEWED_MAPPING", 1, "refuse"),
        ("DAT-23", "PRIMARY_ACTIVITY", 1, "refuse"),
        ("DAT-07", "REGISTER_UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-51", "MISSING_CELL_CATALOGUE", 1, "refuse"),
        ("DAT-07", "REGISTER_RESOLVED_NO_CELL", 1, "refuse"),
        ("DAT-24", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("business_register.v1", "catalogue"): [
        ("DAT-12", "REGISTRATION_REPEATED", 3, "refuse"),
        ("DAT-21", "ACTIVITY_BOTH_NULL", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-24", "MISSING_ISIC_CLASSES", 1, "refuse"),
        ("DAT-22", "LEGACY_PREFIX_MAPPED", 1, "refuse"),
        ("DAT-03", "UNREVIEWED_MAPPING", 1, "refuse"),
        ("DAT-23", "PRIMARY_ACTIVITY", 1, "refuse"),
        ("DAT-07", "REGISTER_UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-07", "REGISTER_RESOLVED_NO_CELL", 1, "refuse"),
        ("DAT-24", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("business_register.v1", "isic"): [
        ("DAT-12", "REGISTRATION_REPEATED", 3, "refuse"),
        ("DAT-21", "ACTIVITY_BOTH_NULL", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-24", "UNAPPROVED_ACTIVITY_MAP", 1, "refuse"),
        ("DAT-22", "LEGACY_PREFIX_MAPPED", 1, "refuse"),
        ("DAT-03", "UNREVIEWED_MAPPING", 1, "refuse"),
        ("DAT-23", "PRIMARY_ACTIVITY", 1, "refuse"),
        ("DAT-07", "REGISTER_UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-07", "REGISTER_RESOLVED_NO_CELL", 1, "refuse"),
        ("DAT-24", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("business_register.v1", "legacy"): [
        ("DAT-12", "REGISTRATION_REPEATED", 3, "refuse"),
        ("DAT-21", "ACTIVITY_BOTH_NULL", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-22", "LEGACY_PREFIX_MAPPED", 1, "refuse"),
        ("DAT-03", "UNREVIEWED_MAPPING", 1, "refuse"),
        ("DAT-23", "PRIMARY_ACTIVITY", 1, "refuse"),
        ("DAT-07", "REGISTER_UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-07", "REGISTER_RESOLVED_NO_CELL", 1, "refuse"),
        ("DAT-24", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("business_register.v1", "mapping"): [
        ("DAT-12", "REGISTRATION_REPEATED", 3, "refuse"),
        ("DAT-21", "ACTIVITY_BOTH_NULL", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-24", "MISSING_ISIC_CLASSES", 1, "refuse"),
        ("DAT-22", "LEGACY_PREFIX_MAPPED", 1, "refuse"),
        ("DAT-03", "UNREVIEWED_MAPPING", 1, "refuse"),
        ("DAT-23", "PRIMARY_ACTIVITY", 1, "refuse"),
        ("DAT-07", "REGISTER_UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-07", "REGISTER_RESOLVED_NO_CELL", 1, "refuse"),
        ("DAT-24", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("employment.v1", "absent"): [
        ("DAT-33", "EMPLOYER_SECTOR", 1, "refuse"),
        ("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        ("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-32", "SPELL_OUTSIDE_MONTH", 2, "refuse"),
        ("DAT-30", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-31", "INVALID_OCCUPATION_TARGET", 1, "refuse"),
        ("DAT-31", "UNMAPPED_COUNTED", 1, "refuse"),
        ("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER", 1, "refuse"),
        ("DAT-169", "MISSING_NATIONALITY_LIST", 1, "refuse"),
        ("DAT-34", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("employment.v1", "catalogue"): [
        ("DAT-33", "EMPLOYER_SECTOR", 1, "refuse"),
        ("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        ("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-32", "SPELL_OUTSIDE_MONTH", 2, "refuse"),
        ("DAT-30", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-31", "INVALID_OCCUPATION_TARGET", 1, "refuse"),
        ("DAT-31", "UNMAPPED_COUNTED", 1, "refuse"),
        ("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 2, "refuse"),
        ("DAT-34", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("employment.v1", "isic"): [
        ("DAT-33", "EMPLOYER_SECTOR", 1, "refuse"),
        ("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        ("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-32", "SPELL_OUTSIDE_MONTH", 2, "refuse"),
        ("DAT-30", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-31", "INVALID_OCCUPATION_TARGET", 1, "refuse"),
        ("DAT-31", "UNMAPPED_COUNTED", 1, "refuse"),
        ("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 2, "refuse"),
        ("DAT-34", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("employment.v1", "legacy"): [
        ("DAT-33", "EMPLOYER_SECTOR", 1, "refuse"),
        ("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        ("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-32", "SPELL_OUTSIDE_MONTH", 2, "refuse"),
        ("DAT-30", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-31", "INVALID_OCCUPATION_TARGET", 1, "refuse"),
        ("DAT-31", "UNMAPPED_COUNTED", 1, "refuse"),
        ("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 2, "refuse"),
        ("DAT-34", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("employment.v1", "mapping"): [
        ("DAT-33", "EMPLOYER_SECTOR", 1, "refuse"),
        ("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        ("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-32", "SPELL_OUTSIDE_MONTH", 2, "refuse"),
        ("DAT-30", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-03", "AMBIGUOUS_MAPPING", 1, "refuse"),
        ("DAT-31", "INVALID_OCCUPATION_TARGET", 1, "refuse"),
        ("DAT-31", "UNMAPPED_COUNTED", 1, "refuse"),
        ("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 2, "refuse"),
        ("DAT-34", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("mobility.v1", "absent"): [
        ("DAT-60", "PANEL_BELOW_MINIMUM", 2, "refuse"),
        ("DAT-169", "NEGATIVE_COUNT", 1, "refuse"),
        ("DAT-62", "MISSING_CELL_CATALOGUE", 1, "refuse"),
        ("DAT-05", "OBSERVATION_REVERSED", 1, "refuse"),
        ("DAT-05", "OBSERVATION_WINDOWS", 1, "refuse"),
        ("DAT-64", "EXPANSION_FACTOR", 1, "refuse"),
        ("DAT-64", "HOUR_OUT_OF_RANGE", 1, "refuse"),
        ("DAT-64", "SUMMER_EVENT_DAY", 1, "refuse"),
        ("DAT-169", "SPLIT_VALUE_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse"),
        ("DAT-169", "MISSING_NATIONALITY_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse"),
        ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
    ],
    ("mobility.v1", "catalogue"): [
        ("DAT-60", "PANEL_BELOW_MINIMUM", 2, "refuse"),
        ("DAT-169", "NEGATIVE_COUNT", 1, "refuse"),
        ("DAT-62", "CELL_NOT_IN_CATALOGUE", 1, "refuse"),
        ("DAT-62", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-05", "OBSERVATION_REVERSED", 1, "refuse"),
        ("DAT-05", "OBSERVATION_WINDOWS", 1, "refuse"),
        ("DAT-64", "EXPANSION_FACTOR", 1, "refuse"),
        ("DAT-64", "HOUR_OUT_OF_RANGE", 1, "refuse"),
        ("DAT-64", "SUMMER_EVENT_DAY", 1, "refuse"),
        ("DAT-169", "SPLIT_VALUE_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse"),
        ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
    ],
    ("mobility.v1", "isic"): [
        ("DAT-60", "PANEL_BELOW_MINIMUM", 2, "refuse"),
        ("DAT-169", "NEGATIVE_COUNT", 1, "refuse"),
        ("DAT-62", "CELL_NOT_IN_CATALOGUE", 1, "refuse"),
        ("DAT-62", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-05", "OBSERVATION_REVERSED", 1, "refuse"),
        ("DAT-05", "OBSERVATION_WINDOWS", 1, "refuse"),
        ("DAT-64", "EXPANSION_FACTOR", 1, "refuse"),
        ("DAT-64", "HOUR_OUT_OF_RANGE", 1, "refuse"),
        ("DAT-64", "SUMMER_EVENT_DAY", 1, "refuse"),
        ("DAT-169", "SPLIT_VALUE_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse"),
        ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
    ],
    ("mobility.v1", "legacy"): [
        ("DAT-60", "PANEL_BELOW_MINIMUM", 2, "refuse"),
        ("DAT-169", "NEGATIVE_COUNT", 1, "refuse"),
        ("DAT-62", "CELL_NOT_IN_CATALOGUE", 1, "refuse"),
        ("DAT-62", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-05", "OBSERVATION_REVERSED", 1, "refuse"),
        ("DAT-05", "OBSERVATION_WINDOWS", 1, "refuse"),
        ("DAT-64", "EXPANSION_FACTOR", 1, "refuse"),
        ("DAT-64", "HOUR_OUT_OF_RANGE", 1, "refuse"),
        ("DAT-64", "SUMMER_EVENT_DAY", 1, "refuse"),
        ("DAT-169", "SPLIT_VALUE_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse"),
        ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
    ],
    ("mobility.v1", "mapping"): [
        ("DAT-60", "PANEL_BELOW_MINIMUM", 2, "refuse"),
        ("DAT-169", "NEGATIVE_COUNT", 1, "refuse"),
        ("DAT-62", "CELL_NOT_IN_CATALOGUE", 1, "refuse"),
        ("DAT-62", "CATALOGUE_RESOLUTION_MISSING", 1, "refuse"),
        ("DAT-05", "OBSERVATION_REVERSED", 1, "refuse"),
        ("DAT-05", "OBSERVATION_WINDOWS", 1, "refuse"),
        ("DAT-64", "EXPANSION_FACTOR", 1, "refuse"),
        ("DAT-64", "HOUR_OUT_OF_RANGE", 1, "refuse"),
        ("DAT-64", "SUMMER_EVENT_DAY", 1, "refuse"),
        ("DAT-169", "SPLIT_VALUE_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse"),
        ("DAT-169", "NATIONALITY_NOT_IN_LIST", 1, "refuse"),
        ("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse"),
        ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
    ],
    ("residence.v1", "absent"): [
        ("DAT-51", "RESOLVED_WITHOUT_CELL", 1, "refuse"),
        ("DAT-52", "DUPLICATE_PERSON_MONTH", 2, "refuse"),
        ("DAT-51", "MISSING_CELL_CATALOGUE", 1, "refuse"),
        ("DAT-53", "UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("residence.v1", "catalogue"): [
        ("DAT-51", "RESOLVED_WITHOUT_CELL", 1, "refuse"),
        ("DAT-52", "DUPLICATE_PERSON_MONTH", 2, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 2, "refuse"),
        ("DAT-53", "UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("residence.v1", "isic"): [
        ("DAT-51", "RESOLVED_WITHOUT_CELL", 1, "refuse"),
        ("DAT-52", "DUPLICATE_PERSON_MONTH", 2, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 2, "refuse"),
        ("DAT-53", "UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("residence.v1", "legacy"): [
        ("DAT-51", "RESOLVED_WITHOUT_CELL", 1, "refuse"),
        ("DAT-52", "DUPLICATE_PERSON_MONTH", 2, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 2, "refuse"),
        ("DAT-53", "UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("residence.v1", "mapping"): [
        ("DAT-51", "RESOLVED_WITHOUT_CELL", 1, "refuse"),
        ("DAT-52", "DUPLICATE_PERSON_MONTH", 2, "refuse"),
        ("DAT-51", "CATALOGUE_RESOLUTION_MISSING", 2, "refuse"),
        ("DAT-53", "UNRESOLVED_PLACED", 1, "refuse"),
        ("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ],
    ("wages.v1", "absent"): [
        ("DAT-41", "DUPLICATE_FILE", 1, "refuse"),
        ("DAT-41", "ORPHAN_RECORD", 2, "refuse"),
        ("DAT-41", "DUPLICATE_SEQUENCE", 1, "refuse"),
        ("DAT-41", "RECORD_COUNT", 2, "refuse"),
        ("DAT-47", "WAGE_TOTAL", 2, "refuse"),
        ("DAT-43", "BASIC_NOT_POSITIVE", 2, "refuse"),
        ("DAT-43", "DEDUCTION_REASON", 2, "refuse"),
        ("DAT-42", "DUPLICATE_PERSON_FILE", 1, "refuse"),
        ("DAT-47", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
        ("DAT-46", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-45", "MISSING_RELEASE_WINDOW", 1, "refuse"),
        ("DAT-45", "WAGE_PERIOD_UNCOVERED", 1, "refuse"),
        ("DAT-45", "WAGE_MONTH_UNCOVERED", 2, "refuse"),
    ],
    ("wages.v1", "catalogue"): [
        ("DAT-41", "DUPLICATE_FILE", 1, "refuse"),
        ("DAT-41", "ORPHAN_RECORD", 2, "refuse"),
        ("DAT-41", "DUPLICATE_SEQUENCE", 1, "refuse"),
        ("DAT-41", "RECORD_COUNT", 2, "refuse"),
        ("DAT-47", "WAGE_TOTAL", 2, "refuse"),
        ("DAT-43", "BASIC_NOT_POSITIVE", 2, "refuse"),
        ("DAT-43", "DEDUCTION_REASON", 2, "refuse"),
        ("DAT-42", "DUPLICATE_PERSON_FILE", 1, "refuse"),
        ("DAT-47", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
        ("DAT-46", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-45", "MISSING_RELEASE_WINDOW", 1, "refuse"),
        ("DAT-45", "WAGE_PERIOD_UNCOVERED", 1, "refuse"),
        ("DAT-45", "WAGE_MONTH_UNCOVERED", 2, "refuse"),
    ],
    ("wages.v1", "isic"): [
        ("DAT-41", "DUPLICATE_FILE", 1, "refuse"),
        ("DAT-41", "ORPHAN_RECORD", 2, "refuse"),
        ("DAT-41", "DUPLICATE_SEQUENCE", 1, "refuse"),
        ("DAT-41", "RECORD_COUNT", 2, "refuse"),
        ("DAT-47", "WAGE_TOTAL", 2, "refuse"),
        ("DAT-43", "BASIC_NOT_POSITIVE", 2, "refuse"),
        ("DAT-43", "DEDUCTION_REASON", 2, "refuse"),
        ("DAT-42", "DUPLICATE_PERSON_FILE", 1, "refuse"),
        ("DAT-47", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
        ("DAT-46", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-45", "MISSING_RELEASE_WINDOW", 1, "refuse"),
        ("DAT-45", "WAGE_PERIOD_UNCOVERED", 1, "refuse"),
        ("DAT-45", "WAGE_MONTH_UNCOVERED", 2, "refuse"),
    ],
    ("wages.v1", "legacy"): [
        ("DAT-41", "DUPLICATE_FILE", 1, "refuse"),
        ("DAT-41", "ORPHAN_RECORD", 2, "refuse"),
        ("DAT-41", "DUPLICATE_SEQUENCE", 1, "refuse"),
        ("DAT-41", "RECORD_COUNT", 2, "refuse"),
        ("DAT-47", "WAGE_TOTAL", 2, "refuse"),
        ("DAT-43", "BASIC_NOT_POSITIVE", 2, "refuse"),
        ("DAT-43", "DEDUCTION_REASON", 2, "refuse"),
        ("DAT-42", "DUPLICATE_PERSON_FILE", 1, "refuse"),
        ("DAT-47", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
        ("DAT-46", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-45", "MISSING_RELEASE_WINDOW", 1, "refuse"),
        ("DAT-45", "WAGE_PERIOD_UNCOVERED", 1, "refuse"),
        ("DAT-45", "WAGE_MONTH_UNCOVERED", 2, "refuse"),
    ],
    ("wages.v1", "mapping"): [
        ("DAT-41", "DUPLICATE_FILE", 1, "refuse"),
        ("DAT-41", "ORPHAN_RECORD", 2, "refuse"),
        ("DAT-41", "DUPLICATE_SEQUENCE", 1, "refuse"),
        ("DAT-41", "RECORD_COUNT", 2, "refuse"),
        ("DAT-47", "WAGE_TOTAL", 2, "refuse"),
        ("DAT-43", "BASIC_NOT_POSITIVE", 2, "refuse"),
        ("DAT-43", "DEDUCTION_REASON", 2, "refuse"),
        ("DAT-42", "DUPLICATE_PERSON_FILE", 1, "refuse"),
        ("DAT-47", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
        ("DAT-46", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        ("DAT-45", "MISSING_RELEASE_WINDOW", 1, "refuse"),
        ("DAT-45", "WAGE_PERIOD_UNCOVERED", 1, "refuse"),
        ("DAT-45", "WAGE_MONTH_UNCOVERED", 2, "refuse"),
    ],
}


@pytest.mark.parametrize("contract", CONTRACTS)
@pytest.mark.parametrize("variant", VARIANTS)
def test_standalone_rules_keep_the_written_down_entries(
    tmp_path: Path, contract: str, variant: str
) -> None:
    tally = Tally()
    _run_alone(contract, tally, tmp_path, variant)
    assert tally.entries() == [Entry(*row) for row in ALONE_EXPECTED[contract, variant]]


def test_grain_before_the_next_table_row_fault(tmp_path: Path) -> None:
    tables = {
        "legal_entity": [legal_entity(), legal_entity(), legal_entity(as_of_date="")],
        "establishment": [establishment(registered_cell="0")],
        "establishment_activity": [activity()],
    }
    bundle = write_bundle(tmp_path / "bundle", "business_register.v1", tables)
    main, centre = registers(tmp_path)
    result = feed.check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        catalogue(tmp_path),
        nationality_groups=GROUPS,
    )
    reasons = [entry.reason for entry in result.entries]
    assert [
        reason
        for reason in reasons
        if reason in {"NO_REFERENCE_PERIOD", "DUPLICATE_GRAIN", "OMISSION_AS_ZERO"}
    ] == ["NO_REFERENCE_PERIOD", "DUPLICATE_GRAIN", "OMISSION_AS_ZERO"]


def test_missing_register_between_row_faults(tmp_path: Path) -> None:
    tables = {
        "legal_entity": [legal_entity()],
        "establishment": [
            establishment(legal_entity_id="N/A"),
            establishment(registered_cell="0"),
        ],
        "establishment_activity": [activity()],
    }
    bundle = write_bundle(tmp_path / "bundle", "business_register.v1", tables)
    _, centre = registers(tmp_path)
    result = feed.check_feed(
        bundle,
        "business_register.v1",
        tmp_path / "missing",
        centre,
        catalogue(tmp_path),
        nationality_groups=GROUPS,
    )
    reasons = [entry.reason for entry in result.entries]
    assert [
        r
        for r in reasons
        if r in {"PLACEHOLDER", "MISSING_REGISTER_FILE", "OMISSION_AS_ZERO"}
    ] == ["PLACEHOLDER", "MISSING_REGISTER_FILE", "OMISSION_AS_ZERO"]


def test_missing_catalogue_between_row_faults() -> None:
    tally = Tally()
    check_residence(
        tally,
        (
            residence_row(residence_cell=""),
            residence_row(),
            residence_row(cell_status="unresolved"),
        ),
        None,
    )
    assert tally.entries() == [
        Entry("DAT-51", "RESOLVED_WITHOUT_CELL", 1, "refuse"),
        Entry("DAT-52", "DUPLICATE_PERSON_MONTH", 2, "refuse"),
        Entry("DAT-51", "MISSING_CELL_CATALOGUE", 1, "refuse"),
        Entry("DAT-53", "UNRESOLVED_PLACED", 1, "refuse"),
        Entry("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ]


def test_quarantine_uses_the_contract_ordinal_when_an_earlier_table_is_absent() -> None:
    tally = RecordingTally()
    tally.hit("DAT-08", "SCHEMA_REJECTED", "establishment", 0)
    feed._quarantine({"establishment": 1}, tally)
    assert tally.visits and tally.visits[-1][1] == CONTRACT_TABLES[
        "business_register.v1"
    ].index("establishment")


def test_standalone_mobility_keeps_extension_table_window_checks() -> None:
    tally = Tally()
    tables = {
        "extension": (
            {"observation_start": "2026-02-01", "observation_end": "2026-01-01"},
            {"observation_start": "2026-01-01", "observation_end": "2026-01-31"},
        )
    }
    actual: list[Entry] | str
    try:
        check_mobility(tally, tables, None, NationalityList(GROUPS))
        actual = tally.entries()
    except KeyError:
        actual = "metadata introduced a table-name refusal"
    assert actual == [
        Entry("DAT-05", "OBSERVATION_REVERSED", 1, "refuse"),
        Entry("DAT-05", "OBSERVATION_WINDOWS", 1, "refuse"),
    ]


GENDER_FAULTS = ("unknown_status", "undeclared", "wrong_code", "filled", "join")
GENDER_DECLARATION = GenderDeclaration(
    version="invented",
    period="2026",
    population="invented",
    null="",
    codes=("g1", "g2"),
    confirmed=True,
    weight_kind="whole",
    normalisation="count",
    columns=(),
    category_codes=(("a", "g1"), ("b", "g2")),
    occupations=(("1", "1"),),
    activities=(("A", "A"),),
)


def _gender_feed(
    root: Path, fault: str, monkeypatch: pytest.MonkeyPatch, *, compare: bool = True
) -> RecordingTally:
    """One feed with the faults of the sibling cases and one gender fault."""
    status = {"filled": "not_drawn", "join": "not_drawn"}.get(fault, "drawn")
    if fault == "unknown_status":
        status = "invented"
    declaration = GENDER_DECLARATION if fault == "wrong_code" else None
    rows = _tables("employment.v1", "mapping")["employment_spell"]
    for row in rows:
        row["gender"] = "" if fault == "join" else "invented_unknown"
    if fault == "join":
        monkeypatch.setitem(constants.GRAIN_KEYS, "employment_spell", ("gender",))
    monkeypatch.setitem(globals(), "_tables", lambda _c, _v: {"employment_spell": rows})
    plain = _dependencies
    monkeypatch.setitem(
        globals(),
        "_dependencies",
        lambda folder, variant: replace(
            plain(folder, variant),
            gender_status=status,
            gender_declaration=declaration,
        ),
    )
    placed = _run_feed(root, "employment.v1", "mapping", monkeypatch)
    if compare:
        main, centre = root / "main.csv", root / "centre.csv"
        whole = whole_check(
            root / "bundle",
            "employment.v1",
            main,
            centre,
            root / "cells.csv",
            _dependencies(root, "mapping"),
            GROUPS,
        )
        assert tuple(placed.entries()) == whole.entries
    return placed


@pytest.mark.parametrize("fault", GENDER_FAULTS)
def test_gender_refusals_have_places_and_keep_the_order_of_arrival(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    with monkeypatch.context() as patch:
        placed = _gender_feed(tmp_path, fault, patch)
    with monkeypatch.context() as patch:
        patch.setattr(Tally, "at", lambda self, step, table, part=0: None)
        arrival = _gender_feed(tmp_path, fault, patch, compare=False)
    said = [saying for saying in placed.sayings if saying[2] == "DAT-170"]
    assert said, "the case must reach a gender refusal"
    assert all(saying[0] is not None for saying in placed.sayings)
    steps = {constants.Step(saying[0][0]).name for saying in said if saying[0]}
    assert (
        steps
        == {
            "unknown_status": {"COVERAGE", "EMPLOYMENT_GENDER_STATUS"},
            "undeclared": {"COVERAGE", "EMPLOYMENT_GENDER_STATUS"},
            "wrong_code": {"COVERAGE", "EMPLOYMENT_GENDER_ROWS"},
            "filled": {"EMPLOYMENT_GENDER_ROWS"},
            "join": {"MANIFEST"},
        }[fault]
    )
    assert placed.quarantine == arrival.quarantine
    for seed in range(40):
        assert _replay(placed, seed) == placed.entries(), (fault, seed)
