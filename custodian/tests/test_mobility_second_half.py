"""Second-half cases: hourly grain, conservation, omission, origin and the feed."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    GROUPS,
    feed_support,
    metadata,
    one_zone_request,
    two_zone_request,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS, MARKER_KEYS
from eii_custodian.mobility.cube import (
    build_presence,
    hourly_presence_mean,
    hourly_trip_sum,
    situation_mean,
)
from eii_custodian.mobility.events import event_summer_disabled
from eii_custodian.mobility.feed import count_feed_defects, write_feed
from eii_custodian.mobility.models import (
    FlowCount,
    MobilityRefusal,
    PresenceCount,
    SplitCount,
)
from eii_custodian.mobility.panel import retain_feeds

MARKS = CONTRACT_MARKERS["mobility.v1"]
EVENT_DAYS = ("national_day", "match_day", "ramadan_day")
PLANTED_ZONE = "zone-alpha"
PLANTED_PATH_TOKEN = "planted-path-token"


def _presence(cell: int, panel: int, segment: str = "resident") -> PresenceCount:
    return PresenceCount(
        cell=cell,
        day_type="weekday",
        summer=False,
        hour=12,
        segment=segment,
        panel_devices=panel,
        expanded=Decimal(panel * 10),
    )


def _segments(cell: int, panel: int) -> tuple[PresenceCount, ...]:
    return tuple(
        _presence(cell, panel, name) for name in ("resident", "worker", "visitor")
    )


def _split(cell: int, panel: int, count: str = "1.00") -> SplitCount:
    return SplitCount(
        cell=cell,
        origin_cell=None,
        destination_cell=None,
        day_type="weekday",
        summer=False,
        hour=12,
        split_kind="nationality_group",
        split_value="group_alpha",
        count=Decimal(count),
        panel_devices=panel,
    )


def _flow(panel: int) -> FlowCount:
    return FlowCount(
        origin_cell=71,
        destination_cell=72,
        day_type="weekday",
        summer=False,
        hour=12,
        panel_devices=panel,
        expanded=Decimal(panel * 10),
    )


def _shown(error: BaseException) -> str:
    parts = [str(error), repr(error), getattr(error, "reason", "")]
    if error.__cause__ is not None:
        parts.extend([str(error.__cause__), repr(error.__cause__)])
    if error.__context__ is not None:
        parts.extend([str(error.__context__), repr(error.__context__)])
    return " ".join(parts)


def test_hour_is_the_mean_of_unequal_half_hours_for_people_present() -> None:
    """T2: 11 and 17 people present average to 14, never 28."""
    value = hourly_presence_mean(Decimal("11"), Decimal("17"))
    assert value == Decimal("14")
    assert value != Decimal("28")


def test_hour_is_the_sum_of_unequal_half_hours_for_trips_that_start() -> None:
    """T2: 11 and 17 trips that start sum to 28, never 14."""
    value = hourly_trip_sum(Decimal("11"), Decimal("17"))
    assert value == Decimal("28")
    assert value != Decimal("14")


def test_situation_is_the_mean_of_unequal_hours() -> None:
    """T2: 11, 17 and 23 average to 17, never 51."""
    value = situation_mean((Decimal("11"), Decimal("17"), Decimal("23")))
    assert value == Decimal("17")
    assert value != Decimal("51")


def _activity_totals(result: object) -> dict[tuple[str, str, int, str], Decimal]:
    totals: dict[tuple[str, str, int, str], Decimal] = {}
    for row in result.half_hours:
        key = (row.day_type, row.season, row.slot, row.activity)
        totals[key] = totals.get(key, Decimal(0)) + row.people
        assert row.people >= 0
    return totals


@settings(deadline=None, max_examples=6)
@given(reverse=st.booleans())
def test_people_of_one_activity_keep_their_number_in_each_half_hour(
    reverse: bool, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """T3: placement neither creates nor drops people of one activity."""
    directory = tmp_path_factory.mktemp("conserve")
    request = one_zone_request(directory)
    if reverse:
        request = replace(
            request,
            stocks=tuple(reversed(request.stocks)),
            frame=tuple(reversed(request.frame)),
            costs=tuple(reversed(request.costs)),
            nationality=tuple(reversed(request.nationality)),
        )
    result = build_presence(request)
    totals = _activity_totals(result)
    stock = request.stocks[0]
    expected = {
        "office_worker": stock.family_office,
        "shift_worker": stock.family_shift,
        "outdoor_worker": stock.family_outdoor + stock.labour_outdoor_home,
        "resident_not_working": stock.family_not_working,
        "student": stock.family_student,
        "visitor": stock.visitors,
    }
    for (day, season, slot, activity), people in totals.items():
        wanted = expected[activity]
        if season == "summer" and activity != "visitor":
            # Family stocks take the summer absence; labour does not.
            if activity == "outdoor_worker":
                family = stock.family_outdoor * (
                    1 - request.calibration.summer_resident_absence
                )
                wanted = family + stock.labour_outdoor_home
            elif activity != "visitor":
                wanted = wanted * (1 - request.calibration.summer_resident_absence)
        assert people == wanted
        assert people >= 0
        del day, slot


@settings(deadline=None, max_examples=6)
@given(reverse=st.booleans())
def test_no_presence_or_flow_row_is_negative(
    reverse: bool, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """T3: every kept count is at least nought."""
    directory = tmp_path_factory.mktemp("nonneg")
    request = two_zone_request(directory)
    if reverse:
        request = replace(request, stocks=tuple(reversed(request.stocks)))
    result = build_presence(request)
    for row in result.half_hours:
        assert row.people >= 0
    for row in result.presence:
        assert row.expanded >= 0
        assert row.panel_devices >= 0
    for row in result.flows:
        assert row.expanded >= 0
        assert row.panel_devices >= 0


def _bundle_bytes(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


@settings(deadline=None, max_examples=4)
@given(reverse=st.booleans())
def test_handed_row_order_changes_no_byte_of_the_bundle(
    reverse: bool, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """T3: reversing the handed rows writes the same bundle."""
    directory = tmp_path_factory.mktemp("order")
    request = two_zone_request(directory)
    turned = replace(
        request,
        stocks=tuple(reversed(request.stocks)),
        frame=tuple(reversed(request.frame)),
        costs=tuple(reversed(request.costs)),
        nationality=tuple(reversed(request.nationality)),
        cell_weights=tuple(reversed(request.cell_weights)),
        labour=tuple(reversed(request.labour)),
    )
    catalogue, main, centre = feed_support(directory)
    first = directory / "bundle-a"
    second = directory / "bundle-b"
    write_feed(
        build_presence(request), first, metadata(), catalogue, main, centre, GROUPS
    )
    source = turned if reverse else request
    write_feed(
        build_presence(source), second, metadata(), catalogue, main, centre, GROUPS
    )
    assert _bundle_bytes(first) == _bundle_bytes(second)


def test_minimum_nineteen_and_twenty_under_set_a() -> None:
    """T4: set A omits 19 and keeps 20."""
    kept = retain_feeds(
        (*_segments(11, 19), *_segments(12, 20)),
        (_flow(19), _flow(20)),
        (_split(12, 5),),
        (),
        "A",
    )
    assert {row.cell for row in kept.presence} == {12}
    assert all(row.panel_devices == 20 for row in kept.presence)
    assert kept.withheld_presence_rows == 3
    assert {row.panel_devices for row in kept.flows} == {20}


def test_minimum_twenty_nine_and_thirty_under_set_b() -> None:
    """T4: set B omits 29 and keeps 30."""
    kept = retain_feeds(
        (*_segments(11, 29), *_segments(12, 30)),
        (
            FlowCount(71, 72, "weekday", False, 12, 29, Decimal("290")),
            FlowCount(73, 74, "weekday", False, 12, 30, Decimal("300")),
        ),
        (_split(12, 5),),
        (),
        "B",
    )
    assert {row.cell for row in kept.presence} == {12}
    assert all(row.panel_devices == 30 for row in kept.presence)
    assert kept.withheld_presence_rows == 3
    assert {row.panel_devices for row in kept.flows} == {30}


def test_kept_cell_keeps_small_split_values() -> None:
    """T4: a split of 5 stays when the count rows of the cell are kept."""
    kept = retain_feeds(
        _segments(12, 20),
        (),
        (_split(12, 5, "10.00"),),
        (),
        "A",
    )
    assert len(kept.presence_splits) == 1
    assert kept.presence_splits[0].panel_devices == 5


def test_omitted_segment_leaves_no_split_row() -> None:
    """T4: a group with one omitted segment has no split rows."""
    presence = (
        _presence(17, 30, "resident"),
        _presence(17, 30, "worker"),
        _presence(17, 10, "visitor"),
    )
    kept = retain_feeds(presence, (), (_split(17, 5),), (), "A")
    assert {row.segment for row in kept.presence} == {"resident", "worker"}
    assert kept.presence_splits == ()
    assert kept.withheld_presence_rows == 1


def test_withheld_numbers_stand_in_the_coverage_note(tmp_path: Path) -> None:
    """T4: the coverage note names the withheld presence and flow rows."""
    request = one_zone_request(tmp_path / "events")
    build = build_presence(request)
    catalogue, main, centre = feed_support(tmp_path)
    bundle = tmp_path / "bundle"
    write_feed(build, bundle, metadata(), catalogue, main, centre, GROUPS)
    coverage = json.loads((bundle / "coverage.json").read_text(encoding="utf-8"))
    gaps = coverage["known_gaps"]
    assert f"Withheld presence rows: {build.withheld_presence_rows}." in gaps
    assert f"Withheld flow rows: {build.withheld_flow_rows}." in gaps
    assert build.withheld_presence_rows >= 0


def test_origin_stands_at_each_of_the_four_levels(tmp_path: Path) -> None:
    """T5: row, table entry, coverage note and manifest root carry the markers."""
    build = build_presence(one_zone_request(tmp_path / "events"))
    catalogue, main, centre = feed_support(tmp_path)
    bundle = tmp_path / "bundle"
    report = write_feed(build, bundle, metadata(), catalogue, main, centre, GROUPS)
    assert report.verdict == "pass"
    manifest = json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))
    coverage = json.loads((bundle / "coverage.json").read_text(encoding="utf-8"))
    for key in MARKER_KEYS:
        assert manifest[key] == MARKS[key]
        assert coverage[key] == MARKS[key]
    for item in manifest["tables"]:
        for key in MARKER_KEYS:
            assert item[key] == MARKS[key]
    with (bundle / "presence_hourly.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows
    for row in rows:
        for key in MARKER_KEYS:
            assert row[key] == MARKS[key]


def test_written_bundle_passes_check_feed(tmp_path: Path) -> None:
    """T5: check_feed passes the written bundle."""
    build = build_presence(one_zone_request(tmp_path / "events"))
    catalogue, main, centre = feed_support(tmp_path)
    bundle = tmp_path / "bundle"
    write_feed(build, bundle, metadata(), catalogue, main, centre, GROUPS)
    report = check_feed(bundle, "mobility.v1", main, centre, catalogue, None, GROUPS)
    assert report.verdict == "pass"


def test_failed_check_refuses_with_feed_refused_and_leaves_no_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T6: a failed check is feed_refused and writes nothing at the target."""
    build = build_presence(one_zone_request(tmp_path / "events"))
    catalogue, main, centre = feed_support(tmp_path)
    target = tmp_path / PLANTED_PATH_TOKEN / PLANTED_ZONE
    target.parent.mkdir()

    class _Refuse:
        verdict = "refuse"
        entries = ()

    monkeypatch.setattr(
        "eii_custodian.mobility.feed.check_feed", lambda *args, **kwargs: _Refuse()
    )
    with pytest.raises(MobilityRefusal, match="feed_refused") as caught:
        write_feed(build, target, metadata(), catalogue, main, centre, GROUPS)
    shown = _shown(caught.value)
    assert caught.value.reason == "feed_refused"
    assert PLANTED_ZONE not in shown
    assert PLANTED_PATH_TOKEN not in shown
    assert str(tmp_path) not in shown
    assert not target.exists()
    count, reasons = count_feed_defects(
        tmp_path / "missing", catalogue, main, centre, GROUPS
    )
    del count, reasons


