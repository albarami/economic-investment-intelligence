"""A step before intake that sets four kinds of faulty rows aside.

This step is not in use until a later piece measures the effect on the sums of
pay on the invented world. No release is made from a feed with set-aside rows
before that report.

One copy, taken once. The folder that came, the two register files, the cell
catalogue and each path of the dependencies are pinned with release.pinned and
streamed through the pinned descriptors into the step's own folder. Look, hash
and copy use the one opened file, and every reader, the feed check included,
gets that copy and never again a path that came. The own folder is made
exclusively in the pinned parent of the destination and held by descriptor and
identity; it is published by one rename that never replaces. Every exception
ends in a closed word, an interruption included.

What the step takes away: it writes down each file at its making, with the held
folder, the name and the identity. After a refusal it unlinks these files and
nothing else, never goes into a folder it finds and removes no folder. Its own
folders stay, empty; the refusal says how many, and a person clears them. Only a
run that ends well removes its own folders for the work, and those must be empty.

Against whom it holds: another account can exchange nothing, for the step
refuses a place that others may write in and works in a folder closed to them.
Links and mistakes of this account refuse. A hostile program of this same
account that exchanges a name between two calls is outside this step: it could
change the feed before the step as well. What cannot be proved to be the
step's own is left standing with everything in it.

Held in memory: one CSV row at a time, one piece of at most one mebibyte while
a file is copied, hashed or compared, the manifest, coverage and report
documents, the duplicate-group map of one person, and the lists the feed check
itself keeps. Flag lists are read line by line. The groups of one person and
the lists of the feed check stay for a later piece.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import secrets
import stat
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import ExitStack, closing
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, BinaryIO, NoReturn, TextIO

from eii_custodian.conformance.constants import (
    CONTRACT_TABLES,
    IDENTIFIER_COLUMNS,
    QUARANTINE_LIMIT,
)
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.feed_hash import FeedHashRefusal, feed_sha256
from eii_custodian.conformance.identifiers import (
    classify,
    normalise,
    placeholder,
    registration_key,
)
from eii_custodian.conformance.key_log import KeyLog, walk
from eii_custodian.conformance.locate import under_vault
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.quality import share_exceeds
from eii_custodian.conformance.readers import sha256_file
from eii_custodian.conformance.release_bind import canonical
from eii_custodian.conformance.report import Entry, Report, scrub
from eii_custodian.conformance.rules_register import activity_row_reason
from eii_custodian.release import pinned

Row = dict[str, str]
Json = dict[str, Any]
SET_ASIDE_CONTRACTS = frozenset(
    {"business_register.v1", "employment.v1", "wages.v1", "residence.v1"}
)
LISTED = frozenset(
    {
        ("DAT-02", "PLACEHOLDER"),
        ("DAT-21", "ACTIVITY_BOTH_NULL"),
        ("DAT-42", "DUPLICATE_PERSON_FILE"),
        ("DAT-52", "DUPLICATE_PERSON_MONTH"),
    }
)
CLOSED = frozenset(
    {
        "DESTINATION_PRESENT",
        "CONTRACT_UNKNOWN",
        "PARQUET_TABLE",
        "CHECK_UNLISTED",
        "QUARANTINE_THRESHOLD",
        "COUNT_MISMATCH",
        "SHARE_EXCEEDED",
        "TABLE_EMPTY",
        "SECOND_CHECK",
        "REPORT_VALUE_SUPPRESSED",
        "SOURCE_CHANGED",
        "ADMIT_LINK",
        "ADMIT_KEPT",
        "ADMIT_FEED",
        "ADMIT_REPORT",
        "ADMIT_HASH",
        "MISSING_FILE",
        "PLACE_OPEN_TO_OTHERS",
        "MANIFEST_INVALID",
        "HASH_MISMATCH",
        "FEED_HASH",
        "SET_ASIDE_REFUSED",
    }
)
DEST_MEMBERS = frozenset({"as_it_came", "feed", "set_aside_report.json"})
READ_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
PIECE = 1024 * 1024
ENDING_ROUNDS = 3
_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_NEW_FILE = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC


class SetAsideRefusal(Exception):
    """A closed word, and how many empty folders of the step are left standing.

    The step never removes a folder after a refusal: a person clears them.
    """

    def __init__(self, reason: str, folders_left: int = 0) -> None:
        word = reason if reason in CLOSED else "SET_ASIDE_REFUSED"
        super().__init__(word)
        self.reason = word
        self.folders_left = folders_left


def _refuse(reason: str) -> NoReturn:
    raise SetAsideRefusal(reason)


@dataclass(frozen=True)
class _Given:
    """The contract and the other inputs of the feed check, as named or as copied."""

    contract: str
    register_file: Path
    fc_register_file: Path
    cell_catalogue: Path | None
    dependencies: FeedDependencies | None
    nationality_groups: Sequence[str] | None


@dataclass(frozen=True)
class _Folder:
    """A folder the step made: the held folder above it, its name, its own
    descriptor and the identity noted when it was made."""

    above: int
    name: str
    descriptor: int
    identity: tuple[int, int]


@dataclass(frozen=True)
class _File:
    """A file the step made: its folder, name and identity at the making."""

    folder: _Folder
    name: str
    identity: tuple[int, int]


@dataclass
class _Own:
    """The step's own folder, and every folder and file made beneath it."""

    stack: ExitStack = field(default_factory=ExitStack)
    above: pinned.Target | None = None
    names: list[str] = field(default_factory=list)
    folder: _Folder | None = None
    folders: list[_Folder] = field(default_factory=list)
    files: list[_File] = field(default_factory=list)
    path: Path = field(default_factory=Path)
    kept: bool = False
    cleared: bool | None = None
    folders_left: int = 0


@dataclass(frozen=True)
class _Came:
    """A pinned folder that came: its listing, its members' pins and their hashes."""

    folder: pinned.Target
    names: tuple[str, ...]
    leaves: dict[str, pinned.Target]
    hashes: dict[str, str]


def set_aside(
    bundle: Path,
    destination: Path,
    contract: str,
    register_file: Path,
    fc_register_file: Path,
    cell_catalogue: Path | None,
    dependencies: FeedDependencies | None = None,
    nationality_groups: Sequence[str] | None = None,
) -> None:
    """Read the feed as it came and publish the feed without the four faults."""
    _closed(
        lambda own: _set_aside(
            own,
            bundle,
            destination,
            _Given(
                contract,
                register_file,
                fc_register_file,
                cell_catalogue,
                dependencies,
                nationality_groups,
            ),
        )
    )


