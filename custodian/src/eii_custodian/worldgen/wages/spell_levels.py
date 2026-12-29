"""Invented pay level of one spell, on values handed in."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction

from eii_custodian.linkage.spells import covers_month
from eii_custodian.worldgen.employment.constants import (
    DIGEST_SPACE,
    MEDIAN_DIVISOR,
    STOCK_PERIOD,
    STOCK_YEAR,
    WAGE_FIRST_YEAR,
    WAGE_HEAP_AMOUNT,
    WAGE_HEAP_BELOW,
    WAGE_LEVEL_PRECISION,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import seed_digest, stream
from eii_custodian.worldgen.wages.coverage import (
    Employer,
    employer_map,
    spread_memberships,
)
from eii_custodian.worldgen.wages.levels import money
from eii_custodian.worldgen.wages.parts import WageRates

# Wage streams keep their own names; RNG_STREAMS of December must not grow.
STREAM_DONOR = "wages.b.v1.donor"
STREAM_EMPLOYER = "wages.b.v1.employer"
STREAM_FLAT = "wages.b.v1.flat"
STREAM_HEAP = "wages.b.v1.heap"
LEVEL_STREAMS = (STREAM_DONOR, STREAM_EMPLOYER, STREAM_FLAT, STREAM_HEAP)

LEVEL_UNAVAILABLE = "WAGE_LEVEL_UNAVAILABLE"
REFERENCE_KEYS = "WAGE_REFERENCE_KEYS"
CENT = Decimal("0.01")
FACTOR_QUANTUM = Decimal("0.000001")
# The employer factor and its product never read the context of the caller.
LEVEL_CONTEXT = Context(prec=WAGE_LEVEL_PRECISION, rounding=ROUND_HALF_EVEN)
HEAP_BELOW = Decimal(WAGE_HEAP_BELOW)
HEAP_AMOUNT = Decimal(WAGE_HEAP_AMOUNT)


@dataclass(frozen=True, repr=False)
class LevelRates:
    """Rates this part reads; every value is handed in, none has a default."""

    employer_effect_sigma: Decimal
    flat_scale_share: Fraction
    heap_at_minimum: Fraction
    nominal_drift: Fraction


@dataclass(frozen=True, repr=False)
class SpellLevel:
    """One spell's fixed pair: reference net and the shaped basic of 2025."""

    person_id: str
    establishment_id: str
    spell_start: str
    net: Decimal
    basic: Decimal


@dataclass(frozen=True, repr=False)
class _Draft:
    person_id: str
    establishment_id: str
    spell_start: str
    occupation_group: str
    net: Decimal
    basic: Decimal
    flat: bool


def employer_classes(
    december_stock: Sequence[Mapping[str, str]],
    employers: Sequence[Employer],
    last_staffed: Mapping[str, Sequence[Mapping[str, str]]] | None = None,
) -> dict[str, str]:
    """Size class of each establishment from December or last staffed headcount.

    `december_stock` rows hold `person_id`, `establishment_id` and
    `occupation_group`. `employers` are `coverage.Employer` records.
    `last_staffed` maps an establishment with no December staff to the rows of
    its last month with staff, in the same row form. The class of a staffed
    establishment is the band `spread_memberships` assigns.
    """
    classes: dict[str, str] = {}
    if december_stock:
        memberships = spread_memberships(december_stock, employers)
        for row in december_stock:
            _group, _activity, band = memberships[row["person_id"]]
            classes[row["establishment_id"]] = band
    if last_staffed:
        for establishment_id, rows in last_staffed.items():
            if establishment_id in classes or not rows:
                continue
            memberships = spread_memberships(rows, employers)
            _group, _activity, band = memberships[rows[0]["person_id"]]
            classes[establishment_id] = band
    return classes


