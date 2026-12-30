"""Written F19, F20 and X1 declarations; custodian-only, no tolerance selection."""

from dataclasses import dataclass

from eii_custodian.mobility.models import MobilityRefusal, SourceChain
from eii_custodian.mobility.visitors import (
    HealthZones,
    MonthShape,
    VisitorLevels,
    _year_text,
)
from eii_custodian.worldgen.employment.constants import FIT_MIN_SHAPE_ROWS

MUSEUM_SOURCE_ID = (
    "visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum"
)
HEALTH_SOURCE_ID = "visits_phcc/phcc-patient-visits-by-health-center-and-region"
HOTEL_SOURCE_ID = "hotels_muni/hotels-and-hotel-apartments-by-municipality"
# The roster's own word for each population. The declaration carries it beside the
# population that this task declares (decision 0062), and the outcome checks it.
DECLARED_GRAIN = "producer_declared_permitted_grain"
SOURCE_GRAIN = "source_own_geography"


@dataclass(frozen=True)
class MunicipalShareDeclaration:
    """F20 comparison metadata, without municipal labels or share values."""

    name: str
    source_id: str
    publisher: str
    dataset: str
    licence: str
    retrieval_date: str
    sha256: str
    digests: tuple[str, ...]
    period: str
    method: str
    version: str
    numerator: str
    comparison: str
    denominator: str
    population: str
    population_rule: str
    municipality_count: int
    units: str
    estimator: str


def declare_municipal_shares(
    levels: VisitorLevels, chain: SourceChain, period: str
) -> MunicipalShareDeclaration:
    """Record the allocated population, never municipal observations or a pass."""
    if (
        type(levels) is not VisitorLevels
        or type(chain) is not SourceChain
        or type(period) is not str
    ):
        raise MobilityRefusal("missing_calibration")
    if chain.sha256 not in levels.digests:
        raise MobilityRefusal("source_hash")
    if not levels.supply_shares:
        raise MobilityRefusal("missing_calibration")
    if tuple(code for code, _ in levels.supply_shares) != tuple(
        code for code, _ in levels.simulated_shares
    ):
        raise MobilityRefusal("missing_calibration")
    if _year_text(period) is None:
        raise MobilityRefusal("not_annual")
    return MunicipalShareDeclaration(
        name="inputs.visitor_municipal_shares",
        source_id=chain.source_id,
        publisher=chain.publisher,
        dataset=chain.dataset,
        licence=chain.licence,
        retrieval_date=chain.retrieval_date,
        sha256=chain.sha256,
        digests=levels.digests,
        period=period,
        method="document05.section9.F20",
        version="0062-r3",
        numerator="hotel and hotel-apartment facilities in each municipality",
        comparison=(
            "simulated mean daily visitors in each municipality, summed over allocated cells"
        ),
        denominator="all_simulated_visitors",
        population=(
            "municipalities in the level allocation, including those without lodging "
            "places that use all their public places; both shares use only this same "
            "set, with public facilities and simulated visitors each summed over it"
        ),
        population_rule=DECLARED_GRAIN,
        municipality_count=len(levels.supply_shares),
        units="share",
        estimator="exact",
    )


def municipal_share_outcome(declaration: object) -> str:
    """Validate the written F20 handoff; self-read evidence is still absent."""
    if type(declaration) is not MunicipalShareDeclaration:
        return "MISSING_DECLARATIONS"
    if not all(
        (
            declaration.name,
            declaration.source_id,
            declaration.publisher,
            declaration.dataset,
            declaration.licence,
            declaration.retrieval_date,
            declaration.sha256,
            declaration.digests,
            declaration.period,
            declaration.method,
            declaration.version,
            declaration.numerator,
            declaration.comparison,
            declaration.denominator,
            declaration.population,
            declaration.population_rule,
            declaration.municipality_count,
            declaration.units,
            declaration.estimator,
        )
    ):
        return "MISSING_DECLARATIONS"
    if (
        declaration.name != "inputs.visitor_municipal_shares"
        or declaration.source_id != HOTEL_SOURCE_ID
        or declaration.population_rule != DECLARED_GRAIN
    ):
        return "FIT_SPEC_MISSING"
    return "MISSING_INPUT"


@dataclass(frozen=True)
class VisitorMonthDeclaration:
    """Public complete-year shape compared with simulated monthly presence."""

    name: str
    source_id: str
    publisher: str
    dataset: str
    licence: str
    retrieval_date: str
    sha256: str
    digests: tuple[str, ...]
    years: tuple[int, ...]
    year: int
    method: str
    version: str
    numerator: str
    denominator: str
    population: str
    population_rule: str
    units: str
    estimator: str


@dataclass(frozen=True)
class HealthPresenceDeclaration:
    """Annual comparison population, with no zone labels or observations."""

    name: str
    source_id: str
    publisher: str
    dataset: str
    licence: str
    retrieval_date: str
    sha256: str
    digests: tuple[str, ...]
    period: str
    method: str
    version: str
    numerator: str
    comparison: str
    denominator: str
    population: str
    population_rule: str
    zone_count: int
    units: str
    estimator: str


