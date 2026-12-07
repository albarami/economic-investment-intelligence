"""Pinned scan results, including group isolation and ordered scope-gap reasons."""

import hashlib
import json
import random
from dataclasses import asdict, replace

import pytest

from eii_core.calc import trade_reconciliation as tr

from .test_trade_reconciliation import figure

BASE_ALL_PAIRS_SHA256 = (
    "0747d685017a2f78e48cd6a4d277604d69fa292ee10a382e3703fd5e7b77dc8c"
)
SOURCES = tuple((f"invented-source-{i}", "reporter") for i in range(4))


def invented_figures(count=480):
    rng = random.Random(2607)
    rows, gaps = [], {}
    # Eight rows per group: annual duplicates, months, absent sides and gap markers.
    for index in range(count):
        group, slot = divmod(index, 8)
        source = SOURCES[(0, 0, 1, 1, 2, 2, 3, 3)[slot]]
        year = 2020 + group % 2
        row = replace(
            figure(),
            input_id=f"invented-input-{index:06d}",
            source_id=source[0],
            role=source[1],
            partner=f"invented-partner-{group // 8}",
            year=year,
            flow=("import", "export")[(group // 2) % 2],
            product_scope=f"invented-scope-{(group // 4) % 2}",
            periods=(str(year),) if slot in {0, 1, 2} else (f"{year}-01",),
            value=f"{rng.randrange(100)}.25",
        )
        rows.append(row)
        if slot in {4, 5}:
            gaps[row.input_id] = (
                "scope_compatibility" if slot == 4 else "incomplete_calendar"
            )
    rng.shuffle(rows)
    return tr._ComparisonFigures(tuple(rows), gaps)


def pair_results(rows):
    return tr.all_pairs(
        rows,
        SOURCES,
        tuple(f"invented-partner-{i}" for i in range(8)),
        (2020, 2021),
        ("import", "export"),
        ("invented-scope-0", "invented-scope-1", "invented-absent"),
    )


def all_pairs_digest():
    raw = json.dumps(
        [asdict(row) for row in pair_results(invented_figures())],
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def test_all_pairs_base_digest():
    assert all_pairs_digest() == BASE_ALL_PAIRS_SHA256


@pytest.mark.parametrize("reverse", [False, True])
def test_all_pairs_order_duplicate_and_gap_codes(reverse):
    left = replace(figure(), input_id="invented-a")
    right = replace(left, input_id="invented-z")
    rows = (right, left) if reverse else (left, right)
    figures = tr._ComparisonFigures(
        rows,
        {left.input_id: "scope_compatibility", right.input_id: "incomplete_calendar"},
    )
    result = tr.all_pairs(
        figures,
        ((left.source_id, left.role), ("invented-absent", "mirror")),
        (left.partner,),
        (left.year,),
        (left.flow,),
        (left.product_scope,),
    )
    gaps = (
        ("incomplete_calendar", "scope_compatibility")
        if reverse
        else ("scope_compatibility", "incomplete_calendar")
    )
    assert result == (
        tr.PairResult(
            left.partner,
            left.year,
            left.flow,
            left.product_scope,
            left.source_id,
            left.role,
            "invented-absent",
            "mirror",
            None,
            None,
            None,
            ("missing_side", "duplicate_annual", *gaps),
        ),
    )
