"""W5: invented wage rows of one month, checked before they leave (plan rows 23 to 30)."""

from __future__ import annotations

from dataclasses import replace
from decimal import (
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    localcontext,
)
from fractions import Fraction

import pytest

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage.spells import covers_month
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.months import MonthRecord, check_month, month_records
from eii_custodian.worldgen.wages.parts import MonthPay, WageRates
from eii_custodian.worldgen.wages.spell_levels import LevelRates, SpellLevel

SEED = "SYN-wage-w5"
MONTHS = ("2024-02", "2024-06", "2024-12", "2025-01", "2025-12")
MONTH_FEB = "2024-02"
MONTH_JUN = "2024-06"
MONTH_DEC24 = "2024-12"
MONTH_JAN25 = "2025-01"
MONTH_DEC25 = "2025-12"
FIRST_YEAR = 2024
STOCK_YEAR = 2025
MINIMUM = Decimal("1000.00")
HOUSING_MIN = Decimal("500.00")
FOOD_MIN = Decimal("300.00")
SHARE_ZERO = Fraction(0)
SHARE_ONE = Fraction(1)
DRIFT = Fraction(1, 100)
SIGMA_ZERO = Decimal("0")
HOUSING_OWN = "family_housing"
HOUSING_EMPLOYER = "labour_accommodation"
HOUSING_UNKNOWN = "unknown"
HOUSING_INSTITUTION = "institution"
GROUP = "7"
SECTION = "SYN-SEC"
ACTIVITY = "SYN-ACT-A"
SECTOR_PRIVATE = "private"
SECTOR_MIXED = "mixed"
REASON = "01"
ZERO = "0.00"

EMP_A = "SYN-E-W5A"
EMP_B = "SYN-E-W5B"
EMP_C = "SYN-E-W5C"
EMP_D = "SYN-E-W5D"
EMPLOYERS = (
    Employer(EMP_A, ACTIVITY, SECTION),
    Employer(EMP_B, ACTIVITY, SECTION),
    Employer(EMP_C, ACTIVITY, SECTION),
    Employer(EMP_D, ACTIVITY, SECTION),
)

P_STAY = "SYN-P-W5STAY"
P_JOIN = "SYN-P-W5JOIN"
P_LEAVE = "SYN-P-W5LEAV"
P_MOVE = "SYN-P-W5MOVE"
P_HEAP = "SYN-P-W5HEAP"
P_ZERO = "SYN-P-W5ZERO"
P_FEB = "SYN-P-W5FEB0"
P_START = "SYN-P-W5STRT"
P_END = "SYN-P-W5END0"
P_MID = "SYN-P-W5MID0"
PERSONS = (
    P_STAY,
    P_JOIN,
    P_LEAVE,
    P_MOVE,
    P_HEAP,
    P_ZERO,
    P_FEB,
    P_START,
    P_END,
    P_MID,
)

# Table 3.4 literals, drift 1 percent.
FLAT_NET = "3000.00"
FLAT_BASIC_2025 = "2400.00"
FLAT_BASIC_2024 = "2376.24"
FLAT_NET_2024 = "2976.24"
FLAT_ALLOW = "800.00"
FLAT_DED = "200.00"
HEAP_NET = "1450.00"
HEAP_BASIC = "1000.00"
HEAP_ALLOW = "450.00"
ZERO_NET = "1900.00"
ZERO_BASIC_2025 = "1050.00"
ZERO_BASIC_2024 = "1039.60"
ZERO_ALLOW = "850.00"
ZERO_NET_2024 = "1889.60"
PLAIN_NET = "2800.00"
PLAIN_BASIC = "2400.00"
PLAIN_BASIC_2024 = "2376.24"
PLAIN_NET_2024 = "2776.24"
PLAIN_ALLOW = "800.00"
PLAIN_DED = "400.00"


def invented_wage_rates(
    *,
    overtime_incidence: Fraction = SHARE_ZERO,
    deduction_incidence: Fraction = SHARE_ZERO,
    zero_pay_rate: Fraction = SHARE_ZERO,
) -> WageRates:
    return WageRates(
        minimum=MINIMUM,
        minimum_housing_allowance=HOUSING_MIN,
        minimum_food_allowance=FOOD_MIN,
        allowance_ratio=Fraction(35, 100),
        overtime_incidence=overtime_incidence,
        overtime_share_of_basic=Fraction(10, 100),
        deduction_incidence=deduction_incidence,
        deduction_share_of_basic=Fraction(5, 100),
        deduction_reason_code=REASON,
        overtime_monthly_hours=Decimal("200"),
        overtime_premium=Decimal("2"),
        zero_pay_rate=zero_pay_rate,
    )


