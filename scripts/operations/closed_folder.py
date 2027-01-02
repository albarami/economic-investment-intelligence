"""A private folder of one build, held open from its making to its end.

WHO CAN WRITE THERE, and what this module does about each of them:

* Another user cannot: the folder belongs to this user, and nobody else has a
  right on it. Both are asked of the opened folder before anything is put in, and
  of a vault again before it gets the name of a world. No folder above it lets
  another user exchange a name: each belongs to this user or to root, and one that
  others may write in has the sticky bit.
* The two sandboxed steps cannot reach it. They get the one thing inside it as a
  mount, and no name above that mount.
* A second build does not start. One lock covers a whole build: it is taken before
  anybody looks for leftovers and before a folder is made.
* Another program of the SAME user is not kept out by any right of Linux. It could
  as well read the scenario where its owner keeps it, or stop this process. It is
  inside the custodian plane, and document 06, section 2, says: "Out of scope: an
  attacker inside the custodian plane, and attacks on availability." NOTHING IS
  PROMISED AGAINST IT. The comparisons below notice some exchanges and then end
  with a word. Between a comparison and the next step they notice none, and a thing
  that such a program put there in that moment can be emptied, removed or published.

Before a name is removed or published, it is moved to a name of its own and then
compared with the held descriptor. No move ever takes the place of something else.
Gone means that the kernel counts no name any more.
"""

from __future__ import annotations

import contextlib
import ctypes
import fcntl
import os
import re
import secrets
import stat
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from operations.common import Refusal

FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
NEW_FILE = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
LOOK_ONLY = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC
OTHERS_WRITE = stat.S_IWGRP | stat.S_IWOTH
OWNER_ONLY = 0o700
RENAME_NOREPLACE = 1
# What the kernel says of a file system in memory (TMPFS_MAGIC), and the room for its
# whole answer. The kind stands first in it.
IN_MEMORY = 0x01021994
ANSWER = ctypes.c_long * 64
NOT_MADE = "private_folder_failed"
NOT_PUBLISHED = "world_not_published"
FOREIGN = "world_name_holds_another"
LEFTOVER = "scenario_leftover"
# The names that this module gives: a folder, and a thing that was set aside.
FOLDER_TOKEN = r"[0-9a-f]{16}"
ASIDE = r"(\.[0-9a-f]{32})*"

_LIBC = ctypes.CDLL(None, use_errno=True)


def lies_in_memory(handle: int) -> bool:
    """The kernel says that this opened thing lies on a file system in memory.

    The number of a device does not say that: two files on one disk share it.
    """
    answer = ANSWER()
    return _LIBC.fstatfs(handle, ctypes.byref(answer)) == 0 and answer[0] == IN_MEMORY


def move(source: int, name: str, goal: int, new: str) -> None:
    """Give an entry another name, and never take the place of something else."""
    given = (source, os.fsencode(name), goal, os.fsencode(new), RENAME_NOREPLACE)
    if _LIBC.renameat2(*given):
        raise OSError(ctypes.get_errno(), "renameat2")


def same(handle: int, folder: int, name: str) -> bool:
    """This name below the held folder is the very thing that is held open."""
    try:
        there = os.stat(name, dir_fd=folder, follow_symlinks=False)
        return os.path.samestat(there, os.fstat(handle))
    except OSError:
        return False


def set_aside(handle: int, folder: int, name: str) -> str | None:
    """Move our own entry to a name that nobody knows, and say that name.

    Something else that stood at the name is not touched, and the name is given back
    to it when that works.
    """
    try:
        aside = f"{name}.{secrets.token_hex(16)}"
        move(folder, name, folder, aside)
    except (OSError, NotImplementedError):  # the second: no source of randomness
        return None
    if same(handle, folder, aside):
        return aside
    with contextlib.suppress(OSError):
        move(folder, aside, folder, name)
    return None


def remove(handle: int, folder: int, name: str) -> bool:
    """Take our own file or empty folder away. Say whether no name is left.

    One that cannot be removed, as a folder that holds something, is given its name
    back when that works.
    """
    aside = set_aside(handle, folder, name)
    try:
        if aside is not None:
            is_folder = stat.S_ISDIR(os.fstat(handle).st_mode)
            (os.rmdir if is_folder else os.unlink)(aside, dir_fd=folder)
        return os.fstat(handle).st_nlink == 0
    except OSError:
        if aside is not None:
            with contextlib.suppress(OSError):
                move(folder, aside, folder, name)
        return False


