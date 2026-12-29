"""Frozen conditional-family declarations for S4-T12; custodian-only statistics.

Public anchor counts and ASSUMED transfers are separate. None of these records
is a calibration-manifest scalar or a release row. No person/record key exists.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from eii_custodian.mobility.door import number, read_json, text, typed_mapping, whole
from eii_custodian.mobility.inputs import ANCHOR_ROLE, admit_anchor, fold_age
from eii_custodian.mobility.models import (
    COUNT_QUANTUM,
    EXACT,
    ArrivalsAnchor,
    MobilityRefusal,
    NationalityCount,
    SourceChain,
)
from eii_custodian.mobility.splits import allocate


@dataclass(frozen=True)
class DeclarationContext:
    """Counts here are pre-panel persons or person-trips, before vehicle conversion."""

    period: str
    geography: str
    total: Decimal
    flow: bool
    denominator_unit: str
    basis: str = "pre_panel"
    mechanism: str = "deterministic_allocation"
    table: str = "movement"
    dimensions: tuple[str, ...] = ()


@dataclass(frozen=True)
class MovementDeclaration:
    """A family frozen before fit numerators, with its exact construction rule."""

    name: str
    context: DeclarationContext
    weights: tuple[tuple[str, Decimal | Fraction], ...]
    source: SourceChain | None
    anchor_status: str
    transfer_status: str
    target_geography: str
    target_population: str
    numerator: str
    denominator: str
    written_unit: str
    independence: str
    mechanism: str = "deterministic_allocation"
    rule: str = "A"
    quantum: Decimal = COUNT_QUANTUM
    rounding: str = "HALF_UP total integerisation; largest remainder; earlier declared value wins ties"
    unit_weights: str = (
        "equal pre-panel units; panel and expansion are separate projections"
    )
    eligibility: str = "all declared cells before fit; count-table active panel minimum"
    omission: str = (
        "presence parent requires all three segments; flow parent requires its kept row"
    )
    method: str = "SYN-89"
    version: str = "0062-r3"
    contributors: tuple[tuple[str, str, Decimal], ...] = ()
    source_period: str = ""
    international_mechanism: InternationalMechanism | None = None

    @property
    def tie_order(self) -> tuple[str, ...]:
        return tuple(name for name, _weight in self.weights)

    def expected(self) -> tuple[tuple[str, Decimal | Fraction], ...]:
        """Expected pre-panel count in persons/person-trips, never expanded counts."""
        if self.rule == "exact":
            return tuple((name, weight) for name, weight in self.weights if weight > 0)
        return allocate(self.context.total, self.weights, self.quantum)

    def project(
        self, expanded: Decimal, panel_devices: int
    ) -> tuple[tuple[str, Decimal], ...]:
        """Expected written count in expanded persons/person-trips after panel projection."""
        if type(panel_devices) is not int or panel_devices <= 0:
            raise MobilityRefusal("FIT_UNDEFINED")
        panels = allocate(Decimal(whole(panel_devices)), self.weights, Decimal(1))
        return allocate(number(expanded), panels, COUNT_QUANTUM)

    def check_pre_panel(
        self, observed: tuple[tuple[str, Decimal | Fraction], ...]
    ) -> None:
        """Exact Rule A construction check. No fitted allowance or iid claim."""
        if observed != self.expected():
            raise MobilityRefusal("FIT_EXACT_MISMATCH")


def _context(value: DeclarationContext, *, exact: bool = False) -> None:
    if type(value) is not DeclarationContext:
        raise MobilityRefusal("person_row")
    if not value.period or not value.geography:
        raise MobilityRefusal("MISSING_DECLARATIONS")
    text(value.period)
    text(value.geography)
    if value.table != "movement" or value.dimensions != ():
        raise MobilityRefusal("FIT_RECORD_JOIN_FORBIDDEN")
    if value.mechanism != "deterministic_allocation":
        raise MobilityRefusal("MISSING_METHOD")
    if (
        value.basis != "pre_panel"
        or type(value.flow) is not bool
        or value.denominator_unit != ("person_trips" if value.flow else "persons")
    ):
        raise MobilityRefusal("MISSING_METHOD")
    if (
        type(value.total) is not Decimal
        or not value.total.is_finite()
        or number(value.total) <= 0
        or (not exact and EXACT.remainder(value.total, COUNT_QUANTUM) != 0)
    ):
        raise MobilityRefusal("FIT_UNDEFINED")


def _population(
    chain: SourceChain,
    context: DeclarationContext,
    kind: str,
    weights: tuple[tuple[str, Decimal], ...],
) -> MovementDeclaration:
    _context(context)
    document = typed_mapping(
        read_json(chain.payload.decode("utf-8"), "lineage_altered")
    )
    if document.keys() - {"ages", "genders", "period"}:
        raise MobilityRefusal("joining_key")
    source_period = document.get("period")
    if source_period is None and chain.source_id == "invented_pop_muni_age_sex":
        source_period = context.period
    if not isinstance(source_period, str) or not source_period:
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if source_period != context.period:
        raise MobilityRefusal("MISMATCHED_PERIOD")
    return MovementDeclaration(
        f"inputs.movement_{kind}_split",
        context,
        weights,
        chain,
        "ANCHORED",
        "ASSUMED",
        "origin_municipality" if context.flow else "cell_municipality",
        "municipal population mix transferred to person trips"
        if context.flow
        else "municipal population mix transferred to all three presence segments",
        f"pre-panel {context.denominator_unit} in the declared {kind} category",
        f"all pre-panel {context.denominator_unit} of the cell",
        "expanded_person_trips" if context.flow else "expanded_persons",
        "no_iid_claim; municipal mix independent of activity and clock",
        source_period=source_period,
    )


def declare_movement_age_split(
    chain: SourceChain,
    context: DeclarationContext,
) -> MovementDeclaration:
    """Sum whole source intervals; under-15 is other, never a seventh age band."""
    _context(context)
    if type(chain) is not SourceChain:
        raise MobilityRefusal("person_row")
    ages, _genders = admit_anchor(ANCHOR_ROLE, chain)
    folded = fold_age(ages)
    rows = tuple(row for row in ages if row.municipality == context.geography)
    if context.geography not in folded or not any(
        row.label.split("-")[-1].isdigit() and int(row.label.split("-")[-1]) < 15
        for row in rows
    ):
        raise MobilityRefusal("MISSING_DECLARATIONS")
    return _population(chain, context, "age", tuple(folded[context.geography].items()))


def declare_movement_gender_split(
    chain: SourceChain,
    context: DeclarationContext,
) -> MovementDeclaration:
    """The source's male/female totals, summed over its own age categories only."""
    from eii_custodian.mobility.inputs import fold_gender
    from eii_custodian.mobility.models import GENDER_VALUES

    _context(context)
    if type(chain) is not SourceChain:
        raise MobilityRefusal("person_row")
    _ages, genders = admit_anchor(ANCHOR_ROLE, chain)
    folded = fold_gender(genders)
    if context.geography not in folded:
        raise MobilityRefusal("MISSING_DECLARATIONS")
    weights = tuple((name, folded[context.geography][name]) for name in GENDER_VALUES)
    if not all(
        any(
            row.label == name and row.municipality == context.geography
            for row in genders
        )
        for name in GENDER_VALUES
    ):
        raise MobilityRefusal("MISSING_DECLARATIONS")
    return _population(chain, context, "gender", weights)


