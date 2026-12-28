"""Dated-event projection from independently selected S2-T29 calendar snapshots."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .assembly import AssemblyError
from .assembly_io import read_object
from .fetch import page_records
from .fetch.page_records import PageError
from .fetch.registry import Entry
from .fetch.snapshots import Snapshot, read_snapshot

if TYPE_CHECKING:
    from .assembly_adapters import Production

EVENT_METHOD = "dated_event_rows@v1"
EVENT_WRITER = "page_acquire.fetch@v2"
EVENT_TABLE = "pub_dated_event"
EVENT_KEYS = {
    "events_visit_qatar": "events_visit_qatar",
    "events_qncc": "events_qncc",
}
EVENT_TABLES: dict[str, tuple[str, ...]] = {
    "events_qncc": (EVENT_TABLE,),
    "events_visit_qatar": (EVENT_TABLE,),
}
EVENT_ORDER = ("events_visit_qatar", "events_qncc")
_EVENT_STAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    r"(?:T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})?)?"
)


def _event_instant(value: object) -> tuple[str, date | datetime]:
    if not isinstance(value, str) or _EVENT_STAMP.fullmatch(value) is None:
        raise ValueError
    if "T" not in value:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return "date", parsed
    parsed_dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return ("aware" if parsed_dt.tzinfo is not None else "naive"), parsed_dt


def _check_event_dates(row: Mapping[str, object]) -> None:
    try:
        start_kind, start = _event_instant(row.get("start"))
    except (TypeError, ValueError):
        raise PageError("event_start_invalid") from None
    try:
        end_kind, end = _event_instant(row.get("end"))
    except (TypeError, ValueError):
        raise PageError("event_end_invalid") from None
    if start_kind != end_kind:
        raise PageError("event_end_invalid")
    if end < start:
        raise PageError("event_end_before_start")


def _parse_event_snapshot(
    snapshot: Snapshot,
    entry: Entry,
    declaration: Mapping[str, Any],
    event_payload: Mapping[str, object],
) -> dict[str, object]:
    from .fetch.page_acquire import validate_entry
    from .fetch.page_html import ShapeError

    try:
        validate_entry(entry, declaration)
    except ShapeError as exc:
        raise PageError(str(exc)) from None
    if snapshot.sidecar.get("source_id") != entry.source_id:
        raise PageError("receipt_missing")
    if "licence_basis" not in snapshot.sidecar:
        raise PageError("receipt_missing")
    return {
        "source_id": entry.source_id,
        "rows": page_records.parse_body(snapshot.body, entry, declaration),
        "page_sha256": snapshot.sha256,
        "raw_identity": snapshot.sha256,
        "as_of": event_payload["as_of"],
        "source_period": [
            event_payload.get("period_first"),
            event_payload.get("period_last"),
        ],
        "retrieved_utc": event_payload["retrieved_utc"],
        "method": EVENT_METHOD,
        "provenance": "Public",
        "completeness": "unknown",
    }


def _event_calendar(
    cache: Path,
    entry: Entry,
    declaration: Mapping[str, Any],
    payload: Mapping[str, Any],
) -> Snapshot:
    inputs = payload.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        raise PageError("receipt_missing")
    calendar = inputs[0]
    if not isinstance(calendar, dict):
        raise PageError("receipt_missing")
    if calendar.get("key") != "inputs/input-0":
        raise PageError("receipt_missing")
    if len(inputs) > 2:
        raise PageError("receipt_missing")
    if len(inputs) == 2:
        terms = inputs[1]
        if not isinstance(terms, dict):
            raise PageError("receipt_missing")
        if terms.get("key") != "inputs/input-1":
            raise PageError("receipt_missing")
        if entry.terms_url and terms.get("url") != entry.terms_url:
            raise PageError("receipt_missing")
    directory = cache / entry.key / "inputs" / "input-0"
    raw = read_snapshot(directory, str(calendar.get("identity", "")))
    calendar_url = calendar.get("url")
    if raw.sha256 != calendar.get("sha256"):
        raise PageError("receipt_missing")
    if calendar.get("extension") != "html":
        raise PageError("receipt_missing")
    if calendar.get("representation") != "form_secret_removed":
        raise PageError("receipt_missing")
    if raw.sidecar.get("source_id") != entry.source_id:
        raise PageError("receipt_missing")
    if raw.sidecar.get("key") != entry.key:
        raise PageError("receipt_missing")
    if raw.sidecar.get("representation") != "form_secret_removed":
        raise PageError("receipt_missing")
    if calendar_url != declaration.get("url"):
        raise PageError("receipt_missing")
    if calendar_url != raw.sidecar.get("fetch_url"):
        raise PageError("receipt_missing")
    if calendar_url == entry.terms_url:
        raise PageError("receipt_missing")
    if "licence_basis" not in raw.sidecar:
        raise PageError("receipt_missing")
    return raw


def _row_period(payload: Mapping[str, object]) -> tuple[object, object]:
    """Return the two stored period labels, or refuse a half pair."""
    first = payload.get("period_first")
    last = payload.get("period_last")
    if (first is None) != (last is None):
        raise PageError("event_period_pair")
    return first, last


def dated_event_rows(
    cache: Path, entry: Entry, *, expected: tuple[str, str] | None
) -> tuple[dict[str, object], ...]:
    """Project one selected v2 calendar snapshot into pub_dated_event rows."""
    from .fetch.page_acquire import METHOD as WRITER
    from .fetch.page_html import ShapeError
    from .fetch.page_schema import json_body, period

    if EVENT_KEYS.get(entry.key) != entry.source_id:
        raise PageError("schema_missing")
    parsed = page_records.selected_page(cache, entry)
    identity = parsed.receipt_path.name.removesuffix(".meta.json")
    if expected is None or tuple(expected) != (identity, parsed.sha256):
        raise PageError("snapshot_selection_invalid")
    try:
        payload = json_body(parsed.body)
    except ShapeError:
        raise PageError("schema_missing") from None
    if not isinstance(payload, dict):
        raise PageError("schema_missing")
    if payload.get("version") != 2:
        raise PageError("schema_missing")
    if payload.get("source_id") != entry.source_id:
        raise PageError("schema_missing")
    if payload.get("method") != WRITER:
        raise PageError("schema_missing")
    if payload.get("provenance") != "Public":
        raise PageError("schema_missing")
    if payload.get("completeness") != "unknown":
        raise PageError("schema_missing")
    if not isinstance(payload.get("rows"), list):
        raise PageError("schema_missing")
    if any(not isinstance(row, dict) for row in payload["rows"]):
        raise PageError("schema_missing")
    if not isinstance(payload.get("inputs"), list):
        raise PageError("schema_missing")
    if parsed.sidecar.get("source_id") != entry.source_id:
        raise PageError("receipt_missing")
    if parsed.sidecar.get("retrieved_utc") != payload.get("retrieved_utc"):
        raise PageError("receipt_missing")
    if parsed.sidecar.get("as_of") != payload.get("as_of"):
        raise PageError("receipt_missing")
    if parsed.sidecar.get("method") != WRITER:
        raise PageError("receipt_missing")
    if parsed.sidecar.get("period_first") != payload.get("period_first"):
        raise PageError("receipt_missing")
    if parsed.sidecar.get("period_last") != payload.get("period_last"):
        raise PageError("receipt_missing")
    period_first, period_last = _row_period(payload)
    for row in payload["rows"]:
        _check_event_dates(row)
    declaration = page_records.load_declaration(entry.key)
    calendar = _event_calendar(cache, entry, declaration, payload)
    replayed = _parse_event_snapshot(calendar, entry, declaration, payload)
    replayed_rows = replayed.get("rows")
    if not isinstance(replayed_rows, list):
        raise PageError("schema_missing")
    encoded = json.dumps(payload["rows"], sort_keys=True, default=str)
    replayed_encoded = json.dumps(replayed_rows, sort_keys=True, default=str)
    if encoded != replayed_encoded:
        raise PageError("event_rows_mismatch")
    try:
        first, last = period(list(replayed_rows), list(declaration["period_fields"]))
    except ShapeError as exc:
        raise PageError(str(exc)) from None
    if entry.period_last and (last is None or last < entry.period_last):
        raise PageError("stale_period")
    if entry.row_count_min is not None and len(replayed_rows) < entry.row_count_min:
        raise PageError("row_count")
    if entry.row_count_max is not None and len(replayed_rows) > entry.row_count_max:
        raise PageError("row_count")
    if (first, last) != (payload.get("period_first"), payload.get("period_last")):
        raise PageError("event_period_mismatch")
    rows = []
    for row in replayed_rows:
        rows.append(
            {
                "source_key": entry.key,
                "title": row.get("title"),
                "location": row.get("location"),
                "start": row["start"],
                "end": row["end"],
                "page_sha256": calendar.sha256,
                "as_of": payload["as_of"],
                "retrieved_utc": payload["retrieved_utc"],
                "source_period_first": period_first,
                "source_period_last": period_last,
            }
        )
    return tuple(rows)


def check_event_sources(build: Production) -> None:
    """Admit each active calendar independently and reserve the event table."""
    seen: set[str] = set()
    for entry in build.entries:
        if entry.key not in EVENT_TABLES:
            if EVENT_TABLE in entry.release_tables:
                raise AssemblyError("assembly_event_sources_invalid")
            continue
        if entry.skip_reason:
            continue
        if (
            entry.key in seen
            or entry.source_id != EVENT_KEYS[entry.key]
            or tuple(entry.release_tables) != EVENT_TABLES[entry.key]
        ):
            raise AssemblyError("assembly_event_sources_invalid")
        seen.add(entry.key)


def emit_table(build: Production) -> None:
    """Emit only active calendars, in publisher order, after selection."""
    check_event_sources(build)
    active = [
        entry
        for entry in build.entries
        if entry.key in EVENT_TABLES and not entry.skip_reason
    ]
    if not active:
        return
    rows: list[dict[str, object]] = []
    by_key = {entry.key: entry for entry in active}
    sources = tuple(key for key in EVENT_ORDER if key in by_key)
    try:
        for key in sources:
            entry = by_key[key]
            rows.extend(
                dated_event_rows(
                    build.cache,
                    entry,
                    expected=build.selection_reads[entry.key],
                )
            )
    except PageError as exc:
        raise AssemblyError(str(exc)) from None
    except KeyError:
        raise AssemblyError("assembly_lineage_missing") from None
    build.table(EVENT_TABLE, rows, sources)
    stored = read_object(build.cache, "assembly/reviewed_selections.json")
    build.record(
        "reviewed_selections",
        {
            "selected": stored["selected"],
            "tables": build.tables.copy(),
            "page_public_totals": stored.get("page_public_totals"),
            "dated_event_sources": list(sources),
            "dated_event_method": EVENT_METHOD,
            "dated_event_writer": EVENT_WRITER,
        },
    )
