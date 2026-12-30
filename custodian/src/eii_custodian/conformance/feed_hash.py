"""The feed identity of decision 0220 item 4."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.locate import PathRefusal, resolve_inside
from eii_custodian.conformance.readers import sha256_file
from eii_custodian.conformance.release_bind import canonical

__all__ = ["FeedHashRefusal", "VerifiedTable", "feed_sha256", "verified_tables"]


class FeedHashRefusal(Exception):
    """A closed reason only."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def feed_sha256(bundle: Path, contract: str) -> str:
    """Hash every verified table, excluding declarations and physical file names.

    The caller owns the bundle and keeps it unchanged during this call. Errors
    are replaced after their handlers end, so neither cause nor context escapes.
    """
    tables = _checked_tables(bundle, contract)
    tables.sort(key=lambda item: item["name"])
    return hashlib.sha256(canonical(tables).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class VerifiedTable:
    """Private locations and declarations; the caller keeps the bundle unchanged."""

    name: str
    path: Path
    row_count: object


def verified_tables(bundle: Path, contract: str) -> tuple[VerifiedTable, ...]:
    """Use the feed-identity proof, additionally refusing links for measurement."""
    details: list[VerifiedTable] = []
    _checked_tables(bundle, contract, details)
    return tuple(details)


def _checked_tables(
    bundle: Path, contract: str, details: list[VerifiedTable] | None = None
) -> list[dict[str, str]]:
    reason: str | None = None
    tables: list[dict[str, str]] = []
    try:
        tables = _verified_tables(bundle, contract, details)
    except (FeedHashRefusal, PathRefusal) as error:
        reason = error.reason
    except OSError:
        reason = "MISSING_FILE"
    except (ValueError, RuntimeError):
        reason = "MANIFEST_INVALID"
    if reason is not None:
        raise FeedHashRefusal(reason)
    return tables


def _no_links(path: Path) -> None:
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise FeedHashRefusal("LINK")


def _manifest(bundle: Path) -> dict[str, object]:
    path = resolve_inside(bundle, "feed_manifest.json")
    if not path.is_file():
        raise FeedHashRefusal("MISSING_FILE")
    loaded: object = None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, RecursionError):
        loaded = None
    if not isinstance(loaded, dict):
        raise FeedHashRefusal("MANIFEST_INVALID")
    return loaded


def _verified_tables(
    bundle: Path, contract: str, details: list[VerifiedTable] | None = None
) -> list[dict[str, str]]:
    if contract not in CONTRACT_TABLES:
        raise FeedHashRefusal("UNKNOWN_CONTRACT")
    if details is not None:
        _no_links(bundle / "feed_manifest.json")
    document = _manifest(bundle)
    if document.get("contract") != contract:
        raise FeedHashRefusal("CONTRACT_MISMATCH")
    listed = document.get("tables")
    if not isinstance(listed, list):
        raise FeedHashRefusal("MANIFEST_INVALID")
    entries: dict[str, tuple[Path, str, object]] = {}
    files: set[tuple[int, int]] = set()
    for item in listed:
        if not isinstance(item, dict):
            raise FeedHashRefusal("MANIFEST_INVALID")
        name, relative, declared = (item.get(key) for key in ("name", "file", "sha256"))
        if not isinstance(name, str):
            raise FeedHashRefusal("MANIFEST_INVALID")
        if name not in CONTRACT_TABLES[contract] or name in entries:
            raise FeedHashRefusal("EXTRA_FILE")
        if (
            not isinstance(relative, str)
            or not relative
            or "\x00" in relative
            or not isinstance(declared, str)
        ):
            raise FeedHashRefusal("MANIFEST_INVALID")
        path = resolve_inside(bundle, relative)
        if details is not None:
            _no_links(bundle / relative)
        if not path.is_file():
            raise FeedHashRefusal("MISSING_FILE")
        info = path.stat()
        identity = (info.st_dev, info.st_ino)
        if identity in files:
            raise FeedHashRefusal("MANIFEST_INVALID")
        entries[name] = (path, declared, item.get("row_count"))
        files.add(identity)
    if set(entries) != set(CONTRACT_TABLES[contract]):
        raise FeedHashRefusal("MISSING_FILE")
    verified: list[dict[str, str]] = []
    for name, (path, declared, row_count) in entries.items():
        actual = sha256_file(path)
        if actual != declared:
            raise FeedHashRefusal("HASH_MISMATCH")
        verified.append({"name": name, "sha256": actual})
        if details is not None:
            details.append(VerifiedTable(name, path, row_count))
    return verified
