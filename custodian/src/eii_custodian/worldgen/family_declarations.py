"""Written declarations of nationality, public size and public means (S4-T11)."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import TYPE_CHECKING

from eii_custodian.worldgen.employment.constants import STOCK_PERIOD
from eii_custodian.worldgen.wages.levels import MeanAdmission

if TYPE_CHECKING:
    from eii_custodian.worldgen.calibration.fit import FitPlan, ShareDeclaration

NATIONALITY_NAME = "inputs.nationality_mix"
SIZE_NAME = "inputs.public_size.compatibility"
MEAN_NAME = "inputs.public_mean.admissions"
NATIONALITY_NUMERATOR = "workers drawn in the nationality group"
NATIONALITY_DENOMINATOR = (
    "all synthetic private workers of the draw, one mix for every activity"
)
NATIONALITY_POPULATION = (
    "December private stock and later spell starters from one mix for all activities"
)
NATIONALITY_INDEPENDENCE = (
    "the worker group does not depend on activity, occupation or employer"
)
NATIONALITY_ELIGIBILITY = (
    "Each December worker once. A mover keeps the first draw. "
    "A new starter is drawn from the same mix."
)
SIZE_NUMERATOR = "units of the source measure in the source class"
SIZE_DENOMINATOR = "all units of the source measure in the activity cell"
SIZE_METHOD = "same_seven_public_classes"
MEAN_NUMERATOR = "sum of final covered pay on the admitted basis in the category"
MEAN_DENOMINATOR = "covered workers of the admitted category"
MEAN_METHOD = "remeasured_final_mean"
SIZE_MEASURES = frozenset({"employees", "establishments"})
FAMILIES = frozenset({"NATIONALITY", "SIZE", "MEANS"})


@dataclass(frozen=True, repr=False)
class NationalityDrawDeclaration:
    """The nationality draw as the stock and spells actually run it."""

    name: str
    declaration: object
    period: str
    public_grain: str


@dataclass(frozen=True, repr=False)
class PublicSizeDeclaration:
    """inputs.public_size.compatibility: source classes, measure, grain and method.

    The method is the estimator of the roster, value 1 of decision 0062: in each
    activity cell the share of every class of the Public table, in its own classes
    and measure, against the world's share of the same class.
    """

    name: str
    source_classes: tuple[str, ...]
    measure: str
    numerator: str
    denominator: str
    population: str
    period: str
    world_measure: str
    method: str


@dataclass(frozen=True, repr=False)
class PublicMeanDeclaration:
    """Public mean admission plus the numerator, denominator and method it lacked."""

    name: str
    admission: MeanAdmission
    numerator: str
    denominator: str
    method: str


def _share_declaration() -> type[ShareDeclaration]:
    from eii_custodian.worldgen.calibration.fit import ShareDeclaration

    return ShareDeclaration


def declare_nationality_draw() -> NationalityDrawDeclaration:
    """Declare the one national mix that stock.py and spells.py actually draw."""
    share_cls = _share_declaration()
    return NationalityDrawDeclaration(
        NATIONALITY_NAME,
        share_cls(
            numerator=NATIONALITY_NUMERATOR,
            denominator=NATIONALITY_DENOMINATOR,
            target_population=NATIONALITY_POPULATION,
            unit="workers",
            weights="equal",
            conditional_independence=NATIONALITY_INDEPENDENCE,
            eligibility=NATIONALITY_ELIGIBILITY,
            mechanism="iid_equal_weight",
            categories=("qatari", "non_qatari"),
        ),
        STOCK_PERIOD,
        "activity",
    )


def declare_public_size(
    *,
    source_classes: tuple[str, ...],
    measure: str,
    population: str,
    period: str,
    world_measure: str,
) -> PublicSizeDeclaration:
    """Record the source classes and measure; invent no mapping and no count."""
    return PublicSizeDeclaration(
        SIZE_NAME,
        source_classes,
        measure,
        SIZE_NUMERATOR,
        SIZE_DENOMINATOR,
        population,
        period,
        world_measure,
        SIZE_METHOD,
    )


def declare_public_mean(admission: MeanAdmission) -> PublicMeanDeclaration:
    """Hold the admission; add only numerator, denominator and method."""
    return PublicMeanDeclaration(
        MEAN_NAME,
        admission,
        MEAN_NUMERATOR,
        MEAN_DENOMINATOR,
        MEAN_METHOD,
    )


def _empty(value: object) -> bool:
    return value is None or value == "" or value == ()


def nationality_draw_outcome(declaration: object) -> str:
    """A complete draw declaration still mismatches the public activity share."""
    from eii_custodian.worldgen.calibration.fit import declaration_gap

    share_cls = _share_declaration()
    if type(declaration) is not NationalityDrawDeclaration:
        return "MISSING_DECLARATIONS"
    inner = declaration.declaration
    if type(inner) is not share_cls:
        return "MISSING_DECLARATIONS"
    if inner.mechanism not in {
        "iid_equal_weight",
        "without_replacement",
        "deterministic_allocation",
    }:
        return "MISSING_METHOD"
    if declaration.name != NATIONALITY_NAME or any(
        _empty(getattr(declaration, field.name))
        for field in fields(declaration)
        if field.name != "declaration"
    ):
        return "MISSING_DECLARATIONS"
    if declaration_gap(inner) is not None:
        return "MISSING_DECLARATIONS"
    if inner.denominator != NATIONALITY_DENOMINATOR:
        return "MISSING_DECLARATIONS"
    if declaration.period != STOCK_PERIOD:
        return "MISMATCHED_PERIOD"
    # The public check is the Qatari share by activity; the draw is one mix.
    return "MISMATCHED_POPULATION"


def public_size_declaration_outcome(
    declaration: object,
    *,
    source_classes: tuple[str, ...],
    source_measure: str,
    source_population: str,
    source_period: str,
) -> str | None:
    """None means the written size declaration matches the source grain."""
    if type(declaration) is not PublicSizeDeclaration:
        return "MISSING_DECLARATIONS"
    if declaration.method != SIZE_METHOD:
        return "MISSING_METHOD"
    if declaration.name != SIZE_NAME or any(
        _empty(getattr(declaration, field.name)) for field in fields(declaration)
    ):
        return "MISSING_DECLARATIONS"
    if (
        declaration.measure not in SIZE_MEASURES
        or declaration.world_measure != declaration.measure
        or declaration.measure != source_measure
        or declaration.numerator != SIZE_NUMERATOR
        or declaration.denominator != SIZE_DENOMINATOR
    ):
        return "MISSING_DECLARATIONS"
    if declaration.source_classes != source_classes:
        return "FIT_PUBLIC_SIZE_REBANDING"
    if declaration.population != source_population:
        return "MISMATCHED_POPULATION"
    if declaration.period != source_period:
        return "MISMATCHED_PERIOD"
    return None


def public_mean_declaration_outcome(
    declaration: object,
    *,
    source_population: str,
    source_period: str,
    source_denominator: str,
) -> str | None:
    """None means the written mean declaration matches the source grain."""
    if type(declaration) is not PublicMeanDeclaration:
        return "MISSING_DECLARATIONS"
    if type(declaration.admission) is not MeanAdmission:
        return "MISSING_DECLARATIONS"
    if declaration.method != MEAN_METHOD:
        return "MISSING_METHOD"
    if declaration.name != MEAN_NAME or any(
        _empty(getattr(declaration, field.name))
        for field in fields(declaration)
        if field.name != "admission"
    ):
        return "MISSING_DECLARATIONS"
    if not declaration.admission.confirmed:
        return "MISSING_DECLARATIONS"
    if (
        declaration.numerator != MEAN_NUMERATOR
        or declaration.denominator != source_denominator
    ):
        return "MISSING_DECLARATIONS"
    if declaration.admission.population != source_population:
        return "MISMATCHED_POPULATION"
    if declaration.admission.period != source_period:
        return "MISMATCHED_PERIOD"
    return None


def _mean_key(admission: MeanAdmission) -> tuple[str, str, str]:
    return admission.source_id, admission.category, admission.basis


def public_means_gap(
    declared: tuple[PublicMeanDeclaration, ...],
    admitted: tuple[MeanAdmission, ...],
) -> str | None:
    """None when each mean of the run is declared once, for its own admission."""
    held = {_mean_key(item.admission): item for item in declared}
    run = {_mean_key(item): item for item in admitted}
    if (
        not run
        or len(held) != len(declared)
        or len(run) != len(admitted)
        or set(held) != set(run)
    ):
        return "MISSING_DECLARATIONS"
    for key, admission in run.items():
        gap = public_mean_declaration_outcome(
            held[key],
            source_population=admission.population,
            source_period=admission.period,
            source_denominator=MEAN_DENOMINATOR,
        )
        if gap is not None:
            return gap
        if held[key].admission != admission:
            return "MISSING_DECLARATIONS"
    return None


def undeclared_families(plan: FitPlan) -> frozenset[str]:
    """The checks whose values may not be read: no written declaration is held."""
    return missing_families(
        plan.nationality_draw, plan.public_size_declaration, plan.public_means
    )


def missing_families(
    draw: object, size: object, means: tuple[object, ...]
) -> frozenset[str]:
    """The families for which this set of declarations holds nothing."""
    held = {
        "NATIONALITY": draw is not None,
        "SIZE": size is not None,
        "MEANS": bool(means),
    }
    return frozenset(name for name, declared in held.items() if not declared)
