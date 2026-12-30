"""S4-T02 (SYN-15, DAT-12): the persons that the generators number.

The December stock numbers its workers and the walk through the months numbers
those who come later. Each number in each file that they, the homes and the pay
write has the pinned form, and none is a number of the register: of a company, an
establishment or a legal entity. The register and the walk are invented.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest
from custodian.tests.test_worldgen_stock import stock_inputs
from custodian.tests.worldgen.test_month_spells import SEED
from custodian.tests.worldgen.test_window_linkage import (
    Window,
    generate,
    invented_walk,
)

from eii_custodian.conformance.identifiers import classify
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.stock import build_december_stock

# SYN, the kind and eight signs, without the four letters that read as a digit or
# as another letter. Written here, so that a change of the program is seen.
FORM = re.compile(r"SYN-P-[0-9A-HJKMNP-TV-Z]{8}")
OF_THE_REGISTER = ("registration_number", "establishment_id", "legal_entity_id")
LONG_RUN = re.compile(r"\d{5}")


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
    assert [value for value in persons if classify("P", value) is not None] == []
    assert [value for value in persons if LONG_RUN.search(value)] == []
    assert persons & register == set()
    assert bodies(persons) & bodies(register) == set()


@pytest.fixture(scope="module")
def window(tmp_path_factory) -> Window:
    return generate(tmp_path_factory.mktemp("persons"), *invented_walk())


def test_the_workers_of_december_have_the_pinned_form(tmp_path: Path) -> None:
    inputs = stock_inputs(tmp_path)
    made = tmp_path / "december"
    stock = build_december_stock(*inputs, seed="SYN-seed", destination=made).stock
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
        for values in column(window.root, name).values():
            register |= values
    for values in written.values():
        judge(values, register - {""})


def test_who_comes_later_gets_a_new_number(window: Window) -> None:
    december = {
        spell.row["person_id"] for spell in window.walk.spells if spell.last is None
    }
    everyone = {spell.row["person_id"] for spell in window.walk.spells}
    later = everyone - december
    assert later
    sequence = IdentifierSequence(SEED, "P")
    first = {sequence.next() for _ in range(240)}
    assert december == first
    assert later & first == set()
    judge(later, first)