def close_each(*handles: int) -> bool:
    """Close every one of them, also behind one that fails."""
    done = True
    for handle in handles:
        if handle >= 0:
            try:
                os.close(handle)
            except OSError:
                done = False
    return done


def _open_folder(name: str, folder: int) -> int:
    import world_inputs

    return world_inputs._hold_apart(os.open(name, FOLDER, dir_fd=folder))


def _only_ours(handle: int) -> bool:
    """The opened folder belongs to this user, and nobody else has a right on it."""
    info = os.fstat(handle)
    return info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == OWNER_ONLY


def _names_hold(folder: int) -> bool:
    """No other user can exchange a name in this folder or in one above it.

    The rule of ``eii_custodian.conformance.set_aside`` for a place of ours.
    """
    root = os.stat("/")
    held = os.open(".", LOOK_ONLY, dir_fd=folder)
    try:
        while True:
            info = os.fstat(held)
            shared = info.st_mode & OTHERS_WRITE and not info.st_mode & stat.S_ISVTX
            if info.st_uid not in (os.getuid(), 0) or shared:
                return False
            if os.path.samestat(info, root):
                return True
            below, held = held, -1
            try:
                held = os.open("..", LOOK_ONLY, dir_fd=below)
            finally:
                os.close(below)
    finally:
        if held >= 0:
            os.close(held)


def _new_folder(name: str, folder: int) -> int:
    """Open the folder that was just made. Another one is closed and not touched."""
    handle = _open_folder(name, folder)
    ours = False
    try:
        ours = _only_ours(handle) and not os.listdir(handle)
    finally:
        if not ours:
            close_each(handle)
    if not ours:
        raise Refusal(NOT_MADE, 1)
    return handle


@dataclass
class Closed:
    """One closed folder with one thing in it: a file, or a folder to be filled."""

    parent: Path
    name: str
    inside: str
    above: int = -1
    held: int = -1
    inner: int = -1
    made: bool = False
    kept: bool = False

    @property
    def path(self) -> Path:
        """Where the one thing inside stands, for a program that needs a path."""
        return self.parent / self.name / self.inside

    def make(self, *, file: bool) -> None:
        import world_inputs

        opened = os.open(self.parent, FOLDER)
        self.above = world_inputs._hold_apart(opened)
        if not _names_hold(self.above):
            raise Refusal(NOT_MADE, 1)
        os.mkdir(self.name, OWNER_ONLY, dir_fd=self.above)
        self.made = True
        self.held = _new_folder(self.name, self.above)
        if file:
            opened = os.open(self.inside, NEW_FILE, 0o400, dir_fd=self.held)
            self.inner = world_inputs._hold_apart(opened)
        else:
            os.mkdir(self.inside, OWNER_ONLY, dir_fd=self.held)
            self.inner = _new_folder(self.inside, self.held)

    def publish(self, target: str) -> None:
        """Give the very folder that was filled a name beside the closed one.

        A step can open its folder to others. Inside the closed folder that shows
        nobody anything; outside it would, so such a vault is no world.
        """
        ours = False
        with contextlib.suppress(OSError):
            ours = _only_ours(self.inner)
        aside = set_aside(self.inner, self.held, self.inside) if ours else None
        if aside is None:
            raise Refusal(NOT_PUBLISHED, 1)
        self.inside = aside
        try:
            move(self.held, aside, self.above, target)
        except FileExistsError:
            raise Refusal("world_already_built", 1) from None
        except OSError:
            raise Refusal(NOT_PUBLISHED, 1) from None
        if same(self.inner, self.above, target):
            self.kept = True
            return
        try:
            move(self.above, target, self.held, self.inside)
        except OSError:
            raise Refusal(FOREIGN, 1) from None
        raise Refusal(NOT_PUBLISHED, 1)

    def _empty(self) -> None:
        """Empty what is inside where it is now, whatever stands at its name."""
        import world_inputs

        if stat.S_ISDIR(os.fstat(self.inner).st_mode):
            world_inputs._wipe_opened(self.inner)
        else:
            os.ftruncate(self.inner, 0)

    def end(self) -> tuple[bool, bool]:
        """Empty, remove and close. Say whether all is gone, and whether all closed.

        A folder that was not opened, or is another one, is not touched: it stays. After
        a publication the closed folder may stay when it holds nothing. That is the
        one failure without a word; a close that failed has one then too.
        """
        gone = self.held >= 0 or not self.made
        try:
            if self.inner >= 0 and not self.kept:
                try:
                    self._empty()
                except Exception:  # a folder of another shape than any step leaves
                    gone = False
                gone = remove(self.inner, self.held, self.inside) and gone
            if self.held >= 0 and not remove(self.held, self.above, self.name):
                gone = self.kept and not os.listdir(self.held) and gone
        except OSError:
            gone = False
        finally:
            closed = close_each(self.inner, self.held, self.above)
        return gone, closed


