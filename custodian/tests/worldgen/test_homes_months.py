"""The homes of every month on invented persons only (decisions 0050 and 0243)."""

from __future__ import annotations

import random
from dataclasses import field, fields, make_dataclass, replace
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import pytest
from custodian.tests.worldgen.invented_register import FRAME_CELLS
from custodian.tests.worldgen.test_month_spells import SEED
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import Spell, SpellWalk
from eii_custodian.worldgen.employment.streams import RNG_STREAMS, stream
from eii_custodian.worldgen.residence.months import (
    STALE_STREAM,
    DecemberHome,
    HomeRow,
    HomesReport,
    MonthlyHomes,
    PreviousHome,
    monthly_homes,
    movers,
)
from eii_custodian.worldgen.residence.parameters import HomesParameters, read_parameters

MANIFEST = Path(__file__).resolve().parents[2] / "worldgen/calibration_manifest.yaml"
BASE = read_parameters(MANIFEST)
CELL_A, CELL_B = sorted(FRAME_CELLS)
FAMILY, LABOUR, UNKNOWN = "family_housing", "labour_accommodation", "unknown"
RESOLVED, UNRESOLVED = "resolved", "unresolved"
E1, E2, E3, E4, E5, E6, E7, E8 = (f"SYN-hand-employer-{n}" for n in range(1, 9))
_IDS = IdentifierSequence(SEED, "P")
STAYER, JOINER, LEAVER, GAP, TWICE, MOVER, SAME, KIN, STRANGER = (
    _IDS.next() for _ in range(9)
)
FORBIDDEN = (
    "address",
    "street",
    "site_number",
    "company",
    "establishment_id",
    "pay",
    "gender",
    "sex",
    "age",
    "nationality",
)

# By hand: the months in which each person has an open spell.
MONTHS = {
    STAYER: range(1, 25),
    JOINER: range(10, 25),
    LEAVER: range(1, 7),
    GAP: (2, 3, 4, 5, 9, 10, 11, 12),
    TWICE: range(1, 25),
    MOVER: range(1, 25),
    SAME: range(3, 21),
    KIN: range(1, 25),
}
# By hand: the one home of all those months when every mover is stale ...
KEPT_ALL_STALE = {
    STAYER: (CELL_A, RESOLVED, FAMILY),
    JOINER: (CELL_B, RESOLVED, UNKNOWN),
    LEAVER: (None, UNRESOLVED, FAMILY),
    GAP: (CELL_A, RESOLVED, LABOUR),
    TWICE: (CELL_B, RESOLVED, FAMILY),
    MOVER: (CELL_B, RESOLVED, LABOUR),
    SAME: (CELL_B, RESOLVED, LABOUR),
    KIN: (CELL_A, RESOLVED, FAMILY),
}
# ... and when none is: the mover with two cells shows the present one.
KEPT_NONE_STALE = {**KEPT_ALL_STALE, MOVER: (CELL_A, RESOLVED, LABOUR)}
ROWS_BY_MONTH = (5, 6, 7, 7, 7, 6, 5, 5, 6, 7, 7, 7, 6, 6, 6, 6, 6, 6, 6, 6, 5, 5, 5, 5)


def spell(person: str, employer: str, first: int, last: int | None) -> Spell:
    return Spell(
        {"person_id": person, "establishment_id": employer}, person, first, last
    )


def walk_of(*spells: Spell) -> SpellWalk:
    return SpellWalk(tuple(spells), (), {}, 0, 0, (), 0)


def with_share(share: str) -> HomesParameters:
    return replace(BASE, address_staleness=share)


