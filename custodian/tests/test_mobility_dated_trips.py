"""Invented snapshot dates lead only to their existing simulated trips."""

import copy
import csv
from dataclasses import FrozenInstanceError, replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import GROUPS, feed_support, two_zone_request
from custodian.tests.test_mobility_dated import _choice, _row
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.cube import CubeResult, build_presence
from eii_custodian.mobility.dated import EMPTY_EVENTS, BoundEvents, select_events
from eii_custodian.mobility.dated_trips import dated_trips
from eii_custodian.mobility.feed import write_feed
from eii_custodian.mobility.models import FlowCount, MobilityRefusal


def _events(*, overlap: bool = False) -> BoundEvents:
    rows = [
        _row(start="2040-02-03T23:30:00-12:00", end="2040-02-05T01:00:00-12:00"),
        _row(
            title="Invented calendar gathering beta",
            start="2040-02-05T00:00:00+14:00" if overlap else "2040-02-10",
            end="2040-02-11T01:00:00+14:00" if overlap else "2040-02-11",
            page_sha256="b" * 64,
        ),
    ]
    return select_events(
        rows,
        [
            _choice(day, start=row["start"], title=row["title"])
            for day, row in zip(("national_day", "match_day"), rows, strict=True)
        ],
    )


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory):
    root = tmp_path_factory.mktemp("dated-trips")
    request = replace(two_zone_request(root / "inputs"), dated_events=_events())
    build = build_presence(request)
    support = feed_support(root)
    bundle = root / "bundle"
    report = write_feed(build, bundle, request.metadata, *support, GROUPS)
    assert report.verdict == "pass"
    with (bundle / "od_hourly.csv").open(newline="", encoding="utf-8") as handle:
        written = list(csv.DictReader(handle))
    return build, request, support, bundle, written


@pytest.fixture(scope="module")
def dated_build(world) -> CubeResult:
    return world[0]


def _flow_values(row: FlowCount) -> tuple[object, ...]:
    return (
        row.origin_cell,
        row.destination_cell,
        row.summer,
        row.hour,
        row.panel_devices,
        row.expanded,
    )


@pytest.mark.parametrize(
    ("on", "day", "other", "base"),
    [
        ("2040-02-03", "national_day", "match_day", "friday"),
        ("2040-02-10", "match_day", "national_day", "weekday"),
    ],
)
def test_written_trips_and_lineage(world, on, day, other, base) -> None:
    build, request, _, _, written = world
    found = dated_trips(build, on)
    expected = tuple(row for row in build.flows if row.day_type == day)
    assert expected
    assert found.on == on
    assert found.day_type == day
    assert found.flows == expected
    assert all(a is b for a, b in zip(found.flows, expected, strict=True))
    event = next(row for row in request.dated_events if row.selection.day_type == day)
    assert (found.source_key, found.page_sha256, found.as_of, found.row_sha256) == (
        event.source_key,
        event.page_sha256,
        event.as_of,
        event.row_sha256,
    )
    # The writer sorts on the CSV header. Read its order, then compare every value.
    by_key = {
        (str(row.origin_cell), str(row.destination_cell), str(row.hour)): row
        for row in found.flows
    }
    event_written = [row for row in written if row["day_type"] == day]
    assert len(event_written) == len(found.flows)
    in_written_order = [
        by_key[row["origin_cell"], row["destination_cell"], row["hour"]]
        for row in event_written
    ]
    assert [
        (
            int(row["origin_cell"]),
            int(row["destination_cell"]),
            row["summer"] == "true",
            int(row["hour"]),
            int(row["panel_devices"]),
            Decimal(row["expanded_trips"]),
        )
        for row in event_written
    ] == [_flow_values(row) for row in in_written_order]
    values = [_flow_values(row) for row in found.flows]
    assert values != [_flow_values(row) for row in build.flows if row.day_type == other]
    assert values != [
        _flow_values(row)
        for row in build.flows
        if row.day_type == base and not row.summer
    ]


@pytest.mark.parametrize("on", ["2040-02-03", "2040-02-04", "2040-02-05"])
def test_first_middle_last_as_written(world, on: str) -> None:
    build = world[0]
    found = dated_trips(build, on)
    assert found.on == on
    assert found.day_type == "national_day"
    assert found.flows == tuple(
        row for row in build.flows if row.day_type == "national_day"
    )


@pytest.mark.parametrize("on", ["2040-02-02", "2040-02-06", "2040-02-09", "2040-02-12"])
def test_outside_event(world, on: str) -> None:
    with pytest.raises(MobilityRefusal, match=r"^event_date_unbound$"):
        dated_trips(world[0], on)


