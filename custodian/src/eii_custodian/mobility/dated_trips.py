"""Look up the written trips of a chosen dated scenario."""

from dataclasses import dataclass, field
from datetime import date

from eii_custodian.mobility.cube import CubeResult
from eii_custodian.mobility.dated import check_bound_events
from eii_custodian.mobility.models import FlowCount, MobilityRefusal


@dataclass(frozen=True)
class DatedTrips:
    """Existing scenario rows and lineage, with calendar details hidden in text."""

    on: str = field(repr=False)
    day_type: str
    source_key: str
    page_sha256: str = field(repr=False)
    as_of: str = field(repr=False)
    row_sha256: str = field(repr=False)
    flows: tuple[FlowCount, ...] = field(repr=False)


def dated_trips(build: CubeResult, on: str) -> DatedTrips:
    """Resolve one written calendar date to one checked event's retained flows."""
    try:
        parsed = date.fromisoformat(on)
    except (TypeError, ValueError):
        raise MobilityRefusal("event_date_invalid") from None
    if parsed.isoformat() != on:
        raise MobilityRefusal("event_date_invalid")
    events = check_bound_events(build.dated_events)
    if not events:
        raise MobilityRefusal("event_date_missing")
    matched = []
    for event in events:
        row = dict(event.row)
        if str(row["start"])[:10] <= on <= str(row["end"])[:10]:
            matched.append(event)
    if not matched:
        raise MobilityRefusal("event_date_unbound")
    if len(matched) != 1:
        raise MobilityRefusal("event_date_ambiguous")
    event = matched[0]
    day = event.selection.day_type
    flows = tuple(row for row in build.flows if row.day_type == day)
    if not flows:
        raise MobilityRefusal("event_trips_missing")
    return DatedTrips(
        on=on,
        day_type=day,
        source_key=event.source_key,
        page_sha256=event.page_sha256,
        as_of=event.as_of,
        row_sha256=event.row_sha256,
        flows=flows,
    )
