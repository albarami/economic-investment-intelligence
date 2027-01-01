"""Disabled mean-stay declaration and its byte-only adapter.

The real export's labels have not been read or reviewed. No reviewed list is
installed here, and no real-table label is a default. This row is deliberately
outside COMPUTED. Reviewed bytes must be one JSON object with exactly months
(twelve distinct nonblank strings), guests_label and nights_label (distinct
nonblank strings). The existing method selects the latest complete year; this
row therefore takes no complete_years selection.
"""

from __future__ import annotations

from fractions import Fraction

from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.series.stay_length import _labels, mean_length_of_stay
from eii_custodian.worldgen.calibration.computed import ComputedRow
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.employment.constants import RECORD_PAIR
from eii_custodian.worldgen.sealed import json_object


def _reviewed(body: bytes | None) -> tuple[tuple[str, ...], str, str]:
    failed = False
    months: tuple[str, ...] = ()
    guests = nights = ""
    try:
        if type(body) is not bytes:
            raise ValueError
        document = json_object(body, "WORLD_INPUT")
        if set(document) != {"months", "guests_label", "nights_label"}:
            raise ValueError
        _labels(document["months"], document["guests_label"], document["nights_label"])
        months = tuple(document["months"])
        guests, nights = document["guests_label"], document["nights_label"]
    except Exception:
        failed = True
    if failed:
        raise ValueError("STAY_REVIEWED")
    return months, guests, nights


def visitor_stay(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> Fraction:
    """Return {guest nights}/{guests} as exact {nights per guest}, unrounded."""
    if (
        type(files) is not tuple
        or len(files) != 1
        or type(files[0]) is not tuple
        or len(files[0]) != RECORD_PAIR
        or type(files[0][0]) is not Entry
        or type(files[0][1]) is not PublicAnchor
        or type(complete_years) is not tuple
        or complete_years != ()
    ):
        raise ValueError("STAY_INPUT")
    months, guests, nights = _reviewed(reviewed)
    entry, anchor = files[0]
    failed = False
    result: Fraction = Fraction(0)
    try:
        result = mean_length_of_stay(
            entry, anchor.payload, anchor.sha256, months, guests, nights
        ).ratio
    except Exception:
        failed = True
    if failed:
        raise ValueError("STAY_FUNCTION")
    return result


VISITOR_STAY = ComputedRow(
    key="mob.visitor_stay_nights",
    computed_by="visitor_stay",
    version="v1",
    function=visitor_stay,
    source_keys=("hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month",),
    source_ids=("hotel_ext",),
    unit="nights per guest",
    result="number",
    needs_complete_years=False,
)
