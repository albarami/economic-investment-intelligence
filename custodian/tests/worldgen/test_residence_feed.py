"""The residence feed of the monthly homes through the unchanged feed check."""

from __future__ import annotations

import csv
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.work_place import work_place
from custodian.tests.worldgen.month_support import write_catalogue
from custodian.tests.worldgen.test_homes_months import (
    CELL_A,
    CELL_B,
    E1,
    E2,
    FAMILY,
    KEPT_ALL_STALE,
    LABOUR,
    RESOLVED,
    UNKNOWN,
    UNRESOLVED,
    code,
    crowd,
    expected_rows,
    hand,
    run,
    spell,
    walk_of,
)
from custodian.tests.worldgen.test_month_feed import period
from custodian.tests.worldgen.test_month_feed import rows as employment_rows
from custodian.tests.worldgen.test_month_feed import write as write_employment
from custodian.tests.worldgen.test_month_spells import GROUPS, SEED, rates, world
from feed_builders import change_marker
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance import constants as check_constants
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.spells import derive_spells
from eii_custodian.worldgen.residence import feed as feed_module
from eii_custodian.worldgen.residence import months as months_module
from eii_custodian.worldgen.residence.feed import (
    ResidenceFeedResult,
    write_residence_feed,
)
from eii_custodian.worldgen.residence.months import (
    DecemberHome,
    PreviousHome,
    movers,
)

HEADER = list(load_schema("residence.v1", "residence")["properties"])
MARKERS = CONTRACT_MARKERS["residence.v1"]
# By hand: the last day of each of the 24 months of the window.
MONTH_ENDS = (
    "2024-01-31",
    "2024-02-29",
    "2024-03-31",
    "2024-04-30",
    "2024-05-31",
    "2024-06-30",
    "2024-07-31",
    "2024-08-31",
    "2024-09-30",
    "2024-10-31",
    "2024-11-30",
    "2024-12-31",
    "2025-01-31",
    "2025-02-28",
    "2025-03-31",
    "2025-04-30",
    "2025-05-31",
    "2025-06-30",
    "2025-07-31",
    "2025-08-31",
    "2025-09-30",
    "2025-10-31",
    "2025-11-30",
    "2025-12-31",
)
AT_THRESHOLD = int(1 / check_constants.UNKNOWN_HOUSING_MAXIMUM)
QUALITY = {("DAT-54", "QUALITY_SHARE_MISMATCH")}
FILES = ["coverage.json", "feed_manifest.json", "residence.csv"]


def publish(
    root: Path, walk, homes, previous=(), share: str = "0"
) -> ResidenceFeedResult:
    root.mkdir(exist_ok=True)
    monthly = run(walk, homes, previous, share)
    catalogue = write_catalogue(root / "catalogue.csv")
    return write_residence_feed(
        monthly,
        catalogue,
        root / "homes-scratch",
        root / "homes",
        work_parent=work_place(root),
        seed=SEED,
    )


