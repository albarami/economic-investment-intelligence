"""The hard cases of the place of work, through both doors of a handed-in file.

One invented month: a jobs file goes through its door, a homes file through its
own, and then a pay file is handed in beside both. Each paid job must stand at the
one place that its evidence gives, or at none (S4-T02, S4-T14, S4-T15).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping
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
    JobMonth,
    PlaceTable,
    SiteRecord,
    place_table,
    wage_places,
)
from eii_custodian.worldgen.wages.feed import WINDOW

BEFORE = WINDOW[-2]
MORE = Decimal(1000)
SITE_Z = "53"
PEOPLE = (
    "ambiguous",
    "modelled",
    "moved",
    "homeless",
    "repeated",
    "apart",
    "together",
    "owned",
)


@dataclass(frozen=True)
class Cases:
    """One person for each case, and two more employers.

    `second` has the owner of the employer of `owned`; `other` has an owner of its
    own, and employs `apart` at another site and `together` at the same site.
    """

    ambiguous: str
    modelled: str
    moved: str
    homeless: str
    repeated: str
    apart: str
    together: str
    owned: str
    second: str
    other: str

    @property
    def added(self) -> dict[str, str]:
        """The second employer of each person who has two."""
        return {
            self.owned: self.second,
            self.apart: self.other,
            self.together: self.other,
        }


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
    repeated: int


def chosen(made: Window, rows) -> Cases:
    """Eight people who hold one job in both of the last two months."""
    held: dict[str, dict[str, str]] = defaultdict(dict)
    for row in rows:
        held[row["person_id"]][row["reference_month"]] = row["establishment_id"]
    steady = sorted(
        who for who, months in held.items() if {BEFORE, LAST} <= set(months)
    )
    steady = [who for who in steady if held[who][BEFORE] == held[who][LAST]]
    *seven, owned = steady[:8]
    owner = {name: company.legal_entity for name, company in made.companies.items()}
    own = held[owned][LAST]
    (second,) = (n for n in owner if n != own and owner[n] == owner[own])
    owners = {owner[held[who][LAST]] for who in (*seven, owned)}
    other = min(
        name
        for months in held.values()
        for name in months.values()
        if owner[name] not in owners
    )
    return Cases(*seven, owned, second, other)


def handed_jobs(rows, flags: Mapping[str, str], cases: Cases, second=None):
    """`second` holds the flag of a second employer where it is another one."""
    made = [
        row | {"worksite_basis": flags.get(row["person_id"], AT)}
        if row["reference_month"] in (BEFORE, LAST)
        else row
        for row in rows
    ]
    more = [
        row
        | {
            "establishment_id": cases.added[row["person_id"]],
            "worksite_basis": (second or {}).get(
                row["person_id"], row["worksite_basis"]
            ),
        }
        for row in made
        if row["person_id"] in cases.added and row["reference_month"] == LAST
    ]
    assert len(more) == len(cases.added)
    return tuple([*made, *more])


def handed_pay(
    raw: RawWageFixture, cases: Cases, more: Decimal = MORE
) -> RawWageFixture:
    """The repeated pay in a second file, and `more` pay at each second employer."""
    files, records = list(raw.salary_files), list(raw.salary_records)
    heads = {row["file_id"]: row for row in files if row["salary_month"] == LAST}
    names = IdentifierSequence("invented-extra-pay", "F")
    for row in raw.salary_records:
        who = row["person_id"]
        if row["file_id"] not in heads or who not in (
            cases.repeated,
            *cases.added,
        ):
            continue
        item, head = dict(row), dict(heads[row["file_id"]])
        if who in cases.added:
            head["employer_establishment_id"] = cases.added[who]
            for column in ("basic_salary", "net_salary"):
                item[column] = f"{Decimal(row[column]) + more:.2f}"
        head["file_id"] = item["file_id"] = names.next()
        made = datetime.fromisoformat(head["file_created_at"]) + timedelta(hours=1)
        head["file_created_at"] = made.strftime("%Y-%m-%dT%H:%M:%SZ")
        head |= {"total_salaries": item["net_salary"], "record_count": "1"}
        files.append(head)
        records.append(item)
    return RawWageFixture(tuple(files), tuple(records))


def through_the_doors(
    root: Path,
    flags: Callable[[Cases, dict[str, str]], tuple[Mapping[str, str], ...]],
    sites: Callable[[Cases, dict[str, str]], tuple[SiteRecord, ...]],
    more: Decimal = MORE,
) -> Handed:
    """Jobs, homes and pay, each handed in through its own door, one after the other."""
    made = copy_case(generate(root / "one", *invented_walk()), root / "two")
    rows = invented_jobs(made)
    cases = chosen(made, rows)
    employer = {
        row["person_id"]: row["establishment_id"]
        for row in rows
        if row["reference_month"] == LAST
    }
    first_flags, *second_flags = flags(cases, employer)
    jobs = handed_jobs(rows, first_flags, cases, *second_flags)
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
    pay = handed_pay(invented_pay(made)[0], cases, more)
    third = inject_wage_swap(pay_request(made, pay, "handed-pay"))
    assert third.conformance.verdict == "pass"
    written = table(first.bundle / "employment_spell.csv")
    places = place_table(written, inputs(cells_of(written), sites(cases, employer)))
    return Handed(
        cases,
        places,
        employer,
        cells_of(written),
        old,
        pay,
        first.link_output,
        third.link_output,
        dict(third.linkage_report.unlinked)["DUPLICATE_MONTH_WAGE"],
    )


@pytest.fixture(scope="module")
def handed(tmp_path_factory) -> Handed:
    def flags(cases: Cases, _employer: dict[str, str]):
        return (
            {
                cases.ambiguous: AWAY,
                cases.modelled: NOT_KNOWN,
                cases.moved: AWAY,
                cases.together: AWAY,
            },
        )

    def sites(cases: Cases, employer: dict[str, str]) -> tuple[SiteRecord, ...]:
        job = {name: (who, employer[who], LAST) for name, who in people(cases).items()}
        earlier = (cases.moved, employer[cases.moved], BEFORE)
        return (
            site(job["ambiguous"], SITE_X),
            site(job["ambiguous"], SITE_Y),
            site(job["modelled"], SITE_Y, "modelled"),
            site(earlier, SITE_X),
            site(job["moved"], SITE_Y),
            site(job["together"], SITE_Z),
            site((cases.together, cases.other, LAST), SITE_Z),
        )

    return through_the_doors(tmp_path_factory.mktemp("doors"), flags, sites)


def people(cases: Cases) -> dict[str, str]:
    return {name: getattr(cases, name) for name in PEOPLE}


def by_hand(handed: Handed, raw: RawWageFixture, owned_at: str):
    """Jobs, net and basic of each cell in the last month, straight from the files."""
    cases, own = handed.cases, handed.employer
    heads = {row["file_id"]: row for row in raw.salary_files}
    paid: dict[tuple[str, str], list[tuple[str, Decimal, Decimal]]] = defaultdict(list)
    for row in raw.salary_records:
        head, who = heads[row["file_id"]], row["person_id"]
        if head["salary_month"] != LAST:
            continue
        # One owner is one job, at the site that pays more; other employers are not.
        at = owned_at if who == cases.owned else head["employer_establishment_id"]
        net, basic = Decimal(row["net_salary"]), Decimal(row["basic_salary"])
        paid[who, at].append((head["file_created_at"], net, basic))
    if raw is handed.pay:
        assert len(paid.pop((cases.repeated, own[cases.repeated]))) == 2
        assert len(paid[cases.owned, owned_at]) == 2
        assert len(paid[cases.apart, cases.other]) == 1
        assert len(paid[cases.together, cases.other]) == 1
    for nowhere in (cases.ambiguous, cases.modelled):
        assert len(paid.pop((nowhere, own[nowhere]))) == 1
    sums: dict[str, tuple[int, Decimal, Decimal]] = {}
    moved = {cases.moved: SITE_Y, cases.together: SITE_Z}
    for (who, at), pays in paid.items():
        cell = moved.get(who, handed.cells[at, LAST])
        count, net, basic = sums.get(cell, (0, Decimal(0), Decimal(0)))
        latest = max(pays)[2]
        sums[cell] = count + 1, net + sum(pay[1] for pay in pays), basic + latest
    return sums


def test_t1_each_case_has_its_word_and_its_cell(handed):
    cases, own, cells = handed.cases, handed.employer, handed.cells
    found = {row.job: (row.basis, row.cell) for row in handed.places.rows}
    reliable = {
        (who, own[who], LAST): (RELIABLE, cells[own[who], LAST])
        for who in (cases.homeless, cases.repeated, cases.apart, cases.owned)
    }
    for job, due in (
        reliable
        | {
            (cases.owned, cases.second, LAST): (RELIABLE, cells[cases.second, LAST]),
            (cases.apart, cases.other, LAST): (RELIABLE, cells[cases.other, LAST]),
            (cases.together, own[cases.together], LAST): (SUPPORTED, SITE_Z),
            (cases.together, cases.other, LAST): (SUPPORTED, SITE_Z),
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
    # The repeated pay: both records are counted, the job stays and holds no pay.
    assert handed.repeated == 2
    assert (cases.repeated, own[cases.repeated], LAST) not in paid
    who = token("person", cases.repeated)
    (kept,) = (
        row
        for row in table(handed.after_pay / "linked_job_month.csv")
        if (row["person_token"], row["month"]) == (who, LAST)
    )
    assert (kept["net_salary"], kept["basic_salary"]) == ("", "")
    assert (cases.repeated, own[cases.repeated], LAST) in linked_pay(
        handed.after_jobs, handed.places
    )


def test_t3_two_employers_of_no_common_owner_are_two_jobs(handed):
    cases, own = handed.cases, handed.employer
    paid = linked_pay(handed.after_pay, handed.places)
    sums, _left = pay_by_place(handed.after_pay, handed.places)
    for who in (cases.apart, cases.together):
        assert {(who, own[who], LAST), (who, cases.other, LAST)} <= set(paid)
    assert handed.cells[own[cases.apart], LAST] != handed.cells[cases.other, LAST]
    assert sums[SITE_Z, LAST][0] == 2


def test_t4_a_missing_home_takes_the_resident_and_not_the_pay(handed):
    who = token("person", handed.cases.homeless)

    def lived(output: Path) -> set[str]:
        rows = table(output / "linked_resident_month.csv")
        return {row["person_token"] for row in rows}

    assert lived(handed.after_jobs) - lived(handed.after_pay) == {who}
    job = handed.cases.homeless, handed.employer[handed.cases.homeless], LAST
    assert job in linked_pay(handed.after_pay, handed.places)


@pytest.fixture(scope="module", params=["lower", "higher"])
def level(request, tmp_path_factory) -> tuple[Handed, dict[str, tuple[str, str]]]:
    """The same pay at both employers, and a usable place at one of them alone.

    For each person: the employer whose place can be used, then the other one. The
    usable one is the lower or the higher of the two identifiers.
    """
    sides: dict[str, tuple[str, str]] = {}

    def flags(cases: Cases, employer: dict[str, str]):
        for who in (cases.owned, cases.apart):
            low, high = sorted((employer[who], cases.added[who]))
            sides[who] = (low, high) if request.param == "lower" else (high, low)
        return tuple(
            {who: AT if name(who) == sides[who][0] else NOT_KNOWN for who in sides}
            for name in (employer.__getitem__, cases.added.__getitem__)
        )

    def sites(_cases: Cases, _employer: dict[str, str]) -> tuple[SiteRecord, ...]:
        return tuple(
            site((who, unusable, LAST), SITE_Y, "modelled")
            for who, (_usable, unusable) in sides.items()
        )

    root = tmp_path_factory.mktemp(request.param)
    return through_the_doors(root, flags, sites, Decimal(0)), sides


def in_the_files(handed: Handed, who: str) -> dict[str, Decimal]:
    """The net that each employer pays a person in the last month."""
    heads = {row["file_id"]: row for row in handed.pay.salary_files}
    return {
        head["employer_establishment_id"]: Decimal(row["net_salary"])
        for row in handed.pay.salary_records
        for head in [heads[row["file_id"]]]
        if row["person_id"] == who and head["salary_month"] == LAST
    }


def standing(handed: Handed, who: str) -> tuple[dict[JobMonth, Decimal], dict]:
    """The paid jobs of a person in the last month, and the cells that hold them."""
    paid = linked_pay(handed.after_pay, handed.places)
    mine = [job for job in sorted(paid) if (job[0], job[2]) == (who, LAST)]
    nets = {job: Decimal(paid[job]["net_salary"]) for job in mine}
    return nets, wage_places(handed.places, mine)


def test_t5_equal_pay_of_one_owner_stands_at_the_lower_site_or_nowhere(level):
    """Equal net keeps the lowest identifier (DAT-04), also when that place is modelled.

    The pay then stands nowhere: it does not move to the site that could be used.
    """
    handed, sides = level
    who = handed.cases.owned
    usable, unusable = sides[who]
    files = in_the_files(handed, who)
    assert files.keys() == {usable, unusable}
    assert files[usable] == files[unusable]
    nets, cells = standing(handed, who)
    job = (who, min(usable, unusable), LAST)
    assert nets == {job: 2 * files[usable]}
    at_usable = {job: handed.cells[usable, LAST]}
    assert cells == (at_usable if usable < unusable else {})


def test_t6_of_two_owners_only_the_job_with_a_usable_place_counts(level):
    handed, sides = level
    who = handed.cases.apart
    usable, unusable = sides[who]
    files = in_the_files(handed, who)
    nets, cells = standing(handed, who)
    assert nets == {(who, name, LAST): files[name] for name in (usable, unusable)}
    assert cells == {(who, usable, LAST): handed.cells[usable, LAST]}


def test_t7_what_has_no_usable_place_is_counted_by_its_word(level):
    handed, sides = level
    sums, left = pay_by_place(handed.after_pay, handed.places)
    usable, unusable = sides[handed.cases.owned]
    # The second job of `apart`, and the one job of `owned` when its site is modelled.
    assert left[MODELLED] == 1 + (unusable < usable)
    assert (SITE_Y, LAST) not in sums
