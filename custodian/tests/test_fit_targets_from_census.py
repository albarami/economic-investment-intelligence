"""F3 works its housing target out from the census rows. Every row is invented."""

from dataclasses import fields, replace
from decimal import Decimal as D
from fractions import Fraction as F
from types import SimpleNamespace

import pytest
from custodian.tests.test_calibration_fit_guards import evaluate
from custodian.tests.worldgen.test_residents_inputs import _level, _night, _zone

from eii_custodian.conformance.locate import repository_root
from eii_custodian.worldgen.calibration import fit, fit_report
from eii_custodian.worldgen.residence.parameters import HomesParameters, read_parameters
from eii_custodian.worldgen.residence.people import PeopleTable, ResidentCount

MA, MB = "SYN-MA", "SYN-MB"
Z1, Z2, Z3 = "SYN-Z1", "SYN-Z2", "SYN-Z3"
FAMILY, LABOUR, INSTITUTION = (
    "family_housing",
    "labour_accommodation",
    "institution",
)
CENSUS = "census_hh_type_2020"
# Decision 0219, the invented example. These numbers are written, never worked
# out by the code under test. Order: family housing, labour accommodation,
# institution.
NIGHT_MA = (600, 300, 100)
NIGHT_MB = (1, 1, 0)
DRIFT_0_MA = (600, 300, 100)
DRIFT_0_MB = (3, 2, 0)
DRIFT_5_MA = (550, 350, 100)
DRIFT_5_MB = (2, 3, 0)
DRIFT_M5_MA = (650, 250, 100)
DRIFT_M5_MB = (3, 2, 0)
MANIFEST = repository_root() / "custodian/worldgen/calibration_manifest.yaml"
BASE = read_parameters(MANIFEST)


def _source(**change):
    chain = fit.SourceChain(
        "pop_muni", "syn", "syn", "syn", "2026-01-01", "a" * 64, "2025", "syn", "1"
    )
    return replace(chain, **change)


def _census_chain(**change):
    chain = fit.SourceChain(
        CENSUS, "syn", "syn", "syn", "2026-01-01", "b" * 64, "2020", "syn", "1"
    )
    return replace(chain, **change)


def _people(zone, activity, people, housing=FAMILY, sector="private"):
    work = ("1", sector) if activity == "employed" else (None, None)
    return ResidentCount(zone, housing, activity, *work, people)


def _row(municipality, indicator, value, **change):
    row = _level(municipality, indicator, D(value), change.pop("period", "2025"))
    return {**row, "source_id": "pop_muni", **change}


def _census(municipality, household_type, value, **change):
    row = _night(
        municipality,
        household_type,
        D(value),
        change.pop("period", "2020"),
    )
    return {**row, "source_id": CENSUS, **change}


def _nights(municipality, counts, period="2020"):
    kinds = ("households", "labour_camps", "public_housing")
    return tuple(
        _census(municipality, kind, n, period=period)
        for kind, n in zip(kinds, counts, strict=True)
    )


def _cells(zone, counts, employed):
    family, labour, institution = counts
    remaining = employed
    built = []
    for kind, total in (
        (LABOUR, labour),
        (FAMILY, family),
        (INSTITUTION, institution),
    ):
        if total == 0:
            continue
        work = min(total, remaining)
        rest = total - work
        remaining -= work
        if work:
            built.append(_people(zone, "employed", work, kind))
        if rest:
            built.append(_people(zone, "not_employed_or_student", rest, kind))
    return tuple(built)


ROWS = (
    _row(MA, "residents", 1000),
    _row(MA, "employed", 700),
    _row(MB, "residents", 5),
    _row(MB, "employed", 3),
    _row(MA, "residents", 900, period="2020"),
)
ZONES = (_zone(Z1, MA), _zone(Z2, MA), _zone(Z3, MB))
NIGHTS = (*_nights(MA, NIGHT_MA), *_nights(MB, NIGHT_MB))
CELLS_0 = (
    *_cells(Z1, (400, 200, 50), 400),
    *_cells(Z2, (200, 100, 50), 300),
    *_cells(Z3, DRIFT_0_MB, 3),
)
CELLS_5 = (
    *_cells(Z1, (350, 250, 50), 400),
    *_cells(Z2, (200, 100, 50), 300),
    *_cells(Z3, DRIFT_5_MB, 3),
)
CELLS_M5 = (
    *_cells(Z1, (450, 150, 50), 400),
    *_cells(Z2, (200, 100, 50), 300),
    *_cells(Z3, DRIFT_M5_MB, 3),
)


def _plan():
    return fit.prepare_fit(fit.load_roster())


def _entries(*names):
    return tuple(e for e in fit.load_roster() if e.check_id in names)


def _housing(**change):
    whole = fit.HousingRows(NIGHTS, _census_chain(), BASE)
    return replace(whole, **change)


def _evidence(**change):
    whole = fit.PeopleEvidence(
        table=PeopleTable(CELLS_0, None),
        population_rows=ROWS,
        zone_rows=ZONES,
        source=_source(),
        declarations=_entries("F1", "F2", "F3"),
        housing=_housing(),
    )
    return replace(whole, **change)