def invented_level_rates() -> LevelRates:
    return LevelRates(
        employer_effect_sigma=SIGMA_ZERO,
        flat_scale_share=SHARE_ZERO,
        heap_at_minimum=SHARE_ZERO,
        nominal_drift=DRIFT,
    )


def job_row(
    person: str,
    establishment: str,
    *,
    start: str,
    end: str = "",
    group: str = GROUP,
    sector: str = SECTOR_PRIVATE,
) -> dict[str, str]:
    return {
        "person_id": person,
        "establishment_id": establishment,
        "start": start,
        "end": end,
        "occupation_group": group,
        "employer_sector": sector,
    }


def level_of(
    person: str, establishment: str, start: str, net: str, basic: str
) -> SpellLevel:
    return SpellLevel(
        person_id=person,
        establishment_id=establishment,
        spell_start=start,
        net=Decimal(net),
        basic=Decimal(basic),
    )


def jobs() -> list[dict[str, str]]:
    return [
        job_row(P_STAY, EMP_A, start="2024-01-01"),
        job_row(P_JOIN, EMP_A, start="2025-01-10"),
        job_row(P_LEAVE, EMP_B, start="2024-01-01", end="2024-12-10"),
        job_row(P_MOVE, EMP_A, start="2024-01-01", end="2024-12-31"),
        job_row(P_MOVE, EMP_B, start="2025-01-01"),
        job_row(P_HEAP, EMP_C, start="2024-01-01"),
        job_row(P_ZERO, EMP_C, start="2024-01-01"),
        job_row(P_FEB, EMP_D, start="2024-02-01", end="2024-02-29"),
        job_row(P_START, EMP_D, start="2024-06-10", end="2024-06-30"),
        job_row(P_END, EMP_D, start="2024-06-01", end="2024-06-10"),
        job_row(P_MID, EMP_B, start="2024-06-10", end="2024-06-20"),
    ]


def levels() -> dict[tuple[str, str, str], SpellLevel]:
    rows = (
        level_of(P_STAY, EMP_A, "2024-01-01", FLAT_NET, FLAT_BASIC_2025),
        level_of(P_JOIN, EMP_A, "2025-01-10", PLAIN_NET, PLAIN_BASIC),
        level_of(P_LEAVE, EMP_B, "2024-01-01", PLAIN_NET, PLAIN_BASIC),
        level_of(P_MOVE, EMP_A, "2024-01-01", PLAIN_NET, PLAIN_BASIC),
        level_of(P_MOVE, EMP_B, "2025-01-01", PLAIN_NET, PLAIN_BASIC),
        level_of(P_HEAP, EMP_C, "2024-01-01", HEAP_NET, HEAP_BASIC),
        level_of(P_ZERO, EMP_C, "2024-01-01", ZERO_NET, ZERO_BASIC_2025),
        level_of(P_FEB, EMP_D, "2024-02-01", PLAIN_NET, PLAIN_BASIC),
        level_of(P_START, EMP_D, "2024-06-10", PLAIN_NET, PLAIN_BASIC),
        level_of(P_END, EMP_D, "2024-06-01", PLAIN_NET, PLAIN_BASIC),
        level_of(P_MID, EMP_B, "2024-06-10", PLAIN_NET, PLAIN_BASIC),
    )
    return {(row.person_id, row.establishment_id, row.spell_start): row for row in rows}


def housing() -> dict[str, str]:
    return {
        P_STAY: HOUSING_OWN,
        P_JOIN: HOUSING_OWN,
        P_LEAVE: HOUSING_INSTITUTION,
        P_MOVE: HOUSING_OWN,
        P_HEAP: HOUSING_EMPLOYER,
        P_ZERO: HOUSING_OWN,
        P_FEB: HOUSING_UNKNOWN,
        P_START: HOUSING_OWN,
        P_END: HOUSING_OWN,
        P_MID: HOUSING_OWN,
    }


