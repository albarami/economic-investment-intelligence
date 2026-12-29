"""Invented calendar choices are context, never simulated event quantities."""

from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    GROUPS,
    feed_support,
    one_zone_request,
    two_zone_request,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.dated import (
    EMPTY_EVENTS,
    BoundEvents,
    EventSelection,
    select_events,
)
from eii_custodian.mobility.feed import TABLES, _known_gaps, write_feed
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import MobilityRefusal

TITLE = "Invented calendar gathering alpha"
LOCATION = "Invented calendar location alpha"
START = "2040-02-03T01:00:00"
AS_OF = "2040-01-02"
COMPLETENESS = "The calendar is not claimed to hold every event."


def _row(**changes: object) -> dict[str, object]:
    return {
        "source_key": "events_visit_qatar",
        "title": TITLE,
        "location": LOCATION,
        "start": START,
        "end": "2040-02-03T02:00:00",
        "page_sha256": "a" * 64,
        "as_of": AS_OF,
        "retrieved_utc": "2040-01-02T00:00:00Z",
        "source_period_first": None,
        "source_period_last": None,
        **changes,
    }


def _choice(day: str = "national_day", **changes: object) -> EventSelection:
    return EventSelection(
        day_type=day,
        source_key=changes.get("source_key", "events_visit_qatar"),
        start=changes.get("start", START),
        title=changes.get("title", TITLE),
    )


def _bound(count: int = 1) -> BoundEvents:
    rows = [_row(), _row(title="Invented calendar gathering beta")]
    choices = [_choice(), _choice("match_day", title=rows[1]["title"])]
    return select_events(rows, choices[:count])


def test_t1_selection_order_and_second_calendar() -> None:
    rows = [_row(), _row(title="Invented calendar gathering beta")]
    choices = [_choice(), _choice("match_day", title=rows[1]["title"])]
    second = _row(source_key="events_qncc", start="not parsed")
    for count in (0, 1, 2):
        expected = select_events(rows, choices[:count])
        assert (
            select_events([second, *reversed(rows)], reversed(choices[:count]))
            == expected
        )
        assert len(expected) == count
        assert all(item.page_sha256 == "a" * 64 for item in expected)
        assert all(item.as_of == AS_OF for item in expected)
        assert all(len(item.row_sha256) == 64 for item in expected)


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("columns_missing", "event_columns"),
        ("columns_extra", "event_columns"),
        ("row_type", "event_columns"),
        ("day", "event_day_type"),
        ("selection_type", "event_selection"),
        ("selection_start_type", "event_selection"),
        ("scalar_type", "event_columns"),
        ("source", "event_source"),
        ("duplicate_day", "event_day_duplicate"),
        ("duplicate_event", "event_reused"),
        ("missing", "event_row_missing"),
        ("duplicate_row", "event_row_ambiguous"),
        ("title_null", "event_title"),
        ("title_empty", "event_title"),
        ("title_type", "event_title"),
        ("start", "event_start_invalid"),
        ("end", "event_end_invalid"),
        ("kind", "event_end_invalid"),
        ("order", "event_end_before_start"),
        ("digest", "event_page_sha256"),
        ("as_of", "event_as_of"),
        ("as_of_timestamp", "event_as_of"),
    ],
)
def test_t2_refusal(case: str, reason: str) -> None:
    rows = [_row()]
    choices = [_choice()]
    if case == "columns_missing":
        rows[0].pop("location")
    elif case == "columns_extra":
        rows[0]["unexpected"] = None
    elif case == "row_type":
        rows = [None]
    elif case == "day":
        choices = [_choice("ramadan_day")]
    elif case == "selection_type":
        choices = [None]
    elif case == "selection_start_type":
        choices = [_choice(start=3)]
    elif case == "scalar_type":
        rows[0]["location"] = 3
    elif case == "source":
        rows[0]["source_key"] = "events_qncc"
        choices = [_choice(source_key="events_qncc")]
    elif case == "duplicate_day":
        choices *= 2
    elif case == "duplicate_event":
        choices.append(_choice("match_day"))
    elif case == "missing":
        rows = []
    elif case == "duplicate_row":
        rows *= 2
    elif case.startswith("title_"):
        title = {"title_null": None, "title_empty": "", "title_type": 3}[case]
        rows[0]["title"] = title
        choices = [_choice(title=title)]
    elif case in {"start", "end", "kind", "order"}:
        field = "start" if case == "start" else "end"
        value = {
            "start": "2040-02-30T01:00:00",
            "end": "2040-02-30T02:00:00",
            "kind": "2040-02-03",
            "order": "2040-02-03T00:00:00",
        }[case]
        rows[0][field] = value
        if field == "start":
            choices = [_choice(start=value)]
    elif case == "digest":
        rows[0]["page_sha256"] = "no digest"
    else:
        rows[0]["as_of"] = "2040-02-30" if case == "as_of" else START
    with pytest.raises(Exception) as error:
        select_events(rows, choices)
    assert type(error.value) is MobilityRefusal
    assert str(error.value) == reason


