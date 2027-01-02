"""Sweep reports over invented manifest text and supplied figures only."""

from contextlib import contextmanager
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction as F
from types import SimpleNamespace

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.manifest import validate_manifest
from eii_custodian.worldgen.calibration.sweep import sweep_runs
from eii_custodian.worldgen.calibration.sweep_report import (
    FIGURES,
    REFUSALS,
    Band,
    Comparison,
    Missing,
    MissingSide,
    RunCounts,
    RunResult,
    SettingMovement,
    SweepReport,
    SweepReportError,
    sweep_report,
)

BODY = b"""test.alpha:
  status: ASSUMED
  value: middle
  range: [bottom, middle, top]
  sweep: [bottom, middle, top]
test.beta:
  status: ASSUMED
  value: left
  range: [left, right]
  sweep: [left, right]
test.gamma:
  status: ASSUMED
  value: only
  range: [only]
  sweep: [only]
sched.block_lunch_start:
  status: ASSUMED
  value: "12:00"
  pinned_to: weekday_lunch
"""
NAMES = (
    ("covered_share", "share"),
    ("resident_median_band", "band"),
    ("worker_median_band", "band"),
    ("suppressed_unit_share", "share"),
    ("lunch_evening_ratio", "ratio"),
    ("visitor_share", "share"),
    ("event_peak_national_day", "people"),
    ("event_peak_match_day", "people"),
    ("weekday_vehicle_trips", "vehicle_trips"),
)


def manifest():
    return validate_manifest(BODY, ())


def figures(**changes):
    values = dict(
        covered_share=F(1, 2),
        resident_median_band=Band(2, "middle"),
        worker_median_band=Band(2, "middle"),
        suppressed_unit_share=F(1, 4),
        lunch_evening_ratio=F(3, 2),
        visitor_share=F(1, 5),
        event_peak_national_day=100,
        event_peak_match_day=80,
        weekday_vehicle_trips=F(40),
    )
    values.update(changes)
    return tuple((name, values[name]) for name, _ in NAMES)


def results():
    runs, _ = sweep_runs(manifest())
    return tuple(RunResult(run, figures()) for run in runs)


def replace_result(rows, index, **changes):
    return (*rows[:index], replace(rows[index], **changes), *rows[index + 1 :])


@contextmanager
def refusal(code):
    caught = SimpleNamespace(value=None)
    try:
        yield caught
    except Exception as error:
        caught.value = error
    assert type(caught.value) is SweepReportError
    assert caught.value.args == (code,)
    assert str(caught.value) == code
    assert caught.value.__cause__ is caught.value.__context__ is None


