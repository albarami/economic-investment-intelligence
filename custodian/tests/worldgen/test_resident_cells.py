"""Invented collapsed-grid orchestration, with hand-worked whole-person counts."""

import hashlib
import json
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from custodian.tests.test_population_weights import KEY, SOURCE, cache, document
from custodian.tests.worldgen.test_homes_months import (
    BASE,
    E1,
    E2,
    spell,
    walk_of,
)
from custodian.tests.worldgen.test_people_table import GROUPS, _example, _homes
from hypothesis import given, settings
from hypothesis import strategies as st

import h3
from eii_custodian.worldgen import resident_cells as step
from eii_custodian.worldgen.all_residents import PlacedResident
from eii_custodian.worldgen.employment.constants import WINDOW_MONTHS
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.population_weights import read_parameters
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.months import (
    DecemberHome,
    PreviousHome,
    monthly_homes,
)

FAMILY, LABOUR, INSTITUTION = KINDS
A1, A2 = sorted(h3.str_to_int(h3.latlng_to_cell(2, lon, 9)) for lon in (1, 1.1))
B1, B2 = sorted(h3.str_to_int(h3.latlng_to_cell(3, lon, 9)) for lon in (1, 1.1))
OUTSIDE = h3.str_to_int(h3.latlng_to_cell(30, 30, 9))
SENTINEL = "SYN-Sentinel-7319"
P1, P2, MOVER, BW, LEAVER, MISSING, UNKNOWN = (
    f"{SENTINEL}-{name}"
    for name in ("one", "two", "mover", "b", "left", "none", "unknown")
)


def example(tmp_path):
    # Each municipality has one zone: the people table therefore has exactly
    # A=(8 family,4 labour,2 institution), B=(6,2,2); 14+10=24 persons.
    people = replace(
        _example(),
        zones={"A": "MA", "B": "MB"},
        population_2020={"A": 14, "B": 10},
        electricity_2021={"A": 1, "B": 1},
        electricity_2025={"A": 1, "B": 1},
        residents={"MA": 14, "MB": 10},
        employed={"MA": 4, "MB": 2},
        capacities={"MA": _homes(8, 4, 2), "MB": _homes(6, 2, 2)},
        labour_weights={"A": 1, "B": 1},
        occupations_2020={
            z: dict.fromkeys(GROUPS, 0) | {"1": n} for z, n in (("A", 4), ("B", 2))
        },
        sectors_2020={"A": {"private": 4, "other": 0}, "B": {"private": 2, "other": 0}},
        covered={"MA": 4, "MB": 2},
    )
    parameters = replace(
        BASE, address_staleness="1", within_zone_weight_source="agesex_collapsed"
    )
    walk = walk_of(
        *(spell(p, E1, 1, None) for p in (P1, P2, BW, MISSING, UNKNOWN)),
        spell(MOVER, E1, 1, 12),
        spell(MOVER, E2, 13, None),
        spell(LEAVER, E1, 1, WINDOW_MONTHS - 1),
    )
    homes = monthly_homes(
        walk,
        [
            DecemberHome(p, c, "resolved" if c is not None else "unresolved", k)
            for p, c, k in (
                (P1, A1, FAMILY),
                (P2, A1, FAMILY),
                (MOVER, A2, LABOUR),
                (BW, B1, FAMILY),
                (LEAVER, A1, FAMILY),
                (MISSING, None, FAMILY),
                (UNKNOWN, A1, "unknown"),
            )
        ],
        [PreviousHome(MOVER, B1, "resolved")],
        parameters,
        "SYN-resident-cells",
    )
    manifest = tmp_path / f"{SENTINEL}-calibration.yaml"
    manifest.write_text(
        yaml.safe_dump(
            {
                KEY: {
                    "status": "ANCHORED",
                    "value": SOURCE,
                    "source_ids": [SOURCE],
                    "kind": "Public",
                }
            }
        )
    )
    doc = document()
    doc["rows"] = []
    for i, (cell, weight) in enumerate(
        ((A1, 1), (A2, 3), (B1, 3), (B2, 1), (OUTSIDE, 7))
    ):
        lat, lon = h3.cell_to_latlng(h3.int_to_str(cell))
        doc["rows"].append([f"wa_0_{i}", str(lon), str(lat), str(weight)])
    return step.ResidentCellsInputs(
        calibration_manifest=manifest,
        cache=cache(tmp_path, doc),
        frame=[
            {"cell": c, "zone_code": z}
            for z, c in (("A", A1), ("A", A2), ("B", B1), ("B", B2))
        ],
        people=people,
        labour_cells={"A": (A1, A2), "B": (B1, B2)},
        parameters=parameters,
        homes=homes,
    )