@contextlib.contextmanager
def closed_folder(
    parent: Path, prefix: str, inside: str, left: Callable[[object], str], *, file: bool
) -> Iterator[Closed]:
    """A closed folder that is gone afterwards, or whose stay has a word.

    ``left`` gives that word. It is told what was on its way out, so that the word
    of an inner folder that stayed is not lost. A close that failed, with all of it
    gone, takes no word from a refusal: it has the word only when nothing else does.
    """
    try:
        own = Closed(parent, prefix + secrets.token_hex(8), inside)
    except (OSError, NotImplementedError):
        raise Refusal(NOT_MADE, 1) from None
    whole = False
    try:
        try:
            own.make(file=file)
        except OSError:
            raise Refusal(NOT_MADE, 1) from None
        yield own
        whole = True
    finally:
        # Not an error that the caller of all this was handling already.
        before = None if whole else sys.exception()
        gone, closed = own.end()
        if not gone or (whole and not closed):
            raise Refusal(left(before), 1) from None


@contextlib.contextmanager
def build_lock(folder: Path) -> Iterator[int]:
    """One build at a time below this folder. It gives the folder, held open."""
    import world_inputs

    try:
        held = world_inputs._hold_apart(os.open(folder, FOLDER))
    except OSError:
        raise Refusal(LEFTOVER, 1) from None
    whole = False
    try:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refusal("world_build_running", 1) from None
        except OSError:
            raise Refusal(NOT_MADE, 1) from None
        yield held
        whole = True
    finally:
        # A refusal that is on its way keeps its own word.
        if not close_each(held) and whole:
            raise Refusal(NOT_MADE, 1)


def _take_leftover(above: int, name: str, inside: str, file: bool) -> bool:
    """Remove one folder of a killed build. Say whether it is gone."""
    import world_inputs

    gone = False
    held = inner = -1
    try:
        held = _open_folder(name, above)
        if not _only_ours(held):
            return False
        names = os.listdir(held)
        if names:
            (only, *others) = names
            if others or not re.fullmatch(re.escape(inside) + ASIDE, only):
                return False
            inner = os.open(only, LOOK_ONLY, dir_fd=held)
            info = os.fstat(inner)
            kind = stat.S_ISREG if file else stat.S_ISDIR
            if not kind(info.st_mode) or info.st_uid != os.getuid():
                return False
            if file and info.st_nlink != 1:
                return False
            if not file:
                # A step may have taken the rights off its own folder.
                os.chmod(f"/proc/self/fd/{inner}", OWNER_ONLY)
                looked, inner = inner, -1
                try:
                    inner = os.open(".", FOLDER, dir_fd=looked)
                finally:
                    os.close(looked)
                world_inputs._wipe_opened(inner)
            if not remove(inner, held, only):
                return False
        gone = remove(held, above, name)
    except OSError:
        gone = False
    finally:
        closed = close_each(inner, held)
    return gone and closed


def remove_leftovers(above: int, prefix: str, inside: str, *, file: bool) -> None:
    """Take away what a killed build left, or refuse. The build lock is held.

    Only a folder with exactly a name that this module gives is looked at. It holds
    our one thing and nothing else: a plain file of this user with one name, or the
    folder of this user that a step filled, which is emptied. All
    else with our prefix stays as it is, and the build is refused. A file that another
    program of this user put there, with all of this, cannot be told from ours.
    """
    form = re.escape(prefix) + FOLDER_TOKEN + ASIDE
    gone = True
    try:
        for name in sorted(os.listdir(above)):
            if name.startswith(prefix):
                ours = re.fullmatch(form, name) is not None
                gone = ours and _take_leftover(above, name, inside, file) and gone
    except OSError:
        gone = False
    if not gone:
        raise Refusal(LEFTOVER, 1)
