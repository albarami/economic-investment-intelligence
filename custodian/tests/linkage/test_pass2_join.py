"""Month, wage and deduplication plants for the second pass."""

import csv
from pathlib import Path

import pytest
from linkage_fixtures import (
    CELL_A,
    E_A,
    INVENTED_LINK_KEY,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    residence,
    salary_file,
    salary_record,
    spell,
)

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage import LinkageRefusal, link
from eii_custodian.linkage.tokens import keyed_token

OUTPUT_NAMES = (
    "linked_job_month.csv",
    "linked_resident_month.csv",
    "linkage_report.json",
)


def _reason(
    tmp_path: Path, bundles: dict[str, Path], structure: tuple[RegisterMonth, ...]
) -> str:
    output = tmp_path / "out"
    output.mkdir()
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert str(caught.value) == caught.value.reason
    assert {path.name for path in output.iterdir()}.isdisjoint(OUTPUT_NAMES)
    return caught.value.reason


def _run(
    tmp_path: Path,
    bundles: dict[str, Path],
    structure: tuple[RegisterMonth, ...],
) -> tuple[object, list[dict[str, str]], list[dict[str, str]]]:
    output = tmp_path / "out"
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    with (output / "linked_job_month.csv").open(encoding="utf-8", newline="") as handle:
        jobs = list(csv.DictReader(handle))
    with (output / "linked_resident_month.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        homes = list(csv.DictReader(handle))
    return report, jobs, homes


def test_merged_month_takes_the_latest_spell_start(tmp_path: Path) -> None:
    """Two overlapping rows in one month keep the later spell's attributes."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        spells=[
            spell(
                "2026-01",
                P_STAYER,
                E_A,
                start="2026-01-01",
                end="2026-01-20",
                occupation="1111",
                nationality="invented_group_alpha",
            ),
            spell(
                "2026-01",
                P_STAYER,
                E_A,
                start="2026-01-15",
                end="2026-01-31",
                occupation="2222",
                nationality="invented_group_beta",
            ),
        ],
    )
    report, jobs, _homes = _run(tmp_path, bundles, structure)
    assert report.merged_spells == 1
    assert len(jobs) == 1
    assert jobs[0]["occupation_code"] == "2222"
    assert jobs[0]["nationality_group"] == "invented_group_beta"


def test_merged_month_tie_keeps_the_lowest_occupation_code(tmp_path: Path) -> None:
    """A tie of spell starts keeps the lowest occupation code and that row's nationality."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        spells=[
            spell(
                "2026-01",
                P_STAYER,
                E_A,
                start="2026-01-01",
                end="2026-01-10",
                occupation="3333",
                nationality="invented_group_beta",
            ),
            spell(
                "2026-01",
                P_STAYER,
                E_A,
                start="2026-01-01",
                end="2026-01-31",
                occupation="1111",
                nationality="invented_group_alpha",
            ),
        ],
    )
    report, jobs, _homes = _run(tmp_path, bundles, structure)
    assert report.merged_spells == 1
    assert jobs[0]["occupation_code"] == "1111"
    assert jobs[0]["nationality_group"] == "invented_group_alpha"


def test_two_monthly_records_are_not_summed(tmp_path: Path) -> None:
    """Two records of a frequency other than B are counted and none is attached."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        files=[salary_file(1, E_A, "2026-01", "3000.00", "2")],
        records=[
            salary_record(
                1, "1", P_STAYER, frequency="M", net="1000.00", basic="1000.00"
            ),
            salary_record(
                1, "2", P_STAYER, frequency="M", net="2000.00", basic="2000.00"
            ),
        ],
    )
    report, jobs, _homes = _run(tmp_path, bundles, structure)
    assert dict(report.unlinked).get("DUPLICATE_MONTH_WAGE", 0) == 2
    assert jobs[0]["wage_status"] == "no_wage"
    assert jobs[0]["net_salary"] == ""
    assert jobs[0]["working_days"] == ""


def test_one_monthly_record_beside_biweekly_is_counted_not_summed(
    tmp_path: Path,
) -> None:
    """Only frequency B is summed. A leftover monthly record is counted, not added."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        files=[salary_file(1, E_A, "2026-01", "2600.00", "2")],
        records=[
            salary_record(
                1,
                "1",
                P_STAYER,
                frequency="B",
                net="1000.00",
                basic="1000.00",
                days="8",
            ),
            salary_record(
                1,
                "2",
                P_STAYER,
                frequency="M",
                net="5000.00",
                basic="5000.00",
                days="20",
            ),
        ],
    )
    report, jobs, _homes = _run(tmp_path, bundles, structure)
    assert dict(report.unlinked).get("DUPLICATE_MONTH_WAGE", 0) == 1
    assert jobs[0]["wage_status"] == "linked"
    assert jobs[0]["net_salary"] == "1000.00"
    assert jobs[0]["working_days"] == "8"


def test_open_spell_without_a_wage_is_kept(tmp_path: Path) -> None:
    """A job-month with no wage is written, and the resident row carries an empty net."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        files=[],
        records=[],
    )
    report, jobs, homes = _run(tmp_path, bundles, structure)
    assert len(jobs) == 1
    assert jobs[0]["wage_status"] == "no_wage"
    assert jobs[0]["net_salary"] == ""
    assert jobs[0]["basic_salary"] == ""
    assert jobs[0]["extra_income"] == ""
    assert jobs[0]["deductions"] == ""
    assert jobs[0]["working_days"] == ""
    assert dict(report.unlinked)["SPELL_WITHOUT_WAGE"] == 1
    assert len(homes) == 1
    assert homes[0]["net_salary"] == ""
    assert homes[0]["establishment_token"] == keyed_token(
        INVENTED_LINK_KEY, "establishment", E_A
    )


def test_two_residence_rows_of_one_person_in_a_month_stop_the_run(
    tmp_path: Path,
) -> None:
    """Two residence rows of one person in one month stop the run."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        homes=[
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-01", P_STAYER, "43"),
        ],
    )
    assert _reason(tmp_path, bundles, structure) == "DUPLICATE_RESIDENT_MONTH"


def test_select_month_matches_hand_worked_frequencies() -> None:
    """Frequency B is summed. Two records of another frequency are a duplicate count."""
    from eii_custodian.linkage.wages import select_month

    both = select_month(("B", "B"))
    assert both.indexes == (0, 1)
    assert both.combined == 2
    assert both.duplicates == 0
    monthly = select_month(("M", "M"))
    assert monthly.indexes == ()
    assert monthly.duplicates == 2
    single = select_month(("M",))
    assert single.indexes == (0,)
    assert single.duplicates == 0
    mixed = select_month(("B", "M"))
    assert mixed.indexes == (0,)
    assert mixed.combined == 0
    assert mixed.duplicates == 1
