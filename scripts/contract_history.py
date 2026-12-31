"""Compare the contracts of two commits and refuse what decision 0311 refuses.

The comparison of two snapshots stays in contract_compare.compare. This module
reads those snapshots from Git objects, holds the committed list of a person's
words, and answers pass or refuse with a closed reason.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import NoReturn

_ROOT = Path(__file__).resolve().parents[1]
_CUSTODIAN = str(_ROOT / "custodian" / "src")
if _CUSTODIAN not in sys.path:
    sys.path.insert(0, _CUSTODIAN)

from eii_custodian.conformance.contract_compare import (  # noqa: E402
    Comparison,
    Statement,
    compare,
)

REGISTRY = "custodian/src/eii_custodian/conformance/release_registry.json"
LIST = "scripts/contract_changes.json"
SQL_DIR = "product/src/eii_product/store/sql/"
ADDRESS_SQL = "product/src/eii_product/store/structured_address_sql.py"
CONFORMANCE = "custodian/src/eii_custodian/conformance/"
ENTRY_KEYS = frozenset(
    {"file", "before_sha256", "after_sha256", "kind", "reason", "ruling"}
)
NEW_KEYS = ENTRY_KEYS | {"base"}
HEX = re.compile(r"[0-9a-f]{64}")
SEMANTICS = re.compile(r"contracts/[^/]+/SEMANTICS\.md")
PLAIN_FILE = b"100644"
RELEASE = re.compile(r"contracts/(release\.v[1-9][0-9]*)/")
REGISTRY_NAME = re.compile(r"release_registry[^/]*\.json$")
FROM_TABLE = re.compile(r"\bFROM\s+(?:app\.)?([A-Za-z_][A-Za-z0-9_]*)", re.I)
UNKNOWN = frozenset({"unknown_keyword", "invalid_json", "invalid_shape"})
TEXT_CODES = frozenset({"semantics_changed", "map_changed", "file_changed"})


class CheckError(Exception):
    """A closed reason why the check could not judge, or why it refuses a list."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Entry:
    file: str
    before_sha256: str | None
    after_sha256: str
    kind: str
    reason: str
    ruling: str
    base: str = ""


