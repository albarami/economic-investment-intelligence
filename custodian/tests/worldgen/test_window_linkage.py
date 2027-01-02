"""The three generated feeds of the whole window, linked (S4-T03, DAT-01).

One walk of invented jobs is written as jobs, as homes and as pay by the three
generators themselves. Only the register bundle is laid by hand. The homes start
from December homes of the test: who shares a home is no part of this file.
"""

import csv
import json
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import pytest
from custodian.tests.worldgen.cpu_feed import _companions
from custodian.tests.worldgen.test_homes_months import (
    CELL_A,
    CELL_B,
    FAMILY,
    LABOUR,
    RESOLVED,
)
from custodian.tests.worldgen.test_month_feed import GROUPS
from custodian.tests.worldgen.test_month_feed import rows as job_rows
from custodian.tests.worldgen.test_month_feed import write as write_jobs
from custodian.tests.worldgen.test_month_spells import SEED, rates, world
from custodian.tests.worldgen.test_residence_feed import publish
from custodian.tests.worldgen.test_wages_on_month_output import (
    inputs_for,
    paid,
    write_pay,
)
from linkage_fixtures import INVENTED_LINK_KEY, link_work, write_feeds

from eii_custodian.conformance.models import NationalityList, RegisterMonth
from eii_custodian.linkage import LinkageRefusal, link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.spells import (
    CompanyMonths,
    SpellWalk,
    derive_spells,
)
from eii_custodian.worldgen.residence.months import DecemberHome, PreviousHome, movers
from eii_custodian.worldgen.wages.feed import WINDOW

Rows = list[dict[str, str]]
OUTPUTS = ("linked_job_month.csv", "linked_resident_month.csv", "linkage_report.json")


@dataclass(frozen=True)
class Window:
    """What one run of the three generators left behind."""

    root: Path
    walk: SpellWalk
    companies: dict[str, CompanyMonths]
    verdicts: dict[str, str]
    bundles: dict[str, Path]


