"""Document 05 §16. Invented pre-panel trips and public totals only."""

import ast
import sys
from dataclasses import fields, replace
from decimal import Decimal, localcontext
from fractions import Fraction as F
from importlib.util import resolve_name
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.models import FrameCell, TripStart
from eii_custodian.worldgen import holdouts
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.selection import SourceChain
from eii_custodian.worldgen.employment import constants

ROOT = repository_root(Path(__file__))
SRC = ROOT / "custodian/src/eii_custodian"
REGULAR = ("weekday", "regular")
SUMMER = ("weekday", "summer")
FRIDAY = ("friday", "regular")
ACCIDENT = SourceChain(
    "accident",
    "Invented publisher",
    "Invented accident counts",
    "Invented licence",
    "2026-02-01",
    "a" * 64,
    "2024",
    "invented zone totals",
    "v1",
)
TRANSIT = replace(
    ACCIDENT,
    source_id="transit_monthly",
    dataset="Invented riders",
    method="invented year total",
    sha256="b" * 64,
    period="2025",
)


def _cell(flow, zone):
    return FrameCell(100 + flow, flow, zone, 9, "invented")


def _trip(start, end, n, profile=REGULAR, **kwargs):
    return TripStart(start, end, *profile, 8, Decimal(n), **kwargs)


FRAME = (_cell(1, "41"), _cell(2, "42"), _cell(3, "43"))
CROSSWALK = {13: "41", 11: "42", 12: "43"}
ACCIDENTS = {12: 0, 11: 17, 13: 5}
TRIPS = (
    _trip(1, 1, "1.25"),
    _trip(1, 2, "3.5"),
    _trip(3, 1, 2, visitor=True),
    _trip(2, 1, 83, SUMMER),
    _trip(2, 3, 59, FRIDAY),
)


def _ends(**changes):
    values = dict(
        trips=TRIPS,
        frame=FRAME,
        accidents=ACCIDENTS,
        crosswalk=CROSSWALK,
        confirmed=True,
        source=ACCIDENT,
    )
    return holdouts.h2(**(values | changes))


def four_zones(figures):
    ids = range(1, 5)
    return _ends(
        trips=tuple(_trip(i, i, i) for i in ids),
        frame=tuple(_cell(i, str(i)) for i in ids),
        crosswalk={i: str(i) for i in ids},
        accidents=dict(zip(ids, figures, strict=True)),
    )


def _rides(**changes):
    values = dict(
        trips=(_trip(1, 2, 200),),
        days={REGULAR: 365},
        year=2025,
        riders=3650,
        source=TRANSIT,
    )
    return holdouts.h3(**(values | changes))


def test_t2_weekday_ends():
    # 41 gets 1.25 twice, 3.5 leaving and 2 arriving. 42 gets 3.5, 43 gets 2.
    result = _ends()
    assert result.check_id == "H2"
    assert result.zones == ((11, "42"), (12, "43"), (13, "41"))
    assert result.observed == (F(7, 2), F(2), F(8))
    assert result.target == (F(17), F(0), F(5))
    assert result.source == ACCIDENT
    assert result.observed_unit == "person_trip_ends_per_regular_weekday"
    assert result.target_unit == "accidents_per_year"
    assert result.without_accidents == result.without_trips == ()
    assert result.gap_count == 0


def test_t2_shared_origin_uses_row_and_only_presence_cells():
    # Zone 43 shares flow 1. A second cell in 42 is still the same destination.
    frame = (
        *FRAME[:2],
        replace(FRAME[2], flow_cell=1),
        replace(FRAME[1], cell=104, resolution=8),
        FrameCell(2, 2, "41", 7, "invented"),
    )
    trips = (_trip(1, 2, 3, origin_zone="43"), _trip(1, 2, 7, origin_zone="41"))
    assert _ends(frame=frame, trips=trips).observed == (F(10), F(3), F(7))


def test_t2_shared_destination_uses_the_row():
    # Zones 41 and 43 share flow 1. The row says in which of them a trip ends.
    frame = (*FRAME[:2], replace(FRAME[2], flow_cell=1))
    trips = (
        _trip(1, 1, 5, origin_zone="41", destination_zone="43"),
        _trip(2, 1, 9, origin_zone="42", destination_zone="41"),
        _trip(1, 1, 2, origin_zone="43", destination_zone="43"),
    )
    # 42 gets 9, 43 gets 5 and both ends of 2, 41 gets 5 and 9.
    assert _ends(frame=frame, trips=trips).observed == (F(9), F(9), F(14))


