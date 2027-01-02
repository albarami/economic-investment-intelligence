"""Tie order, a zero pay rank, and summed bi-weekly days (S4-T03, Part A1)."""

import csv
import itertools
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from linkage_fixtures import (
    E_A,
    INVENTED_LINK_KEY,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    salary_file,
    salary_record,
)

from eii_custodian.linkage import link
from eii_custodian.linkage.dedup import Job, deduplicate
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.spells import TaggedSpell
from eii_custodian.linkage.spells import _winner as select_winner


def test_every_permutation_of_three_tied_rows_selects_the_same_row() -> None:
    """A tie of spell start and occupation keeps one row in every input order."""
    rows = (
        TaggedSpell(
            "2026-01-10", "2026-08-01", "2026-01", "2222", "invented_group_gamma"
        ),
        TaggedSpell("2026-01-10", None, "2026-01", "2222", "invented_group_alpha"),
        TaggedSpell(
            "2026-01-10", "2026-04-01", "2026-03", "2222", "invented_group_alpha"
        ),
    )
    expected = rows[2]
    chosen = {
        select_winner(permutation) for permutation in itertools.permutations(rows)
    }
    assert chosen == {expected}


def test_paid_job_of_zero_beats_an_unpaid_job() -> None:
    """One person with an unpaid job and a paid job of 0.00 keeps the paid job."""
    shared = {
        "person": "SYN-P-AA0001ZZ",
        "month": "2026-01",
        "group_id": "SYN-G-H2MX7R",
        "legal_entity": "SYN-L-Q4W8NB",
        "cell": "42",
        "occupation": "1111",
        "nationality": "invented_group_alpha",
    }
    unpaid = Job(
        establishment="SYN-E-AB7K2Q",
        net=Decimal(0),
        basic=Decimal(0),
        extra=Decimal(0),
        deductions=Decimal(0),
        days=0,
        net_text="",
        basic_text="",
        extra_text="",
        deductions_text="",
        days_text="",
        has_wage=False,
        **shared,
    )
    paid = Job(
        establishment="SYN-E-ZZ9K2Q",
        net=Decimal("0.00"),
        basic=Decimal("0.00"),
        extra=Decimal("0.00"),
        deductions=Decimal("0.00"),
        days=0,
        net_text="0.00",
        basic_text="00.00",
        extra_text="0.00",
        deductions_text="0.00",
        days_text="0",
        has_wage=True,
        basic_created_at=datetime.fromisoformat("2026-01-31T00:00:00Z"),
        **shared,
    )
    with pytest.raises(LinkageRefusal, match=r"^AMBIGUOUS_BASIC_RATE$"):
        deduplicate((unpaid, replace(paid, basic_created_at=None)))
    earlier = replace(
        paid,
        net=Decimal("2.00"),
        basic=Decimal("3.00"),
        basic_text="3.00",
        basic_created_at=datetime.fromisoformat("2026-01-15T00:00:00Z"),
    )
    grouped, _ = deduplicate((earlier, paid))
    assert grouped[0].basic == paid.basic
    assert grouped[0].basic_text == paid.basic_text
    assert grouped[0].basic_created_at == paid.basic_created_at
    for members in ((unpaid, paid), (paid, unpaid)):
        kept, _removed = deduplicate(members)
        assert len(kept) == 1
        assert kept[0].establishment == "SYN-E-ZZ9K2Q"
        assert kept[0].has_wage is True
        assert kept[0].net_text == "0.00"
        assert kept[0].basic_text == "00.00"
        assert kept[0].basic_created_at == paid.basic_created_at


def test_biweekly_days_of_one_employer_in_a_month_are_summed(tmp_path: Path) -> None:
    """The working days of B records of one employer in a month are summed."""
    first_days = 9
    second_days = 6
    hand_worked = first_days + second_days
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        files=[
            dict(
                salary_file(1, E_A, "2026-01", "10.00", "1"),
                file_created_at="2026-01-15T00:00:00Z",
            ),
            dict(
                salary_file(2, E_A, "2026-01", "20.00", "1"),
                file_created_at="2026-01-31T00:00:00Z",
            ),
        ],
        records=[
            salary_record(
                1,
                "1",
                P_STAYER,
                frequency="B",
                days=str(first_days),
                net="10.00",
                basic="10.00",
            ),
            salary_record(
                2,
                "1",
                P_STAYER,
                frequency="B",
                days=str(second_days),
                net="20.00",
                basic="20.00",
            ),
        ],
    )
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    with (tmp_path / "out" / "linked_job_month.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["working_days"] == str(hand_worked)
    assert hand_worked == 15
