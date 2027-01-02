"""Assumed person-to-vehicle conversion from three manifest entries."""

from __future__ import annotations

import ast
import inspect
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.mobility_fixtures import FLOW_A, FLOW_B
from custodian.tests.repository_root import repository_root
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.models import FlowCount, MobilityRefusal
from eii_custodian.mobility.traffic import CONVERSION_UNIT, convert_vehicle_trips
from eii_custodian.mobility.vehicle_ratio import vehicle_conversion
from eii_custodian.worldgen.calibration.manifest import (
    Manifest,
    Parameter,
    validate_manifest,
)
from eii_custodian.worldgen.calibration.sweep import settings_for_run, sweep_runs
from eii_custodian.worldgen.calibration.sweep_report import (
    FIGURES,
    Missing,
    RunResult,
    SweepReportError,
    sweep_report,
)

ROOT = repository_root(Path(__file__))
MANIFEST_PATH = ROOT / "custodian/worldgen/calibration_manifest.yaml"
MODULE_PATH = ROOT / "custodian/src/eii_custodian/mobility/vehicle_ratio.py"
KEYS = ("mob.pt_share", "mob.no_vehicle_share", "mob.people_per_vehicle")
COMMITTED = Fraction(17, 30)
CORNER_LOW = Fraction(13, 50)
CORNER_HIGH = Fraction(49, 50)
PEOPLE = (
    FlowCount(FLOW_A, FLOW_B, "weekday", False, 8, 4, Decimal("12.5")),
    FlowCount(FLOW_B, FLOW_A, "weekday", True, 18, 3, Decimal("7.25")),
    FlowCount(FLOW_A, FLOW_B, "friday", False, 9, 2, Decimal("3")),
)
REPORT_BODY = b"""test.alpha:
  status: ASSUMED
  value: middle
  range: [bottom, middle, top]
  sweep: [bottom, middle, top]
"""
OLD_FIGURES = (
    ("covered_share", "share"),
    ("resident_median_band", "band"),
    ("worker_median_band", "band"),
    ("suppressed_unit_share", "share"),
    ("lunch_evening_ratio", "ratio"),
    ("visitor_share", "share"),
    ("event_peak_national_day", "people"),
    ("event_peak_match_day", "people"),
)


def _slices(keys: tuple[str, ...] = KEYS) -> bytes:
    text = MANIFEST_PATH.read_text(encoding="utf-8")
    document = yaml.compose(text, Loader=yaml.SafeLoader)
    assert document is not None
    parts = []
    wanted = set(keys)
    for key, row in document.value:
        if key.value in wanted:
            parts.append(text[key.start_mark.index : row.end_mark.index])
    return "\n".join(parts).encode()


def _manifest(body: bytes | None = None) -> Manifest:
    return validate_manifest(_slices() if body is None else body, ())


def _held(
    *,
    pt: object = "0.05",
    none: object = "0.1",
    people: object = "1.5",
    pt_status: str = "ASSUMED",
    none_status: str = "ASSUMED",
    people_status: str = "ASSUMED",
    drop: str | None = None,
    pt_sweep: tuple[object, ...] = ("0.02", "0.05", "0.1"),
    none_sweep: tuple[object, ...] = ("0", "0.1", "0.25"),
    people_sweep: tuple[object, ...] = ("1.0", "1.5", "2.5"),
) -> Manifest:
    rows = {
        "mob.pt_share": Parameter("mob.pt_share", pt_status, pt, (), pt_sweep),
        "mob.no_vehicle_share": Parameter(
            "mob.no_vehicle_share", none_status, none, (), none_sweep
        ),
        "mob.people_per_vehicle": Parameter(
            "mob.people_per_vehicle", people_status, people, (), people_sweep
        ),
    }
    if drop is not None:
        del rows[drop]
    return Manifest("a" * 64, tuple(sorted(rows.values(), key=lambda item: item.key)))


def _refusal(call, reason: str) -> MobilityRefusal:
    with pytest.raises(MobilityRefusal, match=rf"^{reason}$") as caught:
        call()
    shown = str(caught.value)
    assert shown == reason
    assert caught.value.args == (reason,)
    return caught.value


def _weekday_vehicles(manifest: Manifest) -> Fraction:
    conversion = vehicle_conversion(manifest)
    trips = convert_vehicle_trips(PEOPLE, conversion)
    return sum(
        (row.estimate for row in trips.rows if row.day_type == "weekday"),
        Fraction(0),
    )


def _person_trips() -> Decimal:
    return sum((row.expanded for row in PEOPLE), Decimal(0))


