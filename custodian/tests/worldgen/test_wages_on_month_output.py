"""Pay on the real output of the month walk (S4-T03), on invented rows only.

The walk comes from `derive_spells`, the jobs from the employment feed that the
same walk writes, the pay from the wage feed. No row of pay is written by hand.
"""

import csv
from collections import defaultdict
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.test_worldgen_stock import stock_inputs
from custodian.tests.test_worldgen_wages_guards import fixture as pay_fixture
from custodian.tests.work_place import work_place
from custodian.tests.worldgen.cpu_feed import _companions
from custodian.tests.worldgen.test_month_feed import (
    GROUPS,
    hand_walk,
    refusal_code,
    registers,
)
from custodian.tests.worldgen.test_month_feed import rows as job_rows
from custodian.tests.worldgen.test_month_feed import write as write_jobs
from custodian.tests.worldgen.test_month_spells import DEFAULT, SEED, rates, world
from custodian.tests.worldgen.test_wage_feed import month_end
from custodian.tests.worldgen.test_wage_spell_levels import (
    invented_level_rates,
    invented_wage_rates,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from linkage_fixtures import INVENTED_LINK_KEY, link_work

from eii_custodian.conformance.models import NationalityList
from eii_custodian.linkage import link
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.spells import (
    CompanyMonths,
    SpellWalk,
    derive_spells,
)
from eii_custodian.worldgen.employment.stock import read_december_stock
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.feed import WINDOW, write_wage_feed
from eii_custodian.worldgen.wages.reference import build_reference
from eii_custodian.worldgen.wages.walk import (
    PayInputs,
    last_staffed,
    walk_jobs,
    walk_pay,
)

PAY_SEED = "SYN-pay-on-months"
SECTION = "A"


def open_in(walk: SpellWalk, month: int):
    return [s for s in walk.spells if s.first <= month <= (s.last or 24)]


def references(walk: SpellWalk) -> tuple[dict[str, str], ...]:
    """A pair of its own for each December job: 40 riyals apart, basic below net."""
    return tuple(
        {
            "person_id": spell.row["person_id"],
            "establishment_id": spell.row["establishment_id"],
            "reference_net_qar": f"{3000 + 40 * index}.00",
            "reference_basic_qar": f"{2000 + 20 * index}.00",
        }
        for index, spell in enumerate(open_in(walk, 24))
    )


def inputs_for(walk: SpellWalk, **changes) -> PayInputs:
    people = sorted({spell.row["person_id"] for spell in walk.spells})
    sites = sorted({spell.row["establishment_id"] for spell in walk.spells})
    values = dict(
        reference=references(walk),
        housing={
            who: ("labour_accommodation", "family_housing")[index % 2]
            for index, who in enumerate(people)
        },
        employers=tuple(Employer(site, "invented", SECTION) for site in sites),
        policy=CoveragePolicy(True, {SECTION: False}, dict.fromkeys(people, False)),
        register_months=registers(walk),
        rates=invented_wage_rates(),
        level_rates=invented_level_rates(),
    )
    return PayInputs(**{**values, **changes})


def write_pay(walk: SpellWalk, inputs: PayInputs, root: Path, groups=GROUPS.keys):
    return write_wage_feed(
        walk_pay(walk, inputs, seed=PAY_SEED),
        Fraction(0),
        inputs.register_months,
        groups,
        root / "pay-scratch",
        root / "pay",
        work_parent=work_place(root),
        seed=PAY_SEED,
    )


def paid(root: Path) -> dict[tuple[str, str, str], dict[str, str]]:
    """Each row of pay under its month, employer and person."""
    with (root / "pay/salary_file.csv").open(newline="") as handle:
        files = {row["file_id"]: row for row in csv.DictReader(handle)}
    found = {}
    with (root / "pay/salary_record.csv").open(newline="") as handle:
        for row in csv.DictReader(handle):
            file = files[row["file_id"]]
            key = (
                file["salary_month"],
                file["employer_establishment_id"],
                row["person_id"],
            )
            assert key not in found
            found[key] = row
    return found


def employed(root: Path) -> set[tuple[str, str, str]]:
    return {
        (row["reference_month"], row["establishment_id"], row["person_id"])
        for row in job_rows(root)
    }


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    """One walk of 300 December jobs, written as jobs and as pay."""
    root = tmp_path_factory.mktemp("both")
    december, companies = world(300)
    legal = IdentifierSequence(SEED, "L")
    companies = {
        site: replace(company, legal_entity=legal.next())
        for site, company in companies.items()
    }
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    jobs = write_jobs(walk, root)
    inputs = inputs_for(walk)
    pay = write_pay(walk, inputs, root)
    assert jobs.report.verdict == "pass", jobs.report.text()
    assert pay.report.verdict == "pass", pay.report.text()
    return root, walk, companies, inputs, jobs, pay


def test_t1_each_job_of_a_month_is_paid_once_and_nobody_else(both):
    root, walk, _companies, _inputs, jobs, pay = both
    found = paid(root)
    assert set(found) == employed(root)
    assert pay.records == jobs.counts
    # The walk has joiners, leavers and people who changed their company.
    assert any(spell.first > 1 for spell in walk.spells)
    assert any(spell.last is not None for spell in walk.spells)
    companies_of = defaultdict(set)
    for _month, company, who in found:
        companies_of[who].add(company)
    assert any(len(held) > 1 for held in companies_of.values())


def test_t2_the_linking_leaves_no_pay_and_no_job_alone(both, tmp_path):
    root, walk, companies, inputs, _jobs, pay = both
    bundles = _companions(tmp_path / "others", job_rows(root), companies)
    bundles["employment.v1"] = root / "feed"
    bundles["wages.v1"] = root / "pay"
    report = link(
        bundles,
        inputs.register_months,
        INVENTED_LINK_KEY,
        tmp_path / "linked",
        NationalityList(values=GROUPS.keys),
        work_parent=link_work(tmp_path / "linked"),
    )
    assert {name: count for name, count in report.unlinked if count} == {}
    assert report.rejected_identifiers == 0
    assert report.linked_job_months == sum(pay.records.values())
    assert report.linked_job_months == sum(flow.stock for flow in walk.flows)


def test_t3_every_december_job_keeps_the_pair_of_its_reference(both):
    root, _walk, _companies, inputs, _jobs, _pay = both
    found = paid(root)
    for row in inputs.reference:
        record = found["2025-12", row["establishment_id"], row["person_id"]]
        assert record["net_salary"] == row["reference_net_qar"]
        assert record["basic_salary"] == row["reference_basic_qar"]


def test_t4_an_earlier_job_takes_the_pay_of_a_like_december_job(both):
    root, walk, _companies, inputs, _jobs, _pay = both
    found = paid(root)
    december = {
        (s.row["person_id"], s.row["establishment_id"]): s.row["occupation_group"]
        for s in open_in(walk, 24)
    }
    pairs = defaultdict(set)
    for row in inputs.reference:
        group = december[row["person_id"], row["establishment_id"]]
        pairs[group].add((row["reference_net_qar"], row["reference_basic_qar"]))
    ended = [s for s in walk.spells if s.last is not None and s.last >= 13]
    assert ended
    for spell in ended:
        key = (
            WINDOW[spell.last - 1],
            spell.row["establishment_id"],
            spell.row["person_id"],
        )
        got = (found[key]["net_salary"], found[key]["basic_salary"])
        assert got in pairs[spell.row["occupation_group"]]


def test_t5_a_hand_made_walk_gives_these_jobs_and_months(tmp_path):
    walk = hand_walk()
    mover, target, leaver, _again, late = (s.row for s in walk.spells)
    assert [tuple(job.values()) for job in walk_jobs(walk)] == [
        (*key, "0", "private")
        for key in (
            (
                mover["person_id"],
                mover["establishment_id"],
                "2024-01-01",
                "2024-02-29",
            ),
            (mover["person_id"], target["establishment_id"], "2024-03-01", ""),
            (
                leaver["person_id"],
                leaver["establishment_id"],
                "2024-01-01",
                "2024-01-31",
            ),
            (
                leaver["person_id"],
                leaver["establishment_id"],
                "2025-01-01",
                "2025-02-28",
            ),
            (late["person_id"], late["establishment_id"], "2025-06-01", ""),
        )
    ]
    # Two companies have nobody in December: each stands with its own last staff.
    assert last_staffed(walk) == {
        mover["establishment_id"]: [mover],
        leaver["establishment_id"]: [leaver],
    }
    assert write_pay(walk, inputs_for(walk), tmp_path).report.verdict == "pass"
    months = defaultdict(list)
    for month, company, who in sorted(paid(tmp_path)):
        months[who, company].append(month)
    assert dict(months) == {
        (mover["person_id"], mover["establishment_id"]): list(WINDOW[:2]),
        (mover["person_id"], target["establishment_id"]): list(WINDOW[2:]),
        (leaver["person_id"], leaver["establishment_id"]): [
            "2024-01",
            "2025-01",
            "2025-02",
        ],
        (late["person_id"], late["establishment_id"]): list(WINDOW[17:]),
    }


def test_t5_the_last_staff_is_that_of_the_last_month_with_staff():
    walk = hand_walk()
    mover, _target, leaver, again, late = walk.spells
    company = leaver.row["establishment_id"]
    second = replace(mover, row={**mover.row, "establishment_id": company})
    walk = replace(walk, spells=(second, leaver, again, late))
    # January 2024 has two people there, January and February 2025 have one.
    there = [s for s in open_in(walk, 1) if s.row["establishment_id"] == company]
    assert len(there) == 2
    assert last_staffed(walk) == {company: [leaver.row]}


def test_t6_the_pay_rests_on_the_reference_that_the_december_stock_built(tmp_path):
    """The real chain: stock, pay reference, month walk, jobs, pay."""
    pay = pay_fixture(tmp_path)
    reference = build_reference(**pay).reference
    december = read_december_stock(
        pay["stock_folder"], pay["register_keys"], input_record=pay["input_record"]
    )
    assert {(r["person_id"], r["establishment_id"]) for r in december.stock} == {
        (r["person_id"], r["establishment_id"]) for r in reference
    }
    again = tmp_path / "again"
    again.mkdir()
    register, *_rest, groups, _lineage = stock_inputs(again)
    names = identifier_mapping(register, "SYN-stock")
    companies = {}
    for row in register.rows:
        site, legal = names[row.source + ":" + row.key]
        companies[site] = CompanyMonths(legal, row.section, None, None, row.key)
    # One of four leaves in each month, so that the small stock has a past.
    walk = derive_spells(
        december, companies, rates("0.25", "0.25", "0"), groups, seed="SYN-stock"
    )
    assert any(spell.last is not None for spell in walk.spells)
    people = {spell.row["person_id"] for spell in walk.spells}
    inputs = inputs_for(
        walk,
        reference=reference,
        employers=pay["employers"],
        policy=replace(pay["policy"], job_excluded=dict.fromkeys(people, False)),
    )
    result = write_pay(walk, inputs, tmp_path / "months", groups=groups.keys)
    assert result.report.verdict == "pass", result.report.text()
    assert result.records == {
        month: len(open_in(walk, index)) for index, month in enumerate(WINDOW, 1)
    }
    found = paid(tmp_path / "months")
    for row in reference:
        record = found["2025-12", row["establishment_id"], row["person_id"]]
        kept = max(Decimal(row["reference_basic_qar"]), Decimal(1000))
        assert Decimal(record["basic_salary"]) == kept
        assert record["net_salary"] == row["reference_net_qar"]


def without(mapping, key):
    return {name: value for name, value in mapping.items() if name != key}


def other_sector(walk: SpellWalk, sector: str) -> SpellWalk:
    first, *rest = walk.spells
    row = {**first.row, "employer_sector": sector}
    return replace(walk, spells=(replace(first, row=row), *rest))


@pytest.mark.parametrize("sector", ["government", "domestic", "Private", ""])
def test_t7_a_job_outside_the_private_sector_is_never_paid(tmp_path, sector):
    walk = other_sector(hand_walk(), sector)
    inputs = inputs_for(walk)
    assert refusal_code(lambda: write_pay(walk, inputs, tmp_path)) == (
        "non_private_sector"
    )
    assert not list(tmp_path.iterdir())
    # It refuses when it is asked, before the first month is.
    assert refusal_code(lambda: walk_pay(walk, inputs, seed=PAY_SEED)) == (
        "non_private_sector"
    )


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("home", "WAGE_HOUSING_MISSING"),
        ("reference", "WAGE_REFERENCE_KEYS"),
        ("employer", "PAY_CELL_MAPPING"),
        ("company_month", "WAGE_COMPANY_MONTH"),
        ("month_missing", "WAGE_REGISTER_MONTHS"),
        ("month_order", "WAGE_REGISTER_MONTHS"),
        ("month_twice", "WAGE_REGISTER_MONTHS"),
    ],
)
def test_t8_a_missing_input_refuses_and_leaves_nothing(tmp_path, fault, code):
    walk = hand_walk()
    whole = inputs_for(walk)
    late = walk.spells[-1].row
    months = whole.register_months
    emptied = replace(
        months[-1],
        establishment_ids=months[-1].establishment_ids - {late["establishment_id"]},
    )
    change = {
        "home": {"housing": without(whole.housing, late["person_id"])},
        "reference": {
            "reference": tuple(
                r for r in whole.reference if r["person_id"] != late["person_id"]
            )
        },
        "employer": {
            "employers": tuple(
                e
                for e in whole.employers
                if e.establishment_id != late["establishment_id"]
            )
        },
        "company_month": {"register_months": (*months[:-1], emptied)},
        "month_missing": {"register_months": months[:-1]},
        "month_order": {"register_months": (months[1], months[0], *months[2:])},
        "month_twice": {"register_months": (months[0], months[0], *months[2:])},
    }[fault]
    inputs = replace(whole, **change)
    assert refusal_code(lambda: write_pay(walk, inputs, tmp_path)) == code
    assert tmp_path.is_dir()
    assert not list(tmp_path.iterdir())
    if code == "WAGE_REGISTER_MONTHS":
        # It refuses when it is asked, before the first month is.
        assert refusal_code(lambda: walk_pay(walk, inputs, seed=PAY_SEED)) == code
    # The corrected input goes through at the same place.
    assert write_pay(walk, whole, tmp_path).report.verdict == "pass"


