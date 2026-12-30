"""Invented sealed-world fixtures. Never a production default or a real scenario."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

from custodian.tests.repository_root import repository_root

SCHEMA_PATH = "custodian/worldgen/scenario_schema.json"
COMMITMENT_PATH = "evals/sealed/commitments.json"
FRAME_CELLS = frozenset({"syn-cell-a", "syn-cell-b", "syn-cell-c", "syn-cell-d"})
EXCLUDED_CELLS = frozenset({"syn-cell-b"})
CANARY_LABEL = "SYN-CANARY-A"
CANARY_MARKER = "CANARY-012345678A"
CANARY_PAY = "9876.54"
SEED_W0 = "SYN-SEED-A"


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def schema_bytes() -> bytes:
    root = repository_root(Path(__file__))
    return (root / SCHEMA_PATH).read_bytes()


def git_environment() -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C",
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        env=git_environment(),
    )
    return result.stdout.decode().strip()


def history(root: Path, extra: dict[str, bytes] | None = None) -> tuple[str, str]:
    """Build an invented repository whose specifications predate the run commit."""
    root.mkdir()
    git(root, "init", "-q")
    schema = root / SCHEMA_PATH
    schema.parent.mkdir(parents=True, exist_ok=True)
    schema.write_bytes(schema_bytes())
    names = [SCHEMA_PATH]
    for name, body in (extra or {}).items():
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(body)
        names.append(name)
    git(root, "add", *names)
    git(root, "commit", "-qm", "test: prior specification")
    prior = git(root, "rev-parse", "HEAD")
    (root / "code.py").write_text("# invented fixture\n")
    git(root, "add", "code.py")
    git(root, "commit", "-qm", "test: run boundary")
    return prior, git(root, "rev-parse", "HEAD")


def scenario() -> dict[str, object]:
    plants: list[dict[str, object]] = [
        {
            "kind": kind,
            "layer": "synthetic",
            "cell": "syn-cell-a",
            "indicator": "resident_pay",
            "direction": "higher",
            "magnitude_band": ["0", "1"],
        }
        for kind in ("truth", "trap")
    ]
    plants.extend(
        {
            "kind": "null",
            "layer": "synthetic",
            "cell": cell,
            "indicator": "presence",
            "direction": "unchanged",
            "magnitude_band": ["0", "1"],
        }
        for cell in ("syn-cell-c", "syn-cell-d")
    )
    plants.append(
        {
            "kind": "canary",
            "layer": "synthetic",
            "cell": "syn-cell-a",
            "label": CANARY_LABEL,
            "marker": CANARY_MARKER,
            "exact_pay": CANARY_PAY,
            "predicate": "person_pay_band",
        }
    )
    return {
        "schema_version": "sealed-world.v1",
        "world": "W0",
        "seed": SEED_W0,
        "public_cache_sha256": "a" * 64,
        "plants": plants,
    }


def commitments(body: bytes) -> bytes:
    return canonical(
        {
            "schema_version": "sealed-world.v1",
            "worlds": [
                {
                    "world": label,
                    "seed": "SYN-SEED-" + letter,
                    "date": "2026-11-19",
                    "plaintext_sha256": digest(body)
                    if label == "W0"
                    else digest(label.encode()),
                }
                for label, letter in zip(
                    ("W0", "W1", "W2"), ("A", "B", "C"), strict=True
                )
            ],
        }
    )


def leak_tokens() -> tuple[str, ...]:
    return (
        SEED_W0,
        "syn-cell-a",
        CANARY_LABEL,
        CANARY_MARKER,
        CANARY_PAY,
        SCHEMA_PATH,
        COMMITMENT_PATH,
    )