@pytest.mark.parametrize(
    "on",
    [
        None,
        3,
        [],
        {},
        b"2040-02-03",
        "",
        "2040-02-30",
        "2040-2-03",
        "2040-02-03T00:00:00",
        " 2040-02-03",
        "2040-02-03\n",
        "x" * 10000,
    ],
)
def test_invalid_date(world, on) -> None:
    with pytest.raises(MobilityRefusal, match=r"^event_date_invalid$"):
        dated_trips(world[0], on)


def test_noncanonical_real_date(world) -> None:
    with pytest.raises(MobilityRefusal, match=r"^event_date_invalid$"):
        dated_trips(world[0], "2040-W05-5")


def test_no_events(world) -> None:
    build = copy.copy(world[0])
    build.dated_events = EMPTY_EVENTS
    assert any(row.day_type == "national_day" for row in build.flows)
    with pytest.raises(MobilityRefusal, match=r"^event_date_missing$"):
        dated_trips(build, "2040-02-03")


def test_overlap(world) -> None:
    build = copy.copy(world[0])
    build.dated_events = _events(overlap=True)
    with pytest.raises(MobilityRefusal, match=r"^event_date_ambiguous$"):
        dated_trips(build, "2040-02-05")


def test_no_written_trips(world) -> None:
    build = copy.copy(world[0])
    build.flows = tuple(row for row in build.flows if row.day_type != "national_day")
    assert build.flows
    with pytest.raises(MobilityRefusal, match=r"^event_trips_missing$"):
        dated_trips(build, "2040-02-03")


def test_changed_binding(world) -> None:
    build = copy.copy(world[0])
    build.dated_events = _events()
    build.dated_events.binding_sha256 = "c" * 64
    with pytest.raises(MobilityRefusal, match=r"^event_binding$"):
        dated_trips(build, "2040-02-03")


def test_unhanded_row_never_reaches_build(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    with pytest.raises(MobilityRefusal, match=r"^event_row_missing$"):
        bound = select_events([_row()], [_choice(title="Invented absent gathering")])
        build_presence(replace(request, dated_events=bound))


def test_frozen_and_no_event_details_in_text(world, capsys) -> None:
    found = dated_trips(world[0], "2040-02-03")
    with pytest.raises(FrozenInstanceError):
        found.on = "2040-02-04"
    text = str(found) + repr(found)
    captured = capsys.readouterr()
    text += captured.out + captured.err
    for event in world[0].dated_events:
        row = dict(event.row)
        for value in (
            row["title"],
            row["location"],
            row["start"][:10],
            row["end"][:10],
            event.page_sha256,
            event.row_sha256,
            event.as_of,
        ):
            assert value not in text
    assert "2040-02-03" not in text


def test_lookup_preserves_build_and_feed_bytes(world, tmp_path: Path) -> None:
    build, request, support, bundle, _ = world
    before = copy.deepcopy(vars(build))
    dated_trips(build, "2040-02-03")
    dated_trips(build, "2040-02-10")
    assert vars(build) == before
    assert build.dated_events is request.dated_events
    after = tmp_path / "after"
    write_feed(build, after, request.metadata, *support, GROUPS)
    assert {p.name: p.read_bytes() for p in bundle.iterdir()} == {
        p.name: p.read_bytes() for p in after.iterdir()
    }


def test_no_event_feed_bytes_unchanged(world, tmp_path: Path) -> None:
    _, request, support, _, _ = world
    build = build_presence(replace(request, dated_events=EMPTY_EVENTS))
    before = tmp_path / "before"
    after = tmp_path / "after"
    write_feed(build, before, request.metadata, *support, GROUPS)
    with pytest.raises(MobilityRefusal, match=r"^event_date_missing$"):
        dated_trips(build, "2040-02-03")
    write_feed(build, after, request.metadata, *support, GROUPS)
    assert {p.name: p.read_bytes() for p in before.iterdir()} == {
        p.name: p.read_bytes() for p in after.iterdir()
    }


@given(
    on=st.one_of(
        st.dates(min_value=date(2039, 1, 1), max_value=date(2041, 12, 31)),
        st.sampled_from([date(2040, 2, day) for day in (3, 4, 5, 10, 11)]),
    )
)
@settings(deadline=None)
def test_calendar_date_membership(dated_build: CubeResult, on: date) -> None:
    # Independent explicit sets include the written endpoints and leap-year days.
    national = {date(2040, 2, 3) + timedelta(days=n) for n in range(3)}
    match = {date(2040, 2, 10), date(2040, 2, 11)}
    if on in national | match:
        found = dated_trips(dated_build, on.isoformat())
        assert found.day_type == ("national_day" if on in national else "match_day")
    else:
        with pytest.raises(MobilityRefusal, match=r"^event_date_unbound$"):
            dated_trips(dated_build, on.isoformat())
