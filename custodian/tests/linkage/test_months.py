"""Spell merging, bi-weekly sums, deduplication and unlinked rows."""

import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from builders import ident, person
from linkage_fixtures import (
    E_A,
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    L_TWO,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    register_rows,
    residence,
    salary_file,
    salary_record,
    shown_months,
    spell,
    write_feeds,
)

from eii_custodian.linkage import link
from eii_custodian.linkage.counts import (
    count_combined_biweekly,
    count_deduplicated,
    count_merged,
    count_rejected,
    count_unlinked,
)
from eii_custodian.linkage.dedup import prefer_row
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.spells import TaggedSpell, month_spells
from eii_custodian.linkage.tokens import keyed_token
from eii_custodian.linkage.wages import Money, sum_month

PLACEHOLDERS = (
    "",
    "0",
    "-",
    "\u2014",
    "N/A",
    "NA",
    "NULL",
    "NONE",
    "UNKNOWN",
    "TBD",
    ident("P", "AAAAAAAA"),
    "SYN-P-SHORT",
)


def _jobs(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _spell(start: str, end: str) -> TaggedSpell:
    """One invented spell in the month between the two DAT-32 pairs."""
    return TaggedSpell(start, end, "2026-02", "", "")


def test_dat32_overlapping_spells_merge_and_a_gap_stays_two(tmp_path: Path) -> None:
    """DAT-32: overlapping spells become one; a gap stays two."""
    opened, absorbed, outside = month_spells(
        (
            _spell("2026-01-01", "2026-03-31"),
            _spell("2026-02-01", "2026-04-30"),
        )
    )
    assert outside == 0
    merged = opened["2026-02"]
    assert (merged.start, merged.end) == ("2026-01-01", "2026-04-30")
    assert absorbed == count_merged(2, 1) == 1
    _gapped, gap_count, gap_outside = month_spells(
        (
            _spell("2026-01-01", "2026-01-31"),
            _spell("2026-03-01", "2026-03-31"),
        )
    )
    assert gap_outside == 2
    assert gap_count == 0
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        spells=[
            spell("2026-01", P_STAYER, E_A, start="2026-01-01", end="2026-01-20"),
            spell("2026-01", P_STAYER, E_A, start="2026-01-10", end="2026-01-31"),
        ],
    )
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    assert report.merged_spells == 1
    assert report.linked_job_months == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_dat44_two_biweekly_records_sum_to_one_job_month(
    tmp_path: Path, reverse: bool
) -> None:
    """DAT-44: two bi-weekly records of one month become one summed job-month."""
    first = Money(
        Decimal("2600.00"), Decimal("2000.00"), Decimal("100.00"), Decimal("50.00"), 10
    )
    second = Money(
        Decimal("1500.50"), Decimal("1500.50"), Decimal("0.00"), Decimal("0.00"), 8
    )
    records = [("B", first), ("B", second)]
    times = [
        datetime.fromisoformat("2026-01-15T00:00:00Z"),
        datetime.fromisoformat("2026-01-31T00:00:00Z"),
    ]
    if reverse:
        records.reverse()
        times.reverse()
    total, combined = sum_month(records, times)
    assert total.net_salary == Decimal("4100.50")
    assert total.basic_salary == Decimal("1500.50")
    assert total.extra_income == Decimal("100.00")
    assert total.deductions == Decimal("50.00")
    assert total.working_days == 18
    assert combined == count_combined_biweekly(("B", "B")) == 2
    source_records = [
        salary_record(
            1,
            "1",
            P_STAYER,
            frequency="B",
            days="10",
            net="2600.00",
            basic="2000.00",
            extra="100.00",
            deductions="50.00",
        ),
        salary_record(
            2,
            "1",
            P_STAYER,
            frequency="B",
            days="8",
            net="1500.50",
            basic="1500.50",
            extra="0.00",
            deductions="0.00",
        ),
    ]
    if reverse:
        source_records.reverse()
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        files=[
            dict(
                salary_file(1, E_A, "2026-01", "2600.00", "1"),
                file_created_at="2026-01-15T00:00:00Z",
            ),
            dict(
                salary_file(2, E_A, "2026-01", "1500.50", "1"),
                file_created_at="2026-01-31T00:00:00Z",
            ),
        ],
        records=source_records,
    )
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    rows = _jobs(tmp_path / "out" / "linked_job_month.csv")
    assert len(rows) == 1
    assert rows[0]["net_salary"] == "4100.50"
    assert rows[0]["basic_salary"] == "1500.50"
    assert rows[0]["extra_income"] == "100.00"
    assert rows[0]["deductions"] == "50.00"
    assert rows[0]["working_days"] == "18"
    assert report.combined_biweekly == 2


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("tie", ["distinct", "agree", "conflict"])
def test_dat04_two_groups_give_two_jobs_and_one_resident(
    tmp_path: Path, reverse: bool, tie: str
) -> None:
    """DAT-04: group amounts sum, basic follows chronology, and ties are checked."""
    legal, sites, activities = register_rows(("2026-01",))

    def run() -> object:
        return link(
            bundles,
            shown_months(("2026-01",)),
            INVENTED_LINK_KEY,
            tmp_path / "out",
            WORKER_NATIONALITIES,
            work_parent=link_work(tmp_path / "out"),
        )

    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[
            spell("2026-01", P_STAYER, E_B, occupation="2222"),
            spell("2026-01", P_STAYER, E_C, occupation="3333"),
            spell("2026-01", P_STAYER, E_A, occupation="1111"),
        ][:: -1 if reverse else 1],
        files=[
            dict(
                salary_file(1, E_B, "2026-01", "400.00", "1"),
                file_created_at="2026-01-31T00:00:00Z",
            ),
            dict(
                salary_file(2, E_C, "2026-01", "3000.00", "1"),
                file_created_at=(
                    "2026-01-15T00:00:00Z"
                    if tie == "distinct"
                    else "2026-01-31T00:00:00Z"
                ),
            ),
            salary_file(3, E_A, "2026-01", "2000.00", "1"),
            dict(
                salary_file(4, E_B, "2026-01", "600.00", "1"),
                file_created_at="2026-01-05T00:00:00Z",
            ),
        ][:: -1 if reverse else 1],
        records=[
            salary_record(
                1,
                "1",
                P_STAYER,
                frequency="B",
                days="4",
                net="400.00",
                basic="800.00",
                extra="4.00",
                deductions="2.00",
            ),
            salary_record(
                2,
                "1",
                P_STAYER,
                days="20",
                net="3000.00",
                basic="800.00" if tie == "agree" else "2500.00",
                extra="20.00",
                deductions="15.00",
            ),
            salary_record(
                3,
                "1",
                P_STAYER,
                days="20",
                net="2000.00",
                basic="1800.00",
            ),
            salary_record(
                4,
                "1",
                P_STAYER,
                frequency="B",
                days="6",
                net="600.00",
                basic="900.00",
                extra="6.00",
                deductions="3.00",
            ),
        ][:: -1 if reverse else 1],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    if tie == "conflict":
        with pytest.raises(LinkageRefusal, match=r"^AMBIGUOUS_BASIC_RATE$"):
            run()
        return
    report = link(
        bundles,
        shown_months(("2026-01",)),
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    jobs = _jobs(tmp_path / "out" / "linked_job_month.csv")
    with (tmp_path / "out" / "linked_resident_month.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        homes = list(csv.DictReader(handle))
    assert len(jobs) == 2
    assert len(homes) == 1
    grouped = keyed_token(INVENTED_LINK_KEY, "group", L_TWO)
    winner = keyed_token(INVENTED_LINK_KEY, "establishment", E_C)
    summed = next(row for row in jobs if row["group_token"] == grouped)
    assert summed["establishment_token"] == winner
    assert summed["net_salary"] == "4000.00"
    assert summed["basic_salary"] == "800.00"
    assert summed["extra_income"] == "30.00"
    assert summed["deductions"] == "20.00"
    # Working days are the winning establishment's, not a sum across the group.
    assert summed["working_days"] == "20"
    assert summed["occupation_code"] == "3333"
    assert homes[0]["group_token"] == grouped
    assert homes[0]["establishment_token"] == winner
    assert homes[0]["net_salary"] == "4000.00"
    assert report.deduplicated_rows == count_deduplicated(3, 2) == 1
    assert report.linked_resident_months == 1


def test_dat04_tie_keeps_the_lowest_normalised_establishment(tmp_path: Path) -> None:
    """A1-6: an equal month net keeps the lowest establishment, before the key."""
    assert prefer_row(((Decimal("3000.00"), E_C), (Decimal("3000.00"), E_B))) == 1
    assert prefer_row(((Decimal("3000.00"), E_B), (Decimal("3000.00"), E_C))) == 0
    assert prefer_row(((Decimal("1000.00"), E_B), (Decimal("3000.00"), E_C))) == 1
    assert E_B < E_C
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[
            spell("2026-01", P_STAYER, E_B, occupation="2222"),
            spell("2026-01", P_STAYER, E_C, occupation="3333"),
        ],
        files=[
            salary_file(1, E_B, "2026-01", "3000.00", "1"),
            salary_file(2, E_C, "2026-01", "3000.00", "1"),
        ],
        records=[
            salary_record(1, "1", P_STAYER, net="3000.00", basic="3000.00"),
            salary_record(2, "1", P_STAYER, net="3000.00", basic="3000.00"),
        ],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    link(
        bundles,
        shown_months(("2026-01",)),
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    jobs = _jobs(tmp_path / "out" / "linked_job_month.csv")
    assert len(jobs) == 1
    assert jobs[0]["establishment_token"] == keyed_token(
        INVENTED_LINK_KEY, "establishment", E_B
    )
    assert jobs[0]["occupation_code"] == "2222"


def test_prv98_unlinked_partners_are_counted_and_an_unpaid_spell_is_kept(
    tmp_path: Path,
) -> None:
    """PRV-98: a wage and a residence with no partner are counted and left out.

    An open spell with no wage is kept, with empty pay fields.
    """
    wage_only = person(11)
    spell_only = person(12)
    home_only = person(13)
    absent_person = person(14)
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        spells=[
            spell("2026-01", P_STAYER, E_A),
            spell("2026-01", spell_only, E_A),
        ],
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "2"),
            salary_file(2, ident("E", "ZZ9K2Q"), "2026-01", "1000.00", "1"),
        ],
        records=[
            salary_record(1, "1", P_STAYER),
            salary_record(1, "2", wage_only),
            salary_record(2, "1", absent_person, net="1000.00"),
        ],
        homes=[
            residence("2026-01", P_STAYER, "42"),
            residence("2026-01", home_only, "43"),
        ],
    )
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    jobs = _jobs(tmp_path / "out" / "linked_job_month.csv")
    with (tmp_path / "out" / "linked_resident_month.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        homes = list(csv.DictReader(handle))
    kept = keyed_token(INVENTED_LINK_KEY, "person", P_STAYER)
    unpaid = keyed_token(INVENTED_LINK_KEY, "person", spell_only)
    by_person = {row["person_token"]: row for row in jobs}
    assert set(by_person) == {kept, unpaid}
    assert by_person[kept]["wage_status"] == "linked"
    assert by_person[unpaid]["wage_status"] == "no_wage"
    assert by_person[unpaid]["net_salary"] == ""
    assert by_person[unpaid]["basic_salary"] == ""
    assert by_person[unpaid]["extra_income"] == ""
    assert by_person[unpaid]["deductions"] == ""
    assert by_person[unpaid]["working_days"] == ""
    assert [row["person_token"] for row in homes] == [kept]
    assert dict(report.unlinked) == dict(
        count_unlinked(
            {
                "DUPLICATE_MONTH_WAGE": 0,
                "EMPLOYER_ABSENT": 1,
                "MONTH_OUTSIDE_SPELL": 0,
                "RESIDENCE_WITHOUT_JOB": 1,
                "SPELL_WITHOUT_WAGE": 1,
                "WAGE_FILE_ABSENT": 0,
                "WAGE_WITHOUT_SPELL": 1,
            }
        )
    )


def test_prv94_placeholders_and_malformed_identifiers_are_counted(
    tmp_path: Path,
) -> None:
    """PRV-94 and DAT-02: each placeholder and a malformed identifier is counted."""
    spells = [spell("2026-01", bad, E_A) for bad in PLACEHOLDERS]
    spells.append(spell("2026-01", P_STAYER, E_A))
    bundles, structure = one_establishment_world(tmp_path / "in", spells=spells)
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    assert report.rejected_identifiers == count_rejected(len(PLACEHOLDERS))
    rows = _jobs(tmp_path / "out" / "linked_job_month.csv")
    cells = {cell for row in rows for cell in row.values()}
    assert keyed_token(INVENTED_LINK_KEY, "person", P_STAYER) in cells
    for bad in PLACEHOLDERS:
        if bad:
            assert bad not in cells


def test_prv94_noisy_identifier_tokens_as_its_canonical_form(tmp_path: Path) -> None:
    """PRV-94: spaces, lower case and Arabic-Indic digits take the canonical token."""
    noisy = " syn-p-aa\u0660\u0660\u0660\u0661zz "
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        person_id=noisy,
        spells=[spell("2026-01", noisy, E_A)],
        records=[salary_record(1, "1", noisy)],
        homes=[residence("2026-01", noisy, "42")],
    )
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    text = (tmp_path / "out" / "linked_job_month.csv").read_text(encoding="utf-8")
    assert keyed_token(INVENTED_LINK_KEY, "person", P_STAYER) in text
    assert noisy not in text


def test_counts_unlinked_reasons_keep_their_counts() -> None:
    """Each unlinked reason is a count from the pure function, in reason order."""
    counted = count_unlinked({"SPELL_WITHOUT_WAGE": 2, "WAGE_WITHOUT_SPELL": 1})
    assert counted == (("SPELL_WITHOUT_WAGE", 2), ("WAGE_WITHOUT_SPELL", 1))


def test_counts_rejected_identifiers_is_the_rejected_count() -> None:
    """The rejected-identifier number is the pure count, not a repaired row."""
    assert count_rejected(4) == 4
    assert count_rejected(0) == 0
