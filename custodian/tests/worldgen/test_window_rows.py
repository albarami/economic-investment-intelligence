"""Every linked row of the whole window, field by field (S4-T03, DAT-01).

The expected rows are made here from the files of the generators, with the token
of each identifier calculated in this file, and compared with the linked tables
row by row. The homes start from December homes of the test, as in
test_window_linkage.py.
"""

import hashlib
import hmac
from dataclasses import replace

import pytest
from custodian.tests.worldgen.test_month_feed import rows as job_rows
from custodian.tests.worldgen.test_wages_on_month_output import paid
from custodian.tests.worldgen.test_window_linkage import (
    Rows,
    Window,
    _without_one,
    generate,
    invented_walk,
    linked,
    table,
    unlinked,
)
from linkage_fixtures import INVENTED_LINK_KEY, write_feeds

from eii_custodian.worldgen.wages.feed import WINDOW

PAY = ("net_salary", "basic_salary", "extra_income", "deductions", "working_days")
Key = tuple[str, str, str]


def token(namespace: str, identifier: str) -> str:
    message = f"{namespace}:{identifier}".encode()
    return hmac.new(INVENTED_LINK_KEY, message, hashlib.sha256).hexdigest()


def expected_jobs(window: Window) -> dict[Key, dict[str, str]]:
    """Each job and month as the linked table must show it, by its own names."""
    pay = paid(window.root)
    cells = {
        (row["as_of_date"][:7], row["establishment_id"]): row["registered_cell"]
        for row in table(window.bundles["business_register.v1"] / "establishment.csv")
    }
    found = {}
    for row in job_rows(window.root):
        month, person = row["reference_month"], row["person_id"]
        site = row["establishment_id"]
        owner = window.companies[site].legal_entity
        money = pay.get((month, site, person))
        found[month, person, site] = {
            "month": month,
            "person_token": token("person", person),
            "group_token": token("group", owner),
            "legal_entity_token": token("legal_entity", owner),
            "establishment_token": token("establishment", site),
            "registered_cell": cells[month, site],
            "occupation_code": row["occupation_code"],
            "nationality_group": row["nationality_group"],
            **{name: money[name] if money else "" for name in PAY},
            "wage_status": "linked" if money else "no_wage",
        }
    return found


def expected_residents(window: Window) -> dict[tuple[str, str], dict[str, str]]:
    """Each home and month of a person with a job; here each has one job a month."""
    jobs = {key[:2]: row for key, row in expected_jobs(window).items()}
    assert len(jobs) == len(expected_jobs(window))
    found = {}
    for row in table(window.bundles["residence.v1"] / "residence.csv"):
        key = (row["as_of_date"][:7], row["person_id"])
        if key not in jobs:
            continue
        job = jobs[key]
        found[key] = {
            "month": key[0],
            "person_token": job["person_token"],
            "residence_cell": row["residence_cell"],
            "cell_status": row["cell_status"],
            "housing_class": row["housing_class"],
            "group_token": job["group_token"],
            "establishment_token": job["establishment_token"],
            "net_salary": job["net_salary"],
        }
    return found


def in_order(rows: Rows) -> list[tuple[tuple[str, str], ...]]:
    return sorted(tuple(sorted(row.items())) for row in rows)


def assert_whole_rows(window: Window, name: str = "linked") -> None:
    folder = window.root / name
    jobs = table(folder / "linked_job_month.csv")
    residents = table(folder / "linked_resident_month.csv")
    assert in_order(jobs) == in_order(list(expected_jobs(window).values()))
    assert in_order(residents) == in_order(list(expected_residents(window).values()))


@pytest.fixture(scope="module")
def window(tmp_path_factory) -> Window:
    made = generate(tmp_path_factory.mktemp("rows"), *invented_walk())
    assert unlinked(linked(made)) == {}
    return made


