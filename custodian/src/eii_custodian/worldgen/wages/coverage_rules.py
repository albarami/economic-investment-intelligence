"""Reviewed coverage answers from a twice-read list; never a keyword guess.

Casual, domestic and employer's-family status is not modelled in the generated
jobs: no row holds it and no share of it is drawn. That is a known limit and
no answer about a person.
"""

from __future__ import annotations

import csv
import hashlib
import io
import string
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from eii_custodian.publicdata.frame.crosswalk import _record_lines
from eii_custodian.publicdata.review.activity_names import (
    _MAKER,
    NamesError,
    _require_date,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import SpellWalk
from eii_custodian.worldgen.intake import at_door, exact
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.register.reader import RegisterCompany, RegisterInputs
from eii_custodian.worldgen.register.words import fold_word
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, own_entries, own_rows

COLUMNS = (
    "kind",
    "name",
    "answer",
    "reason",
    "source_id",
    "written_by_maker",
    "read_by_maker",
    "read_on",
)
REASONS = (
    "government",
    "oil_and_derivatives",
    "armed_forces_and_police",
    "financial_centre",
    "casual",
    "domestic",
    "employers_family",
    "agriculture_and_shepherding",
)
REFUSALS = (
    "coverage_rules_hash",
    "coverage_rules_file",
    "coverage_rules_header",
    "coverage_rules_cells",
    "coverage_rules_invisible",
    "coverage_rules_kind",
    "coverage_rules_name",
    "coverage_rules_section",
    "coverage_rules_answer",
    "coverage_rules_reason",
    "coverage_rules_source",
    "coverage_rules_writer",
    "coverage_rules_reader",
    "coverage_rules_same_maker",
    "coverage_rules_date",
    "coverage_rules_duplicate",
    "coverage_rules_sections",
    "coverage_rules_list",
    "coverage_rules_unresolved",
    "coverage_rules_centre",
    "coverage_rules_mapping",
    "coverage_rules_walk",
    "coverage_rules_registers",
    "coverage_rules_identifiers",
)
_SECTION_ANSWERS = frozenset({"included", "excluded", "mixed"})
_TEXT_ANSWERS = frozenset({"included", "excluded", "unresolved"})
_KINDS = frozenset({"section", "text"})
_CENTRE = "fc_register"


@dataclass(frozen=True, repr=False)
class CoverageRule:
    """One reviewed row of the coverage list."""

    kind: str
    name: str
    answer: str
    reason: str
    source_id: str
    written_by_maker: str
    read_by_maker: str
    read_on: str


@dataclass(frozen=True, repr=False)
class CoverageRules:
    """The reviewed section answers and the reviewed activity texts."""

    sections: Mapping[str, CoverageRule]
    texts: Mapping[str, CoverageRule]


def read_coverage_rules(
    path: Path, expected_sha256: str, isic: IsicReference
) -> CoverageRules:
    """Read the reviewed list once, after its expected sum matches."""
    body = _body(path, expected_sha256)
    letters = at_door(
        lambda: frozenset(own_rows(exact(isic, IsicReference).sections, _letter)),
        "coverage_rules_sections",
    )
    return _assemble(_rows(body, letters), letters)


def coverage_policy(
    rules: CoverageRules,
    registers: RegisterInputs,
    identifiers: Mapping[str, tuple[str, str]],
    walk: SpellWalk,
) -> CoveragePolicy:
    """Judge each company that holds a spell; persons stay unmarked."""
    sections, texts = _handed_rules(rules)
    companies = _companies(registers, identifiers)
    held, people = _held(walk)
    employer_excluded: dict[str, bool] = {}
    activity_excluded = {
        letter: row.answer == "excluded" for letter, row in sections.items()
    }
    for establishment in held:
        company = companies.get(establishment)
        if company is None:
            raise WorldRefusal("coverage_rules_mapping")
        if company.source == _CENTRE:
            raise WorldRefusal("coverage_rules_centre")
        employer_excluded[establishment] = _company_answer(sections, texts, company)
    return CoveragePolicy(
        True,
        activity_excluded,
        dict.fromkeys(people, False),
        employer_excluded,
    )


def policy_for(
    rules: CoverageRules,
    registers: RegisterInputs,
    identifiers: Mapping[str, tuple[str, str]],
) -> Callable[[SpellWalk], CoveragePolicy]:
    """The function that StepInputs.policy takes: a walk in, a policy out."""

    def answer(walk: SpellWalk) -> CoveragePolicy:
        return coverage_policy(rules, registers, identifiers, walk)

    return answer


def _body(path: Path, expected_sha256: str) -> bytes:
    body = at_door(lambda: exact(path.read_bytes(), bytes), "coverage_rules_file")
    if type(expected_sha256) is not str or hashlib.sha256(body).hexdigest() != (
        expected_sha256
    ):
        raise WorldRefusal("coverage_rules_hash")
    return body


def _rows(body: bytes, letters: frozenset[str]) -> tuple[CoverageRule, ...]:
    try:
        decoded = body.decode("utf-8")
    except UnicodeError:
        decoded = None
    if decoded is None:
        raise WorldRefusal("coverage_rules_file")
    header: tuple[str, ...] | None = None
    raw_rows: list[list[str]] | None = None
    try:
        reader = csv.reader(_record_lines(io.StringIO(decoded)), strict=True)
        header = tuple(next(reader, ()))
        raw_rows = list(reader)
    except csv.Error:
        raw_rows = None
    if header is None or raw_rows is None:
        raise WorldRefusal("coverage_rules_file")
    if header != COLUMNS:
        raise WorldRefusal("coverage_rules_header")
    return tuple(_row(raw, letters) for raw in raw_rows)


def _row(raw: list[str], letters: frozenset[str]) -> CoverageRule:
    if len(raw) != len(COLUMNS):
        raise WorldRefusal("coverage_rules_cells")
    row = CoverageRule(*raw)
    _require_reviewed(row, letters)
    return row


def _require_reviewed(row: CoverageRule, letters: frozenset[str]) -> None:
    """Every field of one row, for a row of the file and for a handed one."""
    if any(
        unicodedata.category(char).startswith(("C", "Z"))
        and char not in (" ", "\u00a0")
        for name in COLUMNS
        for char in getattr(row, name)
    ):
        raise WorldRefusal("coverage_rules_invisible")
    if row.kind not in _KINDS:
        raise WorldRefusal("coverage_rules_kind")
    if not row.name.strip():
        raise WorldRefusal("coverage_rules_name")
    if row.kind == "section":
        _section_row(row, letters)
    else:
        _text_row(row)
    if not row.source_id.strip():
        raise WorldRefusal("coverage_rules_source")
    if _MAKER.fullmatch(row.written_by_maker) is None:
        raise WorldRefusal("coverage_rules_writer")
    if _MAKER.fullmatch(row.read_by_maker) is None:
        raise WorldRefusal("coverage_rules_reader")
    if row.written_by_maker.casefold() == row.read_by_maker.casefold():
        raise WorldRefusal("coverage_rules_same_maker")
    dated = True
    try:
        _require_date(row.read_on)
    except NamesError:
        dated = False
    if not dated:
        raise WorldRefusal("coverage_rules_date")


def _section_row(row: CoverageRule, letters: frozenset[str]) -> None:
    if row.answer not in _SECTION_ANSWERS:
        raise WorldRefusal("coverage_rules_answer")
    if row.name not in letters:
        raise WorldRefusal("coverage_rules_section")
    _reason(row)


def _text_row(row: CoverageRule) -> None:
    if row.answer not in _TEXT_ANSWERS:
        raise WorldRefusal("coverage_rules_answer")
    _reason(row)


def _reason(row: CoverageRule) -> None:
    if row.answer == "excluded":
        if row.reason not in REASONS:
            raise WorldRefusal("coverage_rules_reason")
        return
    if row.reason:
        raise WorldRefusal("coverage_rules_reason")


def _assemble(rows: tuple[CoverageRule, ...], letters: frozenset[str]) -> CoverageRules:
    sections: dict[str, CoverageRule] = {}
    texts: dict[str, CoverageRule] = {}
    for row in rows:
        if row.kind == "section":
            if row.name in sections:
                raise WorldRefusal("coverage_rules_duplicate")
            sections[row.name] = row
            continue
        folded = fold_word(row.name)
        if folded in texts:
            raise WorldRefusal("coverage_rules_duplicate")
        texts[folded] = row
    if set(sections) != letters:
        raise WorldRefusal("coverage_rules_sections")
    return CoverageRules(sections, texts)


def _letter(value: object) -> str:
    """One section of the reference: exactly one capital letter."""
    letter = exact(value, str)
    if len(letter) != 1 or not "A" <= letter <= "Z":
        raise ValueError
    return letter


def _handed_rules(
    rules: CoverageRules,
) -> tuple[dict[str, CoverageRule], dict[str, CoverageRule]]:
    """The handed answers as plain values, each under the name that it was given for."""
    sections, texts = at_door(
        lambda: (
            own_entries(rules.sections, _plain_rule),
            own_entries(rules.texts, _plain_rule),
        ),
        "coverage_rules_list",
    )
    for kind, handed in (("section", sections), ("text", texts)):
        for key, row in handed.items():
            _require_reviewed(row, frozenset(string.ascii_uppercase))
            name = row.name if kind == "section" else fold_word(row.name)
            if row.kind != kind or key != name:
                raise WorldRefusal("coverage_rules_unresolved")
    return sections, texts


def _plain_rule(handed: CoverageRule) -> CoverageRule:
    row = exact(handed, CoverageRule)
    return CoverageRule(*(exact(getattr(row, name), str) for name in COLUMNS))


def _register_row(handed: RegisterCompany) -> RegisterCompany:
    """A record of its own, whose two names are plain text: the handed one may change."""
    row = exact(handed, RegisterCompany)
    return replace(row, source=exact(row.source, str), key=exact(row.key, str))


def _companies(
    registers: RegisterInputs, identifiers: Mapping[str, tuple[str, str]]
) -> dict[str, RegisterCompany]:
    mapping = at_door(
        lambda: own_entries(identifiers, lambda pair: pair),
        "coverage_rules_identifiers",
    )
    rows = at_door(
        lambda: own_rows(registers.rows, _register_row),
        "coverage_rules_registers",
    )
    result: dict[str, RegisterCompany] = {}
    for row in rows:
        pair = mapping.get(f"{row.source}:{row.key}")
        if type(pair) is not tuple or len(pair) == 0:
            raise WorldRefusal("coverage_rules_mapping")
        establishment = pair[0]
        if type(establishment) is not str or establishment in result:
            raise WorldRefusal("coverage_rules_mapping")
        result[establishment] = row
    return result


def _held(walk: SpellWalk) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The companies and the persons of the walk, each once, in its order."""

    def read() -> tuple[tuple[str, ...], tuple[str, ...]]:
        companies: dict[str, None] = {}
        people: dict[str, None] = {}
        handed, number = walk.spells, 0
        told = len(handed)
        for spell in handed:
            # Kept as plain text before the next spell is asked for.
            row = spell.row
            companies[exact(row["establishment_id"], str)] = None
            people[exact(row["person_id"], str)] = None
            number += 1
        if number != told:
            raise ValueError
        return tuple(companies), tuple(people)

    return at_door(read, "coverage_rules_walk")


def _company_answer(
    sections: Mapping[str, CoverageRule],
    texts: Mapping[str, CoverageRule],
    company: RegisterCompany,
) -> bool:
    section = company.section
    if type(section) is not str or section not in sections:
        raise WorldRefusal("coverage_rules_unresolved")
    if sections[section].answer != "mixed":
        return False  # the section has answered
    text = company.activity_text
    if type(text) is not str or not text.strip():
        raise WorldRefusal("coverage_rules_unresolved")
    reviewed = texts.get(fold_word(text))
    if reviewed is None or reviewed.answer == "unresolved":
        raise WorldRefusal("coverage_rules_unresolved")
    return reviewed.answer == "excluded"