def test_existing_target_refuses_and_keeps_the_target(tmp_path: Path) -> None:
    """T6: a target that already exists is refused."""
    build = build_presence(one_zone_request(tmp_path / "events"))
    catalogue, main, centre = feed_support(tmp_path)
    target = tmp_path / PLANTED_PATH_TOKEN
    target.mkdir()
    marker = target / "kept.txt"
    marker.write_text("kept", encoding="utf-8")
    with pytest.raises(MobilityRefusal, match="destination_exists") as caught:
        write_feed(build, target, metadata(), catalogue, main, centre, GROUPS)
    shown = _shown(caught.value)
    assert caught.value.reason == "destination_exists"
    assert PLANTED_PATH_TOKEN not in shown
    assert PLANTED_ZONE not in shown
    assert marker.read_text(encoding="utf-8") == "kept"


def test_break_in_the_middle_of_writing_leaves_no_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T6: a break while writing refuses with a closed code and no target."""
    build = build_presence(one_zone_request(tmp_path / "events"))
    catalogue, main, centre = feed_support(tmp_path)
    target = tmp_path / PLANTED_PATH_TOKEN / PLANTED_ZONE
    target.parent.mkdir()

    def _boom(*args: object, **kwargs: object) -> None:
        raise OSError(f"{PLANTED_ZONE} {target}")

    monkeypatch.setattr("eii_custodian.mobility.feed._write_csv", _boom)
    with pytest.raises(MobilityRefusal, match="feed_write") as caught:
        write_feed(build, target, metadata(), catalogue, main, centre, GROUPS)
    shown = _shown(caught.value)
    assert caught.value.reason == "feed_write"
    assert PLANTED_ZONE not in shown
    assert PLANTED_PATH_TOKEN not in shown
    assert str(target) not in shown
    assert caught.value.__cause__ is None
    assert not target.exists()


def test_summer_switch_changes_nothing_on_the_three_event_days(tmp_path: Path) -> None:
    """T7: event-day rows stay on summer false, and the switch is disabled."""
    result = build_presence(two_zone_request(tmp_path))
    sources = {
        "national_day": ("national_day", "regular"),
        "match_day": ("match_day", "regular"),
        "ramadan_day": ("weekday", "ramadan"),
    }
    for day in EVENT_DAYS:
        assert event_summer_disabled(day)
        rows = [row for row in result.presence if row.day_type == day]
        assert rows
        assert all(row.summer is False for row in rows)
        src_day, season = sources[day]
        halves = [
            row
            for row in result.half_hours
            if row.day_type == src_day and row.season == season
        ]
        summer_halves = [
            row
            for row in result.half_hours
            if row.day_type == src_day and row.season == "summer"
        ]
        assert halves
        if day != "ramadan_day":
            assert summer_halves == []


def test_bundle_bytes_match_under_two_hash_seeds(tmp_path: Path) -> None:
    """T8: two PYTHONHASHSEED values write the same bundle, each in its process."""
    script = r"""