def policy_of(
    persons: tuple[str, ...] = PERSONS,
    *,
    excluded: frozenset[str] = frozenset(),
) -> CoveragePolicy:
    return CoveragePolicy(
        reviewed=True,
        activity_excluded={SECTION: False},
        job_excluded={person: person in excluded for person in persons},
    )


def register_of(
    month: str, establishments: tuple[str, ...] | None = None
) -> RegisterMonth:
    ids = establishments if establishments is not None else (EMP_A, EMP_B, EMP_C, EMP_D)
    return RegisterMonth(month=month, establishment_ids=frozenset(ids))


def run(
    month: str,
    *,
    job_rows: list[dict[str, str]] | None = None,
    level_map: dict[tuple[str, str, str], SpellLevel] | None = None,
    classes: dict[str, str] | None = None,
    employers: tuple[Employer, ...] = EMPLOYERS,
    policy: CoveragePolicy | None = None,
    register: RegisterMonth | None = None,
    rates: WageRates | None = None,
    seed: str = SEED,
) -> tuple[MonthRecord, ...]:
    chosen_jobs = job_rows if job_rows is not None else jobs()
    chosen_policy = policy if policy is not None else policy_of()
    return month_records(
        seed,
        month,
        chosen_jobs,
        level_map if level_map is not None else levels(),
        classes if classes is not None else housing(),
        employers,
        chosen_policy,
        register if register is not None else register_of(month),
        rates if rates is not None else invented_wage_rates(),
        invented_level_rates(),
    )


def check(
    records: tuple[MonthRecord, ...] | list[MonthRecord],
    month: str,
    *,
    job_rows: list[dict[str, str]] | None = None,
    classes: dict[str, str] | None = None,
    employers: tuple[Employer, ...] = EMPLOYERS,
    policy: CoveragePolicy | None = None,
    register: RegisterMonth | None = None,
    rates: WageRates | None = None,
) -> None:
    check_month(
        records,
        month,
        job_rows if job_rows is not None else jobs(),
        classes if classes is not None else housing(),
        employers,
        policy if policy is not None else policy_of(),
        register if register is not None else register_of(month),
        rates if rates is not None else invented_wage_rates(),
    )


def by_person(rows: tuple[MonthRecord, ...]) -> dict[str, MonthRecord]:
    return {row.person_id: row for row in rows}


def pay_of(
    *,
    basic: str = FLAT_BASIC_2025,
    extra: str = FLAT_ALLOW,
    overtime: str = ZERO,
    deductions: str = FLAT_DED,
    net: str = FLAT_NET,
    standing_allowance: str = FLAT_ALLOW,
    standing_deduction: str = FLAT_DED,
    housing_allowance: str | None = "500.00",
    food_allowance: str | None = "300.00",
    working_days: int = 31,
) -> MonthPay:
    return MonthPay(
        basic_salary=basic,
        extra_income=extra,
        overtime_allowance=overtime,
        extra_hours=ZERO,
        deductions=deductions,
        deduction_reason_code=REASON if deductions != ZERO else None,
        net_salary=net,
        payment_type="normal",
        housing_allowance=housing_allowance,
        food_allowance=food_allowance,
        transport_allowance=None,
        working_days=working_days,
        standing_allowance=standing_allowance,
        standing_deduction=standing_deduction,
    )


def record_of(
    person: str,
    establishment: str,
    month: str,
    pay: MonthPay | None = None,
) -> MonthRecord:
    return MonthRecord(
        establishment_id=establishment,
        person_id=person,
        salary_month=month,
        pay=pay if pay is not None else pay_of(),
    )


