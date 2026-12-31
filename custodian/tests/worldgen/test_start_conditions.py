"""The start check of the first full world build: a closed list, the first missing name.

Every record, word and source here is invented and lives in a folder of the test.
"""

from __future__ import annotations

import ast
import hashlib
import itertools
import json
import tempfile
import traceback
from collections.abc import Callable, Collection
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_worldgen_activity_sections import REVIEWED, row, write_csv
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.worldgen import start_conditions as start
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.register.reader import _activity_map

ROOT = repository_root(Path(__file__))
ISIC = load_isic(ROOT / "custodian/worldgen/isic_rev4.toml")
MODULE = ROOT / "custodian/src/eii_custodian/worldgen/start_conditions.py"
# No reviewed map is committed yet; this is where the test looks for one today.
COMMITTED_MAP = ROOT / "custodian/worldgen/register/activity_map.json"
COMMITTED_WORDS = ROOT / "custodian/worldgen/register/register_words.csv"
FIXED = (
    "decision_0030",
    "decision_0033",
    "activity_map",
    "nationality_words",
    "status_words",
    "decision_0245",
)
ORDER = (*FIXED, "source")
RECORDS = {
    "0030": "Accepted, as amended by later records",
    "0033": "Accepted",
    "0245": "In force since 2026-12-26: an invented acceptance",
}
HEADER = "field,source,published,public_source,value,status,reviewed_on\n"
NATIONALITY_ROW = (
    "establishment_nationality,biz_register,SYN Nation Word,SYN list,"
    "invented_group_alpha,mapped,2031-01-02\n"
)
REGISTRATION_ROW = (
    "registration_status,biz_register,SYN State Word,SYN list,active,mapped,"
    "2031-01-02\n"
)
LICENCE_ROW = (
    "licence_status,fc_register,SYN Licence Word,SYN list,,no_value,2031-01-02\n"
)
# Two of the handed-over keys, in an order that is not the alphabet.
SOURCE_KEYS = ("fc_register", "events_visit_qatar")
HANDED_FILLS = (
    ("fc_register", "world_input"),
    ("events_visit_qatar", "pub_dated_event"),
    ("weather_openmeteo/2024-2025/point", "world_input"),
)
CONFIRMED_BOUND = 4096
CONFIRMED_DAY = "2031-05-06"
CONFIRMED_EVIDENCE = "invented confirmation of an invented bound"
STAMP = "2031-05-06T07:08:09Z"
DAY = "2031-05-06"
PLANTED_FOLDER = "syn-planted-folder"
PLANTED_WORD = "SYN Planted Word"
# Deeper than the reader of the map can follow.
DEPTH = 200000

Change = Callable[[start.StartInputs], start.StartInputs]


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _confirmed_bounds(path: Path) -> Path:
    """An invented file whose three handed-over bounds are confirmed."""
    rows = []
    for key, fills in HANDED_FILLS:
        rows.append(
            f'"{key}":\n'
            f"  byte_bound: {CONFIRMED_BOUND}\n"
            f'  confirmed_on: "{CONFIRMED_DAY}"\n'
            f'  evidence: "{CONFIRMED_EVIDENCE}"\n'
            f"  fills: {fills}\n"
        )
    return _write(path, "".join(rows))


def _table(*rows: str) -> str:
    return "| | |\n|---|---|\n" + "".join(f"| {row} |\n" for row in rows)


def _record(number: str, *tables: str) -> str:
    """One invented record: its title, its head table, then any later table."""
    later = "".join(f"\n## A later table\n\n{table}" for table in tables[1:])
    return (
        f"# Decision {number}: an invented record\n\n{tables[0]}"
        f"\n## Context\n\nInvented words only.\n{later}"
    )


def _head(status: str) -> str:
    return _table(f"Status | {status}", "Date | 2031-01-02", "Owner | An invented one")


def _copy(cache: Path, key: str) -> start.SourceCopy:
    """Publish one invented kept copy through the writer of main."""
    snapshot = publish_snapshot(
        cache / key,
        "json",
        json.dumps({"invented": key}).encode(),
        {"source_id": key, "key": key, "retrieved_utc": STAMP, "source_modified": ""},
    )
    return start.SourceCopy(key=key, folder=cache / key, identity=snapshot.sha256)


def _world(
    folder: Path,
    away: Collection[str] = (),
    copies: tuple[start.SourceCopy, ...] | None = None,
    reviewed: Path | None = None,
) -> start.StartInputs:
    """Write every invented condition into `folder`, except the ones in `away`."""
    decisions = folder / "decisions"
    decisions.mkdir(parents=True)
    for number, status in RECORDS.items():
        if f"decision_{number}" not in away:
            _write(_record_path(decisions, number), _record(number, _head(status)))
    activity = folder / "activity.json"
    if "activity_map" not in away:
        _write(activity, json.dumps({"syn category": "A", "syn type": "B"}))
    if reviewed is None:
        write_csv(
            folder / "sections.csv",
            [row("SYN category"), row("SYN type", section="B")],
        )
    rows = "" if "nationality_words" in away else NATIONALITY_ROW
    rows += "" if "status_words" in away else REGISTRATION_ROW + LICENCE_ROW
    if copies is None:
        copies = tuple(_copy(folder / "cache", key) for key in SOURCE_KEYS)
    return start.StartInputs(
        decisions=decisions,
        activity_map=activity,
        activity_sections=reviewed if reviewed is not None else folder / "sections.csv",
        isic=ISIC,
        words=_write(folder / "words.csv", HEADER + rows),
        sources=copies[1:] if "source" in away else copies,
        required_sources=frozenset(SOURCE_KEYS),
        handed_sources=_confirmed_bounds(folder / "handed_sources.yaml"),
    )


