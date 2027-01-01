"""Whole-municipality residents: three independent published populations.

Amounts are persons, shares are percent, bars are dimensionless thousandths.
No geography is apportioned and no publication supplies another's denominator.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

from eii_core.calc.market_reads import add_exact, bar_length

from .public_series import rounded

AGE = re.compile(r"\s*([0-9]+)\s*(?:(?:[-\u2013\u2014]\s*([0-9]+))|(\+))?\s*")
YEAR = re.compile(r"[1-9][0-9]{3}\Z")
SEXES = ("female", "male")


def age_bounds(texts: Iterable[str]) -> tuple[tuple[str, int, int | None], ...]:
    """Keep published labels; require a gapless partition from zero to open end."""
    parsed: list[tuple[str, int, int | None]] = []
    for text in set(texts):
        match = AGE.fullmatch(text) if type(text) is str else None
        if match is None:
            raise ValueError("age_groups_unknown")
        try:
            lower = int(match[1])
            upper = None if match[3] else int(match[2]) if match[2] else lower
        except ValueError:
            raise ValueError("age_groups_unknown") from None
        if upper is not None and upper < lower:
            raise ValueError("age_groups_unknown")
        parsed.append((text, lower, upper))
    ordered = sorted(parsed, key=lambda group: group[1])
    next_age: int | None = 0
    for _, lower, upper in ordered:
        if lower != next_age:
            raise ValueError("age_groups_unknown")
        next_age = None if upper is None else upper + 1
    if not ordered or next_age is not None:
        raise ValueError("age_groups_unknown")
    return tuple(ordered)


def share_percent(value: Decimal, total: Decimal) -> Decimal:
    """Persons / persons * 100; one decimal, half up, with exact fractions."""
    return Decimal(rounded(Fraction(value) / Fraction(total) * 100, 1))


def _sum(rows: Iterable[Mapping[str, Any]]) -> Decimal:
    total = Decimal(0)
    for row in rows:
        total = add_exact(total, Decimal(row["value"]))
    return total


def _validate(rows: Sequence[Mapping[str, Any]], *, sex: bool = False) -> None:
    for row in rows:
        value = row["value"]
        if (
            type(value) not in (int, Decimal)
            or not Decimal(value).is_finite()
            or value < 0
            or row["unit"] != "persons"
            or row["indicator"] != "residents"
            or YEAR.fullmatch(str(row["period"])) is None
            or (sex and row["sex"] not in SEXES)
        ):
            raise ValueError("table_form_unknown")


def no_data(kind: str, reason: str, **fields: object) -> dict[str, Any]:
    return {"kind": kind, **fields, "status": "NO_DATA", "reason_key": reason}


def _scale(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    end = max((e["value"] for e in entries if "value" in e), default=Decimal(0))
    return [
        {**entry, "bar": bar_length(entry["value"], end)} if "value" in entry else entry
        for entry in entries
    ]


def shown_bars(
    raw: Sequence[Mapping[str, Any]], entries: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Scale persons to thousandths within each kind, using admitted amounts only."""
    paired = tuple(zip(raw, entries, strict=True))
    ends: dict[str, Decimal] = {}
    for row, entry in paired:
        if entry.get("status") == "OK":
            kind = entry["kind"]
            ends[kind] = max(ends.get(kind, Decimal(0)), row["value"])
    return [
        {**entry, "bar": bar_length(row["value"], ends[entry["kind"]])}
        if entry.get("status") == "OK"
        else entry
        for row, entry in paired
    ]


