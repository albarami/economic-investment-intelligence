"""Stored invented page -> choices -> two monthly feeds -> dated trips."""

import copy
import csv
import hashlib
import json
import shutil
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from custodian.tests.join_dates import (
    DATES,
    LINEAGE_FIELDS,
    STAMP,
    TITLES,
    bind,
    calendar_records,
    lookup_values,
    month_request,
    read_calendar,
    read_table,
    row_digest,
    table_sums,
    write_month,
    written_values,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.dated import EMPTY_EVENTS
from eii_custodian.mobility.dated_trips import dated_trips
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import MobilityRefusal


@pytest.fixture(scope="module")
def calendar(tmp_path_factory):
    root = tmp_path_factory.mktemp("join-calendar")
    with pytest.MonkeyPatch.context() as patch:
        yield read_calendar(root, patch)


@pytest.fixture(scope="module")
def months(tmp_path_factory, calendar):
    root = tmp_path_factory.mktemp("join-months")
    first = month_request(root / "first-inputs", events=bind(calendar))
    second = month_request(root / "second-inputs", month="2040-03")
    return (
        write_month(root / "first", first),
        write_month(root / "second", second),
    )


def test_calendar_to_written_date(calendar, months, tmp_path):
    """R1-R4: all fields survive; lookups equal the file, with reader lineage."""
    before = copy.deepcopy(calendar.rows)
    first, second = months
    assert len(calendar.rows) == 1 + 1 + 1 + 1  # Four page records, none hand-written.
    for row, title, (start, end) in zip(calendar.rows, TITLES, DATES, strict=True):
        assert row == {
            "source_key": "events_visit_qatar",
            "title": title,
            "location": "SYN Calendar Meadow",
            "start": f"{start}T16:00:00+03:00",
            "end": f"{end}T18:00:00+03:00",
            "page_sha256": hashlib.sha256(calendar.body).hexdigest(),
            "as_of": "2040-01-02",
            "retrieved_utc": STAMP,
            "source_period_first": "2040-02-03T16:00:00+03:00",
            "source_period_last": "2040-03-04T18:00:00+03:00",
        }
    for index, day, on in (
        (0, "national_day", "2040-02-03"),
        (1, "match_day", "2040-02-10"),
        (1, "match_day", "2040-02-11"),
    ):
        row = calendar.rows[index]
        bound = first.request.dated_events[index]
        assert dict(bound.row) == row
        found = dated_trips(first.build, on)
        assert found.on == on
        assert found.day_type == day
        assert tuple(getattr(found, field) for field in LINEAGE_FIELDS) == (
            row["source_key"],
            row["page_sha256"],
            row["as_of"],
            row_digest(row),
        )
        actual = lookup_values(first, on)
        expected = written_values(first, day)
        assert actual and expected
        assert actual == expected
        other = "match_day" if day == "national_day" else "national_day"
        assert actual != written_values(first, other)
        # A copied file with one altered trip must disagree with the same lookup.
        copied = tmp_path / on
        shutil.copytree(first.directory, copied)
        altered = replace(first, directory=copied)
        rows = read_table(altered)
        changed = next(row for row in rows if row["day_type"] == day)
        changed["expanded_trips"] = str(Decimal(changed["expanded_trips"]) + 1)
        with (copied / "od_hourly.csv").open(
            "w", newline="", encoding="utf-8"
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=tuple(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        assert actual != written_values(altered, day)
    assert calendar.rows == before
    assert second.build.dated_events is EMPTY_EVENTS


def test_refusals_and_ordinary_days(months):
    """R3/R5: missing choices differ from unbound dates; ordinary days remain."""
    first, second = months
    for month, on, reason in (
        (first, "2040-02-02", "event_date_unbound"),
        (first, "2040-02-04", "event_date_unbound"),
        (second, "2040-03-04", "event_date_missing"),
    ):
        with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
            dated_trips(month.build, on)
    for month, period, start, end in (
        (first, "2040-02", "2040-02-01", "2040-02-29"),
        (second, "2040-03", "2040-03-01", "2040-03-31"),
    ):
        assert month.request.metadata.reference_period == period
        manifest = json.loads((month.directory / "feed_manifest.json").read_text())
        assert manifest["reference_period"] == period
        for table in ("od_hourly", "presence_hourly"):
            rows = read_table(month, table)
            assert {
                (row["observation_start"], row["observation_end"]) for row in rows
            } == {(start, end)}
            ordinary = {
                (row["day_type"], row["summer"])
                for row in rows
                if row["day_type"] in {"weekday", "friday", "saturday"}
            }
            assert ordinary == {
                (day, summer)
                for day in ("weekday", "friday", "saturday")
                for summer in ("false", "true")
            }


@pytest.mark.parametrize("different_location", [False, True])
def test_duplicate_page_keys(tmp_path, monkeypatch, different_location):
    """R2: duplicate page records reach selection, which refuses ambiguity."""
    records = calendar_records()
    duplicate = copy.deepcopy(records[0])
    if different_location:
        duplicate["location"] = "SYN Other Meadow"
    records.append(duplicate)
    calendar = read_calendar(tmp_path, monkeypatch, records)
    with pytest.raises(MobilityRefusal, match=r"^event_row_ambiguous$"):
        bind(calendar, (0,))


@pytest.mark.parametrize("stage", ["choice", "admission", "build", "writing"])
def test_other_month_stages(calendar, tmp_path, stage):
    """R6: today's first four boundaries accept March context for February."""
    bound = bind(calendar, (2,))
    assert dict(bound[0].row) == calendar.rows[2]
    assert dict(bound[0].row)["start"] == "2040-03-04T16:00:00+03:00"
    request = month_request(tmp_path / "inputs", events=bound)
    assert request.metadata.reference_period == "2040-02"
    if stage == "choice":
        assert len(bound) == 1  # One selected March event.
    elif stage == "admission":
        assert admit_inputs(request).dated_events is bound
    elif stage == "build":
        assert build_presence(request).dated_events is bound
    else:
        written = write_month(tmp_path / "written", request)
        assert written.build.dated_events is bound
        assert {row["observation_end"] for row in read_table(written)} == {"2040-02-29"}


def test_month_end_event(tmp_path, monkeypatch):
    """R7: describe both inclusive endpoint answers of February's build today."""
    dates = (*DATES[:3], ("2040-02-29", "2040-03-01"))
    calendar = read_calendar(
        tmp_path / "calendar", monkeypatch, calendar_records(dates)
    )
    request = month_request(tmp_path / "inputs", events=bind(calendar, (3,)))
    month = write_month(tmp_path / "written", request)
    for on in ("2040-02-29", "2040-03-01"):
        found = dated_trips(month.build, on)
        assert found.on == on
        assert found.day_type == "national_day"
        assert lookup_values(month, on) == written_values(month, "national_day")
    assert request.metadata.observation_end == "2040-02-29"


def test_context_conserves_written_numbers(months, tmp_path):
    """R8: the same request with no choices changes no written device/people sum."""
    first, _ = months
    request = replace(first.request, dated_events=EMPTY_EVENTS)
    without = write_month(tmp_path / "without", request)
    for table in ("od_hourly", "presence_hourly"):
        assert table_sums(first, table) == table_sums(without, table)
        # No lineage column is written in either numeric table: exclude nothing.
        assert set(LINEAGE_FIELDS).isdisjoint(read_table(first, table)[0])
        assert (first.directory / f"{table}.csv").read_bytes() == (
            without.directory / f"{table}.csv"
        ).read_bytes()
    assert first.build.dated_events != without.build.dated_events


@pytest.mark.parametrize("field", ["title", "end", "page_sha256"])
def test_changed_bound_reader_row(calendar, tmp_path, field):
    """R2: a retained reader row altered after selection cannot enter a build."""
    bound = bind(calendar, (0,))
    row = dict(bound[0].row)
    changes = {
        "title": "SYN Altered Lantern",
        "end": "2040-02-03T19:00:00+03:00",
        "page_sha256": hashlib.sha256(b"SYN other calendar page").hexdigest(),
    }
    row[field] = changes[field]
    object.__setattr__(bound[0], "row", tuple(row.items()))
    request = month_request(tmp_path / "inputs", events=bound)
    with pytest.raises(MobilityRefusal, match=r"^event_binding$"):
        build_presence(request)


@pytest.mark.parametrize("on", ["2040-2-03", "2040-W05-5", "2040-02-03T00:00:00"])
def test_noncanonical_same_day(months, on):
    """R4: another spelling cannot masquerade as the canonical date."""
    with pytest.raises(MobilityRefusal, match=r"^event_date_invalid$"):
        dated_trips(months[0].build, on)


@settings(deadline=None)
@given(day=st.integers(min_value=1, max_value=29))
def test_generated_date_membership(months, day):
    """Independent explicit February membership, including leap day."""
    on = date(2040, 2, day).isoformat()
    expected = {3: "national_day", 10: "match_day", 11: "match_day"}
    if day in expected:
        assert dated_trips(months[0].build, on).day_type == expected[day]
    else:
        with pytest.raises(MobilityRefusal, match=r"^event_date_unbound$"):
            dated_trips(months[0].build, on)
