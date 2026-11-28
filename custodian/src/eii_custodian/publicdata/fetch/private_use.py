"""One personal-use marker for eleven named source receipts.

The marker describes this project's use. The registry identifier stays beside
it, and every other key keeps the receipt it had before this marker existed.
"""

from __future__ import annotations

from collections.abc import Mapping

from eii_custodian.publicdata.fetch.registry import Entry

PRIVATE_USE_MARKER = "private_personal_use_not_assessed"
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
        through the ordinary field comparison.
    """
    carries_marker = receipt.get("licence_id") == PRIVATE_USE_MARKER
    carries_field = "registry_licence_id" in receipt
    if row.key not in PRIVATE_USE_KEYS:
        if carries_marker:
            return "licence_id"
        if carries_field:
            return "registry_licence_id"
        return ""
    if carries_marker or carries_field:
        observed: object = receipt["registry_licence_id"] if carries_field else None
        if observed != row.licence_id:
            return "registry_licence_id"
        expected["licence_id"] = PRIVATE_USE_MARKER
        expected["registry_licence_id"] = observed
        return ""
    expected.pop("registry_licence_id", None)
    expected["licence_id"] = row.licence_id
    return ""