def _open(monkeypatch):
    opened = fit.WITHHELD - {"F3"}
    monkeypatch.setattr(fit, "WITHHELD", opened)
    monkeypatch.setattr(fit_report, "WITHHELD", opened)


def _found(summary):
    found = {r.check_id: r.passed for r in summary.checks}
    found |= {
        r.check_id: r.gap_reason
        for r in summary.gaps
        if r.check_id in ("F1", "F2", "F3")
    }
    return found


def _verdict(evidence):
    return _found(evaluate(_plan(), fit.FitInputs(people=evidence)))


def _gap(summary, check):
    return next(row.gap_reason for row in summary.gaps if row.check_id == check)


def test_t1_drift_nought_passes_and_row_order_and_another_year_change_nothing(
    monkeypatch,
):
    _open(monkeypatch)
    assert _verdict(_evidence()) == {"F1": True, "F2": True, "F3": True}
    other_year = (*NIGHTS, *_nights(MA, (9, 9, 9), period="2015"))
    shuffled = _evidence(
        population_rows=ROWS[::-1],
        zone_rows=ZONES[::-1],
        table=PeopleTable(CELLS_0[::-1], None),
        housing=_housing(rows=other_year[::-1]),
    )
    assert _verdict(shuffled) == {"F1": True, "F2": True, "F3": True}


@pytest.mark.parametrize(
    "drift,own,other,own_cells,other_cells",
    [
        ("5", DRIFT_5_MA, DRIFT_0_MA, CELLS_5, CELLS_0),
        ("-5", DRIFT_M5_MA, DRIFT_0_MA, CELLS_M5, CELLS_0),
    ],
    ids=["plus_five", "minus_five"],
)
def test_t2_each_drift_passes_with_its_own_row_and_fails_with_the_other(
    monkeypatch, drift, own, other, own_cells, other_cells
):
    _open(monkeypatch)
    params = replace(BASE, housing_split_drift=drift)
    matching = _evidence(
        table=PeopleTable(own_cells, None),
        housing=_housing(parameters=params),
    )
    crossed = _evidence(
        table=PeopleTable(other_cells, None),
        housing=_housing(parameters=params),
    )
    assert own != other
    assert _verdict(matching)["F3"] is True
    assert _verdict(crossed)["F3"] is False


def _shift(cells, zone, source, dest, activity):
    found = []
    moved = False
    for cell in cells:
        if (
            not moved
            and cell.zone == zone
            and cell.housing == source
            and cell.activity == activity
            and cell.people > 0
        ):
            found.append(replace(cell, people=cell.people - 1))
            moved = True
        elif cell.zone == zone and cell.housing == dest and cell.activity == activity:
            found.append(replace(cell, people=cell.people + 1))
        else:
            found.append(cell)
    return tuple(cell for cell in found if cell.people)


def test_t3_one_person_in_another_class_fails_f3_alone(monkeypatch):
    _open(monkeypatch)
    cells = _shift(CELLS_0, Z1, LABOUR, FAMILY, "employed")
    assert _verdict(_evidence(table=PeopleTable(cells, None))) == {
        "F1": True,
        "F2": True,
        "F3": False,
    }


def test_t4_equal_country_sums_do_not_hide_a_swap_between_places(monkeypatch):
    _open(monkeypatch)
    # Drift 0: MA 600/300/100, MB 3/2/0. Move one MA labour to family and one
    # MB family to labour. Country sums stay 603, 302, 100.
    cells = _shift(CELLS_0, Z1, LABOUR, FAMILY, "employed")
    cells = _shift(cells, Z3, FAMILY, LABOUR, "employed")
    table = PeopleTable(cells, None)
    found = _verdict(_evidence(table=table))
    assert found["F1"] is True
    assert found["F2"] is True
    assert found["F3"] is False


def test_t5_a_class_the_table_does_not_hold_fails_as_nought(monkeypatch):
    _open(monkeypatch)
    cells = tuple(cell for cell in CELLS_0 if cell.housing != INSTITUTION)
    found = _verdict(_evidence(table=PeopleTable(cells, None)))
    assert found["F3"] is False


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"housing": _housing(source=None)}, "MISSING_DECLARATIONS"),
        (
            {"housing": _housing(source=_census_chain(source_id="other"))},
            "MISSING_DECLARATIONS",
        ),
        (
            {"housing": _housing(source=_census_chain(period="2015"))},
            "MISMATCHED_PERIOD",
        ),
    ],
    ids=["chain_absent", "other_source", "period_2015"],
)
def test_t6_census_chain_gaps_leave_f1_and_f2(monkeypatch, change, reason):
    _open(monkeypatch)
    found = _verdict(_evidence(**change))
    assert found["F1"] is True
    assert found["F2"] is True
    assert found["F3"] == reason


