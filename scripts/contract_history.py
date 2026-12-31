"""Compare the contracts of two commits and refuse what decision 0311 refuses.

The comparison of two snapshots stays in contract_compare.compare. This module
reads those snapshots from Git objects, holds the committed list of a person's
words, and answers pass or refuse with a closed reason.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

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
RELEASE = re.compile(r"contracts/(release\.v[1-9][0-9]*)/")
REGISTRY_NAME = re.compile(r"release_registry[^/]*\.json$")
FROM_TABLE = re.compile(r"\bFROM\s+(?:app\.)?([A-Za-z_][A-Za-z0-9_]*)", re.I)
UNKNOWN = frozenset({"unknown_keyword", "invalid_json", "invalid_shape"})
TEXT_CODES = frozenset({"semantics_changed", "map_changed", "file_changed"})


class CheckError(Exception):
    """A closed refusal or an inability to judge; the message is the reason."""

    def __init__(self, reason: str, exit_code: int = 1) -> None:
        super().__init__(reason)
        self.reason = reason
        self.exit_code = exit_code


@dataclass(frozen=True)
class Entry:
    file: str
    before_sha256: str | None
    after_sha256: str
    kind: str
    reason: str
    ruling: str
    base: str = ""


def git(repository: Path, *arguments: str) -> bytes:
    """Run one read-only git command; a failure is an unreadable object."""
    done = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        raise CheckError("object_unreadable")
    return done.stdout


def git_text(repository: Path, *arguments: str) -> str:
    return git(repository, *arguments).decode().strip()


def commit_present(repository: Path, commit: str) -> bool:
    done = subprocess.run(
        ["git", "-C", str(repository), "cat-file", "-t", commit],
        capture_output=True,
        check=False,
    )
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
    raw = git(repository, "ls-tree", "-r", "--name-only", commit)
    return tuple(line for line in raw.decode().splitlines() if line)


def blob_at(repository: Path, commit: str, path: str) -> bytes:
    try:
        return git(repository, "show", f"{commit}:{path}")
    except CheckError as error:
        raise CheckError("object_unreadable") from error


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
    data = tomllib.loads(raw.decode())
    tables = data.get("tables", [])
    if not isinstance(tables, list):
        raise ValueError("tables")
    names = []
    for item in tables:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            names.append(item["name"])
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
    except (CheckError, ValueError, UnicodeError, tomllib.TOMLDecodeError):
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


def load_list(raw: bytes) -> tuple[Entry, ...]:
    """Read the closed list of a person's words, or refuse the list."""
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError) as error:
        raise CheckError("list_missing_key") from error
    if not isinstance(value, list):
        raise CheckError("list_missing_key")
    return tuple(parse_entry(item) for item in value)


def list_bytes(repository: Path, commit: str) -> bytes:
    try:
        names = names_at(repository, commit)
    except CheckError:
        names = ()
    if LIST in names:
        return blob_at(repository, commit, LIST)
    path = repository / LIST
    if path.is_file():
        return path.read_bytes()
    return b"[]"


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def line(path: str, record: str, field: str, reason: str) -> str:
    return f"{path} {record or '-'} {field or '-'} {reason}"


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
    versions = release_versions(after)
    if len(versions) <= 1:
        return []
    extras = registry_files(names_at(repository, candidate))
    if len(extras) > 1:
        return [line(extras[-1], "-", "-", "second_registry_unbound")]
    return [line(REGISTRY, "-", "-", "registry_unbound")]


def file_digest(files: Mapping[str, bytes], path: str) -> str | None:
    content = files.get(path)
    return None if content is None else digest(content)


def history_holds(repository: Path, entry: Entry) -> bool:
    try:
        commits = git_text(repository, "log", "--format=%H", "--", entry.file).split()
    except CheckError:
        return False
    for commit in commits:
        try:
            parents = git_text(repository, "log", "-1", "--format=%P", commit).split()
            after = blob_at(repository, commit, entry.file)
        except CheckError:
            continue
        if digest(after) != entry.after_sha256:
            continue
        if entry.before_sha256 is None:
            if entry.base and commit_present(repository, entry.base):
                try:
                    names_at(repository, entry.base)
                    blob_at(repository, entry.base, entry.file)
                except CheckError:
                    return True
            continue
        for parent in parents:
            try:
                before = blob_at(repository, parent, entry.file)
            except CheckError:
                continue
            if digest(before) == entry.before_sha256:
                return True
    return False


def same_entry(left: Entry, right: Entry) -> bool:
    return left == right


def entries_of(repository: Path, commit: str) -> tuple[Entry, ...]:
    return load_list(list_bytes(repository, commit))


def check_list_stability(
    before: tuple[Entry, ...], after: tuple[Entry, ...]
) -> list[str]:
    found: list[str] = []
    for entry in before:
        matched = [
            item
            for item in after
            if item.file == entry.file
            and item.before_sha256 == entry.before_sha256
            and item.after_sha256 == entry.after_sha256
        ]
        if not matched:
            found.append(line(LIST, entry.file, "-", "entry_removed"))
        elif any(not same_entry(item, entry) for item in matched):
            found.append(line(LIST, entry.file, "-", "entry_altered"))
    return found


def current_change(
    before: Mapping[str, bytes], after: Mapping[str, bytes], path: str
) -> bool:
    return before.get(path) != after.get(path)