def test_t1_every_linked_row_is_the_row_of_its_person_site_and_owner(window):
    assert_whole_rows(window)


def test_t2_two_residents_exchanged_in_one_month_are_seen(window):
    """The counts and the sums stay as they were; only the persons are exchanged."""
    path = window.root / "linked" / "linked_resident_month.csv"
    rows = table(path)
    first = next(row for row in rows if row["month"] == WINDOW[0])
    second = next(
        row
        for row in rows
        if row["month"] == WINDOW[0] and row["net_salary"] != first["net_salary"]
    )
    tokens = first["person_token"], second["person_token"]
    second["person_token"], first["person_token"] = tokens
    wanted = in_order(list(expected_residents(window).values()))
    assert len(rows) == len(wanted)
    assert in_order(table(path)) == wanted
    assert in_order(rows) != wanted


def test_t3_one_missing_home_takes_that_person_out_of_that_month_alone(tmp_path):
    made = generate(tmp_path / "w", *invented_walk())
    linked(made, "whole")
    homes = table(made.root / "homes/residence.csv")
    gone = homes.pop(len(homes) // 2)
    bundles = write_feeds(
        made.root / "fewer",
        legal=[],
        sites=[],
        activities=[],
        homes=homes,
        spells=[],
        files=[],
        records=[],
        period="2024-01/2025-12",
    )
    before = expected_residents(made)
    made.bundles["residence.v1"] = bundles["residence.v1"]
    report = linked(made, "fewer-homes")
    after = expected_residents(made)
    assert before.keys() - after.keys() == {(gone["as_of_date"][:7], gone["person_id"])}
    assert_whole_rows(made, "fewer-homes")
    # The report has no reason of its own for a job without a home.
    assert unlinked(report) == {}
    assert report.linked_job_months == report.linked_resident_months + 1
    assert (made.root / "whole/linked_job_month.csv").read_bytes() == (
        made.root / "fewer-homes/linked_job_month.csv"
    ).read_bytes()


def _months_of(window: Window, person: str) -> set[str]:
    return {
        WINDOW[number - 1]
        for spell in window.walk.spells
        if spell.row["person_id"] == person
        for number in range(spell.first, (spell.last or len(WINDOW)) + 1)
    }


def _the_one_left_out(whole, fewer) -> str:
    left = {s.row["person_id"] for s in whole.spells} - {
        s.row["person_id"] for s in fewer.spells
    }
    assert len(left) == 1
    return min(left)


def test_t4_missing_pay_leaves_the_job_with_empty_pay_in_those_months(tmp_path):
    walk, companies = invented_walk()
    fewer, _months = _without_one(walk)
    made = generate(tmp_path / "w", walk, companies, pay_walk=fewer)
    linked(made)
    assert_whole_rows(made)
    person = _the_one_left_out(walk, fewer)
    empty = [
        row
        for row in table(made.root / "linked/linked_job_month.csv")
        if row["wage_status"] == "no_wage"
    ]
    assert {row["person_token"] for row in empty} == {token("person", person)}
    assert {row["month"] for row in empty} == _months_of(made, person)
    assert all(row[name] == "" for row in empty for name in PAY)


def test_t5_a_missing_job_leaves_neither_job_nor_resident_in_those_months(tmp_path):
    walk, companies = invented_walk()
    fewer, _months = _without_one(walk)
    made = generate(tmp_path / "w", fewer, companies, homes_walk=walk, pay_walk=walk)
    linked(made)
    assert_whole_rows(made)
    person = _the_one_left_out(walk, fewer)
    lived = {
        row["as_of_date"][:7]
        for row in table(made.root / "homes/residence.csv")
        if row["person_id"] == person
    }
    assert lived == _months_of(replace(made, walk=walk), person)
    for name in ("linked_job_month.csv", "linked_resident_month.csv"):
        shown = {row["person_token"] for row in table(made.root / "linked" / name)}
        assert token("person", person) not in shown
