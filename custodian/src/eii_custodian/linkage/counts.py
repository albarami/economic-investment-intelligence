"""Count helpers for the linkage report.

These functions return a count they are given, or the unlinked pairs in reason
order. The counters themselves are computed in assemble.py.
"""

from collections.abc import Mapping, Sequence

UNLINKED_REASONS = (
    "DUPLICATE_MONTH_WAGE",
    "EMPLOYER_ABSENT",
    "MONTH_OUTSIDE_SPELL",
    "RESIDENCE_WITHOUT_JOB",
    "SPELL_WITHOUT_WAGE",
    "WAGE_FILE_ABSENT",
    "WAGE_WITHOUT_SPELL",
)


def count_linked(rows: Sequence[object]) -> int:
    """Return how many linked rows were kept."""
    return len(rows)


def count_merged(spell_count: int, merged_count: int) -> int:
    """Return how many spells a merge absorbed."""
    return spell_count - merged_count


def count_combined_biweekly(frequencies: Sequence[str]) -> int:
    """Return how many bi-weekly records were summed into one month."""
    biweekly = sum(1 for item in frequencies if item == "B")
    if biweekly >= 2:
        return biweekly
    return 0


def count_deduplicated(before: int, after: int) -> int:
    """Return how many job rows deduplication removed."""
    return before - after


def count_rejected(found: int) -> int:
    """Return how many identifiers were rejected."""
    return found


def count_unlinked(reasons: Mapping[str, int]) -> tuple[tuple[str, int], ...]:
    """Return unlinked reason names and counts in reason order."""
    return tuple(sorted(reasons.items()))


def add_counts(parts: Sequence[int]) -> int:
    """Return the sum of already counted parts."""
    total = 0
    for part in parts:
        total += part
    return total