def file_rows(folder: Path) -> list[dict[str, str]]:
    with (folder / "residence.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def reasons(result: ResidenceFeedResult) -> set[tuple[str, str]]:
    return {(entry.rule_id, entry.reason) for entry in result.report.entries}


def stayers(size: int, unknown: int = 0, unresolved: int = 0):
    """Invented persons with one spell over the whole window."""
    ids = IdentifierSequence("SYN-stayers-seed", "P")
    people = [ids.next() for _ in range(size)]
    walk = walk_of(*(spell(person, E1, 1, None) for person in people))
    homes = [
        DecemberHome(
            person,
            None if size - index <= unresolved else CELL_A,
            UNRESOLVED if size - index <= unresolved else RESOLVED,
            UNKNOWN if index < unknown else FAMILY,
        )
        for index, person in enumerate(people)
    ]
    return walk, homes


def test_t1_rows_of_the_file_by_hand(tmp_path):
    walk, homes, previous = hand()
    result = publish(tmp_path, walk, homes, previous, share="1")
    with (tmp_path / "homes-scratch/residence.csv").open(newline="") as handle:
        header, *actual = (tuple(line) for line in csv.reader(handle))
    assert list(header) == HEADER
    expected = [
        (
            MONTH_ENDS[month - 1],
            row.person_id,
            "" if row.cell is None else str(row.cell),
            row.status,
            row.housing_class,
            "",
            MARKERS["origin"],
            MARKERS["generator_name"],
            MARKERS["generator_version"],
        )
        for month in range(1, 25)
        for row in expected_rows(month, KEPT_ALL_STALE)
    ]
    assert len(expected) == 143
    assert actual == expected
    assert len({(line[0], line[1]) for line in actual}) == len(actual)
    assert result.counts == {
        period(month): len(expected_rows(month, KEPT_ALL_STALE))
        for month in range(1, 25)
    }
    assert tuple(result.counts.values()) == result.homes.rows_by_month
    assert reasons(result) == QUALITY
    assert not (tmp_path / "homes").exists()


def test_t3_pass_publishes_the_checked_bundle(tmp_path):
    walk, homes = stayers(AT_THRESHOLD + 1, unknown=1)
    result = publish(tmp_path, walk, homes)
    assert result.report.verdict == "pass"
    assert reasons(result) == set()
    assert sorted(path.name for path in (tmp_path / "homes").iterdir()) == FILES
    published = file_rows(tmp_path / "homes")
    assert len(published) == (AT_THRESHOLD + 1) * 24
    assert sum(row["housing_class"] == UNKNOWN for row in published) == 24
    assert result.counts == {period(month): AT_THRESHOLD + 1 for month in range(1, 25)}
    assert result.homes.unknown_class == 1
    for name in FILES:
        assert (tmp_path / "homes" / name).read_bytes() == (
            tmp_path / "homes-scratch" / name
        ).read_bytes()
    manifest = json.loads((tmp_path / "homes/feed_manifest.json").read_text())
    assert manifest["contract"] == "residence.v1"
    assert manifest["reference_period"] == "2024-01/2025-12"
    assert manifest["adapter"] == "synthetic"
    assert manifest["seed"] == SEED
    assert [table["name"] for table in manifest["tables"]] == ["residence"]
    assert manifest["tables"][0]["row_count"] == len(published)
    assert {manifest[name] for name in MARKERS} == set(MARKERS.values())


@pytest.mark.parametrize("column", ("place_key", "gazetteer_key", "name", "lon", "lat"))
def test_generated_homes_refuse_each_place_column_with_a_valid_hash(tmp_path, column):
    walk, homes = stayers(AT_THRESHOLD + 1)
    assert publish(tmp_path, walk, homes).report.verdict == "pass"
    bundle = tmp_path / "homes"
    unread = tmp_path / "no-number-file"
    args = (
        bundle,
        "residence.v1",
        unread,
        unread,
        tmp_path / "catalogue.csv",
        FeedDependencies(),
        (),
    )
    assert check_feed(*args).verdict == "pass"
    change_marker(bundle, "record", column, "SYN-invented-place", table="residence")
    report = check_feed(*args)
    refused = {(entry.rule_id, entry.reason) for entry in report.entries}
    assert report.verdict == "refuse"
    assert ("DAT-08", "HEADER_MISSING") in refused
    assert ("DAT-09", "HASH_MISMATCH") not in refused


def test_t3_unknown_share_at_the_threshold_is_refused_and_nothing_is_published(
    tmp_path,
):
    assert Fraction(1, AT_THRESHOLD) == Fraction(
        check_constants.UNKNOWN_HOUSING_MAXIMUM
    )
    walk, homes = stayers(AT_THRESHOLD, unknown=1)
    result = publish(tmp_path, walk, homes)
    assert result.report.verdict == "refuse"
    assert reasons(result) == QUALITY
    assert not (tmp_path / "homes").exists()
    assert result.homes.unknown_class == 1
    written = file_rows(tmp_path / "homes-scratch")
    assert len(written) == AT_THRESHOLD * 24
    assert sum(row["housing_class"] == UNKNOWN for row in written) == 24


def test_t3_resolved_share_below_the_minimum_of_the_check_is_refused(tmp_path):
    minimum = Fraction(check_constants.RESIDENCE_RESOLVED_MINIMUM)
    size = minimum.denominator
    allowed = size - minimum.numerator
    assert 0 < allowed < size
    walk, homes = stayers(size, unresolved=allowed)
    at_minimum = publish(tmp_path / "at", walk, homes)
    assert at_minimum.report.verdict == "pass"
    assert at_minimum.homes.unresolved == allowed
    published = file_rows(tmp_path / "at/homes")
    assert sum(row["residence_cell"] == "" for row in published) == allowed * 24
    assert {row["cell_status"] for row in published if row["residence_cell"] == ""} == {
        UNRESOLVED
    }
    walk, homes = stayers(size, unresolved=allowed + 1)
    below = publish(tmp_path / "below", walk, homes)
    assert below.report.verdict == "refuse"
    assert reasons(below) == QUALITY
    assert not (tmp_path / "below/homes").exists()


def test_t3_thresholds_stand_only_in_the_check():
    words = [
        str(check_constants.UNKNOWN_HOUSING_MAXIMUM),
        str(check_constants.RESIDENCE_RESOLVED_MINIMUM),
        "UNKNOWN_HOUSING_MAXIMUM",
        "RESIDENCE_RESOLVED_MINIMUM",
        "share_reaches",
        "share_below",
        "Decimal",
    ]
    assert words[:2] == ["0.02", "0.97"]
    for module in (months_module, feed_module):
        assert module.__file__ is not None
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert [word for word in words if word in source] == []


def test_t3_two_spells_in_one_month_pass_the_check_with_one_row(tmp_path):
    walk, homes = stayers(AT_THRESHOLD + 1)
    person = homes[0].person_id
    twice = walk_of(
        *walk.spells[1:], spell(person, E1, 1, 12), spell(person, E2, 12, None)
    )
    result = publish(tmp_path, twice, homes)
    assert result.report.verdict == "pass"
    published = file_rows(tmp_path / "homes")
    assert len(published) == (AT_THRESHOLD + 1) * 24
    assert [
        row["as_of_date"] for row in published if row["person_id"] == person
    ] == list(MONTH_ENDS)


def test_t3_walk_without_a_person_is_refused_by_the_check(tmp_path):
    result = publish(tmp_path, walk_of(), [])
    assert result.report.verdict == "refuse"
    assert ("DAT-05", "PERIOD_MONTH_MISSING") in reasons(result)
    assert not (tmp_path / "homes").exists()
    assert file_rows(tmp_path / "homes-scratch") == []
    assert set(result.counts.values()) == {0}
    assert result.homes.rows_by_month == (0,) * 24


@settings(max_examples=5, deadline=None)
@given(
    size=st.integers(300, 600),
    flow_pair=st.sampled_from(
        [
            ("0.005", "0.005"),
            ("0.005", "0.015"),
            ("0.015", "0.015"),
            ("0.015", "0.030"),
            ("0.030", "0.005"),
            ("0.030", "0.015"),
        ]
    ),
    share=st.sampled_from(["0", "0.08", "0.5", "1"]),
)
def test_t4_persons_and_months_are_those_of_the_employment_feed(
    tmp_path_factory, size, flow_pair, share
):
    december, companies = world(size)
    walk = derive_spells(december, companies, rates(*flow_pair), GROUPS, seed=SEED)
    root = tmp_path_factory.mktemp("invented-homes")
    assert write_employment(walk, root).report.verdict == "pass"
    people = sorted({item.row["person_id"] for item in walk.spells})
    homes = [
        DecemberHome(person, CELL_A, RESOLVED, LABOUR if index % 2 else FAMILY)
        for index, person in enumerate(people)
    ]
    moved = movers(walk, homes)
    previous = [PreviousHome(person, CELL_B, RESOLVED) for person in moved]
    result = publish(root, walk, homes, previous, share=share)
    assert result.report.verdict == "pass"
    assert result.homes.movers == len(moved)
    assert result.homes.stale == round(Fraction(share) * len(moved))
    employment = Counter(
        (row["person_id"], row["reference_month"]) for row in employment_rows(root)
    )
    published = file_rows(root / "homes")
    residence = Counter((row["person_id"], row["as_of_date"][:7]) for row in published)
    assert set(residence) == set(employment)
    assert set(residence.values()) == {1}
    assert {row["as_of_date"] for row in published} == set(MONTH_ENDS)
    cells = Counter(
        (row["person_id"], row["residence_cell"], row["housing_class"])
        for row in published
    )
    assert len(cells) == len(people)
    assert sum(cell == str(CELL_B) for _person, cell, _class in cells) == (
        result.homes.stale
    )
    text = "".join(
        path.read_text(encoding="utf-8") for path in (root / "homes").iterdir()
    )
    carried = {
        item.row[key]
        for item in walk.spells
        for key in ("establishment_id", "registration_number", "nationality_group")
    }
    assert not any(value in text for value in carried if value)


@pytest.mark.parametrize("folder", ["homes-scratch", "homes"])
def test_t5_existing_folder_refuses_without_writing(tmp_path, folder):
    walk, homes = stayers(AT_THRESHOLD + 1)
    existing = tmp_path / folder
    existing.mkdir()
    (existing / "sentinel").write_text("SYN untouched")
    assert code(lambda: publish(tmp_path, walk, homes)) == "destination_exists"
    assert (existing / "sentinel").read_text() == "SYN untouched"
    assert list(existing.iterdir()) == [existing / "sentinel"]
    other = "homes" if folder == "homes-scratch" else "homes-scratch"
    assert not (tmp_path / other).exists()


def test_t5_result_and_report_print_nothing_of_the_feed(tmp_path):
    walk, homes, previous = crowd(AT_THRESHOLD + 1)
    result = publish(tmp_path, walk, homes, previous, share="0.5")
    assert result.report.verdict == "pass"
    assert repr(result) == str(result) == "ResidenceFeedResult()"
    assert repr(result.homes) == str(result.homes) == "HomesReport()"
    assert result.homes.movers == AT_THRESHOLD + 1
    names = sorted(path.name for path in tmp_path.rglob("*") if path.is_file())
    assert names == sorted([*FILES, *FILES, "catalogue.csv"])


def test_t6_header_of_the_file_is_the_header_of_the_contract(tmp_path):
    walk, homes, previous = crowd(AT_THRESHOLD + 1)
    result = publish(tmp_path, walk, homes, previous, share="0.5")
    with (tmp_path / "homes-scratch/residence.csv").open(newline="") as handle:
        header = next(csv.reader(handle))
    assert header == HEADER
    assert header == [
        "as_of_date",
        "person_id",
        "residence_cell",
        "cell_status",
        "housing_class",
        "address_updated_on",
        "origin",
        "generator_name",
        "generator_version",
    ]
    assert result.report.verdict == "pass"
    published = file_rows(tmp_path / "homes")
    assert {tuple(row) for row in published} == {tuple(HEADER)}
    assert {row["address_updated_on"] for row in published} == {""}
    assert {row["housing_class"] for row in published} == {LABOUR}
    assert {row["residence_cell"] for row in published} == {str(CELL_A), str(CELL_B)}
    text = "".join(
        path.read_text(encoding="utf-8") for path in (tmp_path / "homes").iterdir()
    )
    assert E1 not in text and E2 not in text and "SYN-hand-employer" not in text


def test_coverage_names_the_gaps_of_the_contract_and_no_count(tmp_path):
    walk, homes, previous = crowd(AT_THRESHOLD + 1)
    result = publish(tmp_path, walk, homes, previous, share="0.5")
    assert result.report.verdict == "pass"
    coverage = json.loads((tmp_path / "homes/coverage.json").read_text())
    assert coverage["contract"] == "residence.v1"
    assert coverage["reference_period"] == "2024-01/2025-12"
    assert coverage["in_scope"] == "Persons with a registered address."
    assert coverage["exclusions"] == []
    assert coverage["exclusions_none_reason"]
    gaps = coverage["known_gaps"]
    assert len(gaps) == 3
    assert "not updated after a move" in gaps[0] and "staleness" in gaps[0]
    assert "arranged by employers" in gaps[1] and "abour-accommodation" in gaps[1]
    assert "last update" in gaps[2]
    assert not any(character.isdigit() for gap in gaps for character in gap)
    assert coverage["months"] == [
        {"month": period(month), "status": "complete"} for month in range(1, 25)
    ]
    assert {coverage[name] for name in MARKERS} == set(MARKERS.values())
