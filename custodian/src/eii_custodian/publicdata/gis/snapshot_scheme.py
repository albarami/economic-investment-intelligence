"""Validate the declared QNG scheme and enumerate intersecting national-land tiles."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from .snapshot_policy import SnapshotRefusal, level_allowed

# Dimensionless ratios to canonical level ten (metres per pixel).
RATIOS = (2000, 1000, 500, 250, 100, 50, 25, 10, 5, 2.5, 1)


@dataclass(frozen=True, order=True)
class Tile:
    level: int
    row: int
    column: int

    def key(self) -> tuple[int, int, int]:
        return self.level, self.row, self.column


@dataclass(frozen=True)
class Scheme:
    x: float
    y: float
    resolutions: tuple[float | None, ...]
    extent: tuple[float, float, float, float]
    native_levels: tuple[int | None, ...]

    @property
    def levels(self) -> tuple[int, ...]:
        return tuple(
            level
            for level, resolution in enumerate(self.resolutions)
            if resolution is not None
        )

    def compatible(self, other: Scheme) -> bool:
        # A dated image may have its own coverage extent without changing its grid.
        return (self.x, self.y) == (other.x, other.y) and all(
            left == right
            for left, right in zip(self.resolutions, other.resolutions, strict=True)
            if left is not None and right is not None
        )


def _number(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise SnapshotRefusal("metadata_number")
    return float(value)


def read_scheme(body: bytes) -> Scheme:
    try:
        data = json.loads(body)
        tile = data["tileInfo"]
        extent = data["fullExtent"]
        if tile["rows"] != 512 or tile["cols"] != 512 or tile["format"] != "JPEG":
            raise SnapshotRefusal("metadata_tile_format")
        for spatial in (tile["spatialReference"], extent["spatialReference"]):
            if spatial.get("latestWkid", spatial.get("wkid")) != 2932:
                raise SnapshotRefusal("metadata_crs")
        lods = tile["lods"]
        levels: dict[int, float] = {}
        for row in lods:
            native = row["level"]
            if type(native) is not int or native < 0 or native in levels:
                raise SnapshotRefusal("metadata_levels")
            levels[native] = _number(row["resolution"])
        ordered = [levels[native] for native in sorted(levels)]
        caps = [value for value in ordered if 0.52 <= value <= 0.54]
        if len(caps) != 1:
            raise SnapshotRefusal("metadata_levels")
        if any(value <= 0 for value in ordered) or any(
            a <= b for a, b in pairwise(ordered)
        ):
            raise SnapshotRefusal("metadata_resolution")
        cap = caps[0]  # metres per pixel; all ratios below are dimensionless.
        resolutions: list[float | None] = [None] * len(RATIOS)
        native_levels: list[int | None] = [None] * len(RATIOS)
        for native, resolution in levels.items():
            if resolution < cap:
                continue
            matches = [
                level
                for level, ratio in enumerate(RATIOS)
                if math.isclose(resolution / cap, ratio, rel_tol=1e-6)
            ]
            if not matches:
                raise SnapshotRefusal("metadata_resolution")
            level = matches[0]
            if native_levels[level] is not None:
                raise SnapshotRefusal("metadata_levels")
            resolutions[level] = resolution
            native_levels[level] = native
        bounds = tuple(
            _number(extent[name]) for name in ("xmin", "ymin", "xmax", "ymax")
        )
        xmin, ymin, xmax, ymax = bounds
        if not xmin < xmax or not ymin < ymax:
            raise SnapshotRefusal("metadata_extent")
        return Scheme(
            _number(tile["origin"]["x"]),
            _number(tile["origin"]["y"]),
            tuple(resolutions),
            (xmin, ymin, xmax, ymax),
            tuple(native_levels),
        )
    except SnapshotRefusal:
        raise
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        raise SnapshotRefusal("metadata_incompatible") from None


def enumerate_tiles(
    scheme: Scheme,
    land_qng: BaseGeometry,
    *,
    levels: tuple[int, ...] | None = None,
) -> tuple[Tile, ...]:
    selected = scheme.levels if levels is None else levels
    for level in selected:
        level_allowed(level)
        if scheme.resolutions[level] is None:
            raise SnapshotRefusal("metadata_level_missing")
    if (
        land_qng.is_empty
        or not land_qng.is_valid
        or land_qng.geom_type not in {"Polygon", "MultiPolygon"}
    ):
        raise SnapshotRefusal("boundary_invalid")
    # Enumerate the whole country; extent differences are recorded as coverage gaps.
    xmin, ymin, xmax, ymax = land_qng.bounds
    if scheme.x > xmin or scheme.y < ymax:
        raise SnapshotRefusal("metadata_origin_coverage")
    result = []
    for level in sorted(set(selected)):
        resolution = scheme.resolutions[level]
        if resolution is None:
            raise SnapshotRefusal("metadata_level_missing")
        span = 512 * resolution
        for row in range(
            max(0, math.floor((scheme.y - ymax) / span)),
            math.floor((scheme.y - ymin) / span) + 1,
        ):
            for column in range(
                max(0, math.floor((xmin - scheme.x) / span)),
                math.floor((xmax - scheme.x) / span) + 1,
            ):
                cell = box(
                    scheme.x + column * span,
                    scheme.y - (row + 1) * span,
                    scheme.x + (column + 1) * span,
                    scheme.y - row * span,
                )
                if cell.intersects(land_qng):
                    result.append(Tile(level, row, column))
    if not result:
        raise SnapshotRefusal("boundary_no_tiles")
    return tuple(result)
