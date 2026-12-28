"""W3: the invented pay level of a spell (plan rows 11 to 19)."""

from __future__ import annotations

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
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.constants import STOCK_YEAR
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages.coverage import Employer
from eii_custodian.worldgen.wages.parts import WageRates
from eii_custodian.worldgen.wages.spell_levels import (
    LevelRates,
    employer_classes,
    spell_levels,
    year_basic,
)

SEED = "SYN-wage-w3"
FIRST_YEAR = 2024
HEAP_BELOW = Decimal("1300.00")
HEAP_AMOUNT = Decimal("1000.00")
MINIMUM = Decimal("1000.00")
HOUSING_MIN = Decimal("500.00")
FOOD_MIN = Decimal("300.00")
SHARE_ZERO = Fraction(0)
SHARE_ONE = Fraction(1)
DRIFT = Fraction(1, 100)
SIGMA_ZERO = Decimal("0")
SIGMA_ON = Decimal("0.20")
CENT = Decimal("0.01")
ACTIVITY_A = "SYN-ACT-A"
ACTIVITY_B = "SYN-ACT-B"
GROUP_G = "7"
GROUP_H = "8"
SECTION = "SYN-SEC"
SMALL = "SYN-E-W300"
MICRO = "SYN-E-W301"
CLOSED = "SYN-E-W311"
NO_DONOR_EMP = "SYN-E-W310"

EMPLOYERS = tuple(
    Employer(
        f"SYN-E-W3{index:02d}",
        ACTIVITY_B if index == 10 else ACTIVITY_A,
        SECTION,
    )
    for index in range(12)
)


def invented_wage_rates() -> WageRates:
    return WageRates(
        minimum=MINIMUM,
        minimum_housing_allowance=HOUSING_MIN,
        minimum_food_allowance=FOOD_MIN,
        allowance_ratio=Fraction(35, 100),
        overtime_incidence=SHARE_ZERO,
        overtime_share_of_basic=Fraction(10, 100),
        deduction_incidence=SHARE_ZERO,
        deduction_share_of_basic=Fraction(5, 100),
        deduction_reason_code="01",
        overtime_monthly_hours=Decimal("200"),
        overtime_premium=Decimal("2"),
        zero_pay_rate=SHARE_ZERO,
    )


def invented_level_rates(
    *,
    sigma: Decimal = SIGMA_ZERO,
    flat: Fraction = SHARE_ZERO,
    heap: Fraction = SHARE_ZERO,
    drift: Fraction = DRIFT,
) -> LevelRates:
    return LevelRates(
        employer_effect_sigma=sigma,
        flat_scale_share=flat,
        heap_at_minimum=heap,
        nominal_drift=drift,
    )


def stock_row(person: str, establishment: str, group: str) -> dict[str, str]:
    return {
        "person_id": person,
        "establishment_id": establishment,
        "occupation_group": group,
    }


def spell_row(
    person: str,
    establishment: str,
    group: str,
    *,
    start: str = "2025-01-01",
    end: str = "",
) -> dict[str, str]:
    return {
        "person_id": person,
        "establishment_id": establishment,
        "start": start,
        "end": end,
        "occupation_group": group,
    }


def reference_row(
    person: str, establishment: str, net: str, basic: str
) -> dict[str, str]:
    return {
        "person_id": person,
        "establishment_id": establishment,
        "reference_net_qar": net,
        "reference_basic_qar": basic,
    }


