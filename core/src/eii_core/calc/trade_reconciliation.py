"""Exact source-separated trade differences. No conversion or inferred equivalence.

A calculated calendar accepts only the twelve zero-padded months ``YYYY-MM``
of one year. Lineage is ordered by parsed year and month. For that form, text
order and chronological order match. An unpadded month is refused, because
text order would place ``2020-10`` before ``2020-2``. Two annual figures for
one source and role are ``duplicate_annual``, not only a missing side.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Literal, Self

from .public_series import exact, subtract

METHOD = "trade_reconciliation.v1"
COMPATIBILITY = (
    "partner",
    "flow",
    "year",
    "periods",
    "classification",
    "hs_revision",
    "product_scope",
    "coverage_key",
    "currency",
    "unit",
    "scale",
    "valuation_basis",
)
UNKNOWN = {"", "unknown", "pending", "not stated by the source"}
SAME_SOURCE_UNSTATED = ("hs_revision", "valuation_basis")


@dataclass(frozen=True)
class TradeFigure:
    input_id: str
    source_id: str
    source_version: str
    role: str
    partner: str
    flow: str
    year: int
    periods: tuple[str, ...]
    classification: str
    hs_revision: str
    product_scope: str
    coverage_key: str
    currency: str
    unit: str
    scale: str
    valuation_basis: str
    value: str | None
    lineage: tuple[str, ...]
    figure_kind: str = "published"


@dataclass(frozen=True)
class Comparison:
    left: TradeFigure | None
    right: TradeFigure | None
    gap: str | None
    mismatch_codes: tuple[str, ...]
    unknown_cause: bool = True
    method: str = METHOD


def _number(text: str) -> Fraction:
    import re

    if (
        not isinstance(text, str)
        or re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", text) is None
    ):
        raise ValueError("decimal_format")
    return exact(Decimal(text))


def _text(value: Fraction) -> str:
    """Serialize terminating rational without mutable Decimal context or rounding."""
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise ValueError("nonterminating")
    places = max(twos, fives)
    integer = value.numerator * 2 ** (places - twos) * 5 ** (places - fives)
    sign = "-" if integer < 0 else ""
    digits = str(abs(integer)).zfill(places + 1)
    return sign + (digits[:-places] + "." + digits[-places:] if places else digits)


def _attributes(row: TradeFigure) -> dict[str, str | int | tuple[str, ...]]:
    """Closed compatibility fields, without dynamic attribute access."""
    return {
        "partner": row.partner,
        "flow": row.flow,
        "year": row.year,
        "periods": row.periods,
        "classification": row.classification,
        "hs_revision": row.hs_revision,
        "product_scope": row.product_scope,
        "coverage_key": row.coverage_key,
        "currency": row.currency,
        "unit": row.unit,
        "scale": row.scale,
        "valuation_basis": row.valuation_basis,
        "source_id": row.source_id,
        "source_version": row.source_version,
        "role": row.role,
    }


def compare_trade_sources(
    left: TradeFigure | None, right: TradeFigure | None
) -> Comparison:
    if left is None or right is None:
        return Comparison(left, right, None, ("missing_side",))
    mismatches = []
    left_fields, right_fields = _attributes(left), _attributes(right)
    for name in COMPATIBILITY:
        a, b = left_fields[name], right_fields[name]
        if a != b or (isinstance(a, str) and a in UNKNOWN) or not a:
            mismatches.append(name)
    if not left.lineage or not right.lineage:
        raise ValueError("lineage_missing")
    if left.value is None or right.value is None:
        mismatches.append("source_missing")
    if mismatches:
        return Comparison(left, right, None, tuple(mismatches))
    assert left.value is not None and right.value is not None
    gap = exact(subtract(_number(right.value), _number(left.value)))
    return Comparison(left, right, _text(gap), ())


_MONTH_TEXT = re.compile(r"\A([0-9]{4})-([0-9]{1,2})\Z")


def _row_month_rank(row: TradeFigure) -> tuple[int, int]:
    """Rank one monthly row. Any other period shape is not a native month."""
    if len(row.periods) != 1:
        raise ValueError("annual_coverage")
    return monthly_period_rank(row.periods[0])


def monthly_period_rank(period: str) -> tuple[int, int]:
    """Rank a month by year and month number, not by text order.

    Accepted native months of a calculated calendar stay the zero-padded
    ``YYYY-MM`` set. An unpadded month still ranks by its number, so
    ``2020-2`` precedes ``2020-10``.
    """
    match = _MONTH_TEXT.fullmatch(period)
    if match is None:
        raise ValueError("annual_coverage")
    month = int(match.group(2))
    if month < 1 or month > 12:
        raise ValueError("annual_coverage")
    return (int(match.group(1)), month)


def _require_sum_fields(
    row: TradeFigure,
    first_fields: Mapping[str, str | int | tuple[str, ...]],
    *,
    skip: str,
    reason: str,
) -> None:
    for name, value in _attributes(row).items():
        if name == skip:
            continue
        if value != first_fields[name] or (
            isinstance(value, str)
            and value in UNKNOWN
            and name not in SAME_SOURCE_UNSTATED
        ):
            raise ValueError(reason)


def _leaf_lineage(rows: tuple[TradeFigure, ...]) -> tuple[str, ...]:
    return tuple(
        leaf_id
        for row in rows
        for leaf_id in (
            row.lineage if row.figure_kind == "calculated" else (row.input_id,)
        )
    )


def annual_trade_sum(
    rows: tuple[TradeFigure, ...],
    *,
    output_id: str,
    _monthly_scope: bool = False,
) -> TradeFigure:
    """Sum a complete calendar; calculated monthly scopes require explicit opt-in."""
    from dataclasses import replace

    if not rows:
        raise ValueError("annual_coverage")
    first = rows[0]
    expected = {f"{first.year}-{month:02}" for month in range(1, 13)}
    if (
        len(rows) != 12
        or any(len(row.periods) != 1 for row in rows)
        or {row.periods[0] for row in rows} != expected
        or len({row.input_id for row in rows}) != len(rows)
    ):
        raise ValueError("annual_coverage")
    first_fields = _attributes(first)
    for row in rows:
        _require_sum_fields(
            row, first_fields, skip="periods", reason="annual_compatibility"
        )
        if (
            row.value is None
            or not row.lineage
            or (
                row.figure_kind != "published"
                and not (_monthly_scope and row.figure_kind == "calculated")
            )
        ):
            raise ValueError("annual_coverage")
    total = sum(
        (_number(row.value) for row in rows if row.value is not None), Fraction()
    )
    return replace(
        first,
        input_id=output_id,
        periods=(str(first.year),),
        value=_text(total),
        figure_kind="calculated",
        lineage=_leaf_lineage(tuple(sorted(rows, key=_row_month_rank)))
        if _monthly_scope
        else tuple(row.input_id for row in sorted(rows, key=_row_month_rank)),
    )


def scope_trade_sum(
    rows: tuple[TradeFigure, ...],
    *,
    output_id: str,
    scope: str,
    chapters: Mapping[str, str],
) -> TradeFigure:
    """Sum compatible leaves to one chapter or TOTAL in their unchanged value unit."""
    from dataclasses import replace

    if not rows or len({r.input_id for r in rows}) != len(rows):
        raise ValueError("scope_coverage")
    if any(
        r.input_id not in chapters
        or not chapters[r.input_id]
        or r.product_scope in {"TOTAL", chapters[r.input_id]}
        or (scope != "TOTAL" and chapters[r.input_id] != scope)
        for r in rows
    ):
        raise ValueError("scope_leaf_required")
    first = rows[0]
    first_fields = _attributes(first)
    for row in rows:
        _require_sum_fields(
            row, first_fields, skip="product_scope", reason="scope_compatibility"
        )
        if row.value is None or not row.lineage:
            raise ValueError("scope_coverage")
    # _number preserves exact native unit/scale; no conversion or rounding occurs.
    total = sum((_number(r.value) for r in rows if r.value is not None), Fraction())
    lineage = _leaf_lineage(tuple(sorted(rows, key=lambda r: r.input_id)))
    if len(set(lineage)) != len(lineage):
        raise ValueError("scope_coverage")
    return replace(
        first,
        input_id=output_id,
        product_scope=scope,
        value=_text(total),
        figure_kind="calculated",
        lineage=lineage,
    )


@dataclass(frozen=True)
class PairResult:
    partner: str
    year: int
    flow: str
    scope: str
    left_source: str
    left_role: str
    right_source: str
    right_role: str
    left_input_id: str | None
    right_input_id: str | None
    gap: str | None
    mismatch_codes: tuple[str, ...]
    unknown_cause: bool = True
    known_cause_codes: tuple[str, ...] = ()
    cause_evidence_refs: tuple[str, ...] = ()


ScopeGap = Literal["incomplete_calendar", "scope_compatibility"]


class _ComparisonFigures(tuple[TradeFigure, ...]):
    """Keep closed scope-gap reasons alongside tuple-compatible figures."""

    gap_reasons: tuple[tuple[str, ScopeGap], ...]

    def __new__(
        cls, rows: tuple[TradeFigure, ...], gap_reasons: Mapping[str, ScopeGap]
    ) -> Self:
        result = super().__new__(cls, rows)
        result.gap_reasons = tuple(gap_reasons.items())
        return result


def all_pairs(
    figures: tuple[TradeFigure, ...],
    sources: tuple[tuple[str, str], ...],
    partners: tuple[str, ...],
    years: tuple[int, ...],
    flows: tuple[str, ...],
    scopes: tuple[str, ...],
) -> tuple[PairResult, ...]:
    """Retain every requested source-role pair, even two absent sides."""
    results = []
    requested = (
        (partner, year, flow, scope)
        for partner in partners
        for year in years
        for flow in flows
        for scope in scopes
    )
    pairs = tuple(
        (left, right)
        for index, left in enumerate(sources)
        for right in sources[index + 1 :]
    )
    gap_reasons = (
        dict(figures.gap_reasons) if isinstance(figures, _ComparisonFigures) else None
    )
    figures_by_group: dict[tuple[str, int, str, str], list[TradeFigure]] = {}
    for row in figures:
        key = (row.partner, row.year, row.flow, row.product_scope)
        figures_by_group.setdefault(key, []).append(row)
    for partner, year, flow, scope in requested:
        group = figures_by_group.get((partner, year, flow, scope), [])
        candidates: dict[tuple[str, str], TradeFigure] = {}
        absent: set[tuple[str, str]] = set()
        duplicated: set[tuple[str, str]] = set()
        for source in sources:
            rows = tuple(r for r in group if (r.source_id, r.role) == source)
            if not rows:
                absent.add(source)
                continue
            annual = tuple(r for r in rows if r.periods == (str(year),))
            if len(annual) > 1:
                duplicated.add(source)
            elif len(annual) == 1:
                candidates[source] = annual[0]
            else:
                absent.add(source)
        for left_key, right_key in pairs:
            left, right = candidates.get(left_key), candidates.get(right_key)
            comparison = compare_trade_sources(left, right)
            incomplete = any(
                r.periods != (str(year),)
                and (r.source_id, r.role) in {left_key, right_key}
                and (r.source_id, r.role) not in candidates
                for r in group
            )
            codes = comparison.mismatch_codes
            if left_key in duplicated or right_key in duplicated:
                if left_key not in absent and right_key not in absent:
                    codes = tuple(code for code in codes if code != "missing_side")
                codes = (*codes, "duplicate_annual")
            codes = codes + (("incomplete_calendar",) if incomplete else ())
            if gap_reasons is not None:
                scope_codes = dict.fromkeys(
                    gap_reasons[r.input_id]
                    for r in group
                    if r.input_id in gap_reasons
                    and (r.source_id, r.role) in {left_key, right_key}
                )
                codes += tuple(code for code in scope_codes if code not in codes)
            results.append(
                PairResult(
                    partner,
                    year,
                    flow,
                    scope,
                    *left_key,
                    *right_key,
                    left.input_id if left else None,
                    right.input_id if right else None,
                    comparison.gap,
                    codes,
                )
            )
    return tuple(results)


def comparison_figures(
    rows: tuple[TradeFigure, ...], *, chapters: Mapping[str, str] | None = None
) -> tuple[TradeFigure, ...]:
    """Published rows plus separately identified complete-calendar aggregates."""
    groups: dict[tuple[str, str, str, int, str, str], list[TradeFigure]] = {}
    for row in rows:
        key = (
            row.source_id,
            row.role,
            row.partner,
            row.year,
            row.flow,
            row.product_scope,
        )
        groups.setdefault(key, []).append(row)
    aggregates = []
    for group in groups.values():
        if any(r.periods == (str(r.year),) for r in group):
            continue
        try:
            ordered = tuple(sorted(group, key=_row_month_rank))
            aggregates.append(
                annual_trade_sum(
                    ordered, output_id="annual:" + ":".join(r.input_id for r in ordered)
                )
            )
        except ValueError:
            # Native rows remain present; all_pairs emits incomplete_calendar.
            pass
    figures = rows + tuple(aggregates)
    if chapters:
        scoped = _scope_figures(rows, figures, chapters)
        return _ComparisonFigures(figures + scoped, dict(scoped.gap_reasons))
    return figures


def _monthly_scope_sum(
    selected: tuple[TradeFigure, ...],
    *,
    output_id: str,
    scope: str,
    chapters: Mapping[str, str],
) -> TradeFigure:
    months: dict[str, list[TradeFigure]] = {}
    if len({r.input_id for r in selected}) != len(selected):
        raise ValueError("scope_coverage")
    if len({(r.product_scope, r.periods) for r in selected}) != len(selected):
        raise ValueError("scope_coverage")
    for row in sorted(selected, key=_row_month_rank):
        if row.product_scope in UNKNOWN:
            raise ValueError("scope_compatibility")
        months.setdefault(row.periods[0], []).append(row)
    monthly = tuple(
        scope_trade_sum(
            tuple(leaves),
            output_id=output_id + ":" + period,
            scope=scope,
            chapters=chapters,
        )
        for period, leaves in months.items()
    )
    return annual_trade_sum(monthly, output_id=output_id, _monthly_scope=True)


def _scope_figures(
    native: tuple[TradeFigure, ...],
    figures: tuple[TradeFigure, ...],
    chapters: Mapping[str, str],
) -> _ComparisonFigures:
    from dataclasses import replace

    groups: dict[tuple[str, str, str, int, str], list[TradeFigure]] = {}
    for row in native:
        if row.input_id in chapters:
            key = (row.source_id, row.role, row.partner, row.year, row.flow)
            groups.setdefault(key, []).append(row)
    output = []
    gap_reasons: dict[str, ScopeGap] = {}
    for key, leaves in groups.items():
        monthly_only = all(r.periods != (str(r.year),) for r in leaves)
        codes = {r.product_scope: chapters[r.input_id] for r in leaves}
        for scope in sorted({"TOTAL", *codes.values()}):
            selected_codes = {
                code
                for code, chapter in codes.items()
                if scope == "TOTAL" or chapter == scope
            }
            selected = tuple(r for r in leaves if r.product_scope in selected_codes)
            annual = tuple(
                r
                for r in figures
                if (r.source_id, r.role, r.partner, r.year, r.flow) == key
                and r.product_scope in selected_codes
                and r.periods == (str(r.year),)
            )
            identifier = (
                "scope:" + scope + ":" + ":".join(sorted(r.input_id for r in selected))
            )
            gap_reason: ScopeGap = "incomplete_calendar"
            if monthly_only:
                try:
                    aggregate = _monthly_scope_sum(
                        selected, output_id=identifier, scope=scope, chapters=chapters
                    )
                    if set(aggregate.lineage) == {r.input_id for r in selected}:
                        # Preserve the established leaf-first order where every
                        # native line already had a complete calendar.
                        if len(annual) == len(selected_codes):
                            aggregate = replace(
                                aggregate,
                                lineage=_leaf_lineage(
                                    tuple(sorted(annual, key=lambda r: r.input_id))
                                ),
                            )
                        output.append(aggregate)
                        continue
                except ValueError as error:
                    if str(error) != "annual_coverage":
                        gap_reason = "scope_compatibility"
            elif (
                len(annual) == len(selected_codes)
                and {r.product_scope for r in annual} == selected_codes
            ):
                try:
                    aggregate = scope_trade_sum(
                        annual,
                        output_id=identifier,
                        scope=scope,
                        chapters={r.input_id: codes[r.product_scope] for r in annual},
                    )
                    if set(aggregate.lineage) == {r.input_id for r in selected}:
                        output.append(aggregate)
                        continue
                except ValueError:
                    # A compatible-looking subset must never replace the full leaf set.
                    gap_reason = "scope_compatibility"
            # Keep a scope witness so all_pairs retains the missing calendar or
            # compatibility fields rather than silently comparing a partial sum.
            witness = next(
                (r for r in selected if r.periods != (str(r.year),)), selected[0]
            )
            gap_reasons[identifier] = gap_reason
            output.append(
                replace(
                    witness,
                    input_id=identifier,
                    product_scope=scope,
                    value=None,
                    figure_kind="calculated",
                    lineage=tuple(r.input_id for r in selected),
                )
            )
    return _ComparisonFigures(tuple(output), gap_reasons)
