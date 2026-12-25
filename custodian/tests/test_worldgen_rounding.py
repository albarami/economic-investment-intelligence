"""Exact joint rounding cases moved from the December stock tests."""

import itertools
import random
from collections import Counter
from fractions import Fraction

import pytest

from eii_custodian.worldgen.employment.allocation import controlled_round
from eii_custodian.worldgen.employment.inputs import WorldRefusal


def test_december_exact_cells_require_joint_rounding() -> None:
    # Three invented jobs, two employers: independent half-even rounding loses one.
    fractional = (
        (Fraction(1, 2), Fraction(1, 2)),
        (Fraction(1, 2), Fraction(1, 2)),
        (Fraction(1, 2), Fraction(1, 2)),
    )
    allocation = controlled_round(fractional, (1, 1, 1), (2, 1))
    assert tuple(map(sum, allocation)) == (1, 1, 1)
    assert tuple(map(sum, zip(*allocation, strict=True))) == (2, 1)
    assert Counter(value for row in allocation for value in row) == {0: 3, 1: 3}


def test_joint_rounding_impossible_and_tie():
    matrix = ((Fraction(1, 2), Fraction(1, 2)), (Fraction(1, 2), Fraction(1, 2)))
    assert controlled_round(matrix, (1, 1), (1, 1)) == ((1, 0), (0, 1))
    with pytest.raises(WorldRefusal) as first:
        controlled_round(matrix, (2, 2), (1, 1))
    assert str(first.value) == "infeasible_capacities"
    with pytest.raises(WorldRefusal) as second:
        controlled_round(((Fraction(1), Fraction(0)),), (1,), (0, 1))
    assert str(second.value) == "infeasible_capacities"


def test_rounding_flow_steps_and_margins():
    matrix = tuple(tuple(Fraction(1, 2) for _ in range(200)) for _ in range(60))
    steps = {}
    result = controlled_round(matrix, (100,) * 60, (30,) * 200, steps=steps)
    assert tuple(map(sum, result)) == (100,) * 60
    assert tuple(map(sum, zip(*result, strict=True))) == (30,) * 200
    forward_edges = 60 * 200 + 60 + 200
    assert forward_edges <= steps["round"] <= 8 * forward_edges


def test_rounding_against_bruteforce():
    for seed in range(20):
        rng = random.Random(seed)
        integer = [[rng.randrange(4) for _ in range(3)] for _ in range(3)]
        rows = tuple(map(sum, integer))
        cols = tuple(map(sum, zip(*integer, strict=True)))
        total = sum(rows)
        if not total:
            continue
        matrix = tuple(tuple(Fraction(r * c, total) for c in cols) for r in rows)
        floors = [[int(v) for v in row] for row in matrix]
        edges = [
            (i, j) for i in range(3) for j in range(3) if matrix[i][j].denominator != 1
        ]
        solutions = set()
        for bits in itertools.product((0, 1), repeat=len(edges)):
            candidate = [r.copy() for r in floors]
            for (i, j), bit in zip(edges, bits, strict=True):
                candidate[i][j] += bit
            if (
                tuple(map(sum, candidate)) == rows
                and tuple(map(sum, zip(*candidate, strict=True))) == cols
            ):
                solutions.add(tuple(tuple(r) for r in candidate))
        result = controlled_round(matrix, rows, cols)
        assert result in solutions
        assert controlled_round(matrix, rows, cols) == result


def test_controlled_round_tie_has_hand_worked_order():
    matrix = tuple(tuple(Fraction(1, 2) for _ in range(2)) for _ in range(3))
    assert controlled_round(matrix, (1, 1, 1), (2, 1)) == (
        (1, 0),
        (1, 0),
        (0, 1),
    )