def survey_entries(
    rows: Sequence[Mapping[str, Any]], municipalities: Sequence[str], chosen: str | None
) -> tuple[str, list[dict[str, Any]]]:
    """Complete national years or one municipality's years, including gaps."""
    _validate(rows)
    rows = [r for r in rows if r["municipality_code"] in municipalities]
    if chosen is not None:
        rows = [r for r in rows if r["municipality_code"] == chosen]
    if not rows:
        return "", [no_data("year" if chosen else "country_year", "missing_input")]
    indexed = {(r["municipality_code"], str(r["period"])): r for r in rows}
    if len(indexed) != len(rows):
        raise ValueError("table_form_unknown")
    periods = sorted({str(r["period"]) for r in rows})
    complete: list[str] = []
    years: list[dict[str, Any]] = []
    for year in range(int(periods[0]), int(periods[-1]) + 1):
        period = str(year)
        present = {r["municipality_code"] for r in rows if r["period"] == period}
        base = dict(kind="year" if chosen else "country_year", period=period)
        if chosen is not None:
            base["municipality_code"] = chosen
        if present != set(municipalities if chosen is None else (chosen,)):
            years.append(
                no_data(
                    **base, reason="not_published" if chosen else "period_incomplete"
                )
            )
            continue
        complete.append(period)
        years.append({**base, "value": _sum(r for r in rows if r["period"] == period)})
    last = complete[-1] if complete else ""
    ranked: list[dict[str, Any]] = []
    if chosen is None and last:
        ordered = sorted(
            (r for r in rows if r["period"] == last),
            key=lambda row: (-row["value"], row["municipality_code"]),
        )
        ranked = [
            dict(
                kind="municipality",
                municipality_code=r["municipality_code"],
                period=last,
                value=Decimal(r["value"]),
            )
            for r in ordered
        ]
    return last, [*_scale(years), *_scale(ranked)]


def repeated_since(
    rows: Sequence[Mapping[str, Any]],
    municipalities: Sequence[str],
    period: str,
    *,
    sex: bool,
) -> str:
    """First year of the unbroken run whose cells all equal those of the period.

    The source can publish one count under several years. Every cell of a year is
    compared, by municipality, age group and sex. The answer is empty when the year
    before differs in one cell, holds other cells or is missing.
    """
    years: dict[int, dict[tuple[object, ...], Decimal]] = {}
    for row in rows:
        if row["municipality_code"] in municipalities:
            cell = (
                row["municipality_code"],
                row["age_group"],
                row["sex"] if sex else None,
            )
            years.setdefault(int(row["period"]), {})[cell] = Decimal(row["value"])
    first = int(period)
    while years.get(first - 1) == years[int(period)]:
        first -= 1
    return "" if first == int(period) else str(first)


def age_entries(
    rows: Sequence[Mapping[str, Any]], municipalities: Sequence[str], *, sex: bool
) -> tuple[str, list[dict[str, Any]]]:
    """Newest complete table-local cube, without filling a missing cell."""
    kind = "age_sex" if sex else "age"
    if not rows:
        return "", [no_data(kind, "missing_input")]
    try:
        _validate(rows, sex=sex)
        bounds = age_bounds(r["age_group"] for r in rows)
    except ValueError as error:
        return "", [no_data(kind, str(error))]
    rows = [r for r in rows if r["municipality_code"] in municipalities]
    dimensions = SEXES if sex else (None,)
    expected = {
        (m, age, s) for m in municipalities for age, _, _ in bounds for s in dimensions
    }
    complete = []
    for period in sorted({str(r["period"]) for r in rows}):
        part = [r for r in rows if r["period"] == period]
        keys = {
            (r["municipality_code"], r["age_group"], r["sex"] if sex else None)
            for r in part
        }
        if len(keys) != len(part):
            return "", [no_data(kind, "table_form_unknown")]
        if keys == expected:
            complete.append(period)
    if not complete:
        return "", [no_data(kind, "period_incomplete")]
    period = complete[-1]
    part = [r for r in rows if r["period"] == period]
    total = _sum(part)
    if not sex and total == 0:
        return "", [no_data(kind, "not_published")]
    entries = []
    for age, lower, upper in bounds:
        for selected_sex in dimensions:
            value = _sum(
                r
                for r in part
                if r["age_group"] == age and (not sex or r["sex"] == selected_sex)
            )
            entry = dict(
                kind=kind,
                age_group=age,
                from_age=lower,
                to_age=upper,
                period=period,
                value=value,
            )
            if sex:
                entry["sex"] = selected_sex
            else:
                entry["share"] = share_percent(value, total)
            entries.append(entry)
    return period, _scale(entries)
