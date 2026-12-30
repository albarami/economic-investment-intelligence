"""Private missing-detail anchors. Public figures are chosen in selection.py."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from eii_core.calc.exact import sum_mapped_cells
from eii_custodian.worldgen.calibration.further import FurtherInputs, FurtherTable
from eii_custodian.worldgen.calibration.relations import PayMap
from eii_custodian.worldgen.calibration.selection import (
    WAGE_SOURCES,
    Anchor,
    CategoryMap,
    CoverageGap,
    PrivateCheck,
    SelectionRequest,
    SourceChain,
    _anchor,
    _gap,
)

PAY_DETAIL = frozenset({"basic", "net"})


def _private_chain(table: FurtherTable, period: str) -> SourceChain:
    return SourceChain(
        source_id=table.role,
        publisher="synthetic",
        dataset=table.role,
        licence="synthetic",
        retrieved="not_applicable",
        sha256=table.sha256,
        period=period,
        method="calibration.private_detail",
        method_version="1",
    )


def _column(table: FurtherTable, kind: str) -> str | None:
    names = [column.name for column in table.columns if column.kind == kind]
    if len(names) != 1:
        return None
    return names[0]


def _source_period(table: FurtherTable, gaps: list[CoverageGap]) -> str | None:
    names = [column.name for column in table.columns if column.kind == "period"]
    if len(names) > 1:
        _gap(gaps, table.role, "unsupported_coverage")
        return None
    if not names:
        return table.period
    column = names[0]
    found = {row[column] for row in table.rows}
    if len(found) != 1:
        _gap(gaps, table.role, "mismatched_period")
        return None
    row_period = next(iter(found))
    if table.period is not None and row_period != table.period:
        _gap(gaps, table.role, "mismatched_period")
        return None
    return row_period


def _metadata(
    table: FurtherTable, request: SelectionRequest, gaps: list[CoverageGap]
) -> tuple[str, str] | None:
    period = _source_period(table, gaps)
    if any(
        gap.table == table.role and gap.reason == "unsupported_coverage" for gap in gaps
    ):
        return None
    refused = any(
        gap.table == table.role and gap.reason == "mismatched_period" for gap in gaps
    )
    if period is None and not refused:
        _gap(gaps, table.role, "missing_metadata")
        return None
    if period is None:
        return None
    if period != request.period:
        _gap(gaps, table.role, "mismatched_period")
        return None
    if table.population is None:
        _gap(gaps, table.role, "missing_metadata")
        return None
    if table.population != request.population:
        _gap(gaps, table.role, "mismatched_population")
        return None
    return period, table.population


def _published(
    read: Sequence[tuple[str, frozenset[str] | None]], pay_map: PayMap | None
) -> frozenset[str] | None:
    """The private activities that the public pay tables publish, or None.

    None means not known: a table is missing or was not read whole, or it holds an
    activity without a confirmed partner. That is no proof that a mean is
    unpublished (decision 0040 item 5, decision 0051 item 1).
    """
    tables = [(name, found) for name, found in read if name in WAGE_SOURCES]
    if pay_map is None or {name for name, _found in tables} != WAGE_SOURCES:
        return None
    partners: set[str] = set()
    for _name, found in tables:
        if found is None:
            return None
        for activity in found:
            partner = pay_map.public_activity_to_private.get(activity)
            if partner is None:
                return None
            partners.add(partner)
    return frozenset(partners)


def _private_pay(
    further: FurtherInputs,
    request: SelectionRequest,
    read: Sequence[tuple[str, frozenset[str] | None]],
    pay_map: PayMap | None,
    anchors: list[Anchor],
    checks: list[PrivateCheck],
    gaps: list[CoverageGap],
) -> None:
    table = further.salary
    meta = _metadata(table, request, gaps)
    if meta is None:
        return
    period, population = meta
    activity_name = _column(table, "activity")
    basis_name = _column(table, "measure")
    amount_name = _column(table, "amount")
    occupation_name = _column(table, "occupation_group")
    size_name = _column(table, "size")
    percentile_name = _column(table, "percentile")
    if (
        activity_name is None
        or basis_name is None
        or amount_name is None
        or occupation_name is None
        or size_name is None
        or percentile_name is None
    ):
        _gap(gaps, table.role, "unsupported_coverage")
        return
    published = _published(read, pay_map)
    covered: dict[str, list[Anchor]] = {}
    if pay_map is not None and pay_map.confirmed:
        for item in anchors:
            if item.origin == "public" and item.consumer == "pay":
                private_activity = pay_map.public_activity_to_private.get(item.activity)
                if private_activity is not None:
                    covered.setdefault(private_activity, []).append(item)
    chain = _private_chain(table, period)
    for row in table.rows:
        basis = row[basis_name]
        if basis == "annual":
            _gap(gaps, table.role, "annual_as_monthly")
            continue
        activity = row[activity_name]
        if (
            pay_map is None
            or not pay_map.confirmed
            or activity not in pay_map.private_activities
        ):
            _gap(gaps, table.role, "unconfirmed_mapping")
            continue
        if basis != "mean" and basis not in PAY_DETAIL:
            continue
        figure = _anchor(
            consumer="pay",
            source_id=table.role,
            period=period,
            measure=basis,
            population=population,
            activity=activity,
            group=row[occupation_name],
            class_label=row[size_name],
            value=Decimal(row[amount_name]),
            origin="private_missing_detail",
            chain=chain,
            percentile=row[percentile_name],
        )
        if basis == "mean" and activity in covered:
            # A public mean leads: the private one is kept beside it, unjudged.
            checks.extend(PrivateCheck(item, figure) for item in covered[activity])
        elif basis == "mean" and (published is None or activity in published):
            _gap(gaps, table.role, "unsupported_coverage")
        else:
            anchors.append(figure)


def _private_nationality(
    further: FurtherInputs,
    request: SelectionRequest,
    mapping: CategoryMap | None,
    gaps: list[CoverageGap],
    anchors: list[Anchor],
    *,
    qatari_group: str | None = None,
    public_activities: frozenset[str] | None = frozenset(),
    withhold_unknown_group: bool = False,
) -> None:
    if mapping is None or not mapping.confirmed:
        _gap(gaps, "nationality_mix", "unmapped_category")
        return
    if mapping.period != request.period:
        _gap(gaps, "nationality_mix", "mismatched_period")
        return
    table = further.nationality
    meta = _metadata(table, request, gaps)
    if meta is None:
        return
    period, population = meta
    if mapping.period != period:
        _gap(gaps, "nationality_mix", "mismatched_period")
        return
    activity_name = _column(table, "activity")
    category_name = _column(table, "category")
    count_name = _column(table, "whole")
    if activity_name is None or category_name is None or count_name is None:
        _gap(gaps, "nationality_mix", "unmapped_category")
        return
    rows = tuple(
        (row[activity_name], row[category_name], Decimal(row[count_name]))
        for row in table.rows
    )
    totals, unmapped = sum_mapped_cells(
        rows,
        mapping.activity_to_activity,
        mapping.source_to_group,
        request.worker_groups,
    )
    if unmapped:
        _gap(gaps, "nationality_mix", "unmapped_category")
        return
    chain = _private_chain(table, period)
    for (activity, group), total in sorted(totals.items()):
        offered = public_activities
        if offered is None:
            covered = True
        else:
            covered = activity in offered
        if withhold_unknown_group and covered:
            continue
        if qatari_group and group == qatari_group and covered:
            continue
        anchors.append(
            _anchor(
                consumer="employment.stock._groups",
                source_id=table.role,
                period=period,
                measure=request.measure,
                population=population,
                activity=activity,
                group=group,
                class_label="",
                value=total,
                origin="private_missing_detail",
                chain=chain,
            )
        )
