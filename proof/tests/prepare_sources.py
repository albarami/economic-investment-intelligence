"""Snapshot code before pytest; ordinary fixtures never read tracked sources.

Run ``uv run --locked python proof/tests/prepare_sources.py`` immediately
before each proof pytest command, including plants. This copies code only,
never the registry, review inputs, data or an existing environment.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    destination = root / ".overnight/tmp/proof-fixture-source"
    if destination.exists():
        shutil.rmtree(destination)
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files", "custodian/src", "core/src"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    for rel in tracked:
        target = destination / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, target)
    for source in (root / "proof").iterdir():
        if source.suffix in {".py", ".sh"}:
            target = destination / "proof" / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


if __name__ == "__main__":
    main()
