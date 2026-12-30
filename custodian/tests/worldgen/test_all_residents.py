"""Invented all-resident placement; every hand-worked count is in persons."""

import ast
import inspect
import random
from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import pytest

from eii_custodian.worldgen import all_residents as placing
from eii_custodian.worldgen.population_weights import (
    BaseWeight,
    BaseWeights,
    Provenance,
)
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.people import PeopleTable, ResidentCount


def table(totals):
    return PeopleTable(
        tuple(
            ResidentCount(z, h, "not_employed_or_student", None, None, n)
            for (z, h), n in totals.items()
        ),
        None,
    )


def weights(rows):
    return BaseWeights(
        tuple(BaseWeight(z, c, "residence", Decimal(w)) for z, c, w in rows),
        Decimal(0),
        0,
        Decimal(0),
        Provenance("invented", "2020", "a" * 64, "b" * 64),
    )


FAMILY, LABOUR, INSTITUTION = KINDS
TOTALS = {
    ("41", FAMILY): 8,
    ("41", LABOUR): 5,
    ("41", INSTITUTION): 3,
    ("42", FAMILY): 5,
    ("42", LABOUR): 3,
    ("42", INSTITUTION): 1,
}
WEIGHTS = weights(
    (("41", 13, 1), ("41", 11, 1), ("41", 12, 2), ("42", 22, 3), ("42", 21, 1))
)
ELIGIBLE = {"41": (13, 11, 12), "42": (22, 21)}
WORKERS = {
    ("41", FAMILY, 13): 2,
    ("41", LABOUR, 12): 1,
    ("42", FAMILY, 21): 1,
    ("42", LABOUR, 22): 1,
}


def place(**changes):
    inputs = dict(
        table=table(TOTALS),
        weights=WEIGHTS,
        labour_cells=ELIGIBLE,
        worker_homes=WORKERS,
    )
    return placing.place_residents(**(inputs | changes))


def counts(result):
    return {(r.zone, r.housing, r.cell): r.people for r in result.counts}


def refused(reason, **change):
    error = None
    try:
        place(**change)
    except Exception as caught:
        error = caught
    # Also reject an accidental arithmetic or type exception, without echoing it.
    assert isinstance(error, placing.PlacementError)
    assert error.args == (reason,)
    assert error.__cause__ is error.__context__ is None


def test_t1_hand_worked():
    actual = counts(place())
    assert actual == {
        ("41", FAMILY, 11): 2,
        ("41", FAMILY, 12): 3,
        ("41", FAMILY, 13): 3,
        ("41", LABOUR, 11): 2,
        ("41", LABOUR, 12): 2,
        ("41", LABOUR, 13): 1,
        ("41", INSTITUTION, 11): 1,
        ("41", INSTITUTION, 12): 1,
        ("41", INSTITUTION, 13): 1,
        ("42", FAMILY, 21): 2,
        ("42", FAMILY, 22): 3,
        ("42", LABOUR, 21): 1,
        ("42", LABOUR, 22): 2,
        ("42", INSTITUTION, 22): 1,
    }
    assert [(r.zone, KINDS.index(r.housing), r.cell) for r in place().counts] == sorted(
        (z, KINDS.index(h), c) for z, h, c in actual
    )


def test_t1_seeded_worlds():
    rng = random.Random(7307)
    for _ in range(80):
        rows = [
            (z, c, rng.randint(1, 9)) for z, cells in ELIGIBLE.items() for c in cells
        ]
        totals = {key: rng.randint(0, 50) for key in TOTALS}
        workers = {}
        for (z, h), n in totals.items():
            workers[z, h, rng.choice(ELIGIBLE[z])] = rng.randint(0, n)
        t, w = table(totals), weights(rows)
        result = placing.place_residents(t, w, ELIGIBLE, workers)
        actual = counts(result)
        assert all(type(n) is int and n > 0 for n in actual.values())
        assert {
            key: sum(n for (z, h, _c), n in actual.items() if (z, h) == key)
            for key in totals
        } == totals
        assert all(actual.get(key, 0) >= n for key, n in workers.items())
        shuffled = list(t.counts)
        rng.shuffle(shuffled)
        rng.shuffle(rows)
        with localcontext(prec=2):
            assert result == placing.place_residents(
                replace(t, counts=tuple(shuffled)),
                weights(rows),
                {z: cells[::-1] for z, cells in reversed(ELIGIBLE.items())},
                dict(reversed(workers.items())),
            )


def test_t1_activity_rows_are_summed():
    original = table({("41", FAMILY): 3})
    employed = replace(
        original.counts[0],
        activity="employed",
        occupation="1",
        sector="private",
        people=5,
    )
    assert (
        place(
            table=replace(original, counts=(*original.counts, employed)),
            worker_homes={},
        ).counts
        == place(table=table({("41", FAMILY): 8}), worker_homes={}).counts
    )


def test_t1_no_cell_never_borrows():
    refused(
        "placement_no_cells",
        weights=weights((("42", 21, 1),)),
        labour_cells={"41": (), "42": (21,)},
        worker_homes={},
    )