def counts(result):
    return {(r.zone, r.housing, r.cell): r.people for r in result.placed.counts}


def refused(inputs, reason):
    with pytest.raises(WorldRefusal, match=f"^{reason}$") as caught:
        step.resident_cells(inputs)
    error = caught.value
    assert type(error) is WorldRefusal
    assert error.args == (reason,)
    assert error.__cause__ is error.__context__ is None
    return error


def test_t1_hand_worked(tmp_path):
    inputs = example(tmp_path)
    result = step.resident_cells(inputs)
    # A family: fixed 2 at A1; remaining 6 at 1:3 gives 1.5,4.5 ->2,4.
    # A labour: fixed 1 at A2; remaining 3 equally ->2,1 by numeric tie.
    # A institution: 2 at 1:3 ->0.5,1.5 ->1,1 by numeric tie.
    # B family: fixed 1 at B1; remaining 5 at 3:1 ->3.75,1.25 ->4,1.
    # B labour: 2 equally ->1,1. B institution: 2 at 3:1 ->1.5,0.5 ->2,0.
    assert counts(result) == {
        ("A", FAMILY, A1): 4,
        ("A", FAMILY, A2): 4,
        ("A", LABOUR, A1): 2,
        ("A", LABOUR, A2): 2,
        ("A", INSTITUTION, A1): 1,
        ("A", INSTITUTION, A2): 1,
        ("B", FAMILY, B1): 5,
        ("B", FAMILY, B2): 1,
        ("B", LABOUR, B1): 1,
        ("B", LABOUR, B2): 1,
        ("B", INSTITUTION, B1): 2,
    }
    assert result.placed.institution_people == 4  # 2+2, not workers.
    assert result.provenance.source_id == SOURCE
    assert result.provenance.period == "2025"
    assert (
        result.provenance.sha256
        == hashlib.sha256(
            (inputs.cache / "grids/population_weights.json").read_bytes()
        ).hexdigest()
    )
    assert (
        result.provenance.manifest_sha256
        == read_parameters(inputs.calibration_manifest).manifest_sha256
    )


@pytest.mark.parametrize("fault", ("extra", "zone", "housing", "under_worker"))
def test_t2_recounts_bad_placement(tmp_path, monkeypatch, fault):
    inputs = example(tmp_path)
    placed = step.resident_cells(inputs).placed
    rows = {(r.zone, r.housing, r.cell): r.people for r in placed.counts}
    if fault == "extra":
        rows["A", FAMILY, A2] += 1
    elif fault == "zone":
        rows["A", FAMILY, A2] -= 1
        rows["B", FAMILY, B2] += 1
    elif fault == "housing":
        rows["A", FAMILY, A2] -= 1
        rows["A", INSTITUTION, A2] += 1
    else:
        # Keep A family at 8 while leaving A1 at 1, below its two workers.
        rows["A", FAMILY, A1] = 1
        rows["A", FAMILY, A2] = 7
    wrong = replace(
        placed, counts=tuple(PlacedResident(*key, n) for key, n in rows.items())
    )
    monkeypatch.setattr(step, "place_residents", lambda *args: wrong)
    refused(inputs, "resident_cells_total")


def test_t3_grid_choice(tmp_path):
    inputs = example(tmp_path)
    refused(
        replace(
            inputs,
            parameters=replace(
                inputs.parameters, within_zone_weight_source="constrained_2020"
            ),
        ),
        "resident_cells_grid",
    )


def test_t3_opened_paths(tmp_path, monkeypatch):
    inputs = example(tmp_path)
    forbidden = inputs.cache / "grids/SYN-age-sex.json"
    forbidden.write_text("not a collapsed file")
    opened = []
    original = Path.open

    def watch(path, *args, **kwargs):
        opened.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", watch)
    step.resident_cells(inputs)
    assert set(opened) == {
        inputs.calibration_manifest,
        inputs.cache / "grids/manifest.json",
        inputs.cache / "grids/population_weights.json",
    }
    assert forbidden not in opened