def match_current(
    entry: Entry, before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> str | None:
    if entry.file not in after and entry.file not in before:
        return "entry_unmatched"
    if entry.before_sha256 is None:
        return None
    if (
        file_digest(before, entry.file) == entry.before_sha256
        and file_digest(after, entry.file) == entry.after_sha256
    ):
        return None
    if current_change(before, after, entry.file):
        return "entry_unmatched"
    return "past"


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
    return None


def statements_for(entries: Iterable[Entry]) -> tuple[Statement, ...]:
    stated = []
    for entry in entries:
        if entry.before_sha256 is None or entry.kind != "minor":
            continue
        stated.append(
            Statement(
                entry.file,
                entry.before_sha256,
                entry.after_sha256,
                "minor",
                entry.reason,
            )
        )
    return tuple(stated)


def judge(
    repository: Path, base: str, candidate: str
) -> tuple[int, tuple[str, ...], int]:
    """Return exit code, closed answer lines, and the number of files compared."""
    try:
        return _judge(repository, base, candidate)
    except CheckError as error:
        return error.exit_code, (line("-", "-", "-", error.reason),), 0


def _judge(
    repository: Path, base: str, candidate: str
) -> tuple[int, tuple[str, ...], int]:
    before, after = read_versions(repository, base, candidate)
    compared = len(set(before) | set(after))
    blocking = bind_registries(repository, candidate, after)
    try:
        listed = entries_of(repository, candidate)
        previous = (
            load_list(list_bytes(repository, base))
            if LIST in names_at(repository, base)
            else ()
        )
    except CheckError as error:
        return 1, (line(LIST, "-", "-", error.reason),), compared
    blocking.extend(check_list_stability(previous, listed))
    blocking.extend(entry_faults(repository, base, before, after, listed))
    try:
        result = compare(
            before,
            after,
            consumed=consumed_or_empty(repository, base, before, after),
            stated=statements_for(unique_current(current_minor(listed, before, after))),
        )
    except ValueError:
        return 1, (line("-", "-", "-", "comparison_error"),), compared
    blocking.extend(change_lines(result, listed, before, after, repository, base))
    unique = tuple(dict.fromkeys(blocking))
    if unique:
        return 1, unique, compared
    return 0, (), compared


def consumed_or_empty(
    repository: Path,
    base: str,
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
) -> frozenset[str]:
    added = added_tables(before, after)
    if not added:
        readers = readers_at_base(repository, base)
        return readers or frozenset()
    readers = readers_at_base(repository, base)
    if readers is None:
        raise CheckError("readers_missing")
    return readers


def added_tables(
    before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> frozenset[str]:
    try:
        old = json.loads(before.get(REGISTRY, b"{}"))
        new = json.loads(after.get(REGISTRY, b"{}"))
    except ValueError:
        return frozenset()
    if not isinstance(old, dict) or not isinstance(new, dict):
        return frozenset()
    return frozenset(set(new) - set(old))


def unique_current(entries: tuple[Entry, ...]) -> tuple[Entry, ...]:
    seen: set[str] = set()
    found: list[Entry] = []
    for entry in entries:
        if entry.file in seen:
            continue
        seen.add(entry.file)
        found.append(entry)
    return tuple(found)


def current_minor(
    entries: tuple[Entry, ...], before: Mapping[str, bytes], after: Mapping[str, bytes]
) -> tuple[Entry, ...]:
    found = []
    for entry in entries:
        if entry.before_sha256 is None:
            continue
        if match_current(entry, before, after) is None:
            found.append(entry)
    return tuple(found)


def entry_faults(
    repository: Path,
    base: str,
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
    entries: tuple[Entry, ...],
) -> list[str]:
    found: list[str] = []
    seen: dict[tuple[str, str | None, str], Entry] = {}
    for entry in entries:
        key = (entry.file, entry.before_sha256, entry.after_sha256)
        if key in seen:
            found.append(line(LIST, entry.file, "-", "entry_duplicate"))
            if seen[key].kind != entry.kind:
                found.append(line(LIST, entry.file, "-", "entry_disagree"))
            continue
        seen[key] = entry
        if entry.kind == "major":
            found.append(line(entry.file, "-", "-", "entry_major"))
        status = match_current(entry, before, after)
        if (
            current_change(before, after, entry.file)
            and entry.before_sha256 is not None
            and file_digest(before, entry.file) == entry.after_sha256
            and history_holds(repository, entry)
        ):
            found.append(line(entry.file, "-", "-", "entry_used_again"))
            continue
        if status == "past":
            if not history_holds(repository, entry):
                found.append(line(entry.file, "-", "-", "entry_unmatched"))
            continue
        if status is not None:
            found.append(line(entry.file, "-", "-", status))
    return found


def change_lines(
    result: object,
    entries: tuple[Entry, ...],
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
    repository: Path,
    base: str,
) -> list[str]:
    assert isinstance(result, Comparison)
    found: list[str] = []
    new_entries = [entry for entry in entries if entry.before_sha256 is None]
    removed = any(
        change.code
        in {"file_removed", "record_removed", "table_removed", "field_renamed"}
        for change in result.changes
    )
    major = any(change.kind == "major" for change in result.changes)
    classified_new = set()
    for entry in new_entries:
        fault = new_text_fault(entry, repository, base, before, after, major, removed)
        if fault:
            found.append(line(entry.file, "-", "-", fault))
        else:
            classified_new.add(entry.file)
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="contract_history.py")
    parser.add_argument("--repository", default=".")
    parser.add_argument("--candidate", default="HEAD")
    parser.add_argument("--base", default="")
    parser.add_argument("--base-branch", default="main")
    parser.add_argument("--on-base-branch", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    repository = Path(args.repository)
    try:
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
    except CheckError:
        print(line("-", "-", "-", "object_unreadable"))
        return 2
    code, lines, _count = judge(repository, base, candidate)
    for item in lines:
        print(item)
    return code


if __name__ == "__main__":
    sys.exit(main())
