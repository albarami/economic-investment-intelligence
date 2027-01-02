"""The stages of the feed walk on rows that stand in memory, for tests of one stage."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from eii_custodian.conformance import feed
from eii_custodian.conformance.key_log import KeyLog
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.conformance.tally import Tally

Rows = Sequence[dict[str, str]]


def periods(
    tally: Tally, contract: str, tables: Mapping[str, Rows], period: str
) -> None:
    """The period reasons of rows, then those that need every table."""
    span = feed._period_span(contract, period)
    present: dict[str, set[str]] = {name: set() for name in tables}
    for name, rows in tables.items():
        for index, row in enumerate(rows):
            feed._period_row(tally, contract, name, index, row, span, present)
    feed._period_end(tally, contract, present, span)


def grain(tally: Tally, name: str, rows: Rows) -> None:
    """One row per declared grain key."""
    log = KeyLog()
    for index, row in enumerate(rows):
        feed._grain_row(log, name, index, row)
    feed._grain_end(tally, name, log)


def semantics(
    contract: str,
    adapter: str,
    tables: Mapping[str, Rows],
    headers: Mapping[str, tuple[str, ...]],
    dependencies: FeedDependencies,
    nationality: NationalityList,
    catalogue: dict[str, tuple[str, str]] | None,
    main_numbers: frozenset[str] | None,
    fc_numbers: frozenset[str] | None,
    coverage_months: tuple[tuple[str, str], ...],
    period: str,
    tally: Tally,
) -> None:
    """Every row check of a feed and what is said at the end of each table."""
    checker = feed._checker(
        contract,
        dependencies,
        nationality,
        adapter,
        catalogue,
        coverage_months,
        period,
        None,
    )
    span = feed._period_span(contract, period)
    present: dict[str, set[str]] = {name: set() for name in tables}
    for name, rows in tables.items():
        log = KeyLog()
        repaired = 0
        for index, row in enumerate(rows):
            repaired += feed._judge_row(
                contract,
                name,
                index,
                row,
                load_schema(contract, name),
                tally,
                checker,
                log,
                main_numbers,
                fc_numbers,
                span,
                present,
            )
        feed._table_end(
            tally, contract, name, headers.get(name, ()), adapter, repaired, log
        )
    feed._period_end(tally, contract, present, span)
    if checker is not None:
        checker.end(tally)
