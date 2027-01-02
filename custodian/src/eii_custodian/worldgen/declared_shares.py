"""Pre-draw shares for the employment and residence producers (decision 0062)."""

from collections.abc import Collection, Mapping
from dataclasses import replace
from fractions import Fraction

from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.employment.constants import (
    FIRST_GENERATED_MONTH,
    WINDOW_MONTHS,
)
from eii_custodian.worldgen.employment.inputs import FlowRates, WorldRefusal
from eii_custodian.worldgen.employment.spells import FlowTable
from eii_custodian.worldgen.residence.classes import _share
from eii_custodian.worldgen.residence.parameters import (
    GROUPS,
    SHARE_PREFIX,
    HomesParameters,
)


def _allocation(
    *,
    numerator: str,
    denominator: str,
    population: str,
    eligibility: str,
) -> fit.ShareDeclaration:
    return fit.ShareDeclaration(
        numerator=numerator,
        denominator=denominator,
        target_population=population,
        unit="workers",
        weights="equal",
        conditional_independence="group total fixed before individual assignments",
        eligibility=eligibility,
        mechanism="deterministic_allocation",
        rounding="half_even",
    )


def _cell(n: int, target: Fraction, *, eligible: bool = True) -> fit.ShareCellSpec:
    # n counts workers. The fit rounds only the first share, then takes the balance.
    fit._check_share(n, target)
    return fit.ShareCellSpec(n, (target, 1 - target), eligible=eligible)


def _monthly_bases(table: FlowTable) -> tuple[int, ...]:
    # SpellWalk also has flows, but contains observations and is never an input.
    if type(table) is not FlowTable:
        raise fit.CalibrationFitError("FIT_INPUT")
    if tuple(f.month for f in table.flows) != tuple(range(1, WINDOW_MONTHS + 1)):
        raise fit.CalibrationFitError("FIT_REQUIRED_CHECK_MISSING")
    stocks = tuple(f.stock for f in table.flows)
    return (stocks[0], *stocks[:-1])


def declare_joiners(table: FlowTable, rates: FlowRates) -> fit.ShareFamily:
    """Declare the starts rule of spells._chain before any spell placement."""
    bases = _monthly_bases(table)
    openings = {month for month, _ in table.starts_above_rate}
    declaration = _allocation(
        numerator="spells started during the month",
        denominator="previous covered stock, opening balance for the unused first slot",
        population="monthly covered employment at wage.joiner_rate",
        eligibility=(
            "The first January has no prior stock and starts are unknown. "
            "Exclude openings above the rate (starts_above_rate) and the "
            "final December when topped up (added_in_december)."
        ),
    )
    cells = tuple(
        _cell(
            n,
            rates.joiner,
            eligible=month >= FIRST_GENERATED_MONTH
            and month not in openings
            and not (month == WINDOW_MONTHS and table.added_in_december),
        )
        for month, n in enumerate(bases, 1)
    )
    return fit.ShareFamily("JOINERS", declaration, cells)


def declare_leavers(table: FlowTable, rates: FlowRates) -> fit.ShareFamily:
    """The backward walk generates no ends after the last stock."""
    declaration = _allocation(
        numerator="spells ended during the month, including movers",
        denominator="previous covered stock, first January against its own stock",
        population="monthly covered employment at wage.leaver_rate",
        eligibility=(
            "All months except the final December, whose ends are never generated. "
            "The producer refuses companies closing within the window."
        ),
    )
    cells = tuple(
        _cell(n, rates.leaver, eligible=month < WINDOW_MONTHS)
        for month, n in enumerate(_monthly_bases(table), 1)
    )
    return fit.ShareFamily("LEAVERS", declaration, cells)


def declare_accommodation(
    parameters: HomesParameters, group_sizes: Mapping[str, int]
) -> fit.ShareFamily:
    """Use the same occupied group order and manifest shares as draw_classes."""
    shares = parameters.labour_accommodation_share
    if not group_sizes.keys() <= set(GROUPS).intersection(shares):
        raise WorldRefusal("homes_group_unknown")
    declaration = _allocation(
        numerator="workers assigned labour_accommodation in the occupation group",
        denominator="all workers in the occupation group, including unknown homes",
        population=f"employment feed workers by occupation at {SHARE_PREFIX}",
        eligibility=(
            "All occupied groups. Only known homes enter the shuffle. "
            "The producer refuses an infeasible allocation."
        ),
    )
    cells = tuple(
        _cell(group_sizes[group], _share(shares[group]))
        for group in sorted(group_sizes)
    )
    return fit.ShareFamily("ACCOMMODATION", declaration, cells)


def declare_staleness(
    parameters: HomesParameters, moved: Collection[str]
) -> fit.ShareFamily:
    """Use the movers and the one national share of residence.months.stale_movers."""
    if isinstance(moved, str) or len(set(moved)) != len(moved):
        raise WorldRefusal("homes_month_type")
    declaration = _allocation(
        numerator="movers who keep the previous home",
        denominator="persons in labour accommodation who changed employer in the window",
        population="movers of the employment feed at res.address_staleness",
        eligibility=(
            "Each mover once, by the last two employers. Movers whose two homes share "
            "one cell stay in. Nobody else moves, so December alone has no movers."
        ),
    )
    cells = (_cell(len(moved), _share(parameters.address_staleness)),)
    return fit.ShareFamily("STALENESS", declaration, cells)


def declare_employment_gender(spec: fit.EmploymentGenderSpec) -> fit.ShareFamily | str:
    """Bind December denominators to the admitted private mix in source-cell order."""
    declaration = fit.ShareDeclaration(
        numerator="workers drawn in the gender category within occupation and activity",
        denominator="December stock with gender drawn in that occupation and activity",
        target_population=spec.population,
        unit="workers",
        weights="equal",
        conditional_independence="independent draws given occupation group and activity",
        eligibility=(
            "Each December worker once. A mover keeps the first draw across spells, "
            "so earlier spells supply no additional observations."
        ),
        mechanism="iid_equal_weight",
    )
    return fit.employment_gender_family(replace(spec, declaration=declaration))


def declare_nationality(
    public_by_activity: Mapping[str, Fraction] | None = None,
) -> str:
    """Stock and spells use one mix across activities (decision 0062 item 2)."""
    return "MISMATCHED_POPULATION"