def run_git(repository: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
    """Read this repository alone: no setting of a caller, no replaced object."""
    return subprocess.run(
        ["git", "--no-replace-objects", "--literal-pathspecs", *arguments],
        cwd=repository,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        capture_output=True,
        check=False,
    )


def git(repository: Path, *arguments: str) -> bytes:
    """Run one read-only git command; a failure is an unreadable object."""
    done = run_git(repository, *arguments)
    if done.returncode != 0:
        raise CheckError("object_unreadable")
    return done.stdout


def git_text(repository: Path, *arguments: str) -> str:
    return git(repository, *arguments).decode().strip()


def commit_present(repository: Path, commit: str) -> bool:
    done = run_git(repository, "cat-file", "-t", commit)
    return done.returncode == 0 and done.stdout.strip() == b"commit"


def shallow(repository: Path) -> bool:
    try:
        return git_text(repository, "rev-parse", "--is-shallow-repository") == "true"
    except CheckError:
        return False


def require_commit(repository: Path, commit: str, missing: str) -> None:
    if commit_present(repository, commit):
        return
    if shallow(repository):
        raise CheckError("history_short")
    raise CheckError(missing)


def names_at(repository: Path, commit: str) -> tuple[str, ...]:
    # Without -z git writes a name with special characters in another form.
    raw = git(repository, "ls-tree", "-r", "-z", "--name-only", commit)
    return tuple(os.fsdecode(name) for name in raw.split(b"\0") if name)


def not_plain_files(repository: Path, commit: str) -> tuple[str, ...]:
    """Contract paths that are no plain file: their own bytes are not a text."""
    raw = git(repository, "ls-tree", "-r", "-z", commit)
    found = []
    for item in raw.split(b"\0"):
        head, _tab, name = item.partition(b"\t")
        if name and not head.startswith(PLAIN_FILE + b" "):
            found.append(os.fsdecode(name))
    return contract_paths(found)


def content_at(repository: Path, commit: str, path: str) -> bytes | None:
    """The bytes of a path, or None where the commit proves that it is absent."""
    require_commit(repository, commit, "object_unreadable")
    if path not in names_at(repository, commit):
        return None
    return blob_at(repository, commit, path)


def blob_at(repository: Path, commit: str, path: str) -> bytes:
    return git(repository, "show", f"{commit}:{path}")


def contract_paths(names: Iterable[str]) -> tuple[str, ...]:
    return tuple(
        name for name in names if name.startswith("contracts/") or name == REGISTRY
    )


def snapshot(repository: Path, commit: str) -> dict[str, bytes]:
    names = names_at(repository, commit)
    paths = contract_paths(names)
    if not any(path.startswith("contracts/") for path in paths):
        raise CheckError("contracts_missing")
    files: dict[str, bytes] = {}
    for path in paths:
        files[path] = blob_at(repository, commit, path)
    if REGISTRY in names:
        files[REGISTRY] = blob_at(repository, commit, REGISTRY)
    return files


def read_versions(
    repository: Path, base: str, candidate: str
) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """Read contracts and the registry from the two commits, never the tree."""
    require_commit(repository, candidate, "object_unreadable")
    require_commit(repository, base, "base_missing")
    return snapshot(repository, base), snapshot(repository, candidate)


def name_base(
    repository: Path,
    candidate: str,
    *,
    on_base_branch: bool,
    base_branch: str = "main",
) -> str:
    """Name the base: first parent on the base branch, else the merge-base."""
    require_commit(repository, candidate, "object_unreadable")
    if on_base_branch:
        try:
            parent = git_text(repository, "rev-parse", f"{candidate}^1")
        except CheckError as error:
            raise CheckError("history_short") from error
        require_commit(repository, parent, "history_short")
        return parent
    try:
        return git_text(repository, "merge-base", candidate, base_branch)
    except CheckError as error:
        raise CheckError("base_missing") from error


def table_names(raw: bytes) -> frozenset[str]:
    """The tables a stored-query file reads; another form is no evidence."""
    tables = tomllib.loads(raw.decode()).get("tables")
    if not isinstance(tables, list):
        raise ValueError("tables")
    names = set()
    for item in tables:
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name:
            raise ValueError("tables")
        names.add(name)
    return frozenset(names)


def address_names(raw: bytes) -> frozenset[str]:
    return frozenset(FROM_TABLE.findall(raw.decode()))


def readers_at_base(repository: Path, base: str) -> frozenset[str] | None:
    """Names of tables the program at the base already reads, or missing evidence."""
    try:
        names = names_at(repository, base)
    except CheckError:
        return None
    files = [
        name for name in names if name.startswith(SQL_DIR) and name.endswith(".toml")
    ]
    if not files:
        return None
    found: set[str] = set()
    try:
        for path in files:
            found.update(table_names(blob_at(repository, base, path)))
        if ADDRESS_SQL in names:
            found.update(address_names(blob_at(repository, base, ADDRESS_SQL)))
    except (CheckError, ValueError, RecursionError):
        return None
    return frozenset(found)


def parse_entry(raw: object) -> Entry:
    if not isinstance(raw, dict):
        raise CheckError("list_missing_key")
    keys = set(raw)
    if keys - NEW_KEYS:
        raise CheckError("list_unknown_key")
    if "before_sha256" not in raw:
        raise CheckError("new_text_before_omitted")
    needed = NEW_KEYS if raw.get("before_sha256") is None else ENTRY_KEYS
    if needed - keys:
        raise CheckError("list_missing_key")
    if raw.get("before_sha256") is not None and "base" in raw:
        raise CheckError("list_unknown_key")
    return checked_entry(raw)


def checked_entry(raw: Mapping[str, object]) -> Entry:
    file, after, kind, reason, ruling = (
        raw.get("file"),
        raw.get("after_sha256"),
        raw.get("kind"),
        raw.get("reason"),
        raw.get("ruling"),
    )
    before = raw.get("before_sha256")
    if (
        not isinstance(file, str)
        or not isinstance(after, str)
        or not HEX.fullmatch(after)
    ):
        raise CheckError("list_missing_key")
    if before is not None and (
        not isinstance(before, str) or not HEX.fullmatch(before)
    ):
        raise CheckError("list_missing_key")
    if not isinstance(kind, str) or kind not in {"minor", "major"}:
        raise CheckError("entry_unknown_kind")
    if not isinstance(reason, str) or not reason.strip():
        raise CheckError("entry_no_reason")
    if not isinstance(ruling, str) or not ruling.strip():
        raise CheckError("entry_no_ruling")
    base = raw.get("base", "")
    if before is None and (not isinstance(base, str) or not base):
        raise CheckError("list_missing_key")
    return Entry(
        file,
        before if isinstance(before, str) else None,
        after,
        kind,
        reason,
        ruling,
        str(base) if before is None else "",
    )


def once(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """One entry; a key that stands twice has no one meaning."""
    if len({key for key, _value in pairs}) != len(pairs):
        raise CheckError("list_unknown_key")
    return dict(pairs)


def load_list(raw: bytes) -> tuple[Entry, ...]:
    """Read the closed list of a person's words, or refuse the list."""
    try:
        value = json.loads(raw, object_pairs_hook=once)
    except (ValueError, RecursionError) as error:
        raise CheckError("list_missing_key") from error
    if not isinstance(value, list):
        raise CheckError("list_missing_key")
    return tuple(parse_entry(item) for item in value)


def entries_of(repository: Path, commit: str) -> tuple[Entry, ...]:
    """The list of that commit; a commit without a list has no entry."""
    if LIST not in names_at(repository, commit):
        return ()
    return load_list(blob_at(repository, commit, LIST))


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def line(path: str, record: str, field: str, reason: str) -> str:
    parts = (path, record or "-", field or "-")
    shown = (p if p.isascii() and p.isprintable() else ascii(p) for p in parts)
    return " ".join((*shown, reason))


def release_versions(files: Mapping[str, bytes]) -> frozenset[str]:
    found = set()
    for path in files:
        match = RELEASE.match(path)
        if match:
            found.add(match.group(1))
    return frozenset(found)


def registry_files(names: Iterable[str]) -> tuple[str, ...]:
    return tuple(
        name
        for name in names
        if name.startswith(CONFORMANCE) and REGISTRY_NAME.search(name)
    )


def bind_registries(
    repository: Path, candidate: str, after: Mapping[str, bytes]
) -> list[str]:
    """No registry is bound to a version yet: one of each, or a refusal."""
    registries = registry_files(names_at(repository, candidate))
    if len(registries) > 1:
        return [line(registries[-1], "-", "-", "second_registry_unbound")]
    if len(release_versions(after)) > 1:
        return [line(REGISTRY, "-", "-", "registry_unbound")]
    return []


def file_digest(files: Mapping[str, bytes], path: str) -> str | None:
    content = files.get(path)
    return None if content is None else digest(content)


def commits_of(repository: Path, commit: str, path: str) -> list[str]:
    """Every commit up to this one that touched the path, on each line of history."""
    return git_text(
        repository, "log", "--full-history", "--format=%H", commit, "--", path
    ).split()


def descends(repository: Path, commit: str, ancestor: str) -> bool:
    done = run_git(repository, "merge-base", "--is-ancestor", ancestor, commit)
    if done.returncode not in {0, 1}:
        raise CheckError("object_unreadable")
    return done.returncode == 0


def history_holds(repository: Path, candidate: str, entry: Entry) -> bool:
    """Did the text go from the first to the second sum, up to the candidate?

    A request may hold several commits, so other forms may stand in between.
    What cannot be read is no proof of absence: it stops the check.
    """
    for commit in commits_of(repository, candidate, entry.file):
        after = content_at(repository, commit, entry.file)
        if after is None or digest(after) != entry.after_sha256:
            continue
        if stood_before(repository, commit, entry):
            return True
    if shallow(repository):
        raise CheckError("history_short")
    return False


def stood_before(repository: Path, commit: str, entry: Entry) -> bool:
    if entry.before_sha256 is None:
        if not commit_present(repository, entry.base):
            return False
        if entry.file in names_at(repository, entry.base):
            return False
        return descends(repository, commit, entry.base)
    for older in commits_of(repository, commit, entry.file):
        if older == commit:
            continue
        content = content_at(repository, older, entry.file)
        if content is not None and digest(content) == entry.before_sha256:
            return True
    return False


def shown_file(entry: Entry, known: Iterable[str]) -> str:
    """The name of an entry's file; one that stands nowhere is not repeated."""
    return entry.file if entry.file in known else "-"


def check_list_stability(
    before: tuple[Entry, ...], after: tuple[Entry, ...], known: frozenset[str]
) -> list[str]:
    found: list[str] = []
    for entry in before:
        name = shown_file(entry, known)
        matched = [
            item
            for item in after
            if item.file == entry.file
            and item.before_sha256 == entry.before_sha256
            and item.after_sha256 == entry.after_sha256
        ]
        if not matched:
            found.append(line(LIST, name, "-", "entry_removed"))
        elif any(item != entry for item in matched):
            found.append(line(LIST, name, "-", "entry_altered"))
    return found


def is_current(
    entry: Entry, before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> bool:
    """Is the change of this entry the change between these two versions?"""
    return (
        entry.before_sha256 is not None
        and file_digest(before, entry.file) == entry.before_sha256
        and file_digest(after, entry.file) == entry.after_sha256
        and before[entry.file] != after[entry.file]
    )


def new_text_fault(
    entry: Entry,
    repository: Path,
    base: str,
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
    changes_major: bool,
    removed_or_renamed: bool,
) -> str | None:
    if entry.base != base:
        return "new_text_other_base"
    if not commit_present(repository, entry.base):
        return (
            "new_text_history_short" if shallow(repository) else "new_text_other_base"
        )
    try:
        names = names_at(repository, entry.base)
    except CheckError:
        return "new_text_unreadable"
    if entry.file in names:
        return "new_text_null_but_stood"
    if entry.file in before:
        return "new_text_null_but_stood"
    if file_digest(after, entry.file) != entry.after_sha256:
        return "entry_unmatched"
    if removed_or_renamed:
        return "new_text_beside_removal"
    if changes_major:
        return "new_text_beside_major"
    if not SEMANTICS.fullmatch(entry.file):
        return "new_text_not_semantics"
    return None


def statements_for(
    fresh: Iterable[Entry], before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> tuple[Statement, ...]:
    """The new minor words on this very change, one for each file."""
    stated = {
        entry.file: Statement(
            entry.file, entry.before_sha256, entry.after_sha256, "minor", entry.reason
        )
        for entry in fresh
        if entry.before_sha256 is not None
        and entry.kind == "minor"
        and is_current(entry, before, after)
    }
    return tuple(stated.values())


def judge(
    repository: Path, base: str, candidate: str
) -> tuple[int, tuple[str, ...], int]:
    """Return exit code, closed answer lines, and the number of files compared."""
    try:
        return _judge(repository, base, candidate)
    except CheckError as error:
        return 2, (line("-", "-", "-", error.reason),), 0
    except Exception:
        return 2, (line("-", "-", "-", "check_error"),), 0


def _judge(
    repository: Path, base: str, candidate: str
) -> tuple[int, tuple[str, ...], int]:
    before, after = read_versions(repository, base, candidate)
    compared = len(set(before) | set(after))
    known = frozenset(before) | frozenset(after)
    blocking = [
        line(path, "-", "-", "not_a_plain_file")
        for path in not_plain_files(repository, candidate)
    ]
    blocking.extend(bind_registries(repository, candidate, after))
    try:
        listed = entries_of(repository, candidate)
        previous = entries_of(repository, base)
    except CheckError as error:
        return 1, (line(LIST, "-", "-", error.reason),), compared
    # An entry that the base holds already has counted once.
    fresh = tuple(entry for entry in listed if entry not in previous)
    blocking.extend(check_list_stability(previous, listed, known))
    blocking.extend(
        entry_faults(repository, candidate, before, after, listed, previous)
    )
    readers = readers_at_base(repository, base)
    if readers is None and added_tables(before, after):
        blocking.append(line(REGISTRY, "-", "-", "readers_missing"))
    try:
        result = compare(
            before,
            after,
            consumed=readers or frozenset(),
            stated=statements_for(fresh, before, after),
        )
    except Exception:
        blocking.append(line("-", "-", "-", "comparison_error"))
        return 1, tuple(dict.fromkeys(blocking)), compared
    blocking.extend(change_lines(result, fresh, before, after, repository, base))
    unique = tuple(dict.fromkeys(blocking))
    return (1 if unique else 0), unique, compared


def added_tables(
    before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> frozenset[str]:
    try:
        old = json.loads(before.get(REGISTRY, b"{}"))
        new = json.loads(after.get(REGISTRY, b"{}"))
    except (ValueError, RecursionError):
        return frozenset()
    if not isinstance(old, dict) or not isinstance(new, dict):
        return frozenset()
    return frozenset(set(new) - set(old))


def entry_faults(
    repository: Path,
    candidate: str,
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
    listed: tuple[Entry, ...],
    previous: tuple[Entry, ...],
) -> list[str]:
    found: list[str] = []
    seen: dict[tuple[str, str | None, str], Entry] = {}
    stated = {entry.file for entry in listed if is_current(entry, before, after)}
    known = frozenset(before) | frozenset(after)
    for entry in listed:
        name = shown_file(entry, known)
        key = (entry.file, entry.before_sha256, entry.after_sha256)
        if key in seen:
            found.append(line(LIST, name, "-", "entry_duplicate"))
            if seen[key].kind != entry.kind:
                found.append(line(LIST, name, "-", "entry_disagree"))
            continue
        seen[key] = entry
        old = entry in previous
        current = is_current(entry, before, after)
        fault = ""
        if current and old:
            fault = "entry_used_again"
        elif (
            not old
            and entry.kind == "major"
            and (current or entry.before_sha256 is None)
        ):
            fault = "entry_major"
        elif not current and (old or entry.before_sha256 is not None):
            fault = past_fault(repository, candidate, entry)
            offered = not old and entry.file not in stated
            if (
                not fault
                and offered
                and before.get(entry.file) != after.get(entry.file)
            ):
                fault = "entry_used_again"
        if fault:
            found.append(line(name, "-", "-", fault))
    return found


def past_fault(repository: Path, candidate: str, entry: Entry) -> str:
    """An entry of the past is held to its own change in the history."""
    return "" if history_holds(repository, candidate, entry) else "entry_unmatched"


def unasked_texts(
    result: Comparison, before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> list[str]:
    """Added texts that the comparison passes over: those of a new version."""
    named = {change.path for change in result.changes}
    return [
        path
        for path in sorted(set(after) - set(before) - named)
        if not path.endswith(".json")
    ]


def unasked_forms(
    result: Comparison, before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> list[str]:
    """Added forms that the comparison passes over: those of a new version.

    A new version is the way for a major change and needs no word, but its forms
    are held to what the check knows. A file set against itself has no change,
    so everything the comparison names of it is an unknown form.
    """
    named = {change.path for change in result.changes}
    added = {
        path: after[path]
        for path in set(after) - set(before) - named
        if path.endswith(".json")
    }
    if not added:
        return []
    itself = compare(added, added, consumed=frozenset())
    return [
        line(change.path, change.record, change.field, "unknown_form")
        for change in itself.changes
    ]


def change_lines(
    result: Comparison,
    fresh: tuple[Entry, ...],
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
    repository: Path,
    base: str,
) -> list[str]:
    found: list[str] = []
    removed = any(
        change.code
        in {"file_removed", "record_removed", "table_removed", "field_renamed"}
        for change in result.changes
    )
    major = any(change.kind == "major" for change in result.changes)
    classified_new = set()
    for entry in (item for item in fresh if item.before_sha256 is None):
        fault = new_text_fault(entry, repository, base, before, after, major, removed)
        if fault:
            known = frozenset(before) | frozenset(after)
            found.append(line(shown_file(entry, known), "-", "-", fault))
        else:
            classified_new.add(entry.file)
    found.extend(unasked_forms(result, before, after))
    for path in unasked_texts(result, before, after):
        if path not in classified_new:
            found.append(line(path, "-", "-", "unclassified"))
    for change in result.changes:
        if change.path in classified_new and change.code in TEXT_CODES:
            continue
        if change.code in UNKNOWN:
            found.append(line(change.path, change.record, change.field, "unknown_form"))
            continue
        if change.kind in {"major", "unclassified"}:
            found.append(line(change.path, change.record, change.field, change.kind))
        elif change.kind == "minor" and any(
            other.kind in {"major", "unclassified"} for other in result.changes
        ):
            found.append(line(change.path, change.record, change.field, "minor"))
    if any(item.kind == "major" for item in result.contracts if item.needs_new_major):
        if not any(line_.endswith(" major") for line_ in found):
            found.append(line("-", "-", "-", "major"))
    return found


class Arguments(argparse.ArgumentParser):
    """A wrong argument is answered with a closed reason and never repeated."""

    def error(self, message: str) -> NoReturn:
        raise CheckError("argument_unknown")


def main(argv: list[str] | None = None) -> int:
    parser = Arguments(prog="contract_history.py")
    parser.add_argument("--repository", default=".")
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--base", default="")
    parser.add_argument("--base-branch", default="main")
    parser.add_argument("--on-base-branch", action="store_true")
    try:
        args = parser.parse_args(argv)
        repository = Path(args.repository)
        candidate = git_text(repository, "rev-parse", args.candidate)
        if args.base:
            base = git_text(repository, "rev-parse", args.base)
        else:
            base = name_base(
                repository,
                candidate,
                on_base_branch=args.on_base_branch,
                base_branch=args.base_branch,
            )
    except CheckError as error:
        print(line("-", "-", "-", error.reason))
        return 2
    except Exception:
        print(line("-", "-", "-", "check_error"))
        return 2
    code, lines, _count = judge(repository, base, candidate)
    for item in lines:
        print(item)
    return code


if __name__ == "__main__":
    sys.exit(main())
