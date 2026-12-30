"""Closed errors and deterministic encodings for S4-T05 admission records."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, NoReturn

from eii_custodian.worldgen.employment.inputs import WorldRefusal

REFUSALS = frozenset(
    {
        "WORLD_INPUT",
        "RECORD_SHAPE",
        "RECORD_DIGEST",
        "RECORD_COMMIT",
        "RECORD_SEED",
        "RECORD_SCALE",
        "RECORD_BINDING",
        "RECORD_PLACE",
        "RECORD_COMMAND",
        "RECORD_PLACE_TWICE",
        "RECORD_IDENTITY",
        "RECORD_OPENED_EXTRA",
        "RECORD_OPENED_MISSING",
        "RECORD_OPENED_CHANGED",
        "WORLD_NAME_INVENTORY",
        "SPEC_HISTORY",
        "SPEC_NOT_BEFORE_RUN",
        "SPEC_CHANGED",
        "SCENARIO_SHAPE",
        "SCENARIO_COMMITMENT",
        "SCENARIO_CACHE",
        "SCENARIO_EXCLUDED_CELL",
        "SCENARIO_EGRESS",
    }
)


class SealedWorldError(WorldRefusal):
    """No input, name, path, label, marker or private value enters an error."""

    def __init__(self, code: str = "WORLD_INPUT") -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "WORLD_INPUT"
        )


def error_code(error: SealedWorldError, fallback: str) -> str:
    """Retain only a valid closed code, even from a damaged input exception."""
    try:
        arguments = error.args
        if type(arguments) is tuple and len(arguments) == 1:
            code = arguments[0]
            if type(code) is str and code in REFUSALS:
                return code
    except Exception:
        pass
    return fallback


def refuse(code: str = "WORLD_INPUT") -> NoReturn:
    """Raise a closed refusal whose cause and context hold no caller value."""
    error = SealedWorldError(code)
    error.__cause__ = None
    error.__context__ = None
    error.__suppress_context__ = True
    raise error


def canonical(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def valid_hash(value: object) -> bool:
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def relative_path(value: str) -> PurePosixPath:
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or path.as_posix() != value
        or any(part in {".", ".."} for part in path.parts)
        or ":" in value
        or "\\" in value
        or "\n" in value
        or "\r" in value
        or any(part in {".env", ".private", ".git"} for part in path.parts)
        or path.parts[0] == "data"
    ):
        refuse()
    return path


def json_object(body: bytes, code: str) -> dict[str, Any]:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                refuse(code)
            result[key] = value
        return result

    code = code if type(code) is str and code in REFUSALS else "WORLD_INPUT"
    parsed: object = None
    failed = False
    try:
        parsed = json.loads(body, object_pairs_hook=pairs)
    except SealedWorldError:
        failed = True
    except Exception:
        failed = True
    if failed or type(parsed) is not dict:
        refuse(code)
    return parsed


def write_new_file(destination: Path, body: bytes) -> None:
    """Create a report once, without following a destination symlink."""
    failed = False
    try:
        if any(parent.is_symlink() for parent in (destination, *destination.parents)):
            refuse()
        with destination.open("xb") as output:
            output.write(body)
    except SealedWorldError:
        failed = True
    except OSError:
        failed = True
    if failed:
        refuse()