def _record_path(decisions: Path, number: str) -> Path:
    return decisions / f"{number}-an-invented-record.md"


def _public(name: str) -> str:
    """A source is named by its registry key; every other condition by itself."""
    return SOURCE_KEYS[0] if name == "source" else name


def _refusal(inputs: start.StartInputs) -> WorldRefusal:
    with pytest.raises(WorldRefusal) as caught:
        start.require_start(inputs)
    return caught.value


# The ways to take one condition away, each as a change of a whole world.


def _record_text(number: str, text: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        _write(_record_path(inputs.decisions, number), text)
        return inputs

    return change


def _status(number: str, status: str) -> Change:
    return _record_text(number, _record(number, _head(status)))


def _no_record(number: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        _record_path(inputs.decisions, number).unlink()
        return inputs

    return change


def _second_record(number: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        second = inputs.decisions / f"{number}-a-second-invented-record.md"
        _write(second, _record(number, _head("Accepted")))
        return inputs

    return change


def _folder_for_a_record(number: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        path = _record_path(inputs.decisions, number)
        path.unlink()
        path.mkdir()
        return inputs

    return change


def _record_not_utf8(number: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        text = _record(number, _head(f"Accepted {PLANTED_WORD}"))
        _record_path(inputs.decisions, number).write_bytes(
            text.encode().replace(b"Accepted ", b"Accepted \xff ")
        )
        return inputs

    return change


def _longer_number_beside(number: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        beside = inputs.decisions / f"{number}0-an-invented-neighbour.md"
        _write(beside, _record(number + "0", _head("Proposed")))
        return inputs

    return change


def _map(body: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        _write(inputs.activity_map, body)
        return inputs

    return change


def _no_map(inputs: start.StartInputs) -> start.StartInputs:
    inputs.activity_map.unlink()
    return inputs


def _words(body: str) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        _write(inputs.words, body)
        return inputs

    return change


def _words_bytes(body: bytes) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        inputs.words.write_bytes(body)
        return inputs

    return change


def _no_words(inputs: start.StartInputs) -> start.StartInputs:
    inputs.words.unlink()
    return inputs


def _first_source(
    change_copy: Callable[[start.SourceCopy], start.SourceCopy],
) -> Change:
    def change(inputs: start.StartInputs) -> start.StartInputs:
        first, *rest = inputs.sources
        return replace(inputs, sources=(change_copy(first), *rest))

    return change


def _body(copy: start.SourceCopy) -> Path:
    return copy.folder / DAY / f"{copy.identity}.json"


def _receipt(copy: start.SourceCopy) -> Path:
    return copy.folder / DAY / f"{copy.identity}.meta.json"


def _index(copy: start.SourceCopy) -> Path:
    return copy.folder / "index" / f"{copy.identity}.json"


def _changed_byte(copy: start.SourceCopy) -> start.SourceCopy:
    """Same length, one other byte: only a read of the body can tell."""
    body = bytearray(_body(copy).read_bytes())
    body[-1] ^= 1
    _body(copy).write_bytes(bytes(body))
    return copy


def _without(part: Callable[[start.SourceCopy], Path]) -> Change:
    def change_copy(copy: start.SourceCopy) -> start.SourceCopy:
        part(copy).unlink()
        return copy

    return _first_source(change_copy)


def _not_handed_over(inputs: start.StartInputs) -> start.StartInputs:
    return replace(inputs, sources=inputs.sources[1:])


def _handed_over_twice(inputs: start.StartInputs) -> start.StartInputs:
    return replace(inputs, sources=(*inputs.sources, inputs.sources[0]))


# T1: everything there.


def test_everything_there_names_nothing_and_returns(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


def test_the_closed_list_holds_the_fixed_names_in_their_order() -> None:
    assert start.CONDITIONS == ORDER


# T2: each condition taken away alone.

TAKEN_AWAY = [
    pytest.param("decision_0030", _no_record("0030"), id="decision_0030-no-file"),
    pytest.param(
        "decision_0030", _status("0030", "Proposed"), id="decision_0030-proposed"
    ),
    pytest.param("decision_0033", _no_record("0033"), id="decision_0033-no-file"),
    pytest.param(
        "decision_0033",
        _status("0033", "Proposed. It stays proposed until an invented read"),
        id="decision_0033-proposed",
    ),
    pytest.param("activity_map", _no_map, id="activity_map-no-file"),
    pytest.param("activity_map", _map("{}"), id="activity_map-no-row"),
    pytest.param("activity_map", _map('["A"]'), id="activity_map-no-object"),
    pytest.param(
        "activity_map",
        _map("[" * DEPTH + "]" * DEPTH),
        id="activity_map-nested-too-deep",
    ),
    pytest.param(
        "nationality_words",
        _words(HEADER + REGISTRATION_ROW + LICENCE_ROW),
        id="nationality_words-no-row",
    ),
    pytest.param(
        "status_words", _words(HEADER + NATIONALITY_ROW), id="status_words-no-row"
    ),
    pytest.param("decision_0245", _no_record("0245"), id="decision_0245-no-file"),
    pytest.param(
        "decision_0245",
        _status("0245", "Proposed, 2031-01-02"),
        id="decision_0245-proposed",
    ),
    pytest.param("source", _not_handed_over, id="source-not-handed-over"),
]


@pytest.mark.parametrize("name,change", TAKEN_AWAY)
def test_one_condition_taken_away_is_named_alone(
    tmp_path: Path, name: str, change: Change
) -> None:
    inputs = change(_world(tmp_path))
    assert start.missing_conditions(inputs) == (_public(name),)
    assert _refusal(inputs).args == (f"start_{name}",)


@pytest.mark.parametrize(
    "code,there",
    [
        ("A", True),
        ("47", False),
        ("4711", False),
        ("Z", False),
        ("00", False),
        ("471", False),
        ("a", False),
        ("", False),
        (" A", False),
    ],
)
def test_each_code_of_the_map_is_one_the_classification_accepts(
    tmp_path: Path, code: str, there: bool
) -> None:
    body = json.dumps({"syn category": "A", "syn type": code})
    inputs = _map(body)(_world(tmp_path))
    if there:
        write_csv(
            inputs.activity_sections,
            [row("SYN category"), row("SYN type", section=code)],
        )
    assert start.missing_conditions(inputs) == (() if there else ("activity_map",))


# T3: two and three taken away together.


@pytest.mark.parametrize(
    "away",
    [*itertools.combinations(ORDER, 2), *itertools.combinations(ORDER, 3)],
    ids="+".join,
)
def test_two_and_three_taken_away_keep_the_fixed_order(
    tmp_path: Path, away: tuple[str, ...]
) -> None:
    inputs = _world(tmp_path, away=tuple(reversed(away)))
    expected = tuple(_public(name) for name in ORDER if name in away)
    assert start.missing_conditions(inputs) == expected
    first = next(name for name in ORDER if name in away)
    assert _refusal(inputs).args == (f"start_{first}",)


# T4: the forms of a status, and of a record.

STATUSES = [
    ("Accepted", True),
    ("Accepted, as amended by later records", True),
    ("Accepted by an invented reader on 2031-01-02", True),
    ("In force since 2026-12-26: an invented acceptance", True),
    ("In force since 2026-12-26", True),
    ("In force", False),
    ("In force since", False),
    ("In force since its merge on 2026-12-25", True),
    ("In force since 2026-02-30", False),
    ("In force since 2026-12-261", False),
    ("In force sincerely 2026-12-26", False),
    ("Not accepted", False),
    ("Proposed", False),
    ("Proposed; once Accepted it binds", False),
    ("", False),
    ("Acceptedly so", False),
    ("accepted", False),
]


@pytest.mark.parametrize("status,there", STATUSES)
def test_the_forms_of_a_status(tmp_path: Path, status: str, there: bool) -> None:
    inputs = _status("0033", status)(_world(tmp_path))
    assert start.missing_conditions(inputs) == (() if there else ("decision_0033",))


ACCEPTED = "Status | Accepted"
NO_STATUS = _table("Date | 2031-01-02", "Owner | An invented one")
RECORD_FAULTS = [
    pytest.param(
        _record_text("0033", _record("0033", _table(ACCEPTED, ACCEPTED))),
        id="two-status-lines",
    ),
    pytest.param(_second_record("0033"), id="two-files"),
    pytest.param(_folder_for_a_record("0033"), id="unreadable-a-folder"),
    pytest.param(_record_not_utf8("0033"), id="unreadable-no-text"),
    pytest.param(_record_text("0033", _record("0033", NO_STATUS)), id="no-status-line"),
    pytest.param(
        _record_text("0033", _record("0033", NO_STATUS, _table(ACCEPTED))),
        id="accepted-only-in-a-second-table",
    ),
    pytest.param(
        _record_text("0033", _record("0033", _head("Proposed"), _table(ACCEPTED))),
        id="proposed-in-the-head-accepted-further-down",
    ),
    pytest.param(
        _record_text(
            "0033",
            "# Decision 0033: an invented record\n\nInvented words first.\n\n"
            + _table(ACCEPTED),
        ),
        id="no-head-table-under-the-title",
    ),
]


@pytest.mark.parametrize("change", RECORD_FAULTS)
def test_a_record_that_does_not_count(tmp_path: Path, change: Change) -> None:
    inputs = change(_world(tmp_path))
    assert start.missing_conditions(inputs) == ("decision_0033",)
    assert _refusal(inputs).args == ("start_decision_0033",)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(
            _record_text(
                "0033",
                _record("0033", _head("Accepted"), _table("Status | Proposed")),
            ),
            id="accepted-in-the-head-another-status-further-down",
        ),
        pytest.param(_longer_number_beside("0033"), id="a-longer-number-beside-it"),
    ],
)
def test_a_record_that_still_counts(tmp_path: Path, change: Change) -> None:
    assert start.missing_conditions(change(_world(tmp_path))) == ()


# T5: the words.

BOTH_WORDS = ("nationality_words", "status_words")
REFUSED_ROW = f"unknown_field,biz_register,{PLANTED_WORD},SYN list,,mapped,2031-01-02\n"
ALL_ROWS = NATIONALITY_ROW + REGISTRATION_ROW + LICENCE_ROW
NOT_TEXT = (HEADER + ALL_ROWS).encode() + PLANTED_WORD.encode() + b" \xff\n"
LONG_ROW = (
    "licence_status,biz_register,"
    + "SYN " * 40000
    + ",SYN list,active,mapped,2031-01-02\n"
)


@pytest.mark.parametrize(
    "change,missing",
    [
        pytest.param(_words(HEADER), BOTH_WORDS, id="header-alone"),
        pytest.param(
            _words(HEADER + NATIONALITY_ROW + REGISTRATION_ROW),
            ("status_words",),
            id="licence-status-without-a-row",
        ),
        pytest.param(
            _words(HEADER + NATIONALITY_ROW + LICENCE_ROW),
            ("status_words",),
            id="registration-status-without-a-row",
        ),
        pytest.param(
            _words(HEADER + ALL_ROWS + REFUSED_ROW),
            BOTH_WORDS,
            id="a-row-the-reader-refuses",
        ),
        pytest.param(_words(ALL_ROWS), BOTH_WORDS, id="no-header"),
        pytest.param(_words_bytes(NOT_TEXT), BOTH_WORDS, id="no-text"),
        pytest.param(
            _words(HEADER + ALL_ROWS + LONG_ROW), BOTH_WORDS, id="a-field-too-long"
        ),
        pytest.param(_no_words, BOTH_WORDS, id="no-file"),
    ],
)
def test_the_words(tmp_path: Path, change: Change, missing: tuple[str, ...]) -> None:
    inputs = change(_world(tmp_path))
    assert start.missing_conditions(inputs) == missing
    assert _refusal(inputs).args == (f"start_{missing[0]}",)


# T6: a source.


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_first_source(_changed_byte), id="a-changed-byte-in-the-body"),
        pytest.param(_without(_receipt), id="a-missing-receipt"),
        pytest.param(_without(_index), id="a-missing-index"),
        pytest.param(_without(_body), id="a-missing-body"),
        pytest.param(
            _first_source(lambda copy: replace(copy, identity="no-hash-at-all")),
            id="an-identity-that-is-no-hash",
        ),
        pytest.param(
            _first_source(lambda copy: replace(copy, identity=None)),
            id="no-identity",
        ),
        pytest.param(
            _first_source(lambda copy: replace(copy, folder=copy.folder / "absent")),
            id="a-folder-that-is-not-there",
        ),
        pytest.param(_not_handed_over, id="asked-for-and-not-handed-over"),
        pytest.param(_handed_over_twice, id="handed-over-twice"),
    ],
)
def test_a_source_that_does_not_count(tmp_path: Path, change: Change) -> None:
    inputs = change(_world(tmp_path))
    assert start.missing_conditions(inputs) == (SOURCE_KEYS[0],)
    assert _refusal(inputs).args == ("start_source",)


def test_an_unknown_source_does_not_count(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    unknown = _copy(tmp_path / "cache", "syn_source_unknown")
    inputs = replace(inputs, sources=(*inputs.sources, unknown))
    assert start.missing_conditions(inputs) == ("syn_source_unknown",)
    assert _refusal(inputs).args == ("start_source",)


def test_the_keys_that_must_be_there_are_an_argument_without_a_default(
    tmp_path: Path,
) -> None:
    inputs = _world(tmp_path)
    fields = {
        "decisions": inputs.decisions,
        "activity_map": inputs.activity_map,
        "activity_sections": inputs.activity_sections,
        "isic": inputs.isic,
        "words": inputs.words,
        "handed_sources": inputs.handed_sources,
    }
    with pytest.raises(TypeError, match="required_sources"):
        start.StartInputs(**fields, sources=())
    with pytest.raises(TypeError, match="sources"):
        start.StartInputs(**fields, required_sources=frozenset())
    nothing_asked = start.StartInputs(
        **fields, sources=(), required_sources=frozenset()
    )
    assert start.missing_conditions(nothing_asked) == ()
    start.require_start(nothing_asked)


def test_missing_sources_follow_the_fixed_names_in_a_fixed_order(
    tmp_path: Path,
) -> None:
    inputs = _world(tmp_path, away=("decision_0245",))
    for copy in inputs.sources:
        _changed_byte(copy)
    assert start.missing_conditions(inputs) == ("decision_0245", *SOURCE_KEYS)
    nobody = replace(inputs, sources=())
    assert start.missing_conditions(nobody) == ("decision_0245", *sorted(SOURCE_KEYS))
    one = replace(inputs, sources=inputs.sources[:1])
    assert start.missing_conditions(one) == ("decision_0245", *SOURCE_KEYS)


def test_a_source_keyed_like_a_fixed_name_is_still_refused_as_a_source(
    tmp_path: Path,
) -> None:
    inputs = _world(tmp_path)
    odd = _changed_byte(_copy(tmp_path / "cache", "activity_map"))
    inputs = replace(
        inputs,
        sources=(*inputs.sources, odd),
        required_sources=inputs.required_sources | {"activity_map"},
    )
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _refusal(inputs).args == ("start_source",)


# T7: nothing leaks.

PLANTED_ROW = (
    f"establishment_nationality,biz_register,{PLANTED_WORD},SYN list,"
    "invented_group_alpha,mapped,2031-01-02\n"
)
NOISY = [
    pytest.param("decision_0030", _folder_for_a_record("0030"), id="record-a-folder"),
    pytest.param("decision_0033", _record_not_utf8("0033"), id="record-no-text"),
    pytest.param(
        "decision_0245",
        _status("0245", f"Proposed {PLANTED_WORD}"),
        id="record-proposed",
    ),
    pytest.param("activity_map", _no_map, id="map-no-file"),
    pytest.param(
        "activity_map",
        _map(json.dumps({PLANTED_WORD: PLANTED_WORD})),
        id="map-unknown-code",
    ),
    pytest.param(
        "nationality_words",
        _words(HEADER + ALL_ROWS + REFUSED_ROW),
        id="words-refused-row",
    ),
    pytest.param("nationality_words", _no_words, id="words-no-file"),
    pytest.param("nationality_words", _words_bytes(NOT_TEXT), id="words-no-text"),
    pytest.param("status_words", _words(HEADER + PLANTED_ROW), id="words-no-state"),
    pytest.param("source", _first_source(_changed_byte), id="source-changed-byte"),
    pytest.param("source", _without(_receipt), id="source-no-receipt"),
    pytest.param(
        "source",
        _first_source(lambda copy: replace(copy, identity=PLANTED_WORD)),
        id="source-no-hash",
    ),
    pytest.param(
        "source",
        _first_source(lambda copy: replace(copy, folder=copy.folder / "absent")),
        id="source-no-folder",
    ),
    pytest.param("source", _not_handed_over, id="source-not-handed-over"),
]


def _chain(error: BaseException) -> list[BaseException]:
    """A refusal with every cause and context that hangs on it, shown or hidden."""
    found: list[BaseException] = []
    waiting = [error]
    while waiting:
        link = waiting.pop()
        if not any(link is seen for seen in found):
            found.append(link)
            waiting += [
                more for more in (link.__cause__, link.__context__) if more is not None
            ]
    return found


def _shown(error: BaseException) -> str:
    """Everything a refusal can show: text, arguments, cause, context, trace."""
    parts = ["".join(traceback.format_exception(error))]
    for link in _chain(error):
        parts += [str(link), repr(link), repr(link.args), repr(vars(link))]
        parts += [
            repr(getattr(link, name, None))
            for name in ("filename", "filename2", "object")
        ]
    return "\n".join(parts)


@pytest.mark.parametrize("name,change", NOISY)
def test_a_refusal_holds_no_path_word_or_hash(
    tmp_path: Path, name: str, change: Change
) -> None:
    whole = _world(tmp_path / PLANTED_FOLDER)
    hashes = [copy.identity for copy in whole.sources]
    inputs = change(whole)
    error = _refusal(inputs)
    assert error.args == (f"start_{name}",)
    assert str(error) == f"start_{name}"
    shown = _shown(error)
    for planted in (PLANTED_FOLDER, str(tmp_path), PLANTED_WORD, *hashes):
        assert planted not in shown
    assert _chain(error) == [error]
    assert error.__cause__ is None
    assert error.__context__ is None
    assert not hasattr(error, "__notes__")
    assert set(start.missing_conditions(inputs)) <= {*FIXED, *SOURCE_KEYS}


# T8: the committed state refuses, and the check only reads.


def _files(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def test_the_committed_state_refuses_and_nothing_is_written(tmp_path: Path) -> None:
    committed = start.StartInputs(
        decisions=ROOT / "docs/decisions",
        activity_map=COMMITTED_MAP,
        activity_sections=REVIEWED,
        isic=ISIC,
        words=COMMITTED_WORDS,
        sources=(),
        required_sources=frozenset(),
        handed_sources=ROOT / "custodian/worldgen/handed_sources.yaml",
    )
    invented = _world(tmp_path / "world")
    watched = (ROOT / "docs/decisions", ROOT / "custodian/worldgen", tmp_path)
    before = [_files(folder) for folder in watched]
    assert start.missing_conditions(committed) == (
        "activity_map",
        "nationality_words",
    )
    assert _refusal(committed).args == ("start_activity_map",)
    assert start.missing_conditions(invented) == ()
    start.require_start(invented)
    assert [_files(folder) for folder in watched] == before


READ_ONLY_IMPORTS = {
    "__future__",
    "re",
    "collections.abc",
    "dataclasses",
    "datetime",
    "pathlib",
    "eii_custodian.publicdata.fetch.snapshots",
    "eii_custodian.worldgen.employment.inputs",
    "eii_custodian.worldgen.handed_sources",
    "eii_custodian.worldgen.isic",
    "json",
    "stat",
    "eii_custodian.worldgen.register",
    "eii_custodian.worldgen.register.reader",
    "eii_custodian.worldgen.register.words",
}
WRITERS = {
    "publish_snapshot",
    "publish_file",
    "write_text",
    "write_bytes",
    "open",
    "mkdir",
    "touch",
    "unlink",
    "rename",
    "replace",
    "rmdir",
    "symlink_to",
    "hardlink_to",
    "chmod",
    "environ",
    "getenv",
}


def _imports_and_names(source: str) -> tuple[set[str], set[str]]:
    imports: set[str] = set()
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.add(node.module or "")
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
    return imports, names


def test_the_check_only_reads() -> None:
    imports, names = _imports_and_names(MODULE.read_text(encoding="utf-8"))
    assert imports <= READ_ONLY_IMPORTS
    assert names & WRITERS == set()


@pytest.mark.parametrize(
    "line,bad",
    [
        ("import os", True),
        ("from urllib import request", True),
        ("path.write_text('x')", True),
        ("handle = path.open('w')", True),
        ("from pathlib import Path", False),
        ("text = path.read_text()", False),
    ],
)
def test_a_planted_write_or_door_is_seen(line: str, bad: bool) -> None:
    imports, names = _imports_and_names(line)
    assert (not imports <= READ_ONLY_IMPORTS or bool(names & WRITERS)) is bad


# Generators beside the named cases.


@pytest.fixture(scope="module")
def copies(tmp_path_factory: pytest.TempPathFactory) -> tuple[start.SourceCopy, ...]:
    cache = tmp_path_factory.mktemp("kept-copies")
    return tuple(_copy(cache, key) for key in SOURCE_KEYS)


@settings(deadline=None)
@given(away=st.sets(st.sampled_from(ORDER)))
def test_any_set_taken_away_is_named_in_the_fixed_order(
    copies: tuple[start.SourceCopy, ...], away: set[str]
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        inputs = _world(Path(folder), away, copies)
        expected = tuple(_public(name) for name in ORDER if name in away)
        assert start.missing_conditions(inputs) == expected
        if expected:
            first = next(name for name in ORDER if name in away)
            assert _refusal(inputs).args == (f"start_{first}",)
        else:
            start.require_start(inputs)


CELL = st.text(
    alphabet=st.characters(
        blacklist_characters="|\n\r", blacklist_categories=("Cs", "Cc", "Zl", "Zp")
    ),
    max_size=40,
)


def _one_record(folder: str, status: str) -> start.StartInputs:
    decisions = Path(folder)
    _write(_record_path(decisions, "0033"), _record("0033", _head(status)))
    return start.StartInputs(
        decisions=decisions,
        activity_map=decisions / "absent.json",
        activity_sections=decisions / "absent-sections.csv",
        isic=ISIC,
        words=decisions / "absent.csv",
        sources=(),
        required_sources=frozenset(),
        handed_sources=decisions / "handed_sources.yaml",
    )


@settings(deadline=None)
@given(status=CELL)
def test_no_other_beginning_of_a_status_counts(status: str) -> None:
    begins = status.strip().startswith(("Accepted", "In force since "))
    with tempfile.TemporaryDirectory() as folder:
        missing = start.missing_conditions(_one_record(folder, status))
    assert begins or "decision_0033" in missing


@settings(deadline=None)
@given(day=st.dates(min_value=date(1000, 1, 1)), rest=CELL)
def test_any_real_date_after_in_force_since_counts(day: date, rest: str) -> None:
    status = f"In force since {day.isoformat()}: {rest}"
    with tempfile.TemporaryDirectory() as folder:
        missing = start.missing_conditions(_one_record(folder, status))
    assert "decision_0033" not in missing


@settings(deadline=None)
@given(
    year=st.integers(min_value=1000, max_value=9999),
    month=st.integers(min_value=0, max_value=99),
    day=st.integers(min_value=0, max_value=99),
)
def test_a_date_that_no_calendar_has_never_counts(
    year: int, month: int, day: int
) -> None:
    try:
        date(year, month, day)
    except ValueError:
        real = False
    else:
        real = True
    status = f"In force since {year:04d}-{month:02d}-{day:02d}"
    with tempfile.TemporaryDirectory() as folder:
        missing = start.missing_conditions(_one_record(folder, status))
    assert ("decision_0033" not in missing) is real


# T1: the map holds sections only.

MAP_SECTIONS = [
    pytest.param({"syn category": "A", "syn type": "B"}, True, id="a-section"),
    pytest.param({"syn category": "A", "syn type": "47"}, False, id="a-division"),
    pytest.param({"syn category": "A", "syn type": "4711"}, False, id="a-class"),
    pytest.param(
        {"syn category": "A", "syn type": "B", "syn extra": "47"},
        False,
        id="a-section-beside-a-division",
    ),
]


@pytest.mark.parametrize("mapping,there", MAP_SECTIONS)
def test_the_map_holds_sections_only(
    tmp_path: Path, mapping: dict[str, str], there: bool
) -> None:
    inputs = _map(json.dumps(mapping))(_world(tmp_path))
    assert start.missing_conditions(inputs) == (() if there else ("activity_map",))
    if not there:
        assert _refusal(inputs).args == ("start_activity_map",)


# T2: a copy counts for its own key only.


def _named_copy(cache: Path, key: str, source_id: str) -> start.SourceCopy:
    """Publish one invented copy whose registry key and source_id may differ."""
    snapshot = publish_snapshot(
        cache / key,
        "json",
        json.dumps({"invented": key}).encode(),
        {
            "source_id": source_id,
            "key": key,
            "retrieved_utc": STAMP,
            "source_modified": "",
        },
    )
    return start.SourceCopy(key=key, folder=cache / key, identity=snapshot.sha256)


def _rewrite_pair(copy: start.SourceCopy, change: Callable[[dict], None]) -> None:
    """Keep receipt and index in agreement after one invented sidecar change."""
    receipt_path = _receipt(copy)
    index_path = _index(copy)
    side = json.loads(receipt_path.read_bytes())
    row = json.loads(index_path.read_bytes())
    change(side)
    change(row)
    receipt_body = (json.dumps(side, sort_keys=True, ensure_ascii=True) + "\n").encode()
    receipt_path.write_bytes(receipt_body)
    row["receipt_sha256"] = hashlib.sha256(receipt_body).hexdigest()
    index_path.write_bytes(
        (json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n").encode()
    )


def _drop_key(side: dict) -> None:
    side.pop("key", None)


def _numeric_key(side: dict) -> None:
    side["key"] = 1


def _assert_source_refusal_holds_neither(
    inputs: start.StartInputs, planted: tuple[str, ...]
) -> None:
    error = _refusal(inputs)
    assert error.args == ("start_source",)
    shown = _shown(error)
    for item in planted:
        assert item not in shown
    assert _chain(error) == [error]


def test_b_handed_the_folder_and_identity_of_a_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    first, second = inputs.sources
    swapped = replace(first, folder=second.folder, identity=second.identity)
    inputs = replace(inputs, sources=(swapped, second))
    assert start.missing_conditions(inputs) == (SOURCE_KEYS[0],)
    _assert_source_refusal_holds_neither(
        inputs,
        (
            SOURCE_KEYS[0],
            SOURCE_KEYS[1],
            str(first.folder),
            str(second.folder),
            first.identity,
            second.identity,
        ),
    )


def test_both_sources_swapped_are_missing_in_their_order(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    first, second = inputs.sources
    inputs = replace(
        inputs,
        sources=(
            replace(first, folder=second.folder, identity=second.identity),
            replace(second, folder=first.folder, identity=first.identity),
        ),
    )
    assert start.missing_conditions(inputs) == SOURCE_KEYS
    assert _refusal(inputs).args == ("start_source",)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_drop_key, id="no-key"),
        pytest.param(_numeric_key, id="key-no-text"),
    ],
)
def test_a_whole_copy_without_a_text_key_is_missing(
    tmp_path: Path, change: Callable[[dict], None]
) -> None:
    inputs = _world(tmp_path)
    first, *rest = inputs.sources
    _rewrite_pair(first, change)
    inputs = replace(inputs, sources=(first, *rest))
    assert start.missing_conditions(inputs) == (SOURCE_KEYS[0],)
    assert _refusal(inputs).args == ("start_source",)


def test_a_copy_whose_key_and_source_id_differ_still_counts(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    copies = (
        _named_copy(cache, SOURCE_KEYS[0], "syn_source_b_id"),
        _named_copy(cache, SOURCE_KEYS[1], "syn_source_a_id"),
    )
    inputs = _world(tmp_path, copies=copies)
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


# T3: the forms of a status.


def _record_status(number: str) -> str:
    """The Status cell of one committed decision record."""
    (path,) = (ROOT / "docs/decisions").glob(number + "-*.md")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Status |"):
            return line.split("|")[2].strip()
    raise AssertionError(number)


RECORD_FORMS = ("0030", "0033", "0220", "0245", "0254", "0257", "0259")
TAKE_BACK = (
    "in part",
    "partly",
    "withdrawn",
    "superseded",
    "with the exception",
)
TAKE_BACK_SIGNS = ("", ",", ";", ".", "-")
NEAR_MISS = (
    "in partial",
    "partliness",
    "withdrawnly",
    "supersededness",
    "with the exceptional",
)


@pytest.mark.parametrize("number", RECORD_FORMS)
def test_the_status_forms_of_the_records_themselves(
    tmp_path: Path, number: str
) -> None:
    status = _record_status(number)
    inputs = _status("0033", status)(_world(tmp_path))
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


@pytest.mark.parametrize("word", TAKE_BACK)
@pytest.mark.parametrize("sign", TAKE_BACK_SIGNS)
def test_a_word_that_takes_accepted_back_does_not_count(
    tmp_path: Path, word: str, sign: str
) -> None:
    status = f"Accepted{sign} {word} of an invented record"
    inputs = _status("0033", status)(_world(tmp_path))
    assert start.missing_conditions(inputs) == ("decision_0033",)
    assert _refusal(inputs).args == ("start_decision_0033",)


@pytest.mark.parametrize("word", NEAR_MISS)
def test_a_near_miss_of_a_take_back_word_still_counts(
    tmp_path: Path, word: str
) -> None:
    status = f"Accepted {word} of an invented record"
    inputs = _status("0033", status)(_world(tmp_path))
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


@pytest.mark.parametrize(
    "status,there",
    [
        ("Accepted, as amended by later records", True),
        ("Accepted by an invented reader on 2031-01-02", True),
        ("In force since its merge on 2026-02-30", False),
        ("In force since its merge", False),
        ("In force since its merge on", False),
    ],
)
def test_the_kept_and_refused_status_forms(
    tmp_path: Path, status: str, there: bool
) -> None:
    inputs = _status("0033", status)(_world(tmp_path))
    assert start.missing_conditions(inputs) == (() if there else ("decision_0033",))


# T4: a doubled word refuses.


DOUBLED = [
    pytest.param(
        {"Syn Category": "A", "syn category": "B"},
        id="by-case",
    ),
    pytest.param(
        {"syn category": "A", "syn  category": "B"},
        id="by-blanks",
    ),
    pytest.param(
        {"Syn Category": "A", "syn category": "A"},
        id="the-same-section-twice",
    ),
]


@pytest.mark.parametrize("mapping", DOUBLED)
def test_a_doubled_word_refuses(tmp_path: Path, mapping: dict[str, str]) -> None:
    path = tmp_path / "doubled.json"
    path.write_text(json.dumps(mapping), encoding="utf-8")
    with pytest.raises(WorldRefusal) as caught:
        _activity_map(path)
    assert caught.value.args == ("source_shape",)
    inputs = _map(json.dumps(mapping))(_world(tmp_path))
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _refusal(inputs).args == ("start_activity_map",)


def test_words_that_only_look_alike_stay_two(tmp_path: Path) -> None:
    mapping = {"syn category": "A", "syn categories": "B"}
    path = tmp_path / "alike.json"
    path.write_text(json.dumps(mapping), encoding="utf-8")
    folded, _digest = _activity_map(path)
    assert set(folded) == {"syn category", "syn categories"}
    inputs = _map(json.dumps(mapping))(_world(tmp_path))
    write_csv(
        inputs.activity_sections,
        [row("syn category"), row("syn categories", section="B")],
    )
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


@settings(deadline=None)
@given(day=st.dates(min_value=date(1000, 1, 1)), rest=CELL)
def test_any_real_date_after_in_force_since_its_merge_on_counts(
    day: date, rest: str
) -> None:
    status = f"In force since its merge on {day.isoformat()}: {rest}"
    with tempfile.TemporaryDirectory() as folder:
        missing = start.missing_conditions(_one_record(folder, status))
    assert "decision_0033" not in missing


@settings(deadline=None)
@given(
    left=st.text(min_size=1, max_size=12).filter(lambda text: text.strip()),
    gap=st.sampled_from([" ", "  ", "\t"]),
)
def test_two_words_that_fold_together_refuse(left: str, gap: str) -> None:
    right = gap.join(left.swapcase().split()) if left.swapcase() != left else gap + left
    if " ".join(left.casefold().split()) != " ".join(right.casefold().split()):
        right = " ".join(left.casefold().split())
    if left == right:
        right = left + " "
    mapping = {left: "A", right: "B"}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "map.json"
        path.write_text(json.dumps(mapping), encoding="utf-8")
        with pytest.raises(WorldRefusal) as caught:
            _activity_map(path)
        assert caught.value.args == ("source_shape",)


def test_activity_sections_is_a_required_handoff(tmp_path: Path) -> None:
    from dataclasses import MISSING, fields

    declared = {field.name: field for field in fields(start.StartInputs)}
    assert "activity_sections" in declared
    assert declared["activity_sections"].default is MISSING
    assert declared["activity_sections"].default_factory is MISSING
    inputs = _world(tmp_path)
    arguments = {name: getattr(inputs, name) for name in declared}
    del arguments["activity_sections"]
    with pytest.raises(TypeError, match="activity_sections"):
        start.StartInputs(**arguments)


@pytest.mark.parametrize(
    "mapping",
    [
        pytest.param({"syn category": "A"}, id="missing-mapped-row"),
        pytest.param(
            {"syn category": "A", "syn type": "B", "syn stranger": "A"},
            id="unreviewed-text",
        ),
        pytest.param({"syn category": "B", "syn type": "B"}, id="different-section"),
        pytest.param({"syn category": "B", "syn type": "A"}, id="exchanged-sections"),
        pytest.param(
            {"syn category": "A", "syn type": "B", "syn doubt": "A"},
            id="unmapped-text",
        ),
        pytest.param(
            {"syn category": "A", "syn type": "B", "syn doubt": ""},
            id="unmapped-empty-section",
        ),
    ],
)
def test_reviewed_table_requires_exact_mapping(
    tmp_path: Path, mapping: dict[str, str]
) -> None:
    inputs = _world(tmp_path)
    write_csv(
        tmp_path / "sections.csv",
        [
            row("SYN category"),
            row("SYN type", section="B"),
            row("SYN doubt", section="", decision="unmapped", basis="doubtful"),
        ],
    )
    _map(json.dumps(mapping))(inputs)
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _refusal(inputs).args == ("start_activity_map",)


@pytest.mark.parametrize("fault", ["absent", "directory", "encoding", "header"])
def test_reviewed_table_must_be_readable(tmp_path: Path, fault: str) -> None:
    inputs = _world(tmp_path)
    table = tmp_path / "sections.csv"
    if fault in {"absent", "directory"}:
        table.unlink()
        if fault == "directory":
            table.mkdir()
    else:
        table.write_bytes(b"\xff" if fault == "encoding" else b"wrong,header\n")
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _refusal(inputs).args == ("start_activity_map",)


@pytest.mark.parametrize(
    "changes",
    [
        {"read_by_maker": ""},
        {"read_by_maker": "openai"},
        {"read_on": "2031-02-30"},
        {"section": "Z"},
    ],
)
def test_reviewed_reader_refusals_stay_closed(
    tmp_path: Path, changes: dict[str, str]
) -> None:
    inputs = _world(tmp_path)
    write_csv(
        tmp_path / "sections.csv",
        [row("SYN category", **changes), row("SYN type", section="B")],
    )
    error = _refusal(inputs)
    assert error.args == ("start_activity_map",)
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _chain(error) == [error]
    assert error.__cause__ is None
    assert error.__context__ is None
    assert not hasattr(error, "__notes__")
    assert "WorldRefusal: start_activity_map\n" in _shown(error)
    assert str(tmp_path) not in _shown(error)


@pytest.mark.parametrize("mapping", [{}, {"syn category": "A", "syn type": "B"}])
def test_header_only_reviewed_table_does_not_open_start(
    tmp_path: Path, mapping: dict[str, str]
) -> None:
    inputs = _world(tmp_path)
    write_csv(tmp_path / "sections.csv", [])
    _map(json.dumps(mapping))(inputs)
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _refusal(inputs).args == ("start_activity_map",)


def test_committed_reviewed_table_does_not_open_start(tmp_path: Path) -> None:
    inputs = _world(tmp_path, reviewed=REVIEWED)
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _refusal(inputs).args == ("start_activity_map",)


def test_reviewed_table_uses_the_handed_isic_reference(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    # Both handoffs agree, but the handed reference does not admit B.
    inputs = replace(inputs, isic=replace(ISIC, sections=frozenset({"A"})))
    assert start.missing_conditions(inputs) == ("activity_map",)
    assert _refusal(inputs).args == ("start_activity_map",)


@settings(deadline=None)
@given(
    order=st.permutations(("category", "type")),
    gap=st.sampled_from((" ", "  ", "\u00a0")),
    upper=st.booleans(),
)
def test_reviewed_mapping_ignores_order_case_and_folded_spaces(
    order: tuple[str, ...], gap: str, upper: bool
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        inputs = _world(root)
        codes = {"category": "A", "type": "B"}
        write_csv(
            root / "sections.csv",
            [row("SYN " + text, section=codes[text]) for text in order],
        )
        mapping = {
            gap + gap.join(("SYN", text.upper() if upper else text)) + gap: codes[text]
            for text in reversed(order)
        }
        _map(json.dumps(mapping))(inputs)
        assert start.missing_conditions(inputs) == ()
        start.require_start(inputs)