def world() -> dict[str, object]:
    """Twelve employers and sixty spells, invented throughout."""
    december: list[dict[str, str]] = []
    reference: list[dict[str, str]] = []
    spells: list[dict[str, str]] = []
    last_staffed: dict[str, list[dict[str, str]]] = {}

    for i in range(12):
        person = f"SYN-P-W3S{i:02d}"
        basic = "2400.00" if i < 2 else f"{2410 + i:.2f}"
        december.append(stock_row(person, SMALL, GROUP_G))
        reference.append(reference_row(person, SMALL, "2800.00", basic))
        spells.append(spell_row(person, SMALL, GROUP_G))

    for i in range(4):
        person = f"SYN-P-W3M{i:02d}"
        december.append(stock_row(person, MICRO, GROUP_G))
        reference.append(reference_row(person, MICRO, "1500.00", "1200.00"))
        spells.append(spell_row(person, MICRO, GROUP_G))

    for emp in range(2, 8):
        establishment = f"SYN-E-W3{emp:02d}"
        for i in range(5):
            person = f"SYN-P-W3{emp:02d}{i}"
            december.append(stock_row(person, establishment, GROUP_H))
            reference.append(reference_row(person, establishment, "3200.00", "2600.00"))
            spells.append(spell_row(person, establishment, GROUP_H))

    last_rows = []
    for i in range(12):
        person = f"SYN-P-W3C{i:02d}"
        last_rows.append(stock_row(person, CLOSED, GROUP_G))
        spells.append(
            spell_row(
                person,
                CLOSED,
                GROUP_G,
                start="2024-03-01",
                end="2025-06-30",
            )
        )
    last_staffed[CLOSED] = last_rows

    spells.append(
        spell_row(
            "SYN-P-W3LEAVE",
            SMALL,
            GROUP_G,
            start="2024-02-01",
            end="2025-08-31",
        )
    )
    december.append(stock_row("SYN-P-W3X00", "SYN-E-W308", GROUP_H))
    reference.append(reference_row("SYN-P-W3X00", "SYN-E-W308", "3200.00", "2600.00"))
    spells.append(spell_row("SYN-P-W3X00", "SYN-E-W308", GROUP_H))

    return {
        "december": december,
        "reference": reference,
        "spells": spells,
        "last_staffed": last_staffed,
        "employers": EMPLOYERS,
    }


def levels_of(
    bundle: dict[str, object],
    *,
    seed: str = SEED,
    level_rates: LevelRates | None = None,
    spells: list[dict[str, str]] | None = None,
    reference: list[dict[str, str]] | None = None,
):
    return spell_levels(
        seed,
        spells if spells is not None else bundle["spells"],  # type: ignore[arg-type]
        reference if reference is not None else bundle["reference"],  # type: ignore[arg-type]
        bundle["employers"],  # type: ignore[arg-type]
        bundle["december"],  # type: ignore[arg-type]
        bundle["last_staffed"],  # type: ignore[arg-type]
        invented_wage_rates(),
        level_rates if level_rates is not None else invented_level_rates(),
    )


def by_person(rows: tuple) -> dict[str, object]:
    return {row.person_id: row for row in rows}


def test_december_job_keeps_its_reference() -> None:
    bundle = world()
    rows = by_person(levels_of(bundle))
    refs = {
        (row["person_id"], row["establishment_id"]): row
        for row in bundle["reference"]  # type: ignore[union-attr]
    }
    december_ids = {
        (row["person_id"], row["establishment_id"])
        for row in bundle["december"]  # type: ignore[union-attr]
    }
    for person_id, establishment_id in sorted(december_ids):
        got = rows[person_id]
        own = refs[(person_id, establishment_id)]
        assert got.net == Decimal(own["reference_net_qar"])
        assert got.basic == Decimal(own["reference_basic_qar"])
    first = rows["SYN-P-W3S00"]
    second = rows["SYN-P-W3M00"]
    assert first.net != second.net
    assert len(bundle["spells"]) == 60  # type: ignore[arg-type]
    assert len(bundle["employers"]) == 12  # type: ignore[arg-type]


