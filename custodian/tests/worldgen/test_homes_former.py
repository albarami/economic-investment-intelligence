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
    stale_movers,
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


def refusal(work, *given, **named) -> tuple[object, ...] | str:
    """The closed code of a refusal, or the name of any other error."""
    try:
        work(*given, **named)
    except WorldRefusal as error:
        return error.args
    except Exception as error:
        return type(error).__name__
    return "nothing refused"


def second_zone(count: int) -> dict[str, int]:
    return {Z2: count}


def place(pairs=PAIRS, stale=(), december=DECEMBER, **changes) -> FormerHomes:
    given = {"spread": second_zone, "cells": CELLS, "rules": RULES, "seed": SEED}
    spread, cells, rules, seed = (given | changes).values()
    return former_homes(pairs, stale, december, spread, cells, rules, seed)


def checked(result, pairs=PAIRS, december=DECEMBER, cells=CELLS, stale=(), rules=RULES):
    check_former(result, pairs, stale, december, second_zone, cells, rules, SEED)


def assigned(result, stale, capacities, zones=ZONES, rules=RULES, december=DECEMBER):
    return check_assigned(result, stale, PAIRS, december, zones, capacities, rules)


def test_every_mover_has_one_former_site_by_hand():
    before = repr([(s.number, s.zone, s.cell, s.persons) for s in DECEMBER])
    result = place()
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
    nobody = place({})
    assert (dict(nobody.homes), nobody.opened) == ({}, ())


def test_opened_sites_keep_the_rules_of_the_december_sites():
    pairs = {f"SYN-n{i}": ((D, E, "SYN-invented-emp-F")[i % 3], A) for i in range(12)}
    result = place(pairs, spread=lambda _count: {Z1: 7, Z2: 5})
    assert sum(len(site.persons) for site in result.opened) == 12
    for site in result.opened:
        assert site.number > SECOND.number and site.cell in CELLS[site.zone]
        assert 1 <= len(site.persons) <= 3
        assert len({employer for _person, employer in site.persons}) <= 2
    people = [pair for site in result.opened for pair in site.persons]
    assert sorted(people) == list(without_a_site(pairs, DECEMBER))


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
        place(spread=lambda _count: totals, cells=cells)
    assert caught.value.args == (code,)


def test_the_site_is_drawn_among_all_sites_of_the_former_employer():
    december = (
        Site(1, Z1, 101, (("SYN-a1", A),)),
        Site(2, Z1, 102, (("SYN-a2", A), ("SYN-b1", B))),
        Site(3, Z2, 201, (("SYN-b2", B),)),
    )
    pairs = {f"SYN-m{index:03d}": (A, B) for index in range(200)}

    def numbers(moved, sites=december, seed=SEED):
        found = place(moved, (), sites, seed=seed).homes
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
        ("not_opened", "homes_former_site"),
        ("not_eligible", "homes_former_cell"),
        ("a_stranger_at_an_opened_site", "homes_site_person"),
    ],
)
def test_the_recount_sees_a_planted_fault(fault, code):
    result = place()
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
    elif fault == "a_stranger_at_an_opened_site":
        # Every mover still has the right home; only the site's own count is off.
        crowd = (*opened[0].persons, ("SYN-stranger", D))
        opened = (replace(opened[0], persons=crowd),)
        homes["SYN-m3"] = opened[0]
    else:
        cells = {Z1: (102,), Z2: (201,)}
    planted = FormerHomes(homes, opened, frozenset())
    assert refusal(checked, planted, cells=cells) == (code,)


def test_an_opened_site_may_not_share_a_number_with_december():
    # Nobody's former home is the first site here, so only the numbers show it.
    pairs = {"SYN-m3": (D, A)}
    opened = Site(FIRST.number, Z2, 201, (("SYN-m3", D),))
    with pytest.raises(WorldRefusal, match=r"^homes_former_site$"):
        checked(FormerHomes({"SYN-m3": opened}, (opened,), frozenset()), pairs)
    checked(place(pairs), pairs)