def hand_pay_for(person: str, month: str, days: int) -> MonthPay:
    year = int(month.split("-")[0])
    if person == P_STAY:
        if year == FIRST_YEAR:
            return pay_of(
                basic=FLAT_BASIC_2024,
                extra=FLAT_ALLOW,
                deductions=FLAT_DED,
                net=FLAT_NET_2024,
                standing_allowance=FLAT_ALLOW,
                standing_deduction=FLAT_DED,
                working_days=days,
            )
        return pay_of(working_days=days)
    if person == P_HEAP:
        return pay_of(
            basic=HEAP_BASIC,
            extra=HEAP_ALLOW,
            deductions=ZERO,
            net=HEAP_NET,
            standing_allowance=HEAP_ALLOW,
            standing_deduction=ZERO,
            housing_allowance=None,
            food_allowance=None,
            working_days=days,
        )
    if person == P_ZERO:
        basic = ZERO_BASIC_2024 if year == FIRST_YEAR else ZERO_BASIC_2025
        net = ZERO_NET_2024 if year == FIRST_YEAR else ZERO_NET
        return pay_of(
            basic=basic,
            extra=ZERO_ALLOW,
            deductions=ZERO,
            net=net,
            standing_allowance=ZERO_ALLOW,
            standing_deduction=ZERO,
            working_days=days,
        )
    basic = PLAIN_BASIC_2024 if year == FIRST_YEAR else PLAIN_BASIC
    net = PLAIN_NET_2024 if year == FIRST_YEAR else PLAIN_NET
    housing_person = housing()[person]
    own = housing_person != HOUSING_EMPLOYER
    return pay_of(
        basic=basic,
        extra=PLAIN_ALLOW,
        deductions=PLAIN_DED,
        net=net,
        standing_allowance=PLAIN_ALLOW,
        standing_deduction=PLAIN_DED,
        housing_allowance="500.00" if own else None,
        food_allowance="300.00" if own else None,
        working_days=days,
    )


def hand_records(month: str) -> list[MonthRecord]:
    rows: list[MonthRecord] = []
    for job in jobs():
        end = job["end"] or None
        if not covers_month(job["start"], end, month):
            continue
        rows.append(
            record_of(
                job["person_id"],
                job["establishment_id"],
                month,
                hand_pay_for(job["person_id"], month, 31),
            )
        )
    rows.sort(key=lambda row: (row.establishment_id, row.person_id))
    return rows


def finished(month: str) -> tuple[MonthRecord, ...]:
    return run(month)


def test_one_record_per_open_month() -> None:
    job_rows = jobs()
    for month in MONTHS:
        records = run(month)
        open_keys = {
            (job["establishment_id"], job["person_id"])
            for job in job_rows
            if covers_month(job["start"], job["end"] or None, month)
        }
        got_keys = {(row.establishment_id, row.person_id) for row in records}
        assert got_keys == open_keys
        assert len(records) == len(got_keys)
        for job in job_rows:
            expected = covers_month(job["start"], job["end"] or None, month)
            present = any(
                row.person_id == job["person_id"]
                and row.establishment_id == job["establishment_id"]
                for row in records
            )
            assert present is expected
    mover_months = []
    for month in MONTHS:
        mover = [row for row in run(month) if row.person_id == P_MOVE]
        mover_months.append(tuple(sorted(row.establishment_id for row in mover)))
    assert mover_months[0] == (EMP_A,)
    assert mover_months[2] == (EMP_A,)
    assert mover_months[3] == (EMP_B,)
    assert mover_months[4] == (EMP_B,)
    assert all(len(item) == 1 for item in mover_months)
    stay_2024 = by_person(run(MONTH_DEC24))[P_STAY]
    stay_2025 = by_person(run(MONTH_JAN25))[P_STAY]
    assert stay_2024.pay.standing_allowance == stay_2025.pay.standing_allowance
    assert stay_2024.pay.standing_deduction == stay_2025.pay.standing_deduction


def test_month_outside_spell_fails() -> None:
    month = MONTH_DEC25
    records = hand_records(month)
    planted = record_of(P_JOIN, EMP_A, MONTH_FEB)
    with pytest.raises(WorldRefusal, match=r"^WAGE_MONTH_OUTSIDE_SPELL$"):
        check([*records, planted], month)
    closed = record_of(P_FEB, EMP_D, month)
    with pytest.raises(WorldRefusal, match=r"^WAGE_MONTH_OUTSIDE_SPELL$"):
        check([*records, closed], month)


def test_missing_month_fails() -> None:
    month = MONTH_DEC25
    records = [row for row in hand_records(month) if row.person_id != P_STAY]
    with pytest.raises(WorldRefusal, match=r"^WAGE_MONTH_MISSING$"):
        check(records, month)