def test_t1_whole_report_by_hand():
    parent = manifest()
    rows = results()
    rows = replace_result(
        rows,
        0,
        figures=figures(
            covered_share=F(1, 4),
            resident_median_band=Band(1, "bottom"),
            worker_median_band=Band(3, "top"),
            suppressed_unit_share=F(1, 8),
            lunch_evening_ratio=F(1, 2),
            visitor_share=F(1, 10),
            event_peak_national_day=90,
            event_peak_match_day=85,
            weekday_vehicle_trips=F(30),
        ),
    )
    rows = replace_result(
        rows,
        2,
        figures=figures(
            covered_share=F(3, 4),
            resident_median_band=Band(3, "top"),
            worker_median_band=Band(1, "bottom"),
            suppressed_unit_share=F(3, 8),
            lunch_evening_ratio=F(5, 2),
            visitor_share=F(3, 10),
            event_peak_national_day=110,
            event_peak_match_day=75,
            weekday_vehicle_trips=F(50),
        ),
    )
    expected_lines = (
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "covered_share",
            "share",
            F(1, 4),
            F(1, 2),
            F(-1, 4),
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "resident_median_band",
            "band",
            Band(1, "bottom"),
            Band(2, "middle"),
            "lower",
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "worker_median_band",
            "band",
            Band(3, "top"),
            Band(2, "middle"),
            "higher",
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "suppressed_unit_share",
            "share",
            F(1, 8),
            F(1, 4),
            F(-1, 8),
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "lunch_evening_ratio",
            "ratio",
            F(1, 2),
            F(3, 2),
            F(-1),
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "visitor_share",
            "share",
            F(1, 10),
            F(1, 5),
            F(-1, 10),
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "event_peak_national_day",
            "people",
            90,
            100,
            -10,
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "event_peak_match_day",
            "people",
            85,
            80,
            5,
        ),
        Comparison(
            "test.alpha",
            "bottom",
            "middle",
            "weekday_vehicle_trips",
            "vehicle_trips",
            F(30),
            F(40),
            F(-10),
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "covered_share",
            "share",
            F(3, 4),
            F(1, 2),
            F(1, 4),
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "resident_median_band",
            "band",
            Band(3, "top"),
            Band(2, "middle"),
            "higher",
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "worker_median_band",
            "band",
            Band(1, "bottom"),
            Band(2, "middle"),
            "lower",
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "suppressed_unit_share",
            "share",
            F(3, 8),
            F(1, 4),
            F(1, 8),
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "lunch_evening_ratio",
            "ratio",
            F(5, 2),
            F(3, 2),
            F(1),
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "visitor_share",
            "share",
            F(3, 10),
            F(1, 5),
            F(1, 10),
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "event_peak_national_day",
            "people",
            110,
            100,
            10,
        ),
        Comparison(
            "test.alpha", "top", "middle", "event_peak_match_day", "people", 75, 80, -5
        ),
        Comparison(
            "test.alpha",
            "top",
            "middle",
            "weekday_vehicle_trips",
            "vehicle_trips",
            F(50),
            F(40),
            F(10),
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "covered_share",
            "share",
            F(1, 2),
            F(1, 2),
            F(0),
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "resident_median_band",
            "band",
            Band(2, "middle"),
            Band(2, "middle"),
            "same",
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "worker_median_band",
            "band",
            Band(2, "middle"),
            Band(2, "middle"),
            "same",
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "suppressed_unit_share",
            "share",
            F(1, 4),
            F(1, 4),
            F(0),
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "lunch_evening_ratio",
            "ratio",
            F(3, 2),
            F(3, 2),
            F(0),
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "visitor_share",
            "share",
            F(1, 5),
            F(1, 5),
            F(0),
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "event_peak_national_day",
            "people",
            100,
            100,
            0,
        ),
        Comparison(
            "test.beta", "right", "left", "event_peak_match_day", "people", 80, 80, 0
        ),
        Comparison(
            "test.beta",
            "right",
            "left",
            "weekday_vehicle_trips",
            "vehicle_trips",
            F(40),
            F(40),
            F(0),
        ),
    )
    assert FIGURES == NAMES
    assert sweep_report(parent, rows) == SweepReport(
        parent.sha256,
        rows,
        ("sched.block_lunch_start",),
        expected_lines,
        (
            SettingMovement("test.alpha", "figure moved"),
            SettingMovement("test.beta", "no figure moved"),
            SettingMovement("test.gamma", "not compared"),
        ),
        RunCounts(6, 6, 0, 0),
        True,
    )


def test_t2_reversed_results():
    assert sweep_report(manifest(), results()[::-1]) == sweep_report(
        manifest(), results()
    )


@pytest.mark.parametrize(
    "fault,code",
    [
        ("missing", "REPORT_MISSING"),
        ("duplicate", "REPORT_DUPLICATE"),
        ("foreign", "REPORT_RUN"),
        ("parent", "REPORT_PARENT"),
    ],
)
def test_t3_run_inventory(fault, code):
    rows = results()
    if fault == "missing":
        rows = rows[1:]
    elif fault == "duplicate":
        rows += (rows[0],)
    else:
        changed = replace(
            rows[0].run,
            **(
                {"key": "invented.foreign"}
                if fault == "foreign"
                else {"sha256": "a" * 64}
            ),
        )
        rows = replace_result(rows, 0, run=changed)
    with refusal(code):
        sweep_report(manifest(), rows)


