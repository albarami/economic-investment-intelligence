"""Three rules and the row markers walk their rows once, and answer as before.

The former bodies stand here as the reference: every comparison below is the
report of the old walk against the report of the rule itself, on invented rows.
"""

from collections.abc import Callable, Iterator

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.conformance import marker, rules_employment, rules_wages
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
Rule = Callable[[Tally, tuple[Row, ...], FeedDependencies], None]


class Walked(tuple[Row, ...]):
    """Rows that count how often somebody walks them."""

    walks = 0

    def __iter__(self) -> Iterator[Row]:
        self.walks += 1
        return super().__iter__()


class WalkedIds(frozenset[str]):
    """The establishments of one register month, counting their walks."""

    walks = 0

    def __iter__(self) -> Iterator[str]:
        self.walks += 1
        return super().__iter__()


class WalkedEntities(tuple[tuple[str, frozenset[str]], ...]):
    """The legal entities of one register month, counting their walks."""

    walks = 0

    def __iter__(self) -> Iterator[tuple[str, frozenset[str]]]:
        self.walks += 1
        return super().__iter__()


# ---- the reference: the bodies of the rules before they walked once ----


def _old_dates_and_duplicates(
    tally: Tally, rows: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    groups = rules_employment.establishment_groups(dependencies)
    for index, row in enumerate(rows):
        start = row.get("spell_start", "")
        end = row.get("spell_end", "")
        if end and start and end < start:
            tally.hit("DAT-32", "SPELL_REVERSED", "employment_spell", index)
        month = row.get("reference_month", "")
        person = normalise(row.get("person_id", ""))
        establishment = normalise(row.get("establishment_id", ""))
        if (month, establishment) not in groups and _old_needs_group(
            rows, person, month
        ):
            tally.once("DAT-04", "MISSING_REGISTER_SNAPSHOT")
        rules_employment._spell_window(tally, row, index)


def _old_needs_group(rows: tuple[Row, ...], person: str, month: str) -> bool:
    establishments = {
        normalise(row.get("establishment_id", ""))
        for row in rows
        if normalise(row.get("person_id", "")) == person
        and row.get("reference_month", "") == month
    }
    return len(establishments) > 1


def _old_register_month(
    tally: Tally, rows: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    if not rows:
        return
    if not dependencies.register_months:
        tally.once("DAT-30", "MISSING_REGISTER_SNAPSHOT")
        return
    by_month = {
        month.month: month.establishment_ids for month in dependencies.register_months
    }
    anywhere = set().union(*by_month.values()) if by_month else set()
    for index, row in enumerate(rows):
        month = row.get("reference_month", "")
        establishment = normalise(row.get("establishment_id", ""))
        known = {normalise(item) for item in by_month.get(month, frozenset())}
        anywhere_norm = {normalise(item) for item in anywhere}
        if establishment in known:
            continue
        if establishment in anywhere_norm:
            tally.hit("DAT-30", "WRONG_MONTH", "employment_spell", index)
        else:
            tally.hit("DAT-30", "ESTABLISHMENT_ABSENT", "employment_spell", index)


def _old_register(
    tally: Tally, files: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    if not files:
        return
    if not dependencies.register_months:
        tally.once("DAT-46", "MISSING_REGISTER_SNAPSHOT")
        return
    by_month = {item.month: item for item in dependencies.register_months}
    anywhere: dict[str, str] = {}
    for item in dependencies.register_months:
        for establishment_id in item.establishment_ids:
            anywhere.setdefault(normalise(establishment_id), item.month)
        for legal_entity, _members in item.legal_entity_establishments:
            anywhere.setdefault(normalise(legal_entity), item.month)
    for index, row in enumerate(files):
        salary_month = row.get("salary_month", "")
        employer = normalise(row.get("employer_establishment_id", ""))
        snapshot = by_month.get(salary_month)
        if snapshot is None:
            if employer in anywhere:
                tally.hit("DAT-46", "WRONG_MONTH", "salary_file", index)
            else:
                tally.hit("DAT-46", "ESTABLISHMENT_ABSENT", "salary_file", index)
            continue
        members = {
            normalise(legal_entity): establishments
            for legal_entity, establishments in snapshot.legal_entity_establishments
        }
        known_establishments = {
            normalise(establishment_id)
            for establishment_id in snapshot.establishment_ids
        }
        if employer in members:
            if len(members[employer]) != 1:
                tally.hit("DAT-01", "AMBIGUOUS_REGISTRATION", "salary_file", index)
            continue
        if employer not in known_establishments:
            if employer in anywhere:
                tally.hit("DAT-46", "WRONG_MONTH", "salary_file", index)
            else:
                tally.hit("DAT-46", "ESTABLISHMENT_ABSENT", "salary_file", index)


def _old_csv_marker(rows: tuple[Row, ...]) -> dict[str, str]:
    found: dict[str, str] = {}
    for key in marker.MARKER_KEYS:
        values = {row[key] for row in rows if key in row}
        if len(values) == 1 and all(key in row for row in rows):
            value = next(iter(values))
            if marker._formed(key, value):
                found[key] = value
    return found


# ---- invented values: few of each, so that rows meet ----

PERSONS = ("SYN-P-XZAAAAAA", "syn-p-xzaaaaaa", " SYN-P-XZAAAAAB", "SYN-P-XZAAAAAB", "")
SHOPS = ("SYN-E-QAAAAA", "syn-e-qaaaaa ", "SYN-E-QAAAAB", "SYN-E-QAAAAC", "")
ENTITIES = ("SYN-L-QAAAAA", "syn-l-qaaaaa", "SYN-L-QAAAAB")
MONTHS = ("2026-01", "2026-02", "2026-03", "", "2026-13")
DAYS = ("", "2026-01-01", "2026-01-31", "2026-02-15", "2026-04-01", "invented")


def _row(fields: dict[str, tuple[str, ...]]) -> st.SearchStrategy[Row]:
    """A row of the named columns, each present or absent."""
    return st.fixed_dictionaries(
        {}, optional={name: st.sampled_from(values) for name, values in fields.items()}
    )


SPELLS = st.lists(
    _row(
        {
            "person_id": PERSONS,
            "establishment_id": SHOPS,
            "reference_month": MONTHS,
            "spell_start": DAYS,
            "spell_end": DAYS,
        }
    ),
    max_size=8,
).map(tuple)
PAY_FILES = st.lists(
    _row(
        {
            "salary_month": MONTHS,
            "employer_establishment_id": SHOPS + ENTITIES,
        }
    ),
    max_size=8,
).map(tuple)
REGISTER_MONTHS = st.lists(
    st.builds(
        RegisterMonth,
        month=st.sampled_from(MONTHS[:3]),
        establishment_ids=st.frozensets(st.sampled_from(SHOPS)),
        legal_entity_establishments=st.lists(
            st.tuples(
                st.sampled_from(ENTITIES + SHOPS[:2]),
                st.frozensets(st.sampled_from(SHOPS), max_size=2),
            ),
            max_size=3,
        ).map(tuple),
        linked_groups=st.frozensets(
            st.frozensets(st.sampled_from(SHOPS), min_size=1, max_size=3), max_size=2
        ),
    ),
    max_size=4,
).map(lambda months: FeedDependencies(register_months=tuple(months)))


def _said(
    rule: Rule, rows: tuple[Row, ...], dependencies: FeedDependencies
) -> tuple[list[Entry], set[tuple[str, int]]]:
    tally = Tally()
    rule(tally, rows, dependencies)
    return tally.entries(), tally.quarantine


def _spell(person: str, shop: str, month: str, start: str = "", end: str = "") -> Row:
    return {
        "person_id": person,
        "establishment_id": shop,
        "reference_month": month,
        "spell_start": start,
        "spell_end": end,
    }


def _pay_file(month: str, employer: str) -> Row:
    return {"salary_month": month, "employer_establishment_id": employer}


def _months(*months: RegisterMonth) -> FeedDependencies:
    return FeedDependencies(register_months=months)


A, B, C = SHOPS[0], SHOPS[2], SHOPS[3]
P = PERSONS[0]
TWO_MONTHS = (_spell(P, A, "2026-01"), _spell(P, B, "2026-02"))
SAME_SHOP_TWICE = (_spell(P, A, "2026-01"), _spell(P, SHOPS[1], "2026-01"))
REVERSED_THEN_TWO_SHOPS = (
    _spell(PERSONS[2], C, "2026-01", "2026-01-31", "2026-01-01"),
    _spell(P, A, "2026-01"),
    _spell(P, B, "2026-01", "2026-04-01"),
)
ONE_NAME_TWICE = _months(
    RegisterMonth("2026-01", frozenset({A}), ((ENTITIES[0], frozenset({A, B})),)),
    RegisterMonth("2026-01", frozenset({B}), ((ENTITIES[0], frozenset({B})),)),
)
ONE_ENTITY_TWICE = _months(
    RegisterMonth(
        "2026-01",
        frozenset({A}),
        ((ENTITIES[0], frozenset({A, B})), (ENTITIES[1], frozenset({A}))),
    )
)

# ---- T1 and T2: the walks ----


def test_needs_group_walks_the_rows_once() -> None:
    rows = Walked(
        _spell(PERSONS[index % 2], SHOPS[index % 3], "2026-01") for index in range(40)
    )
    tally = Tally()
    rules_employment._dates_and_duplicates(tally, rows, FeedDependencies())
    assert tally.entries() == [
        Entry("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse")
    ]
    assert rows.walks <= 2


@pytest.mark.parametrize("count", [4, 40])
def test_the_sets_of_a_register_month_are_built_once_for_employment(count: int) -> None:
    month = WalkedIds({A, B})
    rows = tuple(_spell(P, SHOPS[index % 4], "2026-01") for index in range(count))
    tally = Tally()
    rules_employment._register_month(
        tally, rows, _months(RegisterMonth("2026-01", month))
    )
    assert [entry.reason for entry in tally.entries()] == ["ESTABLISHMENT_ABSENT"]
    assert month.walks <= 2


@pytest.mark.parametrize("count", [5, 40])
def test_the_sets_of_a_register_month_are_built_once_for_wages(count: int) -> None:
    month = WalkedIds({A, B})
    entities = WalkedEntities(((ENTITIES[0], frozenset({A})),))
    files = tuple(_pay_file("2026-01", SHOPS[index % 4]) for index in range(count))
    tally = Tally()
    rules_wages._register(
        tally, files, _months(RegisterMonth("2026-01", month, entities))
    )
    assert [entry.reason for entry in tally.entries()] == ["ESTABLISHMENT_ABSENT"]
    assert month.walks <= 2
    assert entities.walks <= 2


# ---- T3: the same answer as before ----


@settings(max_examples=600, deadline=None)
@given(rows=SPELLS, dependencies=REGISTER_MONTHS)
@example(rows=TWO_MONTHS, dependencies=FeedDependencies())
@example(rows=SAME_SHOP_TWICE, dependencies=FeedDependencies())
@example(rows=REVERSED_THEN_TWO_SHOPS, dependencies=FeedDependencies())
@example(
    rows=REVERSED_THEN_TWO_SHOPS,
    dependencies=_months(RegisterMonth("2026-01", frozenset({A}))),
)
def test_dates_and_duplicates_answer_as_before(
    rows: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    assert _said(rules_employment._dates_and_duplicates, rows, dependencies) == _said(
        _old_dates_and_duplicates, rows, dependencies
    )


def test_the_reason_stands_at_its_row_between_the_two_others() -> None:
    entries, marks = _said(
        rules_employment._dates_and_duplicates,
        REVERSED_THEN_TWO_SHOPS,
        FeedDependencies(),
    )
    assert entries == [
        Entry("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        Entry("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        Entry("DAT-32", "SPELL_OUTSIDE_MONTH", 1, "refuse"),
    ]
    assert marks == {("employment_spell", 0), ("employment_spell", 2)}


@pytest.mark.parametrize("rows", [TWO_MONTHS, SAME_SHOP_TWICE])
def test_one_establishment_in_a_month_needs_no_group(rows: tuple[Row, ...]) -> None:
    assert _said(rules_employment._dates_and_duplicates, rows, FeedDependencies()) == (
        [],
        set(),
    )


@settings(max_examples=600, deadline=None)
@given(rows=SPELLS, dependencies=REGISTER_MONTHS)
@example(
    rows=(_spell(P, A, "2026-01"), _spell(P, B, "2026-01")), dependencies=ONE_NAME_TWICE
)
def test_register_month_answers_as_before(
    rows: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    assert _said(rules_employment._register_month, rows, dependencies) == _said(
        _old_register_month, rows, dependencies
    )


@settings(max_examples=600, deadline=None)
@given(files=PAY_FILES, dependencies=REGISTER_MONTHS)
@example(
    files=(
        _pay_file("2026-01", A),
        _pay_file("2026-01", B),
        _pay_file("2026-01", ENTITIES[0]),
    ),
    dependencies=ONE_NAME_TWICE,
)
@example(files=(_pay_file("2026-01", ENTITIES[0]),), dependencies=ONE_ENTITY_TWICE)
def test_register_of_wages_answers_as_before(
    files: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    assert _said(rules_wages._register, files, dependencies) == _said(
        _old_register, files, dependencies
    )


def test_of_two_register_months_with_one_name_the_later_wins() -> None:
    spells = (_spell(P, A, "2026-01"), _spell(P, B, "2026-01"))
    entries, marks = _said(rules_employment._register_month, spells, ONE_NAME_TWICE)
    assert entries == [Entry("DAT-30", "ESTABLISHMENT_ABSENT", 1, "refuse")]
    assert marks == {("employment_spell", 0)}
    files = (_pay_file("2026-01", A), _pay_file("2026-01", ENTITIES[0]))
    entries, marks = _said(rules_wages._register, files, ONE_NAME_TWICE)
    assert entries == [Entry("DAT-46", "WRONG_MONTH", 1, "refuse")]
    assert marks == {("salary_file", 0)}


def test_of_two_spellings_of_one_legal_entity_the_later_wins() -> None:
    files = (_pay_file("2026-01", ENTITIES[0]),)
    assert _said(rules_wages._register, files, ONE_ENTITY_TWICE) == ([], set())


# ---- T4: the markers of the rows ----

MARKS = {"origin": "synthetic", "generator_name": "worldgen", "generator_version": "va"}
MARKER_VALUES = {
    "origin": ("synthetic", "simulated", "invented", "", " "),
    "generator_name": ("worldgen", "mobility", "another", ""),
    "generator_version": ("va", "vb", "v1", ""),
    "person_id": PERSONS,
}
MARKED_ROWS = st.lists(_row(MARKER_VALUES), max_size=6).map(tuple)


@settings(max_examples=600, deadline=None)
@given(rows=MARKED_ROWS)
@example(rows=())
@example(rows=({"person_id": P}, {"person_id": P}))
@example(rows=(MARKS, MARKS, {**MARKS, "origin": "simulated"}))
@example(rows=({**MARKS, "generator_version": "v1"},) * 2)
@example(rows=(MARKS, {"generator_name": "worldgen", "generator_version": "va"}))
def test_the_markers_of_the_rows_answer_as_before(rows: tuple[Row, ...]) -> None:
    assert marker._csv_marker(rows) == _old_csv_marker(rows)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ((), {}),
        (({"person_id": P},), {}),
        ((MARKS, MARKS), MARKS),
        (
            (MARKS, {**MARKS, "origin": "simulated"}),
            {"generator_name": "worldgen", "generator_version": "va"},
        ),
        (
            (MARKS, MARKS, {**MARKS, "generator_name": "mobility"}),
            {"origin": "synthetic", "generator_version": "va"},
        ),
        (({"origin": "synthetic"}, MARKS), {"origin": "synthetic"}),
        ((MARKS, {"origin": "synthetic"}), {"origin": "synthetic"}),
        (
            ({**MARKS, "generator_version": "v1"},),
            {"origin": "synthetic", "generator_name": "worldgen"},
        ),
        (
            ({**MARKS, "origin": "invented"},),
            {"generator_name": "worldgen", "generator_version": "va"},
        ),
    ],
)
def test_only_a_uniform_well_formed_column_speaks(
    rows: tuple[Row, ...], expected: dict[str, str]
) -> None:
    assert marker._csv_marker(rows) == expected
    assert list(marker._csv_marker(rows)) == [
        key for key in marker.MARKER_KEYS if key in expected
    ]


def test_the_markers_of_the_rows_are_read_in_one_walk() -> None:
    rows = Walked(dict(MARKS) for _ in range(20))
    assert marker._csv_marker(rows) == MARKS
    assert rows.walks == 1