@pytest.mark.parametrize("column", ("age", "sex"))
def test_t3_columns_passthrough(tmp_path, column):
    inputs = example(tmp_path)
    path = inputs.cache / "grids/population_weights.json"
    doc = json.loads(path.read_text())
    doc["columns"].append(column)
    cache(tmp_path, doc)
    refused(inputs, "weight_columns")


def test_t4_workers(tmp_path, monkeypatch):
    inputs = example(tmp_path)
    actual_place = step.place_residents
    called = Mock(wraps=actual_place)
    monkeypatch.setattr(step, "place_residents", called)
    result = step.resident_cells(inputs)
    # Four fixed workers: two family A1, one labour A2, one family B1.
    # LEAVER ended at 23. MOVER's stale feed cell is B1, December's is A2.
    assert inputs.homes.rows(WINDOW_MONTHS)[2].month == WINDOW_MONTHS
    assert inputs.homes.previous[MOVER].cell == B1
    assert called.call_args.args[3] == {
        ("A", FAMILY, A1): 2,
        ("A", LABOUR, A2): 1,
        ("B", FAMILY, B1): 1,
    }
    assert result.missing_cell == 1
    assert result.unknown_class == 1
    assert sum(counts(result).values()) == 24  # 14+10 includes both unplaced workers.


def test_t4_missing_and_unknown_overlap(tmp_path):
    inputs = example(tmp_path)
    homes = inputs.homes.homes | {
        UNKNOWN: replace(inputs.homes.homes[UNKNOWN], cell=None)
    }
    result = step.resident_cells(
        replace(inputs, homes=replace(inputs.homes, homes=homes))
    )
    assert (result.missing_cell, result.unknown_class) == (2, 1)


def test_t5_worker_outside_frame(tmp_path):
    inputs = example(tmp_path)
    homes = inputs.homes.homes | {P1: replace(inputs.homes.homes[P1], cell=OUTSIDE)}
    refused(
        replace(inputs, homes=replace(inputs.homes, homes=homes)),
        "resident_cells_frame",
    )


def test_t5_outside_weight(tmp_path):
    inputs = example(tmp_path)
    result = step.resident_cells(inputs)
    # Exactly the one point at (30,30), weight seven; no neighbour gets it.
    assert (result.left_out_count, result.left_out_weight) == (1, Decimal(7))
    assert OUTSIDE not in {r.cell for r in result.placed.counts}
    before = result.placed
    doc = json.loads((inputs.cache / "grids/population_weights.json").read_text())
    doc["rows"].pop()
    cache(tmp_path, doc)
    assert step.resident_cells(inputs).placed == before


def reverse_tree(value):
    if isinstance(value, dict):
        return {k: reverse_tree(v) for k, v in reversed(value.items())}
    if isinstance(value, list):
        return [reverse_tree(v) for v in reversed(value)]
    if (
        isinstance(value, tuple)
        and len(value) == 2
        and all(type(v) is int for v in value)
    ):
        return value  # A spell span is a record, not a handed sequence of rows.
    if isinstance(value, tuple):
        return tuple(reverse_tree(v) for v in reversed(value))
    if hasattr(value, "__dataclass_fields__"):
        return replace(
            value,
            **{f.name: reverse_tree(getattr(value, f.name)) for f in fields(value)},
        )
    return value


def test_t6_order_and_no_mutation(tmp_path):
    inputs = example(tmp_path)
    before = reverse_tree(reverse_tree(inputs))
    assert step.resident_cells(inputs) == step.resident_cells(reverse_tree(inputs))
    assert inputs == before
    # The collapsed rows are a sequence too. Its file hash changes, not placement.
    doc = json.loads((inputs.cache / "grids/population_weights.json").read_text())
    original = step.resident_cells(inputs)
    doc["rows"].reverse()
    cache(tmp_path, doc)
    changed = step.resident_cells(inputs)
    assert changed.placed == original.placed
    assert (changed.left_out_count, changed.left_out_weight) == (
        original.left_out_count,
        original.left_out_weight,
    )


def test_t7_silent(tmp_path):
    inputs = example(tmp_path)
    result = step.resident_cells(inputs)
    assert repr(inputs) == str(inputs) == "ResidentCellsInputs()"
    assert repr(result) == str(result) == "ResidentCells()"
    assert repr(result.placed) == "PlacedResidents()"
    assert all(repr(r) == "PlacedResident()" for r in result.placed.counts)
    # Both the worker name and path hold the sentinel; the invalid cell is 7319.
    homes = inputs.homes.homes | {P1: replace(inputs.homes.homes[P1], cell=7319)}
    error = refused(
        replace(inputs, homes=replace(inputs.homes, homes=homes)),
        "resident_cells_frame",
    )
    assert not any(
        s in repr(error) + str(result) + str(inputs)
        for s in (SENTINEL, "7319", str(tmp_path))
    )