def test_the_december_margins_are_counted_again_after_the_assignment():
    result = place()
    # Before: three in Z1 and two in Z2. With m3 stale: two and three.
    assigned(result, (), room(3, 2))
    assigned(result, ("SYN-m3",), room(2, 3))
    # Somebody who left before December is in no December margin.
    assigned(result, ("SYN-gone",), room(3, 2))
    # m3 changes the municipality alone; no site is near a limit of its own.
    for stale, capacities in (
        (("SYN-m3",), room(3, 2)),
        ((), room(2, 2)),
        ((), {M1: {LABOUR: 3}}),
    ):
        with pytest.raises(WorldRefusal, match=r"^homes_former_margin$"):
            assigned(result, stale, capacities)


# A site of 9 persons, so that the employers alone decide.
WIDE = replace(RULES, accommodation_site_size="9")


@pytest.mark.parametrize(
    ("first", "crowded"),
    [
        # A alone lives there: with the C of today two employers, the limit.
        ((("SYN-a", A), ("SYN-a2", A)), False),
        # A and B live there: with the C of today three, one over the limit.
        ((("SYN-a", A), ("SYN-b", B)), True),
    ],
)
def test_a_stale_mover_is_counted_with_the_employer_of_today(first, crowded):
    pairs = {"SYN-m1": (A, C)}
    december = (replace(FIRST, persons=first), SECOND)
    result = place(pairs, ("SYN-m1",), december, rules=WIDE)
    assert result.crowded == (frozenset({"SYN-m1"}) if crowded else frozenset())
    apart = Site(3, Z2, 201, (("SYN-m1", A),))
    assert result.opened == ((apart,) if crowded else ())
    assert result.homes["SYN-m1"] == (apart if crowded else december[0])
    check_assigned(result, ("SYN-m1",), pairs, december, ZONES, room(9, 9), WIDE)


def test_a_full_site_of_the_former_employer_has_no_room():
    pairs, stale = {"SYN-m1": (A, C)}, ("SYN-m1",)
    two = replace(FIRST, persons=(("SYN-a", A), ("SYN-a2", A)))
    full = replace(FIRST, persons=(*two.persons, ("SYN-a3", A)))
    assert place(pairs, stale, (two, SECOND)).homes["SYN-m1"] == two
    assert place(pairs, stale, (full, SECOND)).crowded == {"SYN-m1"}
    # Whoever is stale has left the own site and makes room there.
    moving = {**pairs, "SYN-a3": (C, A)}
    result = place(moving, ("SYN-a3", "SYN-m1"), (full, SECOND))
    assert dict(result.homes) == {"SYN-a3": SECOND, "SYN-m1": full}


def test_the_next_site_of_the_drawn_order_is_taken_when_the_first_is_full():
    sites = (
        replace(FIRST, persons=(("SYN-a", A), ("SYN-b", B))),
        replace(FIRST, number=2, cell=102, persons=(("SYN-a2", A), ("SYN-b2", B))),
        replace(FIRST, number=3, zone=Z2, cell=201, persons=(("SYN-a3", A),)),
    )
    pairs = {f"SYN-m{n}": (A, C) for n in range(6)}
    now = (*sites, Site(4, Z2, 201, tuple((person, C) for person in pairs)))
    result = place(pairs, pairs, now, rules=WIDE)
    assert {site.number for site in result.homes.values()} == {3}
    assert result.crowded == frozenset() and result.opened == ()
    # Without a stale choice the first of the order stands, room or not.
    free = place(pairs, (), now, rules=WIDE)
    assert {site.number for site in free.homes.values()} > {3}


def test_a_mover_without_any_place_stops_the_build():
    pairs, stale = {"SYN-m1": (A, C)}, ("SYN-m1",)
    with pytest.raises(WorldRefusal, match=r"^homes_zone_no_cell$"):
        place(pairs, stale, spread=lambda count: {"SYN-invented-Z3": count})


