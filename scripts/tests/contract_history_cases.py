"""Invented Git histories for the contract check of decision 0311 (S4-T01).

Each case is a small repository of its own with the commit that is judged, its
base and the committed list of entries, and says what the check has to answer.
No check stands here, and no case needs an exception to the rule of a new major
version. The names, texts and tables are invented; nothing reads this repository.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

SCHEMA = "contracts/invented.v1/row.schema.json"
TEXT = "contracts/invented.v1/SEMANTICS.md"
REGISTRY = "custodian/src/eii_custodian/conformance/release_registry.json"
Files = dict[str, bytes]
Answer = Literal["pass", "refuse"]


@dataclass(frozen=True)
class Entry:
    """One entry of the committed list: a person's word on one changed text."""

    file: str
    before: str
    after: str
    kind: str = "minor"
    reason: str = "The invented sentence says the same in fewer words"
    ruling: str = "Invented ruling 1 of an invented person"


@dataclass(frozen=True)
class Case:
    """What the check is given, and the answer that decision 0311 asks for.

    ``kinds`` are the kinds of change that the answer has to name, each of them.
    ``read_at_base`` holds the added tables that the base already reads; None
    means that this evidence is missing, which is not the same as nobody.
    """

    repository: Path
    base: str
    candidate: str
    answer: Answer
    kinds: frozenset[str] = frozenset()
    entries: tuple[Entry, ...] = ()
    read_at_base: frozenset[str] | None = frozenset()


def encoded(value: object) -> bytes:
    return json.dumps(value, sort_keys=True).encode()


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def table() -> dict[str, Any]:
    return {
        "class": "public",
        "grain": "invented row",
        "key": ["key"],
        "writer": "publicdata",
        "open": False,
        "parquet_catalogue": True,
        "columns": [
            {"name": "key", "logical": "string", "null": "never", "closed": []}
        ],
    }


def schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["key"],
        "properties": {
            "key": {"type": "string"},
            "value": {"type": ["string", "null"], "enum": ["a", "b", None]},
        },
    }


FIRST_TEXT = b"value counts the invented rows of the reference period, one month.\n"
SECOND_TEXT = b"value counts invented rows in the reference period, one month.\n"
THIRD_TEXT = b"value counts invented rows in one month, the reference period.\n"
PERIOD_TEXT = b"value counts the invented rows of the reference period, one year.\n"


def start() -> Files:
    return {
        SCHEMA: encoded(schema()),
        TEXT: FIRST_TEXT,
        REGISTRY: encoded({"invented": table()}),
    }


def with_schema(change: Callable[[dict[str, Any]], object]) -> Files:
    value = schema()
    change(value)
    return {**start(), SCHEMA: encoded(value)}


class History:
    """A repository in a folder of the test; no setting of the caller is read."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        if not (folder / ".git").exists():
            folder.mkdir(parents=True, exist_ok=True)
            self.git("init", "-q", "-b", "main")

    def git(self, *arguments: str) -> str:
        person = {
            f"GIT_{role}_{part}": value
            for role in ("AUTHOR", "COMMITTER")
            for part, value in (
                ("NAME", "Invented"),
                ("EMAIL", "invented"),
                ("DATE", "2026-01-01T00:00:00+00:00"),
            )
        }
        return subprocess.run(
            ["git", *arguments],
            cwd=self.folder,
            env={
                "PATH": os.environ["PATH"],
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                **person,
            },
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, files: Files, subject: str) -> str:
        """Commit exactly these files, whatever stood there before."""
        self.git("rm", "-r", "-q", "--ignore-unmatch", ".")
        for name, content in files.items():
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", subject)
        return self.git("rev-parse", "HEAD")


def one_change(folder: Path, after: Files, answer: Answer, *kinds: str) -> Case:
    history = History(folder)
    base = history.commit(start(), "the version before")
    candidate = history.commit(after, "the change")
    return Case(folder, base, candidate, answer, frozenset(kinds))


def _removed(value: dict[str, Any]) -> None:
    del value["properties"]["value"]


def _renamed(value: dict[str, Any]) -> None:
    value["properties"]["renamed"] = value["properties"].pop("value")


def _retyped(value: dict[str, Any]) -> None:
    value["properties"]["value"]["type"] = ["integer", "null"]


def _closed_added(value: dict[str, Any]) -> None:
    value["properties"]["value"]["enum"].append("c")


def _closed_removed(value: dict[str, Any]) -> None:
    value["properties"]["value"]["enum"].remove("b")


def _null_tightened(value: dict[str, Any]) -> None:
    value["properties"]["value"] = {"type": "string", "enum": ["a", "b"]}


def _nullable_added(value: dict[str, Any]) -> None:
    value["properties"]["note"] = {"type": ["string", "null"]}


MAJOR_CHANGES = {
    "field removed": _removed,
    "field renamed": _renamed,
    "field retyped": _retyped,
    "closed value added": _closed_added,
    "closed value removed": _closed_removed,
    "null rule tightened": _null_tightened,
}


def major_change(folder: Path, name: str) -> Case:
    """A major change that keeps the contract's name, which no entry may allow."""
    return one_change(folder, with_schema(MAJOR_CHANGES[name]), "refuse", "major")


