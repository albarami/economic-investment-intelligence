"""H4 accommodation sites on invented labour persons, zones and cells."""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from unittest.mock import Mock, call

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence import classes as classes_mod
from eii_custodian.worldgen.residence.classes import draw_classes
from eii_custodian.worldgen.residence.parameters import GROUPS, read_parameters
from eii_custodian.worldgen.residence.sites import (
    Site,
    check_sites,
    place_sites,
    site_report,
)

MANIFEST = Path(__file__).resolve().parents[2] / "worldgen/calibration_manifest.yaml"
BASE = read_parameters(MANIFEST)
SEED = "SYN-worked-7"
Z1 = "SYN-invented-Z1"
Z2 = "SYN-invented-Z2"
Z0 = "SYN-invented-Z0"
# Whole numbers, as the eligible cells, the family homes and the feed hold them.
CELL_Z1A, CELL_Z1B, CELL_Z2A = 101, 102, 201
EMP = {
    "A": "SYN-invented-emp-A",
    "B": "SYN-invented-emp-B",
    "C": "SYN-invented-emp-C",
    "D": "SYN-invented-emp-D",
}


def _parameters(limit="3", size="5"):
    return replace(
        BASE, employers_per_accommodation=limit, accommodation_site_size=size
    )


def _abcd():
    rows = []
    for letter, count in (("A", 4), ("B", 3), ("C", 1), ("D", 2)):
        for index in range(count):
            rows.append(
                (f"SYN-invented-p-{letter}{index}", EMP[letter]),
            )
    return tuple(rows)


def _cells():
    return {Z1: (CELL_Z1A, CELL_Z1B), Z2: (CELL_Z2A,)}


def _world(limit="3", size="5"):
    return _abcd(), {Z1: 7, Z2: 3}, _cells(), _parameters(limit, size), SEED


def _ids(site):
    return tuple(person for person, _employer in site.persons)


def _employers(site):
    return tuple(employer for _person, employer in site.persons)


def _place(labour=None, totals=None, cells=None, parameters=None, seed=SEED):
    base_labour, base_totals, base_cells, base_parameters, base_seed = _world()
    return place_sites(
        base_labour if labour is None else labour,
        base_totals if totals is None else totals,
        base_cells if cells is None else cells,
        base_parameters if parameters is None else parameters,
        base_seed if seed is None else seed,
    )


def _members(sites):
    return tuple((_ids(site), _employers(site), site.zone) for site in sites)


