"""Licensed frame geometry and exact comparison with validation layers."""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from .checks import FrameError, safe_key

# Shares are dimensionless ratios of areas. Both areas are square degrees of
# the stored longitude-latitude coordinates, so the ratio mixes no units.
_SHARE_PLACES = Decimal("0.0001")


@dataclass(frozen=True)
class Boundary:
    key: str
    name_en: str
    name_ar: str
    municipality_code: str
    geometry: BaseGeometry


def index(boundaries: list[Boundary]) -> dict[str, BaseGeometry]:
    result = {}
    for row in boundaries:
        key = safe_key(row.key)
        if key in result:
            raise FrameError("duplicate boundary key")
        result[key] = row.geometry
    return result


def parse_boundaries(rows: list[dict[str, Any]], level: str) -> list[Boundary]:
    """Read contract-named GeoJSON properties; unknown source schemas refuse."""
    key = {
        "municipality": "municipality_code",
        "zone": "zone_code",
        "district": "district_key",
    }[level]
    fields = {key, "name_en", "name_ar", "municipality_code", "geometry"}
    result = []
    for row in rows:
        if set(row) != fields:
            raise FrameError(f"{level}: geometry columns differ from contract")
        if not row["name_en"] or not row["name_ar"]:
            raise FrameError(f"{level}: bilingual name missing")
        result.append(
            Boundary(
                safe_key(row[key]),
                row["name_en"],
                row["name_ar"],
                row["municipality_code"],
                shape(row["geometry"]),
            )
        )
    index(result)
    return result


def release_rows(
    boundaries: list[Boundary], level: str, source_id: str
) -> list[dict[str, Any]]:
    expected = "bnd_muni_2025" if level == "municipality" else "bnd_hdx"
    if source_id != expected:
        raise FrameError(f"{level}: release source must be {expected}")
    key = {
        "municipality": "municipality_code",
        "zone": "zone_code",
        "district": "district_key",
    }[level]
    result = []
    for item in boundaries:
        row = {
            key: item.key,
            "name_en": item.name_en,
            "name_ar": item.name_ar,
            "geometry": item.geometry,
            "source_id": source_id,
        }
        if level != "municipality":
            row["municipality_code"] = item.municipality_code
        result.append(row)
    return result


def disagreements(
    licensed: list[Boundary], comparison: list[Boundary], level: str
) -> list[str]:
    other = index(comparison)
    result = []
    for row in licensed:
        if row.key not in other:
            result.append(f"{level} {row.key}: missing comparison")
        elif not row.geometry.equals(other[row.key]):
            result.append(f"{level} {row.key}: polygon disagreement")
    return result


@dataclass(frozen=True)
class Agreement:
    """One measured municipality pair. Shares are dimensionless."""

    key: str
    equal: bool
    licensed_share: Decimal
    published_share: Decimal


def _area_share(part: float, whole: float) -> Decimal:
    """Quantise a ratio of two areas that share the square-degree unit."""
    return Decimal(repr(part / whole)).quantize(_SHARE_PLACES, rounding=ROUND_HALF_EVEN)


def municipality_agreement(
    licensed: list[Boundary], published: list[Boundary]
) -> list[Agreement]:
    """Measured overlap for each licensed key. Nothing here is a threshold."""
    licensed_by_key = index(licensed)
    published_by_key = index(published)
    for key in sorted(licensed_by_key):
        if licensed_by_key[key].area == 0 or published_by_key[key].area == 0:
            raise FrameError("bnd_muni_2025: zero area")
    differed = set(disagreements(licensed, published, "municipality"))
    rows = []
    for key in sorted(licensed_by_key):
        licensed_polygon = licensed_by_key[key]
        published_polygon = published_by_key[key]
        intersection = licensed_polygon.intersection(published_polygon).area
        rows.append(
            Agreement(
                key,
                f"municipality {key}: polygon disagreement" not in differed,
                _area_share(intersection, licensed_polygon.area),
                _area_share(intersection, published_polygon.area),
            )
        )
    return rows
