"""Pay on the real output of the month walk (S4-T03, document 05 section 6).

The walk says who works where in which month. This piece hands its spells to
the pay levels and to the monthly rows, one month after the other, in the form
that `write_wage_feed` takes. It draws nothing of its own and changes no pay:
a December job keeps its own reference, every other spell takes the donor that
`spell_levels` gives it.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.worldgen.employment.constants import WINDOW_MONTHS
from eii_custodian.worldgen.employment.feed import spell_dates
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import Spell, SpellWalk
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.feed import WINDOW
from eii_custodian.worldgen.wages.months import (
    PRIVATE,
    SECTOR_REFUSAL,
    MonthRecord,
    month_records,
)
from eii_custodian.worldgen.wages.parts import WageRates
from eii_custodian.worldgen.wages.spell_levels import LevelRates, spell_levels

REGISTER_MONTHS = "WAGE_REGISTER_MONTHS"


@dataclass(frozen=True, repr=False)
class PayInputs:
    """What the pay of a walk needs besides the walk; nothing has a default."""

    reference: Sequence[Mapping[str, str]]
    housing: Mapping[str, str]
    employers: Sequence[Employer]
    policy: CoveragePolicy
    register_months: Sequence[RegisterMonth]
    rates: WageRates
    level_rates: LevelRates


def walk_jobs(walk: SpellWalk) -> tuple[dict[str, str], ...]:
    """Each spell once, with the dates that the employment feed gives it."""
    if any(spell.row["employer_sector"] != PRIVATE for spell in walk.spells):
        raise WorldRefusal(SECTOR_REFUSAL)
    return tuple(_job(spell) for spell in walk.spells)


def _job(spell: Spell) -> dict[str, str]:
    start, end = spell_dates(spell)
    return {
        "person_id": spell.row["person_id"],
        "establishment_id": spell.row["establishment_id"],
        "start": start,
        "end": end,
        "occupation_group": spell.row["occupation_group"],
        "employer_sector": spell.row["employer_sector"],
    }


def _staff(walk: SpellWalk, month: int) -> dict[str, list[Mapping[str, str]]]:
    """The rows of each company with an open spell in this month."""
    staff: dict[str, list[Mapping[str, str]]] = {}
    for spell in walk.spells:
        if spell.first <= month <= (spell.last or WINDOW_MONTHS):
            staff.setdefault(spell.row["establishment_id"], []).append(spell.row)
    return staff


def last_staffed(walk: SpellWalk) -> dict[str, list[Mapping[str, str]]]:
    """The last month with staff of each company that has none in December."""
    held: dict[str, list[Mapping[str, str]]] = {}
    for month in range(WINDOW_MONTHS, 0, -1):
        for company, rows in _staff(walk, month).items():
            held.setdefault(company, rows)
    december = _staff(walk, WINDOW_MONTHS)
    return {company: rows for company, rows in held.items() if company not in december}


def walk_pay(
    walk: SpellWalk, inputs: PayInputs, *, seed: str
) -> Iterator[tuple[MonthRecord, ...]]:
    """The pay of the covered jobs of the walk, January 2024 to December 2025."""
    if tuple(entry.month for entry in inputs.register_months) != WINDOW:
        raise WorldRefusal(REGISTER_MONTHS)
    jobs = walk_jobs(walk)
    december = [row for rows in _staff(walk, WINDOW_MONTHS).values() for row in rows]
    levels = {
        (level.person_id, level.establishment_id, level.spell_start): level
        for level in spell_levels(
            seed,
            jobs,
            inputs.reference,
            inputs.employers,
            december,
            last_staffed(walk),
            inputs.rates,
            inputs.level_rates,
        )
    }
    return (
        month_records(
            seed,
            entry.month,
            jobs,
            levels,
            inputs.housing,
            inputs.employers,
            inputs.policy,
            entry,
            inputs.rates,
            inputs.level_rates,
        )
        for entry in inputs.register_months
    )
