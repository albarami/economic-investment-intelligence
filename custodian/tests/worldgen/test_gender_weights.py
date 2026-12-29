"""Drawn gender held against its invented mix by walking every step."""

from collections import Counter
from dataclasses import replace
from fractions import Fraction
from math import lcm
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.worldgen.test_employment_gender import (
    changed_rows,
    invented_gender,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.further import GenderState
from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender

OCC = "invented_occ"
ACT = "invented_act"
CAT = "invented_cat"
WEIGHT = "invented_weight"
PAIR = ("1", "A")

HAND_MIXES = (
    ("counts_1_3", "whole", ("1", "3")),
    ("counts_7_11_13", "whole", ("7", "11", "13")),
    ("shares_0_3_0_7", "share", ("0.3", "0.7")),
    ("thirds", "share", ("1/3", "1/6", "1/2")),
    ("tenths", "share", ("0.1",) * 10),
    ("nought", "whole", ("1", "0", "3")),
    ("one_code", "whole", ("4",)),
)

PAIR_MIXES = {
    ("0", "A"): ("1", "11"),
    ("0", "B"): ("2", "10"),
    ("1", "A"): ("3", "9"),
    ("1", "B"): ("5", "7"),
}


class EveryStep:
    """Answers 0, 1, 2, ... and records each asked stop. No other method."""

    def __init__(self) -> None:
        self.asked: list[int] = []
        self._next = 0

    def randrange(self, stop: int) -> int:
        self.asked.append(stop)
        answer = self._next
        self._next += 1
        return answer

    def __getattr__(self, name: str) -> object:
        raise AssertionError(name)


def codes_of(count: int) -> tuple[str, ...]:
    return tuple(f"g{i}" for i in range(count))


def cats_of(count: int) -> tuple[str, ...]:
    return tuple(f"c{i}" for i in range(count))


def pair_rows(
    occupation: str, activity: str, weights: tuple[str, ...]
) -> tuple[dict[str, str], ...]:
    return tuple(
        {OCC: occupation, ACT: activity, CAT: cat, WEIGHT: weight}
        for cat, weight in zip(cats_of(len(weights)), weights, strict=True)
    )


def as_kind(state, declaration, rows, codes, weight_kind):
    declaration = replace(
        declaration,
        codes=codes,
        category_codes=tuple((f"c{i}", codes[i]) for i in range(len(codes))),
    )
    if weight_kind == "share":
        state = replace(
            state,
            table=replace(
                state.table,
                columns=tuple(
                    replace(column, kind="share") if column.kind == "whole" else column
                    for column in state.table.columns
                ),
                rows=rows,
            ),
        )
        declaration = replace(
            declaration,
            columns=tuple(
                (name, "share" if kind == "whole" else kind)
                for name, kind in declaration.columns
            ),
            weight_kind="share",
            normalisation="unit",
        )
        return state, declaration
    return replace(state, table=replace(state.table, rows=rows)), declaration


def load_mix(folder, rows, codes, weight_kind):
    state, declaration = invented_gender(folder)
    return as_kind(state, declaration, rows, codes, weight_kind)


def row_values(rows, occupation, activity, declaration):
    cat_to_code = dict(declaration.category_codes)
    values = {}
    for row in rows:
        if row[OCC] == occupation and row[ACT] == activity:
            values[cat_to_code[row[CAT]]] = Fraction(row[WEIGHT])
    return values


def table_shares(values):
    total = sum(values.values(), Fraction(0))
    return {code: value / total for code, value in values.items()}


def table_steps(values):
    denominator = lcm(*(value.denominator for value in values.values()))
    return {code: int(value * denominator) for code, value in values.items()}


def walk(prepared, occupation, activity, steps):
    standin = EveryStep()
    drawn = [draw_gender(prepared, occupation, activity, standin) for _ in range(steps)]
    return drawn, standin


def assert_walk(drawn, standin, shares, steps_by_code):
    total = sum(steps_by_code.values())
    counts = Counter(drawn)
    assert standin.asked == [total] * total
    assert len(standin.asked) == len(drawn)
    for code, share in shares.items():
        assert Fraction(counts[code], total) == share
    assert set(counts) <= set(shares)
    for code, weight in steps_by_code.items():
        assert counts[code] == weight


def prepared_from(folder, rows, codes, weight_kind):
    state, declaration = load_mix(folder, rows, codes, weight_kind)
    return prepare_gender(state, declaration), declaration, state


@pytest.mark.parametrize(
    "weight_kind,weights",
    [(kind, weights) for _, kind, weights in HAND_MIXES],
    ids=[name for name, _, _ in HAND_MIXES],
)
def test_T1_walk(tmp_path, weight_kind, weights):
    rows = pair_rows(*PAIR, weights)
    codes = codes_of(len(weights))
    prepared, declaration, _state = prepared_from(tmp_path, rows, codes, weight_kind)
    values = row_values(rows, *PAIR, declaration)
    shares = table_shares(values)
    steps_by_code = table_steps(values)
    drawn, standin = walk(prepared, *PAIR, sum(steps_by_code.values()))
    assert_walk(drawn, standin, shares, steps_by_code)


def test_T2_two_groups_are_two_mixes(tmp_path):
    rows = tuple(
        row
        for (occupation, activity), weights in PAIR_MIXES.items()
        for row in pair_rows(occupation, activity, weights)
    )
    codes = codes_of(2)
    prepared, declaration, _state = prepared_from(tmp_path, rows, codes, "whole")
    seen = []
    for occupation, activity in PAIR_MIXES:
        values = row_values(rows, occupation, activity, declaration)
        shares = table_shares(values)
        steps_by_code = table_steps(values)
        drawn, standin = walk(
            prepared, occupation, activity, sum(steps_by_code.values())
        )
        assert_walk(drawn, standin, shares, steps_by_code)
        seen.append(tuple(sorted(shares.items())))
    assert len(set(seen)) == len(seen)
    assert len({occupation for occupation, _activity in PAIR_MIXES}) >= 2
    assert len({activity for _occupation, activity in PAIR_MIXES}) >= 2


@st.composite
def whole_mixes(draw):
    count = draw(st.integers(min_value=2, max_value=6))
    weights = [draw(st.integers(min_value=0, max_value=40)) for _ in range(count)]
    if not any(weights):
        weights[0] = 1
    return tuple(weights)


@settings(deadline=None)
@given(weights=whole_mixes())
def test_T3_invented_mixes(weights):
    total = sum(weights)
    shares = tuple(str(Fraction(weight, total)) for weight in weights)
    whole_text = tuple(str(weight) for weight in weights)
    codes = codes_of(len(weights))
    with TemporaryDirectory() as folder:
        path = Path(folder)
        for weight_kind, written in (("whole", whole_text), ("share", shares)):
            rows = pair_rows(*PAIR, written)
            prepared, declaration, _state = prepared_from(
                path, rows, codes, weight_kind
            )
            values = row_values(rows, *PAIR, declaration)
            drawn, standin = walk(prepared, *PAIR, sum(table_steps(values).values()))
            assert_walk(drawn, standin, table_shares(values), table_steps(values))


def test_T4_row_order(tmp_path):
    rows = tuple(
        row
        for (occupation, activity), weights in PAIR_MIXES.items()
        for row in pair_rows(occupation, activity, weights)
    )
    codes = codes_of(2)
    prepared, declaration, state = prepared_from(tmp_path, rows, codes, "whole")
    reversed_state = changed_rows(state, lambda held: held.reverse())
    reversed_prepared = prepare_gender(reversed_state, declaration)
    for occupation, activity in PAIR_MIXES:
        steps = sum(
            table_steps(row_values(rows, occupation, activity, declaration)).values()
        )
        forward, _standin = walk(prepared, occupation, activity, steps)
        backward, _other = walk(reversed_prepared, occupation, activity, steps)
        assert forward == backward


def test_T5_absent_mix():
    prepared = prepare_gender(GenderState("not_drawn", None))
    standin = EveryStep()
    assert draw_gender(prepared, "1", "A", standin) == ""
    assert draw_gender(prepared, "0", "B", standin) == ""
    assert standin.asked == []
