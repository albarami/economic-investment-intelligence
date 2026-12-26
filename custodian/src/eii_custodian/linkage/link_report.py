"""The count report. It holds reason names and counts only."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LinkageReport:
    """Counts from one linkage run. No identifier, token or field value."""

    linked_job_months: int
    linked_resident_months: int
    unlinked: tuple[tuple[str, int], ...]
    merged_spells: int
    combined_biweekly: int
    deduplicated_rows: int
    rejected_identifiers: int