def spell_levels(
    seed: str,
    spells: Sequence[Mapping[str, str]],
    reference: Sequence[Mapping[str, str]],
    employers: Sequence[Employer],
    december_stock: Sequence[Mapping[str, str]],
    last_staffed: Mapping[str, Sequence[Mapping[str, str]]],
    rates: WageRates,
    level_rates: LevelRates,
) -> tuple[SpellLevel, ...]:
    """Fixed net and 2025 basic of each spell.

    `spells` rows hold `person_id`, `establishment_id`, `start` (ISO date),
    `end` (ISO date or empty) and `occupation_group`. `reference` rows hold
    `person_id`, `establishment_id`, `reference_net_qar` and
    `reference_basic_qar`. `december_stock` and `last_staffed` are the inputs
    of `employer_classes`. `rates` is `WageRates` (the minimum). `level_rates`
    is `LevelRates`. A December job keeps its own reference pair. Any other
    spell takes one donor of the same activity, occupation group and size
    class. The employer factor, flat scale, floor, cent and heaping move basic
    only; the reference net stays exact.
    """
    classes = employer_classes(december_stock, employers, last_staffed)
    mapping = employer_map(employers)
    refs = {(row["person_id"], row["establishment_id"]): row for row in reference}
    stock_group = {
        (row["person_id"], row["establishment_id"]): row["occupation_group"]
        for row in december_stock
    }
    donors = _donor_lists(reference, mapping, stock_group, classes)
    drafts = [
        _draft_spell(
            seed,
            spell,
            refs,
            mapping,
            classes,
            donors,
            level_rates,
        )
        for spell in spells
    ]
    shaped = _apply_flat_scale(seed, drafts, level_rates)
    finished = [
        SpellLevel(
            person_id=draft.person_id,
            establishment_id=draft.establishment_id,
            spell_start=draft.spell_start,
            net=draft.net,
            basic=_close_basic(seed, draft, rates, level_rates),
        )
        for draft in shaped
    ]
    finished.sort(
        key=lambda row: (row.person_id, row.establishment_id, row.spell_start)
    )
    return tuple(finished)


def year_basic(
    basic: Decimal,
    year: int,
    rates: WageRates,
    level_rates: LevelRates,
) -> Decimal:
    """Basic of one calendar year: 2025 unchanged; 2024 after one drift step.

    A year outside 2024 and 2025 refuses WAGE_YEAR_DOMAIN.
    """
    if year == STOCK_YEAR:
        return basic
    if year != WAGE_FIRST_YEAR:
        raise WorldRefusal("WAGE_YEAR_DOMAIN") from None
    drifted = money(
        Fraction(basic) / (Fraction(1) + level_rates.nominal_drift),
        CENT,
    )
    if drifted < rates.minimum:
        return rates.minimum
    return drifted


def _end(spell: Mapping[str, str]) -> str | None:
    value = spell.get("end", "")
    if not value:
        return None
    return value


def _open_december(spell: Mapping[str, str]) -> bool:
    return covers_month(spell["start"], _end(spell), STOCK_PERIOD)


def _donor_lists(
    reference: Sequence[Mapping[str, str]],
    mapping: Mapping[str, Employer],
    stock_group: Mapping[tuple[str, str], str],
    classes: Mapping[str, str],
) -> dict[tuple[str, str, str], list[tuple[str, str, Decimal, Decimal]]]:
    groups: dict[tuple[str, str, str], list[tuple[str, str, Decimal, Decimal]]] = {}
    for row in reference:
        key_ids = (row["person_id"], row["establishment_id"])
        employer = mapping.get(row["establishment_id"])
        group = stock_group.get(key_ids)
        band = classes.get(row["establishment_id"])
        if employer is None or group is None or band is None:
            raise WorldRefusal("PAY_CELL_MAPPING")
        bucket = (employer.activity, group, band)
        groups.setdefault(bucket, []).append(
            (
                row["person_id"],
                row["establishment_id"],
                Decimal(row["reference_net_qar"]),
                Decimal(row["reference_basic_qar"]),
            )
        )
    for bucket in groups:
        groups[bucket].sort(key=lambda item: (item[0], item[1]))
    return groups


