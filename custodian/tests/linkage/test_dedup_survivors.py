"""Exact ties and internal totals from the existing invented assembly fixture."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from test_assemble_rows import _loaded

from eii_custodian.linkage.assemble import assemble
from eii_custodian.linkage.dedup import _summed, deduplicate, prefer_row


def test_identical_rank_preserves_first_position():
    assert prefer_row(((Decimal(1), "SYN-same"), (Decimal(1), "SYN-same"))) == 0


def test_group_numeric_totals_and_winner_days():
    first = replace(
        assemble(_loaded()).jobs[0],
        net=Decimal(10),
        extra=Decimal(2),
        deductions=Decimal(1),
        days=7,
        days_text="07",
    )
    second = replace(
        first,
        net=Decimal(20),
        extra=Decimal(3),
        deductions=Decimal(4),
        days=9,
        days_text="09",
    )
    jobs, removed = deduplicate((first, second))
    assert removed == 1
    assert (jobs[0].net, jobs[0].extra, jobs[0].deductions, jobs[0].days) == (
        Decimal(30),
        Decimal(5),
        Decimal(5),
        9,
    )
    assert (
        jobs[0].net_text,
        jobs[0].extra_text,
        jobs[0].deductions_text,
        jobs[0].days_text,
    ) == ("30", "5", "5", "09")


def test_summed_sets_paid_flag_for_supplied_winner():
    # deduplicate selects a paid winner; direct _summed accepts a supplied Job.
    paid = assemble(_loaded()).jobs[0]
    winner = replace(paid, has_wage=False)
    assert _summed((paid,), winner).has_wage is True


def wrong(value: Any) -> Any:
    return value


@pytest.mark.parametrize("field", ["net", "extra", "deductions"])
def test_integer_inputs_keep_decimal_totals(field):
    job = assemble(_loaded()).jobs[0]
    first = replace(job, **{field: wrong(1)})
    second = replace(job, **{field: wrong(2)})
    jobs, removed = deduplicate((first, second))
    assert removed == 1
    assert type(getattr(jobs[0], field)) is Decimal
    assert getattr(jobs[0], field) == Decimal(3)
    assert getattr(jobs[0], field + "_text") == "3"
