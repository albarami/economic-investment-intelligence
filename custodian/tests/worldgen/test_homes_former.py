"""The former homes of invented movers (SYN-31, SYN-33, decision 0243 item 1)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from custodian.tests.worldgen.test_homes_months import spell, walk_of, with_share
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.former import (
    FormerHomes,
    check_assigned,
    check_former,
    former_homes,
    without_a_site,
)
from eii_custodian.worldgen.residence.months import (
    LABOUR,
    DecemberHome,
    PreviousHome,
    monthly_homes,
    movers,
)
from eii_custodian.worldgen.residence.sites import Site, place_sites

SEED = "SYN-former-1"
Z1, Z2 = "SYN-invented-Z1", "SYN-invented-Z2"
M1, M2 = "SYN-invented-M1", "SYN-invented-M2"
ZONES = {Z1: M1, Z2: M2}
CELLS = {Z1: (101, 102), Z2: (201,)}
A, B, C, D, E = (f"SYN-invented-emp-{letter}" for letter in "ABCDE")
RULES = replace(
    with_share("1"), employers_per_accommodation="2", accommodation_site_size="3"
)

# December by hand: A and B live in Z1, C lives in Z2, nobody works for D or E.
FIRST = Site(1, Z1, 101, (("SYN-a", A), ("SYN-m3", A), ("SYN-m2", B)))
SECOND = Site(2, Z2, 201, (("SYN-c", C), ("SYN-m1", C)))
DECEMBER = (FIRST, SECOND)
PAIRS = {
    "SYN-m1": (A, C),
    "SYN-m2": (C, B),
    "SYN-m3": (D, A),  # D houses nobody in December
    "SYN-gone": (B, D),  # left before December, B still houses people
}


def room(first: int, second: int) -> dict[str, dict[str, int]]:
    return {M1: {LABOUR: first}, M2: {LABOUR: second}}


def hand(totals=None) -> FormerHomes:
    return former_homes(PAIRS, DECEMBER, totals or {Z2: 1}, CELLS, RULES, SEED)


def checked(result, pairs=PAIRS, december=DECEMBER, cells=CELLS):
    check_former(result, pairs, december, {Z2: 1}, cells, RULES, SEED)


def assigned(result, stale, capacities, zones=ZONES, rules=RULES, december=DECEMBER):
    return check_assigned(result, stale, PAIRS, december, zones, capacities, rules)


def test_every_mover_has_one_former_site_by_hand():
    before = repr([(s.number, s.zone, s.cell, s.persons) for s in DECEMBER])
    result = hand()
    opened = Site(3, Z2, 201, (("SYN-m3", D),))
    assert dict(result.homes) == {
        "SYN-gone": FIRST,
        "SYN-m1": FIRST,
        "SYN-m2": SECOND,
        "SYN-m3": opened,
    }
    assert result.opened == (opened,)
    # The December sites are the same objects with the same content.
    assert result.homes["SYN-m1"] is FIRST
    assert before == repr([(s.number, s.zone, s.cell, s.persons) for s in DECEMBER])


def test_only_a_mover_whose_former_employer_houses_nobody_needs_a_new_site():
    assert without_a_site(PAIRS, DECEMBER) == (("SYN-m3", D),)
    assert without_a_site({}, DECEMBER) == ()
    nobody = former_homes({}, DECEMBER, {}, CELLS, RULES, SEED)
    assert (dict(nobody.homes), nobody.opened) == ({}, ())


def test_opened_sites_keep_the_rules_of_the_december_sites():
    pairs = {f"SYN-n{i}": ((D, E, "SYN-invented-emp-F")[i % 3], A) for i in range(12)}
    result = former_homes(pairs, DECEMBER, {Z1: 7, Z2: 5}, CELLS, RULES, SEED)
    assert sum(len(site.persons) for site in result.opened) == 12
    for site in result.opened:
        assert site.number > SECOND.number and site.cell in CELLS[site.zone]
        assert 1 <= len(site.persons) <= 3
        assert len({employer for _person, employer in site.persons}) <= 2
    plain = place_sites(
        without_a_site(pairs, DECEMBER), {Z1: 7, Z2: 5}, CELLS, RULES, SEED
    )
    assert [s.persons for s in plain] == [s.persons for s in result.opened]


@pytest.mark.parametrize(
    ("totals", "cells", "code"),
    [
        ({}, CELLS, "homes_site_totals"),
        ({Z2: 2}, CELLS, "homes_site_totals"),
        ({Z2: 1}, {Z1: CELLS[Z1]}, "homes_zone_no_cell"),
        # The site of December stands on a cell that is not eligible.
        ({Z2: 1}, {Z1: (102,), Z2: (201,)}, "homes_former_cell"),
    ],
)
def test_no_mover_is_left_out_and_no_cell_is_made_up(totals, cells, code):
    with pytest.raises(WorldRefusal) as caught:
        former_homes(PAIRS, DECEMBER, totals, cells, RULES, SEED)
    assert caught.value.args == (code,)


def test_the_site_is_drawn_among_all_sites_of_the_former_employer():
    december = (
        Site(1, Z1, 101, (("SYN-a1", A),)),
        Site(2, Z1, 102, (("SYN-a2", A), ("SYN-b1", B))),
        Site(3, Z2, 201, (("SYN-b2", B),)),
    )
    pairs = {f"SYN-m{index:03d}": (A, B) for index in range(200)}

    def numbers(moved, sites=december, seed=SEED):
        found = former_homes(moved, sites, {}, CELLS, RULES, seed).homes
        return {person: site.number for person, site in found.items()}

    drawn = numbers(pairs)
    assert set(drawn.values()) == {1, 2}
    assert numbers(dict(reversed(pairs.items())), december[::-1]) == drawn
    assert numbers(pairs, seed="SYN-other") != drawn
    # Who else has moved changes nobody's draw.
    few = {person: pairs[person] for person in sorted(pairs)[::7]}
    assert numbers(few) == {person: drawn[person] for person in few}


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("missing", "homes_former_person"),
        ("extra", "homes_former_person"),
        ("unknown_site", "homes_former_site"),
        ("other_cell", "homes_former_site"),
        ("same_number", "homes_former_site"),
        ("other_employer", "homes_former_employer"),
        ("not_opened", "homes_site_person"),
        ("not_eligible", "homes_former_cell"),
    ],
)
def test_the_recount_sees_a_planted_fault(fault, code):
    result = hand()
    checked(result)
    homes, opened, cells = dict(result.homes), result.opened, CELLS
    if fault == "missing":
        del homes["SYN-m1"]
    elif fault == "extra":
        homes["SYN-a"] = FIRST
    elif fault == "unknown_site":
        homes["SYN-m1"] = replace(FIRST, number=9)
    elif fault == "other_cell":
        homes["SYN-m1"] = replace(FIRST, cell=102)
    elif fault == "same_number":
        opened = (replace(opened[0], number=2),)
        homes["SYN-m3"] = opened[0]
    elif fault == "other_employer":
        homes["SYN-m1"] = SECOND
    elif fault == "not_opened":
        opened = ()
    else:
        cells = {Z1: (102,), Z2: (201,)}
    with pytest.raises(WorldRefusal) as caught:
        checked(FormerHomes(homes, opened), cells=cells)
    assert caught.value.args == (code,)


def test_an_opened_site_may_not_share_a_number_with_december():
    # Nobody's former home is the first site here, so only the numbers show it.
    pairs = {"SYN-m3": (D, A)}
    opened = Site(FIRST.number, Z2, 201, (("SYN-m3", D),))
    with pytest.raises(WorldRefusal, match=r"^homes_former_site$"):
        checked(FormerHomes({"SYN-m3": opened}, (opened,)), pairs)
    checked(former_homes(pairs, DECEMBER, {Z2: 1}, CELLS, RULES, SEED), pairs)


def test_the_december_margins_are_counted_again_after_the_assignment():
    result = hand()
    # Before: three in Z1 and two in Z2. With m3 stale: two and three.
    assert assigned(result, (), room(3, 2)) == 0
    assert assigned(result, ("SYN-m3",), room(2, 3)) == 0
    # m1 and m2 change places, so the margins stand as they were.
    assert assigned(result, ("SYN-m1", "SYN-m2"), room(3, 2)) == 0
    # Somebody who left before December is in no December margin.
    assert assigned(result, ("SYN-gone",), room(3, 2)) == 0
    for stale, capacities in (
        (("SYN-m3",), room(3, 2)),
        (("SYN-m1",), room(3, 2)),
        ((), room(2, 2)),
        ((), {M1: {LABOUR: 3}}),
    ):
        with pytest.raises(WorldRefusal, match=r"^homes_former_margin$"):
            assigned(result, stale, capacities)


def test_f14_is_counted_again_after_the_assignment():
    result = hand()
    # A and B live at the first site. m1 stands there for A, the former employer.
    # Counted with C, the last employer, the site would hold three groups.
    assert assigned(result, ("SYN-m1",), room(9, 9)) == 1
    three = replace(FIRST, persons=(*FIRST.persons, ("SYN-x", E)))
    with pytest.raises(WorldRefusal, match=r"^homes_site_groups$"):
        assigned(result, (), room(9, 9), december=(three, SECOND))


@pytest.mark.parametrize(
    ("stale", "zones", "code"),
    [
        (("SYN-a",), ZONES, "homes_former_person"),
        ((), {Z1: M1}, "homes_former_zone"),
    ],
)
def test_a_stale_person_who_did_not_move_and_an_unknown_zone_refuse(stale, zones, code):
    with pytest.raises(WorldRefusal) as caught:
        assigned(hand(), stale, room(9, 9), zones=zones)
    assert caught.value.args == (code,)


def test_the_chosen_movers_stay_and_a_shared_cell_is_counted_apart():
    walk = walk_of(
        spell("SYN-a", A, 1, None),
        spell("SYN-c", C, 1, None),
        spell("SYN-gone", B, 1, 5),
        spell("SYN-gone", D, 6, 9),
        spell("SYN-m1", A, 1, 8),
        spell("SYN-m1", C, 9, None),
        spell("SYN-m2", C, 1, 3),
        spell("SYN-m2", B, 4, None),
        spell("SYN-m3", D, 1, 3),
        spell("SYN-m3", A, 4, None),
    )
    cells = {p: site.cell for site in DECEMBER for p, _employer in site.persons}
    # The one who left has a home of its own; here it is the former cell.
    cells["SYN-gone"] = FIRST.cell
    homes = [DecemberHome(p, cells[p], "resolved", LABOUR) for p in sorted(cells)]
    pairs = movers(walk, homes)
    assert pairs == PAIRS
    former = former_homes(pairs, DECEMBER, {Z2: 1}, CELLS, RULES, SEED)
    previous = [
        PreviousHome(person, site.cell, "resolved")
        for person, site in former.homes.items()
    ]
    half = with_share("0.5")
    result = monthly_homes(walk, homes, previous, half, SEED)
    report = result.report
    assert (report.movers, report.stale, report.coinciding) == (4, 2, 1)
    # The selection never looks at the former homes.
    other = [PreviousHome(person, 102, "resolved") for person in pairs]
    assert monthly_homes(walk, homes, other, half, SEED).stale == result.stale
    for person in pairs:
        shown = {
            row.cell
            for m in range(1, 25)
            for row in result.rows(m)
            if row.person_id == person
        }
        kept = former.homes[person].cell if person in result.stale else cells[person]
        assert shown == {kept}


@settings(deadline=None, max_examples=60)
@given(
    st.lists(
        st.tuples(st.integers(0, 7), st.integers(0, 7)).filter(lambda p: p[0] != p[1]),
        max_size=30,
    ),
    st.text(alphabet="SYN-abc", min_size=1, max_size=6),
)
def test_drawn_movers_live_with_the_former_employer(moved, seed):
    names = [f"SYN-invented-emp-{n}" for n in range(8)]
    # Employers 0 to 3 house two people each in December, the others nobody.
    labour = [(f"SYN-s{n}-{i}", names[n]) for n in range(4) for i in range(2)]
    december = place_sites(labour, {Z1: 5, Z2: 3}, CELLS, RULES, seed)
    pairs = {f"SYN-m{i:02d}": (names[a], names[b]) for i, (a, b) in enumerate(moved)}
    lone = without_a_site(pairs, december)
    assert [person for person, _employer in lone] == [
        f"SYN-m{i:02d}" for i, (a, _b) in enumerate(moved) if a > 3
    ]
    result = former_homes(pairs, december, {Z2: len(lone)}, CELLS, RULES, seed)
    assert list(result.homes) == sorted(pairs)
    for person, site in result.homes.items():
        assert pairs[person][0] in {employer for _person, employer in site.persons}
        assert (site in december) == (person not in dict(lone))


def test_no_name_in_a_printed_form_or_a_refusal():
    result = hand()
    assert repr(result) == str(result) == "FormerHomes()"
    with pytest.raises(WorldRefusal) as caught:
        former_homes(PAIRS, DECEMBER, {}, CELLS, RULES, SEED)
    assert "SYN-" not in str(caught.value)
