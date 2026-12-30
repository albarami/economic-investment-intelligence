"""Publish a checked swap with its adapter manifest last.

Rollback covers exceptions, including KeyboardInterrupt. An external kill
can leave a private folder or partially published files behind.
A failed removal answers with IO_FAILURE in place of whatever was caught,
a feed refusal and an interrupt too. Every OSError of any stage becomes
that word. The destination folders are taken as belonging to this one
writer while it runs.
"""

import os
import stat
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.linkage import publish
from eii_custodian.linkage.refusals import LinkageRefusal, raise_closed
from eii_custodian.worldgen.adapters.feed_binding import DECLARATION_FILES

Owned = dict[Path, os.stat_result]


def _directory(path: Path, owned: Owned) -> None:
    """Track even missing ancestors, never an existing directory."""
    if path.is_dir(follow_symlinks=False):
        return
    if not path.parent.is_dir():
        _directory(path.parent, owned)
    path.mkdir(mode=stat.S_IRWXU)
    owned[path] = path.lstat()


def _rollback(owned: Owned) -> bool:
    """Walk back to the roots. Leave replacements and new neighbours alone."""
    failed = False
    for path, identity in reversed(owned.items()):
        try:
            if not os.path.samestat(path.lstat(), identity):
                continue
            if stat.S_ISDIR(identity.st_mode):
                if not any(path.iterdir()):
                    path.rmdir()
            else:
                path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            failed = True
    return failed


def unwritable(value: object) -> bool:
    """A text that UTF-8 cannot write, such as a lone surrogate."""
    if not isinstance(value, str):
        return False
    rejected = False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        rejected = True
    return rejected


def _foreign_beside(folder: Path, allowed: frozenset[str]) -> bool:
    """Whether an existing folder holds a name outside the closed list."""
    if not folder.is_dir():
        return False
    return any(entry.name not in allowed for entry in folder.iterdir())


def _publish(output: Path, links: Path, contract: str, owned: Owned) -> None:
    """Only contract names can cross. The linker also requires a fresh folder."""
    bundle = output.parent / "bundle"
    tables = (f"{name}.csv" for name in CONTRACT_TABLES[contract])
    names = (*tables, *DECLARATION_FILES)
    allowed_bundle = frozenset(names)
    allowed_output = frozenset((output.name, "bundle", "adapter_manifest.json"))
    if (
        bundle.is_symlink()  # refused before anything behind it is looked at
        or _foreign_beside(bundle, allowed_bundle)
        or _foreign_beside(output.parent, allowed_output)
    ):
        raise_closed("OUTPUT_NOT_EMPTY")
    _directory(bundle, owned)
    planned = [
        *((output / "bundle" / name, bundle / name) for name in names),
        *((links / name, links.parent / name) for name in publish.OUTPUT_NAMES),
        (output / "adapter_manifest.json", output.parent / "adapter_manifest.json"),
    ]
    if any(
        entry.name not in (links.name, *publish.OUTPUT_NAMES)
        for entry in links.parent.iterdir()
    ):
        raise_closed("OUTPUT_NOT_EMPTY")
    for source, destination in planned:
        # A signal can arrive between the successful link and its return.
        # Record the source inode first, then roll back only that inode.
        owned[destination] = source.stat()
        try:
            publish.place_staged(source, destination)
        except LinkageRefusal as refusal:
            # Even a link to this same source may belong to another writer.
            if refusal.reason == "OUTPUT_NOT_EMPTY":
                del owned[destination]
            raise


def staged_output[T](
    output_dir: Path,
    link_output: Path,
    contract: str,
    build: Callable[[Path, Path], T],
) -> T:
    """Run every stage privately on its destination filesystem before placing."""
    owned: Owned = {}
    try:
        _directory(output_dir, owned)
        _directory(link_output, owned)
        with (
            TemporaryDirectory(dir=output_dir) as folder,
            TemporaryDirectory(dir=link_output) as linked,
        ):
            output, links = Path(folder), Path(linked)
            result = build(output, links)
            _publish(output, links, contract, owned)
        return result
    except BaseException as error:
        caught = error
    if _rollback(owned):
        raise_closed("IO_FAILURE")
    if isinstance(caught, FileExistsError):
        raise_closed("OUTPUT_NOT_EMPTY")
    if isinstance(caught, OSError):
        raise_closed("IO_FAILURE")
    raise caught
