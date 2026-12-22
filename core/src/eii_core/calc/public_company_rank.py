"""C16 company ranks by Public free-flow drive time, using C11 unchanged."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Literal

DriveWeight = Literal["standard", "reduced"]
WEIGHT_RATIO: dict[str, Fraction] = {
    "standard": Fraction(1),
    "reduced": Fraction(1, 2),
}
METHOD_VERSION = "C16-v1"
EQUAL_VALUE = "all candidates have the same value"
NO_CELL = "no_registered_cell"
ZERO = Fraction(0)
ONE = Fraction(1)
HUNDRED = Fraction(100)


@dataclass(frozen=True)
class RankRefusal:
    """Closed refusal of a rank request."""

    code: str
    path: str


@dataclass(frozen=True)
class RouteInput:
    """One verified Public free-flow route. Minutes are exact decimals."""

    key: str
    minutes: Decimal | None
    route_id: str
    registered_cell: str | None
    provenance: str = "public"
    geography: str = "public"
    breakdown: str = "none"
    lineage_ref: str = "lin_invented"
    source_row: str = "invented_row"
    node: str = "invented_node"
    centroid: str = "invented_centroid"


@dataclass(frozen=True)
class PublicCompanyList:
    """Verified Public membership and route inputs. No ranks."""

    companies: tuple[RouteInput, ...]
    release_id: str
    period: str
    purpose: str
    origin: str
    graph_version: str
    method_version: str
    filter_key: str


@dataclass(frozen=True)
class CompanyRank:
    """One ranked or unranked company. The score is never stored."""

    key: str
    rank: int | None
    best: int | None
    worst: int | None
    route_id: str | None
    reason: str | None
    input_weight: Fraction
    normalised_weight: Fraction
    minutes: Decimal | None


@dataclass(frozen=True)
class RankedCompanyList:
    """Canonical rank result of one invocation."""

    ordered_keys: tuple[str, ...]
    rows: tuple[CompanyRank, ...]
    input_weight: Fraction
    normalised_weight: Fraction
    delta: Decimal
    method_version: str
    equal_value_reason: str | None
    pair_bounds: tuple[tuple[str, str, Fraction, Fraction], ...]
    leave_one_out: str


def pair_leads(
    difference: Fraction, weight: Fraction, delta: Fraction
) -> tuple[Fraction, Fraction]:
    """C11 smallest and largest lead of a rival over the box of weights."""
    low = weight * (ONE - delta) * difference
    high = weight * (ONE + delta) * difference
    return (min(low, high), max(low, high))


def _delta_refusal(delta: object) -> RankRefusal | None:
    if type(delta) is not Decimal or not delta.is_finite():
        return RankRefusal("RANK_DELTA", "delta")
    value = Fraction(delta)
    if value <= ZERO or value >= ONE:
        return RankRefusal("RANK_DELTA", "delta")
    return None


def _time_refusal(item: RouteInput) -> RankRefusal | None:
    if item.registered_cell is None or item.minutes is None:
        return None
    minutes = item.minutes
    if type(minutes) is not Decimal or not minutes.is_finite() or minutes < 0:
        return RankRefusal("RANK_TIME", f"routes.{item.key}.minutes")
    return None


def _z_values(times: dict[str, Fraction]) -> tuple[dict[str, Fraction], str | None]:
    lowest = min(times.values())
    highest = max(times.values())
    if lowest == highest:
        return ({key: ZERO for key in times}, EQUAL_VALUE)
    span = highest - lowest
    return ({key: (highest - value) / span for key, value in times.items()}, None)


def rank_public_companies(
    inputs: PublicCompanyList,
    weight: DriveWeight,
    delta: Decimal | None,
) -> RankedCompanyList | RankRefusal:
    """Rank Public companies by free-flow drive time with the C11 bound."""
    refused_delta = _delta_refusal(delta)
    if refused_delta is not None:
        return refused_delta
    if weight not in WEIGHT_RATIO:
        return RankRefusal("RANK_WEIGHT", "weight")
    for item in inputs.companies:
        refused_time = _time_refusal(item)
        if refused_time is not None:
            return refused_time
    ranked_times: dict[str, Fraction] = {}
    unranked: dict[str, str] = {}
    by_key = {item.key: item for item in inputs.companies}
    for item in inputs.companies:
        if item.registered_cell is None or item.minutes is None:
            unranked[item.key] = NO_CELL
            continue
        ranked_times[item.key] = Fraction(item.minutes)
    if len(ranked_times) < 2:
        return RankRefusal("NO_DATA", "routes")
    z_values, equal_reason = _z_values(ranked_times)
    raw = WEIGHT_RATIO[weight]
    normalised = raw / raw
    scores = {key: HUNDRED * (normalised * z_values[key]) for key in ranked_times}
    delta_frac = Fraction(delta)  # type: ignore[arg-type]
    bounds: list[tuple[str, str, Fraction, Fraction]] = []
    rows_ranked: list[CompanyRank] = []
    rank_keys: list[tuple[int, str]] = []
    for key in ranked_times:
        better = sum(1 for other, score in scores.items() if score > scores[key])
        rank = 1 + better
        rank_keys.append((rank, key))
        best_count = 0
        worst_count = 0
        for other in ranked_times:
            if other == key:
                continue
            difference = z_values[other] - z_values[key]
            low, high = pair_leads(difference, normalised, delta_frac)
            bounds.append((key, other, low, high))
            if low > ZERO:
                best_count += 1
            if high > ZERO:
                worst_count += 1
        item = by_key[key]
        rows_ranked.append(
            CompanyRank(
                key=key,
                rank=rank,
                best=1 + best_count,
                worst=1 + worst_count,
                route_id=item.route_id,
                reason=None,
                input_weight=raw,
                normalised_weight=normalised,
                minutes=item.minutes,
            )
        )
    ordered = tuple(key for _, key in sorted(rank_keys))
    unranked_rows = tuple(
        CompanyRank(
            key=key,
            rank=None,
            best=None,
            worst=None,
            route_id=by_key[key].route_id,
            reason=reason,
            input_weight=raw,
            normalised_weight=normalised,
            minutes=None,
        )
        for key, reason in unranked.items()
    )
    return RankedCompanyList(
        ordered_keys=ordered,
        rows=tuple(row for key in ordered for row in rows_ranked if row.key == key)
        + unranked_rows,
        input_weight=raw,
        normalised_weight=normalised,
        delta=delta,  # type: ignore[arg-type]
        method_version=inputs.method_version or METHOD_VERSION,
        equal_value_reason=equal_reason,
        pair_bounds=tuple(bounds),
        leave_one_out="sole_weight_removed",
    )


def verify_ranked_result(
    result: RankedCompanyList,
    inputs: PublicCompanyList,
    weight: DriveWeight,
    delta: Decimal,
) -> RankRefusal | None:
    """Refuse a result that is not the canonical return of this invocation."""
    fresh = rank_public_companies(inputs, weight, delta)
    if isinstance(fresh, RankRefusal):
        return fresh
    if fresh != result:
        return RankRefusal("RANK_BINDING", "result")
    return None