def test_leaver_takes_a_donor_of_its_group() -> None:
    bundle = world()
    classes = employer_classes(
        bundle["december"],  # type: ignore[arg-type]
        bundle["employers"],  # type: ignore[arg-type]
        bundle["last_staffed"],  # type: ignore[arg-type]
    )
    assert classes[SMALL] == "small"
    assert classes[MICRO] == "micro"
    assert classes[CLOSED] == "small"
    rows = by_person(levels_of(bundle))
    small_pairs = {
        (Decimal(row["reference_net_qar"]), Decimal(row["reference_basic_qar"]))
        for row in bundle["reference"]  # type: ignore[union-attr]
        if row["establishment_id"] == SMALL
    }
    micro_pair = (Decimal("1500.00"), Decimal("1200.00"))
    leaver = rows["SYN-P-W3LEAVE"]
    assert (leaver.net, leaver.basic) in small_pairs
    assert (leaver.net, leaver.basic) != micro_pair
    closed = rows["SYN-P-W3C00"]
    assert (closed.net, closed.basic) in small_pairs
    assert (closed.net, closed.basic) != micro_pair
    assert closed.net == Decimal("2800.00")


def test_no_donor_refuses() -> None:
    bundle = world()
    spells = list(bundle["spells"])  # type: ignore[arg-type]
    spells.append(
        spell_row(
            "SYN-P-W3NONE",
            NO_DONOR_EMP,
            GROUP_G,
            start="2024-04-01",
            end="2025-05-31",
        )
    )
    last_staffed = dict(bundle["last_staffed"])  # type: ignore[arg-type]
    last_staffed[NO_DONOR_EMP] = [stock_row("SYN-P-W3NONE", NO_DONOR_EMP, GROUP_G)]
    bundle["last_staffed"] = last_staffed
    with pytest.raises(WorldRefusal, match=r"^WAGE_LEVEL_UNAVAILABLE$"):
        levels_of(bundle, spells=spells)


def test_employer_effect_key() -> None:
    bundle = world()
    quiet = by_person(
        levels_of(bundle, level_rates=invented_level_rates(sigma=SIGMA_ZERO))
    )
    assert quiet["SYN-P-W3S00"].basic == Decimal("2400.00")
    assert quiet["SYN-P-W3S01"].basic == Decimal("2400.00")
    moved = by_person(
        levels_of(
            bundle,
            level_rates=invented_level_rates(sigma=SIGMA_ON, heap=SHARE_ZERO),
        )
    )
    assert moved["SYN-P-W3S00"].basic == moved["SYN-P-W3S01"].basic
    assert moved["SYN-P-W3S00"].basic != Decimal("2400.00")
    assert moved["SYN-P-W3S00"].net == Decimal("2800.00")
    assert moved["SYN-P-W3M00"].basic == moved["SYN-P-W3M01"].basic


def test_flat_scale_key() -> None:
    bundle = world()
    plain = by_person(
        levels_of(bundle, level_rates=invented_level_rates(flat=SHARE_ZERO))
    )
    plain_basics = {plain[f"SYN-P-W3S{i:02d}"].basic for i in range(12)}
    assert len(plain_basics) > 1
    flat = by_person(
        levels_of(
            bundle,
            level_rates=invented_level_rates(flat=SHARE_ONE, heap=SHARE_ZERO),
        )
    )
    basics = {flat[f"SYN-P-W3S{i:02d}"].basic for i in range(12)}
    assert len(basics) == 1
    half = by_person(
        levels_of(
            bundle,
            level_rates=invented_level_rates(flat=Fraction(1, 2), heap=SHARE_ZERO),
        )
    )
    half_basics = {half[f"SYN-P-W3S{i:02d}"].basic for i in range(12)}
    assert len(half_basics) == 1
    mixed = world()
    december = list(mixed["december"])  # type: ignore[arg-type]
    spells = list(mixed["spells"])  # type: ignore[arg-type]
    december[0] = stock_row("SYN-P-W3S00", SMALL, GROUP_H)
    for i, spell in enumerate(spells):
        if spell["person_id"] == "SYN-P-W3S00":
            spells[i] = spell_row("SYN-P-W3S00", SMALL, GROUP_H)
    mixed["december"] = december
    mixed["spells"] = spells
    scaled = by_person(
        levels_of(
            mixed,
            level_rates=invented_level_rates(flat=SHARE_ONE, heap=SHARE_ZERO),
        )
    )
    group_g = {scaled[f"SYN-P-W3S{i:02d}"].basic for i in range(1, 12)}
    assert len(group_g) == 1
    heaped = by_person(
        levels_of(
            bundle,
            level_rates=invented_level_rates(
                flat=SHARE_ONE, heap=Fraction(2, 3), sigma=SIGMA_ZERO
            ),
        )
    )
    heap_basics = {heaped[f"SYN-P-W3S{i:02d}"].basic for i in range(12)}
    assert len(heap_basics) == 1
    micro_heap = {heaped[f"SYN-P-W3M{i:02d}"].basic for i in range(4)}
    assert len(micro_heap) == 1