def test_t2_sweep_matches_assumption_and_daily_units():
    result = _rides(
        trips=(_trip(1, 2, 10), _trip(2, 1, 30, SUMMER, visitor=True)),
        days={REGULAR: 300, SUMMER: 65, FRIDAY: 0},
        riders=5317,
    )
    manifest = ROOT / "custodian/worldgen/calibration_manifest.yaml"
    row = yaml.safe_load(manifest.read_bytes())["mob.pt_share"]
    assert row["status"] == "ASSUMED"
    assert tuple(r.share for r in result.sweep) == tuple(map(F, row["sweep"]))
    assert result.scorecard is result.sweep[1]
    assert result.scorecard.share == F(row["value"])
    assert tuple(r.observed[0] * 365 for r in result.sweep) == (
        F(99),
        F(495, 2),
        F(495),
    )
    for pair in result.sweep:
        assert pair.check_id == "H3"
        assert pair.target == (F(5317, 365),)
        assert pair.source == TRANSIT
        assert pair.observed_unit == "public_transport_person_trips_per_day"
        assert pair.target_unit == "riders_per_day"
        assert pair.note == "H3 tests the assumed mob.pt_share more than the model."


@st.composite
def _weekdays(draw):
    rows = draw(
        st.lists(
            st.tuples(
                st.integers(1, 3),
                st.integers(1, 3),
                st.decimals(min_value="0.001", max_value=1000, places=3),
            ),
            min_size=1,
            max_size=20,
        )
    )
    return tuple(_trip(i, j, n) for i, j, n in rows)


@given(_weekdays(), st.data())
def test_t3_ends_conserved(trips, data):
    shuffled = data.draw(st.permutations(trips))
    with localcontext(prec=2):
        paired = _ends(trips=trips)
        assert sum(paired.observed) == 2 * sum(F(t.trips) for t in trips)
        assert paired == _ends(
            trips=shuffled,
            frame=FRAME[::-1],
            crosswalk=dict(reversed(CROSSWALK.items())),
            accidents=dict(reversed(ACCIDENTS.items())),
        )


@given(_weekdays(), st.integers(1, 363), st.integers(1, 700), st.data())
def test_t3_annual_riders(trips, regular_days, summer, data):
    # Leap year. The three profiles include visitor trips.
    rows = (*trips, _trip(1, 2, summer, SUMMER), _trip(3, 2, 4, FRIDAY, visitor=True))
    days = {REGULAR: regular_days, SUMMER: 365 - regular_days, FRIDAY: 1}
    year = dict(year=2000, source=replace(TRANSIT, period="2000"), riders=703)
    annual = sum(F(t.trips) for t in trips) * regular_days + summer * days[SUMMER] + 4
    with localcontext(prec=2):
        result = _rides(trips=rows, days=days, **year)
        assert result == _rides(
            trips=data.draw(st.permutations(rows)),
            days=dict(reversed(days.items())),
            **year,
        )
        for pair in result.sweep:
            assert pair.observed[0] * 366 == annual * pair.share
            assert pair.target[0] * 366 == 703


def _outcome(pair):
    return fit.fixed_outcome(pair.check_id, pair.observed, pair.target)


@pytest.mark.parametrize(
    ("targets", "expected"),
    [
        ((2, 1, 4, 3), fit.PASS),  # rank differences squared sum to 4, rho = 0.60
        ((2, 3, 1, 4), fit.OUT),  # sum 6, rho = 0.40
        ((3, 3, 3, 3), fit.UNDEFINED),
    ],
)
def test_t4_h2_limit(targets, expected):
    pair = four_zones(targets)
    assert _outcome(pair) == expected
    assert fit.FIT_H2_THRESHOLD == F(3, 5)


@pytest.mark.parametrize(
    ("daily", "expected"),
    [("260", fit.PASS), ("260.01", fit.OUT), ("140", fit.PASS), ("139.99", fit.OUT)],
)
def test_t4_h3_limit(daily, expected):
    pair = _rides(trips=(_trip(1, 2, daily),)).scorecard
    assert _outcome(pair) == expected


def test_t4_undefined_stays_with_fit():
    assert _outcome(_ends(crosswalk={})) == fit.UNDEFINED
    assert _outcome(_ends(crosswalk={11: "42"})) == fit.UNDEFINED
    assert _outcome(_rides(riders=0).scorecard) == fit.UNDEFINED


def test_t5_missing_accident():
    pair = _ends(accidents={11: 17, 13: 5})
    assert pair.zones == ((11, "42"), (13, "41"))
    assert (pair.observed, pair.target) == ((F(7, 2), F(8)), (F(17), F(5)))
    assert pair.without_accidents == ("43",)
    assert pair.without_trips == ()
    assert pair.gap_count == 1


def test_t5_missing_trip():
    pair = _ends(trips=TRIPS[:2])
    assert pair.zones == ((11, "42"), (13, "41"))
    assert (pair.observed, pair.target) == ((F(7, 2), F(6)), (F(17), F(5)))
    assert pair.without_accidents == ()
    assert pair.without_trips == (12,)
    assert pair.gap_count == 1