@pytest.mark.parametrize(
    "fault", ["omit", "extra", "rename", "duplicate", "reorder", "list", "pair"]
)
def test_t4_closed_figures(fault):
    values = figures()
    if fault == "omit":
        values = values[1:]
    elif fault == "extra":
        values += (("invented.extra", F(0)),)
    elif fault == "rename":
        values = (("invented.rename", F(0)), *values[1:])
    elif fault == "duplicate":
        values = (values[1], *values[1:])
    elif fault == "reorder":
        values = values[::-1]
    elif fault == "list":
        values = list(values)
    else:
        values = (("covered_share",), *values[1:])
    with refusal("REPORT_FIGURES"):
        RunResult(results()[0].run, values)


@pytest.mark.parametrize(
    "name,value",
    [
        ("covered_share", F(-1, 4)),
        ("covered_share", F(5, 4)),
        ("covered_share", 0),
        ("covered_share", True),
        ("covered_share", 0.5),
        ("lunch_evening_ratio", F(-1)),
        ("lunch_evening_ratio", 1),
        ("lunch_evening_ratio", False),
        ("lunch_evening_ratio", float("nan")),
        ("event_peak_national_day", -1),
        ("event_peak_national_day", True),
        ("event_peak_national_day", 1.0),
        ("event_peak_national_day", F(1)),
        ("resident_median_band", (1, "bottom")),
        ("worker_median_band", 1),
        ("visitor_share", None),
        ("visitor_share", ""),
    ],
)
def test_t4_value_types(name, value):
    with refusal("REPORT_VALUE"):
        RunResult(results()[0].run, figures(**{name: value}))


@pytest.mark.parametrize(
    "place,label", [(True, "x"), (1.0, "x"), (-1, "x"), (1, ""), (1, "  "), (1, False)]
)
def test_t4_band_types(place, label):
    with refusal("REPORT_VALUE"):
        Band(place, label)


@pytest.mark.parametrize(
    "reason", ["", "invented.reason", "withheld_more", None, True, ["withheld"]]
)
def test_t4_missing_word(reason):
    with refusal("REPORT_VALUE"):
        Missing(reason)


@pytest.mark.parametrize(
    "values,reason",
    [
        (None, None),
        (None, ""),
        (None, "invented.reason"),
        (None, True),
        ("figures", "refused"),
    ],
)
def test_t4_exclusive_result(values, reason):
    with refusal("REPORT_SHAPE"):
        RunResult(results()[0].run, values, reason)


@pytest.mark.parametrize(
    "field,value",
    [("place", True), ("is_default", 1), ("value", []), ("key", 1), ("sha256", None)],
)
def test_t4_run_shape(field, value):
    with refusal("REPORT_SHAPE"):
        RunResult(replace(results()[0].run, **{field: value}), figures())


def test_t4_run_class():
    with refusal("REPORT_SHAPE"):
        RunResult("invented.run", figures())


def test_t4_immutable():
    row = results()[0]
    with pytest.raises(FrozenInstanceError):
        row.reason = "refused"
    with pytest.raises(TypeError):
        row.figures[0] = ("covered_share", F(0))


@pytest.mark.parametrize(
    "place,label,expected",
    [(1, "bottom", "lower"), (2, "middle", "same"), (9, "top", "higher")],
)
def test_t5_band_direction_only(place, label, expected):
    rows = replace_result(
        results(), 0, figures=figures(resident_median_band=Band(place, label))
    )
    line = sweep_report(manifest(), rows).lines[1]
    assert line.difference == expected
    assert type(line.difference) is str


@pytest.mark.parametrize("band", [(2, "invented.other"), (9, "middle")])
def test_t5_band_label_conflict(band):
    rows = replace_result(
        results(), 0, figures=figures(resident_median_band=Band(*band))
    )
    with refusal("REPORT_BANDS"):
        sweep_report(manifest(), rows)


@pytest.mark.parametrize("word", ["withheld", "incomplete", "not_comparable"])
@pytest.mark.parametrize("side", ["run", "default", "both"])
def test_t6_missing_sides(word, side):
    rows = results()
    missing_figures = figures(covered_share=Missing(word))
    if side in ("run", "both"):
        rows = replace_result(rows, 0, figures=missing_figures)
    if side in ("default", "both"):
        rows = tuple(
            replace(row, figures=missing_figures) if row.run.is_default else row
            for row in rows
        )
    line = sweep_report(manifest(), rows).lines[0]
    expected_missing = tuple(
        MissingSide(which, word)
        for which in ("run", "default")
        if side in (which, "both")
    )
    assert line.difference is None
    assert line.missing == expected_missing
    assert line.run_figure == (Missing(word) if side in ("run", "both") else F(1, 2))
    assert line.default_figure == (
        Missing(word) if side in ("default", "both") else F(1, 2)
    )