def test_both_employers_of_the_movers_keep_the_limit_at_an_opened_site():
    # D houses nobody. Each has another employer today, and one site may hold two.
    names = [f"SYN-invented-emp-N{n}" for n in range(4)]
    pairs = {f"SYN-m{n}": (D, name) for n, name in enumerate(names)}
    now = tuple(
        Site(n + 1, Z1, 101, ((f"SYN-m{n}", name),)) for n, name in enumerate(names)
    )
    result = place(pairs, pairs, now, rules=WIDE)
    assert [len(site.persons) for site in result.opened] == [2, 2]
    check_assigned(result, pairs, pairs, now, ZONES, room(9, 9), WIDE)


@pytest.mark.parametrize(
    ("persons", "pairs", "rules", "code"),
    [
        # Three employers of today at one site, one former employer.
        ((("SYN-x", B), ("SYN-y", C)), {"y": (A, C), "x": (A, B)}, WIDE, "groups"),
        # Three former employers, one employer of today.
        ((("SYN-x", A), ("SYN-y", A)), {"y": (C, A), "x": (B, A)}, WIDE, "former"),
        # Three persons of one employer where two may live.
        (
            (("SYN-x", A), ("SYN-y", A)),
            {"y": (A, A), "x": (A, A)},
            replace(RULES, accommodation_site_size="2"),
            "size",
        ),
    ],
)
def test_the_recount_after_the_assignment_sees_each_limit(persons, pairs, rules, code):
    """The homes are written by hand: what the placing never does is refused too."""
    full = {f"SYN-{name}": pair for name, pair in pairs.items()}
    first = replace(FIRST, persons=(("SYN-a", A),))
    december = (first, replace(SECOND, persons=persons))
    result = FormerHomes(dict.fromkeys(full, first), (), frozenset())
    names = {
        "groups": "homes_site_groups",
        "former": "homes_former_groups",
        "size": "homes_site_size",
    }
    check_assigned(result, ("SYN-x",), full, december, ZONES, room(9, 9), rules)
    with pytest.raises(WorldRefusal) as caught:
        check_assigned(result, full, full, december, ZONES, room(9, 9), rules)
    assert caught.value.args == (names[code],)


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("crowded_by_word", "homes_former_crowded"),
        ("not_said", "homes_former_crowded"),
        ("another_site", "homes_former_order"),
        ("crowded_at_a_full_site", "homes_former_order"),
    ],
)
def test_the_recount_replays_who_had_room(fault, code):
    pairs, stale = {"SYN-m1": (A, C)}, ("SYN-m1",)
    one = replace(FIRST, persons=(("SYN-a", A),))
    other = replace(FIRST, number=3, cell=102, persons=(("SYN-a2", A),))
    december = (one, SECOND, other)
    good = place(pairs, stale, december)
    checked(good, pairs, december, stale=stale)
    apart = Site(4, Z2, 201, (("SYN-m1", A),))
    if fault == "crowded_by_word":
        planted = FormerHomes({"SYN-m1": apart}, (apart,), frozenset(stale))
    elif fault == "crowded_at_a_full_site":
        # Said to have no room, with a new site, and yet at home in the full one.
        full = replace(one, persons=tuple((f"SYN-a{n}", A) for n in range(3)))
        december = (full, SECOND)
        apart = replace(apart, number=3)
        planted = FormerHomes({"SYN-m1": full}, (apart,), frozenset(stale))
    elif fault == "not_said":
        # Both sites are full, and the mover is put into one of them all the same.
        december = tuple(
            replace(site, persons=tuple((f"SYN-{site.number}{n}", A) for n in range(3)))
            for site in (one, other)
        )
        planted = FormerHomes({"SYN-m1": december[0]}, (), frozenset())
        december = (*december, SECOND)
    else:
        left = {one.number: other, other.number: one}[good.homes["SYN-m1"].number]
        planted = replace(good, homes={"SYN-m1": left})
    with pytest.raises(WorldRefusal) as caught:
        checked(planted, pairs, december, stale=stale)
    assert caught.value.args == (code,)


