"""Published Qatari employee shares from held comp_nat_act tables.

The caller hands a confirmed declaration of population, unit, source words
and per-table cover, and a confirmed activity map. This module opens no
file of its own beyond the existing receipt reader and the committed registry.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.calibration.selection import (
    Anchor,
    CategoryMap,
    CoverageGap,
    PublicOffer,
    Selection,
    SelectionRequest,
    SourceChain,
    _anchor,
    _compatible,
    _gap,
    _verified,
)
from eii_custodian.worldgen.calibration.share_read import (
    SHARE_SOURCE,
    offered_activities,
    qatari_group,
    resolved_code,
    sex_offer,
    share_chain,
    typed_rows,
    unknown_dimension,
)
from eii_custodian.worldgen.calibration.shares import PublicShare
from eii_custodian.worldgen.calibration.values import CalibrationError, _hidden
from eii_custodian.worldgen.employment.constants import (
    ISIC_CLASS_LENGTH,
    ISIC_DIVISION_LENGTH,
)

COVERS = frozenset({"all", "under_ten", "ten_plus"})
_CODE_FIELD = "activity_code"
_NAT_FIELD = "nationality"
_YEAR_FIELD = "year"
_VALUE_FIELD = "value"
_INDICATOR_FIELDS = ("labor_indicator", "indicator")


@dataclass(frozen=True, slots=True, repr=False)
class ShareDeclaration:
    """Confirmed population, unit, source words and per-table cover."""

    confirmed: bool
    population: str
    unit: str
    source_words: str
    sha256: str
    table_cover: Mapping[str, str]
    employees_label: str
    compensation_label: str
    qatari_label: str
    non_qatari_label: str
    total_label: str
    qatari_category: str = ""

    def __repr__(self) -> str:
        return _hidden("ShareDeclaration")

    def __str__(self) -> str:
        return _hidden("ShareDeclaration")


@dataclass(frozen=True, slots=True, repr=False)
class ActivityCodeMap:
    """Confirmed map from source activity codes onto world activities."""

    confirmed: bool
    code_to_activity: Mapping[str, str]
    parts_of: frozenset[str]

    def __repr__(self) -> str:
        return _hidden("ActivityCodeMap")

    def __str__(self) -> str:
        return _hidden("ActivityCodeMap")


@dataclass(frozen=True, slots=True)
class _Counts:
    qatari: int
    non_qatari: int

    def share(self) -> Fraction:
        return Fraction(self.qatari, self.qatari + self.non_qatari)

    def plus(self, other: _Counts) -> _Counts:
        return _Counts(self.qatari + other.qatari, self.non_qatari + other.non_qatari)


@dataclass(frozen=True, slots=True)
class _Held:
    counts: _Counts
    chains: tuple[SourceChain, ...]


def _decl_ready(declaration: ShareDeclaration | None) -> bool:
    if declaration is None or not declaration.confirmed:
        return False
    texts = (
        declaration.population,
        declaration.unit,
        declaration.source_words,
        declaration.sha256,
        declaration.employees_label,
        declaration.compensation_label,
        declaration.qatari_label,
        declaration.non_qatari_label,
    )
    return all(isinstance(text, str) and bool(text.strip()) for text in texts)


def _indicator_field(row: Mapping[str, object]) -> str | None:
    found = [name for name in _INDICATOR_FIELDS if name in row]
    if len(found) != 1:
        return None
    return found[0]


def _whole(value: object) -> int | None:
    if type(value) is bool:
        return None
    if type(value) is int:
        return value if value >= 0 else None
    if type(value) is Decimal and value == value.to_integral_value() and value >= 0:
        return int(value)
    return None


def _read_table(
    offer: PublicOffer,
    request: SelectionRequest,
    declaration: ShareDeclaration,
    activity_map: ActivityCodeMap | None,
    gaps: list[CoverageGap],
) -> dict[str, _Held] | None:
    reason, loaded = _verified(offer)
    if reason is not None or loaded is None:
        _gap(gaps, offer.source_id, reason or "unreadable_public")
        return None
    rows = typed_rows(offer, loaded)
    if rows is None or offer.entry is None:
        _gap(gaps, offer.source_id, "unreadable_public")
        return None
    kind = dict(offer.entry.columns).get(_CODE_FIELD, "")
    buckets: dict[str, dict[str, int]] = {}
    totals: dict[str, int] = {}
    saw_year = False
    for row in rows:
        year = row.get(_YEAR_FIELD)
        if not isinstance(year, str) or year != request.period:
            continue
        saw_year = True
        field = _indicator_field(row)
        if field is None:
            _gap(gaps, offer.source_id, "unreadable_public")
            return None
        indicator = row[field]
        if indicator == declaration.compensation_label:
            continue
        if indicator != declaration.employees_label:
            continue
        code, fault = resolved_code(
            row.get(_CODE_FIELD),
            kind,
            None if activity_map is None else activity_map.code_to_activity,
        )
        nationality = row.get(_NAT_FIELD)
        if fault is not None or code is None:
            _gap(gaps, offer.source_id, fault or "unreadable_public")
            return None
        count = _whole(row.get(_VALUE_FIELD))
        if count is None:
            _gap(gaps, offer.source_id, "unreadable_public")
            return None
        if nationality == declaration.total_label:
            if code in totals:
                _gap(gaps, offer.source_id, "duplicate_public_group")
                return None
            totals[code] = count
            continue
        if nationality not in {
            declaration.qatari_label,
            declaration.non_qatari_label,
        }:
            continue
        slot = buckets.setdefault(code, {})
        key = "qatari" if nationality == declaration.qatari_label else "non_qatari"
        if key in slot:
            _gap(gaps, offer.source_id, "duplicate_public_group")
            return None
        slot[key] = count
    if not saw_year:
        _gap(gaps, offer.source_id, "mismatched_period")
        return None
    held: dict[str, _Held] = {}
    for code, slot in buckets.items():
        if set(slot) != {"qatari", "non_qatari"}:
            _gap(gaps, offer.source_id, "unreadable_public")
            return None
        pair = _Counts(slot["qatari"], slot["non_qatari"])
        if pair.qatari + pair.non_qatari == 0:
            _gap(gaps, offer.source_id, "unreadable_public")
            return None
        if code in totals and totals[code] != pair.qatari + pair.non_qatari:
            _gap(gaps, offer.source_id, "total_mismatch")
            return None
        held[code] = _Held(pair, (offer.chain,))
    return held


def _digit_clash(codes: Sequence[str]) -> bool:
    twos = {
        code for code in codes if len(code) == ISIC_DIVISION_LENGTH and code.isdigit()
    }
    fours = {
        code for code in codes if len(code) == ISIC_CLASS_LENGTH and code.isdigit()
    }
    return any(four.startswith(two) for two in twos for four in fours)


def _union_chains(
    left: tuple[SourceChain, ...], right: tuple[SourceChain, ...]
) -> tuple[SourceChain, ...]:
    found: list[SourceChain] = []
    seen: set[int] = set()
    for chain in (*left, *right):
        marker = id(chain)
        if marker in seen:
            continue
        seen.add(marker)
        found.append(chain)
    return tuple(found)


def _same_cover(
    tables: list[dict[str, _Held]], gaps: list[CoverageGap]
) -> dict[str, _Held] | None:
    merged: dict[str, _Held] = {}
    for table in tables:
        for code, held in table.items():
            prior = merged.get(code)
            if prior is None:
                merged[code] = held
            elif prior.counts != held.counts:
                _gap(gaps, SHARE_SOURCE, "duplicate_public_group")
                return None
            else:
                merged[code] = _Held(
                    prior.counts, _union_chains(prior.chains, held.chains)
                )
    return merged


def _choose_codes(
    by_cover: dict[str, dict[str, _Held]], gaps: list[CoverageGap]
) -> dict[str, _Held] | None:
    whole = by_cover.get("all", {})
    under = by_cover.get("under_ten", {})
    ten = by_cover.get("ten_plus", {})
    codes = set(whole) | set(under) | set(ten)
    if _digit_clash(tuple(codes)):
        _gap(gaps, SHARE_SOURCE, "mixed_digit_codes")
        return None
    chosen: dict[str, _Held] = {}
    for code in sorted(codes):
        has_under = code in under
        has_ten = code in ten
        if code in whole:
            if has_under and has_ten:
                summed = under[code].counts.plus(ten[code].counts)
                if summed != whole[code].counts:
                    _gap(gaps, SHARE_SOURCE, "parts_mismatch")
                    return None
            chosen[code] = whole[code]
            continue
        if has_under and has_ten:
            chosen[code] = _Held(
                under[code].counts.plus(ten[code].counts),
                _union_chains(under[code].chains, ten[code].chains),
            )
            continue
        if has_under or has_ten:
            _gap(gaps, SHARE_SOURCE, "size_part_only")
            return None
    return chosen


def _map_activities(
    counts: dict[str, _Held],
    activity_map: ActivityCodeMap | None,
    gaps: list[CoverageGap],
) -> dict[str, _Held] | None:
    if activity_map is None or not activity_map.confirmed:
        _gap(gaps, SHARE_SOURCE, "unconfirmed_mapping")
        return None
    grouped: dict[str, list[tuple[str, _Held]]] = {}
    for code, held in counts.items():
        activity = activity_map.code_to_activity.get(code)
        if not activity:
            _gap(gaps, SHARE_SOURCE, "unmapped_activity")
            continue
        grouped.setdefault(activity, []).append((code, held))
    mapped: dict[str, _Held] = {}
    for activity, parts in grouped.items():
        if len(parts) == 1:
            mapped[activity] = parts[0][1]
            continue
        if activity not in activity_map.parts_of:
            _gap(gaps, SHARE_SOURCE, "duplicate_activity")
            return None
        total = parts[0][1]
        for _code, held in parts[1:]:
            total = _Held(
                total.counts.plus(held.counts),
                _union_chains(total.chains, held.chains),
            )
        mapped[activity] = total
    return mapped


def take_comp_nat_act(
    offers: Sequence[PublicOffer],
    request: SelectionRequest,
    declaration: ShareDeclaration | None,
    activity_map: ActivityCodeMap | None,
    gaps: list[CoverageGap],
    anchors: list[Anchor],
) -> None:
    """Read compatible published employee shares into public anchors."""
    named = [offer for offer in offers if offer.source_id == SHARE_SOURCE]
    if not named:
        _gap(gaps, SHARE_SOURCE, "no_public_table")
        return
    if any(sex_offer(offer) for offer in named):
        _gap(gaps, SHARE_SOURCE, "public_sex")
        return
    if any(unknown_dimension(offer) for offer in named):
        _gap(gaps, SHARE_SOURCE, "unknown_dimension")
        return
    if not _decl_ready(declaration) or declaration is None:
        _gap(gaps, SHARE_SOURCE, "missing_metadata")
        return
    if declaration.population != request.population:
        _gap(gaps, SHARE_SOURCE, "mismatched_population")
        return
    if declaration.unit != "employees":
        _gap(gaps, SHARE_SOURCE, "mismatched_measure")
        return
    by_cover_tables: dict[str, list[dict[str, _Held]]] = {}
    kept_offer: PublicOffer | None = None
    for offer in named:
        if not _compatible(offer, request, gaps):
            continue
        if offer.entry is None:
            _gap(gaps, SHARE_SOURCE, "unreadable_public")
            continue
        cover = declaration.table_cover.get(offer.entry.key)
        if cover not in COVERS:
            _gap(gaps, SHARE_SOURCE, "missing_metadata")
            continue
        counts = _read_table(offer, request, declaration, activity_map, gaps)
        if counts is None:
            continue
        by_cover_tables.setdefault(cover, []).append(counts)
        if kept_offer is None:
            kept_offer = offer
    by_cover: dict[str, dict[str, _Held]] = {}
    for cover, tables in by_cover_tables.items():
        merged = _same_cover(tables, gaps)
        if merged is None:
            return
        by_cover[cover] = merged
    chosen = _choose_codes(by_cover, gaps)
    if chosen is None:
        return
    mapped = _map_activities(chosen, activity_map, gaps)
    if mapped is None or kept_offer is None:
        return
    for activity, held in sorted(mapped.items()):
        chain = share_chain(held.chains)
        anchors.append(
            _anchor(
                consumer="nationality_share",
                source_id=SHARE_SOURCE,
                period=kept_offer.period,
                measure=request.measure,
                population=declaration.population,
                activity=activity,
                group=declaration.qatari_label,
                class_label="",
                value=held.counts.share(),
                origin="public",
                chain=chain,
                chains=held.chains,
            )
        )


def select_nationality_share(
    further: object,
    offers: Sequence[PublicOffer],
    request: SelectionRequest,
    mapping: object,
    gaps: list[CoverageGap],
    anchors: list[Anchor],
    share_declaration: object | None,
    activity_map: object | None,
) -> None:
    """Public shares first, then private mix detail, skipping a led Qatari share."""
    from eii_custodian.worldgen.calibration.further import FurtherInputs
    from eii_custodian.worldgen.calibration.private_detail import _private_nationality

    declaration = (
        share_declaration if isinstance(share_declaration, ShareDeclaration) else None
    )
    mapped = activity_map if isinstance(activity_map, ActivityCodeMap) else None
    category = mapping if isinstance(mapping, CategoryMap) else None
    take_comp_nat_act(offers, request, declaration, mapped, gaps, anchors)
    group = qatari_group(
        declaration is not None and declaration.confirmed,
        "" if declaration is None else declaration.qatari_category,
        category,
    )
    offered = offered_activities(
        offers,
        mapped is not None and mapped.confirmed,
        None if mapped is None else mapped.code_to_activity,
    )
    if group is None:
        _gap(gaps, SHARE_SOURCE, "unmapped_qatari")
    if not isinstance(further, FurtherInputs):
        return
    _private_nationality(
        further,
        request,
        category,
        gaps,
        anchors,
        qatari_group=group,
        public_activities=offered,
        withhold_unknown_group=group is None,
    )


def shares_from_selection(
    selection: Selection,
    *,
    population: str,
    period: str,
) -> tuple[PublicShare, ...]:
    """Hand public selection anchors to activity_shares, every chain unchanged."""
    found: dict[str, PublicShare] = {}
    for anchor in selection.anchors:
        if (
            anchor.origin != "public"
            or anchor.source_id != SHARE_SOURCE
            or anchor.consumer != "nationality_share"
        ):
            continue
        if type(anchor.value) is not Fraction or anchor.chain is None:
            raise CalibrationError("missing_calibration")
        if anchor.population != population or anchor.period != period:
            continue
        share = PublicShare(
            activity=anchor.activity,
            qatari_share=anchor.value,
            population=anchor.population,
            period=anchor.period,
            measure="employees",
            chain=anchor.chain,
            chains=anchor.chains,
        )
        found[anchor.activity] = share
    return tuple(found[name] for name in sorted(found))


def share_from_private_anchor(anchor: Anchor, chain: SourceChain) -> PublicShare:
    """Refuse every private row; a PublicShare comes only from a public anchor."""
    del anchor, chain
    raise CalibrationError("missing_calibration")
