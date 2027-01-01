"""S4-T02 (SYN-15, DAT-12): the persons and groups that the generator numbers.

The December stock numbers its workers and the walk through the months numbers
those who come later. Each number in each file that they, the homes and the pay
write has the pinned form, and none is a number of the register: of a company, an
establishment or a legal entity. The register and the walk are invented. Its
column of groups is there and empty, as document 03 section 6.1 requires of the
register program. The generator's own group sequence is checked separately.
The test of every person of the window turns red when this window gets a group.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest
from custodian.tests.conformance.builders import ESTABLISHMENT, PERSON
from custodian.tests.conformance.feed_builders import (
    catalogue,
    legal_entity,
    register_feed,
    registers,
)
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from custodian.tests.worldgen.test_month_spells import world
from custodian.tests.worldgen.test_window_linkage import (
    Window,
    generate,
    invented_walk,
)

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.identifiers import classify
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.stock import build_december_stock

# SYN, the kind and eight signs, without the four letters that read as a digit or
# as another letter. Written here, so that a change of the program is seen.
FORM = re.compile(r"SYN-P-[0-9A-HJKMNP-TV-Z]{8}")
GROUP_FORM = re.compile(r"SYN-G-[0-9A-HJKMNP-TV-Z]{6}")
OF_THE_REGISTER = (
    "registration_number",
    "establishment_id",
    "legal_entity_id",
    "group_id",
)
TWO_LETTERS = re.compile(r"[A-Z].*[A-Z]")
LONG_RUN = re.compile(r"\d{5}")


@pytest.mark.parametrize("seed", ["SYN-group-alpha", "SYN-group-beta"])
def test_the_group_sequence_has_the_pinned_form(seed: str) -> None:
    sequence = IdentifierSequence(seed, "G")
    values = [sequence.next() for _ in range(1000)]
    assert len(set(values)) == 1000
    assert [value for value in values if GROUP_FORM.fullmatch(value) is None] == []
    assert [body for body in bodies(set(values)) if not TWO_LETTERS.search(body)] == []
    assert [body for body in bodies(set(values)) if LONG_RUN.search(body)] == []


def test_a_register_group_passes_and_a_person_in_its_place_is_refused(
    tmp_path: Path,
) -> None:
    main, centre = registers(tmp_path)
    cells = catalogue(tmp_path)
    group = IdentifierSequence("SYN-group-register", "G").next()
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth(
                "2026-01",
                establishment_ids=frozenset({ESTABLISHMENT}),
                linked_groups=frozenset({frozenset({ESTABLISHMENT})}),
            ),
        )
    )
    for folder, value in (("group", group), ("person", PERSON)):
        bundle = register_feed(
            tmp_path / folder, legal_rows=[legal_entity(group_id=value)]
        )
        report = check_feed(
            bundle, "business_register.v1", main, centre, cells, dependencies
        )
        if folder == "group":
            assert report.verdict == "pass", report.text()
        else:
            assert report.verdict == "refuse"
            assert "IDENTIFIER_KIND" in {entry.reason for entry in report.entries}


@pytest.mark.parametrize("value", ["P-K7Q2M9XD", "SYN-P-K7Q2M9XD-extra"])
def test_a_person_without_the_start_or_with_a_fourth_part_is_refused(
    value: str,
) -> None:
    assert classify("P", PERSON) is None
    assert classify("P", value) == "IDENTIFIER_KIND"


def column(root: Path, name: str) -> dict[str, set[str]]:
    """The values of a column in each table below a folder that has it."""
    found = {}
    for path in sorted(root.rglob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if name in (reader.fieldnames or ()):
                found[str(path.relative_to(root))] = {row[name] for row in reader}
    return found


def bodies(values: set[str]) -> set[str]:
    return {value.rsplit("-", 1)[-1] for value in values if value}


def judge(persons: set[str], register: set[str]) -> None:
    assert persons
    assert register
    assert [value for value in persons if FORM.fullmatch(value) is None] == []
    assert [body for body in bodies(persons) if not TWO_LETTERS.search(body)] == []
    assert [body for body in bodies(persons) if LONG_RUN.search(body)] == []
    assert persons & register == set()
    assert bodies(persons) & bodies(register) == set()


@pytest.mark.parametrize(
    "bad",
    [
        "SYN-P-1234A567",  # one letter
        "SYN-P-12345ABC",  # five digits in a row
        "SYN-P-1234ABC",  # seven signs
        "SYN-P-1234ABCI",  # a letter that reads as a digit
        "SYN-E-1234ABCD",  # another kind
        "SYN-P-1234REGS",  # the body of a number of the register
    ],
)
def test_the_rules_of_the_form_are_held_here(bad: str) -> None:
    judge({"SYN-P-1234ABCD"}, {"SYN-E-1234REGS"})
    with pytest.raises(AssertionError):
        judge({"SYN-P-1234ABCD", bad}, {"SYN-E-1234REGS"})


@pytest.fixture(scope="module")
def window(tmp_path_factory) -> Window:
    return generate(tmp_path_factory.mktemp("persons"), *invented_walk())


def test_the_workers_of_december_have_the_pinned_form(tmp_path: Path) -> None:
    inputs = stock_inputs(tmp_path)
    made = tmp_path / "december"
    stock = build_december_stock(
        *inputs,
        seed="SYN-seed",
        destination=made,
        input_record=stock_record(inputs[1]),
    ).stock
    written = column(made, "person_id")
    persons = {row["person_id"] for row in stock}
    assert len(persons) == len(stock)
    assert written and all(values == persons for values in written.values())
    register = {row.key for row in inputs[0].rows}
    for name in ("registration_number", "establishment_id"):
        register |= {row[name] for row in stock}
    judge(persons, register)


def test_every_person_of_the_window_has_the_pinned_form(window: Window) -> None:
    written = {
        name: values
        for part in ("feed", "homes", "pay")
        for name, values in column(window.root / part, "person_id").items()
    }
    assert sorted(written) == [
        "employment_spell.csv",
        "residence.csv",
        "salary_record.csv",
    ]
    register: set[str] = set()
    for name in OF_THE_REGISTER:
        found = column(window.root, name)
        assert found, name
        for values in found.values():
            register |= values
    groups = column(window.root / "register", "group_id")
    assert groups
    assert set().union(*groups.values()) == {""}
    for values in written.values():
        judge(values, register - {""})


def test_who_comes_later_gets_a_new_number() -> None:
    """The persons of December are the ones that were handed to the walk."""
    handed, _companies = world(240)
    december = {row["person_id"] for row in handed.stock}
    walk, _companies = invented_walk()
    still_there = {s.row["person_id"] for s in walk.spells if s.last is None}
    assert len(december) == 240
    assert still_there == december
    later = {spell.row["person_id"] for spell in walk.spells} - december
    assert later
    judge(later, december)