def test_t5_missing_mapping_on_both_sides():
    pair = _ends(crosswalk={11: "42"})
    assert pair.zones == ((11, "42"),)
    assert (pair.observed, pair.target) == ((F(7, 2),), (F(17),))
    assert pair.without_accidents == ("41", "43")
    assert pair.without_trips == (12, 13)
    assert pair.gap_count == 4


def _refused(call, reason, **change):
    try:
        call(**change)
    except holdouts.HoldoutError as error:
        assert error.args == (reason,)
        assert str(error) == reason
        assert repr(error) == f"HoldoutError({reason!r})"
        assert error.__cause__ is error.__context__ is None
    else:
        raise AssertionError(f"Expected {reason}")


@pytest.mark.parametrize("field", [f.name for f in fields(SourceChain)])
@pytest.mark.parametrize(("call", "source"), [(_ends, ACCIDENT), (_rides, TRANSIT)])
def test_t5_missing_chain_part(call, source, field):
    _refused(call, "holdout_source", source=replace(source, **{field: " "}))


@pytest.mark.parametrize(
    ("call", "source"),
    [
        (_ends, None),
        (_rides, replace(TRANSIT, publisher=None)),
        (_ends, replace(ACCIDENT, sha256="x" * 64)),
        (_rides, replace(TRANSIT, retrieved="2025-02-29")),
        (_ends, replace(ACCIDENT, retrieved="2026-W05-7")),
        (_rides, replace(TRANSIT, source_id="accident")),
        (_ends, replace(ACCIDENT, source_id="transit_monthly")),
        (_ends, replace(ACCIDENT, period="2023")),
        (_rides, replace(TRANSIT, period="2024")),
    ],
)
def test_t5_invalid_source(call, source):
    _refused(call, "holdout_source", source=source)


SHARED = (*FRAME, FrameCell(187, 1, "87", 9, "invented"))


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (dict(confirmed=1), "holdout_unconfirmed"),
        (dict(crosswalk={11: "42", 12: "42"}), "holdout_crosswalk"),
        (dict(crosswalk={True: "42"}), "holdout_crosswalk"),
        (dict(crosswalk={11: "zone name"}), "holdout_crosswalk"),
        (dict(accidents={11: -731}), "holdout_accidents"),
        (dict(accidents={11: False}), "holdout_accidents"),
        (dict(accidents={"11": 731}), "holdout_accidents"),
        (dict(frame=(_cell(1, "unknown"), *FRAME[1:])), "holdout_frame"),
        (dict(frame=(_cell(True, "41"), *FRAME[1:])), "holdout_frame"),
        (dict(frame=(replace(FRAME[0], resolution=6), *FRAME[1:])), "holdout_frame"),
        (dict(trips=(_trip(77, 2, 5),)), "holdout_flow"),
        (dict(trips=(_trip(2, 77, 5),)), "holdout_flow"),
        (dict(trips=(_trip(1, 2, 5, origin_zone="87"),)), "holdout_origin"),
        (dict(trips=(_trip(1, 2, 5, destination_zone="87"),)), "holdout_destination"),
        (dict(trips=(_trip(1, 2, 5, destination_zone=43),)), "holdout_trip"),
        (dict(trips=(_trip(1, 2, 5),), frame=SHARED), "holdout_ambiguous"),
        (
            dict(trips=(_trip(1, 1, 5, origin_zone="41"),), frame=SHARED),
            "holdout_ambiguous",
        ),
    ],
    ids=[
        "unconfirmed",
        "duplicate",
        "mapping-key",
        "mapping-code",
        "negative",
        "boolean",
        "public-zone",
        "zone-name",
        "flow-type",
        "resolution",
        "missing-origin",
        "missing-destination",
        "wrong-origin",
        "wrong-destination",
        "destination-type",
        "shared-origin",
        "shared-destination",
    ],
)
def test_t5_h2(change, reason):
    _refused(_ends, reason, **change)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (dict(year=True), "holdout_year"),
        (dict(year=10000), "holdout_year"),
        (dict(year=999), "holdout_year"),
        (dict(riders=-5317), "holdout_riders"),
        (dict(riders=3650.0), "holdout_riders"),
        (dict(days={REGULAR: 365.0}), "holdout_days"),
        (dict(days={REGULAR: 365, SUMMER: False}), "holdout_days"),
        (dict(days={REGULAR: 366, SUMMER: -1}), "holdout_days"),
        (dict(days={"weekday": 365}), "holdout_days"),
        (dict(days={REGULAR: 366}), "holdout_calendar"),
        (dict(days={REGULAR: 364}), "holdout_calendar"),
        (dict(days={REGULAR: 364, SUMMER: 1}), "holdout_no_trips"),
        (dict(trips=(_trip(1, 2, 0),)), "holdout_no_trips"),
        (dict(trips=(_trip(1, 2, 1), _trip(1, 2, 1, SUMMER))), "holdout_no_days"),
    ],
    ids=[
        "year-type",
        "year-range",
        "year-short",
        "negative",
        "float",
        "fractional-days",
        "boolean-days",
        "negative-days",
        "day-profile",
        "long-year",
        "short-year",
        "missing-trips",
        "zero-trips",
        "missing-days",
    ],
)
def test_t5_h3(change, reason):
    _refused(_rides, reason, **change)