def admit_set_aside(
    destination: Path,
    contract: str,
    register_file: Path,
    fc_register_file: Path,
    cell_catalogue: Path | None,
    dependencies: FeedDependencies | None = None,
    nationality_groups: Sequence[str] | None = None,
) -> None:
    """Admit a destination written by set_aside, or refuse with a closed word."""
    _closed(
        lambda own: _admit(
            own,
            destination,
            _Given(
                contract,
                register_file,
                fc_register_file,
                cell_catalogue,
                dependencies,
                nationality_groups,
            ),
        )
    )


def _closed(work: Callable[[_Own], None]) -> None:
    """Run the work, take away what the step made, and refuse with a closed word.

    Every exception ends here, an interruption included, also one that comes
    while the clearing runs. Only the closed word is kept and the first one
    wins; a fresh refusal is raised once every handler has ended.
    """
    own = _Own()
    reason: str | None = None
    try:
        work(own)
    except SetAsideRefusal as error:
        reason = error.reason
    except BaseException:
        reason = "SET_ASIDE_REFUSED"
    ended = False
    for _round in range(ENDING_ROUNDS):
        try:
            ended = _end(own, reason is not None)
        except BaseException:
            reason = reason or "SET_ASIDE_REFUSED"
            continue
        break
    if not ended:
        reason = reason or "SET_ASIDE_REFUSED"
        _let_go(own)
    if reason is not None:
        raise SetAsideRefusal(reason, own.folders_left)


def _end(own: _Own, refused: bool) -> bool:
    """Clear what the step made unless it was published, then let every pin go."""
    if own.cleared is None and (refused or not own.kept):
        own.cleared = _clear(own, refused)
    own.stack.close()
    return own.cleared is not False


def _let_go(own: _Own) -> None:
    """After an ending that failed in every round: let every descriptor go."""
    for _round in range(ENDING_ROUNDS):
        try:
            own.stack.close()
        except BaseException:
            continue
        break


