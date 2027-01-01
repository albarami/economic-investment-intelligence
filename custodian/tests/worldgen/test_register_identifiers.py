"""S4-T02 (DAT-12): the numbers of companies that the register program makes.

Every month of an invented run carries the number of each establishment and legal
entity in the pinned form, beside the register's own number of the company. The
column of groups is there and stays empty, because the register shows no group
(decision 0023 item 12). The persons have a test of their own, and
test_person_identifiers.py says where.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from pathlib import Path

import pytest
from custodian.tests.worldgen.test_invented_run import ready, world

from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.invented_run import InventedInputs, InventedRun
from eii_custodian.worldgen.wages.feed import WINDOW

__all__ = ["ready", "world"]

# Written here and not taken from the program, so that a change of it is seen.
BODY = r"(?=.*[A-Z].*[A-Z])(?!.*[0-9]{5})[0-9A-HJKMNP-TV-Z]{6}"
FORMS = {
    "establishment_id": re.compile("SYN-E-" + BODY),
    "legal_entity_id": re.compile("SYN-L-" + BODY),
}
KINDS = {"establishment_id": "E", "legal_entity_id": "L"}
TABLES = {"establishment_id": "establishment", "legal_entity_id": "legal_entity"}


def rows(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / f"{name}.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def months(table: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    found: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in table:
        found[row["as_of_date"][:7]].append(row)
    return found


@pytest.mark.parametrize(
    ("column", "bad"),
    [
        ("establishment_id", "SYN-E-12345A"),  # one letter and five digits
        ("establishment_id", "SYN-E-1234A5"),  # one letter
        ("establishment_id", "SYN-E-A12345"),  # five digits in a row
        ("establishment_id", "SYN-E-7F3K2"),  # five signs
        ("establishment_id", "SYN-E-7F3K2QA"),  # seven signs
        ("establishment_id", "SYN-E-7F3K2U"),  # a letter that is not used
        ("establishment_id", "SYN-L-Q4W8NB"),  # the other kind
        ("legal_entity_id", "SYN-E-7F3K2Q"),  # the other kind
        ("legal_entity_id", "SYN-L-q4w8nb"),  # small letters
    ],
)
def test_the_forms_held_here_refuse(column: str, bad: str) -> None:
    good = {"establishment_id": "SYN-E-7F3K2Q", "legal_entity_id": "SYN-L-Q4W8NB"}
    assert FORMS[column].fullmatch(good[column])
    assert FORMS[column].fullmatch(bad) is None


@pytest.mark.parametrize("column", sorted(FORMS))
@pytest.mark.parametrize("seed", ["SYN-417", "SYN-418"])
def test_a_long_row_of_numbers_keeps_the_form(seed: str, column: str) -> None:
    """A few dozen companies do not show a rare run of digits. This many do."""
    sequence = IdentifierSequence(seed, KINDS[column])
    numbers = [sequence.next() for _ in range(20_000)]
    assert [n for n in numbers if FORMS[column].fullmatch(n) is None] == []
    assert len(set(numbers)) == len(numbers)


@pytest.mark.parametrize("column", sorted(FORMS))
def test_each_month_of_the_register_has_the_pinned_forms(
    world: InventedRun, column: str
) -> None:
    table = months(rows(world.feeds["business_register.v1"], TABLES[column]))
    assert set(table) == set(WINDOW)
    for written in table.values():
        numbers = [row[column] for row in written]
        assert len(numbers) > 1
        assert [n for n in numbers if FORMS[column].fullmatch(n) is None] == []
        assert len(set(numbers)) == len(numbers)


def test_a_number_stands_beside_the_one_of_the_register(
    world: InventedRun, ready: InventedInputs
) -> None:
    """One company keeps one number of each kind through all months, and no
    number made here is, or holds, the number that the register has for it."""
    known = {row.key for row in ready.registers.rows}
    pairs: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for row in rows(world.feeds["business_register.v1"], "establishment"):
        pairs[row["registration_number"]].add(
            (row["establishment_id"], row["legal_entity_id"])
        )
    assert pairs
    assert set(pairs) <= known
    assert {len(found) for found in pairs.values()} == {1}
    made = [number for found in pairs.values() for pair in found for number in pair]
    assert len(set(made)) == len(made)
    assert not {number.rsplit("-", 1)[-1] for number in made} & known


def test_the_register_shows_no_group_in_any_month(world: InventedRun) -> None:
    table = rows(world.feeds["business_register.v1"], "legal_entity")
    assert set(months(table)) == set(WINDOW)
    assert all("group_id" in row for row in table)
    assert {row["group_id"] for row in table} == {""}
