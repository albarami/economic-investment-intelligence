"""Arrivals are a flow, never people present; the declaration remains open.

Decision 0324 addresses the unit alone, and decision 0330 addresses only part
of M3. Neither closes this entry or chooses its source table and period.
"""

from typing import NoReturn

from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.worldgen.calibration.manifest import PublicAnchor

OPEN_POINTS = (
    ("M1", "source, table and period"),
    ("M2", "unit"),
    ("M3", "area, length of stay and trips for each arrival"),
    ("M4", "rule joining the two halves"),
    ("M5", "wiring into presence and flow split"),
)


def visitor_arrivals(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> NoReturn:
    """Refuse every call before examining any handed file or reviewed list."""
    raise ValueError("public_arrivals_open")
