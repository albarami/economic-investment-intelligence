"""The world's single door to the shared SYN-20 name inventory check."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from eii_custodian.publicdata.name_inventory import (
    Contribution,
    check_inventory,
    normalise_collision_name,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal, _read_manifest

_KEY = "name.min_edit_distance"


def _read_limit(path: Path) -> int:
    failure = None
    try:
        raw = _read_manifest(path, frozenset({_KEY}), None)
    except (ValueError, TypeError) as error:
        failure = "invalid_calibration"
        if isinstance(error, WorldRefusal) and str(error) == "missing_calibration":
            failure = "missing_calibration"
            try:
                if _KEY in _read_manifest(path, frozenset(), None):
                    failure = "invalid_calibration"
            except (ValueError, TypeError):
                pass
    if failure is not None:
        raise WorldRefusal(failure)
    entry = raw[_KEY]
    value = entry.get("value")
    if (
        entry.get("status") != "ASSUMED"
        or isinstance(value, bool)
        or not isinstance(value, int)
        or value < 1
    ):
        raise WorldRefusal("invalid_calibration")
    return value


def check_world_labels(
    labels_file: Path,
    parameter_file: Path,
    contributions: Sequence[Contribution],
    required_sources: frozenset[str],
) -> None:
    """Refuse invalid labels, unruled calibration, incomplete names or collisions."""
    labels = None
    try:
        labels = json.loads(labels_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        pass
    if (
        not isinstance(labels, list)
        or not labels
        or any(not isinstance(label, str) for label in labels)
    ):
        raise WorldRefusal("label_file_invalid")
    normal = [normalise_collision_name(label) for label in labels]
    if not all(normal) or len(set(normal)) != len(normal):
        raise WorldRefusal("label_file_invalid")
    limit = _read_limit(parameter_file)
    seen: set[str] = set()
    for source in contributions:
        if source.source_id not in required_sources or source.source_id in seen:
            raise WorldRefusal("name_source_unknown")
        seen.add(source.source_id)
        if not any(char.isalnum() for name in source.names for char in name):
            raise WorldRefusal("name_source_missing")
    if seen != required_sources:
        raise WorldRefusal("name_source_missing")
    if not check_inventory(labels, contributions, limit).ok:
        raise WorldRefusal("name_collision")