@pytest.mark.parametrize("call", [_ends, _rides])
@pytest.mark.parametrize(
    "bad",
    [
        _trip(1, 1, -73),
        _trip(1, 1, "NaN"),
        _trip(1, 1, "Infinity"),
        replace(TRIPS[0], trips=3.0),
        replace(TRIPS[0], day_type=None),
        replace(TRIPS[0], origin_flow=True),
        replace(TRIPS[0], slot=48),
        None,
    ],
)
def test_t5_bad_trip(call, bad):
    _refused(call, "holdout_trip", trips=(bad,))


@pytest.mark.parametrize(
    ("call", "change", "reason"),
    [
        (_ends, dict(frame=set(FRAME)), "holdout_rows"),
        (_ends, dict(frame=None), "holdout_rows"),
        (_ends, dict(trips=None), "holdout_rows"),
        (_rides, dict(trips=None), "holdout_rows"),
        (_ends, dict(frame=(None,)), "holdout_frame"),
        (_ends, dict(accidents=None), "holdout_accidents"),
        (_ends, dict(crosswalk=None), "holdout_crosswalk"),
        (_rides, dict(days=None), "holdout_days"),
        (_rides, dict(days={REGULAR: 10**100}), "holdout_calendar"),
        (_rides, dict(days={REGULAR: 365, ("", "summer"): 0}), "holdout_days"),
    ],
)
def test_t5_bad_table(call, change, reason):
    _refused(call, reason, **change)


def test_t5_no_printed_values():
    paired = _ends(accidents={11: 9763})
    riders = _rides(riders=5873)
    for result in (paired, riders, *riders.sweep):
        assert str(result) == repr(result) == f"{type(result).__name__}()"
    assert str(holdouts.HoldoutError("87")) == "holdout_input"


def _imports(path):
    package = ".".join(path.parent.relative_to(SRC.parent).parts)
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            for alias in node.names:
                yield f"{module}.{alias.name}"
        elif isinstance(node, ast.Call):
            # Include literal dynamic imports, even through a local alias.
            for arg in [*node.args, *(kw.value for kw in node.keywords)]:
                if isinstance(arg, ast.Constant) and type(arg.value) is str:
                    if set(arg.value.split(".")) & {"holdouts", "eii_custodian"}:
                        yield arg.value


# Numbers of form alone: a year, a clock, two grids. No figure of a hold-out.
NUMBERS = "eii_custodian.worldgen.employment.constants."
FORM = {
    NUMBERS + name
    for name in (
        "HOLDOUT_ACCIDENT_YEAR",
        "HOLDOUT_CENSUS_YEAR",
        "HOLDOUT_FIRST_YEAR",
        "HOLDOUT_FLOW_RESOLUTION",
        "HOLDOUT_HALF_HOURS",
        "HOLDOUT_LAST_YEAR",
        "HOLDOUT_PRESENCE_RESOLUTIONS",
        "HOLDOUT_PROFILE_PARTS",
        "HOLDOUT_YEAR_END",
    )
}


def test_t6_holdouts_stay_out_of_generators():
    assert {
        NUMBERS + name for name in vars(constants) if name.startswith("HOLDOUT_")
    } == FORM
    allowed = FORM | {
        "eii_custodian.mobility.models.FrameCell",
        "eii_custodian.mobility.models.TripStart",
        "eii_custodian.worldgen.all_residents.PlacedResidents",
        "eii_custodian.worldgen.calibration.selection.SourceChain",
        "eii_custodian.worldgen.calibration.values._hidden",
        "eii_custodian.worldgen.employment.inputs.WorldRefusal",
        "eii_custodian.worldgen.sealed.valid_hash",
    }
    for root in ("worldgen", "mobility"):
        for path in sorted((SRC / root).rglob("*.py")):
            for name in _imports(path):
                if path == SRC / "worldgen/holdouts.py":
                    if name.partition(".")[0] not in sys.stdlib_module_names:
                        assert name in allowed, (path.name, name)
                elif path != SRC / "worldgen/calibration/fit.py":
                    assert "holdouts" not in name.split("."), (path.name, name)
                    assert "HOLDOUT_" not in name, (path.name, name)