def table(path: Path) -> Rows:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def invented_walk() -> tuple[SpellWalk, dict[str, CompanyMonths]]:
    """240 December jobs and their past; every two companies share a legal entity."""
    december, companies = world(240)
    legal = IdentifierSequence(SEED, "L")
    owners = [legal.next() for _ in range(len(companies))]
    companies = {
        site: replace(company, legal_entity=owners[index // 2])
        for index, (site, company) in enumerate(companies.items())
    }
    walk = derive_spells(
        december, companies, rates("0.05", "0.05", "0.5"), GROUPS, seed=SEED
    )
    return walk, companies


def generate(
    root: Path,
    walk: SpellWalk,
    companies: dict[str, CompanyMonths],
    *,
    homes_walk: SpellWalk | None = None,
    pay_walk: SpellWalk | None = None,
) -> Window:
    """Jobs, homes and pay by their own generators; a plant hands one another walk."""
    root.mkdir(exist_ok=True)
    jobs = write_jobs(walk, root)
    settled = homes_walk or walk
    people = sorted({spell.row["person_id"] for spell in settled.spells})
    homes = [
        DecemberHome(person, CELL_A, RESOLVED, FAMILY if index % 2 else LABOUR)
        for index, person in enumerate(people)
    ]
    before = [
        PreviousHome(person, CELL_B, RESOLVED) for person in movers(settled, homes)
    ]
    lived = publish(root, settled, homes, before, share="1")
    worked = pay_walk or walk
    housing = {home.person_id: home.housing_class for home in homes}
    pay = write_pay(worked, inputs_for(worked, housing=housing), root)
    bundles = _companions(root / "register", job_rows(root), companies)
    bundles |= {
        "employment.v1": root / "feed",
        "residence.v1": root / "homes",
        "wages.v1": root / "pay",
    }
    verdicts = {
        "employment.v1": jobs.report.verdict,
        "residence.v1": lived.report.verdict,
        "wages.v1": pay.report.verdict,
    }
    return Window(root, walk, companies, verdicts, bundles)


def shown_owners(window: Window) -> tuple[RegisterMonth, ...]:
    """The register months of the walk, each owner with its sites of that month."""
    shown = []
    for month in inputs_for(window.walk).register_months:
        held = defaultdict(set)
        for site in month.establishment_ids:
            held[window.companies[site].legal_entity].add(site)
        owners = tuple((owner, frozenset(held[owner])) for owner in sorted(held))
        shown.append(replace(month, legal_entity_establishments=owners))
    return tuple(shown)


def linked(window: Window, name: str = "linked") -> LinkageReport:
    return link(
        window.bundles,
        shown_owners(window),
        INVENTED_LINK_KEY,
        window.root / name,
        NationalityList(values=GROUPS.keys),
        work_parent=link_work(window.root / name),
    )


def unlinked(report: LinkageReport) -> dict[str, int]:
    return {name: count for name, count in report.unlinked if count}


@pytest.fixture(scope="module")
def window(tmp_path_factory) -> Window:
    return generate(tmp_path_factory.mktemp("window"), *invented_walk())


@pytest.fixture(scope="module")
def report(window) -> LinkageReport:
    return linked(window)


def test_t1_every_feed_passes_its_check_with_all_24_months(window):
    assert set(window.verdicts.values()) == {"pass"}
    jobs = Counter(row["reference_month"] for row in job_rows(window.root))
    homes = Counter(
        row["as_of_date"][:7] for row in table(window.root / "homes/residence.csv")
    )
    pay = Counter(month for month, _company, _person in paid(window.root))
    assert tuple(sorted(jobs)) == WINDOW
    assert jobs == homes == pay
    # The walk has what makes a join hard: a past, movers and owners of two sites.
    assert any(spell.last is not None for spell in window.walk.spells)
    assert movers(
        window.walk,
        [
            DecemberHome(person, CELL_A, RESOLVED, LABOUR)
            for person in sorted({s.row["person_id"] for s in window.walk.spells})
        ],
    )
    sites = {spell.row["establishment_id"] for spell in window.walk.spells}
    owners = Counter(window.companies[site].legal_entity for site in sites)
    assert max(owners.values()) == 2


def test_t2_nothing_is_left_alone_merged_or_refused(window, report):
    months = sum(flow.stock for flow in window.walk.flows)
    assert unlinked(report) == {}
    assert report.linked_job_months == report.linked_resident_months == months
    assert report.merged_spells == report.combined_biweekly == 0
    assert report.deduplicated_rows == report.rejected_identifiers == 0


def test_t3_the_linked_tables_are_the_join_of_the_three_files(window, report):
    """The same join made here from the files: four fields of each table, by month.

    Whole rows, with the person, stand in test_window_rows.py.
    """
    assert unlinked(report) == {}
    pay = paid(window.root)
    homes = {
        (row["as_of_date"][:7], row["person_id"]): row
        for row in table(window.root / "homes/residence.csv")
    }
    jobs, people = Counter(), Counter()
    for row in job_rows(window.root):
        month, person = row["reference_month"], row["person_id"]
        money = pay[month, row["establishment_id"], person]
        home = homes[month, person]
        jobs[
            month, row["nationality_group"], money["net_salary"], money["basic_salary"]
        ] += 1
        people[
            month, home["residence_cell"], home["housing_class"], money["net_salary"]
        ] += 1
    job_fields = ("month", "nationality_group", "net_salary", "basic_salary")
    home_fields = ("month", "residence_cell", "housing_class", "net_salary")
    folder = window.root / "linked"
    assert jobs == Counter(
        tuple(row[name] for name in job_fields)
        for row in table(folder / "linked_job_month.csv")
    )
    assert people == Counter(
        tuple(row[name] for name in home_fields)
        for row in table(folder / "linked_resident_month.csv")
    )
    # A mixed-up home would show: a family keeps its cell, a mover came from another.
    assert {key[1:3] for key in people} == {
        (str(CELL_A), FAMILY),
        (str(CELL_A), LABOUR),
        (str(CELL_B), LABOUR),
    }


def test_t3_there_are_as_many_tokens_as_people_sites_and_owners(window, report):
    assert unlinked(report) == {}
    linked_jobs = table(window.root / "linked/linked_job_month.csv")
    linked_homes = table(window.root / "linked/linked_resident_month.csv")
    people = {spell.row["person_id"] for spell in window.walk.spells}
    sites = {spell.row["establishment_id"] for spell in window.walk.spells}
    owners = {window.companies[site].legal_entity for site in sites}
    assert len({row["person_token"] for row in linked_jobs}) == len(people)
    assert len({row["establishment_token"] for row in linked_jobs}) == len(sites)
    assert len({row["legal_entity_token"] for row in linked_jobs}) == len(owners)
    owner_of = {
        (row["establishment_token"], row["legal_entity_token"]) for row in linked_jobs
    }
    assert len(owner_of) == len(sites)
    assert Counter((r["month"], r["person_token"]) for r in linked_jobs) == Counter(
        (r["month"], r["person_token"]) for r in linked_homes
    )


def test_t4_no_identifier_of_a_feed_stands_in_a_linked_table(window, report):
    assert unlinked(report) == {}
    text = "".join(
        (window.root / "linked" / name).read_text(encoding="utf-8") for name in OUTPUTS
    )
    carried = {
        spell.row[key]
        for spell in window.walk.spells
        for key in ("person_id", "establishment_id", "registration_number")
    } | {company.legal_entity for company in window.companies.values()}
    assert carried
    assert not [value for value in carried if value in text]


def _without_one(walk: SpellWalk) -> tuple[SpellWalk, int]:
    """The walk without one person, and the months that this person worked."""
    person = next(s.row["person_id"] for s in walk.spells if s.last is not None)
    gone = [s for s in walk.spells if s.row["person_id"] == person]
    kept = tuple(s for s in walk.spells if s.row["person_id"] != person)
    return replace(walk, spells=kept), sum(
        (s.last or len(WINDOW)) - s.first + 1 for s in gone
    )


def test_t5_a_person_without_pay_is_counted_as_often_as_it_worked(tmp_path):
    walk, companies = invented_walk()
    fewer, months = _without_one(walk)
    result = linked(generate(tmp_path / "w", walk, companies, pay_walk=fewer))
    assert months > 0
    assert unlinked(result) == {"SPELL_WITHOUT_WAGE": months}


def test_t5_a_home_and_a_pay_without_a_job_are_counted_as_often(tmp_path):
    walk, companies = invented_walk()
    fewer, months = _without_one(walk)
    result = linked(
        generate(tmp_path / "w", fewer, companies, homes_walk=walk, pay_walk=walk)
    )
    assert months > 0
    assert unlinked(result) == {
        "RESIDENCE_WITHOUT_JOB": months,
        "WAGE_WITHOUT_SPELL": months,
    }


def _pay_to_the_owner(window: Window, sites: int) -> None:
    """One wage file names the owner, who has this many sites, and not its site."""
    held = {
        (month.month, owner): len(places)
        for month in shown_owners(window)
        for owner, places in month.legal_entity_establishments
    }
    files = table(window.root / "pay/salary_file.csv")
    for row in files:
        owner = window.companies[row["employer_establishment_id"]].legal_entity
        if held[row["salary_month"], owner] == sites:
            row["employer_establishment_id"] = owner
            break
    else:
        raise AssertionError("no such file")
    _rewrite(window, files=files)


def _rewrite(window: Window, **changed: Rows) -> None:
    """The generated rows of pay in a bundle of the test, with one row changed."""
    held = {
        "files": table(window.root / "pay/salary_file.csv"),
        "records": table(window.root / "pay/salary_record.csv"),
    }
    window.bundles["wages.v1"] = write_feeds(
        window.root / "rewritten",
        legal=[],
        sites=[],
        activities=[],
        homes=[],
        spells=[],
        period="2024-01/2025-12",
        **(held | changed),
    )["wages.v1"]


def _one_number_for_two(window: Window) -> None:
    """The register gives two companies one registration number."""
    first, second, *_rest = sorted(
        {spell.row["establishment_id"] for spell in window.walk.spells}
    )
    number = window.companies[first].registration_number
    companies = window.companies | {
        second: replace(window.companies[second], registration_number=number)
    }
    bundles = _companions(window.root / "again", job_rows(window.root), companies)
    window.bundles["business_register.v1"] = bundles["business_register.v1"]


@pytest.mark.parametrize(
    ("plant", "word"),
    [
        (partial(_pay_to_the_owner, sites=2), "AMBIGUOUS_REGISTRATION"),
        (_one_number_for_two, "REGISTRATION_REPEATED"),
    ],
    ids=["pay-to-the-owner-of-two", "one-number-for-two"],
)
def test_t6_an_ambiguous_company_refuses_and_writes_nothing(
    tmp_path, plant: Callable[[Window], None], word: str
):
    made = generate(tmp_path / "w", *invented_walk())
    assert unlinked(linked(made, "whole")) == {}
    plant(made)
    with pytest.raises(LinkageRefusal) as caught:
        linked(made, "refused")
    assert str(caught.value) == word
    folder = made.root / "refused"
    assert not folder.exists() or not list(folder.iterdir())


def test_t6_the_owner_of_one_site_is_no_ambiguity(tmp_path):
    """The rows rewritten by the test, and an owner with one site, link as before."""
    made = generate(tmp_path / "w", *invented_walk())
    whole = linked(made, "whole")
    _pay_to_the_owner(made, sites=1)
    assert linked(made, "owner") == whole
    for name in OUTPUTS:
        assert (made.root / "whole" / name).read_bytes() == (
            made.root / "owner" / name
        ).read_bytes()


def test_t7_the_same_seed_gives_the_same_linked_bytes(window, report, tmp_path):
    again = generate(tmp_path / "w", *invented_walk())
    assert linked(again) == report
    for name in OUTPUTS:
        one = (window.root / "linked" / name).read_bytes()
        assert one == (again.root / "linked" / name).read_bytes()
    counts = json.loads((again.root / "linked" / OUTPUTS[2]).read_text("utf-8"))
    assert counts["linked_job_months"] == report.linked_job_months
