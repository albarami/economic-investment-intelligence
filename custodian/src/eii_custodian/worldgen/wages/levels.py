"""Exact A2 money arithmetic (decision 0051 items 1 to 4)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise

from eii_custodian.worldgen.calibration.further import FurtherTable
from eii_custodian.worldgen.calibration.selection import Selection
from eii_custodian.worldgen.calibration.values import DeclaredFormat, rounded_median
from eii_custodian.worldgen.employment.constants import (
    MEDIAN_DIVISOR,
    PAY_CENTS_LIMIT,
    PAY_CENTS_PER_QAR,
    PAY_LOWER_PERCENTILE,
    PAY_PERCENTILE_SCALE,
    PAY_SIZE_CLASSES,
    PAY_UPPER_PERCENTILE,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal


def money(value: Fraction, quantum: Decimal) -> Decimal:
    """Half-even money, with a declared decimal quantum compatible with DAT-43."""
    if not isinstance(value, Fraction):
        raise WorldRefusal("PAY_REFERENCE_DOMAIN")
    if not isinstance(quantum, Decimal) or quantum not in (
        Decimal("1"),
        Decimal("0.1"),
        Decimal("0.01"),
    ):
        raise WorldRefusal("PAY_REFERENCE_DOMAIN")
    # Dimensionless count of monetary quanta, rounded exactly (no Decimal division).
    ticks = round(value / Fraction(quantum))
    # QAR/month, constructed from integer cents without context-sensitive arithmetic.
    cents = ticks * int(quantum * PAY_CENTS_PER_QAR)
    if cents <= 0 or cents >= PAY_CENTS_LIMIT:
        raise WorldRefusal("PAY_REFERENCE_DOMAIN")
    return Decimal(f"{cents // PAY_CENTS_PER_QAR}.{cents % PAY_CENTS_PER_QAR:02d}")


def exact_median(
    values: Sequence[Fraction], *, require_pinned: bool = False
) -> Fraction:
    """Exact QAR/month median; optionally require coincident central values."""
    if not values:
        raise WorldRefusal("PAY_REFERENCE_DOMAIN")
    ordered = sorted(values)
    # Job index is dimensionless; central amounts and their average are QAR/month.
    middle = len(ordered) // MEDIAN_DIVISOR
    upper = ordered[middle]
    lower = upper if len(ordered) % MEDIAN_DIVISOR else ordered[middle - 1]
    if require_pinned and lower != upper:
        raise WorldRefusal("PAY_MEDIAN")
    return (lower + upper) / MEDIAN_DIVISOR


def repair_median(
    candidates: list[Fraction],
    target: Decimal,
    quantum: Decimal,
    declared: DeclaredFormat,
) -> list[Decimal]:
    """Return sorted money with the original cell's exact central target pinned."""
    if not candidates or not target.is_finite() or target <= 0:
        raise WorldRefusal("PAY_REFERENCE_DOMAIN")
    if money(Fraction(target), quantum) != target:
        raise WorldRefusal("PAY_REFERENCE_DOMAIN")
    ordered = sorted(candidates)
    # Job index (dimensionless); central average and shift are QAR/month.
    middle = len(ordered) // MEDIAN_DIVISOR
    center = exact_median(ordered)
    shift = Fraction(target) - center
    result = [money(value + shift, quantum) for value in ordered]
    result[middle] = target
    if not len(result) % MEDIAN_DIVISOR:
        result[middle - 1] = target
    if rounded_median(result, declared) != target:
        raise WorldRefusal("PAY_MEDIAN")
    return result


SpreadKey = tuple[str, str, str]
Series = tuple[tuple[Fraction, Fraction], ...]


@dataclass(frozen=True, repr=False)
class PayFormat:
    quantum: Decimal
    unit: str
    percentiles: tuple[str, ...]
    size_classes: Mapping[str, str]


@dataclass(frozen=True, repr=False)
class FitSpec:
    estimator: str
    population: str
    period: str
    ratio_definition: str
    tolerance_ref: str


@dataclass(frozen=True, repr=False)
class MeanAdmission:
    """S4-T11 confirmation, tied to a selected source and its category, not a value."""

    source_id: str
    category: str
    basis: str
    population: str
    period: str
    dimension: str
    members: tuple[str, ...]
    confirmed: bool


def require_fit(fit: FitSpec | None) -> FitSpec:
    if (
        fit is None
        or not all((fit.estimator, fit.ratio_definition, fit.tolerance_ref))
        or (fit.population != "covered_private" or fit.period != "2025-12")
    ):
        raise WorldRefusal("PAY_FIT_SPEC_MISSING")
    return fit