@pytest.mark.parametrize("sector", [SECTOR_MIXED, "other"])
def test_other_sector_fails(sector: str) -> None:
    month = MONTH_DEC25
    job_rows = jobs()
    job_rows[0] = job_row(P_STAY, EMP_A, start="2024-01-01", sector=sector)
    with pytest.raises(WorldRefusal, match=r"^non_private_sector$"):
        run(month, job_rows=job_rows)
    records = hand_records(month)
    with pytest.raises(WorldRefusal, match=r"^non_private_sector$"):
        check(records, month, job_rows=job_rows)


def test_coverage_policy() -> None:
    month = MONTH_DEC25
    with pytest.raises(WorldRefusal, match=r"^COVERAGE_POLICY_MISSING$"):
        month_records(
            SEED,
            month,
            jobs(),
            levels(),
            housing(),
            EMPLOYERS,
            None,
            register_of(month),
            invented_wage_rates(),
            invented_level_rates(),
        )
    unresolved = CoveragePolicy(
        reviewed=True,
        activity_excluded={SECTION: False},
        job_excluded={person: False for person in PERSONS if person != P_STAY},
    )
    with pytest.raises(WorldRefusal, match=r"^COVERAGE_JOB_UNRESOLVED$"):
        run(month, policy=unresolved)
    excluded = policy_of(excluded=frozenset({P_STAY}))
    records = run(month, policy=excluded)
    assert records
    assert all(row.person_id != P_STAY for row in records)
    planted = [row for row in hand_records(month) if row.person_id != P_STAY]
    planted.append(record_of(P_STAY, EMP_A, month))
    with pytest.raises(WorldRefusal, match=r"^WAGE_MONTH_OUTSIDE_SPELL$"):
        check(planted, month, policy=excluded)


def test_company_months() -> None:
    month = MONTH_DEC25
    records = hand_records(month)
    missing_est = register_of(month, (EMP_A, EMP_B, EMP_D))
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        check(records, month, register=missing_est)
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        run(month, register=missing_est)


def register_between(month: str, first: str, last: str) -> RegisterMonth:
    """The register of a month: company A stands in it from FIRST to LAST alone."""
    others = (EMP_B, EMP_C, EMP_D)
    return register_of(month, (EMP_A, *others) if first <= month <= last else others)


def test_wage_before_the_registration_month_fails() -> None:
    """SYN-72: a company registered in June 2024 has a wage then, none in May."""
    first, before, end = "2024-06", "2024-05", "2025-12"
    paid = run(first, register=register_between(first, first, end))
    assert EMP_A in {row.establishment_id for row in paid}
    register = register_between(before, first, end)
    planted = run(before)
    assert EMP_A in {row.establishment_id for row in planted}
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        check(planted, before, register=register)
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        run(before, register=register)


def test_wage_after_the_cancellation_month_fails() -> None:
    """SYN-72: a company cancelled in June 2025 has a wage then, none in July."""
    start, last, after = "2024-01", "2025-06", "2025-07"
    paid = run(last, register=register_between(last, start, last))
    assert EMP_A in {row.establishment_id for row in paid}
    register = register_between(after, start, last)
    planted = run(after)
    assert EMP_A in {row.establishment_id for row in planted}
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        check(planted, after, register=register)
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        run(after, register=register)


def test_missing_class_or_group_refuses() -> None:
    month = MONTH_DEC25
    classes = housing()
    del classes[P_STAY]
    with pytest.raises(WorldRefusal, match=r"^WAGE_HOUSING_MISSING$"):
        run(month, classes=classes)
    job_rows = jobs()
    job_rows[0] = job_row(P_STAY, EMP_A, start="2024-01-01", group="")
    with pytest.raises(WorldRefusal, match=r"^WAGE_OCCUPATION_MISSING$"):
        run(month, job_rows=job_rows)


