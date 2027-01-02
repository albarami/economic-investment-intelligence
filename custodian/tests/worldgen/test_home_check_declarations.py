"""The written declarations of the residence checks; invented inputs only."""

from __future__ import annotations

import re
from dataclasses import astuple, fields, replace
from fractions import Fraction as F

import pytest

from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen import fit_inputs as assembling
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.residence.check_declarations import (
    HOME_CHECK_IDS,
    HomeCheckDeclaration,
    declare_home_checks,
)
from eii_custodian.worldgen.wages.check_declarations import (
    PAY_CHECK_IDS,
    PayCheckDeclaration,
    declare_pay_checks,
)

GRANT = SandboxGrant(frozenset({"invented"}), "invented")
NAMES = tuple(field.name for field in fields(HomeCheckDeclaration))
# One pair that passes and one that fails, for each check that takes a handed number.
HANDED = {
    "F7": (((F(1, 2),), (F(1, 2),)), ((F(3, 4),), (F(1, 2),))),
    "F8": (((F(1, 2),), (F(1, 2),)), ((F(3, 4),), (F(1, 2),))),
    "F14": (((F(0),), (F(0),)), ((F(1),), (F(0),))),
    "UNKNOWN_HOUSING": (
        ((F(99, 100), F(1, 100)), (fit.FIT_RESOLVED_MIN, fit.FIT_UNKNOWN_LIMIT)),
        ((F(99, 100), F(1, 50)), (fit.FIT_RESOLVED_MIN, fit.FIT_UNKNOWN_LIMIT)),
    ),
}


def _evaluate(plan: fit.FitPlan, inputs: fit.FitInputs) -> fit.FitSummary:
    return fit.evaluate_fit(
        plan, inputs, grant=GRANT, needed_mounts=GRANT.mounts, needed_role=GRANT.role
    )


def _entry(check_id: str) -> fit.CheckEntry:
    return next(row for row in fit.load_roster() if row.check_id == check_id)


def test_there_is_one_declaration_for_each_check_and_none_twice() -> None:
    declared = declare_home_checks()
    assert tuple(row.check_id for row in declared) == HOME_CHECK_IDS
    assert len(set(HOME_CHECK_IDS)) == len(HOME_CHECK_IDS) == 10
    assert not set(HOME_CHECK_IDS) & {*PAY_CHECK_IDS, *fit.DRAWN_FAMILIES}
    for row in declared:
        entry = _entry(row.check_id)
        assert type(row) is HomeCheckDeclaration
        assert (row.method, row.tolerance_ref) == (entry.method, entry.tolerance_ref)


def test_no_declaration_holds_a_tolerance_a_target_or_a_place_holder() -> None:
    words = " ".join(word for row in declare_home_checks() for word in astuple(row))
    for name in ("percent", "%", "1,000", "0.1", "declared_final_universe"):
        assert name not in words
    # Only the names of records, documents and checks may hold another number.
    plain = re.sub(r"(?:decision|document) ?\d+[\w.-]*|s4t03\S+|F\d+", "", words)
    assert set(re.findall(r"\d+(?:[.-]\d+)?", plain)) == {"2025-12", "2025", "2020"}


@pytest.mark.parametrize("name", NAMES)
def test_an_empty_word_is_refused(name: str) -> None:
    for word in ("", " ", " x"):
        with pytest.raises(Exception, match=r"^FIT_SPEC_MISSING$"):
            replace(declare_home_checks()[0], **{name: word})


@pytest.mark.parametrize("check_id", HANDED)
@pytest.mark.parametrize("passes", [True, False])
def test_a_check_is_judged_only_beside_its_declaration(
    check_id: str, passes: bool
) -> None:
    observed, target = HANDED[check_id][0 if passes else 1]
    evidence = fit.FixedEvidence(
        check_id, observed, target, 1000, declaration=_entry(check_id)
    )
    alone = _evaluate(
        fit.prepare_fit(fit.load_roster()), fit.FitInputs(fixed=(evidence,))
    )
    assert alone.checks == ()
    assert fit.FitGapRow(check_id, "MISSING_DECLARATIONS") in alone.gaps
    homes = declare_home_checks()
    beside = _evaluate(
        fit.prepare_fit(fit.load_roster(), home_checks=homes),
        fit.FitInputs(fixed=(evidence,), home_checks=homes),
    )
    assert [(row.check_id, row.passed) for row in beside.checks] == [(check_id, passes)]


