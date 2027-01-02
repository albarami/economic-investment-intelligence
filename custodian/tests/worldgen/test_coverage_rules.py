"""Reviewed coverage answers: one company and one job, invented inputs only."""

from __future__ import annotations

import csv
import hashlib
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from custodian.tests.worldgen.month_support import ACTIVITY, registers_of
from custodian.tests.worldgen.test_invented_run import SEED, inputs_of
from custodian.tests.worldgen.test_wage_month_rows import (
    EMPLOYERS,
    MONTH_DEC25,
    PERSONS,
    housing,
    jobs,
    levels,
    policy_of,
    run,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment import spells
from eii_custodian.worldgen.employment.gender import ABSENT_GENDER
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import Spell, SpellWalk
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.register.reader import RegisterCompany, RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.run_steps import _employers
from eii_custodian.worldgen.wages import coverage_rules as rules
from eii_custodian.worldgen.wages.coverage import (
    CoveragePolicy,
    Employer,
    classify_coverage,
    spread_memberships,
)
from eii_custodian.worldgen.wages.reference import build_reference

ISIC = IsicReference(sections=("A", "B"), section_of_division={}, classes={})
HEADER = (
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
WRITER = "openai"
READER = "anthropic"
DATE = "2031-01-02"
SOURCE = "SYN-list"
TEXT_OIL = "SYN-activity-01"
TEXT_QUARRY = "SYN-activity-02"
TEXT_OTHER = "SYN-activity-03"
CO_A = "SYN-E-COVA"
CO_B = "SYN-E-COVB"
CO_C = "SYN-E-COVC"
CO_D = "SYN-E-COVD"
P_ONE = "SYN-P-COVONE"
P_TWO = "SYN-P-COVTWO"
MARK = {
    "origin": "synthetic",
    "generator_name": "worldgen.wages",
    "generator_version": "a2.v1",
}


def row(
    kind: str = "section",
    name: str = "A",
    answer: str = "included",
    reason: str = "",
    **changes: str,
) -> dict[str, str]:
    values = dict(
        zip(
            HEADER,
            (kind, name, answer, reason, SOURCE, WRITER, READER, DATE),
            strict=True,
        )
    )
    values.update(changes)
    return values


def section_rows(
    *,
    a: str = "included",
    b: str = "included",
    a_reason: str = "",
    b_reason: str = "",
) -> list[dict[str, str]]:
    return [
        row("section", "A", a, a_reason),
        row("section", "B", b, b_reason),
    ]


def write_csv(path: Path, rows: list[dict[str, str]], header=HEADER) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    return path


def digest_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rules(tmp_path: Path, rows: list[dict[str, str]], header=HEADER):
    path = write_csv(tmp_path / "coverage.csv", rows, header)
    return rules.read_coverage_rules(path, digest_of(path), ISIC)


def company(
    key: str,
    *,
    source: str = "biz_register",
    activity: str | None = TEXT_OIL,
    section: str | None = "B",
) -> RegisterCompany:
    return RegisterCompany(
        source,
        key,
        f"SYN {key}",
        activity,
        section,
        1,
        True,
        key,
    )


def registers_for(*rows: RegisterCompany) -> RegisterInputs:
    return registers_of(tuple(sorted(rows, key=lambda item: (item.source, item.key))))


def identifiers_for(registers: RegisterInputs) -> dict[str, tuple[str, str]]:
    mapping = {}
    for index, item in enumerate(registers.rows, start=1):
        mapping[f"{item.source}:{item.key}"] = (
            f"SYN-E-{index:02d}",
            f"SYN-L-{index:02d}",
        )
    return mapping


def walk_of(*pairs: tuple[str, str]) -> SpellWalk:
    spells = tuple(
        Spell(
            {
                "person_id": person,
                "establishment_id": establishment,
                "employer_sector": "private",
            },
            "SYN-place",
            1,
            None,
        )
        for person, establishment in pairs
    )
    return SpellWalk(spells, (), {}, 0, 0, (), 0)


def stock_row(person: str, establishment: str) -> dict[str, str]:
    return {
        "person_id": person,
        "establishment_id": establishment,
        "employer_sector": "private",
    }


def old_rule(stock, employers, policy) -> tuple[dict[str, str], ...]:
    mapping = {item.establishment_id: item for item in employers}
    output = []
    for item in sorted(
        stock, key=lambda row: (row["person_id"], row["establishment_id"])
    ):
        employer = mapping[item["establishment_id"]]
        excluded = (
            policy.activity_excluded[employer.section]
            or policy.job_excluded[item["person_id"]]
        )
        output.append(
            dict(
                person_id=item["person_id"],
                establishment_id=item["establishment_id"],
                coverage_class="not_measured" if excluded else "covered_private",
                **MARK,
            )
        )
    return tuple(output)


def refused(reason: str, act: Callable[[], object], *needles: str) -> None:
    """Whatever comes out is the closed refusal with this word and nothing behind."""
    with pytest.raises(Exception) as caught:
        act()
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == reason
    closed(caught, *needles)


def closed(caught: pytest.ExceptionInfo[WorldRefusal], *needles: str) -> None:
    text = str(caught.value)
    assert caught.value.args == (text,)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    for needle in needles:
        assert needle not in text
        assert needle not in repr(caught.value)


def test_empty_employer_mapping_keeps_the_old_rows() -> None:
    employers = (
        Employer(CO_A, TEXT_OIL, "A"),
        Employer(CO_B, TEXT_QUARRY, "B"),
    )
    stock = (
        stock_row(P_ONE, CO_A),
        stock_row(P_TWO, CO_B),
        stock_row(P_ONE, CO_B),
    )
    policy = CoveragePolicy(True, {"A": False, "B": True}, {P_ONE: False, P_TWO: True})
    assert classify_coverage(stock, employers, policy) == old_rule(
        stock, employers, policy
    )
    filled = CoveragePolicy(
        True,
        {"A": False, "B": False},
        {P_ONE: False, P_TWO: False},
        {CO_A: True},
    )
    with pytest.raises(WorldRefusal, match=r"^COVERAGE_EMPLOYER_UNRESOLVED$") as caught:
        classify_coverage(stock, employers, filled)
    closed(caught, CO_A, CO_B, P_ONE)
    bad = CoveragePolicy(
        True,
        {"A": False, "B": False},
        {P_ONE: False, P_TWO: False},
        {CO_A: True, CO_B: "yes"},
    )
    with pytest.raises(WorldRefusal, match=r"^COVERAGE_EMPLOYER_UNRESOLVED$"):
        classify_coverage(stock, employers, bad)


def test_mixed_section_excludes_only_the_named_company(tmp_path: Path) -> None:
    parsed = read_rules(
        tmp_path,
        [
            *section_rows(b="mixed"),
            row("text", TEXT_OIL, "excluded", "oil_and_derivatives"),
            row("text", TEXT_QUARRY, "included"),
        ],
    )
    registers = registers_for(
        company("SYN-C01", activity=TEXT_OIL, section="B"),
        company("SYN-C02", activity=TEXT_QUARRY, section="B"),
    )
    identifiers = identifiers_for(registers)
    first, second = (
        identifiers[f"biz_register:{key}"][0] for key in ("SYN-C01", "SYN-C02")
    )
    policy = rules.coverage_policy(
        parsed, registers, identifiers, walk_of((P_ONE, first), (P_TWO, second))
    )
    employers = (
        Employer(first, TEXT_OIL, "B"),
        Employer(second, TEXT_QUARRY, "B"),
    )
    rows = classify_coverage(
        (stock_row(P_ONE, first), stock_row(P_TWO, second)), employers, policy
    )
    by_company = {item["establishment_id"]: item["coverage_class"] for item in rows}
    assert by_company[first] == "not_measured"
    assert by_company[second] == "covered_private"
    assert policy.employer_excluded[first] is True
    assert policy.employer_excluded[second] is False
    assert policy.activity_excluded["B"] is False


def test_a_person_who_changes_company_keeps_each_job_apart(tmp_path: Path) -> None:
    parsed = read_rules(
        tmp_path,
        [
            *section_rows(b="mixed"),
            row("text", TEXT_OIL, "excluded", "oil_and_derivatives"),
            row("text", TEXT_QUARRY, "included"),
        ],
    )
    registers = registers_for(
        company("SYN-C01", activity=TEXT_OIL, section="B"),
        company("SYN-C02", activity=TEXT_QUARRY, section="B"),
    )
    identifiers = identifiers_for(registers)
    excluded, included = (
        identifiers[f"biz_register:{key}"][0] for key in ("SYN-C01", "SYN-C02")
    )
    walk = walk_of((P_ONE, excluded), (P_ONE, included))
    policy = rules.coverage_policy(parsed, registers, identifiers, walk)
    employers = (
        Employer(excluded, TEXT_OIL, "B"),
        Employer(included, TEXT_QUARRY, "B"),
    )
    rows = classify_coverage(
        (stock_row(P_ONE, excluded), stock_row(P_ONE, included)), employers, policy
    )
    classes = {(item["establishment_id"], item["coverage_class"]) for item in rows}
    assert classes == {(excluded, "not_measured"), (included, "covered_private")}
    reverse = classify_coverage(
        (stock_row(P_ONE, included), stock_row(P_ONE, excluded)), employers, policy
    )
    reverse_classes = {
        (item["establishment_id"], item["coverage_class"]) for item in reverse
    }
    assert reverse_classes == classes
    assert policy.job_excluded[P_ONE] is False


def test_whole_sections_need_no_text_row(tmp_path: Path) -> None:
    parsed = read_rules(
        tmp_path,
        section_rows(a="excluded", a_reason="government", b="included"),
    )
    registers = registers_for(
        company("SYN-C01", activity=TEXT_OIL, section="A"),
        company("SYN-C02", activity=TEXT_QUARRY, section="B"),
    )
    identifiers = identifiers_for(registers)
    first, second = (
        identifiers[f"biz_register:{key}"][0] for key in ("SYN-C01", "SYN-C02")
    )
    policy = rules.coverage_policy(
        parsed, registers, identifiers, walk_of((P_ONE, first), (P_TWO, second))
    )
    employers = (Employer(first, TEXT_OIL, "A"), Employer(second, TEXT_QUARRY, "B"))
    rows = classify_coverage(
        (stock_row(P_ONE, first), stock_row(P_TWO, second)), employers, policy
    )
    by_company = {item["establishment_id"]: item["coverage_class"] for item in rows}
    assert by_company[first] == "not_measured"
    assert by_company[second] == "covered_private"
    assert policy.employer_excluded[first] is False
    assert policy.employer_excluded[second] is False
    assert policy.activity_excluded["A"] is True
    assert policy.activity_excluded["B"] is False


@pytest.mark.parametrize(
    "activity,texts",
    [
        (TEXT_OTHER, [row("text", TEXT_OIL, "included")]),
        (None, [row("text", TEXT_OIL, "included")]),
        ("", [row("text", TEXT_OIL, "included")]),
        (" \u00a0 ", [row("text", TEXT_OIL, "included")]),
        (TEXT_OIL, [row("text", TEXT_OIL, "unresolved")]),
    ],
)
def test_unreviewed_empty_or_unresolved_text_refuses(
    tmp_path: Path, activity: str | None, texts: list[dict[str, str]]
) -> None:
    parsed = read_rules(tmp_path, [*section_rows(b="mixed"), *texts])
    registers = registers_for(
        company("SYN-C01", activity=activity, section="B"),
        company("SYN-C02", activity=TEXT_OIL, section="B"),
        company("SYN-C03", activity=TEXT_OTHER, section="B"),
    )
    identifiers = identifiers_for(registers)
    held = identifiers["biz_register:SYN-C01"][0]
    other = identifiers["biz_register:SYN-C02"][0]
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_unresolved$") as caught:
        rules.coverage_policy(
            parsed, registers, identifiers, walk_of((P_ONE, held), (P_TWO, other))
        )
    closed(caught, TEXT_OTHER, TEXT_OIL, held, "SYN-C01")
    idle = identifiers["biz_register:SYN-C03"][0]
    parsed_ok = read_rules(
        tmp_path,
        [*section_rows(b="mixed"), row("text", TEXT_OIL, "included")],
    )
    policy = rules.coverage_policy(
        parsed_ok,
        registers,
        identifiers,
        walk_of((P_TWO, other)),
    )
    assert idle not in policy.employer_excluded
    assert other in policy.employer_excluded


def test_financial_centre_job_refuses(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(
        company("SYN-C01", activity=TEXT_OIL, section="A"),
        company("SYN-F01", source="fc_register", activity=TEXT_QUARRY, section="A"),
    )
    identifiers = identifiers_for(registers)
    centre = identifiers["fc_register:SYN-F01"][0]
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_centre$") as caught:
        rules.coverage_policy(parsed, registers, identifiers, walk_of((P_ONE, centre)))
    closed(caught, centre, "SYN-F01", TEXT_QUARRY)


@pytest.mark.parametrize(
    "mutate,reason",
    [
        ("hash", "coverage_rules_hash"),
        ("missing_section", "coverage_rules_sections"),
        ("repeated_section", "coverage_rules_duplicate"),
        ("unknown_section", "coverage_rules_section"),
        ("repeated_text", "coverage_rules_duplicate"),
        ("mixed_text", "coverage_rules_answer"),
        ("unresolved_section", "coverage_rules_answer"),
        ("reason_without_exclusion", "coverage_rules_reason"),
        ("exclusion_without_reason", "coverage_rules_reason"),
        ("unknown_reason", "coverage_rules_reason"),
        ("same_maker", "coverage_rules_same_maker"),
        ("same_maker_in_capitals", "coverage_rules_same_maker"),
        ("bad_date", "coverage_rules_date"),
        ("no_such_day", "coverage_rules_date"),
        ("header", "coverage_rules_header"),
        ("cells", "coverage_rules_cells"),
    ],
)
def test_malformed_list_refuses(tmp_path: Path, mutate: str, reason: str) -> None:
    rows = [
        *section_rows(b="mixed"),
        row("text", TEXT_OIL, "included"),
    ]
    header = HEADER
    expected = None
    if mutate == "missing_section":
        rows = [row("section", "A", "included"), row("text", TEXT_OIL, "included")]
    elif mutate == "repeated_section":
        rows = [*section_rows(), row("section", "A", "excluded", "government")]
    elif mutate == "unknown_section":
        rows = [*section_rows(), row("section", "Z", "included")]
    elif mutate == "repeated_text":
        rows = [
            *section_rows(b="mixed"),
            row("text", TEXT_OIL, "included"),
            row("text", "  syn-activity-01  ", "excluded", "oil_and_derivatives"),
        ]
    elif mutate == "mixed_text":
        rows = [*section_rows(b="mixed"), row("text", TEXT_OIL, "mixed")]
    elif mutate == "unresolved_section":
        rows = [row("section", "A", "unresolved"), row("section", "B", "included")]
    elif mutate == "reason_without_exclusion":
        rows = [
            row("section", "A", "included", "government"),
            row("section", "B", "included"),
        ]
    elif mutate == "exclusion_without_reason":
        rows = [row("section", "A", "excluded"), row("section", "B", "included")]
    elif mutate == "unknown_reason":
        rows = [
            row("section", "A", "excluded", "SYN-other"),
            row("section", "B", "included"),
        ]
    elif mutate == "same_maker":
        rows = [
            row("section", "A", "included", read_by_maker=WRITER),
            row("section", "B", "included"),
        ]
    elif mutate == "same_maker_in_capitals":
        rows = [
            row("section", "A", "included", read_by_maker=WRITER.upper()),
            row("section", "B", "included"),
        ]
    elif mutate == "no_such_day":
        rows = [
            row("section", "A", "included", read_on="2031-02-30"),
            row("section", "B", "included"),
        ]
    elif mutate == "bad_date":
        rows = [
            row("section", "A", "included", read_on="2031/01/02"),
            row("section", "B", "included"),
        ]
    elif mutate == "header":
        header = (*HEADER, "extra")
    path = write_csv(tmp_path / "coverage.csv", rows, header)
    if mutate == "cells":
        with path.open("a", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerow([*row().values(), "extra"])
    digest = digest_of(path)
    if mutate == "hash":
        digest = "0" * 64
    with pytest.raises(WorldRefusal, match=f"^{reason}$") as caught:
        rules.read_coverage_rules(path, digest if expected is None else expected, ISIC)
    closed(caught, str(path), TEXT_OIL, "SYN-other")


@pytest.mark.parametrize("reason", REASONS)
def test_each_closed_reason_can_stand(tmp_path: Path, reason: str) -> None:
    parsed = read_rules(
        tmp_path,
        section_rows(a="excluded", a_reason=reason, b="included"),
    )
    assert parsed.sections["A"].reason == reason
    assert tuple(rules.REASONS) == REASONS


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"kind": "other"}, "coverage_rules_kind"),
        ({"name": ""}, "coverage_rules_name"),
        ({"source_id": ""}, "coverage_rules_source"),
        ({"written_by_maker": ""}, "coverage_rules_writer"),
        ({"read_by_maker": ""}, "coverage_rules_reader"),
        ({"name": "A\u200b"}, "coverage_rules_invisible"),
    ],
)
def test_row_field_refusals(
    tmp_path: Path, changes: dict[str, str], reason: str
) -> None:
    rows = [row("section", "A", "included") | changes, row("section", "B", "included")]
    path = write_csv(tmp_path / "coverage.csv", rows)
    with pytest.raises(WorldRefusal, match=f"^{reason}$") as caught:
        rules.read_coverage_rules(path, digest_of(path), ISIC)
    closed(caught, str(path))


