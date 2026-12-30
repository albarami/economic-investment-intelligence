"""Exact checks work their target out from published rows. Every row is invented."""

from dataclasses import fields, replace
from decimal import Decimal as D
from fractions import Fraction as F
from types import SimpleNamespace

import pytest
from custodian.tests.test_calibration_fit_guards import evaluate
from custodian.tests.worldgen.test_residents_inputs import _level, _zone

from eii_custodian.worldgen.calibration import fit, fit_report
from eii_custodian.worldgen.residence.people import PeopleTable, ResidentCount

MA, MB = "SYN-MA", "SYN-MB"
Z1, Z2, Z3 = "SYN-Z1", "SYN-Z2", "SYN-Z3"
HANDED = ("F1", "F2", "F3", "F4", "F5", "F16", "F20")
WITHOUT_OWN_EVIDENCE = ("F3", "F4", "F5", "F16", "F20")


def _source(**change):
    chain = fit.SourceChain(
        "pop_muni", "syn", "syn", "syn", "2026-01-01", "a" * 64, "2025", "syn", "1"
    )
    return replace(chain, **change)


def _people(zone, activity, people, housing="family_housing", sector="private"):
    work = ("1", sector) if activity == "employed" else (None, None)
    return ResidentCount(zone, housing, activity, *work, people)


def _row(municipality, indicator, value, **change):
    row = _level(municipality, indicator, D(value), change.pop("period", "2025"))
    return {**row, "source_id": "pop_muni", **change}


CELLS = (
    _people(Z1, "employed", 4),
    _people(Z1, "not_employed_or_student", 3),
    _people(Z2, "employed", 2, "labour_accommodation", "other"),
    _people(Z3, "employed", 5),
    _people(Z3, "not_employed_or_student", 6),
)
# By hand: SYN-MA holds Z1 and Z2, so 4 + 3 + 2 = 9 residents and 4 + 2 = 6
# employed; SYN-MB holds Z3, so 5 + 6 = 11 residents and 5 employed.
ROWS = (
    _row(MA, "residents", 9),
    _row(MA, "employed", 6),
    _row(MB, "residents", 11),
    _row(MB, "employed", 5),
    _row(MA, "residents", 8, period="2020"),
)
ZONES = (_zone(Z1, MA), _zone(Z2, MA), _zone(Z3, MB))


def _plan():
    return fit.prepare_fit(fit.load_roster())


def _entries(*names):
    return tuple(e for e in fit.load_roster() if e.check_id in names)


def _evidence(**change):
    whole = fit.PeopleEvidence(
        table=PeopleTable(CELLS, None),
        population_rows=ROWS,
        zone_rows=ZONES,
        source=_source(),
        declarations=_entries("F1", "F2"),
    )
    return replace(whole, **change)


def _verdict(evidence):
    summary = evaluate(_plan(), fit.FitInputs(people=evidence))
    found = {r.check_id: r.passed for r in summary.checks}
    found |= {
        r.check_id: r.gap_reason for r in summary.gaps if r.check_id in ("F1", "F2")
    }
    return found


@pytest.mark.parametrize("target", [1, 2], ids=["equal", "unequal"])
@pytest.mark.parametrize("check", HANDED)
def test_a_handed_target_is_a_gap(check, target):
    (entry,) = _entries(check)
    handed = fit.FixedEvidence(check, (F(1),), (F(target),), declaration=entry)
    summary = evaluate(_plan(), fit.FitInputs(fixed=(handed,)))
    assert summary.checks == ()
    assert fit.FitGapRow(check, "MISSING_DECLARATIONS") in summary.gaps


