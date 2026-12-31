"""Coverage declaration structure (document 03 section 3.2)."""

import json
import re
from pathlib import Path
from typing import Any, cast

from eii_custodian.conformance.marker import check_level
from eii_custodian.conformance.tally import Tally

Json = dict[str, Any]
MONTH = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
FIELDS = (
    "contract",
    "reference_period",
    "in_scope",
    "exclusions",
    "exclusions_none_reason",
    "known_gaps",
    "months",
)
GENDER_GAP = "Employment gender: not drawn"

STATUSES = frozenset({"complete", "incomplete"})


def span_reversed(period: str) -> bool:
    """True when a YYYY-MM/YYYY-MM span ends before it starts."""
    if not isinstance(period, str) or "/" not in period:
        return False
    start, end = period.split("/", 1)
    if MONTH.fullmatch(start) is None or MONTH.fullmatch(end) is None:
        return False
    return _month_index(start) > _month_index(end)


def span_months(period: str) -> tuple[str, ...]:
    """Months named by one ordered reference period, inclusive.

    A reversed span is not a month list. Callers refuse it; they do not
    treat it as an absent period. The contract states no longest span.
    """
    if not isinstance(period, str) or span_reversed(period):
        return ()
    if MONTH.fullmatch(period):
        return (period,)
    if "/" not in period:
        return ()
    start, end = period.split("/", 1)
    if MONTH.fullmatch(start) is None or MONTH.fullmatch(end) is None:
        return ()
    months: list[str] = []
    year, month = (int(part) for part in start.split("-"))
    last_year, last_month = (int(part) for part in end.split("-"))
    while (year, month) <= (last_year, last_month):
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            month = 1
            year += 1
    return tuple(months)


def _month_index(text: str) -> int:
    year, month = text.split("-")
    return int(year) * 12 + int(month)


def read_coverage(
    bundle: Path,
    tally: Tally,
    contract: str,
    reference_period: str,
    manifest: Json | None = None,
    gender_status: str = "not_drawn",
) -> tuple[tuple[str, str], ...]:
    """Validate coverage.json and return the months whose status was accepted."""
    path = bundle / "coverage.json"
    if not path.is_file():
        tally.once("DAT-06", "COVERAGE_MISSING")
        return ()
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        tally.once("DAT-06", "COVERAGE_MISSING")
        return ()
    if not isinstance(loaded, dict):
        tally.once("DAT-06", "COVERAGE_MISSING")
        return ()
    document = cast(Json, loaded)
    if contract == "employment.v1":
        gaps = document.get("known_gaps")
        if (
            gender_status not in ("drawn", "not_drawn")
            or not isinstance(gaps, list)
            or (GENDER_GAP in gaps) != (gender_status == "not_drawn")
        ):
            tally.once("DAT-170", "GENDER_COVERAGE_MISMATCH")
    _structure(document, tally, contract, reference_period)
    check_level(
        tally,
        contract,
        document,
        manifest,
        "DAT-06",
        "COVERAGE_INVALID",
        level="coverage",
    )
    return _months(document.get("months"), tally, reference_period)


def _structure(
    document: Json, tally: Tally, contract: str, reference_period: str
) -> None:
    if any(field not in document for field in FIELDS):
        tally.once("DAT-06", "COVERAGE_INVALID")
    if "contract" in document and document.get("contract") != contract:
        tally.once("DAT-06", "COVERAGE_CONTRACT")
    if (
        "reference_period" in document
        and document.get("reference_period") != reference_period
    ):
        tally.once("DAT-06", "COVERAGE_PERIOD")
    in_scope = document.get("in_scope")
    if "in_scope" in document and (not isinstance(in_scope, str) or in_scope == ""):
        tally.once("DAT-06", "COVERAGE_INVALID")
    exclusions = document.get("exclusions")
    if "exclusions" in document and not isinstance(exclusions, list):
        tally.once("DAT-06", "COVERAGE_INVALID")
    elif isinstance(exclusions, list):
        if len(exclusions) == 0 and not document.get("exclusions_none_reason"):
            tally.once("DAT-06", "COVERAGE_MISSING")
        elif exclusions and document.get("exclusions_none_reason") not in (None, ""):
            tally.once("DAT-06", "COVERAGE_INVALID")
        for item in exclusions:
            if (
                not isinstance(item, dict)
                or "code" not in item
                or "description" not in item
                or "estimated_share" not in item
            ):
                tally.once("DAT-06", "COVERAGE_INVALID")
                break
            share = item["estimated_share"]
            if share is not None and (
                isinstance(share, bool)
                or not isinstance(share, (int, float))
                or not 0 <= share <= 1
            ):
                tally.once("DAT-06", "COVERAGE_INVALID")
    gaps = document.get("known_gaps")
    if "known_gaps" in document and not isinstance(gaps, list):
        tally.once("DAT-06", "COVERAGE_INVALID")


def _months(
    raw: object, tally: Tally, reference_period: str
) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, list):
        tally.once("DAT-06", "COVERAGE_MONTHS_ABSENT")
        return ()
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            tally.once("DAT-06", "COVERAGE_MONTH")
            continue
        month = item.get("month", "")
        status = item.get("status", "")
        if (
            not isinstance(month, str)
            or MONTH.fullmatch(month) is None
            or month in seen
        ):
            tally.once("DAT-06", "COVERAGE_MONTH")
            continue
        if not isinstance(status, str) or status not in STATUSES:
            tally.once("DAT-06", "COVERAGE_STATUS")
            continue
        seen.add(month)
        pairs.append((month, status))
    if span_reversed(reference_period):
        tally.once("DAT-05", "PERIOD_REVERSED")
    else:
        span = set(span_months(reference_period))
        if span and {month for month, _status in pairs} != span:
            tally.once("DAT-06", "COVERAGE_PERIOD")
    return tuple(pairs)