def test_unreadable_list_refuses(tmp_path: Path) -> None:
    missing = tmp_path / "absent.csv"
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_file$") as caught:
        rules.read_coverage_rules(missing, "0" * 64, ISIC)
    closed(caught, str(missing), str(tmp_path))


class _ExplodingMapping(Mapping[str, object]):
    """Fails on every look, with what it was given in the text of its error."""

    def __init__(self, *told: object) -> None:
        self.told = " ".join(str(one) for one in told)

    def __getitem__(self, key: str) -> object:
        raise RuntimeError(self.told)

    def __iter__(self):
        raise RuntimeError(self.told)

    def __len__(self) -> int:
        raise RuntimeError(self.told)


def test_handed_mapping_errors_refuse_without_a_value(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="A"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    walk = walk_of((P_ONE, establishment))

    with pytest.raises(WorldRefusal, match=r"^coverage_rules_identifiers$") as caught:
        rules.coverage_policy(
            parsed,
            registers,
            _ExplodingMapping(TEXT_OIL, establishment, P_ONE, tmp_path),
            walk,
        )
    closed(caught, TEXT_OIL, establishment, P_ONE, str(tmp_path))
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_mapping$") as missing:
        rules.coverage_policy(parsed, registers, {}, walk)
    closed(missing, establishment, "SYN-C01")


class _Broken:
    def __getattribute__(self, name: str) -> object:
        raise RuntimeError(f"{TEXT_OIL} {name}")


def _made(handed: object) -> object:
    """The broken thing is made here: the test program itself may not touch it."""
    return _Broken() if handed is _Broken else handed


@pytest.mark.parametrize(
    ("place", "handed", "reason"),
    (
        ("rules", None, "coverage_rules_list"),
        ("rules", _Broken, "coverage_rules_list"),
        ("rules", rules.CoverageRules({"A": None}, {}), "coverage_rules_list"),
        ("registers", None, "coverage_rules_registers"),
        ("registers", _Broken, "coverage_rules_registers"),
        ("registers", SimpleNamespace(rows=(object(),)), "coverage_rules_registers"),
        ("registers", SimpleNamespace(rows=(3,)), "coverage_rules_registers"),
        # Each has every field of the real row, and is another kind of thing.
        (
            "registers",
            SimpleNamespace(rows=(SimpleNamespace(**vars(company("SYN-C01"))),)),
            "coverage_rules_registers",
        ),
        (
            "rules",
            rules.CoverageRules({"A": SimpleNamespace(**row())}, {}),  # type: ignore[dict-item]
            "coverage_rules_list",
        ),
        ("walk", None, "coverage_rules_walk"),
        ("walk", _Broken, "coverage_rules_walk"),
        ("walk", SimpleNamespace(spells=(3,)), "coverage_rules_walk"),
    ),
)
def test_a_handed_thing_of_another_kind_refuses(
    tmp_path: Path, place: str, handed: object, reason: str
) -> None:
    registers = registers_for(company("SYN-C01", section="A"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    things: dict[str, object] = {
        "rules": read_rules(tmp_path, section_rows()),
        "registers": registers,
        "walk": walk_of((P_ONE, establishment)),
    }
    policy = rules.coverage_policy(identifiers=identifiers, **things)
    assert policy.employer_excluded == {establishment: False}
    things[place] = _made(handed)
    refused(
        reason,
        lambda: rules.coverage_policy(identifiers=identifiers, **things),
        TEXT_OIL,
        establishment,
        P_ONE,
    )


@pytest.mark.parametrize("path", (None, "nowhere", Path("a\0b"), _Broken))
def test_a_path_of_another_kind_refuses(path: object) -> None:
    refused(
        "coverage_rules_file",
        lambda: rules.read_coverage_rules(_made(path), "0" * 64, ISIC),
        TEXT_OIL,
        "nowhere",
    )


class _BytesOfAnotherKind(bytes):
    def decode(self, *_given: object, **_named: object) -> str:
        raise RuntimeError(TEXT_OIL)


class _CountingFile:
    def __init__(self, body: object) -> None:
        self.body, self.reads = body, 0

    def read_bytes(self) -> object:
        self.reads += 1
        return self.body


@pytest.mark.parametrize(
    "body",
    (None, "text", _BytesOfAnotherKind(b"kind\n")),
    ids=("nothing", "text", "other bytes"),
)
def test_a_reading_that_gives_no_plain_bytes_refuses(body: object) -> None:
    digest = hashlib.sha256(body).hexdigest() if isinstance(body, bytes) else "0" * 64
    refused(
        "coverage_rules_file",
        lambda: rules.read_coverage_rules(_CountingFile(body), digest, ISIC),  # type: ignore[arg-type]
        TEXT_OIL,
    )


def test_the_file_is_read_once_and_its_sum_comes_before_its_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = _CountingFile(write_csv(tmp_path / "c.csv", section_rows()).read_bytes())
    digest = hashlib.sha256(good.body).hexdigest()  # type: ignore[arg-type]
    rules.read_coverage_rules(good, digest, ISIC)  # type: ignore[arg-type]
    assert good.reads == 1
    parsed: list[object] = []
    real = csv.reader
    monkeypatch.setattr(
        csv, "reader", lambda *a, **k: parsed.append(a) or real(*a, **k)
    )
    broken = _CountingFile(b'"unclosed')
    refused(
        "coverage_rules_hash",
        lambda: rules.read_coverage_rules(broken, "0" * 64, ISIC),  # type: ignore[arg-type]
    )
    assert broken.reads == 1
    assert parsed == []


@pytest.mark.parametrize("isic", (None, _Broken, SimpleNamespace(sections=("A",))))
def test_a_section_list_of_another_kind_refuses(tmp_path: Path, isic: object) -> None:
    path = write_csv(tmp_path / "coverage.csv", section_rows())
    refused(
        "coverage_rules_sections",
        lambda: rules.read_coverage_rules(path, digest_of(path), _made(isic)),
        TEXT_OIL,
        str(tmp_path),
    )


@pytest.mark.parametrize("letter", ("AB", "", "b", "1", "\u0391", 2))
def test_a_section_of_the_reference_is_one_capital_letter(
    tmp_path: Path, letter: object
) -> None:
    """The list names the same thing, so that only the reference can be at fault."""
    rows = [row("section", "A"), row("section", str(letter))]
    path = write_csv(tmp_path / "coverage.csv", rows)
    isic = IsicReference(("A", letter), {}, {})  # type: ignore[arg-type]
    refused(
        "coverage_rules_sections",
        lambda: rules.read_coverage_rules(path, digest_of(path), isic),
    )


def _rule(**changes: object) -> rules.CoverageRule:
    values: dict[str, object] = {**row("text", TEXT_OIL, "included"), **changes}
    return rules.CoverageRule(**values)  # type: ignore[arg-type]


class _RaisingText(str):
    """Plain text to look at; each use of it tells a value."""

    def __format__(self, _spec: str) -> str:
        raise RuntimeError(f"{TEXT_OIL} SYN-C01")

    def __eq__(self, _other: object) -> bool:
        raise RuntimeError(f"{TEXT_OIL} SYN-C01")

    __hash__ = str.__hash__


OTHER, OIL = TEXT_OTHER.casefold(), TEXT_OIL.casefold()
SECTION = dict(kind="section", name="B", answer="mixed")


@pytest.mark.parametrize(
    ("sections", "texts", "reason"),
    (
        # The answer of one text stands under the name of another one.
        ({}, {OTHER: {"answer": "excluded", "reason": "government"}}, "unresolved"),
        ({}, {OTHER: {}}, "unresolved"),
        ({}, {TEXT_OIL: {}}, "unresolved"),
        ({}, {"B": SECTION}, "unresolved"),
        ({"B": {"kind": "text", "name": "B"}}, {}, "unresolved"),
        ({"B": {**SECTION, "name": "A"}}, {}, "unresolved"),
        ({}, {OIL: {"answer": "other"}}, "answer"),
        ({}, {OIL: {"answer": "mixed"}}, "answer"),
        ({"B": {**SECTION, "answer": "unresolved"}}, {}, "answer"),
        ({}, {OIL: {"answer": "excluded"}}, "reason"),
        ({}, {OIL: {"kind": "other"}}, "kind"),
        ({}, {OIL: {"read_by_maker": WRITER}}, "same_maker"),
        ({}, {OIL: {"source_id": f"{SOURCE}\u200b"}}, "invisible"),
        ({}, {OIL: {"kind": "other\u200b"}}, "invisible"),
        ({}, {OIL: {"answer": True}}, "list"),
        ({}, {OIL: {"answer": _RaisingText("included")}}, "list"),
        ({}, {OIL: {"source_id": None}}, "list"),
        ({}, {_RaisingText(OIL): {}}, "list"),
        ({"B": {**SECTION, "name": _RaisingText("B")}}, {}, "list"),
    ),
)
def test_a_handed_answer_stands_under_its_own_name_and_kind(
    sections: dict[str, dict[str, object]],
    texts: dict[str, dict[str, object]],
    reason: str,
) -> None:
    registers = registers_for(company("SYN-C01", activity=TEXT_OTHER, section="B"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    handed = rules.CoverageRules(
        {"A": _rule(kind="section", name="A"), "B": _rule(**SECTION)}
        | {key: _rule(**change) for key, change in sections.items()},
        {OTHER: _rule(name=TEXT_OTHER)}
        | {key: _rule(**change) for key, change in texts.items()},
    )
    refused(
        f"coverage_rules_{reason}",
        lambda: rules.coverage_policy(
            handed, registers, identifiers, walk_of((P_ONE, establishment))
        ),
        TEXT_OIL,
        TEXT_OTHER,
        establishment,
        "SYN-C01",
    )


@pytest.mark.parametrize("field", ("source", "key", "section", "activity_text"))
def test_a_register_row_changed_after_it_was_given_changes_nothing(
    tmp_path: Path, field: str
) -> None:
    parsed = read_rules(
        tmp_path,
        [
            *section_rows(b="mixed"),
            row("text", TEXT_OIL, "excluded", "oil_and_derivatives"),
        ],
    )
    registers = registers_for(company("SYN-C01"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    given: list[RegisterCompany] = []

    class Rows:
        def __len__(self) -> int:
            return 1

        def __iter__(self):
            handed = replace(registers.rows[0])
            given.append(handed)
            yield handed
            vars(handed)[field] = _RaisingText(getattr(handed, field))

    answers: list[object] = []
    try:
        policy = rules.coverage_policy(
            parsed,
            replace(registers, rows=Rows()),  # type: ignore[arg-type]
            identifiers,
            walk_of((P_ONE, establishment)),
        )
        answers.append(policy.employer_excluded)
    except (RuntimeError, WorldRefusal) as error:
        answers.append(type(error))
    assert [type(getattr(one, field)) for one in given] == [_RaisingText]
    assert answers == [{establishment: True}]


def test_a_register_row_of_a_wider_kind_refuses(tmp_path: Path) -> None:
    @dataclass(frozen=True, repr=False)
    class Wider(RegisterCompany):
        """It has every field of a register row, and is not one."""

    registers = registers_for(company("SYN-C01", section="A"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    wider = Wider(**vars(registers.rows[0]))
    parsed = read_rules(tmp_path, section_rows())
    refused(
        "coverage_rules_registers",
        lambda: rules.coverage_policy(
            parsed,
            replace(registers, rows=(wider,)),
            identifiers,
            walk_of((P_ONE, establishment)),
        ),
        establishment,
    )


class _ChangingRow(dict[str, str]):
    """It names another company each time that it is asked for one."""

    def __init__(self, person: str, *companies: str) -> None:
        super().__init__(stock_row(person, companies[0]))
        self.companies = list(companies)

    def __getitem__(self, key: str) -> str:
        if key == "establishment_id" and len(self.companies) > 1:
            return self.companies.pop(0)
        return (
            self.companies[0] if key == "establishment_id" else super().__getitem__(key)
        )


def test_a_stock_row_is_read_once_for_its_place_its_answer_and_its_line() -> None:
    employers = (Employer(CO_A, TEXT_OIL, "A"), Employer(CO_B, TEXT_OIL, "A"))
    policy = CoveragePolicy(True, {"A": False}, {P_ONE: False}, {CO_B: False})
    refused(
        "COVERAGE_EMPLOYER_UNRESOLVED",
        lambda: classify_coverage(
            (_ChangingRow(P_ONE, CO_A, CO_A, CO_B, CO_A),), employers, policy
        ),
        CO_A,
        CO_B,
    )
    given = replace(policy, employer_excluded={CO_A: True, CO_B: False})
    rows = classify_coverage((_ChangingRow(P_ONE, CO_A, CO_B),), employers, given)
    assert [(r["establishment_id"], r["coverage_class"]) for r in rows] == [
        (CO_A, "not_measured")
    ]


class _ChangingAnswers(Mapping[str, bool]):
    """One key whose answer turns with each look."""

    def __init__(self, key: str) -> None:
        self.key, self.answer = key, False

    def __getitem__(self, key: str) -> bool:
        if key != self.key:
            raise KeyError(key)
        self.answer = not self.answer
        return self.answer

    def __iter__(self):
        return iter((self.key,))

    def __len__(self) -> int:
        return 1


@pytest.mark.parametrize("field", ("activity_excluded", "job_excluded"))
def test_an_answer_is_the_same_for_every_job_that_it_covers(field: str) -> None:
    employers = (Employer(CO_A, TEXT_OIL, "A"), Employer(CO_B, TEXT_OIL, "A"))
    policy = CoveragePolicy(True, {"A": False}, {P_ONE: False})
    key = "A" if field == "activity_excluded" else P_ONE
    rows = classify_coverage(
        (stock_row(P_ONE, CO_A), stock_row(P_ONE, CO_B)),
        employers,
        replace(policy, **{field: _ChangingAnswers(key)}),
    )
    assert [r["coverage_class"] for r in rows] == ["not_measured", "not_measured"]


@pytest.mark.parametrize(
    "change",
    ({"person_id": 7}, {"establishment_id": None}, {"employer_sector": b"private"}),
    ids=("person", "company", "sector"),
)
def test_a_stock_row_that_is_no_plain_text_refuses(change: dict[str, object]) -> None:
    policy = CoveragePolicy(True, {"A": False}, {P_ONE: False})
    refused(
        "PAY_CELL_MAPPING",
        lambda: classify_coverage(
            ({**stock_row(P_ONE, CO_A), **change},),  # type: ignore[arg-type]
            (Employer(CO_A, TEXT_OIL, "A"),),
            policy,
        ),
        CO_A,
        P_ONE,
    )


class _EndingRow(dict[str, str]):
    """A row whose look-up says that a list has ended."""

    def __getitem__(self, _key: str) -> str:
        raise StopIteration


COMPANIES = (Employer(CO_A, TEXT_OIL, "A"), Employer(CO_B, TEXT_OIL, "A"))
PLAIN = CoveragePolicy(True, {"A": False}, {P_ONE: False, P_TWO: False})
GROUP = {"occupation_group": "SYN-group"}


@pytest.mark.parametrize("act", ("classify", "spread"))
def test_a_row_that_says_the_list_has_ended_loses_no_job(act: str) -> None:
    stock = (
        stock_row(P_ONE, CO_A) | GROUP,
        _EndingRow(stock_row(P_ONE, CO_B) | GROUP),
        stock_row(P_TWO, CO_B) | GROUP,
    )
    refused(
        "PAY_CELL_MAPPING",
        lambda: (
            classify_coverage(stock, COMPANIES, PLAIN)
            if act == "classify"
            else spread_memberships(stock, COMPANIES)
        ),
        P_ONE,
        CO_B,
    )


class _ShortMapping(dict):
    """Says that it holds its entries, and gives none of them."""

    def items(self):
        return iter(())


class _ShortRows(tuple):
    """Says that it holds its rows, and leaves the last one out."""

    def __iter__(self):
        return iter(self[:-1])


class _LongRows(tuple):
    """Gives one row more than it says."""

    def __len__(self) -> int:
        return super().__len__() - 1


@pytest.mark.parametrize(
    ("field", "answers", "reason"),
    (
        ("activity_excluded", {"A": False}, "COVERAGE_POLICY_MISSING"),
        ("job_excluded", {P_ONE: False, P_TWO: False}, "COVERAGE_JOB_UNRESOLVED"),
        # It would pass for no mapping at all, and both companies would be covered.
        ("employer_excluded", {CO_A: True}, "COVERAGE_EMPLOYER_UNRESOLVED"),
    ),
)
def test_a_mapping_that_keeps_its_answers_back_refuses(
    field: str, answers: dict[str, bool], reason: str
) -> None:
    stock = (stock_row(P_ONE, CO_A), stock_row(P_TWO, CO_B))
    policy = replace(PLAIN, **{field: _ShortMapping(answers)})
    refused(reason, lambda: classify_coverage(stock, COMPANIES, policy), CO_A)


@pytest.mark.parametrize("kind", (_ShortRows, _LongRows))
def test_rows_of_another_number_than_told_refuse(kind: type, tmp_path: Path) -> None:
    """One job, company, spell or section left out is never passed over."""
    stock = (stock_row(P_ONE, CO_A) | GROUP, stock_row(P_TWO, CO_B) | GROUP)
    for act in (
        lambda: classify_coverage(kind(stock), COMPANIES, PLAIN),
        lambda: spread_memberships(kind(stock), COMPANIES),
        lambda: classify_coverage(stock[:1], kind(COMPANIES), PLAIN),
    ):
        refused("PAY_CELL_MAPPING", act, TEXT_OIL, CO_A)
    registers = registers_for(
        company("SYN-C01", section="A"), company("SYN-C02", section="A")
    )
    identifiers = identifiers_for(registers)
    answers = read_rules(tmp_path, section_rows(a="included", b="included"))
    names = [pair[0] for pair in identifiers.values()]
    walk = walk_of((P_ONE, names[0]), (P_TWO, names[1]))
    rules.coverage_policy(answers, registers, identifiers, walk)
    refused(
        "coverage_rules_registers",
        lambda: rules.coverage_policy(
            answers, replace(registers, rows=kind(registers.rows)), identifiers, walk
        ),
    )
    refused(
        "coverage_rules_walk",
        lambda: rules.coverage_policy(
            answers, registers, identifiers, replace(walk, spells=kind(walk.spells))
        ),
    )
    path = write_csv(tmp_path / "again.csv", section_rows(a="included", b="included"))
    refused(
        "coverage_rules_sections",
        lambda: rules.read_coverage_rules(
            path, digest_of(path), replace(ISIC, sections=kind(ISIC.sections))
        ),
    )


def test_a_policy_of_another_kind_tells_no_value() -> None:
    stock = (stock_row(P_ONE, CO_A),)
    for policy in (_Broken(), object(), SimpleNamespace(reviewed=1)):
        refused(
            "COVERAGE_POLICY_MISSING",
            lambda policy=policy: classify_coverage(stock, COMPANIES, policy),
            TEXT_OIL,
        )


@pytest.mark.parametrize(
    ("field", "answers", "reason"),
    (
        ("activity_excluded", {"A": False}, "COVERAGE_POLICY_MISSING"),
        ("job_excluded", {P_ONE: False}, "COVERAGE_JOB_UNRESOLVED"),
        ("employer_excluded", {CO_A: False}, "COVERAGE_EMPLOYER_UNRESOLVED"),
    ),
)
def test_a_name_of_a_plain_mapping_that_raises_tells_no_value(
    field: str, answers: dict[str, bool], reason: str
) -> None:
    raising = {_RaisingText(key): answer for key, answer in answers.items()}
    refused(
        reason,
        lambda: classify_coverage(
            (stock_row(P_ONE, CO_A),), COMPANIES, replace(PLAIN, **{field: raising})
        ),
        TEXT_OIL,
        "SYN-C01",
    )


class _EndingEmployer:
    establishment_id = CO_A
    activity = TEXT_OIL

    @property
    def section(self) -> str:
        raise StopIteration


@pytest.mark.parametrize(
    "employer",
    (
        Employer(_RaisingText(CO_A), TEXT_OIL, "A"),
        Employer(CO_A, _RaisingText(TEXT_OIL), "A"),
        Employer(CO_A, TEXT_OIL, _RaisingText("A")),
        _EndingEmployer(),
    ),
    ids=("company", "activity", "section", "ending"),
)
def test_a_company_row_that_is_no_plain_text_refuses(employer: Employer) -> None:
    stock = (stock_row(P_ONE, CO_A) | GROUP,)
    for act in (
        lambda: classify_coverage(stock, (employer, COMPANIES[1]), PLAIN),
        lambda: spread_memberships(stock, (employer, COMPANIES[1])),
    ):
        refused("PAY_CELL_MAPPING", act, TEXT_OIL, "SYN-C01", CO_A)


def test_a_company_that_no_job_needs_is_read_all_the_same() -> None:
    """Its error is no end of the list, and its answer has to be a truth value."""
    stock = (stock_row(P_ONE, CO_B) | GROUP,)
    for act in (
        lambda: classify_coverage(stock, (COMPANIES[1], _EndingEmployer()), PLAIN),
        lambda: spread_memberships(stock, (COMPANIES[1], _EndingEmployer())),
    ):
        refused("PAY_CELL_MAPPING", act, TEXT_OIL, CO_A)
    answers = replace(PLAIN, employer_excluded={CO_B: False, CO_A: 1})
    refused(
        "COVERAGE_EMPLOYER_UNRESOLVED",
        lambda: classify_coverage(stock, COMPANIES, answers),
        CO_A,
    )


@pytest.mark.parametrize("kind", (list, tuple))
def test_a_list_and_a_tuple_of_jobs_give_the_same_rows(kind: type) -> None:
    jobs = kind((stock_row(P_TWO, CO_B), stock_row(P_ONE, CO_A)))
    policy = replace(PLAIN, job_excluded={P_ONE: True, P_TWO: False})
    rows = classify_coverage(jobs, kind(COMPANIES), policy)
    assert [(r["person_id"], r["coverage_class"]) for r in rows] == [
        (P_ONE, "not_measured"),
        (P_TWO, "covered_private"),
    ]


class _Entries(Mapping[str, object]):
    """It hands out the entries one by one and may act between two of them."""

    def __init__(self, *entries: tuple[str, object], between=lambda: None) -> None:
        self.entries, self.between = entries, between

    def __getitem__(self, key: str) -> object:
        return dict(self.entries)[key]

    def __len__(self) -> int:
        return len(self.entries)

    def __iter__(self):
        for index, (key, _value) in enumerate(self.entries):
            if index:
                self.between()
            yield key


def test_a_rule_changed_while_the_next_one_is_given_changes_nothing() -> None:
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="B"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    oil = _rule(name=TEXT_OIL, answer="unresolved", reason="")
    texts = _Entries(
        (OIL, oil),
        (OTHER, _rule(name=TEXT_OTHER)),
        between=lambda: vars(oil).update(answer="included"),
    )
    sections = {"A": _rule(kind="section", name="A"), "B": _rule(**SECTION)}
    refused(
        "coverage_rules_unresolved",
        lambda: rules.coverage_policy(
            rules.CoverageRules(sections, texts),  # type: ignore[arg-type]
            registers,
            identifiers,
            walk_of((P_ONE, establishment)),
        ),
        TEXT_OIL,
    )
    assert oil.answer == "included"


class _OneTold(_Entries):
    """Two entries come, and it says one: as many as it has different names."""

    def __len__(self) -> int:
        return 1


@pytest.mark.parametrize("kind", (_Entries, _OneTold))
def test_a_name_that_is_given_twice_refuses(kind: type[_Entries]) -> None:
    twice = kind(("A", False), ("A", True))
    refused(
        "COVERAGE_POLICY_MISSING",
        lambda: classify_coverage(
            (stock_row(P_ONE, CO_A),),
            COMPANIES,
            replace(PLAIN, activity_excluded=twice),  # type: ignore[arg-type]
        ),
    )


def test_a_job_changed_while_the_next_one_is_given_changes_nothing(
    tmp_path: Path,
) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(
        company("SYN-C01", section="A"),
        company("SYN-C02", source="fc_register", section="A"),
        company("SYN-C03", section="A"),
    )
    identifiers = identifiers_for(registers)
    ordinary = identifiers["biz_register:SYN-C01"][0]
    centre = identifiers["fc_register:SYN-C02"][0]
    idle = identifiers["biz_register:SYN-C03"][0]
    first, second = walk_of((P_ONE, centre), (P_TWO, ordinary)).spells

    class Spells:
        def __len__(self) -> int:
            return 2

        def __iter__(self):
            yield first
            first.row["establishment_id"] = idle
            yield second

    walk = replace(walk_of(), spells=Spells())  # type: ignore[arg-type]
    refused(
        "coverage_rules_centre",
        lambda: rules.coverage_policy(parsed, registers, identifiers, walk),
        centre,
        idle,
    )
    assert first.row["establishment_id"] == idle


def test_a_company_or_a_section_that_says_the_list_has_ended_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(
        company("SYN-C01", section="A"), company("SYN-C02", section="A")
    )
    identifiers = identifiers_for(registers)
    walk = walk_of((P_ONE, identifiers["biz_register:SYN-C01"][0]))

    def ending(real):
        calls: list[object] = []

        def read(handed: object) -> object:
            calls.append(handed)
            if len(calls) == 2:
                raise StopIteration
            return real(handed)

        return read

    monkeypatch.setattr(rules, "_register_row", ending(rules._register_row))
    refused(
        "coverage_rules_registers",
        lambda: rules.coverage_policy(parsed, registers, identifiers, walk),
        "SYN-C01",
    )
    monkeypatch.setattr(rules, "_letter", ending(rules._letter))
    refused("coverage_rules_sections", lambda: read_rules(tmp_path, section_rows()))


@pytest.mark.parametrize("field", ("source", "key"))
def test_a_register_name_that_is_no_plain_text_refuses(
    tmp_path: Path, field: str
) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(company("SYN-C01", section="A"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    walk = walk_of((P_ONE, establishment))
    plain = registers.rows[0]
    changed = replace(plain, **{field: _RaisingText(getattr(plain, field))})
    refused(
        "coverage_rules_registers",
        lambda: rules.coverage_policy(
            parsed, replace(registers, rows=(changed,)), identifiers, walk
        ),
        TEXT_OIL,
        "SYN-C01",
        establishment,
    )
    key = f"{plain.source}:{plain.key}"
    refused(
        "coverage_rules_identifiers",
        lambda: rules.coverage_policy(
            parsed, registers, {_RaisingText(key): identifiers[key]}, walk
        ),
        TEXT_OIL,
        "SYN-C01",
        establishment,
    )


def test_refusals_and_printed_forms_hold_no_value(tmp_path: Path) -> None:
    parsed = read_rules(
        tmp_path,
        [*section_rows(b="mixed"), row("text", TEXT_OIL, "included")],
    )
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="B"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    policy = rules.coverage_policy(
        parsed, registers, identifiers, walk_of((P_ONE, establishment))
    )
    printed = " ".join(
        (
            repr(parsed),
            repr(parsed.sections["B"]),
            repr(policy),
            str(parsed),
            str(policy),
        )
    )
    for needle in (TEXT_OIL, establishment, P_ONE, str(tmp_path), "SYN-C01"):
        assert needle not in printed

    exploding = CoveragePolicy(
        True,
        {"B": False},
        {P_ONE: False},
        _ExplodingMapping(TEXT_OIL, establishment, P_ONE, tmp_path),
    )
    with pytest.raises(WorldRefusal, match=r"^COVERAGE_EMPLOYER_UNRESOLVED$") as caught:
        classify_coverage(
            (stock_row(P_ONE, establishment),),
            (Employer(establishment, TEXT_OIL, "B"),),
            exploding,
        )
    closed(caught, TEXT_OIL, establishment, P_ONE, str(tmp_path))
    unread = read_rules(tmp_path, [*section_rows(b="mixed")])
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_unresolved$") as refused:
        rules.coverage_policy(
            unread, registers, identifiers, walk_of((P_ONE, establishment))
        )
    closed(refused, TEXT_OIL, establishment, P_ONE, str(tmp_path))


def test_policy_for_answers_from_the_walk(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="A"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    walk = walk_of((P_ONE, establishment))
    maker = rules.policy_for(parsed, registers, identifiers)
    assert maker(walk) == rules.coverage_policy(parsed, registers, identifiers, walk)
    assert maker(walk).job_excluded == {P_ONE: False}


def month_pays_all_but_the_first_company() -> None:
    """Its jobs get no row, and every other job keeps its basic and net pay."""
    left_out = EMPLOYERS[0].establishment_id
    policy = CoveragePolicy(
        True,
        {EMPLOYERS[0].section: False},
        dict.fromkeys(PERSONS, False),
        {
            item.establishment_id: item.establishment_id == left_out
            for item in EMPLOYERS
        },
    )

    def paid(rows) -> dict[tuple[str, str], tuple[object, object]]:
        return {
            (row.person_id, row.establishment_id): (
                row.pay.basic_salary,
                row.pay.net_salary,
            )
            for row in rows
        }

    before, kept = paid(run(MONTH_DEC25)), paid(run(MONTH_DEC25, policy=policy))
    assert any(company == left_out for _person, company in before)
    assert kept == {key: pay for key, pay in before.items() if key[1] != left_out}


def test_month_rows_skip_an_excluded_job_and_keep_the_rest() -> None:
    month_pays_all_but_the_first_company()
    assert jobs() and levels() and housing() and policy_of()


@given(
    section=st.sampled_from(("included", "excluded", "mixed", "unresolved", "other")),
    text=st.sampled_from(("included", "excluded", "unresolved", "mixed", "other")),
)
@settings(max_examples=20, deadline=None)
def test_answer_words_stay_closed(section: str, text: str) -> None:
    rows = [
        row("section", "A", section, "government" if section == "excluded" else ""),
        row("section", "B", "included"),
        row(
            "text", TEXT_OIL, text, "oil_and_derivatives" if text == "excluded" else ""
        ),
    ]
    allowed_section = section in {"included", "excluded", "mixed"}
    allowed_text = text in {"included", "excluded", "unresolved"}
    with tempfile.TemporaryDirectory() as folder:
        path = write_csv(Path(folder) / "coverage.csv", rows)
        digest = digest_of(path)
        if allowed_section and allowed_text:
            parsed = rules.read_coverage_rules(path, digest, ISIC)
            assert parsed.sections["A"].answer == section
        else:
            with pytest.raises(WorldRefusal, match=r"^coverage_rules_answer$"):
                rules.read_coverage_rules(path, digest, ISIC)


def prepared_walk(inputs, folder: Path):
    identifiers = identifier_mapping(inputs.registers, inputs.seed)
    december = build_december_stock(
        inputs.registers,
        inputs.table,
        inputs.parameters,
        inputs.size_mapping,
        inputs.groups,
        inputs.lineage,
        seed=inputs.seed,
        destination=folder / "stock",
        input_record=inputs.input_record,
    )
    eligible = replace(
        inputs.registers,
        rows=tuple(row for row in inputs.registers.rows if row.eligible),
    )
    walk = spells.derive_spells(
        december,
        spells.company_months(eligible, identifiers),
        inputs.rates,
        inputs.groups,
        seed=inputs.seed,
        gender=ABSENT_GENDER,
    )
    return identifiers, december, walk


def one_company_out(inputs, folder: Path):
    """The run with two activity texts of ours: the company of the first is left out."""
    identifiers, december, walk = prepared_walk(inputs, folder / "scan")
    held = {spell.row["establishment_id"] for spell in walk.spells}
    stocked = {row["establishment_id"] for row in december.stock}

    def number(item: RegisterCompany) -> str:
        return identifiers[f"{item.source}:{item.key}"][0]

    first, second = [
        item
        for item in inputs.registers.rows
        if item.source == "biz_register"
        and item.eligible
        and item.activity_text
        and number(item) in held & stocked
    ][:2]
    texts = {first: TEXT_OIL, second: TEXT_QUARRY}
    registers = replace(
        inputs.registers,
        rows=tuple(
            replace(item, activity_text=texts.get(item, item.activity_text))
            for item in inputs.registers.rows
        ),
    )
    identifiers, december, walk = prepared_walk(
        replace(inputs, registers=registers), folder / "built"
    )
    held = {spell.row["establishment_id"] for spell in walk.spells}
    excluded, included = number(first), number(second)
    assert excluded in held and included in held
    return registers, identifiers, december, walk, excluded


def test_prepared_run_reference_and_month_rows(tmp_path: Path, monkeypatch) -> None:
    inputs = inputs_of(tmp_path / "ready", monkeypatch)
    registers, identifiers, december, walk, excluded = one_company_out(inputs, tmp_path)
    parsed = read_rules(
        tmp_path,
        [
            *section_rows(a="mixed"),
            row("text", TEXT_OIL, "excluded", "oil_and_derivatives"),
            row("text", TEXT_QUARRY, "included"),
            row("text", ACTIVITY, "included"),
        ],
    )
    policy = rules.coverage_policy(parsed, registers, identifiers, walk)
    employers = _employers(registers, identifiers)
    classified = classify_coverage(december.stock, employers, policy)
    excluded_jobs = [
        item for item in classified if item["establishment_id"] == excluded
    ]
    assert excluded_jobs
    assert {item["coverage_class"] for item in excluded_jobs} == {"not_measured"}
    kept = [item for item in classified if item["establishment_id"] != excluded]
    assert kept and all(item["coverage_class"] == "covered_private" for item in kept)
    register_keys = {
        identifiers[f"{row.source}:{row.key}"][0]: row.key for row in registers.rows
    }
    with pytest.raises(WorldRefusal, match=r"^PAY_CALIBRATION_POPULATION$"):
        build_reference(
            **inputs.pay,
            stock_folder=tmp_path / "built" / "stock",
            register_keys=register_keys,
            employers=employers,
            policy=policy,
            destination=tmp_path / "pay-excluded",
            input_record=inputs.input_record,
            seed=SEED,
        )
    open_policy = CoveragePolicy(
        True,
        {item.section: False for item in employers},
        dict.fromkeys(policy.job_excluded, False),
    )
    reference = build_reference(
        **inputs.pay,
        stock_folder=tmp_path / "built" / "stock",
        register_keys=register_keys,
        employers=employers,
        policy=open_policy,
        destination=tmp_path / "pay-open",
        input_record=inputs.input_record,
        seed=SEED,
    )
    assert reference.reference
    month_pays_all_but_the_first_company()


def test_undecodable_and_broken_csv_refuse(tmp_path: Path) -> None:
    undecodable = tmp_path / "undecodable.csv"
    undecodable.write_bytes(b"\xff\xfe")
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_file$") as caught:
        rules.read_coverage_rules(undecodable, digest_of(undecodable), ISIC)
    closed(caught, str(undecodable), str(tmp_path))
    broken = tmp_path / "broken.csv"
    broken.write_text(",".join(HEADER) + '\n"unclosed', encoding="utf-8")
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_file$") as csv_caught:
        rules.read_coverage_rules(broken, digest_of(broken), ISIC)
    closed(csv_caught, str(broken), str(tmp_path))


def test_hash_that_is_not_text_refuses(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "coverage.csv", section_rows())
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_hash$") as caught:
        rules.read_coverage_rules(path, None, ISIC)  # type: ignore[arg-type]
    closed(caught, str(path))


def test_handed_walk_and_registers_refuse_without_a_value(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="A"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    walk = walk_of((P_ONE, establishment))

    class BoomSpells:
        def __iter__(self):
            raise RuntimeError(f"{TEXT_OIL} {establishment} {P_ONE} {tmp_path}")

    boom_walk = SpellWalk(BoomSpells(), (), {}, 0, 0, (), 0)  # type: ignore[arg-type]
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_walk$") as walk_caught:
        rules.coverage_policy(parsed, registers, identifiers, boom_walk)
    closed(walk_caught, TEXT_OIL, establishment, P_ONE, str(tmp_path))

    class BoomRows:
        def __iter__(self):
            raise RuntimeError(f"{TEXT_OIL} {establishment} {P_ONE} {tmp_path}")

    boom_registers = replace(registers, rows=BoomRows())  # type: ignore[arg-type]
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_registers$") as reg_caught:
        rules.coverage_policy(parsed, boom_registers, identifiers, walk)
    closed(reg_caught, TEXT_OIL, establishment, P_ONE, str(tmp_path))


def test_bad_identifier_pairs_refuse(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(
        company("SYN-C01", activity=TEXT_OIL, section="A"),
        company("SYN-C02", activity=TEXT_QUARRY, section="A"),
    )
    identifiers = identifiers_for(registers)
    first = identifiers["biz_register:SYN-C01"][0]
    walk = walk_of((P_ONE, first))
    bad_pair = dict(identifiers)
    bad_pair["biz_register:SYN-C01"] = "SYN-E-BAD"  # type: ignore[assignment]
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_mapping$") as caught:
        rules.coverage_policy(parsed, registers, bad_pair, walk)
    closed(caught, first, "SYN-C01", "SYN-E-BAD")
    same = dict(identifiers)
    same["biz_register:SYN-C02"] = same["biz_register:SYN-C01"]
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_mapping$") as dup:
        rules.coverage_policy(parsed, registers, same, walk)
    closed(dup, first, "SYN-C01")


def test_unknown_company_section_refuses(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="Z"))
    identifiers = identifiers_for(registers)
    establishment = identifiers["biz_register:SYN-C01"][0]
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_unresolved$") as caught:
        rules.coverage_policy(
            parsed, registers, identifiers, walk_of((P_ONE, establishment))
        )
    closed(caught, TEXT_OIL, establishment, "SYN-C01")


def test_employer_mapping_that_is_not_a_mapping_refuses() -> None:
    employers = (Employer(CO_A, TEXT_OIL, "A"),)
    stock = (stock_row(P_ONE, CO_A),)
    policy = CoveragePolicy(
        True,
        {"A": False},
        {P_ONE: False},
        [("CO_A", True)],  # type: ignore[arg-type]
    )
    with pytest.raises(WorldRefusal, match=r"^COVERAGE_EMPLOYER_UNRESOLVED$") as caught:
        classify_coverage(stock, employers, policy)
    closed(caught, CO_A, P_ONE)


def test_walk_ids_that_are_not_text_refuse(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="A"))
    identifiers = identifiers_for(registers)
    walk = SpellWalk(
        (
            Spell(
                {
                    "person_id": P_ONE,
                    "establishment_id": 1,
                    "employer_sector": "private",
                },
                "SYN-place",
                1,
                None,
            ),
        ),
        (),
        {},
        0,
        0,
        (),
        0,
    )
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_walk$") as caught:
        rules.coverage_policy(parsed, registers, identifiers, walk)
    closed(caught, TEXT_OIL, P_ONE, str(tmp_path))


def test_walk_company_absent_from_registers_refuses(tmp_path: Path) -> None:
    parsed = read_rules(tmp_path, section_rows())
    registers = registers_for(company("SYN-C01", activity=TEXT_OIL, section="A"))
    identifiers = identifiers_for(registers)
    missing = "SYN-E-MISSING"
    with pytest.raises(WorldRefusal, match=r"^coverage_rules_mapping$") as caught:
        rules.coverage_policy(parsed, registers, identifiers, walk_of((P_ONE, missing)))
    closed(caught, missing, TEXT_OIL, "SYN-C01")