def test_the_pay_declarations_do_not_speak_for_the_homes() -> None:
    evidence = fit.FixedEvidence("F14", (F(0),), (F(0),), declaration=_entry("F14"))
    pay = declare_pay_checks()
    summary = _evaluate(
        fit.prepare_fit(fit.load_roster(), pay_checks=pay),
        fit.FitInputs(fixed=(evidence,), pay_checks=pay),
    )
    assert summary.checks == ()


def test_a_refusal_is_no_gap_without_declarations() -> None:
    """A share above one may not be judged at all, and that is never covered."""
    bad = fit.FixedEvidence("F7", (F(2),), (F(1),), 1000, declaration=_entry("F7"))
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_UNDEFINED$"):
        _evaluate(fit.prepare_fit(fit.load_roster()), fit.FitInputs(fixed=(bad,)))


class _Agrees:
    """It says of everything that it is the same."""

    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        return True


def _wrong() -> dict[str, object]:
    rows = declare_home_checks()
    plain = PayCheckDeclaration(*astuple(rows[0]))
    wrong: dict[str, object] = {
        "one less": rows[:-1],
        "one twice": (*rows, rows[0]),
        "another order": (rows[1], rows[0], *rows[2:]),
        "a list": list(rows),
        "one alone": rows[0],
        "none of them": (),
        "the type of the pay": (plain, *rows[1:]),
        "one that agrees with all": (_Agrees(), *rows[1:]),
    }
    for name in NAMES:
        changed = replace(rows[3], **{name: getattr(rows[3], name) + "x"})
        wrong[f"another {name}"] = (*rows[:3], changed, *rows[4:])
    return wrong


@pytest.mark.parametrize("name", _wrong())
def test_the_plan_takes_none_or_exactly_the_ten(name: str) -> None:
    roster = fit.load_roster()
    assert fit.prepare_fit(roster).home_checks is None
    rows = declare_home_checks()
    assert fit.prepare_fit(roster, home_checks=rows).home_checks == rows
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(roster, home_checks=_wrong()[name])  # type: ignore[arg-type]


def test_the_evidence_carries_the_words_that_the_plan_has_frozen() -> None:
    rows, roster = declare_home_checks(), fit.load_roster()
    with_words, without = fit.prepare_fit(roster, home_checks=rows), None
    for plan, held in (
        (with_words, without),
        (fit.prepare_fit(roster), rows),
        (with_words, rows[:-1]),
    ):
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
            _evaluate(plan, fit.FitInputs(home_checks=held))
    assert _evaluate(with_words, fit.FitInputs(home_checks=rows)).checks == ()


def test_another_word_is_another_hash_of_the_plan() -> None:
    rows, roster = declare_home_checks(), fit.load_roster()
    plan = fit.prepare_fit(roster, home_checks=rows)
    hashes = {fidelity._declaration_hash(plan)}
    hashes.add(fidelity._declaration_hash(fit.prepare_fit(roster)))
    for name in NAMES:
        changed = replace(rows[0], **{name: getattr(rows[0], name) + "x"})
        hashes.add(
            fidelity._declaration_hash(replace(plan, home_checks=(changed, *rows[1:])))
        )
    assert len(hashes) == 2 + len(NAMES)


def test_the_assembled_evidence_carries_the_declarations_or_refuses() -> None:
    rows = declare_home_checks()
    assert assembling.fit_inputs().home_checks is None
    assert assembling.fit_inputs(home_checks=rows).home_checks == rows
    for wrong in (list(rows), (rows[0], "invented"), declare_pay_checks()):
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
            assembling.fit_inputs(home_checks=wrong)  # type: ignore[arg-type]
