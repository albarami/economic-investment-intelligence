"""The start check of the first full world build.

A closed, ordered list of the things that people decide or review. The build
asks for all of them before anything else and refuses with the name of the first
one that is missing. The check only reads. A refusal holds one fixed name and
nothing of a path, a word, a published text or a hash.
"""

from __future__ import annotations

import json
import re
import stat
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.handed_sources import HandedSources, read_handed_sources
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.register import activity_sections
from eii_custodian.worldgen.register.reader import _activity_map
from eii_custodian.worldgen.register.words import (
    FIELDS,
    STATUS_FIELDS,
    read_register_words,
)

SOURCE = "source"
_STATUS_ROW = re.compile(r"\|\s*Status\s*\|([^|]*)")
_ACCEPTED = re.compile(r"Accepted\b")
_IN_FORCE = re.compile(
    r"In force since (?:its merge on )?([0-9]{4}-[0-9]{2}-[0-9]{2})\b"
)
_TAKE_BACK = (
    "in part",
    "partly",
    "withdrawn",
    "superseded",
    "with the exception",
)
_TAKE_BACK_SIGNS = frozenset({",", ";", ".", "-"})


@dataclass(frozen=True, repr=False)
class SourceCopy:
    """A source as it is handed over: registry key, folder, the chosen copy."""

    key: str
    folder: Path
    identity: str


@dataclass(frozen=True, repr=False)
class StartInputs:
    """Required handoffs; no field says that a source is off (decision 0098 item 4)."""

    decisions: Path
    activity_map: Path
    activity_sections: Path
    isic: IsicReference
    words: Path
    sources: tuple[SourceCopy, ...]
    required_sources: frozenset[str]
    handed_sources: Path


def _head_table(text: str) -> list[str]:
    """The rows of the table directly under the title, and of no later table."""
    rows: list[str] = []
    for line in text.splitlines()[1:]:
        if line.startswith("|"):
            rows.append(line)
        elif rows or line.strip():
            break
    return rows


def _taken_back(status: str) -> bool:
    """The words directly after Accepted cut it or take it back."""
    rest = status[len("Accepted") :].lstrip()
    if rest[:1] in _TAKE_BACK_SIGNS:
        rest = rest[1:].lstrip()
    folded = rest.casefold()
    for phrase in _TAKE_BACK:
        if folded == phrase:
            return True
        if folded.startswith(phrase) and not folded[len(phrase)].isalnum():
            return True
    return False


def _accepted(status: str) -> bool:
    """Accepted at the start, unless taken back; or In force since a real date."""
    if _ACCEPTED.match(status):
        return not _taken_back(status)
    since = _IN_FORCE.match(status)
    if since is None:
        return False
    try:
        date.fromisoformat(since.group(1))
    except ValueError:
        return False
    return True


def _decision(number: str) -> Callable[[StartInputs], bool]:
    """One file for the number, one status line in its head table, accepted."""

    def there(inputs: StartInputs) -> bool:
        try:
            (record,) = inputs.decisions.glob(number + "-*.md")
            rows = _head_table(record.read_text(encoding="utf-8"))
            (status,) = (
                found.group(1) for row in rows if (found := _STATUS_ROW.match(row))
            )
        except Exception:  # no file, two files, unreadable, no or two status lines
            return False
        return _accepted(status.strip())

    return there


def _map_there(inputs: StartInputs) -> bool:
    """The handed map equals the nonempty derivation of the reviewed table."""
    try:
        reviewed = activity_sections.read_activity_sections(
            inputs.activity_sections, inputs.isic
        )
        mapping = activity_sections.section_mapping(reviewed)
        rows, _digest = _activity_map(inputs.activity_map)
    except Exception:  # any refusal or failure of the reader
        return False
    return bool(mapping) and rows == mapping


def _words(fields: frozenset[str]) -> Callable[[StartInputs], bool]:
    """The reader of main reads the table; each field has a reviewed row."""

    def there(inputs: StartInputs) -> bool:
        try:
            rows = read_register_words(inputs.words).rows
        except Exception:  # any refusal or failure of the reader
            return False
        return fields <= {row.field for row in rows}

    return there


def _whole(copy: SourceCopy) -> bool:
    """The kept copy is whole, and its receipt key is the key handed over."""
    try:
        snapshot = read_snapshot(copy.folder, copy.identity)
    except Exception:  # any refusal or failure of the reader
        return False
    key = snapshot.sidecar.get("key")
    return isinstance(key, str) and key == copy.key


def _bounds(inputs: StartInputs) -> HandedSources | None:
    """The confirmed file, or nothing when it does not read."""
    try:
        return read_handed_sources(inputs.handed_sources.read_bytes())
    except Exception:  # any refusal or failure of the reader
        return None


def _body_path(copy: SourceCopy) -> Path | None:
    """The body named by the index, without opening or hashing that body."""
    try:
        raw = (copy.folder / "index" / (copy.identity + ".json")).read_bytes()
        row = json.loads(raw)
        relative = row["path"]
        if not isinstance(relative, str):
            return None
        body = copy.folder / relative
        if not body.resolve().is_relative_to(copy.folder.resolve()):
            return None
    except Exception:  # missing, unreadable or shapeless index
        return None
    return body


def _within_bound(copy: SourceCopy, bound: int) -> bool:
    """The body is a regular file whose size is at most the confirmed bound."""
    body = _body_path(copy)
    if body is None:
        return False
    try:
        info = body.lstat()
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size <= bound


def _held(copy: SourceCopy, bounds: HandedSources | None) -> bool:
    """A source stands only with a confirmed bound that its body does not exceed."""
    if bounds is None:
        return False
    row = bounds.rows.get(copy.key)
    if row is None or row.byte_bound is None:
        return False
    return _within_bound(copy, row.byte_bound) and _whole(copy)


def _missing_sources(inputs: StartInputs) -> Iterator[str]:
    """The keys handed over, in their order, then the keys nobody handed over."""
    bounds = _bounds(inputs)
    keys = [copy.key for copy in inputs.sources]
    for place, copy in enumerate(inputs.sources):
        if copy.key in keys[:place]:
            continue
        if (
            keys.count(copy.key) != 1
            or copy.key not in inputs.required_sources
            or not _held(copy, bounds)
        ):
            yield copy.key
    yield from sorted(inputs.required_sources.difference(keys))


_CHECKS: tuple[tuple[str, Callable[[StartInputs], bool]], ...] = (
    ("decision_0030", _decision("0030")),
    ("decision_0033", _decision("0033")),
    ("activity_map", _map_there),
    ("nationality_words", _words(FIELDS - STATUS_FIELDS)),
    ("status_words", _words(STATUS_FIELDS)),
    ("decision_0245", _decision("0245")),
)
CONDITIONS = (*(name for name, _there in _CHECKS), SOURCE)


def _missing(inputs: StartInputs) -> Iterator[tuple[str, str]]:
    """Each missing condition in the fixed order: fixed name, then public name."""
    for name, there in _CHECKS:
        if not there(inputs):
            yield name, name
    for key in _missing_sources(inputs):
        yield SOURCE, key


def missing_conditions(inputs: StartInputs) -> tuple[str, ...]:
    """Every missing condition in the fixed order; a source by its registry key."""
    return tuple(public for _name, public in _missing(inputs))


def require_start(inputs: StartInputs) -> None:
    """Refuse with the fixed name of the first missing condition, and no more."""
    first = next(_missing(inputs), None)
    if first is not None:
        raise WorldRefusal("start_" + first[0])
