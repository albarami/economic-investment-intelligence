"""Shared git-root check for the places proof helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path


class RootError(Exception):
    """The start path is not the top of its own checkout."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def repository_root(start: Path) -> Path:
    """Return ``start`` when it is the git top level.

    Args:
        start: Directory that should contain ``.git``.

    Returns:
        The same directory when ``git rev-parse --show-toplevel`` agrees.

    Raises:
        RootError: The checkout is missing or this directory is not its top.
    """
    if not (start / ".git").exists():
        raise RootError("git_failed")
    try:
        result = subprocess.run(
            ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, UnicodeError, subprocess.CalledProcessError) as exc:
        raise RootError("git_failed") from exc
    if Path(result.stdout.strip()).resolve() != start.resolve():
        raise RootError("git_failed")
    return start
