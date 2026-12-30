"""The generated movement feed holds no trip purpose, no person and no path."""

import csv
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import GROUPS, metadata, one_zone_request
from custodian.tests.test_mobility_feeds import _copy_bundle, _rewrite, _support

from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.feed import count_feed_defects, write_feed

TABLES = ("presence_hourly", "od_hourly", "presence_split_hourly", "od_split_hourly")
# Document 03, DAT-61: what would name a person, tie trips together or say why.
NAMED = ("device_id", "person_id", "trip_id", "sequence", "purpose", "trip_purpose")
# No list names these; the closed header of each table refuses them.
UNLISTED = ("trajectory", "track", "path", "previous_cell")


@pytest.fixture(scope="module")
def feed(tmp_path_factory: pytest.TempPathFactory):
    root = tmp_path_factory.mktemp("movement")
    support = _support(root)
    report = write_feed(
        build_presence(one_zone_request(root / "events")),
        root / "bundle",
        metadata(),
        *support,
        GROUPS,
    )
    assert report.verdict == "pass"
    return root / "bundle", support


def header(bundle: Path, table: str) -> list[str]:
    with (bundle / f"{table}.csv").open(encoding="utf-8", newline="") as handle:
        return next(csv.reader(handle))


def reasons_with(feed, folder: Path, table: str, column: str) -> tuple[str, ...]:
    """The refusals of the generated feed after COLUMN is added to TABLE."""
    bundle, support = feed
    _copy_bundle(bundle, folder)
    lines = (folder / f"{table}.csv").read_text(encoding="utf-8").splitlines()
    planted = [f"{lines[0]},{column}", *(f"{line},1" for line in lines[1:])]
    _rewrite(folder, f"{table}.csv", "\n".join(planted) + "\n")
    return count_feed_defects(folder, *support, GROUPS)[1]


def test_the_generated_tables_hold_the_contract_fields_alone(feed) -> None:
    bundle, support = feed
    assert {path.stem for path in bundle.glob("*.csv")} == set(TABLES)
    for table in TABLES:
        fields = header(bundle, table)
        assert fields == list(load_schema("mobility.v1", table)["properties"])
        assert not {*NAMED, *UNLISTED} & set(fields)
    assert count_feed_defects(bundle, *support, GROUPS) == (0, ())


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("column", NAMED)
def test_a_planted_purpose_person_or_trip_field_is_refused(
    feed, tmp_path: Path, table: str, column: str
) -> None:
    """TST-245 and DAT-61: refused by name, in each table of the feed."""
    assert "MOVEMENT_IDENTIFIER" in reasons_with(feed, tmp_path / "b", table, column)


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("column", UNLISTED)
def test_a_planted_path_field_that_no_list_names_is_refused(
    feed, tmp_path: Path, table: str, column: str
) -> None:
    assert "HEADER_MISSING" in reasons_with(feed, tmp_path / "b", table, column)