def spread_series(
    table: FurtherTable, spec: PayFormat, needed: set[SpreadKey]
) -> dict[tuple[SpreadKey, str], Series]:
    """Consume load_further's declared columns; enforce the extra A2 constraints."""
    money(Fraction(1), spec.quantum)
    if (
        spec.unit != "QAR/month"
        or table.period != "2025-12"
        or table.population != "covered_private"
    ):
        raise WorldRefusal("PAY_SPREAD_INVALID")
    if set(spec.size_classes.values()) != PAY_SIZE_CLASSES or len(
        spec.size_classes
    ) != len(PAY_SIZE_CLASSES):
        raise WorldRefusal("PAY_CELL_MAPPING")
    try:
        quantiles = tuple(
            Fraction(int(p[1:]), PAY_PERCENTILE_SCALE)
            for p in spec.percentiles
            if len(p) == len(PAY_LOWER_PERCENTILE) and p.startswith("p")
        )
        if (
            len(quantiles) != len(spec.percentiles)
            or not quantiles
            or quantiles[0]
            != Fraction(int(PAY_LOWER_PERCENTILE[1:]), PAY_PERCENTILE_SCALE)
            or quantiles[-1]
            != Fraction(int(PAY_UPPER_PERCENTILE[1:]), PAY_PERCENTILE_SCALE)
            or any(a >= b for a, b in pairwise(quantiles))
        ):
            raise WorldRefusal("PAY_SPREAD_INVALID")
        kinds = (
            "occupation_group",
            "activity",
            "size",
            "measure",
            "percentile",
            "amount",
        )
        names = {}
        for kind in kinds:
            found = [c.name for c in table.columns if c.kind == kind]
            if len(found) != 1:
                raise WorldRefusal("PAY_SPREAD_INVALID")
            names[kind] = found[0]
        groups: dict[tuple[SpreadKey, str], dict[str, Fraction]] = {}
        for row in table.rows:
            basis = row[names["measure"]]
            if basis == "mean":
                continue
            if basis not in ("basic", "net"):
                raise WorldRefusal("PAY_SPREAD_INVALID")
            band = spec.size_classes.get(row[names["size"]])
            if band is None:
                raise WorldRefusal("PAY_CELL_MAPPING")
            key = (row[names["occupation_group"]], row[names["activity"]], band)
            if key not in needed:
                continue
            amount = row[names["amount"]]
            if amount in ("", "suppressed"):
                raise WorldRefusal("PAY_SPREAD_UNAVAILABLE")
            value = Fraction(amount)  # QAR/month, exact rational source amount.
            pct = row[names["percentile"]]
            bucket = groups.setdefault((key, basis), {})
            if pct in bucket or pct not in spec.percentiles or value <= 0:
                raise WorldRefusal("PAY_SPREAD_INVALID")
            bucket[pct] = value
        result = {}
        for key in sorted(needed):
            for basis in ("basic", "net"):
                found_bucket = groups.get((key, basis))
                if not found_bucket:
                    raise WorldRefusal("PAY_SPREAD_UNAVAILABLE")
                if set(found_bucket) != set(spec.percentiles):
                    raise WorldRefusal("PAY_SPREAD_INVALID")
                values = tuple(found_bucket[p] for p in spec.percentiles)
                if any(a > b for a, b in pairwise(values)):
                    raise WorldRefusal("PAY_SPREAD_INVALID")
                result[key, basis] = tuple(zip(quantiles, values, strict=True))
        return result
    except WorldRefusal:
        raise
    except (ValueError, KeyError, ArithmeticError):
        raise WorldRefusal("PAY_SPREAD_INVALID") from None


def interpolate(series: Series, rank: Fraction) -> Fraction:
    """Flat tails and linear interpolation; ranks dimensionless, values QAR/month."""
    if rank <= series[0][0]:
        return series[0][1]
    for (p, value), (q, next_value) in pairwise(series):
        if rank <= q:
            # Dimensionless interval position times a QAR/month difference.
            return value + (rank - p) / (q - p) * (next_value - value)
    return series[-1][1]


def apply_means(
    values: dict[str, dict[str, Fraction]],
    selection: Selection,
    admissions: Sequence[MeanAdmission],
    memberships: Mapping[str, SpreadKey],
) -> None:
    """Scale admitted Public margins in source/key order; no private override."""
    seen = set()
    for admission in sorted(
        admissions, key=lambda a: (a.source_id, a.category, a.basis)
    ):
        token = (admission.source_id, admission.category, admission.basis)
        if token in seen:
            raise WorldRefusal("PAY_MEAN_INVALID")
        seen.add(token)
        if (
            not admission.confirmed
            or admission.basis not in ("basic", "net")
            or admission.period != "2025-12"
            or admission.population != "covered_private"
            or admission.dimension not in ("activity", "occupation")
            or not admission.members
        ):
            raise WorldRefusal("PAY_MEAN_COMPATIBILITY")
        anchors = [
            a
            for a in selection.anchors
            if a.consumer == "pay"
            and a.source_id == admission.source_id
            and a.group == admission.category
            and a.measure == "monthly_average_wage"
        ]
        if len(anchors) != 1 or anchors[0].origin != "public":
            raise WorldRefusal("PAY_MEAN_PRIORITY")
        anchor = anchors[0]
        if (
            anchor.period != admission.period
            or anchor.population != admission.population
            or anchor.chain is None
            or not anchor.chain.complete()
        ):
            raise WorldRefusal("PAY_MEAN_COMPATIBILITY")
        dimension = 1 if admission.dimension == "activity" else 0
        persons = sorted(
            p
            for p, group in memberships.items()
            if group[dimension] in admission.members
        )
        if not persons:
            raise WorldRefusal("PAY_MEAN_COMPATIBILITY")
        # QAR/month arithmetic mean; target/mean is dimensionless.
        mean = sum((values[p][admission.basis] for p in persons), Fraction()) / len(
            persons
        )
        target = Fraction(anchor.value)
        if target <= 0 or mean <= 0:
            raise WorldRefusal("PAY_REFERENCE_DOMAIN")
        ratio = target / mean
        for person in persons:
            values[person][admission.basis] *= ratio


def remeasure_means(
    values: Mapping[str, Mapping[str, Fraction]],
    admissions: Sequence[MeanAdmission],
    memberships: Mapping[str, SpreadKey],
) -> tuple[Fraction, ...]:
    """Internal final means for S4-T12, never serialized or logged as checks."""
    measured = []
    for admission in sorted(
        admissions, key=lambda a: (a.source_id, a.category, a.basis)
    ):
        dimension = 1 if admission.dimension == "activity" else 0
        persons = [
            p
            for p, group in memberships.items()
            if group[dimension] in admission.members
        ]
        # QAR/month, including every overlapping supported margin after repair.
        measured.append(
            sum((values[p][admission.basis] for p in persons), Fraction())
            / len(persons)
        )
    return tuple(measured)
