"""One personal-use marker for eleven named source receipts.

The marker describes this project's use. The registry identifier stays beside
it, and every other key keeps the receipt it had before this marker existed.
"""

from __future__ import annotations

from collections.abc import Mapping

from eii_custodian.publicdata.fetch.registry import Entry

PRIVATE_USE_MARKER = "private_personal_use_not_assessed"
REGISTRY_FIELD = "registry_licence_id"
_REQUIRED = object()
PRIVATE_USE_KEYS = frozenset(
    {
        "gis_address",
        "gis_context",
        "gis_land_price",
        "gis_landmarks",
        "gis_locator",
        "gis_parcels",
        "gis_phcc",
        "gis_poi_comm",
        "gis_rail",
        "gis_zoning",
        "price_ext/producer-price-index-ppi",
    }
)


def apply_private_use_licence(
    entry: Entry, sidecar: dict[str, object]
) -> dict[str, object]:
    """Return the sidecar, with the marker and registry licence for a listed key.

    Args:
        entry: Registry row whose key selects the marker.
        sidecar: Receipt the writer built with the registry licence still in place.

    Returns:
        The same mapping for every other key. For a listed key, licence_id is
        the marker and registry_licence_id is the row's licence identifier.
    """
    if entry.key not in PRIVATE_USE_KEYS:
        return sidecar
    written: dict[str, object] = {}
    for name, value in sidecar.items():
        if name == "licence_id":
            written[name] = PRIVATE_USE_MARKER
            written["registry_licence_id"] = entry.licence_id
        else:
            written[name] = value
    return written


def receipt_licence_disagreement(entry: Entry, receipt: Mapping[str, object]) -> str:
    """The one receipt-licence rule every reader applies (decision 0135 item 3).

    Args:
        entry: Registry row the receipt is read against.
        receipt: Observed receipt.

    Returns:
        An empty string for a listed key's private format or any key's original
        format. Otherwise ``registry_licence_id`` (a listed key's marker with a
        missing or different identifier, or that field on an unlisted key) or
        ``licence_id`` (every other licence disagreement, including the marker
        on an unlisted key).
    """
    carries_marker = receipt.get("licence_id") == PRIVATE_USE_MARKER
    carries_field = REGISTRY_FIELD in receipt
    if entry.key not in PRIVATE_USE_KEYS:
        if carries_marker:
            return "licence_id"
        if carries_field:
            return REGISTRY_FIELD
    elif carries_marker:
        if not carries_field or receipt[REGISTRY_FIELD] != entry.licence_id:
            return REGISTRY_FIELD
        return ""
    elif carries_field:
        return "licence_id"
    return "" if receipt.get("licence_id") == entry.licence_id else "licence_id"


def released_licence_id(
    receipt: Mapping[str, object], default: object = _REQUIRED
) -> object:
    """The licence a release copies: unchanged from the registry row's value.

    Args:
        receipt: A receipt its reader has already validated.
        default: The caller's value for an absent licence_id; without it an
            absent licence_id raises KeyError, as an item read does.

    Returns:
        A listed key's private-format receipt releases its registry_licence_id;
        every other receipt releases its licence_id.
    """
    if (
        receipt.get("key") in PRIVATE_USE_KEYS
        and receipt.get("licence_id") == PRIVATE_USE_MARKER
        and REGISTRY_FIELD in receipt
    ):
        return receipt[REGISTRY_FIELD]
    if default is _REQUIRED:
        return receipt["licence_id"]
    return receipt.get("licence_id", default)


def align_private_use_expected(
    row: Entry,
    receipt: Mapping[str, object],
    expected: dict[str, object],
) -> str:
    """Accept the private or original format, and refuse the marker elsewhere.

    Args:
        row: Registry row the receipt is checked against.
        receipt: Observed receipt.
        expected: Writer sidecar for this row. A historical listed-key receipt
            rewrites this mapping back to the original format.

    Returns:
        A closed refusal reason, or an empty string when the format may continue
        through the ordinary field comparison. A receipt without the marker or
        the field leaves its licence to that comparison.
    """
    if (
        receipt.get("licence_id") != PRIVATE_USE_MARKER
        and REGISTRY_FIELD not in receipt
    ):
        expected.pop(REGISTRY_FIELD, None)
        expected["licence_id"] = row.licence_id
        return ""
    if reason := receipt_licence_disagreement(row, receipt):
        return reason
    expected["licence_id"] = PRIVATE_USE_MARKER
    expected[REGISTRY_FIELD] = receipt[REGISTRY_FIELD]
    return ""