def test_t9_the_order_of_the_spells_changes_no_byte(tmp_path):
    december, companies = world(60)
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    inputs = inputs_for(walk)
    turned = replace(walk, spells=tuple(reversed(walk.spells)))
    folders = []
    for name, given_walk in (("one", walk), ("two", turned)):
        root = tmp_path / name
        root.mkdir()
        assert write_pay(given_walk, inputs, root).report.verdict == "pass"
        folders.append({p.name: p.read_bytes() for p in (root / "pay").iterdir()})
    assert folders[0] == folders[1]


@settings(max_examples=8, deadline=None)
@given(size=st.integers(20, 120), seed=st.integers(0, 10**6))
def test_t10_drawn_walks_are_paid_job_by_job(tmp_path_factory, size, seed):
    name = f"SYN-drawn-{seed}"
    december, companies = world(size, seed=name)
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=name)
    for month, rows in enumerate(walk_pay(walk, inputs_for(walk), seed=PAY_SEED), 1):
        assert {(r.establishment_id, r.person_id) for r in rows} == {
            (s.row["establishment_id"], s.row["person_id"])
            for s in open_in(walk, month)
        }
        assert len(rows) == len(open_in(walk, month))
        for row in rows:
            assert row.salary_month == WINDOW[month - 1]
            assert Decimal(row.pay.basic_salary) >= 1000
            assert row.pay.working_days == int(month_end(row.salary_month)[-2:])