@pytest.mark.parametrize("limit", ("1", "2", "3"))
def test_no_site_has_too_many_employers(limit):
    persons = tuple(
        (f"SYN-invented-{group}-{index:03d}", group)
        for group in GROUPS
        for index in range(8)
    )
    shares = dict.fromkeys(GROUPS, "0.90")
    parameters = replace(
        _parameters(limit=limit, size="5"),
        residence_not_measured="0",
        labour_accommodation_share=MappingProxyType(shares),
    )
    drawn = draw_classes(persons, parameters, "SYN-limit")
    labour_ids = [
        row.person_id for row in drawn if row.housing_class == "labour_accommodation"
    ]
    labour = tuple(
        (person, f"SYN-invented-emp-{index % 8}")
        for index, person in enumerate(labour_ids)
    )
    totals = {Z1: len(labour) // 2, Z2: len(labour) - len(labour) // 2}
    placed = place_sites(labour, totals, _cells(), parameters, "SYN-limit")
    cap = int(limit)
    size = 5
    for site in placed:
        assert len({employer for _person, employer in site.persons}) <= cap
        assert 1 <= len(site.persons) <= size
    by_zone = {Z1: 0, Z2: 0}
    for site in placed:
        by_zone[site.zone] += len(site.persons)
    assert by_zone == totals


def test_recount_refuses_a_planted_site():
    labour, _totals, cells, parameters, seed = _world(size="10")
    totals = {Z1: 10}
    cells = {Z1: cells[Z1]}
    placed = list(place_sites(labour, totals, cells, parameters, seed))
    first = placed[0]
    planted_persons = (*first.persons, ("SYN-invented-p-X0", "SYN-invented-emp-X"))
    planted = Site(first.number, first.zone, first.cell, planted_persons)
    with pytest.raises(WorldRefusal, match=r"^homes_site_groups$"):
        check_sites((planted, *placed[1:]), labour, totals, cells, parameters, seed)


@settings(deadline=None)
@given(seed=st.text(alphabet="SYN-invented-abcdefgh", min_size=1, max_size=12))
def test_everyone_lives_with_own_employer(seed):
    labour, totals, cells, parameters, _seed = _world()
    placed = place_sites(labour, totals, cells, parameters, seed)
    handed = dict(labour)
    seen = []
    runs = []
    last = None
    for site in placed:
        for person, employer in site.persons:
            assert handed[person] == employer
            seen.append(person)
            if employer != last:
                runs.append(employer)
                last = employer
    assert sorted(seen) == sorted(handed)
    assert len(seen) == len(set(seen))
    collapsed = []
    for employer in runs:
        if not collapsed or collapsed[-1] != employer:
            collapsed.append(employer)
    assert len(collapsed) == len(set(collapsed))


def test_zone_without_an_eligible_cell():
    labour, totals, _cells_unused, parameters, seed = _world()
    empty = {Z1: (), Z2: (CELL_Z2A,)}
    with pytest.raises(WorldRefusal, match=r"^homes_zone_no_cell$"):
        place_sites(labour, totals, empty, parameters, seed)
    other = {Z1: (), Z2: (CELL_Z1A, CELL_Z2A)}
    with pytest.raises(WorldRefusal, match=r"^homes_zone_no_cell$"):
        place_sites(labour, totals, other, parameters, seed)


def test_mean_site_size_is_reported():
    labour, _totals, cells, parameters, seed = _world(size="10")
    placed = place_sites(labour, {Z1: 10}, {Z1: cells[Z1]}, parameters, seed)
    report = site_report(placed, parameters)
    assert report.sites == 2
    assert report.persons == 10
    assert report.mean == Fraction(5)
    assert report.mean != Fraction(10)
    assert report.target == "10"


def test_worked_case():
    labour, totals, cells, parameters, seed = _world(size="5")
    placed = place_sites(labour, totals, cells, parameters, seed)
    assert _members(placed) == (
        (
            (
                "SYN-invented-p-A0",
                "SYN-invented-p-A1",
                "SYN-invented-p-A2",
                "SYN-invented-p-A3",
                "SYN-invented-p-B0",
            ),
            (EMP["A"], EMP["A"], EMP["A"], EMP["A"], EMP["B"]),
            Z1,
        ),
        (
            ("SYN-invented-p-B1", "SYN-invented-p-B2"),
            (EMP["B"], EMP["B"]),
            Z1,
        ),
        (
            ("SYN-invented-p-C0", "SYN-invented-p-D0", "SYN-invented-p-D1"),
            (EMP["C"], EMP["D"], EMP["D"]),
            Z2,
        ),
    )
    report = site_report(placed, parameters)
    assert report.mean == Fraction(10, 3)
    wide = place_sites(labour, {Z1: 10}, {Z1: cells[Z1]}, _parameters(size="10"), seed)
    assert _members(wide) == (
        (
            (
                "SYN-invented-p-A0",
                "SYN-invented-p-A1",
                "SYN-invented-p-A2",
                "SYN-invented-p-A3",
                "SYN-invented-p-B0",
                "SYN-invented-p-B1",
                "SYN-invented-p-B2",
                "SYN-invented-p-C0",
            ),
            (
                EMP["A"],
                EMP["A"],
                EMP["A"],
                EMP["A"],
                EMP["B"],
                EMP["B"],
                EMP["B"],
                EMP["C"],
            ),
            Z1,
        ),
        (
            ("SYN-invented-p-D0", "SYN-invented-p-D1"),
            (EMP["D"], EMP["D"]),
            Z1,
        ),
    )
    wide_report = site_report(wide, _parameters(size="10"))
    assert wide_report.mean == Fraction(5)
    assert wide_report.target == "10"


def test_each_draw_names_its_own_stream(monkeypatch):
    streams = Mock(side_effect=lambda seed, name: Mock(shuffle=lambda values: None))
    monkeypatch.setattr(classes_mod, "stream", streams)
    labour, totals, cells, parameters, seed = _world()
    place_sites(labour, totals, cells, parameters, seed)
    assert streams.call_args_list == [
        call(seed, "homes.v1.site"),
        call(seed, f"homes.v1.site_cell:{Z1}"),
        call(seed, f"homes.v1.site_cell:{Z2}"),
    ]


def test_order_does_not_matter():
    labour, totals, cells, parameters, seed = _world()
    expected = place_sites(labour, totals, cells, parameters, seed)
    shuffled_labour = tuple(reversed(labour))
    shuffled_totals = {Z2: totals[Z2], Z1: totals[Z1], Z0: 0}
    shuffled_cells = {
        Z2: tuple(reversed(cells[Z2])),
        Z1: tuple(reversed(cells[Z1])),
        Z0: (),
    }
    assert (
        place_sites(shuffled_labour, shuffled_totals, shuffled_cells, parameters, seed)
        == expected
    )


def test_more_sites_than_cells():
    labour = _abcd()
    parameters = _parameters(limit="1", size="1")
    cells = {Z1: (CELL_Z1A, CELL_Z1B)}
    placed = place_sites(labour, {Z1: 10}, cells, parameters, SEED)
    assert len(placed) == 10
    assert placed[0].cell == placed[2].cell
    assert {site.cell for site in placed} <= {CELL_Z1A, CELL_Z1B}


def test_zone_with_total_zero_needs_no_cell():
    labour, totals, cells, parameters, seed = _world()
    totals = {Z0: 0, Z1: 7, Z2: 3}
    cells = {Z1: cells[Z1], Z2: cells[Z2]}
    placed = place_sites(labour, totals, cells, parameters, seed)
    assert all(site.zone != Z0 for site in placed)
    assert sum(len(site.persons) for site in placed) == 10


def test_no_labour_person_gives_no_site():
    parameters = _parameters()
    placed = place_sites((), {Z1: 0}, {Z1: ()}, parameters, SEED)
    assert placed == ()
    report = site_report(placed, parameters)
    assert report.sites == 0
    assert report.persons == 0
    assert report.mean is None
    assert report.target == parameters.accommodation_site_size


def _finished():
    labour, _totals, cells, parameters, seed = _world(size="10")
    totals = {Z1: 10}
    cells = {Z1: cells[Z1]}
    placed = place_sites(labour, totals, cells, parameters, seed)
    return placed, labour, totals, cells, parameters, seed


@pytest.mark.parametrize(
    "case",
    (
        "groups",
        "no_cell",
        "totals_sum",
        "totals_negative",
        "totals_not_whole",
        "totals_zone_count",
        "person_twice_input",
        "person_missing",
        "person_twice_sites",
        "person_wrong_employer",
        "size_empty",
        "size_over",
        "cell_foreign",
        "parameter_limit",
        "parameter_size",
    ),
)
def test_recount_refuses(case):
    placed, labour, totals, cells, parameters, seed = _finished()
    if case == "groups":
        first = placed[0]
        planted = Site(
            first.number,
            first.zone,
            first.cell,
            (*first.persons, ("SYN-invented-p-X0", "SYN-invented-emp-X")),
        )
        sites = (planted, *placed[1:])
        code = "homes_site_groups"
    elif case == "no_cell":
        sites, cells, code = placed, {Z1: ()}, "homes_zone_no_cell"
    elif case == "totals_sum":
        sites, totals, code = placed, {Z1: 9}, "homes_site_totals"
    elif case == "totals_negative":
        sites, totals, code = placed, {Z1: -1}, "homes_site_totals"
    elif case == "totals_not_whole":
        sites, totals, code = placed, {Z1: 7.5}, "homes_site_totals"
    elif case == "totals_zone_count":
        first, second = placed[0], placed[1]
        moved = Site(second.number, Z2, CELL_Z2A, second.persons)
        sites = (first, moved)
        cells = {Z1: cells[Z1], Z2: (CELL_Z2A,)}
        code = "homes_site_totals"
    elif case == "person_twice_input":
        sites, labour, code = placed, (*labour, labour[0]), "homes_site_person"
    elif case == "person_missing":
        first = placed[0]
        trimmed = Site(first.number, first.zone, first.cell, first.persons[1:])
        sites, code = (trimmed, *placed[1:]), "homes_site_person"
    elif case == "person_twice_sites":
        first, second = placed[0], placed[1]
        doubled = Site(
            second.number,
            second.zone,
            second.cell,
            (*second.persons, first.persons[0]),
        )
        sites, code = (first, doubled, *placed[2:]), "homes_site_person"
    elif case == "person_wrong_employer":
        first = placed[0]
        person, _employer = first.persons[0]
        swapped = Site(
            first.number,
            first.zone,
            first.cell,
            ((person, EMP["B"]), *first.persons[1:]),
        )
        sites, code = (swapped, *placed[1:]), "homes_site_person"
    elif case == "size_empty":
        first = placed[0]
        empty = Site(first.number, first.zone, first.cell, ())
        sites, code = (empty, *placed), "homes_site_size"
    elif case == "size_over":
        first = placed[0]
        extra_people = tuple(
            (f"SYN-invented-p-A{index}", EMP["A"]) for index in range(9, 12)
        )
        over = Site(
            first.number, first.zone, first.cell, (*first.persons, *extra_people)
        )
        sites, labour, totals = (over, *placed[1:]), (*labour, *extra_people), {Z1: 13}
        code = "homes_site_size"
    elif case == "cell_foreign":
        first = placed[0]
        foreign = Site(first.number, first.zone, CELL_Z2A, first.persons)
        sites, cells, code = (foreign, *placed[1:]), cells, "homes_site_cell"
    elif case == "parameter_limit":
        sites, parameters, code = (
            placed,
            replace(parameters, employers_per_accommodation="0"),
            "homes_site_parameter",
        )
    else:
        sites, parameters, code = (
            placed,
            replace(parameters, accommodation_site_size="x"),
            "homes_site_parameter",
        )
    with pytest.raises(WorldRefusal, match=rf"^{code}$"):
        check_sites(sites, labour, totals, cells, parameters, seed)


@pytest.mark.parametrize(
    "labour,totals,parameters,code",
    (
        (_abcd(), {Z1: 6, Z2: 3}, _parameters(), "homes_site_totals"),
        (_abcd(), {Z1: -1, Z2: 11}, _parameters(), "homes_site_totals"),
        ((*_abcd(), _abcd()[0]), {Z1: 7, Z2: 4}, _parameters(), "homes_site_person"),
        (_abcd(), {Z1: 7, Z2: 3}, _parameters(limit="0"), "homes_site_parameter"),
        (_abcd(), {Z1: 7, Z2: 3}, _parameters(limit="2.5"), "homes_site_parameter"),
        (_abcd(), {Z1: 7, Z2: 3}, _parameters(limit="x"), "homes_site_parameter"),
    ),
)
def test_input_refuses(labour, totals, parameters, code):
    with pytest.raises(WorldRefusal, match=rf"^{code}$"):
        place_sites(labour, totals, _cells(), parameters, SEED)


def test_no_value_in_text():
    labour, totals, cells, parameters, seed = _world()
    placed = place_sites(labour, totals, cells, parameters, seed)
    shown = " ".join(repr(site) + str(site) for site in placed)
    for person, employer in labour:
        assert person not in shown
        assert employer not in shown
    for group in cells.values():
        for cell in group:
            assert str(cell) not in shown
    with pytest.raises(WorldRefusal, match=r"^homes_site_parameter$") as error:
        place_sites(labour, totals, cells, _parameters(limit="x"), seed)
    text = str(error.value)
    assert text == "homes_site_parameter"
    assert error.value.__cause__ is None
    for person, employer in labour:
        assert person not in text
        assert employer not in text
    for group in cells.values():
        for cell in group:
            assert str(cell) not in text


@pytest.mark.parametrize("cell", ["101", True, 101.0, None])
def test_a_cell_that_is_no_whole_number_is_refused(cell):
    labour, totals, cells, parameters, seed = _world()
    placed = place_sites(labour, totals, cells, parameters, seed)
    cells = {**cells, Z2: (cell,)}
    with pytest.raises(WorldRefusal, match=r"^homes_site_cell$"):
        place_sites(labour, totals, cells, parameters, seed)
    with pytest.raises(WorldRefusal, match=r"^homes_site_cell$"):
        check_sites(placed, labour, totals, cells, parameters, seed)


@pytest.mark.parametrize("cell", ["101", True, 101.0, None])
def test_an_eligible_cell_that_nobody_uses_must_be_a_whole_number_too(cell):
    """The finished sites are right; one more entry of the eligible cells is not."""
    labour, totals, cells, parameters, seed = _world()
    placed = place_sites(labour, totals, cells, parameters, seed)
    cells = {**cells, Z2: (*cells[Z2], cell)}
    with pytest.raises(WorldRefusal, match=r"^homes_site_cell$"):
        check_sites(placed, labour, totals, cells, parameters, seed)


@pytest.mark.parametrize("cell", [1.0, True])
def test_a_finished_cell_that_equals_a_whole_number_is_refused(cell):
    """The eligible cells stay whole numbers; the finished field alone differs."""
    labour, totals, _cells_unused, parameters, seed = _world()
    cells = {Z1: (1,), Z2: (2,)}
    placed = place_sites(labour, totals, cells, parameters, seed)
    check_sites(placed, labour, totals, cells, parameters, seed)
    at = next(i for i, site in enumerate(placed) if site.cell == 1)
    changed = (*placed[:at], replace(placed[at], cell=cell), *placed[at + 1 :])
    assert changed == placed
    with pytest.raises(WorldRefusal, match=r"^homes_site_cell$"):
        check_sites(changed, labour, totals, cells, parameters, seed)
