"""Bind a public offer to the existing receipt and hash reader."""

from __future__ import annotations

from eii_custodian.publicdata.series.parse import selected_source
from eii_custodian.worldgen.calibration.selection import PublicOffer

_HASH = frozenset({"selected body hash mismatch", "snapshot_hash_mismatch"})
_RECEIPT = "incomplete receipt"
_MISMATCH = "selected receipt mismatch"


def verified_rows(
    offer: PublicOffer,
) -> tuple[str | None, list[dict[str, object]] | None]:
    """Return a value-free reason, or the rows the existing reader accepted.

    offer.source_id, the registry entry and the source chain must name one
    source. The bytes are hashed before they are parsed. A mismatch or an
    incomplete receipt is refused without copying the body into the reason.
    """
    if offer.entry is None:
        return "unreadable_public", None
    if (
        offer.source_id != offer.entry.source_id
        or offer.source_id != offer.chain.source_id
    ):
        return "mismatched_source", None
    if offer.cache is None:
        return "unreadable_public", None
    try:
        rows, _receipt = selected_source(offer.cache, offer.entry, offer.chain.sha256)
    except ValueError as exc:
        text = str(exc)
        if text in _HASH:
            return "altered_content", None
        if text == _RECEIPT:
            return "incomplete_receipt", None
        if text == _MISMATCH:
            return "mismatched_source", None
        return "unreadable_public", None
    except OSError:
        return "unreadable_public", None
    return None, rows