def hand() -> tuple[SpellWalk, list[DecemberHome], list[PreviousHome]]:
    """Eight invented persons: every kind of walk this piece has to follow."""
    walk = walk_of(
        spell(STAYER, E1, 1, None),
        spell(JOINER, E1, 10, None),
        spell(LEAVER, E2, 1, 6),
        spell(GAP, E3, 2, 5),
        spell(GAP, E3, 9, 12),
        spell(TWICE, E4, 1, 12),
        spell(TWICE, E8, 12, None),
        spell(MOVER, E5, 1, 8),
        spell(MOVER, E6, 9, None),
        spell(SAME, E1, 3, 4),
        spell(SAME, E5, 5, 10),
        spell(SAME, E7, 11, 20),
        spell(KIN, E2, 1, 7),
        spell(KIN, E3, 8, None),
    )
    homes = [
        DecemberHome(STAYER, CELL_A, RESOLVED, FAMILY),
        DecemberHome(JOINER, CELL_B, RESOLVED, UNKNOWN),
        DecemberHome(LEAVER, None, UNRESOLVED, FAMILY),
        DecemberHome(GAP, CELL_A, RESOLVED, LABOUR),
        DecemberHome(TWICE, CELL_B, RESOLVED, FAMILY),
        DecemberHome(MOVER, CELL_A, RESOLVED, LABOUR),
        DecemberHome(SAME, CELL_B, RESOLVED, LABOUR),
        DecemberHome(KIN, CELL_A, RESOLVED, FAMILY),
    ]
    previous = [
        PreviousHome(MOVER, CELL_B, RESOLVED),
        PreviousHome(SAME, CELL_B, RESOLVED),
    ]
    return walk, homes, previous


def crowd(size: int) -> tuple[SpellWalk, list[DecemberHome], list[PreviousHome]]:
    """Invented movers in labour accommodation, two employers and two cells each."""
    ids = IdentifierSequence("SYN-crowd-seed", "P")
    people = [ids.next() for _ in range(size)]
    walk = walk_of(
        *(spell(person, E1, 1, 12) for person in people),
        *(spell(person, E2, 13, None) for person in people),
    )
    homes = [DecemberHome(person, CELL_A, RESOLVED, LABOUR) for person in people]
    previous = [PreviousHome(person, CELL_B, RESOLVED) for person in people]
    return walk, homes, previous


def expected_rows(month: int, kept) -> list[HomeRow]:
    return [
        HomeRow(month, person, *kept[person])
        for person in sorted(MONTHS)
        if month in MONTHS[person]
    ]


def run(walk, homes, previous, share: str = "1", seed: str = SEED) -> MonthlyHomes:
    return monthly_homes(walk, homes, previous, with_share(share), seed)


def code(operation) -> str:
    caught: Exception | None = None
    try:
        operation()
    except Exception as error:
        caught = error
    # Another error is a failed test with its name, not an error of the test.
    assert isinstance(caught, WorldRefusal), type(caught).__name__
    assert caught.args == (str(caught),)
    assert caught.__cause__ is None
    assert caught.__context__ is None or caught.__suppress_context__
    return str(caught)


@pytest.mark.parametrize(
    ("share", "kept", "stale"),
    [("1", KEPT_ALL_STALE, 2), ("0", KEPT_NONE_STALE, 0)],
)
def test_t1_eight_persons_over_24_months_by_hand(share, kept, stale):
    walk, homes, previous = hand()
    assert movers(walk, homes) == {MOVER: (E5, E6), SAME: (E5, E7)}
    result = run(walk, homes, previous, share)
    for month in range(1, 25):
        assert result.rows(month) == expected_rows(month, kept), month
    assert result.rows(0) == []
    assert result.rows(25) == []
    report = result.report
    assert report.rows_by_month == ROWS_BY_MONTH
    assert sum(report.rows_by_month) == 143
    assert (report.movers, report.stale, report.coinciding) == (2, stale, 1)
    assert (report.unknown_class, report.unresolved) == (1, 1)
    assert result.stale == (frozenset({MOVER, SAME}) if stale else frozenset())


