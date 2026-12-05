"""One definition of an ordinary BestTime key state.

A key is present when its value is non-empty after stripping blanks. The
keyless result is a coverage label, "not measured", never an evidence status.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

PRIVATE = "BESTTIME_API_KEY_PRIVATE"
PUBLIC = "BESTTIME_API_KEY_PUBLIC"
BESTTIME_KEYS_ABSENT = "besttime_keys_absent"
BESTTIME_KEY_PAIR_INCOMPLETE = "besttime_key_pair_incomplete"
BESTTIME_ABSENCE_COVERAGE = "not measured"
# The row's existing caveat. Completeness accepts it for this absence.
BESTTIME_ABSENCE_CAVEAT = "relative_busyness_not_people"


def key_present(environ: Mapping[str, str], name: str) -> bool:
    """Return whether one key is present."""
    return bool(environ.get(name, "").strip())


def both_keys_present(environ: Mapping[str, str]) -> bool:
    """Return whether the ordinary pair is complete."""
    return key_present(environ, PRIVATE) and key_present(environ, PUBLIC)


def credential_bytes(
    environ: Mapping[str, str], *, ordinary_nonempty: bool = False
) -> tuple[str, ...]:
    """Keep raw nonempty values; normalize blanks only for the ordinary venue pass.

    Every present value is returned unchanged, including surrounding characters.
    Empty-list, bootstrap and handoff callers retain the base raw-value scan.
    """
    return tuple(
        environ[name]
        for name in (PRIVATE, PUBLIC)
        if environ.get(name) and (not ordinary_nonempty or key_present(environ, name))
    )


def retained_evidence_kinds(
    directory: Path, *, memory_receipt: bool, memory_table: bool
) -> frozenset[str]:
    """Name held BestTime evidence without verifying or deleting it."""
    found: set[str] = set()
    if memory_receipt:
        found.add("memory_receipt")
    if memory_table:
        found.add("memory_table")
    if (directory / "manifest.json").is_file():
        found.add("manifest")
    if any(directory.glob("*.meta.json")) or any(directory.glob("*/*.meta.json")):
        found.add("receipt")
    if any(directory.glob("*.jsonl")) or any(directory.glob("*/*.jsonl")):
        found.add("table")
    return frozenset(found)


def ordinary_keyless_absence(
    environ: Mapping[str, str], venue_count: int, *, bootstrap: bool = False
) -> bool:
    """Return whether an ordinary pass with venues has neither key."""
    if bootstrap or venue_count <= 0:
        return False
    return not key_present(environ, PRIVATE) and not key_present(environ, PUBLIC)


def ordinary_key_pair_incomplete(
    environ: Mapping[str, str], venue_count: int, *, bootstrap: bool = False
) -> bool:
    """Return whether an ordinary pass with venues has exactly one key."""
    if bootstrap or venue_count <= 0:
        return False
    present = (key_present(environ, PRIVATE), key_present(environ, PUBLIC))
    return present[0] != present[1]