def test_heaping_key() -> None:
    bundle = world()
    heaped = by_person(
        levels_of(bundle, level_rates=invented_level_rates(heap=SHARE_ONE))
    )
    assert heaped["SYN-P-W3M00"].basic == HEAP_AMOUNT
    assert heaped["SYN-P-W3S00"].basic == Decimal("2400.00")
    plain = by_person(
        levels_of(bundle, level_rates=invented_level_rates(heap=SHARE_ZERO))
    )
    assert plain["SYN-P-W3M00"].basic == Decimal("1200.00")
    reference = list(bundle["reference"])  # type: ignore[arg-type]
    for i, row in enumerate(reference):
        if row["person_id"] == "SYN-P-W3M00":
            reference[i] = reference_row("SYN-P-W3M00", MICRO, "1500.00", "1300.00")
    edge = by_person(
        levels_of(
            bundle,
            reference=reference,
            level_rates=invented_level_rates(heap=SHARE_ONE),
        )
    )
    assert edge["SYN-P-W3M00"].basic == HEAP_BELOW


@settings(max_examples=100)
@given(cents=st.integers(100000, 400000))
def test_heaping_key_property(cents: int) -> None:
    bundle = world()
    basic = Decimal(cents) / Decimal(100)
    reference = [
        reference_row(
            row["person_id"],
            row["establishment_id"],
            row["reference_net_qar"],
            f"{basic:.2f}",
        )
        if row["establishment_id"] == MICRO
        else row
        for row in bundle["reference"]  # type: ignore[union-attr]
    ]
    rows = by_person(
        levels_of(
            bundle,
            reference=reference,
            level_rates=invented_level_rates(heap=SHARE_ONE),
        )
    )
    got = rows["SYN-P-W3M00"].basic
    if basic < HEAP_BELOW:
        assert got == HEAP_AMOUNT
    else:
        assert got == basic


def test_january_drift() -> None:
    rates = invented_wage_rates()
    level = invented_level_rates(drift=DRIFT)
    assert year_basic(Decimal("2400.00"), STOCK_YEAR, rates, level) == Decimal(
        "2400.00"
    )
    drifted = year_basic(Decimal("2400.00"), FIRST_YEAR, rates, level)
    expected = (Decimal("2400.00") / Decimal("1.01")).quantize(CENT)
    assert drifted == expected
    floored = year_basic(Decimal("1005.00"), FIRST_YEAR, rates, level)
    assert floored == MINIMUM
    assert floored != Decimal("995.05")


@settings(max_examples=100)
@given(cents=st.integers(100000, 500000))
def test_january_drift_property(cents: int) -> None:
    rates = invented_wage_rates()
    level = invented_level_rates(drift=DRIFT)
    basic = Decimal(cents) / Decimal(100)
    assert year_basic(basic, STOCK_YEAR, rates, level) == basic
    earlier = year_basic(basic, FIRST_YEAR, rates, level)
    raw = basic / Decimal("1.01")
    rounded = raw.quantize(CENT)
    floor = MINIMUM if rounded < MINIMUM else rounded
    assert earlier == floor
    assert earlier >= MINIMUM