def test_t1_one_cell_and_one_class_for_a_person_in_every_month():
    walk, homes, previous = hand()
    for share in ("0", "1"):
        result = run(walk, homes, previous, share)
        seen: dict[str, set[tuple[int | None, str, str]]] = {}
        for month in range(1, 25):
            rows = result.rows(month)
            assert len({row.person_id for row in rows}) == len(rows)
            for row in rows:
                seen.setdefault(row.person_id, set()).add(
                    (row.cell, row.status, row.housing_class)
                )
        assert set(seen) == set(MONTHS)
        assert {len(kept) for kept in seen.values()} == {1}


def test_t1_report_counts_the_home_that_stands_in_the_rows():
    walk, homes, _previous = hand()
    previous = [
        PreviousHome(MOVER, None, UNRESOLVED),
        PreviousHome(SAME, CELL_B, RESOLVED),
    ]
    stale = run(walk, homes, previous, "1").report
    fresh = run(walk, homes, previous, "0").report
    assert (stale.unresolved, fresh.unresolved) == (2, 1)
    assert (stale.coinciding, fresh.coinciding) == (1, 1)
    assert (stale.unknown_class, fresh.unknown_class) == (1, 1)


@pytest.mark.parametrize(
    ("size", "share", "count"),
    [
        (5, "0", 0),
        (1, "0.5", 0),
        (3, "0.5", 2),
        (5, "0.5", 2),
        (7, "0.5", 4),
        (1, "1", 1),
        (1, BASE.address_staleness, 0),
        (25, "0.1", 2),
        (40, "0.5", 20),
    ],
)
def test_t2_stale_count_is_share_times_movers_half_to_even(size, share, count):
    walk, homes, previous = crowd(size)
    result = run(walk, homes, previous, share)
    assert result.report.movers == size
    assert result.report.stale == count
    assert len(result.stale) == count
    assert result.report.coinciding == 0
    cells = {row.person_id: row.cell for row in result.rows(1)}
    assert len(cells) == size
    assert {person for person in cells if cells[person] == CELL_B} == result.stale
    assert {person for person in cells if cells[person] == CELL_A} == (
        set(cells) - result.stale
    )
    for month in range(2, 25):
        assert {row.person_id: row.cell for row in result.rows(month)} == cells


def test_t2_two_seeds_draw_by_the_stream_of_their_own_name():
    walk, homes, previous = crowd(40)
    drawn = {}
    for seed in (SEED, "SYN-another-seed"):
        result = run(walk, homes, previous, "0.5", seed)
        assert run(walk, homes, previous, "0.5", seed).stale == result.stale
        order = sorted(home.person_id for home in homes)
        stream(seed, STALE_STREAM).shuffle(order)
        assert result.stale == frozenset(order[:20])
        drawn[seed] = result.stale
    assert drawn[SEED] != drawn["SYN-another-seed"]
    assert STALE_STREAM == "homes.v1.stale"
    assert STALE_STREAM not in RNG_STREAMS
    others = [
        path
        for path in Path(months_file()).parents[1].rglob("*.py")
        if path.name != "months.py" and STALE_STREAM in path.read_text("utf-8")
    ]
    assert others == []


def months_file() -> str:
    from eii_custodian.worldgen.residence import months

    assert months.__file__ is not None
    return months.__file__


def test_t2_order_of_handing_in_changes_nothing():
    walk, homes, previous = hand()
    more_walk, more_homes, more_previous = crowd(9)
    spells = [*walk.spells, *more_walk.spells]
    homes += more_homes
    previous += more_previous
    first = run(walk_of(*spells), homes, previous, "0.5")
    assert first.report.movers == 11
    assert first.report.stale == 6
    shuffler = random.Random(7)
    for _ in range(3):
        shuffler.shuffle(spells)
        shuffler.shuffle(homes)
        shuffler.shuffle(previous)
        other = run(walk_of(*spells), homes, previous, "0.5")
        assert other.stale == first.stale
        assert other.report == first.report
        for month in range(1, 25):
            assert other.rows(month) == first.rows(month)
    assert movers(walk_of(*spells), homes) == movers(
        walk_of(*sorted(spells, key=lambda item: (item.row["person_id"], item.first))),
        sorted(homes, key=lambda home: home.person_id),
    )


