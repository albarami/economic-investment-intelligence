"""Invented wage rows of one month, checked before they leave."""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from typing import NoReturn

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage.spells import covers_month
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages.coverage import (
    CoveragePolicy,
    Employer,
    classify_coverage,
)
from eii_custodian.worldgen.wages.parts import MonthPay, WageRates, month_pay
from eii_custodian.worldgen.wages.spell_levels import (
    LEVEL_CONTEXT,
    LevelRates,
    SpellLevel,
    year_basic,
)

HOUSING_EMPLOYER = "labour_accommodation"
HOUSING_CLASSES = frozenset(
    {HOUSING_EMPLOYER, "family_housing", "institution", "unknown"}
)
COVERED = "covered_private"
PRIVATE = "private"
HOUSING_MISSING = "WAGE_HOUSING_MISSING"
OCCUPATION_MISSING = "WAGE_OCCUPATION_MISSING"
LEVEL_UNAVAILABLE = "WAGE_LEVEL_UNAVAILABLE"
MONTH_REPEATED = "WAGE_MONTH_REPEATED"
MONTH_OUTSIDE = "WAGE_MONTH_OUTSIDE_SPELL"
MONTH_MISSING = "WAGE_MONTH_MISSING"
COMPANY_MONTH = "WAGE_COMPANY_MONTH"
PAY_IDENTITY = "PAY_IDENTITY"
PAY_FLOOR = "PAY_FLOOR"
SECTOR_REFUSAL = "non_private_sector"


@dataclass(frozen=True, repr=False)
class MonthRecord:
    """One establishment, person and month, with that month's pay."""

    establishment_id: str
    person_id: str
    salary_month: str
    pay: MonthPay


def month_records(
    seed: str,
    month: str,
    jobs: Sequence[Mapping[str, str]],
    levels: Mapping[tuple[str, str, str], SpellLevel],
    housing: Mapping[str, str],
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
    register_month: RegisterMonth,
    rates: WageRates,
    level_rates: LevelRates,
) -> tuple[MonthRecord, ...]:
    """One record for each open and covered job of the month, then checked."""
    with localcontext(LEVEL_CONTEXT):
        records = _build_records(
            seed, month, jobs, levels, housing, employers, policy, rates, level_rates
        )
        check_month(
            records, month, jobs, housing, employers, policy, register_month, rates
        )
        return records


def check_month(
    records: Sequence[MonthRecord],
    month: str,
    jobs: Sequence[Mapping[str, str]],
    housing: Mapping[str, str],
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
    register_month: RegisterMonth,
    rates: WageRates,
) -> None:
    """Refuse a finished month whose rows do not match the jobs and the floors."""
    with localcontext(LEVEL_CONTEXT):
        _check_month(
            records, month, jobs, housing, employers, policy, register_month, rates
        )


def _refuse(code: str) -> NoReturn:
    raise WorldRefusal(code) from None


def _end(job: Mapping[str, str]) -> str | None:
    value = job.get("end", "")
    return value or None


def _open_jobs(
    jobs: Sequence[Mapping[str, str]], month: str
) -> list[Mapping[str, str]]:
    return [job for job in jobs if covers_month(job["start"], _end(job), month)]


def _year(month: str) -> int:
    year_text, _month_text = month.split("-")
    return int(year_text)


def _working_days(start: str, end: str | None, month: str) -> int:
    year_text, month_text = month.split("-")
    year = int(year_text)
    month_num = int(month_text)
    first = date(year, month_num, 1)
    last = date(year, month_num, monthrange(year, month_num)[1])
    begin = date.fromisoformat(start)
    if begin < first:
        begin = first
    stop = last if end is None else date.fromisoformat(end)
    if stop > last:
        stop = last
    return (stop - begin).days + 1


def _covered_keys(
    open_jobs: Sequence[Mapping[str, str]],
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
) -> set[tuple[str, str]]:
    classified = classify_coverage(open_jobs, employers, policy)
    return {
        (row["person_id"], row["establishment_id"])
        for row in classified
        if row["coverage_class"] == COVERED
    }


def _require_sector(jobs: Sequence[Mapping[str, str]]) -> None:
    for job in jobs:
        if job["employer_sector"] != PRIVATE:
            _refuse(SECTOR_REFUSAL)


