"""Which years form the monthly shape of museum visits (S4-T07, decision 0314).

The rule is fixed before any run. Code gives the admitted years and names every
reason of a year that is out. No figure of the result moves a year in or out.
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import yaml

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.visitors import read_complete_years
from eii_custodian.worldgen.calibration.fit import loo_median_gap, mean_rows
from eii_custodian.worldgen.employment.constants import (
    FIT_MIN_SHAPE_ROWS,
    MONTHS_PER_YEAR,
)

INCOMPLETE, EXCLUDED, CLOSURE = "INCOMPLETE", "EXCLUDED_YEAR", "CLOSURE"
GAP = "UNSUPPORTED_COVERAGE"
MONTHS = frozenset(f"{month:02d}" for month in range(1, MONTHS_PER_YEAR + 1))
# These stand for no count and say nothing of a closure. Every other reviewed
# text without a count is a note of the source that a venue was not open.
DASHES = frozenset({"", "-", "--"})
EVIDENCE = ("year", "venue", "publisher", "page", "read_on", "words", "dated_by")

Cell = tuple[str, str, int | None, str]


@dataclass(frozen=True, slots=True)
class YearRule:
    """The admitted years, and each other year with every reason it is out."""

    admitted: tuple[int, ...]
    out: Mapping[int, tuple[str, ...]]
    incomplete_venues: Mapping[int, tuple[str, ...]]

    @property
    def gap(self) -> str:
        return "" if len(self.admitted) >= FIT_MIN_SHAPE_ROWS else GAP


def year_rule(
    cells: Sequence[Cell], excluded: frozenset[int], closed: frozenset[int]
) -> YearRule:
    """Judge every year from the first to the last of the series."""
    months: dict[int, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    noted = set(closed)
    seen: set[tuple[str, str]] = set()
    for venue, period, count, text in cells:
        if (venue, period) in seen:
            raise MobilityRefusal("visit_doubled")
        seen.add((venue, period))
        year, month = _parts(period)
        held = months[year][venue]
        if count is None:
            if text not in DASHES:
                noted.add(year)
        elif count < 0:
            raise MobilityRefusal("negative_count")
        else:
            held.add(month)
    if not months:
        raise MobilityRefusal("missing_calibration")
    admitted: list[int] = []
    out: dict[int, tuple[str, ...]] = {}
    partial: dict[int, tuple[str, ...]] = {}
    for year in range(min(months), max(months) + 1):
        venues = months.get(year, {})
        partial[year] = tuple(sorted(v for v in venues if venues[v] != MONTHS))
        reasons = (
            *((INCOMPLETE,) if partial[year] or not venues else ()),
            *((EXCLUDED,) if year in excluded else ()),
            *((CLOSURE,) if year in noted else ()),
        )
        if reasons:
            out[year] = reasons
        else:
            admitted.append(year)
    return YearRule(tuple(admitted), out, partial)


def sensitivity(
    cells: Sequence[Cell], rule: YearRule
) -> dict[tuple[int, ...], Fraction | None]:
    """The tolerance on the admitted years and on each neighbour set, to be shown.

    A neighbour set leaves one admitted year out, or adds one whole year that is
    out for another reason. A set below the least number of years has no value.
    """
    whole = [year for year, why in rule.out.items() if INCOMPLETE not in why]
    sets = [rule.admitted]
    sets += [tuple(y for y in rule.admitted if y != out) for out in rule.admitted]
    sets += [tuple(sorted((*rule.admitted, year))) for year in whole]
    return {
        years: loo_median_gap([_shares(cells, year) for year in years])
        if len(years) >= FIT_MIN_SHAPE_ROWS
        else None
        for years in sets
    }


def month_means(cells: Sequence[Cell], rule: YearRule) -> list[Fraction]:
    """Each month's share of its year, averaged over the admitted years."""
    if rule.gap:
        raise MobilityRefusal(rule.gap)
    return mean_rows([_shares(cells, year) for year in rule.admitted])


def read_exclusions(path: Path) -> tuple[frozenset[int], frozenset[int]]:
    """The excluded years and the closure years, each closure with its evidence."""
    return exclusions(yaml.safe_load(path.read_text(encoding="utf-8")))


def exclusions(entry: object) -> tuple[frozenset[int], frozenset[int]]:
    """The two sets of years of a loaded list, or a refusal of its form."""
    if not isinstance(entry, dict) or set(entry) != {"excluded_years", "closures"}:
        raise MobilityRefusal("missing_calibration")
    excluded, closures = entry.get("excluded_years"), entry.get("closures")
    if not isinstance(excluded, list) or not isinstance(closures, list):
        raise MobilityRefusal("missing_calibration")
    if not excluded or any(type(year) is not int for year in excluded):
        raise MobilityRefusal("missing_calibration")
    for closure in closures:
        _check_evidence(closure)
    return frozenset(excluded), frozenset(closure["year"] for closure in closures)


def check_manifest_years(
    manifest: Path, exclusions: Path, cells: Sequence[Cell]
) -> YearRule:
    """The years of the manifest must be the answer of the rule, or it refuses."""
    rule = year_rule(cells, *read_exclusions(exclusions))
    if rule.gap:
        raise MobilityRefusal(rule.gap)
    if tuple(sorted(read_complete_years(manifest))) != rule.admitted:
        raise MobilityRefusal("years_not_by_rule")
    return rule


def _check_evidence(closure: object) -> None:
    if not isinstance(closure, dict) or set(closure) != set(EVIDENCE):
        raise MobilityRefusal("closure_without_evidence")
    words = [closure[name] for name in EVIDENCE if name != "year"]
    if type(closure["year"]) is not int or not all(
        isinstance(word, str) and word.strip() for word in words
    ):
        raise MobilityRefusal("closure_without_evidence")
    try:
        datetime.date.fromisoformat(closure["read_on"])
    except ValueError:
        raise MobilityRefusal("closure_without_evidence") from None


def _parts(period: str) -> tuple[int, str]:
    year, _, month = period.partition("-")
    if not (year.isascii() and year.isdigit()) or month not in MONTHS:
        raise MobilityRefusal("missing_month")
    return int(year), month


def _shares(cells: Sequence[Cell], year: int) -> list[Fraction]:
    sums = dict.fromkeys(sorted(MONTHS), 0)
    for _venue, period, count, _text in cells:
        held, month = _parts(period)
        if held == year:
            if count is None:
                raise MobilityRefusal("missing_month")
            sums[month] += count
    total = sum(sums.values())
    if not total:
        raise MobilityRefusal("missing_calibration")
    return [Fraction(amount, total) for amount in sums.values()]
