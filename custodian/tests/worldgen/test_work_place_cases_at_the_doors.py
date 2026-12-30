"""The hard cases of the place of work, through both doors of a handed-in file.

One invented month: a jobs file goes through its door, a homes file through its
own, and then a pay file is handed in beside both. Each paid job must stand at the
one place that its evidence gives, or at none (S4-T02, S4-T14, S4-T15).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.worldgen.test_swaps_on_generated_feeds import (
    LAST,
    copy_case,
    home_request,
    invented_homes,
    invented_jobs,
    invented_pay,
    job_request,
    pay_request,
)
from custodian.tests.worldgen.test_window_linkage import (
    Window,
    generate,
    invented_walk,
    table,
)
from custodian.tests.worldgen.test_window_rows import token
from custodian.tests.worldgen.test_work_places_with_pay import (
    AT,
    AWAY,
    NOT_KNOWN,
    SITE_X,
    SITE_Y,
    cells_of,
    inputs,
    linked_pay,
    pay_by_place,
    site,
)

from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap
from eii_custodian.worldgen.adapters.residence_swap import inject_residence_swap
from eii_custodian.worldgen.adapters.wage_swap import RawWageFixture, inject_wage_swap
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.places import (
    AMBIGUOUS,
    MODELLED,
    RELIABLE,
    SUPPORTED,
    PlaceTable,
    place_table,
)
from eii_custodian.worldgen.wages.feed import WINDOW

BEFORE = WINDOW[-2]
MORE = Decimal(1000)
PEOPLE = ("ambiguous", "modelled", "moved", "homeless", "repeated", "owned")


@dataclass(frozen=True)
class Cases:
    """One person for each case, and the second employer of the common owner."""

    ambiguous: str
    modelled: str
    moved: str
    homeless: str
    repeated: str
    owned: str
    second: str


@dataclass(frozen=True)
class Handed:
    cases: Cases
    places: PlaceTable
    employer: dict[str, str]
    cells: dict[tuple[str, str], str]
    old_pay: RawWageFixture
    pay: RawWageFixture
    after_jobs: Path
    after_pay: Path


def chosen(made: Window, rows) -> Cases:
    """Six people who hold one job in both of the last two months."""
    held: dict[str, dict[str, str]] = defaultdict(dict)
    for row in rows:
        held[row["person_id"]][row["reference_month"]] = row["establishment_id"]
    steady = sorted(
        who for who, months in held.items() if {BEFORE, LAST} <= set(months)
    )
    steady = [who for who in steady if held[who][BEFORE] == held[who][LAST]]
    *five, owned = steady[:6]
    owner = {name: company.legal_entity for name, company in made.companies.items()}
    own = held[owned][LAST]
    (second,) = (n for n in owner if n != own and owner[n] == owner[own])
    return Cases(*five, owned, second)


def handed_jobs(rows, cases: Cases):
    flags = {
        cases.ambiguous: AWAY,
        cases.modelled: NOT_KNOWN,
        cases.moved: AWAY,
    }
    made = [
        row | {"worksite_basis": flags.get(row["person_id"], AT)}
        if row["reference_month"] in (BEFORE, LAST)
        else row
        for row in rows
    ]
    (own,) = (
        row
        for row in made
        if (row["person_id"], row["reference_month"]) == (cases.owned, LAST)
    )
    return tuple([*made, own | {"establishment_id": cases.second}])


def handed_pay(raw: RawWageFixture, cases: Cases) -> RawWageFixture:
    """The repeated pay in a second file, and more pay at the second employer."""
    files, records = list(raw.salary_files), list(raw.salary_records)
    heads = {row["file_id"]: row for row in files if row["salary_month"] == LAST}
    names = IdentifierSequence("invented-extra-pay", "F")
    for row in raw.salary_records:
        who = row["person_id"]
        if row["file_id"] not in heads or who not in (cases.repeated, cases.owned):
            continue
        item, head = dict(row), dict(heads[row["file_id"]])
        if who == cases.owned:
            head["employer_establishment_id"] = cases.second
            for column in ("basic_salary", "net_salary"):
                item[column] = f"{Decimal(row[column]) + MORE:.2f}"
        head["file_id"] = item["file_id"] = names.next()
        made = datetime.fromisoformat(head["file_created_at"]) + timedelta(hours=1)
        head["file_created_at"] = made.strftime("%Y-%m-%dT%H:%M:%SZ")
        head |= {"total_salaries": item["net_salary"], "record_count": "1"}
        files.append(head)
        records.append(item)
    return RawWageFixture(tuple(files), tuple(records))


@pytest.fixture(scope="module")
def handed(tmp_path_factory) -> Handed:
    root = tmp_path_factory.mktemp("doors")
    made = copy_case(generate(root / "one", *invented_walk()), root / "two")
    rows = invented_jobs(made)
    cases = chosen(made, rows)
    jobs = handed_jobs(rows, cases)
    first = inject_employment_swap(job_request(made, jobs, "handed-jobs"))
    assert first.conformance.verdict == "pass"
    made = replace(made, bundles=made.bundles | {"employment.v1": first.bundle})
    homes = [row for row in invented_homes(made) if row.person_id != cases.homeless]
    second = inject_residence_swap(home_request(made, tuple(homes), "handed-homes"))
    made = replace(made, bundles=made.bundles | {"residence.v1": second.bundle})
    bundle = made.bundles["wages.v1"]
    old = RawWageFixture(
        tuple(table(bundle / "salary_file.csv")),
        tuple(table(bundle / "salary_record.csv")),
    )
    pay = handed_pay(invented_pay(made)[0], cases)
    third = inject_wage_swap(pay_request(made, pay, "handed-pay"))
    assert third.conformance.verdict == "pass"
    written = table(first.bundle / "employment_spell.csv")
    employer = {
        row["person_id"]: row["establishment_id"]
        for row in rows
        if row["reference_month"] == LAST
    }
    job = {name: (who, employer[who], LAST) for name, who in people(cases).items()}
    earlier = (cases.moved, employer[cases.moved], BEFORE)
    sites = (
        site(job["ambiguous"], SITE_X),
        site(job["ambiguous"], SITE_Y),
        site(job["modelled"], SITE_Y, "modelled"),
        site(earlier, SITE_X),
        site(job["moved"], SITE_Y),
    )
    places = place_table(written, inputs(cells_of(written), sites))
    return Handed(
        cases,
        places,
        employer,
        cells_of(written),
        old,
        pay,
        first.link_output,
        third.link_output,
    )


def people(cases: Cases) -> dict[str, str]:
    return {name: getattr(cases, name) for name in PEOPLE}


def by_hand(handed: Handed, raw: RawWageFixture, owned_at: str):
    """Jobs, net and basic of each cell in the last month, straight from the files."""
    cases, own = handed.cases, handed.employer
    heads = {row["file_id"]: row for row in raw.salary_files}
    paid: dict[str, list[tuple[str, Decimal, Decimal]]] = defaultdict(list)
    for row in raw.salary_records:
        head = heads[row["file_id"]]
        if head["salary_month"] == LAST:
            made, net, basic = (
                head["file_created_at"],
                Decimal(row["net_salary"]),
                Decimal(row["basic_salary"]),
            )
            paid[row["person_id"]].append((made, net, basic))
    if raw is handed.pay:
        assert len(paid.pop(cases.repeated)) == 2
        assert len(paid[cases.owned]) == 2
    for nowhere in (cases.ambiguous, cases.modelled):
        assert len(paid.pop(nowhere)) == 1
    sums: dict[str, tuple[int, Decimal, Decimal]] = {}
    for who, pays in paid.items():
        cell = handed.cells[owned_at if who == cases.owned else own[who], LAST]
        cell = SITE_Y if who == cases.moved else cell
        count, net, basic = sums.get(cell, (0, Decimal(0), Decimal(0)))
        latest = max(pays)[2]
        sums[cell] = count + 1, net + sum(pay[1] for pay in pays), basic + latest
    return sums


def test_t1_each_case_has_its_word_and_its_cell(handed):
    cases, own, cells = handed.cases, handed.employer, handed.cells
    found = {row.job: (row.basis, row.cell) for row in handed.places.rows}
    reliable = {
        (who, own[who], LAST): (RELIABLE, cells[own[who], LAST])
        for who in (cases.homeless, cases.repeated, cases.owned)
    }
    for job, due in (
        reliable
        | {
            (cases.owned, cases.second, LAST): (RELIABLE, cells[cases.second, LAST]),
            (cases.ambiguous, own[cases.ambiguous], LAST): (AMBIGUOUS, ""),
            (cases.modelled, own[cases.modelled], LAST): (MODELLED, SITE_Y),
            (cases.moved, own[cases.moved], BEFORE): (SUPPORTED, SITE_X),
            (cases.moved, own[cases.moved], LAST): (SUPPORTED, SITE_Y),
        }
    ).items():
        assert found[job] == due


@pytest.mark.parametrize("door", ["jobs", "pay"])
def test_t2_behind_each_door_a_pay_stands_once_or_nowhere(handed, door):
    output, raw, owned_at = {
        "jobs": (
            handed.after_jobs,
            handed.old_pay,
            handed.employer[handed.cases.owned],
        ),
        "pay": (handed.after_pay, handed.pay, handed.cases.second),
    }[door]
    sums, left = pay_by_place(output, handed.places)
    last = {cell: value for (cell, month), value in sums.items() if month == LAST}
    assert last == by_hand(handed, raw, owned_at)
    assert left[AMBIGUOUS] == left[MODELLED] == 1
    # The moved person: one site in the month before, the other in the last.
    assert sums[SITE_X, BEFORE][0] == sums[SITE_Y, LAST][0] == 1
    assert (SITE_X, LAST) not in sums
    assert (SITE_Y, BEFORE) not in sums


def test_t3_the_common_owner_and_the_repeated_pay_in_the_linked_rows(handed):
    cases, own = handed.cases, handed.employer
    paid = linked_pay(handed.after_pay, handed.places)
    assert (cases.owned, own[cases.owned], LAST) not in paid
    row = paid[cases.owned, cases.second, LAST]
    heads = {item["file_id"]: item for item in handed.pay.salary_files}
    nets = [
        Decimal(item["net_salary"])
        for item in handed.pay.salary_records
        if item["person_id"] == cases.owned
        and heads[item["file_id"]]["salary_month"] == LAST
    ]
    assert len(nets) == 2
    assert Decimal(row["net_salary"]) == sum(nets)
    assert (cases.repeated, own[cases.repeated], LAST) not in paid
    assert (cases.repeated, own[cases.repeated], LAST) in linked_pay(
        handed.after_jobs, handed.places
    )


def test_t4_a_missing_home_takes_the_resident_and_not_the_pay(handed):
    who = token("person", handed.cases.homeless)

    def lived(output: Path) -> set[str]:
        rows = table(output / "linked_resident_month.csv")
        return {row["person_token"] for row in rows}

    assert lived(handed.after_jobs) - lived(handed.after_pay) == {who}
    job = handed.cases.homeless, handed.employer[handed.cases.homeless], LAST
    assert job in linked_pay(handed.after_pay, handed.places)
