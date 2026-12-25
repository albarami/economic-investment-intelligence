"""Mutation regressions for exact allocation, using invented bounded inputs."""

import signal
from collections.abc import Callable
from fractions import Fraction
from types import FrameType
from typing import Any, NoReturn

import pytest

from eii_custodian.worldgen.employment.allocation import controlled_round
from eii_custodian.worldgen.employment.inputs import WorldRefusal

Matrix = tuple[tuple[Fraction, ...], ...]


def _unchecked(value: Any) -> Any:
    return value


def _assert_full_refusal(expected: str, call: Callable[[], object]) -> None:
    with pytest.raises(WorldRefusal) as caught:
        call()
    assert str(caught.value) == expected


def _bounded_round(
    matrix: Matrix,
    row_totals: tuple[int, ...],
    column_totals: tuple[int, ...],
    *,
    steps: dict[str, int] | None = None,
) -> tuple[tuple[int, ...], ...]:
    def expire(_signum: int, _frame: FrameType | None) -> NoReturn:
        raise AssertionError("bounded controlled_round call did not terminate")

    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, 0.5)
    try:
        return controlled_round(matrix, row_totals, column_totals, steps=steps)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def test_shape_refusal_checks_row_width_and_full_code() -> None:
    _assert_full_refusal(
        "allocation_shape",
        lambda: controlled_round(((Fraction(0), Fraction(0)),), (0,), (0,)),
    )


def test_capacity_sum_and_total_types_have_full_refusal() -> None:
    _assert_full_refusal(
        "infeasible_capacities",
        lambda: controlled_round(((Fraction(0),),), (0,), (1,)),
    )
    _assert_full_refusal(
        "infeasible_capacities",
        lambda: controlled_round(((Fraction(0),),), _unchecked(("SYN-invalid",)), (0,)),
    )


def test_non_fraction_has_full_refusal() -> None:
    _assert_full_refusal(
        "allocation_fraction",
        lambda: controlled_round(_unchecked(((1,),)), (1,), (1,)),
    )


def test_floor_overflow_has_full_refusal() -> None:
    _assert_full_refusal(
        "infeasible_capacities",
        lambda: controlled_round(((Fraction(1), Fraction(0)),), (1,), (0, 1)),
    )


def test_disconnected_residual_flow_has_full_refusal() -> None:
    _assert_full_refusal(
        "infeasible_capacities",
        lambda: _bounded_round(((Fraction(0),),), (1,), (1,)),
    )


def test_fractional_priority_has_hand_worked_order() -> None:
    matrix = (
        (Fraction(101, 10), Fraction(9, 10)),
        (Fraction(1, 5), Fraction(4, 5)),
    )
    assert _bounded_round(matrix, (11, 1), (11, 1)) == (
        (10, 1),
        (1, 0),
    )


def test_residual_rerouting_has_hand_worked_order() -> None:
    matrix = (
        (Fraction(9, 10), Fraction(1, 10)),
        (Fraction(1, 2), Fraction(1)),
    )
    assert _bounded_round(matrix, (1, 2), (1, 2)) == (
        (0, 1),
        (1, 1),
    )


def test_operation_counter_has_hand_worked_total_and_accumulates() -> None:
    steps = {"round": 7}
    assert _bounded_round(((Fraction(1, 2),),), (1,), (1,), steps=steps) == ((1,),)
    assert steps == {"round": 19}


def test_zero_remaining_row_has_hand_worked_operation_total() -> None:
    steps = {}
    matrix = ((Fraction(1, 2),), (Fraction(1, 2),))
    assert _bounded_round(matrix, (0, 1), (1,), steps=steps) == (
        (0,),
        (1,),
    )
    assert steps == {"round": 16}
