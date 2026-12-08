"""PUB-83 national establishment totals from the publisher's long activity rows."""

from decimal import Decimal, InvalidOperation
from typing import Any

from .checks import FrameError
from .mapping import fields

COUNT_INDICATOR = "Number of Establishments"
COUNT_ARABIC = "عدد المنشآت"
SHARE_ESTABLISHMENTS = ("Percentage of Establishments", "نسبة المنشآت")
SHARE_CHANGE = (
    "Percentage Change from 2010 to 2020",
    "نسبة التغير من 2010 إلى 2020",
)
INDICATOR_ARABIC = {
    COUNT_INDICATOR: COUNT_ARABIC,
    SHARE_ESTABLISHMENTS[0]: SHARE_ESTABLISHMENTS[1],
    SHARE_CHANGE[0]: SHARE_CHANGE[1],
}
INDICATOR_YEARS = {
    COUNT_INDICATOR: frozenset({"2010", "2020"}),
    SHARE_ESTABLISHMENTS[0]: frozenset({"2010", "2020"}),
    SHARE_CHANGE[0]: frozenset({"2020"}),
}
REQUIRED_CELLS = frozenset(
    (indicator, year) for indicator, years in INDICATOR_YEARS.items() for year in years
)
OUTPUT_PERIODS = ("2020", "2010")
TEXT_FIELDS = (
    "year",
    "economic_activity",
    "economic_activity_ar",
    "indicator",
    "lmw_shr",
)
NUMBER_TYPES = (int, float, Decimal)


def establishment_rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        raise FrameError("est_census: expected list")
    if not payload:
        raise FrameError("est_census: empty_records")
    totals = dict.fromkeys(OUTPUT_PERIODS, 0)
    seen: set[tuple[str, str, str]] = set()
    labels: dict[str, str] = {}
    present: dict[str, set[tuple[str, str]]] = {}
    for row in payload:
        _read_row(row, totals, seen, labels, present)
    for cells in present.values():
        if not REQUIRED_CELLS <= cells:
            raise FrameError("est_census: incomplete_activity")
    return [
        {
            "period": year,
            "indicator": "establishments",
            "unit": "establishments",
            "value": totals[year],
        }
        for year in OUTPUT_PERIODS
    ]


def _expected(row: Any) -> dict[str, type[Any]]:
    """The percentage-field rule: int, float or Decimal, and bool is not a number."""
    kind: type[Any] = (
        type(row.get("value"))
        if isinstance(row, dict) and type(row.get("value")) in NUMBER_TYPES
        else Decimal
    )
    expected: dict[str, type[Any]] = dict.fromkeys(TEXT_FIELDS, str)
    expected["value"] = kind
    return expected


def _whole_count(value: int | float | Decimal) -> int:
    """An integral count, including a float or Decimal literal, as an int."""
    if type(value) is int:
        whole = value
    elif type(value) is float:
        if not value.is_integer():
            raise FrameError("est_census: count_not_integral")
        whole = int(value)
    elif type(value) is Decimal:
        try:
            integral = value.to_integral_value()
        except InvalidOperation:
            raise FrameError("est_census: count_not_integral") from None
        if value != integral:
            raise FrameError("est_census: count_not_integral")
        try:
            whole = int(integral)
        except (OverflowError, ValueError):
            raise FrameError("est_census: count_not_integral") from None
    else:
        raise FrameError("est_census: count_not_integral")
    if whole < 0:
        raise FrameError("est_census: negative_count")
    return whole


def _read_row(
    row: Any,
    totals: dict[str, int],
    seen: set[tuple[str, str, str]],
    labels: dict[str, str],
    present: dict[str, set[tuple[str, str]]],
) -> None:
    fields(row, _expected(row), "est_census")
    indicator = row["indicator"]
    arabic = row["lmw_shr"]
    if indicator not in INDICATOR_ARABIC or arabic != INDICATOR_ARABIC[indicator]:
        raise FrameError("est_census: indicator_unknown")
    year = row["year"]
    if year not in INDICATOR_YEARS[indicator]:
        raise FrameError("est_census: cell_unknown")
    activity = row["economic_activity"]
    key = (activity, indicator, year)
    if key in seen:
        raise FrameError("est_census: duplicate_activity")
    seen.add(key)
    label = row["economic_activity_ar"]
    previous = labels.get(activity)
    if previous is not None and previous != label:
        raise FrameError("est_census: activity_label_mismatch")
    labels[activity] = label
    present.setdefault(activity, set()).add((indicator, year))
    if indicator == COUNT_INDICATOR:
        totals[year] += _whole_count(row["value"])