def test_finished_row_check() -> None:
    month = MONTH_JAN25
    records = hand_records(month)
    stay = by_person(tuple(records))[P_STAY]
    bad_net = replace(stay, pay=replace(stay.pay, net_salary="2999.99"))
    planted_net = [bad_net if row.person_id == P_STAY else row for row in records]
    with pytest.raises(WorldRefusal, match=r"^PAY_IDENTITY$"):
        check(planted_net, month)
    bad_extra = replace(
        stay,
        pay=replace(
            stay.pay,
            extra_income="800.01",
            net_salary="3000.01",
        ),
    )
    planted_extra = [bad_extra if row.person_id == P_STAY else row for row in records]
    with pytest.raises(WorldRefusal, match=r"^PAY_IDENTITY$"):
        check(planted_extra, month)
    bad_basic = replace(
        stay,
        pay=replace(stay.pay, basic_salary="999.99", net_salary="1599.99"),
    )
    planted_basic = [bad_basic if row.person_id == P_STAY else row for row in records]
    with pytest.raises(WorldRefusal, match=r"^PAY_FLOOR$"):
        check(planted_basic, month)
    bad_allow = replace(
        stay,
        pay=replace(
            stay.pay,
            standing_allowance="799.99",
            extra_income="799.99",
            deductions="199.99",
            standing_deduction="199.99",
        ),
    )
    planted_allow = [bad_allow if row.person_id == P_STAY else row for row in records]
    with pytest.raises(WorldRefusal, match=r"^PAY_FLOOR$"):
        check(planted_allow, month)
    bad_housing = replace(stay, pay=replace(stay.pay, housing_allowance="499.99"))
    planted_housing = [
        bad_housing if row.person_id == P_STAY else row for row in records
    ]
    with pytest.raises(WorldRefusal, match=r"^PAY_FLOOR$"):
        check(planted_housing, month)
    bad_food = replace(stay, pay=replace(stay.pay, food_allowance="299.99"))
    planted_food = [bad_food if row.person_id == P_STAY else row for row in records]
    with pytest.raises(WorldRefusal, match=r"^PAY_FLOOR$"):
        check(planted_food, month)


def test_net_follows_the_basic_of_2024() -> None:
    earlier = by_person(run(MONTH_DEC24))
    later = by_person(run(MONTH_JAN25))
    assert P_STAY in earlier
    assert P_STAY in later
    stay_24 = earlier[P_STAY].pay
    stay_25 = later[P_STAY].pay
    assert stay_24.basic_salary == FLAT_BASIC_2024
    assert stay_24.standing_allowance == FLAT_ALLOW
    assert stay_24.standing_deduction == FLAT_DED
    assert stay_24.net_salary == FLAT_NET_2024
    assert stay_25.basic_salary == FLAT_BASIC_2025
    assert stay_25.standing_allowance == FLAT_ALLOW
    assert stay_25.standing_deduction == FLAT_DED
    assert stay_25.net_salary == FLAT_NET
    heap_24 = earlier[P_HEAP].pay
    heap_25 = later[P_HEAP].pay
    assert heap_24.basic_salary == HEAP_BASIC
    assert heap_24.standing_allowance == HEAP_ALLOW
    assert heap_24.standing_deduction == ZERO
    assert heap_24.net_salary == HEAP_NET
    assert heap_25.basic_salary == HEAP_BASIC
    assert heap_25.standing_allowance == HEAP_ALLOW
    assert heap_25.net_salary == HEAP_NET
    zero_24 = earlier[P_ZERO].pay
    zero_25 = later[P_ZERO].pay
    assert zero_24.basic_salary == ZERO_BASIC_2024
    assert zero_24.standing_allowance == ZERO_ALLOW
    assert zero_24.standing_deduction == ZERO
    assert zero_24.net_salary == ZERO_NET_2024
    assert zero_25.basic_salary == ZERO_BASIC_2025
    assert zero_25.standing_allowance == ZERO_ALLOW
    assert zero_25.net_salary == ZERO_NET
    assert stay_24.standing_allowance == stay_25.standing_allowance
    assert stay_24.standing_deduction == stay_25.standing_deduction
    assert heap_24.standing_allowance == heap_25.standing_allowance
    assert heap_24.standing_deduction == heap_25.standing_deduction
    assert zero_24.standing_allowance == zero_25.standing_allowance
    assert zero_24.standing_deduction == zero_25.standing_deduction


def test_working_days_count_the_spell() -> None:
    feb = by_person(run(MONTH_FEB))
    assert P_FEB in feb
    assert P_STAY in feb
    assert feb[P_FEB].pay.working_days == 29
    june = by_person(run(MONTH_JUN))
    assert P_START in june
    assert P_END in june
    assert P_MID in june
    assert june[P_START].pay.working_days == 21
    assert june[P_END].pay.working_days == 10
    assert june[P_MID].pay.working_days == 11
    assert feb[P_STAY].pay.working_days == 29


