"""Invented stored calendars crossing the real monthly mobility boundaries."""

import csv
import hashlib
import json
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests import test_s4_t08_dated_events as pages
from custodian.tests.mobility_fixtures import GROUPS, feed_support, two_zone_request

from eii_custodian.mobility.cube import CubeResult, build_presence
from eii_custodian.mobility.dated import EMPTY_EVENTS, EventSelection, select_events
from eii_custodian.mobility.dated_trips import dated_trips
from eii_custodian.mobility.feed import write_feed
from eii_custodian.mobility.models import PresenceRequest
from eii_custodian.publicdata.dated_events import dated_event_rows

STAMP = "2040-01-02T08:00:00Z"
DATES = (
    ("2040-02-03", "2040-02-03"),
    ("2040-02-10", "2040-02-11"),
    ("2040-03-04", "2040-03-04"),
    ("2040-02-20", "2040-02-20"),
)
TITLES = ("SYN Lantern", "SYN Two Suns", "SYN Next Moon", "SYN Unchosen")
LINEAGE_FIELDS = ("source_key", "page_sha256", "as_of", "row_sha256")


@dataclass
class Calendar:
    rows: tuple[dict[str, object], ...]
    body: bytes


@dataclass
class Month:
    request: PresenceRequest
    build: CubeResult
    directory: Path


def calendar_records(dates=DATES) -> list[dict]:
    """Use the existing source-shaped page fixture, with invented dates only."""
    records = []
    for title, (first, last) in zip(TITLES, dates, strict=True):
        record = pages._v_record(title=title, location="SYN Calendar Meadow")
        for field, on, clock in (
            ("startDate", first, "16:00:00"),
            ("endDate", last, "18:00:00"),
        ):
            parsed = date.fromisoformat(on)
            record[field] = {
                "day": parsed.strftime("%d"),
                "monthAndYear": parsed.strftime("%B %Y"),
                "iso": f"{on}T{clock}+03:00",
            }
        records.append(record)
    return records


def read_calendar(
    root: Path, monkeypatch: pytest.MonkeyPatch, records=None
) -> Calendar:
    """Archive one page through the existing fixture transport and replay it."""
    declaration = pages._active_decl(pages.V_KEY)
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_declaration",
        lambda source, path=None: declaration,
    )
    entry = pages._entry(pages.V_KEY)
    body = pages._v_html(calendar_records() if records is None else records)
    snapshot = pages._publish(root, entry, declaration, body, STAMP)
    pages._pin(root, {pages.V_KEY: snapshot.sha256})
    rows = dated_event_rows(root, entry, expected=pages._pair(root, entry))
    return Calendar(rows, body)


def bind(calendar: Calendar, indices=(0, 1)):
    """Pass the reader's actual rows, including all columns, without rewriting."""
    selections = [
        EventSelection(day, row["source_key"], row["start"], row["title"])
        for day, index in zip(("national_day", "match_day"), indices, strict=False)
        for row in (calendar.rows[index],)
    ]
    return select_events(calendar.rows, selections)


def month_request(root: Path, month="2040-02", events=EMPTY_EVENTS) -> PresenceRequest:
    request = two_zone_request(root)
    last = {"2040-02": "29", "2040-03": "31"}[month]
    metadata = replace(
        request.metadata,
        seed="SYN-calendar-seed",
        produced_at="2040-04-01T00:00:00Z",
        reference_period=month,
        observation_start=f"{month}-01",
        observation_end=f"{month}-{last}",
    )
    return replace(request, metadata=metadata, dated_events=events)


def write_month(root: Path, request: PresenceRequest) -> Month:
    root.mkdir(parents=True, exist_ok=True)
    build = build_presence(request)
    support = feed_support(root)
    directory = root / "bundle"
    report = write_feed(build, directory, request.metadata, *support, GROUPS)
    assert report.verdict == "pass"
    return Month(request, build, directory)


def read_table(month: Month, table="od_hourly") -> list[dict[str, str]]:
    with (month.directory / f"{table}.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return list(csv.DictReader(handle))


def lookup_values(month: Month, on: str) -> list[tuple]:
    return sorted(
        (
            row.origin_cell,
            row.destination_cell,
            row.day_type,
            row.summer,
            row.hour,
            row.panel_devices,
            row.expanded,
        )
        for row in dated_trips(month.build, on).flows
    )


def written_values(month: Month, day: str) -> list[tuple]:
    return sorted(
        (
            int(row["origin_cell"]),
            int(row["destination_cell"]),
            row["day_type"],
            row["summer"] == "true",
            int(row["hour"]),
            int(row["panel_devices"]),
            Decimal(row["expanded_trips"]),
        )
        for row in read_table(month)
        if row["day_type"] == day
    )


def row_digest(row: dict) -> str:
    return hashlib.sha256(
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def table_sums(month: Month, table: str) -> tuple:
    """Compare device counts and people/trips, never unlike units or row hashes."""
    rows = read_table(month, table)
    field = "expanded_presence" if table == "presence_hourly" else "expanded_trips"
    return (
        sum(int(row["panel_devices"]) for row in rows),
        sum((Decimal(row[field]) for row in rows), Decimal(0)),
    )
