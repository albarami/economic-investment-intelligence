"""Standing pay parts and one invented month of pay, on values handed in."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.employment.constants import DIGEST_SPACE
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import seed_digest
from eii_custodian.worldgen.wages.levels import money

# Wage streams keep their own names; RNG_STREAMS of December must not grow.
STREAM_ZERO = "wages.b.v1.zero"
STREAM_OVERTIME = "wages.b.v1.overtime"
STREAM_DEDUCTION = "wages.b.v1.deduction"
WAGE_STREAMS = (STREAM_ZERO, STREAM_OVERTIME, STREAM_DEDUCTION)

HOUSING_EMPLOYER = "labour_accommodation"
ZERO_AMOUNT = "0.00"
PAYMENT_NORMAL = "normal"
PAYMENT_DELAYED = "delayed"
CENT = Decimal("0.01")
NET_DOMAIN = "WAGE_NET_DOMAIN"


@dataclass(frozen=True, repr=False)
class WageRates:
    """Rates this part reads; every value is handed in, none has a default."""

    minimum: Decimal
    minimum_housing_allowance: Decimal
    minimum_food_allowance: Decimal
    allowance_ratio: Fraction
    overtime_incidence: Fraction
    overtime_share_of_basic: Fraction
    deduction_incidence: Fraction
    deduction_share_of_basic: Fraction
    deduction_reason_code: str
    overtime_monthly_hours: Decimal
    overtime_premium: Decimal
    zero_pay_rate: Fraction


@dataclass(frozen=True, repr=False)
class StandingPay:
    """Standing allowance and deduction of one spell, plus housing and food."""

    allowance: Decimal
    deduction: Decimal
    housing_allowance: Decimal | None
    food_allowance: Decimal | None


@dataclass(frozen=True, repr=False)
class MonthPay:
    """One worker-month of pay parts, amounts as text with two decimals."""

    basic_salary: str
    extra_income: str
    overtime_allowance: str
    extra_hours: str
    deductions: str
    deduction_reason_code: str | None
    net_salary: str
    payment_type: str
    housing_allowance: str | None
    food_allowance: str | None
    transport_allowance: str | None
    working_days: int
    standing_allowance: str
    standing_deduction: str


def standing_pay(
    net: Decimal, basic: Decimal, housing: str, rates: WageRates
) -> StandingPay:
    """Standing allowance and deduction so basic + allowance - deduction = net."""
    # QAR/month signed difference of the reference pair; not yet an allowance.
    gap = net - basic
    if housing == HOUSING_EMPLOYER:
        allowance = gap if gap > 0 else Decimal(0)
        deduction = -gap if gap < 0 else Decimal(0)
        return StandingPay(
            allowance=allowance,
            deduction=deduction,
            housing_allowance=None,
            food_allowance=None,
        )
    floor = rates.minimum_housing_allowance + rates.minimum_food_allowance
    allowance = gap if gap > floor else floor
    deduction = allowance - gap
    return StandingPay(
        allowance=allowance,
        deduction=deduction,
        housing_allowance=rates.minimum_housing_allowance,
        food_allowance=rates.minimum_food_allowance,
    )


def month_pay(
    seed: str,
    establishment_id: str,
    person_id: str,
    salary_month: str,
    net: Decimal,
    basic: Decimal,
    housing: str,
    working_days: int,
    rates: WageRates,
) -> MonthPay:
    """One worker and month: zero pay, then overtime, then deduction."""
    standing = standing_pay(net, basic, housing, rates)
    if _drawn(
        seed,
        STREAM_ZERO,
        establishment_id,
        person_id,
        salary_month,
        rates.zero_pay_rate,
    ):
        return _zero_month(basic, standing, working_days, rates)
    overtime_pay, extra_hours = _overtime(
        seed, establishment_id, person_id, salary_month, basic, rates
    )
    drawn_deduction = _deduction(
        seed, establishment_id, person_id, salary_month, basic, rates
    )
    extra_income = standing.allowance + overtime_pay
    deductions = standing.deduction + drawn_deduction
    # Exact identity; never rounded after the parts are known.
    paid = basic + extra_income - deductions
    if paid <= 0:
        raise WorldRefusal(NET_DOMAIN)
    return _month_row(
        basic=basic,
        extra_income=extra_income,
        overtime_pay=overtime_pay,
        extra_hours=extra_hours,
        deductions=deductions,
        paid=paid,
        payment_type=PAYMENT_NORMAL,
        standing=standing,
        working_days=working_days,
        rates=rates,
    )


def _drawn(
    seed: str,
    stream: str,
    establishment_id: str,
    person_id: str,
    salary_month: str,
    share: Fraction,
) -> bool:
    """True when the digest, as a fraction of the digest space, is below share."""
    name = ":".join((stream, establishment_id, person_id, salary_month))
    digest = seed_digest(seed, name)
    value = int.from_bytes(digest, "big")
    return Fraction(value, DIGEST_SPACE) < share


def _overtime(
    seed: str,
    establishment_id: str,
    person_id: str,
    salary_month: str,
    basic: Decimal,
    rates: WageRates,
) -> tuple[Decimal, Decimal]:
    if not _drawn(
        seed,
        STREAM_OVERTIME,
        establishment_id,
        person_id,
        salary_month,
        rates.overtime_incidence,
    ):
        return Decimal(0), Decimal(0)
    share = rates.overtime_share_of_basic
    pay = money(Fraction(basic) * share, CENT)
    hours = money(
        share
        * Fraction(rates.overtime_monthly_hours)
        / Fraction(rates.overtime_premium),
        CENT,
    )
    return pay, hours


def _deduction(
    seed: str,
    establishment_id: str,
    person_id: str,
    salary_month: str,
    basic: Decimal,
    rates: WageRates,
) -> Decimal:
    if not _drawn(
        seed,
        STREAM_DEDUCTION,
        establishment_id,
        person_id,
        salary_month,
        rates.deduction_incidence,
    ):
        return Decimal(0)
    return money(Fraction(basic) * rates.deduction_share_of_basic, CENT)


def _zero_month(
    basic: Decimal,
    standing: StandingPay,
    working_days: int,
    rates: WageRates,
) -> MonthPay:
    deductions = basic + standing.allowance
    return _month_row(
        basic=basic,
        extra_income=standing.allowance,
        overtime_pay=Decimal(0),
        extra_hours=Decimal(0),
        deductions=deductions,
        paid=Decimal(0),
        payment_type=PAYMENT_DELAYED,
        standing=standing,
        working_days=working_days,
        rates=rates,
    )


def _month_row(
    *,
    basic: Decimal,
    extra_income: Decimal,
    overtime_pay: Decimal,
    extra_hours: Decimal,
    deductions: Decimal,
    paid: Decimal,
    payment_type: str,
    standing: StandingPay,
    working_days: int,
    rates: WageRates,
) -> MonthPay:
    reason = rates.deduction_reason_code if deductions != 0 else None
    return MonthPay(
        basic_salary=_amount(basic),
        extra_income=_amount(extra_income),
        overtime_allowance=_amount(overtime_pay),
        extra_hours=_amount(extra_hours),
        deductions=_amount(deductions),
        deduction_reason_code=reason,
        net_salary=_amount(paid),
        payment_type=payment_type,
        housing_allowance=_optional_amount(standing.housing_allowance),
        food_allowance=_optional_amount(standing.food_allowance),
        transport_allowance=None,
        working_days=working_days,
        standing_allowance=_amount(standing.allowance),
        standing_deduction=_amount(standing.deduction),
    )


def _amount(value: Decimal) -> str:
    if value == 0:
        return ZERO_AMOUNT
    return f"{money(Fraction(value), CENT):.2f}"


def _optional_amount(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return _amount(value)