@pytest.mark.parametrize("check", WITHOUT_OWN_EVIDENCE)
def test_the_report_refuses_a_verdict_without_its_own_evidence(check):
    summary = evaluate(_plan(), fit.FitInputs())
    (entry,) = _entries(check)
    forged = replace(
        summary,
        checks=(fit.FitCheckRow(check, entry.tolerance_ref, True),),
        gaps=tuple(row for row in summary.gaps if row.check_id != check),
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.report_document(forged)


def test_the_rows_themselves_give_the_target():
    assert _verdict(_evidence()) == {"F1": True, "F2": True}
    assert _verdict(_evidence(population_rows=ROWS[::-1], zone_rows=ZONES[::-1])) == {
        "F1": True,
        "F2": True,
    }


@pytest.mark.parametrize(
    "index,row,expected",
    [
        (0, _row(MA, "residents", 10), {"F1": False, "F2": True}),
        (3, _row(MB, "employed", 4), {"F1": True, "F2": False}),
    ],
    ids=["residents", "employed"],
)
def test_one_person_more_or_fewer_fails_its_own_check(index, row, expected):
    rows = (*ROWS[:index], row, *ROWS[index + 1 :])
    assert _verdict(_evidence(population_rows=rows)) == expected


def test_equal_national_totals_do_not_hide_a_swap_between_places():
    cells = (replace(CELLS[0], people=5), *CELLS[1:3], replace(CELLS[3], people=4))
    table = PeopleTable((*cells, CELLS[4]), None)
    assert _verdict(_evidence(table=table)) == {"F1": False, "F2": False}


def test_a_place_without_people_in_the_world_fails():
    assert _verdict(_evidence(table=PeopleTable(CELLS[:3], None))) == {
        "F1": False,
        "F2": False,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"population_rows": tuple(r for r in ROWS if r["municipality_code"] == MA)},
        {"population_rows": tuple({**r, "period": "2024"} for r in ROWS)},
        {"population_rows": (*ROWS, ROWS[0])},
        {"population_rows": ({**ROWS[0], "source_id": "other"}, *ROWS[1:])},
        {"population_rows": list(ROWS)},
        {"zone_rows": ZONES[:2]},
        {"zone_rows": (*ZONES, ZONES[0])},
        {"zone_rows": (*ZONES, _zone("SYN-Z4", "SYN-MC"))},
        {"table": PeopleTable((*CELLS, CELLS[0]), None)},
        {"table": PeopleTable((*CELLS, _people("SYN-Z9", "employed", 1)), None)},
        {"table": PeopleTable((replace(CELLS[0], people=True), *CELLS[1:]), None)},
        {"table": CELLS},
    ],
    ids=[
        "place_left_out",
        "another_year",
        "row_twice",
        "another_source",
        "rows_not_fixed",
        "zone_left_out",
        "zone_twice",
        "place_without_level",
        "cell_twice",
        "unknown_zone",
        "truth_value_as_count",
        "not_a_people_table",
    ],
)
def test_rows_that_cannot_carry_a_target_refuse(change):
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as error:
        _verdict(_evidence(**change))
    assert error.value.__cause__ is None
    assert error.value.__context__ is None or error.value.__suppress_context__


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"source": None}, "MISSING_DECLARATIONS"),
        ({"source": _source(sha256="a")}, "MISSING_DECLARATIONS"),
        ({"source": _source(source_id="other")}, "MISSING_DECLARATIONS"),
        ({"source": _source(period="2020")}, "MISMATCHED_PERIOD"),
        (
            {"compatibility": fit.Compatibility(period=False)},
            "MISMATCHED_PERIOD",
        ),
    ],
    ids=["none", "hash", "other", "period", "incompatible"],
)
def test_an_incomplete_source_leaves_both_checks_open(change, reason):
    assert _verdict(_evidence(**change)) == {"F1": reason, "F2": reason}


@pytest.mark.parametrize("missing,held", [("F1", "F2"), ("F2", "F1")])
def test_a_check_without_its_declaration_stays_open_alone(missing, held):
    assert _verdict(_evidence(declarations=_entries(held))) == {
        held: True,
        missing: "MISSING_DECLARATIONS",
    }


@pytest.mark.parametrize("check", ["F1", "F2"])
def test_a_handed_target_beside_the_rows_refuses(check):
    (entry,) = _entries(check)
    handed = fit.FixedEvidence(check, (F(1),), (F(1),), declaration=entry)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        evaluate(_plan(), fit.FitInputs(fixed=(handed,), people=_evidence()))


def test_evidence_of_another_kind_refuses():
    whole = _evidence()
    look_alike = SimpleNamespace(
        **{field.name: getattr(whole, field.name) for field in fields(whole)}
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        _verdict(look_alike)


def test_the_evidence_shows_no_number():
    evidence = _evidence()
    assert repr(evidence) == object.__repr__(evidence)
