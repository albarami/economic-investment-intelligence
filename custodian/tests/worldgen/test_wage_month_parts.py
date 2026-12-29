"""W2: one invented month of pay, the arithmetic only (plan rows 3 to 10)."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import seed_digest
from eii_custodian.worldgen.wages.parts import WageRates, month_pay, standing_pay

SEED = "SYN-wage-w2"
ESTABLISHMENT = "SYN-E-W2A"
MONTH = "2025-06"
MONTH_OVERTIME = "2025-07"
MONTH_ZERO = "2025-08"
DAYS = 30
DIGEST_SPACE = 2**256
ZERO = "0.00"
REASON = "01"
HOUSING_OWN = "family_housing"
HOUSING_EMPLOYER = "labour_accommodation"
HOUSING_UNKNOWN = "unknown"
HOUSING_INSTITUTION = "institution"

PERSON_FLAT = "SYN-P-W2FLAT"
PERSON_HEAP = "SYN-P-W2HEAP"
PERSON_ZERO = "SYN-P-W2ZERO"

# Invented rates handed in; none is read from a manifest.
SHARE_ZERO = Fraction(0)
SHARE_ONE = Fraction(1)
OVERTIME_SHARE = Fraction(10, 100)
ALLOWANCE_RATIO = Fraction(35, 100)
DEDUCTION_SHARE = Fraction(5, 100)
HOURS = Decimal("200")
PREMIUM = Decimal("2")
MINIMUM = Decimal("1000.00")
HOUSING_MIN = Decimal("500.00")
FOOD_MIN = Decimal("300.00")


def invented_rates(
    *,
    overtime_incidence: Fraction = SHARE_ZERO,
    deduction_incidence: Fraction = SHARE_ZERO,
    zero_pay_rate: Fraction = SHARE_ZERO,
    deduction_share_of_basic: Fraction = DEDUCTION_SHARE,
    overtime_share_of_basic: Fraction = OVERTIME_SHARE,
) -> WageRates:
    return WageRates(
        minimum=MINIMUM,
        minimum_housing_allowance=HOUSING_MIN,
        minimum_food_allowance=FOOD_MIN,
        allowance_ratio=ALLOWANCE_RATIO,
        overtime_incidence=overtime_incidence,
        overtime_share_of_basic=overtime_share_of_basic,
        deduction_incidence=deduction_incidence,
        deduction_share_of_basic=deduction_share_of_basic,
        deduction_reason_code=REASON,
        overtime_monthly_hours=HOURS,
        overtime_premium=PREMIUM,
        zero_pay_rate=zero_pay_rate,
    )


def drawn(
    seed: str, stream: str, establishment: str, person: str, month: str
) -> Fraction:
    name = ":".join((stream, establishment, person, month))
    digest = seed_digest(seed, name)
    return Fraction(int.from_bytes(digest, "big"), DIGEST_SPACE)


def pay(
    person: str,
    net: str,
    basic: str,
    housing: str,
    rates: WageRates,
    *,
    month: str = MONTH,
    days: int = DAYS,
    establishment: str = ESTABLISHMENT,
    seed: str = SEED,
):
    return month_pay(
        seed,
        establishment,
        person,
        month,
        Decimal(net),
        Decimal(basic),
        housing,
        days,
        rates,
    )


def test_three_persons() -> None:
    rates = invented_rates()
    # Flat scale 2,400.00, own home: 3,000.00 / 2,500.00 reference; standing 800 / 200.
    standing_flat = standing_pay(
        Decimal("3000.00"), Decimal("2400.00"), HOUSING_OWN, rates
    )
    assert standing_flat.allowance == Decimal("800.00")
    assert standing_flat.deduction == Decimal("200.00")
    ordinary_flat = pay(PERSON_FLAT, "3000.00", "2400.00", HOUSING_OWN, rates)
    assert ordinary_flat.basic_salary == "2400.00"
    assert ordinary_flat.standing_allowance == "800.00"
    assert ordinary_flat.standing_deduction == "200.00"
    assert ordinary_flat.net_salary == "3000.00"
    # 2024 amounts of table 3.4, handed in: allowance and deduction stay, net falls.
    earlier_flat = pay(PERSON_FLAT, "2976.24", "2376.24", HOUSING_OWN, rates)
    assert earlier_flat.basic_salary == "2376.24"
    assert earlier_flat.standing_allowance == "800.00"
    assert earlier_flat.standing_deduction == "200.00"
    assert earlier_flat.net_salary == "2976.24"

    # Employer housing, heaped: 1,450.00 / 1,180.00; standing 450 / 0; overtime 100.
    standing_heap = standing_pay(
        Decimal("1450.00"), Decimal("1000.00"), HOUSING_EMPLOYER, rates
    )
    assert standing_heap.allowance == Decimal("450.00")
    assert standing_heap.deduction == Decimal("0.00")
    ordinary_heap = pay(PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, rates)
    assert ordinary_heap.basic_salary == "1000.00"
    assert ordinary_heap.net_salary == "1450.00"
    overtime_heap = pay(
        PERSON_HEAP,
        "1450.00",
        "1000.00",
        HOUSING_EMPLOYER,
        invented_rates(overtime_incidence=SHARE_ONE),
        month=MONTH_OVERTIME,
    )
    assert overtime_heap.overtime_allowance == "100.00"
    assert overtime_heap.net_salary == "1550.00"
    earlier_heap = pay(PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, rates)
    assert earlier_heap.basic_salary == "1000.00"
    assert earlier_heap.net_salary == "1450.00"

    # Own home, zero-pay month: 1,900.00 / 1,050.00; standing 850 / 0.
    standing_zero = standing_pay(
        Decimal("1900.00"), Decimal("1050.00"), HOUSING_OWN, rates
    )
    assert standing_zero.allowance == Decimal("850.00")
    assert standing_zero.deduction == Decimal("0.00")
    ordinary_zero = pay(PERSON_ZERO, "1900.00", "1050.00", HOUSING_OWN, rates)
    assert ordinary_zero.basic_salary == "1050.00"
    assert ordinary_zero.standing_allowance == "850.00"
    assert ordinary_zero.net_salary == "1900.00"
    delayed = pay(
        PERSON_ZERO,
        "1900.00",
        "1050.00",
        HOUSING_OWN,
        invented_rates(zero_pay_rate=SHARE_ONE),
        month=MONTH_ZERO,
        days=DAYS,
    )
    assert delayed.basic_salary == "1050.00"
    assert delayed.working_days == DAYS
    assert delayed.overtime_allowance == ZERO
    assert delayed.net_salary == ZERO
    earlier_zero = pay(PERSON_ZERO, "1900.00", "1039.60", HOUSING_OWN, rates)
    assert earlier_zero.basic_salary == "1039.60"

    # Half-even, not cutting off: 10.15 * 0.10 = 1.015 -> 1.02.
    half_even = pay(
        PERSON_FLAT,
        "3000.00",
        "10.15",
        HOUSING_OWN,
        invented_rates(overtime_incidence=SHARE_ONE),
        month=MONTH_OVERTIME,
    )
    assert half_even.overtime_allowance == "1.02"


@settings(max_examples=200)
@given(
    basic=st.integers(100000, 400000),
    gap=st.integers(-50000, 150000),
    housing=st.sampled_from(
        (HOUSING_OWN, HOUSING_EMPLOYER, HOUSING_UNKNOWN, HOUSING_INSTITUTION)
    ),
    overtime=st.sampled_from((SHARE_ZERO, SHARE_ONE)),
    deduction=st.sampled_from((SHARE_ZERO, SHARE_ONE)),
    zero=st.sampled_from((SHARE_ZERO, SHARE_ONE)),
    person=st.sampled_from((PERSON_FLAT, PERSON_HEAP, PERSON_ZERO)),
    month=st.sampled_from((MONTH, MONTH_OVERTIME, MONTH_ZERO)),
)
def test_net_identity(
    basic: int,
    gap: int,
    housing: str,
    overtime: Fraction,
    deduction: Fraction,
    zero: Fraction,
    person: str,
    month: str,
) -> None:
    rates = invented_rates(
        overtime_incidence=overtime,
        deduction_incidence=deduction,
        zero_pay_rate=zero,
        deduction_share_of_basic=Fraction(1, 100),
    )
    basic_qar = Decimal(basic) / Decimal(100)
    net_qar = basic_qar + (Decimal(gap) / Decimal(100))
    if net_qar <= 0:
        net_qar = basic_qar
    try:
        row = pay(
            person,
            f"{net_qar:.2f}",
            f"{basic_qar:.2f}",
            housing,
            rates,
            month=month,
        )
    except WorldRefusal as refused:
        assert str(refused) == "WAGE_NET_DOMAIN"
        return
    identity = (
        Decimal(row.basic_salary) + Decimal(row.extra_income) - Decimal(row.deductions)
    )
    assert Decimal(row.net_salary) == identity
    first = pay(PERSON_FLAT, "3000.00", "2400.00", HOUSING_OWN, rates, month=MONTH)
    second = pay(
        PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, rates, month=MONTH
    )
    again_second = pay(
        PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, rates, month=MONTH
    )
    again_first = pay(
        PERSON_FLAT, "3000.00", "2400.00", HOUSING_OWN, rates, month=MONTH
    )
    assert first == again_first
    assert second == again_second
    overtime_share = drawn(
        seed=SEED,
        stream="wages.b.v1.overtime",
        establishment=ESTABLISHMENT,
        person=person,
        month=month,
    )
    if zero == SHARE_ZERO and overtime == SHARE_ONE:
        assert (overtime_share < SHARE_ONE) is True
        assert row.overtime_allowance != ZERO or Decimal(row.basic_salary) == 0


@settings(max_examples=200)
@given(
    basic=st.integers(100000, 400000),
    gap=st.integers(0, 150000),
    housing=st.sampled_from(
        (HOUSING_OWN, HOUSING_EMPLOYER, HOUSING_UNKNOWN, HOUSING_INSTITUTION)
    ),
)
def test_allowance_floor(basic: int, gap: int, housing: str) -> None:
    rates = invented_rates()
    basic_qar = Decimal(basic) / Decimal(100)
    net_qar = basic_qar + (Decimal(gap) / Decimal(100))
    standing = standing_pay(net_qar, basic_qar, housing, rates)
    row = pay("SYN-P-W2FLR", f"{net_qar:.2f}", f"{basic_qar:.2f}", housing, rates)
    assert basic_qar >= MINIMUM
    assert Decimal(row.basic_salary) >= MINIMUM
    if housing in (HOUSING_OWN, HOUSING_UNKNOWN, HOUSING_INSTITUTION):
        assert standing.housing_allowance == HOUSING_MIN
        assert standing.food_allowance == FOOD_MIN
        assert standing.allowance >= HOUSING_MIN + FOOD_MIN
        assert row.housing_allowance == "500.00"
        assert row.food_allowance == "300.00"
        assert Decimal(row.standing_allowance) >= Decimal("800.00")
    else:
        assert standing.housing_allowance is None
        assert standing.food_allowance is None
        assert row.housing_allowance is None
        assert row.food_allowance is None


@settings(max_examples=200)
@given(
    basic=st.integers(100000, 400000),
    gap=st.integers(-40000, 150000),
    housing=st.sampled_from(
        (HOUSING_OWN, HOUSING_EMPLOYER, HOUSING_UNKNOWN, HOUSING_INSTITUTION)
    ),
)
def test_reference_net_holds_without_draws(basic: int, gap: int, housing: str) -> None:
    rates = invented_rates()
    basic_qar = Decimal(basic) / Decimal(100)
    net_qar = basic_qar + (Decimal(gap) / Decimal(100))
    if net_qar <= 0:
        net_qar = basic_qar
    row = pay(
        PERSON_FLAT,
        f"{net_qar:.2f}",
        f"{basic_qar:.2f}",
        housing,
        rates,
    )
    assert row.net_salary == f"{net_qar:.2f}"


def test_zero_pay_month() -> None:
    delayed = pay(
        PERSON_ZERO,
        "1900.00",
        "1050.00",
        HOUSING_OWN,
        invented_rates(zero_pay_rate=SHARE_ONE),
        days=DAYS,
    )
    assert delayed.net_salary == ZERO
    assert delayed.basic_salary == "1050.00"
    assert delayed.working_days == DAYS
    assert delayed.deduction_reason_code == REASON
    assert delayed.payment_type == "delayed"
    assert delayed.overtime_allowance == ZERO
    both = pay(
        PERSON_ZERO,
        "1900.00",
        "1050.00",
        HOUSING_OWN,
        invented_rates(zero_pay_rate=SHARE_ONE, overtime_incidence=SHARE_ONE),
        days=DAYS,
    )
    assert both.payment_type == "delayed"
    assert both.overtime_allowance == ZERO
    assert both.net_salary == ZERO
    ordinary = pay(
        PERSON_ZERO,
        "1900.00",
        "1050.00",
        HOUSING_OWN,
        invented_rates(zero_pay_rate=SHARE_ZERO),
        days=DAYS,
    )
    assert ordinary.payment_type == "normal"
    assert ordinary.net_salary == "1900.00"
    assert ordinary.working_days == DAYS


def test_overtime_keys() -> None:
    none = pay(
        PERSON_HEAP,
        "1450.00",
        "1000.00",
        HOUSING_EMPLOYER,
        invented_rates(overtime_incidence=SHARE_ZERO),
    )
    assert none.overtime_allowance == ZERO
    assert none.extra_hours == ZERO
    drawn_ot = pay(
        PERSON_HEAP,
        "1450.00",
        "1000.00",
        HOUSING_EMPLOYER,
        invented_rates(overtime_incidence=SHARE_ONE),
    )
    assert drawn_ot.overtime_allowance == "100.00"
    # hours = share * monthly hours / premium = 0.10 * 200 / 2 = 10.00
    assert drawn_ot.extra_hours == "10.00"
    # Person belongs in the key: the digest of this person is the one used.
    share = drawn(SEED, "wages.b.v1.overtime", ESTABLISHMENT, PERSON_HEAP, MONTH)
    mid = invented_rates(overtime_incidence=Fraction(1, 2))
    mid_row = pay(PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, mid)
    if share < Fraction(1, 2):
        assert mid_row.overtime_allowance == "100.00"
    else:
        assert mid_row.overtime_allowance == ZERO


@pytest.mark.parametrize(
    ("hours", "premium", "extra"),
    [("100", "2", "5.00"), ("200", "4", "5.00"), ("300", "2", "15.00")],
)
def test_hours_and_premium_move_the_extra_hours_alone(
    hours: str, premium: str, extra: str
) -> None:
    rates = invented_rates(overtime_incidence=SHARE_ONE)
    moved = replace(
        rates, overtime_monthly_hours=Decimal(hours), overtime_premium=Decimal(premium)
    )
    before = pay(PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, rates)
    after = pay(PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, moved)
    assert before.extra_hours == "10.00"
    assert after.extra_hours == extra
    assert after.overtime_allowance == "100.00"
    assert replace(after, extra_hours=before.extra_hours) == before


def test_deduction_keys() -> None:
    none = pay(
        PERSON_HEAP,
        "1450.00",
        "1000.00",
        HOUSING_EMPLOYER,
        invented_rates(deduction_incidence=SHARE_ZERO),
    )
    assert none.deductions == ZERO
    assert none.deduction_reason_code is None
    drawn_ded = pay(
        PERSON_HEAP,
        "1450.00",
        "1000.00",
        HOUSING_EMPLOYER,
        invented_rates(deduction_incidence=SHARE_ONE),
    )
    # 5% of 1,000.00 = 50.00; standing deduction is 0.
    assert drawn_ded.deductions == "50.00"
    assert drawn_ded.deduction_reason_code == REASON
    standing = pay(
        PERSON_FLAT,
        "3000.00",
        "2400.00",
        HOUSING_OWN,
        invented_rates(deduction_incidence=SHARE_ZERO),
    )
    assert standing.deductions == "200.00"
    assert standing.deduction_reason_code == REASON
    share = drawn(SEED, "wages.b.v1.deduction", ESTABLISHMENT, PERSON_HEAP, MONTH)
    mid = invented_rates(deduction_incidence=Fraction(1, 2))
    mid_row = pay(PERSON_HEAP, "1450.00", "1000.00", HOUSING_EMPLOYER, mid)
    if share < Fraction(1, 2):
        assert mid_row.deductions == "50.00"
        assert mid_row.deduction_reason_code == REASON
    else:
        assert mid_row.deductions == ZERO
        assert mid_row.deduction_reason_code is None


def test_net_domain() -> None:
    with pytest.raises(WorldRefusal, match=r"^WAGE_NET_DOMAIN$"):
        pay(
            PERSON_HEAP,
            "1450.00",
            "1000.00",
            HOUSING_EMPLOYER,
            invented_rates(
                deduction_incidence=SHARE_ONE,
                deduction_share_of_basic=Fraction(2),
            ),
        )