def test_1_committed_ratio_and_outer_corners() -> None:
    document = yaml.safe_load(MANIFEST_PATH.read_bytes())
    people = document["mob.people_per_vehicle"]
    none = document["mob.no_vehicle_share"]
    public = document["mob.pt_share"]
    assert people == {
        "status": "ASSUMED",
        "value": "1.5",
        "range": ["1.0", "2.5"],
        "sweep": ["1.0", "1.5", "2.5"],
    }
    assert none == {
        "status": "ASSUMED",
        "value": "0.1",
        "range": ["0", "0.25"],
        "sweep": ["0", "0.1", "0.25"],
    }
    assert public["value"] == "0.05"
    conversion = vehicle_conversion(_manifest())
    assert conversion.ratio == COMMITTED
    assert type(conversion.ratio) is Fraction
    assert conversion.unit == CONVERSION_UNIT
    convert_vehicle_trips(PEOPLE, conversion)
    low = vehicle_conversion(
        _held(
            pt="0.1",
            none="0.25",
            people="2.5",
            pt_sweep=("0.02", "0.1"),
            none_sweep=("0", "0.25"),
            people_sweep=("1.0", "2.5"),
        )
    )
    high = vehicle_conversion(
        _held(
            pt="0.02",
            none="0",
            people="1.0",
            pt_sweep=("0.02", "0.1"),
            none_sweep=("0", "0.25"),
            people_sweep=("1.0", "2.5"),
        )
    )
    assert low.ratio == CORNER_LOW
    assert high.ratio == CORNER_HIGH
    convert_vehicle_trips(PEOPLE, low)
    convert_vehicle_trips(PEOPLE, high)


@pytest.mark.parametrize("missing", KEYS)
def test_2_each_missing_entry_refuses(missing: str) -> None:
    body = _slices(tuple(key for key in KEYS if key != missing))
    manifest = validate_manifest(body, ())
    _refusal(lambda: vehicle_conversion(manifest), "missing_calibration")
    _refusal(lambda: vehicle_conversion(_held(drop=missing)), "missing_calibration")


@pytest.mark.parametrize(
    "manifest,reason,token",
    [
        (
            _held(
                pt="0.5",
                none="0.5",
                pt_sweep=("0", "0.5", "1"),
                none_sweep=("0", "0.5", "1"),
            ),
            "invalid_probability",
            "0.5",
        ),
        (
            _held(
                pt="0.6",
                none="0.5",
                pt_sweep=("0", "0.6", "1"),
                none_sweep=("0", "0.5", "1"),
            ),
            "invalid_probability",
            "0.6",
        ),
        (
            _held(people="0.99", people_sweep=("0.99", "1.5", "2.5")),
            "invalid_probability",
            "0.99",
        ),
        (
            _held(none="-0.1", none_sweep=("-0.1", "0.1", "0.25")),
            "invalid_probability",
            "-0.1",
        ),
        (_held(pt="nope", pt_sweep=("nope",)), "missing_calibration", "nope"),
        (_held(pt_status="ANCHORED"), "missing_calibration", "ANCHORED"),
        (
            _held(people="3.0", people_sweep=("1.0", "1.5", "2.5")),
            "invalid_probability",
            "3.0",
        ),
    ],
)
def test_3_bad_values_refuse_without_the_value(
    manifest: Manifest, reason: str, token: str
) -> None:
    caught = _refusal(lambda: vehicle_conversion(manifest), reason)
    assert token not in str(caught)
    assert token not in repr(caught)


@pytest.mark.parametrize(
    "value",
    (None, True, 1.5, b"1.5", Decimal("NaN"), Decimal("Infinity"), "NaN", "-Infinity"),
    ids=repr,
)
@pytest.mark.parametrize("name", ("pt", "none", "people"))
def test_3_what_is_no_finite_number_refuses(name: str, value: object) -> None:
    """Each kind alone, beside two good entries, and as an end of a sweep."""
    _refusal(lambda: vehicle_conversion(_held(**{name: value})), "missing_calibration")
    _refusal(
        lambda: vehicle_conversion(_held(**{f"{name}_sweep": ("0", value, "9")})),
        "missing_calibration",
    )


@pytest.mark.parametrize("name", ("pt", "none", "people"))
def test_3_an_entry_without_a_sweep_refuses(name: str) -> None:
    _refusal(
        lambda: vehicle_conversion(_held(**{f"{name}_sweep": ()})),
        "missing_calibration",
    )


def test_3_only_a_manifest_is_read() -> None:
    held = _held()

    class Near(Manifest):
        pass

    near = Near(held.sha256, held.parameters)
    for other in (None, {}, held.parameters, near):
        _refusal(lambda other=other: vehicle_conversion(other), "missing_calibration")


def test_3_whole_and_decimal_numbers_are_read_as_they_are() -> None:
    manifest = _held(pt=Decimal("0.05"), none=0, people=2)
    assert vehicle_conversion(manifest).ratio == Fraction(19, 40)


def test_4_person_rows_stay_and_vehicle_rows_are_exact() -> None:
    conversion = vehicle_conversion(_manifest())
    before = tuple(PEOPLE)
    trips = convert_vehicle_trips(PEOPLE, conversion)
    assert PEOPLE == before
    assert len(trips.rows) == len(PEOPLE)
    for person, vehicle in zip(PEOPLE, trips.rows, strict=True):
        assert vehicle.estimate == Fraction(person.expanded) * conversion.ratio
        assert vehicle.day_type == person.day_type
        assert vehicle.hour == person.hour
        assert vehicle.summer == person.summer
        assert vehicle.origin == str(person.origin_cell)
        assert vehicle.destination == str(person.destination_cell)


