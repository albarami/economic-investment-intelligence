"""Exact place-card distances, district ownership and presentation lengths."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

from eii_core.calc.point_reads import _shown_metres
from eii_core.shapes import (
    PreparedPolygon,
    decode_geometry,
    exact_point,
    great_circle_m,
)


def bar_lengths(values: Sequence[Decimal | int | None]) -> tuple[int | None, ...]:
    """One zero-based scale per measure; exact ratios, whole parts per thousand."""
    exact = [None if value is None else Fraction(value) for value in values]
    maximum = max((value for value in exact if value is not None), default=Fraction(0))
    return tuple(
        None if value is None else round(value * 1000 / maximum) if maximum else 0
        for value in exact
    )


def order_members(
    rows: Sequence[dict[str, Any]], centre: tuple[float, float] | None
) -> list[tuple[dict[str, Any], int | None]]:
    """Use unrounded metres to order; the identifier resolves equal distances."""
    if centre is None:
        return [(row, None) for row in sorted(rows, key=lambda row: row["place_id"])]
    measured = [
        (great_circle_m(centre, (float(row["lat"]), float(row["lon"]))), row)
        for row in rows
    ]
    measured.sort(key=lambda pair: (pair[0], pair[1]["place_id"]))
    return [(row, _shown_metres(distance)) for distance, row in measured]


def district_members(
    rows: Sequence[dict[str, Any]], districts: Sequence[Mapping[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    """Prepare every part once. Shared borders belong to the lower key once."""
    prepared = [
        (
            row["district_key"],
            tuple(
                PreparedPolygon(polygon) for polygon in decode_geometry(row["geometry"])
            ),
        )
        for row in sorted(districts, key=lambda row: row["district_key"])
    ]
    result: dict[str, list[dict[str, Any]]] = {key: [] for key, _ in prepared}
    for row in rows:
        point = exact_point(row["lat"], row["lon"])
        for key, parts in prepared:
            if any(part.holds(point) for part in parts):
                result[key].append(row)
                break
    return result