def test_second_spell_in_a_month_refuses() -> None:
    month = MONTH_DEC25
    job_rows = jobs()
    job_rows.append(job_row(P_STAY, EMP_A, start="2025-06-01"))
    level_map = levels()
    extra = level_of(P_STAY, EMP_A, "2025-06-01", PLAIN_NET, PLAIN_BASIC)
    level_map[(P_STAY, EMP_A, "2025-06-01")] = extra
    with pytest.raises(WorldRefusal, match=r"^WAGE_MONTH_REPEATED$"):
        run(month, job_rows=job_rows, level_map=level_map)
    two_employers = jobs()
    two_employers.append(job_row(P_STAY, EMP_B, start="2025-06-01"))
    two_levels = levels()
    two_levels[(P_STAY, EMP_B, "2025-06-01")] = level_of(
        P_STAY, EMP_B, "2025-06-01", PLAIN_NET, PLAIN_BASIC
    )
    records = run(month, job_rows=two_employers, level_map=two_levels)
    stay_rows = [row for row in records if row.person_id == P_STAY]
    assert {row.establishment_id for row in stay_rows} == {EMP_A, EMP_B}
    finished_rows = hand_records(month)
    with pytest.raises(WorldRefusal, match=r"^WAGE_MONTH_REPEATED$"):
        check([*finished_rows, finished_rows[0]], month)


def test_unknown_housing_class_refuses() -> None:
    month = MONTH_DEC25
    classes = housing()
    classes[P_STAY] = "SYN-NOT-A-CLASS"
    with pytest.raises(WorldRefusal, match=r"^WAGE_HOUSING_MISSING$"):
        run(month, classes=classes)


def test_missing_level_refuses() -> None:
    month = MONTH_DEC25
    level_map = levels()
    del level_map[(P_STAY, EMP_A, "2024-01-01")]
    with pytest.raises(WorldRefusal, match=r"^WAGE_LEVEL_UNAVAILABLE$"):
        run(month, level_map=level_map)


def test_other_register_month_refuses() -> None:
    month = MONTH_DEC25
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        run(month, register=register_of(MONTH_JAN25))
    records = hand_records(month)
    with pytest.raises(WorldRefusal, match=r"^WAGE_COMPANY_MONTH$"):
        check(records, month, register=register_of(MONTH_JAN25))


@pytest.mark.parametrize("precision", [3, 6, 60])
@pytest.mark.parametrize("rounding", [ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_CEILING])
def test_the_caller_context_moves_no_cent(precision: int, rounding: str) -> None:
    rates = invented_wage_rates(
        overtime_incidence=SHARE_ONE, deduction_incidence=SHARE_ONE
    )
    expected = run(MONTH_DEC25, rates=rates)
    with localcontext(Context(prec=precision, rounding=rounding)):
        assert run(MONTH_DEC25, rates=rates) == expected
    assert expected
    drawn = [row for row in expected if row.pay.overtime_allowance != ZERO]
    assert drawn


def test_order_does_not_matter() -> None:
    month = MONTH_DEC25
    first = run(month)
    assert first
    shuffled_jobs = list(reversed(jobs()))
    shuffled_employers = tuple(reversed(EMPLOYERS))
    shuffled_classes = dict(reversed(list(housing().items())))
    second = run(
        month,
        job_rows=shuffled_jobs,
        employers=shuffled_employers,
        classes=shuffled_classes,
    )
    assert first == second
    keys = [(row.establishment_id, row.person_id) for row in first]
    assert keys == sorted(keys)


def test_no_value_in_text() -> None:
    records = run(MONTH_DEC25)
    assert records
    text = repr(records[0]) + str(records[0])
    assert P_STAY not in text
    assert EMP_A not in text
    assert FLAT_NET not in text
    assert FLAT_BASIC_2025 not in text
    classes = housing()
    del classes[P_STAY]
    with pytest.raises(WorldRefusal, match=r"^WAGE_HOUSING_MISSING$") as refused:
        run(MONTH_DEC25, classes=classes)
    message = str(refused.value)
    assert message == "WAGE_HOUSING_MISSING"
    assert P_STAY not in message
    assert FLAT_NET not in message
    assert refused.value.__cause__ is None