def _build_records(
    seed: str,
    month: str,
    jobs: Sequence[Mapping[str, str]],
    levels: Mapping[tuple[str, str, str], SpellLevel],
    housing: Mapping[str, str],
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
    rates: WageRates,
    level_rates: LevelRates,
) -> tuple[MonthRecord, ...]:
    open_jobs = _open_jobs(jobs, month)
    covered = _covered_keys(open_jobs, employers, policy)
    year = _year(month)
    seen: set[tuple[str, str]] = set()
    built: list[MonthRecord] = []
    for job in open_jobs:
        key = (job["person_id"], job["establishment_id"])
        if key not in covered:
            continue
        if key in seen:
            _refuse(MONTH_REPEATED)
        seen.add(key)
        group = job.get("occupation_group", "")
        if not group:
            _refuse(OCCUPATION_MISSING)
        klass = housing.get(job["person_id"])
        if klass not in HOUSING_CLASSES:
            _refuse(HOUSING_MISSING)
        level = levels.get((job["person_id"], job["establishment_id"], job["start"]))
        if level is None:
            _refuse(LEVEL_UNAVAILABLE)
        basic = year_basic(level.basic, year, rates, level_rates)
        net = level.net - (level.basic - basic)
        pay = month_pay(
            seed,
            job["establishment_id"],
            job["person_id"],
            month,
            net,
            basic,
            klass,
            _working_days(job["start"], _end(job), month),
            rates,
        )
        built.append(
            MonthRecord(
                establishment_id=job["establishment_id"],
                person_id=job["person_id"],
                salary_month=month,
                pay=pay,
            )
        )
    built.sort(key=lambda row: (row.establishment_id, row.person_id))
    return tuple(built)


def _check_month(
    records: Sequence[MonthRecord],
    month: str,
    jobs: Sequence[Mapping[str, str]],
    housing: Mapping[str, str],
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
    register_month: RegisterMonth,
    rates: WageRates,
) -> None:
    if register_month.month != month:
        _refuse(COMPANY_MONTH)
    open_jobs = _open_jobs(jobs, month)
    _require_sector(open_jobs)
    covered = _covered_keys(open_jobs, employers, policy)
    open_keys = {(job["person_id"], job["establishment_id"]) for job in open_jobs}
    seen: set[tuple[str, str]] = set()
    for record in records:
        key = (record.person_id, record.establishment_id)
        if record.salary_month != month or key not in open_keys:
            _refuse(MONTH_OUTSIDE)
        if key not in covered:
            _refuse(MONTH_OUTSIDE)
        if record.establishment_id not in register_month.establishment_ids:
            _refuse(COMPANY_MONTH)
        if key in seen:
            _refuse(MONTH_REPEATED)
        seen.add(key)
        klass = housing.get(record.person_id)
        if klass not in HOUSING_CLASSES:
            _refuse(HOUSING_MISSING)
        _check_pay(record.pay, klass, rates)
    for key in covered:
        if key not in seen:
            _refuse(MONTH_MISSING)


def check_net_pay(
    basic: Decimal, extra: Decimal, deductions: Decimal, net: Decimal
) -> None:
    """Check the exact amounts in QAR for one job and month."""
    if net != basic + extra - deductions:
        _refuse(PAY_IDENTITY)


def _check_pay(pay: MonthPay, housing: str, rates: WageRates) -> None:
    basic = Decimal(pay.basic_salary)
    extra = Decimal(pay.extra_income)
    deductions = Decimal(pay.deductions)
    net = Decimal(pay.net_salary)
    overtime = Decimal(pay.overtime_allowance)
    standing = Decimal(pay.standing_allowance)
    check_net_pay(basic, extra, deductions, net)
    if extra != standing + overtime:
        _refuse(PAY_IDENTITY)
    if basic < rates.minimum:
        _refuse(PAY_FLOOR)
    if housing == HOUSING_EMPLOYER:
        return
    floor = rates.minimum_housing_allowance + rates.minimum_food_allowance
    if standing < floor:
        _refuse(PAY_FLOOR)
    if (
        pay.housing_allowance is None
        or Decimal(pay.housing_allowance) < rates.minimum_housing_allowance
    ):
        _refuse(PAY_FLOOR)
    if (
        pay.food_allowance is None
        or Decimal(pay.food_allowance) < rates.minimum_food_allowance
    ):
        _refuse(PAY_FLOOR)