def _draft_spell(
    seed: str,
    spell: Mapping[str, str],
    refs: Mapping[tuple[str, str], Mapping[str, str]],
    mapping: Mapping[str, Employer],
    classes: Mapping[str, str],
    donors: Mapping[tuple[str, str, str], list[tuple[str, str, Decimal, Decimal]]],
    level_rates: LevelRates,
) -> _Draft:
    person_id = spell["person_id"]
    establishment_id = spell["establishment_id"]
    start = spell["start"]
    group = spell["occupation_group"]
    if _open_december(spell):
        found = refs.get((person_id, establishment_id))
        if found is None:
            raise WorldRefusal(REFERENCE_KEYS)
        net = Decimal(found["reference_net_qar"])
        basic = Decimal(found["reference_basic_qar"])
    else:
        employer = mapping.get(establishment_id)
        band = classes.get(establishment_id)
        if employer is None or band is None:
            raise WorldRefusal("PAY_CELL_MAPPING")
        pool = donors.get((employer.activity, group, band), [])
        if not pool:
            raise WorldRefusal(LEVEL_UNAVAILABLE)
        index = _index(seed, person_id, establishment_id, start, len(pool))
        _donor_person, _donor_est, net, basic = pool[index]
    factor = _employer_factor(seed, establishment_id, level_rates)
    flat = _drawn(
        seed,
        ":".join((STREAM_FLAT, establishment_id)),
        level_rates.flat_scale_share,
    )
    return _Draft(
        person_id=person_id,
        establishment_id=establishment_id,
        spell_start=start,
        occupation_group=group,
        net=net,
        basic=LEVEL_CONTEXT.multiply(basic, factor),
        flat=flat,
    )


def _index(
    seed: str, person_id: str, establishment_id: str, start: str, size: int
) -> int:
    name = ":".join((STREAM_DONOR, person_id, establishment_id, start))
    digest = seed_digest(seed, name)
    return int.from_bytes(digest, "big") % size


def _employer_factor(
    seed: str, establishment_id: str, level_rates: LevelRates
) -> Decimal:
    rng = stream(seed, ":".join((STREAM_EMPLOYER, establishment_id)))
    z = Decimal(str(rng.gauss(0, 1)))
    scaled = LEVEL_CONTEXT.multiply(level_rates.employer_effect_sigma, z)
    return LEVEL_CONTEXT.exp(LEVEL_CONTEXT.quantize(scaled, FACTOR_QUANTUM))


def _drawn(seed: str, name: str, share: Fraction) -> bool:
    digest = seed_digest(seed, name)
    value = int.from_bytes(digest, "big")
    return Fraction(value, DIGEST_SPACE) < share


def _apply_flat_scale(
    seed: str, drafts: Sequence[_Draft], level_rates: LevelRates
) -> list[_Draft]:
    del seed, level_rates
    groups: dict[tuple[str, str], list[int]] = {}
    for index, draft in enumerate(drafts):
        if not draft.flat:
            continue
        groups.setdefault((draft.establishment_id, draft.occupation_group), []).append(
            index
        )
    updated = list(drafts)
    for members in groups.values():
        basics = sorted(updated[i].basic for i in members)
        middle = basics[(len(basics) - 1) // MEDIAN_DIVISOR]
        for i in members:
            current = updated[i]
            updated[i] = _Draft(
                person_id=current.person_id,
                establishment_id=current.establishment_id,
                spell_start=current.spell_start,
                occupation_group=current.occupation_group,
                net=current.net,
                basic=middle,
                flat=current.flat,
            )
    return updated


def _close_basic(
    seed: str, draft: _Draft, rates: WageRates, level_rates: LevelRates
) -> Decimal:
    floored = draft.basic if draft.basic > rates.minimum else rates.minimum
    rounded = money(Fraction(floored), CENT)
    if rounded >= HEAP_BELOW:
        return rounded
    if draft.flat:
        name = ":".join((STREAM_HEAP, draft.establishment_id, draft.occupation_group))
    else:
        name = ":".join(
            (
                STREAM_HEAP,
                draft.person_id,
                draft.establishment_id,
                draft.spell_start,
            )
        )
    if _drawn(seed, name, level_rates.heap_at_minimum):
        return HEAP_AMOUNT
    return rounded