def test_t5_person_of_the_walk_without_a_home_refuses():
    walk, homes, previous = hand()
    assert homes[0].person_id == STAYER
    assert code(lambda: run(walk, homes[1:], previous)) == "homes_month_home_missing"


def test_t5_home_without_a_person_of_the_walk_refuses():
    walk, homes, previous = hand()
    stranger = DecemberHome(STRANGER, CELL_A, RESOLVED, FAMILY)
    assert (
        code(lambda: run(walk, [*homes, stranger], previous))
        == "homes_month_person_unknown"
    )


def test_t5_doubled_person_refuses():
    walk, homes, previous = hand()
    assert (
        code(lambda: run(walk, [*homes, homes[0]], previous))
        == "homes_person_duplicate"
    )


def test_t5_doubled_previous_home_refuses():
    walk, homes, previous = hand()
    assert (
        code(lambda: run(walk, homes, [*previous, previous[0]]))
        == "homes_person_duplicate"
    )


def test_t5_mover_without_the_home_before_refuses():
    walk, homes, previous = hand()
    assert (
        code(lambda: run(walk, homes, previous[:1])) == "homes_month_previous_missing"
    )


@pytest.mark.parametrize("person", [GAP, KIN, STAYER], ids=["gap", "kin", "stayer"])
def test_t5_home_before_for_a_person_who_is_no_mover_refuses(person):
    walk, homes, previous = hand()
    extra = PreviousHome(person, CELL_B, RESOLVED)
    assert (
        code(lambda: run(walk, homes, [*previous, extra]))
        == "homes_month_previous_unexpected"
    )


WRONG_HOMES = {
    "tuple": lambda home: (home.person_id, home.cell, home.status, home.housing_class),
    "mapping": lambda home: {"person_id": home.person_id, "cell": home.cell},
    "other_type": lambda home: PreviousHome(home.person_id, home.cell, home.status),
    "person_number": lambda home: replace(home, person_id=7),
    "cell_text": lambda home: replace(home, cell=str(CELL_A)),
    "cell_flag": lambda home: replace(home, cell=True),
    "cell_fraction": lambda home: replace(home, cell=1.5),
    "status_none": lambda home: replace(home, status=None),
    "class_number": lambda home: replace(home, housing_class=3),
}


@pytest.mark.parametrize("fault", sorted(WRONG_HOMES))
def test_t5_wrong_type_of_a_december_home_refuses(fault):
    walk, homes, previous = hand()
    wrong = [WRONG_HOMES[fault](homes[0]), *homes[1:]]
    assert code(lambda: run(walk, wrong, previous)) == "homes_month_type"


WRONG_PREVIOUS = {
    "tuple": lambda home: (home.person_id, home.cell, home.status),
    "other_type": lambda home: DecemberHome(
        home.person_id, home.cell, home.status, LABOUR
    ),
    "person_number": lambda home: replace(home, person_id=7),
    "cell_text": lambda home: replace(home, cell=str(CELL_B)),
    "cell_flag": lambda home: replace(home, cell=False),
    "status_number": lambda home: replace(home, status=0),
}


@pytest.mark.parametrize("fault", sorted(WRONG_PREVIOUS))
def test_t5_wrong_type_of_a_home_before_refuses(fault):
    walk, homes, previous = hand()
    wrong = [WRONG_PREVIOUS[fault](previous[0]), *previous[1:]]
    assert code(lambda: run(walk, homes, wrong)) == "homes_month_type"


@pytest.mark.parametrize("share", ["1.5", "-0.1", "SYN no share", "1/0", None, 1])
def test_t5_share_outside_its_form_refuses(share):
    walk, homes, previous = hand()
    assert code(lambda: run(walk, homes, previous, share)) == "homes_share_invalid"


