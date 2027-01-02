"""The register of companies for each month of the window, on invented companies."""

from __future__ import annotations

import calendar
import csv
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.worldgen.invented_register import FRAME_CELLS
from custodian.tests.worldgen.month_support import (
    ACTIVITY,
    GROUPS,
    PUBLIC,
    REVIEWED,
    SEED,
    default_word_rows,
    month_args,
    month_rows,
    write_words,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.months import write_register_window
from eii_custodian.worldgen.register.snapshot import TABLES, write_december_month
from eii_custodian.worldgen.register.words import read_register_words

MONTHS = [f"{year}-{month:02d}" for year in (2024, 2025) for month in range(1, 13)]
DAYS = [
    f"{month}-{calendar.monthrange(int(month[:4]), int(month[5:]))[1]}"
    for month in MONTHS
]
# Company number to the day of its registration; every other one has no date.
ISSUED = {
    3: "2019-05-04",
    4: "2024-01-31",
    5: "2024-02-01",
    6: "2025-07-15",
    7: "2025-12-31",
}
FIRST = {3: 0, 4: 0, 5: 1, 6: 18, 7: 23}


def companies(folder: Path, **changes: object):
    if "cell" in changes:
        changes["cell_gap"] = "no_point" if changes["cell"] is None else None
    return tuple(
        replace(row, registration_issue_date=ISSUED.get(int(row.key[-2:])), **changes)
        if row.source == "biz_register" and row.eligible
        else row
        for row in month_rows(folder)
    )


def read(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def written(folder: Path, **changes: object):
    args = month_args(folder, companies(folder, **changes))
    result = write_register_window(*args, seed=SEED, interim=True)
    return args, result


def test_a_company_stands_from_the_month_of_its_registration(tmp_path: Path) -> None:
    args, result = written(tmp_path)
    assert result.report.verdict == "pass", result.report.text()
    seen: dict[str, list[str]] = {}
    for row in read(args[5], "establishment"):
        seen.setdefault(row["registration_number"], []).append(row["as_of_date"])
    dated = {f"SYN-C{number:02d}": DAYS[first:] for number, first in FIRST.items()}
    standing = {row.key for row in args[0].rows if row.eligible}
    assert seen == {key: dated.get(key, DAYS) for key in standing}
    assert "SYN Month Later Issue" not in {
        row["trade_name"] for row in read(args[5], "establishment")
    }


def test_each_month_holds_its_three_tables_for_the_same_companies(
    tmp_path: Path,
) -> None:
    args, _result = written(tmp_path)
    keys = args[1]
    site = {keys[row.source + ":" + row.key][0]: row for row in args[0].rows}
    rows = {name: read(args[5], name) for name in TABLES}
    assert Counter(row["as_of_date"] for row in rows["establishment"]) == Counter(
        row["as_of_date"] for row in rows["legal_entity"]
    )
    assert {
        (row["as_of_date"], row["establishment_id"])
        for row in rows["establishment_activity"]
    } == {(row["as_of_date"], row["establishment_id"]) for row in rows["establishment"]}
    for row in rows["establishment"]:
        company = site[row["establishment_id"]]
        assert row["registration_number"] == company.key
        assert row["legal_entity_id"] == keys[company.source + ":" + company.key][1]
        assert row["licence_valid_from"] == (company.licence_issue_date or "")


def test_what_the_one_file_shows_stands_in_every_month_and_the_coverage_says_so(
    tmp_path: Path,
) -> None:
    """Document 05 section 7.1: nothing but its own dates changes a company."""
    rows = list(companies(tmp_path))
    first, second = sorted(FRAME_CELLS)[:2]
    odd = {
        3: dict(cell=first),
        4: dict(cell=second),
        6: dict(establishment_nationality=None),
    }
    for place, row in enumerate(rows):
        number = int(row.key[-2:])
        if row.source == "biz_register" and number in odd:
            rows[place] = replace(row, **odd[number])
    args = month_args(tmp_path, tuple(rows))
    result = write_register_window(*args, seed=SEED, interim=True)
    assert result.report.verdict == "pass", result.report.text()
    keys = args[1]
    company = {keys[row.source + ":" + row.key][0]: row for row in rows}
    shops = read(args[5], "establishment")
    assert len({row["as_of_date"] for row in shops}) == len(MONTHS)
    for row in shops:
        source = company[row["establishment_id"]]
        placed = source.cell is not None
        nation = source.establishment_nationality is not None
        assert {
            "name": row["trade_name"],
            "cell": row["registered_cell"],
            "address": row["address_status"],
            "nationality": row["establishment_nationality"],
        } == {
            "name": source.name,
            "cell": str(source.cell) if placed else "",
            "address": "resolved" if placed else "unresolved",
            "nationality": GROUPS[0] if nation else "",
        }
    assert {
        row["activity_text"] for row in read(args[5], "establishment_activity")
    } == {ACTIVITY}
    assert {row["registered_cell"] for row in shops} >= {"", str(first), str(second)}
    gaps = json.loads((args[5] / "coverage.json").read_text("utf-8"))["known_gaps"]
    assert [
        gap
        for gap in gaps
        if "does not show whether they were the same in an earlier month" in gap
        and gap.startswith(
            "The name, the place, the activity and the nationality of a company"
        )
    ]


def test_december_is_the_month_of_the_december_writer(tmp_path: Path) -> None:
    args, _result = written(tmp_path)
    alone = tmp_path / "alone"
    december = write_december_month(
        *args[:4],
        tmp_path / "december-scratch",
        alone,
        *args[6:],
        seed=SEED,
        interim=True,
    )
    assert december.report.verdict == "pass"
    for name in TABLES:
        last = [row for row in read(args[5], name) if row["as_of_date"] == DAYS[-1]]
        assert last == read(alone, name)
        assert last


def test_a_state_stands_in_the_last_month_alone(tmp_path: Path) -> None:
    args, _result = written(tmp_path)
    for name, field in (
        ("legal_entity", "registration_status"),
        ("establishment", "licence_status"),
    ):
        assert {row["as_of_date"] for row in read(args[5], name) if row[field]} == {
            DAYS[-1]
        }
    gaps = json.loads((args[5] / "coverage.json").read_text("utf-8"))["known_gaps"]
    assert any("both are empty in every month before" in gap for gap in gaps)


def test_the_coverage_names_all_months_and_the_companies_without_a_date(
    tmp_path: Path,
) -> None:
    args, result = written(tmp_path)
    coverage = json.loads((args[5] / "coverage.json").read_text("utf-8"))
    manifest = json.loads((args[5] / "feed_manifest.json").read_text("utf-8"))
    assert result.finished
    assert coverage["months"] == [
        {"month": month, "status": "complete"} for month in MONTHS
    ]
    period = "2024-01/2025-12"
    assert coverage["reference_period"] == manifest["reference_period"] == period
    standing = [row for row in args[0].rows if row.eligible]
    without = len(standing) - len(ISSUED)
    assert result.counts["no_date"] == without
    assert f"{without} companies without a registration date." in coverage["known_gaps"]
    assert {table["name"]: table["row_count"] for table in manifest["tables"]} == {
        name: len(read(args[5], name)) for name in TABLES
    }
    assert str(without) not in str(result)


@pytest.mark.parametrize("interim", [False, True])
def test_a_company_without_an_activity_stays_in_every_finished_month(
    tmp_path: Path,
    interim: bool,
) -> None:
    rows = list(companies(tmp_path))
    rows[9] = replace(rows[9], activity_text=None, section=None)
    args = month_args(tmp_path, tuple(rows))
    result = write_register_window(*args, seed=SEED, interim=interim)
    assert result.finished and result.report.verdict == "pass"
    months = json.loads((args[5] / "coverage.json").read_text("utf-8"))["months"]
    assert {month["status"] for month in months} == {"complete"}
    kept = [
        row
        for row in read(args[5], "establishment")
        if row["registration_number"] == rows[9].key
    ]
    assert {row["as_of_date"] for row in kept} == set(DAYS)
    eid = args[1][rows[9].source + ":" + rows[9].key][0]
    marked = [
        row
        for row in read(args[5], "establishment_activity")
        if row["establishment_id"] == eid
    ]
    assert len(marked) == len(kept)
    assert all(
        row["activity_basis"] == "not_published"
        and row["activity_text"] == row["activity_code"] == ""
        and row["is_primary"] == "true"
        for row in marked
    )


def test_a_refused_window_is_not_published(tmp_path: Path) -> None:
    args, result = written(tmp_path, cell=1)
    assert result.report.verdict == "refuse"
    assert "CELL_NOT_IN_CATALOGUE" in result.report.text()
    assert not args[5].exists()


@pytest.mark.parametrize("standing", [4, 5], ids=["scratch", "destination"])
def test_either_folder_alone_stops_the_writer(tmp_path: Path, standing: int) -> None:
    args = month_args(tmp_path, companies(tmp_path))
    args[standing].mkdir()
    (args[standing] / "kept.txt").write_text("SYN kept", encoding="utf-8")
    with pytest.raises(WorldRefusal, match="destination_exists"):
        write_register_window(*args, seed=SEED, interim=True)
    assert [path.name for path in args[standing].iterdir()] == ["kept.txt"]
    assert not args[9 - standing].exists()


def test_a_word_without_a_reviewed_row_stops_the_window(tmp_path: Path) -> None:
    rows = list(companies(tmp_path))
    rows[9] = replace(rows[9], licence_status="SYN Month Word Nobody Read")
    args = month_args(tmp_path, tuple(rows))
    with pytest.raises(WorldRefusal, match=r"^unknown_register_word:licence_status$"):
        write_register_window(*args, seed=SEED, interim=True)
    assert not args[4].exists() and not args[5].exists()


@pytest.mark.parametrize("interim", [False, True])
def test_a_centre_company_without_an_activity_is_counted_as_its_own(
    tmp_path: Path,
    interim: bool,
) -> None:
    rows = tuple(
        replace(row, activity_text=None, section=None)
        if row.source == "fc_register"
        else row
        for row in companies(tmp_path)
    )
    args = month_args(tmp_path, rows)
    result = write_register_window(*args, seed=SEED, interim=interim)
    assert result.finished and result.report.verdict == "pass"
    marked = (
        result.counts["not_published_biz_register"],
        result.counts["not_published_fc_register"],
    )
    assert marked == (0, 2)
    centre = [
        row
        for row in read(args[5], "establishment")
        if row["registration_number"].startswith("SYN-F")
    ]
    assert len(centre) == 2 * len(MONTHS)
    ids = {row["establishment_id"] for row in centre}
    activities = [
        row
        for row in read(args[5], "establishment_activity")
        if row["establishment_id"] in ids
    ]
    assert len(activities) == len(centre)
    assert all(
        row["activity_basis"] == "not_published"
        and row["activity_text"] == row["activity_code"] == ""
        and row["is_primary"] == "true"
        for row in activities
    )


def test_an_unsettled_nationality_leaves_every_month_unfinished(tmp_path: Path) -> None:
    word = "SYN Month Nation Unsettled"
    rows = list(companies(tmp_path))
    rows[9] = replace(rows[9], establishment_nationality=word)
    args = list(month_args(tmp_path, tuple(rows)))
    unsettled = ("establishment_nationality", "biz_register", word, PUBLIC, "")
    table = [*default_word_rows(), (*unsettled, "unsettled", REVIEWED)]
    args[2] = read_register_words(write_words(tmp_path / "more_words.csv", table))
    with pytest.raises(WorldRefusal, match="register_month_unfinished"):
        write_register_window(*args, seed=SEED, interim=False)
    result = write_register_window(*args, seed=SEED, interim=True)
    assert not result.finished
    assert result.counts["nationality_unsettled"] == 1
    empty = [
        row["as_of_date"]
        for row in read(args[5], "establishment")
        if row["registration_number"] == rows[9].key
        and not row["establishment_nationality"]
    ]
    assert empty == DAYS


def test_a_standing_folder_is_never_written_over(tmp_path: Path) -> None:
    args, _result = written(tmp_path)
    before = {path.name: path.read_bytes() for path in args[5].iterdir()}
    with pytest.raises(WorldRefusal, match="destination_exists"):
        write_register_window(*args, seed=SEED, interim=True)
    assert before == {path.name: path.read_bytes() for path in args[5].iterdir()}


def test_two_runs_write_the_same_bytes(tmp_path: Path) -> None:
    made = []
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        args, _result = written(tmp_path / name)
        made.append({path.name: path.read_bytes() for path in args[5].iterdir()})
    assert made[0] == made[1]
    assert len(made[0]) == len(TABLES) + 2