import json
import sys
from pathlib import Path

sys.path[:0] = sys.argv[3:]
from custodian.tests.mobility_fixtures import GROUPS, feed_support, metadata, two_zone_request
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.feed import write_feed

root = Path(sys.argv[1])
out = Path(sys.argv[2])
request = two_zone_request(root / "events")
catalogue, main, centre = feed_support(root)
write_feed(build_presence(request), out, metadata(), catalogue, main, centre, GROUPS)
payload = {path.name: path.read_bytes().hex() for path in sorted(out.iterdir())}
print(json.dumps(payload, sort_keys=True))
"""
    runner = tmp_path / "hashseed_run.py"
    runner.write_text(script, encoding="utf-8")
    tests_dir = str(Path(__file__).resolve().parent)
    src_dir = str(Path(__file__).resolve().parents[1] / "src")
    repo = str(Path(__file__).resolve().parents[2])
    outputs: list[str] = []
    for seed in ("1", "4"):
        env = os.environ.copy()
        env["PYTHONHASHSEED"] = seed
        env["EII_DECISION_PROVIDER"] = "none"
        folder = tmp_path / f"seed-{seed}"
        folder.mkdir()
        completed = subprocess.run(
            [
                sys.executable,
                "-P",
                str(runner),
                str(folder),
                str(folder / "bundle"),
                tests_dir,
                src_dir,
                repo,
            ],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        assert completed.returncode == 0, completed.stderr
        outputs.append(completed.stdout)
    if outputs[0] != outputs[1]:
        raise AssertionError("bundle bytes differ under two PYTHONHASHSEED values")
    assert outputs[0].strip()