def test_t5_printed_forms_and_refusals_carry_no_input():
    walk, homes, previous = hand()
    result = run(walk, homes, previous)
    assert repr(result.report) == str(result.report) == "HomesReport()"
    assert repr(result) == str(result) == "MonthlyHomes()"
    assert repr(homes[0]) == "DecemberHome()"
    assert repr(previous[0]) == "PreviousHome()"
    assert {repr(row) for row in result.rows(12)} == {"HomeRow()"}
    printed = "".join(
        f"{item!r}{item}"
        for item in (result, result.report, *homes, *previous, *result.rows(12))
    )
    inputs = [*MONTHS, str(CELL_A), str(CELL_B), E1, E5, FAMILY, LABOUR, RESOLVED]
    assert not any(value in printed for value in inputs)


@pytest.mark.parametrize("name", FORBIDDEN)
def test_t6_forbidden_field_in_a_handed_december_home_refuses(name):
    walk, homes, previous = hand()
    kind = make_dataclass(
        "CarryingHome",
        [(name, str, field(default="SYN invented"))],
        bases=(DecemberHome,),
        frozen=True,
    )
    first = homes[0]
    carrying = kind(first.person_id, first.cell, first.status, first.housing_class)
    assert isinstance(carrying, DecemberHome)
    assert (
        code(lambda: run(walk, [carrying, *homes[1:]], previous)) == "homes_month_type"
    )


@pytest.mark.parametrize("name", FORBIDDEN)
def test_t6_forbidden_field_in_a_handed_home_before_refuses(name):
    walk, homes, previous = hand()
    kind = make_dataclass(
        "CarryingBefore",
        [(name, str, field(default="SYN invented"))],
        bases=(PreviousHome,),
        frozen=True,
    )
    first = previous[0]
    carrying = kind(first.person_id, first.cell, first.status)
    assert isinstance(carrying, PreviousHome)
    assert (
        code(lambda: run(walk, homes, [carrying, *previous[1:]])) == "homes_month_type"
    )


def test_t6_types_of_this_piece_carry_only_their_named_fields():
    names = {kind: [item.name for item in fields(kind)] for kind in KINDS}
    assert names == {
        DecemberHome: ["person_id", "cell", "status", "housing_class"],
        PreviousHome: ["person_id", "cell", "status"],
        HomeRow: ["month", "person_id", "cell", "status", "housing_class"],
        HomesReport: [
            "rows_by_month",
            "movers",
            "stale",
            "coinciding",
            "unknown_class",
            "unresolved",
        ],
        MonthlyHomes: ["months", "homes", "previous", "stale", "report"],
    }
    assert not {name for kind in KINDS for name in names[kind]} & set(FORBIDDEN)


KINDS = (DecemberHome, PreviousHome, HomeRow, HomesReport, MonthlyHomes)


def test_t6_nothing_of_the_employment_rows_is_kept():
    walk, homes, previous = hand()
    result = run(walk, homes, previous)
    assert set(result.months) == set(MONTHS)
    for person, spans in result.months.items():
        assert all(type(edge) is int for span in spans for edge in span)
        assert {
            month for first, last in spans for month in range(first, last + 1)
        } == set(MONTHS[person])
    kept = f"{dict(result.months)!r}{sorted(result.stale)!r}"
    assert not any(employer in kept for employer in (E1, E2, E3, E4, E5, E6, E7, E8))


# Drawn walks: up to six invented persons, each with one to three spells that may
# overlap, lie apart or stay open, at up to three employers.
SPELLS = st.lists(
    st.tuples(
        st.integers(1, 24),
        st.integers(1, 24),
        st.sampled_from((E1, E2, E3)),
        st.booleans(),
    ),
    min_size=1,
    max_size=3,
)
CELLS = st.sampled_from((CELL_A, CELL_B, None))
PEOPLE = st.lists(
    st.tuples(SPELLS, st.sampled_from((FAMILY, LABOUR, UNKNOWN)), CELLS, CELLS),
    max_size=6,
)


def _status(cell: int | None) -> str:
    return UNRESOLVED if cell is None else RESOLVED


