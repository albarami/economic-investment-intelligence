"""Public-first calibration selection. Private rows fill only missing detail."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from eii_core.calc.exact import require_number, worker_weight
from eii_core.calc.public_series import Group, weighted_mean
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.frame.census import census_rows
from eii_custodian.publicdata.series.parse import confirmed_rows
from eii_custodian.publicdata.series.reconcile import (
    R2_SOURCES,
    Resolution,
    closure_status,
    emit_fact,
)
from eii_custodian.worldgen.calibration.further import FurtherInputs
from eii_custodian.worldgen.calibration.relations import (
    PayMap,
    SizeRelation,
    size_class_reason,
)
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant, require_grant
from eii_custodian.worldgen.calibration.values import _hidden

WAGE_SOURCES = frozenset({"wage_occ", "wage_act"})
SIZE_SOURCE = "sec_hr_size"
CENSUS_SOURCE = "est_census"
UNSUPPORTED = (
    "est_size_act",
    "census_2020_workbook",
    "est_census_2015_muni",
)
SHARE_SOURCE = "comp_nat_act"
CENSUS_TABLE = "pub_census_national"


@dataclass(frozen=True, slots=True, repr=False)
class SourceChain:
    """Publisher, licence, retrieval, hash and period for one anchor."""

    source_id: str
    publisher: str
    dataset: str
    licence: str
    retrieved: str
    sha256: str
    period: str
    method: str
    method_version: str

    def complete(self) -> bool:
        return all(value.strip() for value in self._fields())

    def _fields(self) -> tuple[str, ...]:
        return (
            self.source_id,
            self.publisher,
            self.dataset,
            self.licence,
            self.retrieved,
            self.sha256,
            self.period,
            self.method,
            self.method_version,
        )

    def __repr__(self) -> str:
        return _hidden("SourceChain")

    def __str__(self) -> str:
        return _hidden("SourceChain")


@dataclass(frozen=True, slots=True, repr=False)
class PublicOffer:
    """Rows already shaped for an existing reader, plus their chain."""

    source_id: str
    population: str
    period: str
    measure: str
    rows: tuple[Mapping[str, object], ...]
    entry: Entry | None
    chain: SourceChain
    cache: Path | None = None

    def __repr__(self) -> str:
        return _hidden("PublicOffer")

    def __str__(self) -> str:
        return _hidden("PublicOffer")


@dataclass(frozen=True, slots=True, repr=False)
class SelectionRequest:
    """The population, period and measure the caller asked to select."""

    population: str
    period: str
    measure: str
    worker_groups: frozenset[str]

    def __repr__(self) -> str:
        return _hidden("SelectionRequest")

    def __str__(self) -> str:
        return _hidden("SelectionRequest")


@dataclass(frozen=True, slots=True, repr=False)
class CategoryMap:
    """A confirmed map from source categories and activities onto worker groups."""

    source_to_group: Mapping[str, str]
    activity_to_activity: Mapping[str, str]
    period: str
    confirmed: bool

    def __repr__(self) -> str:
        return _hidden("CategoryMap")

    def __str__(self) -> str:
        return _hidden("CategoryMap")


@dataclass(frozen=True, slots=True, repr=False)
class CoverageGap:
    """A value-free reason a table was not selected."""

    table: str
    reason: str

    def __repr__(self) -> str:
        return _hidden("CoverageGap")

    def __str__(self) -> str:
        return _hidden("CoverageGap")


@dataclass(frozen=True, slots=True, repr=False)
class Anchor:
    """One selected figure for a named consumer."""

    consumer: str
    source_id: str
    period: str
    measure: str
    population: str
    activity: str
    group: str
    class_label: str
    value: Decimal | Fraction
    origin: str
    chain: SourceChain | None
    percentile: str = ""
    chains: tuple[SourceChain, ...] = ()

    def __repr__(self) -> str:
        return _hidden("Anchor")

    def __str__(self) -> str:
        return _hidden("Anchor")


@dataclass(frozen=True, slots=True, repr=False)
class PrivateCheck:
    """A private figure beside the public anchor that leads it; nothing is judged.

    The private figure keeps its own cell and measure. Whether the two may be
    compared, and under which tolerance, is decided by the fit check (S4-T12).
    """

    public: Anchor
    private: Anchor

    def __repr__(self) -> str:
        return _hidden("PrivateCheck")

    def __str__(self) -> str:
        return _hidden("PrivateCheck")


@dataclass(frozen=True, slots=True, repr=False)
class Selection:
    """Public anchors, private missing detail, and the gaps that were not filled.

    The checks are private figures where a public one leads: never an anchor.
    """

    anchors: tuple[Anchor, ...]
    gaps: tuple[CoverageGap, ...]
    gender_draw: str
    checks: tuple[PrivateCheck, ...] = ()

    def __repr__(self) -> str:
        return _hidden("Selection")

    def __str__(self) -> str:
        return _hidden("Selection")

    def public_status(self) -> str:
        """Status text with public values only. Private cells stay off this text."""
        parts = [f"gender:{self.gender_draw}"]
        for gap in self.gaps:
            parts.append(f"gap:{gap.table}:{gap.reason}")
        for anchor in self.anchors:
            if anchor.origin == "public":
                parts.append(
                    f"public:{anchor.source_id}:{anchor.period}:{anchor.measure}:{anchor.value}"
                )
            else:
                parts.append(f"private_detail:{anchor.consumer}")
        return " ".join(parts)


def _gap(gaps: list[CoverageGap], table: str, reason: str) -> None:
    gaps.append(CoverageGap(table, reason))


def _compatible(
    offer: PublicOffer, request: SelectionRequest, gaps: list[CoverageGap]
) -> bool:
    if offer.source_id in UNSUPPORTED:
        return False
    if offer.population != request.population:
        _gap(gaps, offer.source_id, "mismatched_population")
        return False
    if offer.period != request.period or offer.chain.period != offer.period:
        _gap(gaps, offer.source_id, "mismatched_period")
        return False
    if (
        offer.measure == "annual_compensation"
        and request.measure == "monthly_average_wage"
    ):
        _gap(gaps, offer.source_id, "annual_as_monthly")
        return False
    if offer.measure != request.measure:
        _gap(gaps, offer.source_id, "mismatched_measure")
        return False
    if not offer.chain.complete():
        _gap(gaps, offer.source_id, "incomplete_lineage")
        return False
    return True


def _pay_withheld(source_id: str, resolution: Resolution | None) -> bool:
    if source_id not in R2_SOURCES:
        return False
    if resolution is None or source_id not in resolution.sources:
        return True
    state = closure_status(resolution)
    released = emit_fact(
        {"source_id": source_id},
        (source_id,),
        {source_id: state},
        (resolution,),
    )
    return released is None


def _verified(offer: PublicOffer) -> tuple[str | None, list[dict[str, object]] | None]:
    from eii_custodian.worldgen.calibration.lineage import verified_rows

    return verified_rows(offer)


def _confirmed(
    offer: PublicOffer, rows: list[dict[str, object]]
) -> list[dict[str, object]] | None:
    if offer.entry is None:
        return None
    try:
        return confirmed_rows(offer.entry, rows)
    except ValueError:
        return None


def _anchor(
    *,
    consumer: str,
    source_id: str,
    period: str,
    measure: str,
    population: str,
    activity: str,
    group: str,
    class_label: str,
    value: Decimal | Fraction,
    origin: str,
    chain: SourceChain | None,
    percentile: str = "",
    chains: tuple[SourceChain, ...] = (),
) -> Anchor:
    return Anchor(
        consumer,
        source_id,
        period,
        measure,
        population,
        activity,
        group,
        class_label,
        value,
        origin,
        chain,
        percentile,
        chains,
    )


def _take_wage(
    offer: PublicOffer,
    request: SelectionRequest,
    resolution: Resolution | None,
    gaps: list[CoverageGap],
    anchors: list[Anchor],
) -> frozenset[str] | None:
    """Take the means of one pay table and say which activities it publishes.

    None means that the table was not read whole, so nothing is known of what it
    leaves out. An activity without a mean is among the published ones.
    """
    if offer.source_id not in WAGE_SOURCES:
        _gap(gaps, offer.source_id, "mismatched_measure")
        return None
    reason, loaded = _verified(offer)
    if reason is not None or loaded is None:
        _gap(gaps, offer.source_id, reason or "unreadable_public")
        return None
    rows = _confirmed(offer, loaded)
    if rows is None:
        _gap(gaps, offer.source_id, "unreadable_public")
        return None
    if _pay_withheld(offer.source_id, resolution):
        _gap(gaps, offer.source_id, "unresolved_pay")
        return None
    dimension = "occupation" if offer.source_id == "wage_occ" else "economic_activity"
    buckets: dict[str, dict[str, Group]] = {}
    published: set[str] = set()
    for row in rows:
        if str(row["year"]) != request.period:
            continue
        published.add(str(row[dimension]))
        try:
            weight = worker_weight(row["paid_employment_workers"])
            wage = require_number(row["monthly_average_wage_qr"])
            if wage < 0:
                raise ValueError("count")
        except ValueError:
            _gap(gaps, offer.source_id, "unreadable_public")
            return None
        if weight is None:
            continue
        group = str(row[dimension])
        gender = str(row["gender"])
        slot = buckets.setdefault(group, {})
        if gender in slot:
            _gap(gaps, offer.source_id, "duplicate_public_group")
            return None
        slot[gender] = (weight, wage)
    if not buckets:
        _gap(
            gaps, offer.source_id, "zero_workers" if published else "mismatched_period"
        )
        return None
    for group, genders in buckets.items():
        _workers, mean = weighted_mean(genders)
        anchors.append(
            _anchor(
                consumer="pay",
                source_id=offer.source_id,
                period=offer.period,
                measure=offer.measure,
                population=offer.population,
                activity=group,
                group=group,
                class_label="",
                value=mean,
                origin="public",
                chain=offer.chain,
            )
        )
    return frozenset(published)


def _take_size(
    offer: PublicOffer,
    request: SelectionRequest,
    relation: SizeRelation | None,
    gaps: list[CoverageGap],
    anchors: list[Anchor],
) -> None:
    reason, loaded = _verified(offer)
    if reason is not None or loaded is None:
        _gap(gaps, offer.source_id, reason or "unreadable_public")
        return
    rows = _confirmed(offer, loaded)
    if rows is None:
        _gap(gaps, offer.source_id, "unreadable_public")
        return
    reasons: set[str] = set()
    saw_year = False
    kept = False
    selected: list[Anchor] = []
    for row in rows:
        if str(row["year"]) != request.period:
            continue
        saw_year = True
        label = str(row["size_of_establishment"])
        class_reason = size_class_reason(label, relation)
        if class_reason is not None:
            reasons.add(class_reason)
            continue
        try:
            count = require_number(row["number_of_establishments"])
            if count < 0:
                raise ValueError("count")
        except ValueError:
            _gap(gaps, offer.source_id, "unreadable_public")
            return
        kept = True
        selected.append(
            _anchor(
                consumer="size",
                source_id=offer.source_id,
                period=str(row["year"]),
                measure="establishments",
                population=offer.population,
                activity=str(row["activity_code"]),
                group=label,
                class_label=label,
                value=count,
                origin="public",
                chain=offer.chain,
            )
        )
    anchors.extend(selected)
    for class_reason in sorted(reasons):
        _gap(gaps, offer.source_id, class_reason)
    if not kept and not reasons:
        _gap(
            gaps,
            offer.source_id,
            "mismatched_period" if not saw_year else "unreadable_public",
        )


def _take_census(
    offer: PublicOffer,
    request: SelectionRequest,
    gaps: list[CoverageGap],
    anchors: list[Anchor],
) -> None:
    reason, loaded = _verified(offer)
    if reason is not None or loaded is None or offer.entry is None:
        _gap(gaps, offer.source_id, reason or "unreadable_public")
        return
    if not offer.chain.retrieved.strip():
        _gap(gaps, offer.source_id, "unreadable_public")
        return
    try:
        parsed, _ignored = census_rows(
            offer.entry,
            loaded,
            offer.chain.retrieved,
            CENSUS_TABLE,
        )
    except ValueError:
        _gap(gaps, offer.source_id, "unreadable_public")
        return
    matched = [
        row
        for row in parsed
        if row["period"] == request.period
        and row["indicator"] == "establishments"
        and row["unit"] == "establishments"
    ]
    if len(matched) != 1 or not isinstance(matched[0]["value"], Decimal):
        _gap(gaps, offer.source_id, "mismatched_period")
        return
    anchors.append(
        _anchor(
            consumer="census",
            source_id=offer.source_id,
            period=str(matched[0]["period"]),
            measure="establishments",
            population=offer.population,
            activity="",
            group="",
            class_label="",
            value=matched[0]["value"],
            origin="public",
            chain=offer.chain,
        )
    )


def _take_offer(
    offer: PublicOffer,
    request: SelectionRequest,
    resolution: Resolution | None,
    relation: SizeRelation | None,
    gaps: list[CoverageGap],
    anchors: list[Anchor],
) -> frozenset[str] | None:
    """Take one offer; a pay table answers with the activities it publishes."""
    if offer.source_id == SHARE_SOURCE:
        if request.measure != "nationality_share":
            _gap(gaps, offer.source_id, "mismatched_measure")
        return None
    if not _compatible(offer, request, gaps):
        return None
    if request.measure == "monthly_average_wage":
        return _take_wage(offer, request, resolution, gaps, anchors)
    if request.measure == "establishments" and offer.source_id == SIZE_SOURCE:
        _take_size(offer, request, relation, gaps, anchors)
    elif request.measure == "establishments" and offer.source_id == CENSUS_SOURCE:
        _take_census(offer, request, gaps, anchors)
    else:
        _gap(gaps, offer.source_id, "unsupported_coverage")
    return None


def select_calibration(
    further: FurtherInputs,
    offers: Sequence[PublicOffer],
    request: SelectionRequest,
    mapping: CategoryMap | None,
    grant: SandboxGrant | None,
    *,
    needed_mounts: frozenset[str],
    needed_role: str,
    resolution: Resolution | None = None,
    log: list[str] | None = None,
    pay_map: PayMap | None = None,
    size_relation: SizeRelation | None = None,
    share_declaration: object | None = None,
    activity_map: object | None = None,
) -> Selection:
    """Select compatible public anchors, then private detail where public is absent."""
    from eii_custodian.worldgen.calibration.private_detail import _private_pay
    from eii_custodian.worldgen.calibration.public_shares import (
        select_nationality_share,
    )

    require_grant(grant, needed_mounts=needed_mounts, needed_role=needed_role)
    if log is not None:
        log.append("select")
    gaps = [CoverageGap(name, "unsupported_coverage") for name in UNSUPPORTED]
    anchors: list[Anchor] = []
    checks: list[PrivateCheck] = []
    read = [
        (
            offer.source_id,
            _take_offer(offer, request, resolution, size_relation, gaps, anchors),
        )
        for offer in offers
    ]
    if request.measure == "nationality_share":
        select_nationality_share(
            further,
            offers,
            request,
            mapping,
            gaps,
            anchors,
            share_declaration,
            activity_map,
        )
    elif request.measure == "monthly_average_wage":
        _private_pay(further, request, read, pay_map, anchors, checks, gaps)
    elif request.measure == "establishments":
        # The further tables hold no count of companies by size, and a public class
        # is not re-banded to meet the bands of another table (decision 0040).
        _gap(gaps, "private_size_classes", "unsupported_coverage")
    return Selection(tuple(anchors), tuple(gaps), further.gender.status, tuple(checks))