@pytest.mark.parametrize(
    "damage",
    [
        "digest",
        "row",
        "tuple",
        "hand",
        "selection",
        "binding",
        "item",
        "row_columns",
        "row_shape",
        "page_digest",
        "as_of",
    ],
)
def test_t3_bound_rechecked(tmp_path: Path, damage: str) -> None:
    request = one_zone_request(tmp_path)
    bound = _bound()
    admit_inputs(replace(request, dated_events=bound))
    if damage == "digest":
        object.__setattr__(bound[0], "row_sha256", "b" * 64)
    elif damage == "row":
        row = dict(bound[0].row)
        row["location"] = "Invented altered location"
        object.__setattr__(bound[0], "row", tuple(row.items()))
    elif damage == "binding":
        bound.binding_sha256 = "b" * 64
    elif damage == "item":
        bound = BoundEvents((None,), token=bound._token)
    elif damage == "row_columns":
        object.__setattr__(bound[0], "row", bound[0].row[:-1])
    elif damage == "row_shape":
        object.__setattr__(bound[0], "row", ("bad pair",))
    elif damage == "page_digest":
        object.__setattr__(bound[0], "page_sha256", "b" * 64)
    elif damage == "as_of":
        object.__setattr__(bound[0], "as_of", "2040-01-03")
    elif damage == "selection":
        object.__setattr__(bound[0], "selection", _choice("match_day"))
    elif damage == "tuple":
        bound = tuple(bound)
    else:
        bound = BoundEvents(tuple(bound), binding_sha256=bound.binding_sha256)
    with pytest.raises(Exception) as error:
        admit_inputs(replace(request, dated_events=bound))
    assert type(error.value) is MobilityRefusal
    assert str(error.value) == "event_binding"


def _bundles(tmp_path: Path, two_zones: bool = True) -> tuple[object, list[Path]]:
    request = (two_zone_request if two_zones else one_zone_request)(tmp_path / "inputs")
    catalogue, main, centre = feed_support(tmp_path)
    directories = []
    for count in (0, 1, 2):
        build = build_presence(replace(request, dated_events=_bound(count)))
        directory = tmp_path / f"bundle-{count}"
        write_feed(build, directory, request.metadata, catalogue, main, centre, GROUPS)
        directories.append(directory)
    return request, directories


@pytest.mark.parametrize("two_zones", [False, True])
def test_t4_tables_byte_identical(tmp_path: Path, two_zones: bool) -> None:
    _, directories = _bundles(tmp_path, two_zones)
    for name in (*TABLES, "feed_manifest"):
        suffix = "json" if name == "feed_manifest" else "csv"
        contents = [
            (directory / f"{name}.{suffix}").read_bytes() for directory in directories
        ]
        if two_zones and suffix == "csv":
            assert all(len(content.splitlines()) > 1 for content in contents)
        assert contents[0] == contents[1] == contents[2]


def test_t5_sentences(tmp_path: Path) -> None:
    request = one_zone_request(tmp_path)
    baseline = build_presence(request)
    old = [
        "Devices are not people.",
        "Expansion carries panel bias.",
        "Visitors without a local subscription are modelled, not observed.",
        "Ways back are timed by rule: from work or school in the first half hour at home, from free time one half hour after the way out; a person at an event is taken to travel from and to the home zone.",
        f"The active parameter set is {baseline.parameter_set}.",
        f"The active minimum is {baseline.minimum} panel devices.",
        f"Withheld presence rows: {baseline.withheld_presence_rows}.",
        f"Withheld flow rows: {baseline.withheld_flow_rows}.",
        f"Dropped zones: {len(baseline.dropped_zones)}.",
    ]
    for count in (0, 1, 2):
        build = build_presence(replace(request, dated_events=_bound(count)))
        expected = []
        for index, day in enumerate(("national_day", "match_day")):
            expected.append(
                f"For {day}, one dated event of the calendar events_visit_qatar, as of {AS_OF}, was chosen."
                if index < count
                else f"For {day}, no dated event was chosen."
            )
        assert _known_gaps(build) == [*old, *expected, COMPLETENESS]
    assert request.dated_events is EMPTY_EVENTS


def test_t6_no_event_details_in_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, directories = _bundles(tmp_path)
    text = repr((_choice(), _bound(2))) + str(_choice()) + str(_bound())
    for directory in directories:
        for path in directory.iterdir():
            text += path.read_text(encoding="utf-8")
    with pytest.raises(MobilityRefusal) as error:
        select_events([_row(), _row()], [_choice()])
    captured = capsys.readouterr()
    text += str(error.value) + repr(error.value) + captured.out + captured.err
    for secret in (
        TITLE,
        "Invented calendar gathering beta",
        LOCATION,
        START,
        "a" * 64,
    ):
        assert secret not in text


@given(
    copies=st.integers(min_value=0, max_value=4),
    others=st.integers(min_value=0, max_value=4),
    day=st.sampled_from(("national_day", "match_day")),
    title=st.text(alphabet="abcdef ", min_size=1).filter(
        lambda value: bool(value.strip())
    ),
    reverse=st.booleans(),
)
@settings(deadline=None)
def test_t7_exactly_one_key(
    copies: int, others: int, day: str, title: str, reverse: bool
) -> None:
    rows = [_row(title=title) for _ in range(copies)]
    rows.extend(_row(source_key="events_qncc", title=title) for _ in range(others))
    if reverse:
        rows.reverse()
    choice = _choice(day, title=title)
    if copies == 1:
        assert len(select_events(rows, [choice])) == 1
    else:
        reason = "event_row_missing" if copies == 0 else "event_row_ambiguous"
        with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
            select_events(rows, [choice])


def test_t9_handed_rows_only(monkeypatch: pytest.MonkeyPatch) -> None:
    rows, choices = [_row()], [_choice()]

    def no_io(*args: object, **kwargs: object) -> None:
        pytest.fail("calendar selection attempted I/O")

    monkeypatch.setattr("builtins.open", no_io)
    monkeypatch.setattr(Path, "open", no_io)
    monkeypatch.setattr("socket.socket", no_io)
    assert len(select_events(rows, choices)) == 1