def several_kinds(folder: Path) -> Case:
    """A minor, a major and an unclassified change; none hides another."""

    def change(value: dict[str, Any]) -> None:
        _nullable_added(value)
        _removed(value)

    after = {**with_schema(change), TEXT: SECOND_TEXT}
    return one_change(folder, after, "refuse", "minor", "major", "unclassified")


def text_change(folder: Path, after: bytes = SECOND_TEXT) -> Case:
    """A changed meaning or reference period that no person has classified."""
    return one_change(folder, {**start(), TEXT: after}, "refuse", "unclassified")


GOOD_ENTRY = Entry(TEXT, digest(FIRST_TEXT), digest(SECOND_TEXT))


def text_with_entry(folder: Path) -> Case:
    case = text_change(folder)
    return replace(
        case, answer="pass", kinds=frozenset({"minor"}), entries=(GOOD_ENTRY,)
    )


def later_request_without_change(folder: Path) -> Case:
    """The old entry stays in place and is not looked for in a later request."""
    first = text_with_entry(folder)
    same = {**start(), TEXT: SECOND_TEXT}
    later = History(folder).commit(same, "nothing of a contract")
    return replace(first, base=first.candidate, candidate=later, kinds=frozenset())


def moved_request(folder: Path) -> tuple[Case, Case]:
    """A request held against the base it has left, then against its present one.

    The major change of the other request shows only against the old base, so the
    two bases give two answers for the same commit.
    """
    history = History(folder)
    left = history.commit(start(), "the old base")
    other = with_schema(_removed)
    present = history.commit(other, "a change of another request")
    moved = history.commit({**other, TEXT: SECOND_TEXT}, "the request, moved")
    entries, minor = (GOOD_ENTRY,), frozenset({"minor"})
    return (
        Case(folder, left, moved, "refuse", minor | {"major"}, entries),
        Case(folder, present, moved, "pass", minor, entries),
    )


def merge_on_the_base_branch(folder: Path) -> tuple[Case, str]:
    """A merge that is judged from its first parent, and its second parent.

    From the first parent the change is major; from the second there is none.
    """
    history = History(folder)
    first = history.commit(start(), "the base branch")
    history.git("switch", "-q", "-c", "request")
    second = history.commit(with_schema(_removed), "a major change")
    history.git("switch", "-q", "main")
    history.git("merge", "-q", "--no-ff", "-m", "the merge", "request")
    merge = history.git("rev-parse", "HEAD")
    return Case(folder, first, merge, "refuse", frozenset({"major"})), second


def short_history(folder: Path) -> Case:
    """A copy that holds the candidate and not its base; nothing else is wrong."""
    whole = one_change(folder / "whole", start(), "pass")
    source = whole.repository.as_uri()
    History(folder / "whole").git("clone", "-q", "--depth", "1", source, "../copy")
    return replace(whole, repository=folder / "copy", answer="refuse")


def missing_base(folder: Path) -> Case:
    whole = one_change(folder, start(), "pass")
    return replace(whole, base="a" * 40, answer="refuse")


ADDED_TABLE: dict[str, tuple[frozenset[str] | None, Answer, tuple[str, ...]]] = {
    "no evidence of its readers": (None, "refuse", ()),
    "nobody reads it": (frozenset(), "pass", ("minor",)),
    "the base reads it": (frozenset({"added"}), "refuse", ("major",)),
}


def added_table(folder: Path, name: str) -> Case:
    read, answer, kinds = ADDED_TABLE[name]
    tables = {"invented": table(), "added": table()}
    after = {**start(), REGISTRY: encoded(tables)}
    return replace(one_change(folder, after, answer, *kinds), read_at_base=read)


USED_AGAIN = "used again for another text"
ENTRY_FAULTS: dict[str, tuple[Entry, ...]] = {
    USED_AGAIN: (GOOD_ENTRY,),
    "another file": (replace(GOOD_ENTRY, file=SCHEMA),),
    "sum before altered": (replace(GOOD_ENTRY, before=digest(b"altered")),),
    "sum after altered": (replace(GOOD_ENTRY, after=digest(b"altered")),),
    "no change in any commit": (
        GOOD_ENTRY,
        Entry(SCHEMA, digest(b"never"), digest(b"nowhere")),
    ),
    "two that contradict": (GOOD_ENTRY, replace(GOOD_ENTRY, kind="major")),
    "says major": (replace(GOOD_ENTRY, kind="major"),),
    "unknown kind": (replace(GOOD_ENTRY, kind="harmless"),),
    "no reason": (replace(GOOD_ENTRY, reason=" "),),
    "no ruling of a person": (replace(GOOD_ENTRY, ruling=" "),),
}


def entry_fault(folder: Path, name: str) -> Case:
    """A changed text with a list that must not let it through."""
    text = THIRD_TEXT if name == USED_AGAIN else SECOND_TEXT
    return replace(text_change(folder, text), entries=ENTRY_FAULTS[name])