def declare_movement_nationality_split(
    nationality: tuple[NationalityCount, ...],
    parts: Mapping[str, Mapping[str, Decimal]],
    context: DeclarationContext,
    *,
    groups: tuple[str, ...],
) -> MovementDeclaration:
    """Exact contributing-zone identity; no Public nationality target or redraw."""
    from eii_custodian.mobility.splits import _check_contributions, _nationality_weights

    _context(context, exact=True)
    if (
        type(groups) is not tuple
        or not groups
        or any(type(group) is not str or not group.strip() for group in groups)
        or len(set(groups)) != len(groups)
        or set(groups) & {"international_visitors", "other"}
    ):
        raise MobilityRefusal("nationality_not_in_list")
    _check_contributions(parts, nationality)
    for row in nationality:
        if row.group not in groups:
            raise MobilityRefusal("nationality_not_in_list")
    if any(count > 0 for count in parts.get("visitor", {}).values()):
        raise MobilityRefusal("MISSING_METHOD")
    weights = _nationality_weights(parts, nationality)
    if sum((v for _name, v in weights), Fraction(0)) != context.total:
        raise MobilityRefusal("FIT_EXACT_MISMATCH")
    return MovementDeclaration(
        "inputs.movement_nationality_split",
        context,
        weights,
        None,
        "ASSUMED",
        "ASSUMED",
        "origin_zone_contributions",
        "the aggregate simulated people or person trips contributing to this cell",
        f"contributing group {context.denominator_unit}",
        f"all contributing {context.denominator_unit}",
        "expanded_person_trips" if context.flow else "expanded_persons",
        "no_independence_law; within-zone group mixing is assumed",
        mechanism="aggregation",
        rule="exact",
        contributors=tuple(
            (kind, zone, count)
            for kind, zones in sorted(parts.items())
            for zone, count in sorted(zones.items())
        ),
    )


