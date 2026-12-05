"""One definition of an ordinary BestTime key state.

A key is present when its value is non-empty after stripping blanks. The
keyless result is a coverage label, "not measured", never an evidence status.
"""

from __future__ import annotations

from collections.abc import Mapping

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