@pytest.mark.parametrize(
    "spans,pair",
    [
        (((E1, 1, 4), (E2, 5, 8), (E2, 9, None)), (E1, E2)),
        (((E1, 1, 4), (E2, 5, 8), (E1, 9, None)), (E2, E1)),
        (((E1, 1, 3), (E2, 6, 8), (E2, 12, None)), (E1, E2)),
        (((E1, 1, 3), (E2, 6, 8), (E1, 12, None)), (E2, E1)),
        (((E1, 1, 5), (E2, 5, 9), (E2, 9, None)), (E1, E2)),
        (((E1, 1, 5), (E2, 5, 9), (E1, 9, None)), (E2, E1)),
    ],
    ids=["abb", "aba", "abb_gap", "aba_gap", "abb_same_month", "aba_same_month"],
)
def test_the_pair_is_the_last_employer_and_the_nearest_other_one(spans, pair):
    walk = walk_of(*(spell(MOVER, *span) for span in spans))
    homes = [DecemberHome(MOVER, CELL_A, RESOLVED, LABOUR)]
    assert movers(walk, homes) == {MOVER: pair}


@settings(deadline=None)
@example(people=[], share="1", seed=SEED)
@given(
    people=PEOPLE,
    share=st.sampled_from(("0", "0.08", "0.5", "1")),
    seed=st.sampled_from((SEED, "SYN-another-seed")),
)
def test_drawn_walks_show_one_home_in_the_open_months_and_in_no_other(
    people, share, seed
):
    ids = IdentifierSequence("SYN-drawn-seed", "P")
    spells, homes, previous = [], [], []
    open_months: dict[str, set[int]] = {}
    shown: dict[str, tuple[int | None, str, str]] = {}
    before: dict[str, int | None] = {}
    pairs: dict[str, tuple[str, str]] = {}
    for spans, housing, cell, earlier in people:
        person = ids.next()
        open_months[person] = set()
        for one, other, employer, still_open in spans:
            first, last = min(one, other), max(one, other)
            spells.append(spell(person, employer, first, None if still_open else last))
            open_months[person].update(range(first, 25 if still_open else last + 1))
        homes.append(DecemberHome(person, cell, _status(cell), housing))
        shown[person] = (cell, _status(cell), housing)
        # A mover by the words of the decision, not by the walk of the module.
        if housing == LABOUR and len({employer for _, _, employer, _ in spans}) > 1:
            previous.append(PreviousHome(person, earlier, _status(earlier)))
            before[person] = earlier
            # Latest start, then latest end, then the name: found without sorting.
            dated = [
                (min(one, other), 24 if still_open else max(one, other), employer)
                for one, other, employer, still_open in spans
            ]
            last = max(dated)[2]
            pairs[person] = (max(d for d in dated if d[2] != last)[2], last)
    walk = walk_of(*spells)
    assert movers(walk, homes) == pairs
    result = run(walk, homes, previous, share, seed)
    # An independent decimal oracle; the producer uses exact rational arithmetic.
    count = int(
        (Decimal(len(before)) * Decimal(share)).to_integral_value(
            rounding=ROUND_HALF_EVEN
        )
    )
    assert result.stale <= set(before)
    assert len(result.stale) == count
    coinciding = sum(
        cell is not None and cell == shown[person][0] for person, cell in before.items()
    )
    for person in result.stale:
        shown[person] = (before[person], _status(before[person]), LABOUR)
    for month in range(1, 25):
        assert result.rows(month) == [
            HomeRow(month, person, *shown[person])
            for person in sorted(open_months)
            if month in open_months[person]
        ]
    report = result.report
    assert report.rows_by_month == tuple(
        sum(month in months for months in open_months.values())
        for month in range(1, 25)
    )
    assert (report.movers, report.stale) == (len(before), count)
    assert report.coinciding == coinciding
    assert report.unknown_class == sum(home[2] == UNKNOWN for home in shown.values())
    assert report.unresolved == sum(home[0] is None for home in shown.values())
