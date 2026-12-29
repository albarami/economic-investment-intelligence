"""Complete source contributions and per-source collision measurements for S4-T05."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .places_fsq.names import NameCheck, check_labels
from .places_fsq.names import normalise_collision_name as normalise_collision_name


@dataclass(frozen=True, repr=False)
class Contribution:
    source_id: str
    names: tuple[str, ...]
    lineage: Mapping[str, object]


def check_inventory(
    labels: Sequence[str],
    contributions: Sequence[Contribution],
    min_edit_distance: int,
) -> NameCheck:
    """Compose all names before any display filter or deduplication."""
    return check_labels(
        labels,
        tuple(name for source in contributions for name in source.names),
        min_edit_distance,
    )


def measure_collisions(
    labels: Sequence[str], contributions: Sequence[Contribution]
) -> dict[str, dict[int, int]]:
    """Count colliding labels per source at each trial limit; select no limit."""
    grouped: dict[str, list[Contribution]] = {}
    for source in contributions:
        grouped.setdefault(source.source_id, []).append(source)
    return {
        source: {
            limit: len(check_inventory(labels, parts, limit).collisions)
            for limit in (1, 2, 3)
        }
        for source, parts in grouped.items()
    }
