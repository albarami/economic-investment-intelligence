"""Unwired exact arithmetic: nothing calls this module yet (decision 0343).

The municipal pattern follows from the rule; it is no check that passed.
Spreading the year's arrivals over months as the simulation spreads its visitors
is an assumption. Equal carried-in and carried-out visitor nights are assumed.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from itertools import product
from typing import Literal

from eii_custodian.mobility.declarations import AssumedParameter
from eii_custodian.mobility.door import text, typed_mapping
from eii_custodian.mobility.inputs import admit_arrivals_anchor
from eii_custodian.mobility.models import ArrivalsAnchor, MobilityRefusal
from eii_custodian.mobility.splits import allocate

# Five percent: a rule of record 0343 without a source.
ANNUAL_TOTAL_TOLERANCE = Fraction(5, 100)


class _Opaque:
    def __repr__(self) -> str:
        return "ArrivalValue()"


def _exact(value: object) -> Fraction:
    if type(value) is not Fraction:
        raise MobilityRefusal("input_shape")
    if value < 0:
        raise MobilityRefusal("negative_count")
    return value


@dataclass(frozen=True, repr=False)
class PeriodEvidence(_Opaque):
    first: date
    last: date
    words: str
    page: str
    published: date
    sha256: str
    annual_total: Fraction | None = None

    def __post_init__(self) -> None:
        days = (self.first, self.last, self.published)
        if any(type(day) is not date for day in days):
            raise MobilityRefusal("input_shape")
        if any(type(s) is not str or not s.strip() for s in (self.words, self.page)):
            raise MobilityRefusal("missing_provenance")
        sha = self.sha256
        if type(sha) is not str or not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise MobilityRefusal("source_hash")
        if self.annual_total is not None and _exact(self.annual_total) == 0:
            raise MobilityRefusal("FIT_UNDEFINED")


@dataclass(frozen=True, repr=False)
class RatioResult(_Opaque):
    ratio: Fraction
    mean_international: Fraction
    nights: Fraction
    stay_form: Literal["derived", "assumed"]
    total_comparison: Literal["compared", "not_given"]


@dataclass(frozen=True, repr=False)
class ExactParts(_Opaque):
    international: Fraction
    rest: Fraction


@dataclass(frozen=True, repr=False)
class SweepOutcome(_Opaque):
    stay: Fraction
    rooms: Fraction
    guests: Fraction
    ratio: Fraction | None
    refusal: str | None


def _period(anchor: ArrivalsAnchor, evidence: PeriodEvidence) -> Fraction:
    if (evidence.first.isoformat(), evidence.last.isoformat()) != (
        anchor.period_start,
        anchor.period_end,
    ) or (evidence.first, evidence.last) != (
        date(evidence.first.year, 1, 1),
        date(evidence.first.year, 12, 31),
    ):
        raise MobilityRefusal("MISMATCHED_PERIOD")
    return Fraction((evidence.last - evidence.first).days) + 1


def _stay(derived: Fraction | None, assumed: AssumedParameter | None) -> Fraction:
    if (derived is None) == (assumed is None):
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if assumed is not None:
        if type(assumed) is not AssumedParameter:
            raise MobilityRefusal("input_shape")
        value = Fraction(assumed.checked())
    else:
        value = _exact(derived)
    if value == 0:
        raise MobilityRefusal("FIT_UNDEFINED")
    return value


def _share(ratio: Fraction) -> Fraction:
    if _exact(ratio) > 1:
        raise MobilityRefusal("FIT_EXACT_MISMATCH")
    return ratio


def compute_ratio(
    anchor: ArrivalsAnchor,
    evidence: PeriodEvidence,
    modes: tuple[str, ...],
    mean_visitors: Fraction,
    *,
    derived_stay: Fraction | None = None,
    assumed_stay: AssumedParameter | None = None,
) -> RatioResult:
    """Arrivals * nights/arrival / calendar nights / simulated persons."""
    if type(anchor) is not ArrivalsAnchor or type(evidence) is not PeriodEvidence:
        raise MobilityRefusal("input_shape")
    if anchor != admit_arrivals_anchor(anchor.source):
        raise MobilityRefusal("lineage_altered")
    if (
        type(modes) is not tuple
        or len(modes) != 3
        or any(
            type(m) is not str or not m.strip() or m.casefold() == "total"
            for m in modes
        )
        or len(set(modes)) != 3
        or set(modes) != {name for name, _ in anchor.categories}
    ):
        raise MobilityRefusal("unknown_enum")
    nights = _period(anchor, evidence)  # nights/period, including leap day
    # arrivals/period, exact conversion of admitted decimal counts
    arrivals = sum((Fraction(c) for _, c in anchor.categories), Fraction())
    total = evidence.annual_total  # arrivals/period, publisher's independent total
    if total is not None and abs(arrivals - total) > ANNUAL_TOTAL_TOLERANCE * total:
        raise MobilityRefusal("FIT_EXACT_MISMATCH")
    stay = _stay(derived_stay, assumed_stay)  # visitor nights/arrival
    if _exact(mean_visitors) == 0:  # simulated persons, national mean
        raise MobilityRefusal("FIT_UNDEFINED")
    international = arrivals * stay / nights  # persons, mean present
    ratio = _share(international / mean_visitors)  # dimensionless
    return RatioResult(
        ratio,
        international,
        nights,
        "derived" if derived_stay is not None else "assumed",
        "compared" if total is not None else "not_given",
    )


def _parts(counts: Mapping[str, Fraction], ratio: Fraction) -> dict[str, ExactParts]:
    _share(ratio)
    result = {}
    total = Fraction()
    for key, count in typed_mapping(counts).items():
        name = text(key)
        value = _exact(count)
        total += value
        international = ratio * value
        result[name] = ExactParts(international, value - international)
    if sum((p.international for p in result.values()), Fraction()) != ratio * total:
        raise MobilityRefusal("FIT_EXACT_MISMATCH")
    return result


def cell_parts(cells: Mapping[str, Fraction], ratio: Fraction) -> dict[str, ExactParts]:
    """Exact persons by cell for one hour; full resident/visitor rows refuse."""
    return _parts(cells, ratio)


def flow_parts(trips: Mapping[str, Fraction], ratio: Fraction) -> dict[str, ExactParts]:
    """Exact visitor person-trips by flow for one day, independently of presence."""
    return _parts(trips, ratio)


def round_parts(parts: ExactParts) -> tuple[int, int]:
    """Preserve one cell or flow's whole total only; no national whole number is claimed."""
    if type(parts) is not ExactParts:
        raise MobilityRefusal("input_shape")
    total = _exact(parts.international) + _exact(parts.rest)
    if total.denominator != 1:
        raise MobilityRefusal("input_shape")
    if total == 0:
        return (0, 0)
    whole = dict(
        allocate(
            Decimal(total.numerator),
            (("international", parts.international), ("rest", parts.rest)),
            Decimal(1),
        )
    )
    return int(whole.get("international", 0)), int(whole.get("rest", 0))