def test_order_does_not_matter() -> None:
    bundle = world()
    first = levels_of(bundle)
    shuffled_spells = list(reversed(list(bundle["spells"])))  # type: ignore[arg-type]
    shuffled_ref = list(reversed(list(bundle["reference"])))  # type: ignore[arg-type]
    second = levels_of(bundle, spells=shuffled_spells, reference=shuffled_ref)
    assert {
        (row.person_id, row.establishment_id, row.net, row.basic) for row in first
    } == {(row.person_id, row.establishment_id, row.net, row.basic) for row in second}


@pytest.mark.parametrize("precision", [3, 6, 60])
@pytest.mark.parametrize("rounding", [ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_CEILING])
def test_the_caller_context_moves_no_cent(precision: int, rounding: str) -> None:
    bundle = world()
    level_rates = invented_level_rates(sigma=SIGMA_ON, heap=SHARE_ZERO)
    expected = levels_of(bundle, level_rates=level_rates)
    with localcontext(Context(prec=precision, rounding=rounding)):
        assert levels_of(bundle, level_rates=level_rates) == expected


@settings(max_examples=100)
@given(offset=st.integers(0, 50))
def test_order_does_not_matter_property(offset: int) -> None:
    bundle = world()
    spells = list(bundle["spells"])  # type: ignore[arg-type]
    cut = offset % len(spells)
    rotated = spells[cut:] + spells[:cut]
    first = levels_of(bundle)
    second = levels_of(bundle, spells=rotated)
    assert {(row.person_id, row.net, row.basic) for row in first} == {
        (row.person_id, row.net, row.basic) for row in second
    }


def test_december_job_without_reference_refuses() -> None:
    bundle = world()
    reference = [
        row
        for row in bundle["reference"]  # type: ignore[union-attr]
        if row["person_id"] != "SYN-P-W3S00"
    ]
    with pytest.raises(WorldRefusal, match=r"^WAGE_REFERENCE_KEYS$"):
        levels_of(bundle, reference=reference)


def test_level_rates_have_no_defaults() -> None:
    with pytest.raises(TypeError):
        LevelRates()  # type: ignore[call-arg]


def test_reference_without_mapping_refuses() -> None:
    bundle = world()
    reference = list(bundle["reference"])  # type: ignore[arg-type]
    reference.append(reference_row("SYN-P-W3MAP", "SYN-E-W3ZZ", "2800.00", "2400.00"))
    with pytest.raises(WorldRefusal, match=r"^PAY_CELL_MAPPING$"):
        levels_of(bundle, reference=reference)


def test_leaver_without_class_refuses() -> None:
    bundle = world()
    spells = list(bundle["spells"])  # type: ignore[arg-type]
    spells.append(
        spell_row(
            "SYN-P-W3MAP",
            "SYN-E-W3ZZ",
            GROUP_G,
            start="2024-04-01",
            end="2025-05-31",
        )
    )
    with pytest.raises(WorldRefusal, match=r"^PAY_CELL_MAPPING$"):
        levels_of(bundle, spells=spells)


def test_year_outside_the_window_refuses() -> None:
    rates = invented_wage_rates()
    level = invented_level_rates()
    with pytest.raises(WorldRefusal, match=r"^WAGE_YEAR_DOMAIN$"):
        year_basic(Decimal("2400.00"), 2023, rates, level)
    with pytest.raises(WorldRefusal, match=r"^WAGE_YEAR_DOMAIN$"):
        year_basic(Decimal("2400.00"), 2026, rates, level)


def test_year_basic_named_person_sigma() -> None:
    bundle = world()
    rows = by_person(
        levels_of(
            bundle,
            level_rates=invented_level_rates(sigma=SIGMA_ON, heap=SHARE_ZERO),
        )
    )
    named = rows["SYN-P-W3S00"]
    assert named.basic == Decimal("1997.27")
    rates = invented_wage_rates()
    level = invented_level_rates(sigma=SIGMA_ON, heap=SHARE_ZERO)
    assert year_basic(named.basic, STOCK_YEAR, rates, level) == Decimal("1997.27")
    assert year_basic(named.basic, FIRST_YEAR, rates, level) == Decimal("1977.50")
