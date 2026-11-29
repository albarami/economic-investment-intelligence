"""The 2025 municipal export, checked against the licensed municipality keys."""

from decimal import Decimal
from typing import Any

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from eii_custodian.publicdata.fetch.checks import _feature_polygon

from .checks import FrameError
from .crosswalk import municipality_key
from .geometry import Boundary, municipality_agreement

_SOURCE = "bnd_muni_2025"
_ROW_KEYS = frozenset({"name", "geo_point", "geo_shape"})
_UNMAPPED = "unmapped municipality spelling"


def _floats(value: Any) -> Any:
    """read_cached parses JSON floats as Decimal; the form check accepts float."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_floats(item) for item in value]
    if isinstance(value, dict):
        return {key: _floats(item) for key, item in value.items()}
    return value


def _polygon(feature: dict[str, Any]) -> BaseGeometry:
    floated = _floats(feature)
    if not _feature_polygon(floated):
        raise FrameError(f"{_SOURCE}: shape")
    polygon = shape(floated["geometry"])
    if polygon.is_empty:
        raise FrameError(f"{_SOURCE}: empty geometry")
    if not polygon.is_valid:
        raise FrameError(f"{_SOURCE}: invalid geometry")
    return polygon


def _resolved_key(name: object, names: list[dict[str, str]]) -> str:
    if not isinstance(name, str) or name == "":
        raise FrameError(f"{_SOURCE}: name")
    try:
        return municipality_key(name, names)
    except FrameError as error:
        if str(error) != _UNMAPPED:
            raise
        raise FrameError(f"{_SOURCE}: unmapped name") from None


def published_boundaries(
    payload: Any, names: list[dict[str, str]], licensed_keys: set[str]
) -> list[Boundary]:
    """Resolve one published polygon per licensed municipality key."""
    if not isinstance(payload, list):
        raise FrameError(f"{_SOURCE}: payload is not a list")
    keys: list[str] = []
    polygons: list[BaseGeometry] = []
    for row in payload:
        if not isinstance(row, dict):
            raise FrameError(f"{_SOURCE}: row is not an object")
        if row.keys() - _ROW_KEYS:
            raise FrameError(f"{_SOURCE}: extra row key")
        if _ROW_KEYS - row.keys():
            raise FrameError(f"{_SOURCE}: missing row key")
        keys.append(_resolved_key(row["name"], names))
        polygons.append(_polygon(row["geo_shape"]))
    duplicated = sorted({key for key in keys if keys.count(key) > 1})
    if duplicated:
        raise FrameError(f"{_SOURCE}: duplicate key " + " ".join(duplicated))
    found = set(keys)
    parts = []
    missing = sorted(licensed_keys - found)
    extra = sorted(found - licensed_keys)
    if missing:
        parts.append("missing keys " + " ".join(missing))
    if extra:
        parts.append("extra keys " + " ".join(extra))
    if parts:
        raise FrameError(f"{_SOURCE}: " + "; ".join(parts))
    return [
        Boundary(key, "", "", key, polygon)
        for key, polygon in zip(keys, polygons, strict=True)
    ]


def agreement_lines(licensed: list[Boundary], published: list[Boundary]) -> list[str]:
    """One measured line per key, then the count. No share refuses."""
    rows = municipality_agreement(licensed, published)
    lines = [
        (
            f"{_SOURCE}: municipality {row.key}: equal={str(row.equal).lower()} "
            f"licensed_share={row.licensed_share:.4f} "
            f"published_share={row.published_share:.4f}"
        )
        for row in rows
    ]
    equal = sum(row.equal for row in rows)
    count = len(rows)
    lines.append(
        f"{_SOURCE}: compared {count} of {count} municipality keys "
        f"with bnd_hdx; equal {equal}"
    )
    return lines
