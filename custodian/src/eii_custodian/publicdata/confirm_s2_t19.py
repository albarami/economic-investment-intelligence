"""Pure per-key binding of T19 registrations to one run's supplied receipts."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from .confirm_s2_t13 import Confirmation, own_run_pending
from .fetch.own_run import OWN_RUN_CAVEAT, OWN_RUN_REASON, is_own_run_entry
from .fetch.registry import Entry

Disposition = Literal["receipt_bound", "skip_field", "own_run_pending", "refused"]
SKIP_KEYS = frozenset({"gis_boundaries", "gis_imagery_history"})


@dataclass(frozen=True)
class Binding:
    key: str
    disposition: Disposition = "refused"
    reason: str = ""
    sha256: str = ""
    retrieved_utc: str = ""
    review_ref: str = ""
    registered_reason: str = ""
    caveat: str = ""


def _one(
    registration: Mapping[str, object],
    entry: Entry | None,
    receipt: Mapping[str, object] | None,
    confirmation: Confirmation,
) -> Binding:
    key = str(registration["key"])
    bound = Binding(key)
    review = registration.get("review_ref")
    outcome = registration.get("outcome")
    if entry is None:
        return replace(bound, reason="registry_key_missing")
    if not isinstance(review, str) or not review.strip():
        return replace(bound, reason="review_ref_missing")
    bound = replace(bound, review_ref=review)
    if outcome not in ("registered_not_fetched", "absent"):
        return replace(bound, reason="registration_outcome_invalid")
    if entry.skip_reason or outcome == "absent":
        if receipt is not None:
            return replace(bound, reason="skip_has_receipt")
        if outcome != "absent":
            return replace(bound, reason="skip_registration_outcome")
        if key not in SKIP_KEYS:
            return replace(bound, reason="skip_key_not_permitted")
        if not entry.skip_reason:
            return replace(bound, reason="skip_reason_missing")
        return replace(
            bound,
            disposition="skip_field",
            reason=entry.skip_reason,
            registered_reason=str(registration.get("skip_reason") or ""),
        )
    if receipt is None:
        if is_own_run_entry(entry):
            try:
                pending = own_run_pending(confirmation, entry, receipt)
            except ValueError:
                pending = False
            if pending:
                return replace(
                    bound,
                    disposition="own_run_pending",
                    reason=OWN_RUN_REASON,
                    caveat=OWN_RUN_CAVEAT,
                )
            return replace(bound, reason="own_run_not_pending")
        return replace(bound, reason="receipt_missing")
    if receipt.get("key") != key:
        return replace(bound, reason="receipt_key_mismatch")
    digest, retrieved = receipt.get("sha256"), receipt.get("retrieved_utc")
    if not isinstance(digest, str) or not digest.strip():
        return replace(bound, reason="receipt_hash_missing")
    if not isinstance(retrieved, str) or not retrieved.strip():
        return replace(bound, reason="receipt_time_missing")
    return replace(
        bound, disposition="receipt_bound", sha256=digest, retrieved_utc=retrieved
    )


def bind(
    registrations: Sequence[Mapping[str, object]],
    entries: Sequence[Entry],
    receipts: Mapping[str, Mapping[str, object]],
    confirmation: Confirmation,
) -> tuple[Binding, ...]:
    """Retain every registration row; duplicate identities refuse every copy."""
    counts = Counter(str(row["key"]) for row in registrations)
    registry = {entry.key: entry for entry in entries}
    return tuple(
        Binding(str(row["key"]), reason="duplicate_key")
        if counts[str(row["key"])] != 1
        else _one(
            row,
            registry.get(str(row["key"])),
            receipts.get(str(row["key"])),
            confirmation,
        )
        for row in registrations
    )