@pytest.mark.parametrize("reason", ["refused", "not_made"])
@pytest.mark.parametrize("side", ["run", "default", "both"])
def test_t6_run_reasons(reason, side):
    rows = results()
    rows = tuple(
        replace(row, figures=None, reason=reason)
        if (row.run.is_default and side in ("default", "both"))
        or (not row.run.is_default and side in ("run", "both"))
        else row
        for row in rows
    )
    line = sweep_report(manifest(), rows).lines[0]
    assert line.difference is None
    assert line.missing == tuple(
        MissingSide(which, reason)
        for which in ("run", "default")
        if side in (which, "both")
    )
    assert line.run_figure == (None if side in ("run", "both") else F(1, 2))
    assert line.default_figure == (None if side in ("default", "both") else F(1, 2))


@pytest.mark.parametrize("fault", ["figure", "not_made", "refused", "missing"])
def test_t7_defaults_agree(fault):
    rows = results()
    if fault in ("not_made", "refused"):
        rows = replace_result(rows, 3, figures=None, reason=fault)
    else:
        rows = replace_result(
            rows,
            3,
            figures=figures(
                covered_share=F(1, 4) if fault == "figure" else Missing("withheld")
            ),
        )
    with refusal("REPORT_DEFAULT"):
        sweep_report(manifest(), rows)


@pytest.mark.parametrize(
    "reason,counts,complete",
    [
        ("refused", RunCounts(6, 5, 1, 0), True),
        ("not_made", RunCounts(6, 5, 0, 1), False),
    ],
)
def test_t8_counts(reason, counts, complete):
    rows = replace_result(results(), 0, figures=None, reason=reason)
    report = sweep_report(manifest(), rows)
    assert report.counts == counts
    assert report.complete is complete
    assert report.settings[0].text == "not known"


def test_t8_movement_unknown_overrides_moved():
    rows = replace_result(
        results(), 0, figures=figures(covered_share=Missing("incomplete"))
    )
    rows = replace_result(rows, 2, figures=figures(event_peak_match_day=81))
    report = sweep_report(manifest(), rows)
    assert report.settings == (
        SettingMovement("test.alpha", "not known"),
        SettingMovement("test.beta", "no figure moved"),
        SettingMovement("test.gamma", "not compared"),
    )
    assert report.counts == RunCounts(6, 6, 0, 0)
    assert report.complete is True


@settings(deadline=None)
@given(
    st.fractions(min_value=0, max_value=1),
    st.fractions(min_value=0, max_value=1),
    st.integers(min_value=0),
    st.integers(min_value=0),
)
@example(F(0), F(1), 0, 10**30)
def test_t9_exact_reconstruction(base, value, base_people, run_people):
    base_figures = figures(
        covered_share=base,
        lunch_evening_ratio=base * 7,
        event_peak_national_day=base_people,
    )
    rows = tuple(replace(row, figures=base_figures) for row in results())
    rows = replace_result(
        rows,
        0,
        figures=figures(
            covered_share=value,
            lunch_evening_ratio=value * 7,
            event_peak_national_day=run_people,
        ),
    )
    for line in sweep_report(manifest(), rows).lines:
        if line.unit != "band":
            assert line.default_figure + line.difference == line.run_figure
            assert type(line.difference) is (int if line.unit == "people" else F)


@pytest.mark.parametrize(
    "code", [*sorted(REFUSALS), "invented.secret42", None, True, ["REPORT_VALUE"]]
)
def test_t10_closed_refusal_text(code):
    error = SweepReportError(code)
    expected = code if type(code) is str and code in REFUSALS else "REPORT_SHAPE"
    assert str(error) == expected
    assert error.args == (expected,)
    assert error.__cause__ is error.__context__ is None
    assert "invented" not in repr(error)
    assert not any(char.isdigit() for char in str(error))