def _clear(own: _Own, refused: bool) -> bool:
    """Take the own files away; the own folders only when nothing was refused.

    The answer is False when an own folder could not be removed at a good end.
    The folders that are left are counted also when a file cannot be removed.
    """
    try:
        _unlink_files(own.files)
        return refused or _remove_folders(own.folders)
    finally:
        own.folders_left = sum(
            os.fstat(folder.descriptor).st_nlink > 0 for folder in own.folders
        )


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def _stands(folder: int, name: str, identity: tuple[int, int]) -> bool | None:
    """True when the name holds what was made, False when it holds another
    thing, None when it holds nothing."""
    try:
        info = os.stat(name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return None
    return _identity(info) == identity


def _unlink_files(files: Iterable[_File]) -> None:
    """Unlink each file the step made, by its held folder, name and identity.

    Whatever else holds the name, or stands beside it, stays as it is.
    """
    for file in files:
        if _stands(file.folder.descriptor, file.name, file.identity):
            os.unlink(file.name, dir_fd=file.folder.descriptor)


def _remove_folders(folders: Sequence[_Folder]) -> bool:
    """At a good end only: remove own folders, the inner ones first.

    ``rmdir`` takes an empty folder and nothing else, so what somebody put into
    one stays, and the answer is False: the step refuses.
    """
    for folder in reversed(folders):
        stands = _stands(folder.above, folder.name, folder.identity)
        if stands is None:
            continue
        if not stands:
            return False
        try:
            os.rmdir(folder.name, dir_fd=folder.above)
        except OSError:
            return False
    return True


def _above(own: _Own) -> pinned.Target:
    if own.above is None:
        _refuse("SET_ASIDE_REFUSED")
    return own.above


def _folder(own: _Own) -> _Folder:
    if own.folder is None:
        _refuse("SET_ASIDE_REFUSED")
    return own.folder


def _names_own(own: _Own) -> list[str]:
    """The names in the pinned parent that still have the held identity."""
    above, identity = _above(own).parent, _folder(own).identity
    return [name for name in own.names if _stands(above, name, identity)]


def _still_own(own: _Own) -> None:
    """The pinned parent and the own name must still have what is held."""
    try:
        _above(own).check()
        held = _names_own(own)
    except (OSError, ValueError):
        _refuse("SET_ASIDE_REFUSED")
    if own.names[:1] != held[:1]:
        _refuse("SET_ASIDE_REFUSED")


def _inner_stand(own: _Own) -> None:
    """Every own folder inside the own one must still stand under its name."""
    try:
        stand = all(
            _stands(folder.above, folder.name, folder.identity)
            for folder in own.folders
            if folder is not own.folder
        )
    except OSError:
        stand = False
    if not stand:
        _refuse("SET_ASIDE_REFUSED")


def _on_own[T](own: _Own, call: Callable[..., T], *arguments: object) -> T:
    """One call that takes a path of the own folder, held before and after,
    and so is every own folder inside it."""
    _still_own(own)
    _inner_stand(own)
    result = call(*arguments)
    _still_own(own)
    _inner_stand(own)
    return result


def _pin(own: _Own, folder: Path, word: str) -> pinned.Target:
    """Pin a folder and every folder above it; a link anywhere refuses."""
    try:
        return own.stack.enter_context(pinned.root(folder, word))
    except (OSError, ValueError):
        _refuse(word)


def _pin_above(own: _Own, destination: Path) -> None:
    place = destination.absolute()
    own.above = _pin(own, place.parent, "SET_ASIDE_REFUSED")
    _only_this_user(own.above)
    own.path = place.parent


def _only_this_user(above: pinned.Target) -> None:
    """Refuse a place where another account could exchange a name.

    The folder that takes the output belongs to this account and nobody else
    may write in it. A folder higher up belongs to this account or to root and
    is open to others only with the sticky bit, which keeps them from renaming
    what is not theirs. Inside a user namespace a stranger's folder and root's
    carry one and the same number, so a folder with that number refuses; the
    generator sandbox makes every folder above its places for this account.
    """
    writable = stat.S_IWGRP | stat.S_IWOTH
    keepers = {os.geteuid(), 0}
    try:
        higher = [os.fstat(held) for _parent, _name, held in above.directories]
        last = os.fstat(above.parent)
    except OSError:
        _refuse("SET_ASIDE_REFUSED")
    closed = last.st_uid == os.geteuid() and not last.st_mode & writable
    if not closed or any(
        info.st_uid not in keepers
        or (info.st_mode & writable and not info.st_mode & stat.S_ISVTX)
        for info in higher
    ):
        _refuse("PLACE_OPEN_TO_OTHERS")


def _make_folder(above: int, name: str) -> tuple[int, tuple[int, int]]:
    """Make one folder, mode 0700, and give its descriptor and its identity.

    The name is looked at right after the folder was made, without following a
    link, and again after the opening: what was made, what is open and what
    stands under the name must be one folder, this user's, closed to others and
    empty. Otherwise the step refuses, and nothing in the folder is touched.
    """
    descriptor = -1
    try:
        os.mkdir(name, 0o700, dir_fd=above)
        made = os.stat(name, dir_fd=above, follow_symlinks=False)
        descriptor = os.open(name, _FOLDER, dir_fd=above)
        info = os.fstat(descriptor)
        named = os.stat(name, dir_fd=above, follow_symlinks=False)
        identity = (made.st_dev, made.st_ino)
        if (
            identity == (info.st_dev, info.st_ino) == (named.st_dev, named.st_ino)
            and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700
            and not os.listdir(descriptor)
        ):
            given, descriptor = descriptor, -1
            return given, identity
    except OSError:
        pass
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    _refuse("SET_ASIDE_REFUSED")


def _new_folder(own: _Own, above: int, name: str) -> _Folder:
    """Make one folder beneath a held descriptor, hold it and write it down."""
    descriptor, identity = _make_folder(above, name)
    own.stack.callback(os.close, descriptor)
    folder = _Folder(above, name, descriptor, identity)
    own.folders.append(folder)
    return folder


def _make_own(own: _Own) -> None:
    """Make the own folder under a name nobody foresees; it is the step's own
    only once it is proved, and an unproved name is left standing."""
    name = "setaside-" + secrets.token_hex(16)
    own.folder = _new_folder(own, _above(own).parent, name)
    own.names.append(name)
    own.path = own.path / name


def _new_file(own: _Own, folder: _Folder, name: str) -> int:
    """Make one file new in a held folder and write its identity down at once.

    What already holds the name refuses, and a link is never followed. A second
    descriptor stays open to the end: the system gives the number of a file to
    another one only after the last descriptor is closed.
    """
    descriptor = os.open(name, _NEW_FILE, 0o666, dir_fd=folder.descriptor)
    own.stack.callback(os.close, os.dup(descriptor))
    own.files.append(_File(folder, name, _identity(os.fstat(descriptor))))
    return descriptor


def _new_text(own: _Own, folder: _Folder, name: str, newline: str | None) -> TextIO:
    return os.fdopen(
        _new_file(own, folder, name), "w", encoding="utf-8", newline=newline
    )


def _present(own: _Own, name: str) -> bool:
    """True when anything, a dangling link included, holds the name."""
    try:
        os.stat(name, dir_fd=_above(own).parent, follow_symlinks=False)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def _list_members(folder: pinned.Target, word: str) -> list[str]:
    """The names in a pinned folder, read through its descriptor."""
    try:
        return sorted(os.listdir(folder.parent))
    except OSError:
        _refuse(word)


def _pin_members(
    own: _Own, folder: pinned.Target, names: Iterable[str], word: str
) -> dict[str, pinned.Target]:
    """Pin each listed member as a regular file before any is opened."""
    leaves: dict[str, pinned.Target] = {}
    for name in names:
        try:
            leaves[name] = own.stack.enter_context(
                pinned.target(folder, name, create=False)
            )
        except (OSError, ValueError):
            _refuse(_place(folder, word))
    return leaves


def _place(folder: pinned.Target, word: str) -> str:
    """The closed word of the place that no longer holds: the folder's own
    when the folder or one above it was exchanged, else the member's."""
    try:
        folder.check()
    except (OSError, ValueError):
        return folder.reason
    return word


def _pour(incoming: BinaryIO, outgoing: BinaryIO | None = None) -> str:
    """Hash, and copy when asked, in pieces of at most one mebibyte."""
    digest = hashlib.sha256()
    while piece := incoming.read(PIECE):
        digest.update(piece)
        if outgoing is not None:
            outgoing.write(piece)
    return digest.hexdigest()


def _copy_member(
    own: _Own, folder: pinned.Target, leaf: pinned.Target, into: _Folder, word: str
) -> str:
    """Stream one member through its pin into the own folder.

    Look, hash and copy use the one opened file; the answer is the SHA-256
    of the bytes copied.
    """
    copied = ""
    try:
        with pinned.stream(leaf) as opened:
            if opened is None:
                _refuse(word)
            descriptor = _new_file(own, into, leaf.name)
            with os.fdopen(descriptor, "wb") as outgoing:
                copied = _pour(opened, outgoing)
    except (OSError, ValueError):
        _refuse(_place(folder, word))
    return copied


def _check_pins(
    folder: pinned.Target, leaves: Iterable[pinned.Target], word: str
) -> None:
    """Once the copying has ended every name must still hold what was pinned."""
    try:
        for leaf in leaves:
            leaf.check()
        folder.check()
    except (OSError, ValueError):
        _refuse(_place(folder, word))


def _take_members(
    own: _Own,
    folder: pinned.Target,
    names: list[str],
    wanted: list[str],
    into: _Folder,
    word: str,
) -> _Came:
    leaves = _pin_members(own, folder, wanted, word)
    hashes = {
        name: _copy_member(own, folder, leaf, into, word)
        for name, leaf in leaves.items()
    }
    _check_pins(folder, leaves.values(), word)
    return _Came(folder, tuple(names), leaves, hashes)


def _take(own: _Own, folder: Path, into: _Folder, word: str) -> _Came:
    """Copy one flat folder once: pin it, list it through the pin, pin each
    member, then open, hash and copy each one and check every pin."""
    return _take_pinned(own, _pin(own, folder, word), into)


def _take_pinned(own: _Own, pin: pinned.Target, into: _Folder) -> _Came:
    names = _list_members(pin, "SET_ASIDE_REFUSED")
    return _take_members(own, pin, names, names, into, "SET_ASIDE_REFUSED")


def _pin_inner(own: _Own, folder: pinned.Target, name: str, word: str) -> pinned.Target:
    """Pin a folder inside a held one through its descriptor, never by a path."""
    directories = list(folder.directories)
    try:
        held = pinned._pin(folder.parent, name, directories, own.stack)
        inner = pinned.Target(
            held, ".", directories, pinned._identity(held, "."), folder.reason
        )
        inner.check()
    except (OSError, ValueError):
        _refuse(_place(folder, word))
    return inner


def _take_file(own: _Own, path: Path, slot: str) -> Path:
    """Pin and copy one other input of the check; an absent one stays absent."""
    place = path.absolute()
    copy = own.path / slot / place.name
    try:
        pin = own.stack.enter_context(pinned.root(place.parent, "SET_ASIDE_REFUSED"))
    except FileNotFoundError:
        return copy
    except (OSError, ValueError):
        _refuse("SET_ASIDE_REFUSED")
    leaves = _pin_members(own, pin, [place.name], "SET_ASIDE_REFUSED")
    if leaves[place.name].identity is not None:
        into = _new_folder(own, _folder(own).descriptor, slot)
        _copy_member(own, pin, leaves[place.name], into, "SET_ASIDE_REFUSED")
        _check_pins(pin, leaves.values(), "SET_ASIDE_REFUSED")
    return copy


def _take_optional(own: _Own, path: Path | None, slot: str) -> Path | None:
    return None if path is None else _take_file(own, path, slot)


def _take_inputs(own: _Own, given: _Given) -> _Given:
    """The other inputs as copies: what was not given stays not given."""
    dependencies = given.dependencies
    if dependencies is not None:
        dependencies = replace(
            dependencies,
            activity_map=_take_optional(own, dependencies.activity_map, "in-activity"),
            occupation_map=_take_optional(
                own, dependencies.occupation_map, "in-occupation"
            ),
        )
    return replace(
        given,
        register_file=_take_file(own, given.register_file, "in-register"),
        fc_register_file=_take_file(own, given.fc_register_file, "in-centre"),
        cell_catalogue=_take_optional(own, given.cell_catalogue, "in-catalogue"),
        dependencies=dependencies,
    )


def _unchanged(came: _Came) -> None:
    """Look at what came once more, through the pins that are still held."""
    same = False
    try:
        same = sorted(os.listdir(came.folder.parent)) == list(came.names)
        for name, leaf in came.leaves.items():
            with pinned.stream(leaf) as opened:
                same = (
                    same and opened is not None and _pour(opened) == came.hashes[name]
                )
        came.folder.check()
    except (OSError, ValueError):
        same = False
    if not same:
        _refuse("SOURCE_CHANGED")


def _guard_names(destination: Path, bundle: Path | None, given: _Given) -> None:
    """Refuse a vault path, and a destination inside the feed, by name alone
    and before anything is opened."""
    paths = [
        destination,
        bundle,
        given.register_file,
        given.fc_register_file,
        given.cell_catalogue,
    ]
    if given.dependencies is not None:
        paths += [given.dependencies.activity_map, given.dependencies.occupation_map]
    if any(path is not None and under_vault(path) for path in paths):
        _refuse("SET_ASIDE_REFUSED")
    if bundle is not None and _inside(destination, bundle):
        _refuse("SET_ASIDE_REFUSED")


def _inside(inner: Path, outer: Path) -> bool:
    try:
        resolved_inner = inner.resolve()
        resolved_outer = outer.resolve()
    except OSError:
        return True
    return resolved_inner == resolved_outer or resolved_outer in resolved_inner.parents


def _set_aside(own: _Own, bundle: Path, destination: Path, given: _Given) -> None:
    _guard_names(destination, bundle, given)
    _pin_above(own, destination)
    if _present(own, destination.name):
        _refuse("DESTINATION_PRESENT")
    _make_own(own)
    kept = _new_folder(own, _folder(own).descriptor, "as_it_came")
    came = _take(own, bundle, kept, "MISSING_FILE")
    _run(own, _folder(own), own.path, own.path / kept.name, _take_inputs(own, given))
    _unchanged(came)
    _publish(own, destination.name)


def _publish(own: _Own, name: str) -> None:
    """Put the finished own folder in place by one rename that never replaces.

    No empty destination is made first. Whatever holds the name stays, and a
    system without such a rename refuses: there is no other way in.
    """
    top = _folder(own)
    work = [
        folder
        for folder in own.folders
        if folder is not top and folder.name not in DEST_MEMBERS
    ]
    _unlink_files([file for file in own.files if file.folder in work])
    if not _remove_folders(work):
        _refuse("SET_ASIDE_REFUSED")
    if set(os.listdir(top.descriptor)) != DEST_MEMBERS or not _made_stands(own, work):
        _refuse("SET_ASIDE_REFUSED")
    _still_own(own)
    own.names.append(name)
    try:
        _put_in_place(own, name)
    except FileExistsError:
        _refuse("DESTINATION_PRESENT")
    except (OSError, ValueError):
        _refuse("SET_ASIDE_REFUSED")
    # The rename went through the held parent. It counts only while that parent,
    # and every folder above it, still has its name: the place that was asked for.
    try:
        _above(own).check()
        published = name in _names_own(own)
    except (OSError, ValueError):
        published = False
    if not published:
        _refuse("SET_ASIDE_REFUSED")
    own.kept = True


def _made_stands(own: _Own, gone: Sequence[_Folder]) -> bool:
    """Every folder and file that will be published is the one the step made,
    and no folder inside the published one holds a name beside them."""
    return (
        all(
            set(os.listdir(folder.descriptor))
            == {file.name for file in own.files if file.folder is folder}
            for folder in own.folders
            if folder is not own.folder and folder not in gone
        )
        and all(
            _stands(folder.above, folder.name, folder.identity)
            for folder in own.folders
            if folder not in gone
        )
        and all(
            _stands(file.folder.descriptor, file.name, file.identity)
            for file in own.files
            if file.folder not in gone
        )
    )


def _put_in_place(own: _Own, name: str) -> None:
    """One ``renameat2`` with ``RENAME_NOREPLACE`` inside the pinned parent:
    whatever holds the name stays, and a system without that rename refuses.
    There is no fallback."""
    pinned._renameat2(_above(own).parent, own.names[0], name, pinned.RENAME_NOREPLACE)


def _admit(own: _Own, destination: Path, given: _Given) -> None:
    _guard_names(destination, None, given)
    root = _pin(own, destination, "ADMIT_HASH")
    _pin_above(own, destination)
    _make_own(own)
    cames = _take_destination(own, root)
    seen = own.path / "seen"
    kept, published = seen / "as_it_came", seen / "feed"
    report_path = seen / "set_aside_report.json"
    kept_hash, feed_hash = _on_own(own, _admit_hashes, kept, published, given.contract)
    report = _on_own(own, _read_json, report_path, "ADMIT_REPORT")
    _on_own(own, _admit_report_fields, report, kept, published, kept_hash, feed_hash)
    replay = own.path / "out"
    out = _new_folder(own, _folder(own).descriptor, "out")
    _run(own, out, replay, kept, _take_inputs(own, given))
    _on_own(own, _admit_compare, replay, published, report_path, kept_hash)
    for came in cames:
        _unchanged(came)


def _take_destination(own: _Own, root: pinned.Target) -> list[_Came]:
    """Pin and copy the three members of a destination before any comparison."""
    names = _list_members(root, "ADMIT_HASH")
    if set(names) != DEST_MEMBERS:
        _refuse("ADMIT_HASH")
    seen = _new_folder(own, _folder(own).descriptor, "seen")
    report = ["set_aside_report.json"]
    cames = [_take_members(own, root, names, report, seen, "ADMIT_REPORT")]
    for name in ("as_it_came", "feed"):
        into = _new_folder(own, seen.descriptor, name)
        cames.append(_take_pinned(own, _pin_inner(own, root, name, "ADMIT_HASH"), into))
    return cames


def _admit_compare(
    replay: Path, published: Path, report_path: Path, kept_hash: str
) -> None:
    if not _same_files(replay / "feed", published):
        _refuse("ADMIT_FEED")
    if not _same_bytes(replay / "set_aside_report.json", report_path):
        _refuse("ADMIT_REPORT")
    if (
        _read_json(replay / "feed" / "feed_manifest.json").get("set_aside_from")
        != kept_hash
    ):
        _refuse("ADMIT_LINK")


def _admit_hashes(kept: Path, published: Path, contract: str) -> tuple[str, str]:
    kept_hash = ""
    feed_hash = ""
    word: str | None = None
    try:
        kept_hash = feed_sha256(kept, contract)
        feed_hash = feed_sha256(published, contract)
    except FeedHashRefusal as error:
        word = error.reason if error.reason in CLOSED else "ADMIT_HASH"
    if word is not None:
        raise SetAsideRefusal(word)
    return kept_hash, feed_hash


def _admit_report_fields(
    report: Json,
    kept: Path,
    published: Path,
    kept_hash: str,
    feed_hash: str,
) -> None:
    manifest = _read_json(published / "feed_manifest.json")
    if manifest.get("set_aside_from") != kept_hash:
        _refuse("ADMIT_LINK")
    if (
        report.get("as_it_came_sha256") != kept_hash
        or report.get("feed_sha256") != feed_hash
    ):
        _refuse("ADMIT_REPORT")
    if report.get("as_it_came_digest") != _bundle_digest(kept):
        _refuse("ADMIT_KEPT")
    if report.get("feed_digest") != _bundle_digest(published):
        _refuse("ADMIT_FEED")


def _open_nofollow(path: Path) -> int:
    handle = -1
    failed = False
    try:
        handle = os.open(path, READ_FLAGS)
        info = os.fstat(handle)
        if not stat.S_ISREG(info.st_mode):
            failed = True
    except OSError:
        failed = True
    if failed:
        if handle >= 0:
            os.close(handle)
        _refuse("SET_ASIDE_REFUSED")
    return handle


def _read_bytes(path: Path) -> bytes:
    handle = _open_nofollow(path)
    chunks: list[bytes] = []
    failed = False
    try:
        while True:
            block = os.read(handle, 1024 * 1024)
            if not block:
                break
            chunks.append(block)
    except OSError:
        failed = True
    os.close(handle)
    if failed:
        _refuse("SET_ASIDE_REFUSED")
    return b"".join(chunks)


def _bundle_digest(folder: Path) -> str:
    pairs: list[list[str]] = []
    names = sorted(entry.name for entry in os.scandir(folder))
    for name in names:
        path = folder / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            _refuse("SET_ASIDE_REFUSED")
        pairs.append([name, sha256_file(path)])
    return hashlib.sha256(canonical(pairs).encode("utf-8")).hexdigest()


def _same_files(left: Path, right: Path) -> bool:
    left_names = sorted(entry.name for entry in os.scandir(left))
    right_names = sorted(entry.name for entry in os.scandir(right))
    if left_names != right_names:
        return False
    return all(_same_bytes(left / name, right / name) for name in left_names)


def _same_bytes(left: Path, right: Path) -> bool:
    """Compare two files of the own folder in pieces of at most one mebibyte."""
    with (
        os.fdopen(_open_nofollow(left), "rb") as one,
        os.fdopen(_open_nofollow(right), "rb") as other,
    ):
        while True:
            piece = one.read(PIECE)
            if piece != other.read(PIECE):
                return False
            if not piece:
                return True


def _check(bundle: Path, given: _Given) -> Report:
    return check_feed(
        bundle,
        given.contract,
        given.register_file,
        given.fc_register_file,
        given.cell_catalogue,
        given.dependencies,
        given.nationality_groups,
    )


def _run(own: _Own, into: _Folder, place: Path, kept: Path, given: _Given) -> None:
    """Check the own copy, mark it, and write the second feed and the report
    into one own folder, held as ``into`` and named by ``place``."""
    contract = given.contract
    if contract not in SET_ASIDE_CONTRACTS:
        _refuse("CONTRACT_UNKNOWN")
    _on_own(own, _require_csv, kept, contract)
    work = place / "work"
    desk = _new_folder(own, into.descriptor, "work")
    first = _on_own(own, _check, kept, given)
    _accept_first(first)
    found = _on_own(own, _count_faults, kept, contract, desk)
    _agree(first, found)
    affected = _on_own(own, _mark_affected, own, desk, kept, contract, work)
    _on_own(own, _shares, kept, contract, affected)
    feed_dir = place / "feed"
    feed = _new_folder(own, into.descriptor, "feed")
    _on_own(own, _write_second, own, feed, desk, kept, feed_dir, contract, work)
    second = _on_own(own, _check, feed_dir, given)
    if second.verdict != "pass" or any(
        entry.verdict != "pass" for entry in second.entries
    ):
        _refuse("SECOND_CHECK")
    report = _on_own(own, _scrubbed_report, kept, feed_dir, contract, affected)
    _on_own(own, _write_report, own, into, report)


def _write_report(own: _Own, folder: _Folder, report: Json) -> None:
    """Make the report new beneath the held descriptor; what is there refuses."""
    text = json.dumps(report, sort_keys=True, separators=(",", ":"))
    descriptor = _new_file(own, folder, "set_aside_report.json")
    with os.fdopen(descriptor, "wb") as outgoing:
        outgoing.write(text.encode("utf-8"))


def _accept_first(report: Report) -> None:
    for entry in report.entries:
        if entry.verdict != "refuse":
            continue
        if entry.reason == "QUARANTINE_THRESHOLD":
            _refuse("QUARANTINE_THRESHOLD")
        if (entry.rule_id, entry.reason) not in LISTED:
            _refuse("CHECK_UNLISTED")


def _agree(report: Report, found: dict[tuple[str, str], int]) -> None:
    seen: dict[tuple[str, str], int] = {}
    for entry in report.entries:
        if entry.verdict != "refuse":
            continue
        key = (entry.rule_id, entry.reason)
        if key in LISTED:
            seen[key] = entry.count
    for key in LISTED:
        if seen.get(key, 0) != found.get(key, 0):
            _refuse("COUNT_MISMATCH")


def _require_csv(bundle: Path, contract: str) -> None:
    manifest = _read_json(bundle / "feed_manifest.json")
    listed = manifest.get("tables")
    if not isinstance(listed, list):
        _refuse("MANIFEST_INVALID")
    for item in listed:
        if not isinstance(item, dict):
            _refuse("MANIFEST_INVALID")
        relative = item.get("file")
        if not isinstance(relative, str):
            _refuse("MANIFEST_INVALID")
        if relative.endswith(".parquet") or item.get("format") == "parquet":
            _refuse("PARQUET_TABLE")
        path = bundle / relative
        if path.suffix == ".parquet":
            _refuse("PARQUET_TABLE")
    for name in CONTRACT_TABLES[contract]:
        candidate = bundle / f"{name}.parquet"
        if candidate.is_file() and not candidate.is_symlink():
            _refuse("PARQUET_TABLE")


def _table_path(bundle: Path, contract: str, name: str) -> Path:
    manifest = _read_json(bundle / "feed_manifest.json")
    listed = manifest.get("tables")
    if isinstance(listed, list):
        for item in listed:
            if isinstance(item, dict) and item.get("name") == name:
                relative = item.get("file")
                if isinstance(relative, str):
                    return bundle / Path(relative).name
    return bundle / f"{name}.csv"


def _rows(path: Path) -> Iterator[tuple[int, tuple[str, ...], Row]]:
    handle = _open_nofollow(path)
    with os.fdopen(handle, "r", encoding="utf-8-sig", newline="") as incoming:
        reader = csv.reader(incoming, strict=True)
        header = tuple(next(reader, ()))
        for index, cells in enumerate(reader):
            row = {header[offset]: cells[offset] for offset in range(len(header))}
            yield index, header, row


def _last_marks(work: Path, name: str) -> Iterator[str]:
    """The marks of one table: the list with the hanging rows once it is made."""
    hung = work / f"{name}.hung"
    return _flag_marks(hung if os.path.lexists(hung) else work / f"{name}.flags")


def _flag_marks(path: Path) -> Iterator[str]:
    handle = _open_nofollow(path)
    with os.fdopen(handle, "r", encoding="utf-8") as incoming:
        for line in incoming:
            yield line.strip()


def _placeholder_hits(row: Row) -> int:
    hits = 0
    for name, kind in IDENTIFIER_COLUMNS.items():
        if name not in row or row[name] == "":
            continue
        if classify(kind, row[name]) == "PLACEHOLDER":
            hits += 1
    if "registration_number" not in row:
        return hits
    value = registration_key(row.get("registration_number", ""))
    if normalise(value).startswith("ROW-"):
        return hits
    if placeholder(value):
        hits += 1
    return hits


def _count_faults(
    bundle: Path, contract: str, desk: _Folder
) -> dict[tuple[str, str], int]:
    found = {key: 0 for key in LISTED}
    for name in CONTRACT_TABLES[contract]:
        path = _table_path(bundle, contract, name)
        with ExitStack() as opened:
            log: KeyLog | None = None
            if name in {"salary_record", "residence"}:
                log = opened.enter_context(KeyLog(desk.descriptor))
            for index, _header, row in _rows(path):
                found[("DAT-02", "PLACEHOLDER")] += _placeholder_hits(row)
                if name == "establishment_activity" and (
                    activity_row_reason(row) == "ACTIVITY_BOTH_NULL"
                ):
                    found[("DAT-21", "ACTIVITY_BOTH_NULL")] += 1
                if log is not None and name == "salary_record":
                    log.add(
                        (
                            normalise(row.get("file_id", "")),
                            normalise(row.get("person_id", "")),
                        ),
                        index,
                    )
                if log is not None and name == "residence":
                    log.add(
                        (
                            normalise(row.get("person_id", "")),
                            row.get("as_of_date", ""),
                        ),
                        index,
                    )
            if log is not None:
                previous: tuple[str, ...] | None = None
                with closing(walk(log)) as lines:
                    for key, _row, _rest in lines:
                        if previous is not None and key == previous:
                            reason = (
                                "DUPLICATE_PERSON_FILE"
                                if name == "salary_record"
                                else "DUPLICATE_PERSON_MONTH"
                            )
                            rule = "DAT-42" if name == "salary_record" else "DAT-52"
                            found[(rule, reason)] += 1
                        previous = key
    return found


def _mark_affected(
    own: _Own, desk: _Folder, bundle: Path, contract: str, work: Path
) -> dict[str, dict[str, int]]:
    stats: dict[str, dict[str, int]] = {}
    for name in CONTRACT_TABLES[contract]:
        stats[name] = {
            "rows": 0,
            "affected": 0,
            "hanging_only": 0,
            "PLACEHOLDER": 0,
            "ACTIVITY_BOTH_NULL": 0,
            "DUPLICATE_PERSON_FILE": 0,
            "DUPLICATE_PERSON_MONTH": 0,
        }
        path = _table_path(bundle, contract, name)
        groups = _duplicate_groups(bundle, contract, name, desk)
        with _new_text(own, desk, f"{name}.flags", None) as out:
            for index, _header, row in _rows(path):
                stats[name]["rows"] += 1
                faults = _row_faults(name, row, groups, index)
                for fault in faults:
                    stats[name][fault] += 1
                mark = "1" if faults else "0"
                out.write(mark + "\n")
                if faults:
                    stats[name]["affected"] += 1
        groups.clear()
    _hang(own, desk, bundle, contract, work, stats)
    return stats


def _duplicate_groups(
    bundle: Path, contract: str, name: str, desk: _Folder
) -> dict[int, str]:
    """Map each duplicate-group row to keep, drop or drop-all. Empty if unused."""
    del contract
    if name not in {"salary_record", "residence"}:
        return {}
    path = _table_path(
        bundle, "wages.v1" if name == "salary_record" else "residence.v1", name
    )
    decision: dict[int, str] = {}
    with KeyLog(desk.descriptor) as log:
        for index, header, row in _rows(path):
            key: tuple[str, ...]
            if name == "salary_record":
                key = (
                    normalise(row.get("file_id", "")),
                    normalise(row.get("person_id", "")),
                )
            else:
                key = (normalise(row.get("person_id", "")), row.get("as_of_date", ""))
            written = "\x1f".join(row.get(column, "") for column in header)
            log.add(key, index, written)
        current: tuple[str, ...] | None = None
        members: list[tuple[int, str]] = []

        def close() -> None:
            if len(members) < 2:
                return
            writings = {item[1] for item in members}
            if len(writings) == 1:
                ordered = sorted(members, key=lambda item: item[0])
                decision[ordered[0][0]] = "keep"
                for index, _written in ordered[1:]:
                    decision[index] = "drop"
            else:
                for index, _written in members:
                    decision[index] = "drop-all"

        with closing(walk(log)) as lines:
            for group_key, index, rest in lines:
                if current is None:
                    current = group_key
                if group_key != current:
                    close()
                    members = []
                    current = group_key
                members.append((index, rest[0] if rest else ""))
            close()
    return decision


def _row_faults(
    name: str, row: Row, groups: dict[int, str], index: int
) -> tuple[str, ...]:
    faults: list[str] = []
    if _placeholder_hits(row):
        faults.append("PLACEHOLDER")
    if name == "establishment_activity" and (
        activity_row_reason(row) == "ACTIVITY_BOTH_NULL"
    ):
        faults.append("ACTIVITY_BOTH_NULL")
    action = groups.get(index)
    if action in {"drop", "drop-all"} or (action == "keep" and faults):
        faults.append(
            "DUPLICATE_PERSON_FILE"
            if name == "salary_record"
            else "DUPLICATE_PERSON_MONTH"
        )
    return tuple(faults)


def _hang(
    own: _Own,
    desk: _Folder,
    bundle: Path,
    contract: str,
    work: Path,
    stats: dict[str, dict[str, int]],
) -> None:
    if contract == "business_register.v1":
        gone_legal = _gone_keys(
            bundle,
            contract,
            "legal_entity",
            work,
            lambda row: (
                normalise(row.get("legal_entity_id", "")),
                row.get("as_of_date", ""),
            ),
        )
        _apply_hang(
            own,
            desk,
            bundle,
            contract,
            "establishment",
            work,
            stats,
            lambda row: (
                (
                    normalise(row.get("legal_entity_id", "")),
                    row.get("as_of_date", ""),
                )
                in gone_legal
            ),
        )
        gone_est = _gone_keys(
            bundle,
            contract,
            "establishment",
            work,
            lambda row: (
                normalise(row.get("establishment_id", "")),
                row.get("as_of_date", ""),
            ),
        )
        _apply_hang(
            own,
            desk,
            bundle,
            contract,
            "establishment_activity",
            work,
            stats,
            lambda row: (
                (
                    normalise(row.get("establishment_id", "")),
                    row.get("as_of_date", ""),
                )
                in gone_est
            ),
        )
    if contract == "wages.v1":
        gone_files = _gone_keys(
            bundle,
            contract,
            "salary_file",
            work,
            lambda row: (normalise(row.get("file_id", "")),),
        )
        _apply_hang(
            own,
            desk,
            bundle,
            contract,
            "salary_record",
            work,
            stats,
            lambda row: (normalise(row.get("file_id", "")),) in gone_files,
        )


def _gone_keys(
    bundle: Path,
    contract: str,
    name: str,
    work: Path,
    key_of: Any,
) -> set[tuple[str, ...]]:
    gone: set[tuple[str, ...]] = set()
    path = _table_path(bundle, contract, name)
    marks = _last_marks(work, name)
    for _index, _header, row in _rows(path):
        if next(marks, "0") == "1":
            gone.add(key_of(row))
    return gone


def _apply_hang(
    own: _Own,
    folder: _Folder,
    bundle: Path,
    contract: str,
    name: str,
    work: Path,
    stats: dict[str, dict[str, int]],
    hangs: Any,
) -> None:
    path = _table_path(bundle, contract, name)
    marks = _flag_marks(work / f"{name}.flags")
    with _new_text(own, folder, f"{name}.hung", None) as outgoing:
        for _index, _header, row in _rows(path):
            mark = next(marks, "0")
            if hangs(row) and mark != "1":
                mark = "1"
                stats[name]["affected"] += 1
                stats[name]["hanging_only"] += 1
            outgoing.write(mark + "\n")


def _shares(bundle: Path, contract: str, stats: dict[str, dict[str, int]]) -> None:
    del bundle
    for name in CONTRACT_TABLES[contract]:
        rows = stats[name]["rows"]
        affected = stats[name]["affected"]
        left = rows - affected
        if rows and share_exceeds(affected, rows, QUARANTINE_LIMIT):
            _refuse("SHARE_EXCEEDED")
        if rows and left == 0:
            _refuse("TABLE_EMPTY")


def _write_second(
    own: _Own,
    feed: _Folder,
    desk: _Folder,
    bundle: Path,
    feed_dir: Path,
    contract: str,
    work: Path,
) -> None:
    lost_files: set[str] = set()
    if contract == "wages.v1":
        lost_files = _lost_wage_files(bundle, work)
    for name in CONTRACT_TABLES[contract]:
        source = _table_path(bundle, contract, name)
        # a file list whose sums change is first written beside the marks
        into = desk if lost_files and name == "salary_file" else feed
        marks = _last_marks(work, name)
        handle = _open_nofollow(source)
        with (
            os.fdopen(handle, "r", encoding="utf-8-sig", newline="") as incoming,
            _new_text(own, into, source.name, "") as outgoing,
        ):
            reader = csv.reader(incoming, strict=True)
            writer = csv.writer(outgoing)
            header = next(reader, [])
            writer.writerow(header)
            for _index, cells in enumerate(reader):
                if next(marks, "0") != "1":
                    writer.writerow(cells)
    if lost_files:
        _rewrite_wage_files(own, feed, bundle, feed_dir, work, lost_files)
    coverage = _read_bytes(bundle / "coverage.json")
    with os.fdopen(_new_file(own, feed, "coverage.json"), "wb") as outgoing_bytes:
        outgoing_bytes.write(coverage)
    _write_manifest(own, feed, bundle, feed_dir, contract)


def _lost_wage_files(bundle: Path, work: Path) -> set[str]:
    lost: set[str] = set()
    path = _table_path(bundle, "wages.v1", "salary_record")
    marks = _last_marks(work, "salary_record")
    for _index, _header, row in _rows(path):
        if next(marks, "0") == "1":
            lost.add(normalise(row.get("file_id", "")))
    return lost


def _rewrite_wage_files(
    own: _Own,
    feed: _Folder,
    bundle: Path,
    feed_dir: Path,
    work: Path,
    lost_files: set[str],
) -> None:
    record_name = _table_path(bundle, "wages.v1", "salary_record").name
    file_name = _table_path(bundle, "wages.v1", "salary_file").name
    counts: dict[str, int] = {}
    totals: dict[str, Decimal] = {}
    record_path = feed_dir / record_name
    for _index, _header, row in _rows(record_path):
        key = normalise(row.get("file_id", ""))
        counts[key] = counts.get(key, 0) + 1
        text = row.get("net_salary", "")
        if text:
            try:
                totals[key] = totals.get(key, Decimal("0")) + Decimal(text)
            except InvalidOperation:
                _refuse("SET_ASIDE_REFUSED")
    handle = _open_nofollow(work / file_name)
    with (
        os.fdopen(handle, "r", encoding="utf-8-sig", newline="") as incoming,
        _new_text(own, feed, file_name, "") as outgoing,
    ):
        reader = csv.reader(incoming, strict=True)
        writer = csv.writer(outgoing)
        header = next(reader, [])
        writer.writerow(header)
        file_at = header.index("file_id")
        count_at = header.index("record_count")
        total_at = header.index("total_salaries")
        for cells in reader:
            written = list(cells)
            key = normalise(written[file_at] if file_at < len(written) else "")
            if key in lost_files:
                written[count_at] = str(counts.get(key, 0))
                total = totals.get(key, Decimal("0"))
                written[total_at] = f"{total:.2f}"
            writer.writerow(written)


def _write_manifest(
    own: _Own, feed: _Folder, bundle: Path, feed_dir: Path, contract: str
) -> None:
    manifest = _read_json(bundle / "feed_manifest.json")
    listed = manifest.get("tables")
    if not isinstance(listed, list):
        _refuse("MANIFEST_INVALID")
    for item in listed:
        if not isinstance(item, dict):
            _refuse("MANIFEST_INVALID")
        name = item.get("name")
        relative = item.get("file")
        if not isinstance(name, str) or not isinstance(relative, str):
            _refuse("MANIFEST_INVALID")
        path = feed_dir / Path(relative).name
        item["file"] = path.name
        item["sha256"] = sha256_file(path)
        item["row_count"] = _row_count(path)
        item["format"] = "csv"
    source_hash = ""
    failed = False
    try:
        source_hash = feed_sha256(bundle, contract)
    except FeedHashRefusal:
        failed = True
    if failed:
        _refuse("FEED_HASH")
    manifest["set_aside_from"] = source_hash
    with _new_text(own, feed, "feed_manifest.json", None) as outgoing:
        outgoing.write(json.dumps(manifest, sort_keys=True, separators=(",", ":")))


def _row_count(path: Path) -> int:
    handle = _open_nofollow(path)
    with os.fdopen(handle, "r", encoding="utf-8-sig", newline="") as incoming:
        reader = csv.reader(incoming, strict=True)
        next(reader, None)
        return sum(1 for _ in reader)


def _report_document(
    bundle: Path,
    feed_dir: Path,
    contract: str,
    stats: dict[str, dict[str, int]],
) -> Json:
    source_hash = ""
    result_hash = ""
    failed = False
    try:
        source_hash = feed_sha256(bundle, contract)
        result_hash = feed_sha256(feed_dir, contract)
    except FeedHashRefusal:
        failed = True
    if failed:
        _refuse("FEED_HASH")
    tables: Json = {}
    for name in CONTRACT_TABLES[contract]:
        body = stats[name]
        tables[name] = {
            "rows_as_they_came": body["rows"],
            "affected": body["affected"],
            "by_fault": {
                "PLACEHOLDER": body["PLACEHOLDER"],
                "ACTIVITY_BOTH_NULL": body["ACTIVITY_BOTH_NULL"],
                "DUPLICATE_PERSON_FILE": body["DUPLICATE_PERSON_FILE"],
                "DUPLICATE_PERSON_MONTH": body["DUPLICATE_PERSON_MONTH"],
            },
            "hanging_only": body["hanging_only"],
            "rows_left": body["rows"] - body["affected"],
        }
    return {
        "as_it_came_sha256": source_hash,
        "feed_sha256": result_hash,
        "as_it_came_digest": _bundle_digest(bundle),
        "feed_digest": _bundle_digest(feed_dir),
        "tables": tables,
    }


def _scrubbed_report(
    bundle: Path,
    feed_dir: Path,
    contract: str,
    stats: dict[str, dict[str, int]],
) -> Json:
    document = _report_document(bundle, feed_dir, contract, stats)
    rendered = json.dumps(document, sort_keys=True, separators=(",", ":"))
    entries = [
        Entry(rule_id="DAT-10", reason="SET_ASIDE", count=0, verdict="pass"),
    ]
    checked = scrub(entries, rendered, ())
    if checked.evidence_class == "suppressed" or checked.verdict == "refuse":
        _refuse("REPORT_VALUE_SUPPRESSED")
    return document


def _read_json(path: Path, word: str = "MANIFEST_INVALID") -> Json:
    loaded: object = None
    failed = False
    payload = _read_bytes(path)
    try:
        loaded = json.loads(payload.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        failed = True
    if failed or not isinstance(loaded, dict):
        raise SetAsideRefusal(word)
    return loaded