@pytest.mark.parametrize(
    ("stale", "zones", "code"),
    [
        (("SYN-a",), ZONES, "homes_former_person"),
        ((), {Z1: M1}, "homes_former_zone"),
    ],
)
def test_a_stale_person_who_did_not_move_and_an_unknown_zone_refuse(stale, zones, code):
    given = place()
    assert refusal(assigned, given, stale, room(9, 9), zones=zones) == (code,)


def test_a_stale_person_who_is_no_mover_is_refused_before_the_placing():
    assert refusal(place, stale=("SYN-a",)) == ("homes_former_person",)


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
    half = with_share("0.5")
    stale = stale_movers(pairs, half, SEED)
    former = place(pairs, stale)
    previous = [
        PreviousHome(person, site.cell, "resolved")
        for person, site in former.homes.items()
    ]
    result = monthly_homes(walk, homes, previous, half, SEED)
    assert result.stale == stale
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


@settings(deadline=None, max_examples=80)
@given(
    st.lists(
        st.tuples(
            st.integers(0, 7), st.integers(0, 7), st.booleans(), st.booleans()
        ).filter(lambda p: p[0] != p[1]),
        max_size=30,
    ),
    st.text(alphabet="SYN-abc", min_size=1, max_size=6),
)
def test_drawn_movers_live_with_the_former_employer_within_both_limits(moved, seed):
    names = [f"SYN-invented-emp-{n}" for n in range(8)]
    people = {f"SYN-m{i:02d}": entry for i, entry in enumerate(moved)}
    pairs = {p: (names[a], names[b]) for p, (a, b, _in, _stale) in people.items()}
    stale = {p for p, entry in people.items() if entry[3]}
    # Employers 0 to 3 house two more people each. Some movers left before December.
    labour = [(f"SYN-s{n}-{i}", names[n]) for n in range(4) for i in range(2)]
    labour += [(p, pairs[p][1]) for p, entry in people.items() if entry[2]]
    half = len(labour) // 2
    totals = {Z1: len(labour) - half, Z2: half}
    december = place_sites(labour, totals, CELLS, RULES, seed)
    before = [(site.number, site.persons) for site in december]
    result = place(pairs, stale, december, seed=seed)
    assert before == [(site.number, site.persons) for site in december]
    assert list(result.homes) == sorted(pairs)
    for person, site in result.homes.items():
        assert pairs[person][0] in {employer for _person, employer in site.persons}
    lone = {person for person, _employer in without_a_site(pairs, december)}
    apart = {p for p, site in result.homes.items() if site not in december}
    assert apart == lone | result.crowded
    assert result.crowded <= stale & {person for person, _employer in labour}
    check_assigned(result, stale, pairs, december, ZONES, room(99, 99), RULES)


@pytest.mark.parametrize("cell", [1.0, True])
def test_a_finished_cell_that_equals_a_whole_number_is_none(cell):
    """The eligible cell is the whole number 1; the finished home alone differs."""
    cells = {Z1: (1, 102), Z2: (201,)}
    first = replace(FIRST, cell=1)
    december = (first, SECOND)
    good = place(december=december, cells=cells)
    homes = {**good.homes, "SYN-m1": replace(first, cell=cell)}
    assert homes == good.homes
    planted = replace(good, homes=homes)
    checked(good, december=december, cells=cells)
    found = refusal(checked, planted, december=december, cells=cells)
    assert found == ("homes_former_cell",)


def test_no_name_in_a_printed_form_or_a_refusal():
    result = place()
    assert repr(result) == str(result) == "FormerHomes()"
    with pytest.raises(WorldRefusal) as caught:
        place(spread=lambda _count: {})
    assert "SYN-" not in str(caught.value)