def test_t8_closed_frozen(tmp_path):
    inputs = example(tmp_path)
    result = step.resident_cells(inputs)
    assert [f.name for f in fields(inputs)] == [
        "calibration_manifest",
        "cache",
        "frame",
        "people",
        "labour_cells",
        "parameters",
        "homes",
    ]
    assert [f.name for f in fields(result)] == [
        "placed",
        "provenance",
        "left_out_count",
        "left_out_weight",
        "missing_cell",
        "unknown_class",
    ]
    assert [f.name for f in fields(result.placed)] == [
        "counts",
        "institution_people",
        "institution_note",
    ]
    assert [f.name for f in fields(result.provenance)] == [
        "source_id",
        "period",
        "sha256",
        "manifest_sha256",
    ]
    assert [f.name for f in fields(result.placed.counts[0])] == [
        "zone",
        "housing",
        "cell",
        "people",
    ]
    for value in (
        inputs,
        result,
        result.placed,
        result.provenance,
        *result.placed.counts,
    ):
        assert not any(
            term in f.name
            for term in ("age", "sex", "gender", "nationality")
            for f in fields(value)
        )
        with pytest.raises(FrozenInstanceError):
            setattr(value, fields(value)[0].name, None)


@settings(deadline=None)
@given(order=st.permutations((P1, P2, MOVER, BW, LEAVER, MISSING, UNKNOWN)))
def test_t6_generated_home_orders(order, tmp_path_factory):
    inputs = example(tmp_path_factory.mktemp("SYN-order"))
    expected = step.resident_cells(inputs)
    handed = replace(
        inputs.homes,
        homes={p: inputs.homes.homes[p] for p in order},
        months={p: inputs.homes.months[p] for p in order},
    )
    assert step.resident_cells(replace(inputs, homes=handed)) == expected


@pytest.mark.parametrize("fault", ("cell", "owner", "negative", "boolean"))
def test_t2_bad_row(tmp_path, monkeypatch, fault):
    inputs = example(tmp_path)
    placed = step.resident_cells(inputs).placed
    rows = list(placed.counts)
    index = next(
        i
        for i, r in enumerate(rows)
        if (r.zone, r.housing, r.cell) == ("A", FAMILY, A2)
    )
    first = rows[index]
    changes = {
        "cell": {"cell": OUTSIDE},
        "owner": {"cell": B1},
        "negative": {"people": -1},
        "boolean": {"people": True},
    }
    rows[index] = replace(first, **changes[fault])
    if fault in {"negative", "boolean"}:
        # Preserve A's eight family persons and its two fixed A1 workers.
        other = next(
            i
            for i, r in enumerate(rows)
            if (r.zone, r.housing, r.cell) == ("A", FAMILY, A1)
        )
        rows[other] = replace(rows[other], people=8 - rows[index].people)
    wrong = replace(placed, counts=tuple(rows))
    monkeypatch.setattr(step, "place_residents", lambda *args: wrong)
    refused(inputs, "resident_cells_total")


@pytest.mark.parametrize(
    "called",
    (
        "read_parameters",
        "read_weights",
        "base_weights",
        "people_table",
        "place_residents",
    ),
)
def test_t7_refusals_pass_unchanged(tmp_path, monkeypatch, called):
    inputs = example(tmp_path)
    error = WorldRefusal("invented_refusal")

    def refuse(*args):
        raise error

    monkeypatch.setattr(step, called, refuse, raising=False)
    with pytest.raises(WorldRefusal, match=r"^invented_refusal$") as caught:
        step.resident_cells(inputs)
    assert caught.value is error
    assert error.args == ("invented_refusal",)
    assert error.__cause__ is error.__context__ is None


def test_t7_person_without_a_home_refuses_in_silence(tmp_path):
    # MonthlyHomes does not itself hold that every person has a home.
    inputs = example(tmp_path)
    kept = {p: home for p, home in inputs.homes.homes.items() if p != P1}
    assert P1 in inputs.homes.months
    error = refused(
        replace(inputs, homes=replace(inputs.homes, homes=kept)),
        "resident_cells_home",
    )
    assert SENTINEL not in f"{error} {error!r} {error.args}"