@dataclass(frozen=True)
class AssumedParameter:
    """An explicit conversion/allocation assumption, with range and sweep."""

    value: Decimal
    bounds: tuple[Decimal, Decimal]
    sweep: tuple[Decimal, ...]

    def checked(self) -> Decimal:
        if (
            type(self.bounds) is not tuple
            or len(self.bounds) != 2
            or type(self.sweep) is not tuple
        ):
            raise MobilityRefusal("MISSING_DECLARATIONS")
        values = (*self.bounds, self.value, *self.sweep)
        if any(type(v) is not Decimal or not v.is_finite() for v in values):
            raise MobilityRefusal("MISSING_DECLARATIONS")
        for value in values:
            number(value)
        low, high = self.bounds
        if low < 0 or low > high or not low <= self.value <= high or not self.sweep:
            raise MobilityRefusal("MISSING_DECLARATIONS")
        if not {low, high, self.value}.issubset(self.sweep) or any(
            not low <= v <= high for v in self.sweep
        ):
            raise MobilityRefusal("MISSING_DECLARATIONS")
        return self.value


@dataclass(frozen=True)
class InternationalMechanism:
    """The caller must record the owner's source/table/period choice; no default choice."""

    source_choice: tuple[str, str, str] | None = None
    cell_share: AssumedParameter | None = None
    duration: AssumedParameter | None = None
    trips_per_arrival: AssumedParameter | None = None
    mechanism: str = "deterministic_allocation"
    source_denominator: str = "one_source_table_arrivals"


def declare_international_visitors(
    anchor: ArrivalsAnchor,
    context: DeclarationContext,
    mechanism: InternationalMechanism | None = None,
) -> MovementDeclaration:
    """Declare all-persons/all-person-trips denominator, never arrivals as stock."""
    from datetime import date

    from eii_custodian.mobility.inputs import admit_arrivals_anchor

    _context(context)
    if mechanism is None:
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if (
        type(anchor) is not ArrivalsAnchor
        or type(mechanism) is not InternationalMechanism
    ):
        raise MobilityRefusal("person_row")
    unused = mechanism.duration if context.flow else mechanism.trips_per_arrival
    if unused is not None:
        if type(unused) is not AssumedParameter:
            raise MobilityRefusal("person_row")
        unused.checked()
    if anchor != admit_arrivals_anchor(anchor.source):
        raise MobilityRefusal("lineage_altered")
    if mechanism.mechanism != "deterministic_allocation":
        raise MobilityRefusal("MISSING_METHOD")
    if mechanism.source_denominator != "one_source_table_arrivals":
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if mechanism.source_choice != (
        anchor.source.source_id,
        anchor.table,
        anchor.period,
    ):
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if (
        context.period != anchor.period
        or type(mechanism.cell_share) is not AssumedParameter
    ):
        raise MobilityRefusal("MISSING_DECLARATIONS")
    share = mechanism.cell_share.checked()
    if share > 1 or mechanism.cell_share.bounds[1] > 1:
        raise MobilityRefusal("MISSING_DECLARATIONS")
    # Keep the conversion exact until allocate compares the remainders.
    arrivals = Fraction(anchor.total) * Fraction(share)
    if context.flow:
        if type(mechanism.trips_per_arrival) is not AssumedParameter:
            raise MobilityRefusal("MISSING_METHOD")
        numerator = arrivals * Fraction(mechanism.trips_per_arrival.checked())
    else:
        if type(mechanism.duration) is not AssumedParameter:
            raise MobilityRefusal("MISSING_METHOD")
        days = (
            date.fromisoformat(anchor.period_end)
            - date.fromisoformat(anchor.period_start)
        ).days + 1
        numerator = arrivals * Fraction(mechanism.duration.checked()) / days
    if not 0 <= numerator <= context.total:
        raise MobilityRefusal("FIT_EXACT_MISMATCH")
    return MovementDeclaration(
        "inputs.international_visitors",
        context,
        (
            ("international_visitors", numerator),
            ("non_international", Fraction(context.total) - numerator),
        ),
        anchor.source,
        "ANCHORED",
        "ASSUMED",
        "declared_cell_allocation",
        "arrivals converted and transferred under explicit duration/trip and area assumptions",
        "international visitors contribution in pre-panel " + context.denominator_unit,
        "all pre-panel person_trips of the cell"
        if context.flow
        else "all pre-panel persons of all three presence segments",
        "expanded_person_trips" if context.flow else "expanded_persons",
        "no_iid_claim; deterministic stock-to-trip weighting; no distinct-person sampling",
        source_period=anchor.period,
        international_mechanism=mechanism,
    )