@pytest.mark.parametrize(
    "change",
    [
        {
            "housing": _housing(
                rows=tuple({**row, "source_id": "other"} for row in NIGHTS)
            )
        },
        {"housing": _housing(rows=list(NIGHTS))},
        {"housing": _housing(parameters=SimpleNamespace(housing_split_drift="0"))},
        {"housing": _housing(rows=NIGHTS[:-1])},
        {
            "housing": _housing(
                rows=tuple(row for row in NIGHTS if row["municipality_code"] == MA)
            )
        },
        {"housing": _housing(rows=(*NIGHTS, NIGHTS[0]))},
        {"housing": _housing(parameters=replace(BASE, housing_split_drift="-40"))},
    ],
    ids=[
        "row_of_another_source",
        "rows_as_a_list",
        "parameters_of_another_kind",
        "class_left_out",
        "municipality_left_out",
        "row_twice",
        "share_below_nought",
    ],
)
def test_t6_census_refusals_are_fit_input(monkeypatch, change):
    _open(monkeypatch)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as error:
        _verdict(_evidence(**change))
    assert error.value.__cause__ is None
    text = str(error.value)
    assert text == "FIT_INPUT"
    assert MA not in text and MB not in text
    assert not any(ch.isdigit() for ch in text)


def test_t6_compatibility_and_population_source_hold_for_all_three(monkeypatch):
    _open(monkeypatch)
    for change, reason in (
        ({"source": None}, "MISSING_DECLARATIONS"),
        ({"source": _source(period="2020")}, "MISMATCHED_PERIOD"),
        ({"compatibility": fit.Compatibility(period=False)}, "MISMATCHED_PERIOD"),
    ):
        assert _verdict(_evidence(**change)) == {
            "F1": reason,
            "F2": reason,
            "F3": reason,
        }


def test_t7_f3_without_declaration_or_housing_is_a_gap_alone(monkeypatch):
    _open(monkeypatch)
    without_decl = _verdict(_evidence(declarations=_entries("F1", "F2")))
    without_housing = _verdict(_evidence(housing=None))
    (entry,) = _entries("F3")
    assert without_decl == {"F1": True, "F2": True, "F3": entry.gap}
    assert without_housing == {"F1": True, "F2": True, "F3": entry.gap}


def test_t8_the_door_stays_shut_and_opens_only_when_f3_leaves_withheld(monkeypatch):
    right = evaluate(_plan(), fit.FitInputs(people=_evidence()))
    wrong_cells = _shift(CELLS_0, Z1, LABOUR, FAMILY, "employed")
    wrong = evaluate(
        _plan(),
        fit.FitInputs(people=_evidence(table=PeopleTable(wrong_cells, None))),
    )
    assert _found(right)["F3"] == "UNCONFIRMED_MAPPING"
    assert _found(wrong)["F3"] == "UNCONFIRMED_MAPPING"
    assert all(row.check_id != "F3" for row in right.checks)
    assert all(row.check_id != "F3" for row in wrong.checks)
    (entry,) = _entries("F3")
    forged = replace(
        right,
        checks=(*right.checks, fit.FitCheckRow("F3", entry.tolerance_ref, True)),
        gaps=tuple(row for row in right.gaps if row.check_id != "F3"),
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REPORT_VALUE_LEAK$"):
        fit_report.report_document(forged)
    _open(monkeypatch)
    opened = evaluate(_plan(), fit.FitInputs(people=_evidence()))
    assert _found(opened)["F3"] is True
    document = fit_report.report_document(opened)
    assert any(
        row["check_id"] == "F3" and row["passed"] is True for row in document["checks"]
    )


@pytest.mark.parametrize("target", [1, 2], ids=["equal", "unequal"])
@pytest.mark.parametrize("opened", [False, True], ids=["shut", "open"])
def test_t9_a_handed_target_for_f3_stays_a_gap(monkeypatch, target, opened):
    if opened:
        _open(monkeypatch)
    (entry,) = _entries("F3")
    handed = fit.FixedEvidence("F3", (F(1),), (F(target),), declaration=entry)
    summary = evaluate(_plan(), fit.FitInputs(fixed=(handed,)))
    assert all(row.check_id != "F3" for row in summary.checks)
    assert _gap(summary, "F3") == entry.gap


@pytest.mark.parametrize("opened", [False, True], ids=["shut", "open"])
def test_t9_a_handed_target_beside_the_rows_refuses(monkeypatch, opened):
    if opened:
        _open(monkeypatch)
    (entry,) = _entries("F3")
    handed = fit.FixedEvidence("F3", (F(1),), (F(1),), declaration=entry)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        evaluate(_plan(), fit.FitInputs(fixed=(handed,), people=_evidence()))


def test_t10_printed_forms_show_no_number_and_no_name(monkeypatch):
    _open(monkeypatch)
    housing = _housing()
    evidence = _evidence()
    assert repr(housing) == object.__repr__(housing)
    assert repr(evidence) == object.__repr__(evidence)
    names = {field.name for field in fields(housing)}
    assert names == {"rows", "source", "parameters"}
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as error:
        _verdict(_evidence(housing=_housing(rows=list(NIGHTS))))
    printed = str(error.value)
    assert printed == "FIT_INPUT"
    assert MA not in printed and "1000" not in printed


def test_housing_rows_is_frozen():
    housing = _housing()
    with pytest.raises(AttributeError):
        housing.rows = ()
    assert type(housing.parameters) is HomesParameters