def test_t10_report_shape():
    with refusal("REPORT_SHAPE"):
        sweep_report("invented.manifest42", results())
    with refusal("REPORT_SHAPE"):
        sweep_report(manifest(), "invented.results42")
    with refusal("REPORT_SHAPE"):
        sweep_report(manifest(), ("invented.result42",))


def test_empty_sweep():
    parent = validate_manifest(BODY[BODY.index(b"sched.block_lunch_start:") :], ())
    assert sweep_report(parent, ()) == SweepReport(
        parent.sha256,
        (),
        ("sched.block_lunch_start",),
        (),
        (),
        RunCounts(0, 0, 0, 0),
        True,
    )


def test_t3_other_manifest_never_taken():
    rows = results()
    other = validate_manifest(BODY + b"# invented other manifest\n", ())
    other_runs, _ = sweep_runs(other)
    rows = replace_result(rows, 0, run=other_runs[0])
    with pytest.raises(SweepReportError, match=r"^REPORT_(PARENT|RUN)$"):
        sweep_report(manifest(), rows)


@pytest.mark.parametrize(
    "changes",
    [
        {"place": -1},
        {"is_default": True},
        {"value": "invented.value"},
    ],
)
def test_t3_run_metadata(changes):
    rows = results()
    rows = replace_result(rows, 0, run=replace(rows[0].run, **changes))
    with refusal("REPORT_RUN"):
        sweep_report(manifest(), rows)


def test_t4_figures_and_reason_both_valid_but_exclusive():
    with refusal("REPORT_SHAPE"):
        RunResult(results()[0].run, figures(), "refused")


@pytest.mark.parametrize("value", [float("nan"), 1.0])
def test_t4_run_float(value):
    with refusal("REPORT_SHAPE"):
        RunResult(replace(results()[0].run, value=value), figures())


def test_t4_run_decimal_nonfinite():
    from decimal import Decimal

    with refusal("REPORT_SHAPE"):
        RunResult(replace(results()[0].run, value=Decimal("NaN")), figures())


def test_report_has_no_io(monkeypatch):
    import builtins
    from pathlib import Path

    parent, rows = manifest(), results()

    def forbidden(*args, **kwargs):
        raise AssertionError("report attempted IO")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    report = sweep_report(parent, rows)
    assert report.sha256 == parent.sha256
    assert report.visibility == "internal only"


def test_spread_between_seeds_is_not_known():
    report = sweep_report(manifest(), results())
    assert report.seed_spread == "not known"
    with pytest.raises(TypeError):
        replace(report, seed_spread="known")
    with pytest.raises(FrozenInstanceError):
        report.seed_spread = "known"
    assert "effect" not in repr(report)


def test_setting_with_only_its_default_is_not_compared():
    texts = {row.key: row.text for row in sweep_report(manifest(), results()).settings}
    assert texts == {
        "test.alpha": "no figure moved",
        "test.beta": "no figure moved",
        "test.gamma": "not compared",
    }


@pytest.mark.parametrize("word", ["withheld", "incomplete", "not_comparable"])
def test_t4_missing_allowed_for_every_unit(word):
    rows = results()
    all_missing = tuple((name, Missing(word)) for name, _ in NAMES)
    report = sweep_report(
        manifest(), tuple(replace(row, figures=all_missing) for row in rows)
    )
    assert all(line.difference is None for line in report.lines)
    assert all(
        line.missing == (MissingSide("run", word), MissingSide("default", word))
        for line in report.lines
    )


def test_t10_upstream_sweep_refusal_closed():
    parent = validate_manifest(
        BODY.replace(
            b"sweep: [bottom, middle, top]", b"sweep: [bottom, bottom, middle, top]"
        ),
        (),
    )
    with refusal("REPORT_SHAPE") as caught:
        sweep_report(parent, ())
    assert caught.value.__cause__ is caught.value.__context__ is None


def test_t10_results_container():
    with refusal("REPORT_SHAPE"):
        sweep_report(manifest(), iter(results()))
