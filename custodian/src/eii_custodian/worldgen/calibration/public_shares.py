"""Published Qatari employee shares from held comp_nat_act tables.

The caller hands a confirmed declaration of population, unit, source words
and per-table cover, and a confirmed activity map. This module opens no
file of its own beyond the existing receipt reader.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.calibration.selection import (
    Anchor,
    CoverageGap,
    PublicOffer,
    Selection,
    SelectionRequest,
    SourceChain,
    _anchor,
    _gap,
    _verified,
)
from eii_custodian.worldgen.calibration.shares import PublicShare
from eii_custodian.worldgen.calibration.values import CalibrationError, _hidden

SHARE_SOURCE = "comp_nat_act"
COVERS = frozenset({"all", "under_ten", "ten_plus"})
SEX_TOKENS = frozenset({"sex", "gender", "male", "female", "males", "females"})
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


def _sex_column(offer: PublicOffer) -> bool:
    names: list[str] = []
    if offer.entry is not None:
        names.extend(name for name, _kind in offer.entry.columns)
    for row in offer.rows:
        names.extend(str(key) for key in row)
    tokens = {token for name in names for token in name.casefold().split("_")}
    return bool(tokens & SEX_TOKENS)


def _compatible_offer(
    offer: PublicOffer, request: SelectionRequest, gaps: list[CoverageGap]
) -> bool:
    if offer.population != request.population:
        _gap(gaps, offer.source_id, "mismatched_population")
        return False
    if offer.period != request.period or offer.chain.period != offer.period:
        _gap(gaps, offer.source_id, "mismatched_period")
        return False
    if offer.measure != request.measure:
        _gap(gaps, offer.source_id, "mismatched_measure")
        return False
    if not offer.chain.complete():
        _gap(gaps, offer.source_id, "incomplete_lineage")
        return False
    return True


def _typed_rows(
    offer: PublicOffer, loaded: list[dict[str, object]]
) -> list[dict[str, object]] | None:
    if offer.entry is None:
        return None
    columns = dict(offer.entry.columns)
    if not columns:
        return None
    for row in loaded:
        if set(row) != set(columns):
            return None
        for field, kind in columns.items():
            value = row[field]
            valid = {
                "string": isinstance(value, str),
                "integer": type(value) is int,
                "number": type(value) in (int, Decimal),
            }
            if kind not in valid or not valid[kind]:
                return None
    return loaded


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
    gaps: list[CoverageGap],
) -> dict[str, _Counts] | None:
    reason, loaded = _verified(offer)
    if reason is not None or loaded is None:
        _gap(gaps, offer.source_id, reason or "unreadable_public")
        return None
    rows = _typed_rows(offer, loaded)
    if rows is None:
        _gap(gaps, offer.source_id, "unreadable_public")
        return None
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
        code = row.get(_CODE_FIELD)
        nationality = row.get(_NAT_FIELD)
        if not isinstance(code, str) or not code.strip():
            _gap(gaps, offer.source_id, "unreadable_public")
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
    counts: dict[str, _Counts] = {}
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
        counts[code] = pair
    return counts


def _digit_clash(codes: Sequence[str]) -> bool:
    twos = {code for code in codes if len(code) == 2 and code.isdigit()}
    fours = {code for code in codes if len(code) == 4 and code.isdigit()}
    return any(four.startswith(two) for two in twos for four in fours)


def _same_cover(
    tables: list[dict[str, _Counts]], gaps: list[CoverageGap]
) -> dict[str, _Counts] | None:
    merged: dict[str, _Counts] = {}
    for table in tables:
        for code, counts in table.items():
            held = merged.get(code)
            if held is None:
                merged[code] = counts
            elif held != counts:
                _gap(gaps, SHARE_SOURCE, "duplicate_public_group")
                return None
    return merged


def _choose_codes(
    by_cover: dict[str, dict[str, _Counts]], gaps: list[CoverageGap]
) -> dict[str, _Counts] | None:
    whole = by_cover.get("all", {})
    under = by_cover.get("under_ten", {})
    ten = by_cover.get("ten_plus", {})
    codes = set(whole) | set(under) | set(ten)
    if _digit_clash(tuple(codes)):
        _gap(gaps, SHARE_SOURCE, "mixed_digit_codes")
        return None
    chosen: dict[str, _Counts] = {}
    for code in sorted(codes):
        has_under = code in under
        has_ten = code in ten
        if code in whole:
            if has_under and has_ten:
                summed = under[code].plus(ten[code])
                if summed != whole[code]:
                    _gap(gaps, SHARE_SOURCE, "parts_mismatch")
                    return None
            chosen[code] = whole[code]
            continue
        if has_under and has_ten:
            chosen[code] = under[code].plus(ten[code])
            continue
        if has_under or has_ten:
            _gap(gaps, SHARE_SOURCE, "size_part_only")
            return None
    return chosen


def _map_activities(
    counts: dict[str, _Counts],
    activity_map: ActivityCodeMap | None,
    gaps: list[CoverageGap],
) -> dict[str, _Counts] | None:
    if activity_map is None or not activity_map.confirmed:
        _gap(gaps, SHARE_SOURCE, "unconfirmed_mapping")
        return None
    grouped: dict[str, list[tuple[str, _Counts]]] = {}
    for code, pair in counts.items():
        activity = activity_map.code_to_activity.get(code)
        if not activity:
            _gap(gaps, SHARE_SOURCE, "unmapped_activity")
            continue
        grouped.setdefault(activity, []).append((code, pair))
    mapped: dict[str, _Counts] = {}
    for activity, parts in grouped.items():
        if len(parts) == 1:
            mapped[activity] = parts[0][1]
            continue
        if activity not in activity_map.parts_of:
            _gap(gaps, SHARE_SOURCE, "duplicate_activity")
            return None
        total = parts[0][1]
        for _code, pair in parts[1:]:
            total = total.plus(pair)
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
        return
    if any(_sex_column(offer) for offer in named):
        _gap(gaps, SHARE_SOURCE, "public_sex")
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
    by_cover_tables: dict[str, list[dict[str, _Counts]]] = {}
    kept_offer: PublicOffer | None = None
    for offer in named:
        if not _compatible_offer(offer, request, gaps):
            continue
        if offer.entry is None:
            _gap(gaps, SHARE_SOURCE, "unreadable_public")
            continue
        cover = declaration.table_cover.get(offer.entry.key)
        if cover not in COVERS:
            _gap(gaps, SHARE_SOURCE, "missing_metadata")
            continue
        counts = _read_table(offer, request, declaration, gaps)
        if counts is None:
            continue
        by_cover_tables.setdefault(cover, []).append(counts)
        if kept_offer is None:
            kept_offer = offer
    by_cover: dict[str, dict[str, _Counts]] = {}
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
    for activity, pair in sorted(mapped.items()):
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
                value=pair.share(),
                origin="public",
                chain=kept_offer.chain,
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
    qatari_group: str | None,
) -> None:
    """Public shares first, then private mix detail, skipping a led Qatari share."""
    from eii_custodian.worldgen.calibration.further import FurtherInputs
    from eii_custodian.worldgen.calibration.private_detail import _private_nationality
    from eii_custodian.worldgen.calibration.selection import CategoryMap

    declaration = (
        share_declaration if isinstance(share_declaration, ShareDeclaration) else None
    )
    mapped = activity_map if isinstance(activity_map, ActivityCodeMap) else None
    take_comp_nat_act(offers, request, declaration, mapped, gaps, anchors)
    public_acts = frozenset(
        item.activity
        for item in anchors
        if item.origin == "public" and item.consumer == "nationality_share"
    )
    if not isinstance(further, FurtherInputs):
        return
    category = mapping if isinstance(mapping, CategoryMap) else None
    _private_nationality(
        further,
        request,
        category,
        gaps,
        anchors,
        qatari_group=qatari_group,
        public_activities=public_acts,
    )


def shares_from_selection(
    selection: Selection,
    *,
    population: str,
    period: str,
) -> tuple[PublicShare, ...]:
    """Hand public selection anchors to activity_shares, chain unchanged."""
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
        )
        found[anchor.activity] = share
    return tuple(found[name] for name in sorted(found))


def share_from_private_anchor(anchor: Anchor, chain: SourceChain) -> PublicShare:
    """Refuse every private row; a PublicShare comes only from a public anchor."""
    del anchor, chain
    raise CalibrationError("missing_calibration")
