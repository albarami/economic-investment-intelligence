"""Bind handed calendar rows to event-day context without changing quantities."""

import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Self

from eii_custodian.publicdata.dated_events import _check_event_dates
from eii_custodian.publicdata.fetch.page_records import PageError

COLUMNS = (
    "source_key",
    "title",
    "location",
    "start",
    "end",
    "page_sha256",
    "as_of",
    "retrieved_utc",
    "source_period_first",
    "source_period_last",
)
EVENT_DAYS = ("national_day", "match_day")
_TOKEN = object()


@dataclass(frozen=True)
class EventSelection:
    """One internal table key assigned to one simulated event day."""

    day_type: str
    source_key: str
    start: str = field(repr=False)
    title: str = field(repr=False)


@dataclass(frozen=True)
class BoundEvent:
    """Internal row and its lineage; event details have no text representation."""

    selection: EventSelection = field(repr=False)
    row: tuple[tuple[str, object], ...] = field(repr=False)
    source_key: str
    page_sha256: str = field(repr=False)
    as_of: str
    row_sha256: str = field(repr=False)


class BoundEvents(tuple[BoundEvent, ...]):
    """Choices with retained rows and a binding checked again at admission."""

    _token: object
    binding_sha256: str

    def __new__(
        cls,
        events: Sequence[BoundEvent] = (),
        *,
        token: object = None,
        binding_sha256: str = "",
    ) -> Self:
        value = super().__new__(cls, events)
        value._token = token
        value.binding_sha256 = binding_sha256
        return value

    def __repr__(self) -> str:
        return "BoundEvents(<internal>)"

    __str__ = __repr__


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _binding(events: Sequence[BoundEvent]) -> str:
    return _digest(
        [
            [
                item.selection.day_type,
                item.selection.source_key,
                item.selection.start,
                item.selection.title,
                item.row_sha256,
            ]
            for item in events
        ]
    )


def _chosen(row: Mapping[str, object], selection: EventSelection) -> BoundEvent:
    from eii_custodian.mobility.models import MobilityRefusal

    if any(value is not None and not isinstance(value, str) for value in row.values()):
        raise MobilityRefusal("event_columns")
    try:
        _check_event_dates(row)
    except PageError as error:
        raise MobilityRefusal(str(error)) from None
    digest = row["page_sha256"]
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-fA-F]{64}", digest) is None:
        raise MobilityRefusal("event_page_sha256")
    as_of = row["as_of"]
    try:
        if not isinstance(as_of, str) or date.fromisoformat(as_of).isoformat() != as_of:
            raise ValueError
    except ValueError:
        raise MobilityRefusal("event_as_of") from None
    return BoundEvent(
        selection,
        tuple((name, row[name]) for name in COLUMNS),
        selection.source_key,
        digest,
        as_of,
        _digest(dict(row)),
    )


def select_events(
    rows: Iterable[Mapping[str, object]], selections: Iterable[EventSelection]
) -> BoundEvents:
    """Select zero, one or two unique keys of the first calendar, in day order."""
    from eii_custodian.mobility.models import MobilityRefusal

    handed = tuple(rows)
    for row in handed:
        if not isinstance(row, Mapping) or set(row) != set(COLUMNS):
            raise MobilityRefusal("event_columns")
    days: set[str] = set()
    keys: set[tuple[str, str, str]] = set()
    chosen = []
    for selection in selections:
        if type(selection) is not EventSelection or not isinstance(
            selection.start, str
        ):
            raise MobilityRefusal("event_selection")
        if (
            not isinstance(selection.day_type, str)
            or selection.day_type not in EVENT_DAYS
        ):
            raise MobilityRefusal("event_day_type")
        if selection.source_key != "events_visit_qatar":
            raise MobilityRefusal("event_source")
        if not isinstance(selection.title, str) or not selection.title.strip():
            raise MobilityRefusal("event_title")
        if selection.day_type in days:
            raise MobilityRefusal("event_day_duplicate")
        key = (selection.source_key, selection.start, selection.title)
        if key in keys:
            raise MobilityRefusal("event_reused")
        matched = [
            row
            for row in handed
            if (row["source_key"], row["start"], row["title"]) == key
        ]
        if not matched:
            raise MobilityRefusal("event_row_missing")
        if len(matched) != 1:
            raise MobilityRefusal("event_row_ambiguous")
        chosen.append(_chosen(matched[0], selection))
        days.add(selection.day_type)
        keys.add(key)
    chosen.sort(key=lambda item: EVENT_DAYS.index(item.selection.day_type))
    return BoundEvents(chosen, token=_TOKEN, binding_sha256=_binding(chosen))


def check_bound_events(value: object) -> BoundEvents:
    """Replay selection and compare every retained value before context is used."""
    from eii_custodian.mobility.models import MobilityRefusal

    if type(value) is not BoundEvents or value._token is not _TOKEN:
        raise MobilityRefusal("event_binding")
    if any(type(item) is not BoundEvent for item in value):
        raise MobilityRefusal("event_binding")
    try:
        replayed = select_events(
            (dict(item.row) for item in value), (item.selection for item in value)
        )
    except (MobilityRefusal, TypeError, ValueError):
        raise MobilityRefusal("event_binding") from None
    if (
        tuple(replayed) != tuple(value)
        or replayed.binding_sha256 != value.binding_sha256
    ):
        raise MobilityRefusal("event_binding")
    return value


EMPTY_EVENTS = BoundEvents((), token=_TOKEN, binding_sha256=_binding(()))
