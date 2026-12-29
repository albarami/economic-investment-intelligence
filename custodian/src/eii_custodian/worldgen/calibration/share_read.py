"""Code text, registry spellings and derived share chains for public shares."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from decimal import Decimal
from functools import lru_cache

from eii_core.manifest import canonical_json
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen.calibration.selection import (
    CategoryMap,
    PublicOffer,
    SourceChain,
    _verified,
)

SHARE_SOURCE = "comp_nat_act"
SUM_METHOD = "calibration.public_shares.sum"
_CODE_FIELD = "activity_code"


@lru_cache(maxsize=1)
def registry_spellings() -> tuple[frozenset[str], frozenset[str]]:
    sex_cols: set[str] = set()
    other_cols: set[str] = set()
    share_cols: set[str] = set()
    for entry in load_registry():
        names = {name for name, _kind in entry.columns}
        if entry.source_id == SHARE_SOURCE:
            share_cols.update(names)
        if "sex" in entry.public_splits:
            sex_cols.update(names)
        else:
            other_cols.update(names)
    return frozenset(sex_cols - other_cols), frozenset(share_cols)


def sex_offer(offer: PublicOffer) -> bool:
    if offer.entry is None:
        return False
    if "sex" in offer.entry.public_splits:
        return True
    spellings, _known = registry_spellings()
    names = {name for name, _kind in offer.entry.columns}
    return bool(names & spellings)


def unknown_dimension(offer: PublicOffer) -> bool:
    if offer.entry is None:
        return False
    _spellings, known = registry_spellings()
    names = {name for name, _kind in offer.entry.columns}
    return bool(names - known)


def code_text(value: object, kind: str) -> str | None:
    if kind == "string":
        if isinstance(value, str) and value.strip():
            return value
        return None
    if kind == "integer":
        if type(value) is bool or type(value) is not int or value < 0:
            return None
        return str(value)
    return None


def resolved_code(
    value: object, kind: str, code_to_activity: Mapping[str, str] | None
) -> tuple[str | None, str | None]:
    text = code_text(value, kind)
    if text is None:
        return None, "unreadable_public"
    if kind != "integer" or code_to_activity is None:
        return text, None
    number = int(text)
    matches = [key for key in code_to_activity if key.isdigit() and int(key) == number]
    if len(matches) > 1:
        return None, "ambiguous_activity_code"
    if len(matches) == 1:
        return matches[0], None
    return text, None


def typed_rows(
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


def chain_payload(chain: SourceChain) -> dict[str, str]:
    return {
        "source_id": chain.source_id,
        "publisher": chain.publisher,
        "dataset": chain.dataset,
        "licence": chain.licence,
        "retrieved": chain.retrieved,
        "sha256": chain.sha256,
        "period": chain.period,
        "method": chain.method,
        "method_version": chain.method_version,
    }


def share_chain(chains: tuple[SourceChain, ...]) -> SourceChain:
    if not chains:
        raise ValueError("missing share chain")
    if len(chains) == 1:
        return chains[0]
    ordered = tuple(
        sorted(chains, key=lambda item: canonical_json(chain_payload(item)))
    )
    digest = hashlib.sha256(
        canonical_json([chain_payload(item) for item in ordered]).encode()
    ).hexdigest()
    lead = ordered[0]
    return SourceChain(
        source_id=SHARE_SOURCE,
        publisher=lead.publisher,
        dataset=lead.dataset,
        licence=lead.licence,
        retrieved=lead.retrieved,
        sha256=digest,
        period=lead.period,
        method=SUM_METHOD,
        method_version="1",
    )


def qatari_group(
    confirmed: bool,
    category: str,
    mapping: CategoryMap | None,
) -> str | None:
    if not confirmed:
        return None
    if not isinstance(category, str) or not category.strip():
        return None
    if mapping is None or not mapping.confirmed:
        return None
    group = mapping.source_to_group.get(category)
    if not group:
        return None
    leaders = [
        source for source, dest in mapping.source_to_group.items() if dest == group
    ]
    if len(leaders) != 1:
        return None
    return group


def offered_activities(
    offers: Sequence[PublicOffer],
    confirmed: bool,
    code_to_activity: Mapping[str, str] | None,
) -> frozenset[str] | None:
    """The activities of the verified public rows; None where any is not known.

    The rows are those that the receipt proves, never the copy that an offer
    carries, and every year of a table counts. One code that cannot be read or
    has no activity leaves the whole cover unknown. A selected public share comes
    from the same rows through the same map, so its activity is always here.
    """
    named = [offer for offer in offers if offer.source_id == SHARE_SOURCE]
    if not named:
        return frozenset()
    if not confirmed or code_to_activity is None:
        return None
    activities: set[str] = set()
    for offer in named:
        reason, loaded = _verified(offer)
        rows = None if reason or not loaded else typed_rows(offer, loaded)
        if rows is None or offer.entry is None:
            return None
        kind = dict(offer.entry.columns).get(_CODE_FIELD, "")
        for row in rows:
            text, _fault = resolved_code(row.get(_CODE_FIELD), kind, code_to_activity)
            activity = None if text is None else code_to_activity.get(text)
            if not activity:
                return None
            activities.add(activity)
    return frozenset(activities)
