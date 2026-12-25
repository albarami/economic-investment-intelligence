"""Snapshot-dated ``as_of`` on property price release rows."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.fetch.snapshots import utc
from eii_custodian.publicdata.property.bulletin import Deal

PRICE_MEASURES = frozenset(
    {
        "median_price",
        "guide_price",
        "guide_price_low",
        "guide_price_high",
        "deal_value",
        "median_price_per_ft2",
        "median_price_per_m2",
        "land_median_price_per_ft2",
    }
)


def as_of_from_receipt(receipt: Mapping[str, object] | None) -> str:
    """Return the ISO date of one named snapshot's ``retrieved_utc``."""
    if receipt is None or not receipt.get("retrieved_utc"):
        raise AdditionError("price_as_of_missing")
    return utc(receipt["retrieved_utc"]).date().isoformat()


def row_has_price_figure(row: Mapping[str, object]) -> bool:
    """True when the row carries a non-null price measure."""
    return any(
        row.get(name) is not None and row.get(name) != "" for name in PRICE_MEASURES
    )


def require_price_as_of(row: Mapping[str, object], expected: str) -> None:
    """Refuse a price row whose ``as_of`` is absent or not the named snapshot."""
    value = row.get("as_of")
    if not isinstance(value, str) or not value or value != expected:
        raise AdditionError("price_as_of_missing")


def require_rows_price_as_of(rows: Iterable[Mapping[str, object]]) -> None:
    """Refuse any price row that lacks a non-empty ``as_of``."""
    for row in rows:
        if row_has_price_figure(row):
            value = row.get("as_of")
            if not isinstance(value, str) or not value:
                raise AdditionError("price_as_of_missing")


def require_rows_match_sources(
    rows: Iterable[Mapping[str, object]],
    as_of_by_source: Mapping[str, str],
) -> None:
    """Refuse a price row whose ``as_of`` is absent or not from its snapshots."""
    allowed = set(as_of_by_source.values())
    require_rows_price_as_of(rows)
    for row in rows:
        if row_has_price_figure(row):
            value = row.get("as_of")
            if not isinstance(value, str) or value not in allowed:
                raise AdditionError("price_as_of_missing")


def group_as_of(deals: Iterable[Deal], as_of_by_source: Mapping[str, str]) -> str:
    """One ``as_of`` for a deal group; refuse unlike snapshot dates."""
    stamps = {as_of_by_source[deal.source_id] for deal in deals}
    if len(stamps) != 1:
        raise AdditionError("price_as_of_mismatch")
    return next(iter(stamps))


def stamp_price_as_of(row: dict[str, object], as_of: str) -> dict[str, object]:
    """Copy a row and attach the snapshot date when it carries a price measure."""
    stamped = dict(row)
    if row_has_price_figure(row):
        stamped["as_of"] = as_of
    return stamped


SOURCE_AS_OF_COLUMNS = {
    "prop_sales": "as_of_prop_sales",
    "prop_resi_units": "as_of_prop_resi_units",
}


def quarter_dates(
    deals: Iterable[Deal], as_of_by_source: Mapping[str, str]
) -> dict[str, str | None]:
    """Keep each contributing source's date and only a shared common date."""
    sources = {deal.source_id for deal in deals}
    dates: dict[str, str | None] = {}
    for source, column in SOURCE_AS_OF_COLUMNS.items():
        stamp = as_of_by_source.get(source) if source in sources else None
        if source in sources and not stamp:
            raise AdditionError("price_as_of_missing")
        dates[column] = stamp
    stamps = {stamp for stamp in dates.values() if stamp is not None}
    dates["as_of"] = next(iter(stamps)) if len(stamps) == 1 else None
    return dates


def require_quarter_dates(
    row: Mapping[str, object], expected: Mapping[str, str | None]
) -> None:
    """Check quarter dates against exactly the row's contributing snapshots."""
    for column in SOURCE_AS_OF_COLUMNS.values():
        stamp = expected[column]
        value = row.get(column)
        if stamp is None:
            if value is not None:
                raise AdditionError("price_as_of_mismatch")
        elif value is None or value == "":
            raise AdditionError("price_as_of_missing")
        elif value != stamp:
            raise AdditionError("price_as_of_mismatch")
    common = expected["as_of"]
    if common is None:
        if row.get("as_of") is not None:
            raise AdditionError("price_as_of_mismatch")
    else:
        require_price_as_of(row, common)