def test_5_sweep_moves_vehicle_trips_and_keeps_person_trips() -> None:
    body = _slices()
    parent = validate_manifest(body, ())
    runs, _pinned = sweep_runs(parent)
    person_total = _person_trips()
    default_vehicles = _weekday_vehicles(parent)
    for key in ("mob.people_per_vehicle", "mob.no_vehicle_share"):
        listed = tuple(run for run in runs if run.key == key)
        assert len(listed) == 3
        assert sum(run.is_default for run in listed) == 1
        vehicles = []
        for run in listed:
            changed = validate_manifest(settings_for_run(body, (), run), ())
            vehicles.append((run.value, _weekday_vehicles(changed), run.is_default))
            assert _person_trips() == person_total
        by_value = {str(value): count for value, count, _default in vehicles}
        if key == "mob.people_per_vehicle":
            assert by_value["1.0"] > by_value["1.5"] > by_value["2.5"]
        else:
            assert by_value["0"] > by_value["0.1"] > by_value["0.25"]
        assert any(
            default and count == default_vehicles for _v, count, default in vehicles
        )


def _report_figures(*, vehicle: object = Fraction(40), drop_vehicle: bool = False):
    from eii_custodian.worldgen.calibration.sweep_report import Band

    values = {
        "covered_share": Fraction(1, 2),
        "resident_median_band": Band(2, "middle"),
        "worker_median_band": Band(2, "middle"),
        "suppressed_unit_share": Fraction(1, 4),
        "lunch_evening_ratio": Fraction(3, 2),
        "visitor_share": Fraction(1, 5),
        "event_peak_national_day": 100,
        "event_peak_match_day": 80,
        "weekday_vehicle_trips": vehicle,
    }
    names = [name for name, _unit in FIGURES]
    if drop_vehicle:
        names = [name for name in names if name != "weekday_vehicle_trips"]
    return tuple((name, values[name]) for name in names)


def test_6_report_accepts_the_new_figure_and_keeps_absence() -> None:
    assert FIGURES[:8] == OLD_FIGURES
    assert FIGURES[8] == ("weekday_vehicle_trips", "vehicle_trips")
    parent = validate_manifest(REPORT_BODY, ())
    runs, _pinned = sweep_runs(parent)
    rows = tuple(RunResult(run, _report_figures()) for run in runs)
    report = sweep_report(parent, rows)
    assert report.complete is True
    with pytest.raises(SweepReportError, match=r"^REPORT_FIGURES$"):
        RunResult(runs[0], _report_figures(drop_vehicle=True))
    missing_rows = tuple(
        RunResult(run, _report_figures(vehicle=Missing("incomplete"))) for run in runs
    )
    missing_report = sweep_report(parent, missing_rows)
    vehicle_lines = [
        line for line in missing_report.lines if line.figure == "weekday_vehicle_trips"
    ]
    assert vehicle_lines
    for line in vehicle_lines:
        assert line.run_figure == Missing("incomplete")
        assert line.default_figure == Missing("incomplete")
        assert line.run_figure != 0
        assert line.difference is None
    with pytest.raises(SweepReportError, match=r"^REPORT_VALUE$"):
        RunResult(runs[0], _report_figures(vehicle=Fraction(-1)))


def test_module_holds_no_assumed_number_and_no_default() -> None:
    source = MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float, complex):
            assert node.value in (0, 1)
        if isinstance(node, ast.FunctionDef) and node.name == "vehicle_conversion":
            assert node.args.defaults == []
            assert node.args.kw_defaults == []
    signature = inspect.signature(vehicle_conversion)
    assert list(signature.parameters) == ["manifest"]
    assert signature.parameters["manifest"].default is inspect.Parameter.empty
    text = MANIFEST_PATH.read_text(encoding="utf-8")
    assert "17/30" not in text
    assert "vehicle_trips_per_person" not in text


@given(
    st.decimals(min_value=Decimal("0.02"), max_value=Decimal("0.10"), places=2),
    st.decimals(min_value=Decimal("0"), max_value=Decimal("0.25"), places=2),
    st.decimals(min_value=Decimal("1.0"), max_value=Decimal("2.5"), places=1),
)
def test_property_ratio_is_the_exact_remaining_share(
    pt: Decimal, none: Decimal, people: Decimal
) -> None:
    conversion = vehicle_conversion(
        _held(
            pt=str(pt),
            none=str(none),
            people=str(people),
            pt_sweep=(str(pt),),
            none_sweep=(str(none),),
            people_sweep=(str(people),),
        )
    )
    expected = (1 - Fraction(pt) - Fraction(none)) / Fraction(people)
    assert conversion.ratio == expected
    assert type(conversion.ratio) is Fraction
    convert_vehicle_trips(PEOPLE, conversion)
