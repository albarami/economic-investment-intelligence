"""Observed counts and shares. Published figures stay as written and are compared."""

import csv
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from eii_custodian.conformance.constants import (
    ACTIVITY_BUCKETS,
    ACTIVITY_TOTAL,
    MISLEADING_LEGACY_ACTIVITIES,
    MISLEADING_LEGACY_CODES,
    WAGE_FLOOR,
)
from eii_custodian.conformance.locate import repository_root

Row = dict[str, str]
ONE = Decimal("1")
HUNDRED = Decimal("100")
TENTH = Decimal("0.1")


def half_up_whole(amount: Decimal) -> int:
    """Round half up to a whole QAR before banding (DAT-17)."""
    return int(amount.quantize(ONE, rounding=ROUND_HALF_UP))


def load_wage_bands() -> tuple[tuple[str, int | None, int | None], ...]:
    """Load the twelve boundaries from the contract band table."""
    path = repository_root() / "contracts" / "bands" / "wage_bands.csv"
    bands: list[tuple[str, int | None, int | None]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            lower = (
                int(row["lower_inclusive_qar"]) if row["lower_inclusive_qar"] else None
            )
            upper = (
                int(row["upper_inclusive_qar"]) if row["upper_inclusive_qar"] else None
            )
            bands.append((row["band"], lower, upper))
    return tuple(bands)


def band_of_whole(
    amount: int, bands: tuple[tuple[str, int | None, int | None], ...]
) -> str:
    """Return the band that contains one whole-QAR amount."""
    for name, lower, upper in bands:
        if lower is not None and amount < lower:
            continue
        if upper is not None and amount > upper:
            continue
        return name
    return ""


def band_month_total(amounts: tuple[Decimal, ...]) -> str:
    """Band the month total. Bi-weekly amounts are summed before banding (DAT-44)."""
    total = sum(amounts, Decimal("0"))
    return band_of_whole(half_up_whole(total), load_wage_bands())


def displayed_percent(count: int, total: int) -> Decimal:
    """One-decimal half-up percentage. The published display figures use this rounding."""
    if total == 0:
        return Decimal("0.0")
    return (Decimal(count) * HUNDRED / Decimal(total)).quantize(
        TENTH, rounding=ROUND_HALF_UP
    )


def classify_activity(code: str, isic_classes: frozenset[str]) -> str:
    """Place one activity code in the four groups of document 03 section 6.1."""
    if code.isdigit() and len(code) == 7 and code[:4] in isic_classes:
        return "isic_seven"
    if code.isdigit() and len(code) == 7:
        return "other_seven"
    if code.isdigit() and len(code) == 6:
        return "legacy_six"
    if code.isdigit() and len(code) in {5, 8}:
        return "other_length"
    return "unclassified"


def activity_discrepancies(
    codes: tuple[str, ...],
    isic_classes: frozenset[str],
    misleading_legacy_codes: frozenset[str],
) -> tuple[str, ...]:
    """Compare observed buckets with the pinned published counts and percentages."""
    grouped: dict[str, list[str]] = {name: [] for name, *_rest in ACTIVITY_BUCKETS}
    for code in codes:
        kind = classify_activity(code, isic_classes)
        if kind not in grouped:
            return ("unclassified",)
        grouped[kind].append(code)
    defects: list[str] = []
    if len(codes) != ACTIVITY_TOTAL:
        defects.append("total")
    for name, count, percent, distinct in ACTIVITY_BUCKETS:
        observed = grouped[name]
        if len(observed) != count:
            defects.append(f"count:{name}")
        if displayed_percent(len(observed), ACTIVITY_TOTAL) != percent:
            defects.append(f"percent:{name}")
        if len(set(observed)) != distinct:
            defects.append(f"codes:{name}")
    legacy_hits = [code for code in codes if code in misleading_legacy_codes]
    if len(legacy_hits) != MISLEADING_LEGACY_ACTIVITIES:
        defects.append("misleading_activities")
    if len(set(legacy_hits)) != MISLEADING_LEGACY_CODES:
        defects.append("misleading_codes")
    displayed = [
        displayed_percent(len(grouped[name]), ACTIVITY_TOTAL)
        for name, *_rest in ACTIVITY_BUCKETS
    ]
    if sum(displayed, Decimal("0")) != Decimal("100.0"):
        defects.append("percent_sum")
    return tuple(defects)


def share_reaches(numerator: int, denominator: int, limit: Decimal) -> bool:
    """True when numerator/denominator is at least a pinned share."""
    if denominator == 0:
        return False
    return Decimal(numerator) / Decimal(denominator) >= limit


def share_exceeds(numerator: int, denominator: int, limit: Decimal) -> bool:
    """True when numerator/denominator is strictly above a pinned share."""
    if denominator == 0:
        return False
    return Decimal(numerator) / Decimal(denominator) > limit


def share_below(numerator: int, denominator: int, limit: Decimal) -> bool:
    """True when numerator/denominator is strictly below a pinned share."""
    if denominator == 0:
        return True
    return Decimal(numerator) / Decimal(denominator) < limit


def basic_below_floor(amount: str) -> bool:
    """True when a full-month basic salary is below the published floor."""
    return Decimal(amount) < Decimal(WAGE_FLOOR)


def count_values(rows: tuple[Row, ...] | list[Row], column: str) -> Counter[str]:
    """Count non-empty values of one column."""
    return Counter(row[column] for row in rows if row.get(column, "") != "")