def declare_visitor_month_shape(
    shape: MonthShape, chain: SourceChain, years: tuple[int, ...], year: int
) -> VisitorMonthDeclaration:
    """Record the caller's complete years, without selecting years or a tolerance."""
    if type(shape) is not MonthShape or type(chain) is not SourceChain:
        raise MobilityRefusal("missing_calibration")
    if shape.provenance != "Public":
        raise MobilityRefusal("missing_calibration")
    if chain.sha256 not in shape.digests:
        raise MobilityRefusal("source_hash")
    if type(year) is not int or year <= 0:
        raise MobilityRefusal("missing_calibration")
    if (
        type(years) is not tuple
        or not years
        or any(type(item) is not int or item <= 0 for item in years)
    ):
        raise MobilityRefusal("missing_calibration")
    if tuple(sorted(set(years))) != years:
        raise MobilityRefusal("missing_calibration")
    if year in years:
        raise MobilityRefusal("missing_calibration")
    return VisitorMonthDeclaration(
        name="inputs.visitor_month_shape",
        source_id=chain.source_id,
        publisher=chain.publisher,
        dataset=chain.dataset,
        licence=chain.licence,
        retrieval_date=chain.retrieval_date,
        sha256=chain.sha256,
        digests=shape.digests,
        years=years,
        year=year,
        method="decision0062.value7",
        version="0062-r3",
        numerator="visits of the month, summed over venues",
        denominator="visitor_year_total",
        population=(
            "public visits of the complete years, each year a row of twelve shares; "
            "simulated visitor presence by month of the simulated year"
        ),
        population_rule=DECLARED_GRAIN,
        units="shares",
        estimator="loo_median_gap",
    )


def declare_health_presence(
    health: HealthZones, chain: SourceChain
) -> HealthPresenceDeclaration:
    """Keep the annual comparison's source and coverage, never a zone observation."""
    if type(health) is not HealthZones or type(chain) is not SourceChain:
        raise MobilityRefusal("missing_calibration")
    if chain.sha256 not in health.digests:
        raise MobilityRefusal("source_hash")
    if not health.totals:
        raise MobilityRefusal("missing_calibration")
    return HealthPresenceDeclaration(
        name="inputs.health_presence_pairs",
        source_id=chain.source_id,
        publisher=chain.publisher,
        dataset=chain.dataset,
        licence=chain.licence,
        retrieval_date=chain.retrieval_date,
        sha256=chain.sha256,
        digests=health.digests,
        period=health.period,
        method="decision0062.value16",
        version="0062-r3",
        numerator="patient visits of the latest year summed by zone",
        comparison="simulated annual mean presence of the same zone and period",
        denominator="paired_eligible_zones",
        population="zones that hold a centre",
        population_rule=SOURCE_GRAIN,
        zone_count=len(health.totals),
        units="rank_correlation",
        estimator="average_rank_spearman",
    )


def visitor_month_outcome(declaration: object) -> str:
    """Validate the written F19 handoff; its numerical tolerance remains open."""
    if type(declaration) is not VisitorMonthDeclaration:
        return "MISSING_DECLARATIONS"
    if not all(
        (
            declaration.name,
            declaration.source_id,
            declaration.publisher,
            declaration.dataset,
            declaration.licence,
            declaration.retrieval_date,
            declaration.sha256,
            declaration.digests,
            declaration.years,
            declaration.year,
            declaration.method,
            declaration.version,
            declaration.numerator,
            declaration.denominator,
            declaration.population,
            declaration.population_rule,
            declaration.units,
            declaration.estimator,
        )
    ):
        return "MISSING_DECLARATIONS"
    if (
        declaration.name != "inputs.visitor_month_shape"
        or declaration.source_id != MUSEUM_SOURCE_ID
        or declaration.population_rule != DECLARED_GRAIN
    ):
        return "FIT_SPEC_MISSING"
    if len(declaration.years) < FIT_MIN_SHAPE_ROWS:
        return "UNSUPPORTED_COVERAGE"
    return "MISSING_TOLERANCE"


def health_presence_outcome(declaration: object) -> str:
    """Validate the written X1 handoff; no minimum zone count is invented."""
    if type(declaration) is not HealthPresenceDeclaration:
        return "MISSING_DECLARATIONS"
    if not all(
        (
            declaration.name,
            declaration.source_id,
            declaration.publisher,
            declaration.dataset,
            declaration.licence,
            declaration.retrieval_date,
            declaration.sha256,
            declaration.digests,
            declaration.period,
            declaration.method,
            declaration.version,
            declaration.numerator,
            declaration.comparison,
            declaration.denominator,
            declaration.population,
            declaration.population_rule,
            declaration.zone_count,
            declaration.units,
            declaration.estimator,
        )
    ):
        return "MISSING_DECLARATIONS"
    if (
        declaration.name != "inputs.health_presence_pairs"
        or declaration.source_id != HEALTH_SOURCE_ID
        or declaration.population_rule != SOURCE_GRAIN
    ):
        return "FIT_SPEC_MISSING"
    return "MISSING_TOLERANCE"