@pytest.mark.parametrize("housing", KINDS)
def test_t1_worker_overflow(housing):
    refused("placement_workers_exceed", worker_homes={("41", housing, 11): 100})


@pytest.mark.parametrize("housing", (FAMILY, INSTITUTION))
def test_t1_zero_weight(housing):
    refused(
        "placement_zero_weight",
        table=table({("41", housing): 1}),
        weights=weights((("41", 11, 0),)),
        labour_cells={},
        worker_homes={},
    )


def test_t1_no_labour_cell():
    refused("placement_no_cells", labour_cells={"41": (), "42": (21, 22)})


def test_t1_fixed_workers_need_no_residual_weight():
    result = place(
        table=table({("41", FAMILY): 2}),
        weights=weights((("41", 11, 0),)),
        labour_cells={},
        worker_homes={("41", FAMILY, 11): 2},
    )
    assert counts(result) == {("41", FAMILY, 11): 2}


def test_t1_numeric_tie_order():
    result = place(
        table=table({("41", FAMILY): 1}),
        weights=weights((("41", 10, 1), ("41", 2, 1))),
        labour_cells={},
        worker_homes={},
    )
    assert counts(result) == {("41", FAMILY, 2): 1}


def test_t1_empty_world():
    result = place(
        table=table({}), weights=weights(()), labour_cells={}, worker_homes={}
    )
    assert result.counts == ()
    assert result.institution_people == 0


def test_t2_institution_assumption():
    result = place()
    assert result.institution_people == 4
    assert result.institution_note == placing.INSTITUTION_PLACEMENT_ASSUMPTION
    assert result.institution_note == (
        "ASSUMED: institution placement within each zone follows family-housing weights; "
        "no public source locates institutions."
    )
    empty = place(table=table({("41", FAMILY): 1}), worker_homes={})
    assert empty.institution_people == 0
    assert empty.institution_note == result.institution_note
    assert repr(result) == str(result) == "PlacedResidents()"
    assert all(repr(r) == "PlacedResident()" for r in result.counts)


def test_t3_no_held_geography():
    result = place()
    unrelated_maps = ({11: "syn-a"}, {11: "syn-b", 13: "syn-c"})
    for _mapping in unrelated_maps:
        assert place() == result
    assert tuple(inspect.signature(placing.place_residents).parameters) == (
        "table",
        "weights",
        "labour_cells",
        "worker_homes",
    )
    body = Path(placing.__file__).read_text()
    assert "district" not in body.casefold()
    assert "census" not in body.casefold()
    tree = ast.parse(body)
    assert all(
        "holdout" not in ast.unparse(n)
        for n in ast.walk(tree)
        if isinstance(n, (ast.Import, ast.ImportFrom))
    )


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"table": None}, "placement_table"),
        ({"table": PeopleTable((None,), None)}, "placement_table"),
        ({"table": table({("41", "unknown"): 1})}, "placement_table"),
        ({"table": table({("41", FAMILY): -1})}, "placement_table"),
        ({"table": table({("41", FAMILY): True})}, "placement_table"),
        ({"weights": None}, "placement_weights"),
        ({"weights": replace(WEIGHTS, rows=(None,))}, "placement_weights"),
        ({"weights": weights((("41", 11, -1),))}, "placement_weights"),
        ({"weights": weights((("41", 11, "NaN"),))}, "placement_weights"),
        (
            {
                "weights": replace(
                    WEIGHTS, rows=(replace(WEIGHTS.rows[0], weight=Fraction(1)),)
                )
            },
            "placement_weights",
        ),
        (
            {"weights": replace(WEIGHTS, rows=(*WEIGHTS.rows, WEIGHTS.rows[0]))},
            "placement_cells",
        ),
        ({"labour_cells": None}, "placement_labour"),
        ({"labour_cells": {"41": (11, 11)}}, "placement_labour"),
        ({"labour_cells": {"41": (True,)}}, "placement_labour"),
        ({"labour_cells": {"42": (11,)}}, "placement_cells"),
        ({"worker_homes": None}, "placement_workers"),
        ({"worker_homes": {("41", FAMILY, 11): False}}, "placement_workers"),
        ({"worker_homes": {("41", FAMILY, 11): -1}}, "placement_workers"),
        ({"worker_homes": {("41", FAMILY): 1}}, "placement_workers"),
        ({"worker_homes": {("41", "unknown", 11): 1}}, "placement_workers"),
        ({"worker_homes": {("41", FAMILY, 999): 1}}, "placement_workers"),
        ({"worker_homes": {("42", FAMILY, 11): 1}}, "placement_workers"),
        ({"weights": weights((("42", 21, 1),))}, "placement_no_cells"),
        (
            {
                "weights": replace(
                    WEIGHTS,
                    rows=tuple(
                        replace(row, weight=Decimal(0)) if row.zone == "41" else row
                        for row in WEIGHTS.rows
                    ),
                )
            },
            "placement_zero_weight",
        ),
    ],
)
def test_t1_refusals(change, reason):
    refused(reason, **change)


def test_t1_error_vocabulary():
    assert placing.PlacementError("syn-private-value").args == ("placement_input",)
