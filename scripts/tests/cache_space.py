"""Free-space check before a clean-environment uv cache copy."""

from __future__ import annotations

import os
import shutil as shutil
import stat
from pathlib import Path

# Directories, metadata, files the copy writes, and a link that falls back to a copy.
SPACE_MARGIN_BYTES: int = 1024**3


class InsufficientSpace(AssertionError):
    """The target folder does not have the free bytes the cache copy needs."""


def copy_need(source: Path, target_device: int) -> int:
    """Return the bytes a cache seed would write, plus the margin.

    Regular files are measured without following symbolic links. A file on
    ``target_device`` is linked rather than copied and adds nothing. Every
    other file counts once, by its device and inode.
    """
    seen: set[tuple[int, int]] = set()
    total = 0
    for dirpath, _dirnames, filenames in os.walk(source, followlinks=False):
        for name in filenames:
            info = os.lstat(os.path.join(dirpath, name))
            if not stat.S_ISREG(info.st_mode):
                continue
            if info.st_dev == target_device:
                continue
            identity = (info.st_dev, info.st_ino)
            if identity in seen:
                continue
            seen.add(identity)
            total += info.st_size
    return total + SPACE_MARGIN_BYTES


def _folder_measured(target: Path) -> Path:
    """Return ``target`` or its nearest existing parent folder."""
    folder = target
    while not folder.exists():
        parent = folder.parent
        if parent == folder:
            break
        folder = parent
    return folder


def require_space(source: Path, target: Path) -> None:
    """Raise when the measured folder has fewer free bytes than the copy needs.

    Free bytes come from ``shutil.disk_usage`` of ``target``, or of its nearest
    existing parent when ``target`` does not exist yet.
    """
    folder = _folder_measured(target)
    free = shutil.disk_usage(folder).free
    need = copy_need(source, os.stat(folder).st_dev)
    if free < need:
        raise InsufficientSpace(
            f"insufficient_space: need {need} bytes, free {free} bytes in {folder}"
        )