def sweep(
    anchor: ArrivalsAnchor,
    evidence: PeriodEvidence,
    modes: tuple[str, ...],
    stays: tuple[Fraction, ...],
    rooms: tuple[Fraction, ...],
    guests: tuple[Fraction, ...],
    mean_visitors: Callable[[Fraction, Fraction], Fraction],
) -> tuple[SweepOutcome, ...]:
    """Ascending stay, rooms, guests order, guests fastest; central case first checked."""
    for values in (stays, rooms, guests):
        if (
            type(values) is not tuple
            or len(values) != 3
            or any(_exact(v) == 0 for v in values)
            or not values[0] < values[1] < values[2]
        ):
            raise MobilityRefusal("MISSING_DECLARATIONS")
    if not callable(mean_visitors):
        raise MobilityRefusal("input_shape")

    def run(stay: Fraction, room: Fraction, guest: Fraction) -> RatioResult:
        mean: Fraction | None
        try:
            mean = mean_visitors(room, guest)
        except Exception:
            mean = None
        return compute_ratio(anchor, evidence, modes, _exact(mean), derived_stay=stay)

    centre = (stays[1], rooms[1], guests[1])
    central = run(*centre)
    outcomes = []
    for stay, room, guest in product(stays, rooms, guests):
        reason = None
        value = None
        try:
            key = (stay, room, guest)
            result = central if key == centre else run(*key)
            value = result.ratio
        except MobilityRefusal as exc:
            reason = exc.reason
        outcomes.append(SweepOutcome(stay, room, guest, value, reason))
    return tuple(outcomes)
