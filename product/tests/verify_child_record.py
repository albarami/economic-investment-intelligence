"""Record each ``--verify-runtime`` child before refusal translation.

The traced test child installs this wrapper. It writes one JSON file under
the test temporary folder as each child ends, then returns the result or
re-raises the same exception.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

RECORD_FILENAME = "verify_child_record.json"
VERIFY_FLAG = "--verify-runtime"
REASON_OK = "verify_child_ok"
REASON_EXIT_NONZERO = "verify_child_exit_nonzero"
REASON_TIMEOUT = "verify_child_timeout"
REASON_OSERROR = "verify_child_oserror"
REASON_NOT_SEEN = "verify_child_not_seen"
REASON_ALL_OK = "verify_child_all_ok"
CHILD_KEYS = (
    "reason",
    "exit_code",
    "exception_class",
    "errno",
    "elapsed_s",
    "stdout",
    "stderr",
)
_NON_OK_REASONS = frozenset({REASON_EXIT_NONZERO, REASON_TIMEOUT, REASON_OSERROR})


def install(record_path: Path) -> None:
    """Wrap ``subprocess.run`` and record each verify child as it ends."""
    real = subprocess.run
    path = Path(record_path)

    def wrapped(*rest: Any, **kwargs: Any) -> Any:
        command = rest[0] if rest else kwargs.get("args")
        if not _includes_verify_runtime(command):
            return real(*rest, **kwargs)
        return _run_recorded(real, path, *rest, **kwargs)

    subprocess.run = wrapped


def summary_reason(record_path: Path) -> str:
    """Return the closed failure summary for a record file."""
    children = _read_children(record_path)
    if not children:
        return REASON_NOT_SEEN
    for child in children:
        if not isinstance(child, dict):
            return REASON_NOT_SEEN
        reason = child.get("reason")
        if reason == REASON_OK:
            continue
        if isinstance(reason, str) and reason in _NON_OK_REASONS:
            return reason
        return REASON_NOT_SEEN
    return REASON_ALL_OK


def whole_text(record_path: Path) -> str:
    """Return the record file text, or an empty child list when it is absent."""
    if not record_path.is_file():
        return json.dumps({"children": []}, indent=2) + "\n"
    return record_path.read_text(encoding="utf-8")


def emit_failure(record_path: Path) -> str:
    """Print the whole record, write it beside the file, and return a short message."""
    text = whole_text(record_path)
    sys.stdout.write(text)
    sys.stdout.flush()
    record_path.with_name(record_path.name + ".beside").write_text(
        text, encoding="utf-8"
    )
    return f"{record_path} {summary_reason(record_path)}"


def _includes_verify_runtime(command: object) -> bool:
    if isinstance(command, (list, tuple)):
        return any(item == VERIFY_FLAG for item in command)
    return False


def _run_recorded(real: Any, record_path: Path, /, *rest: Any, **kwargs: Any) -> Any:
    start = time.monotonic()
    try:
        result = real(*rest, **kwargs)
    except subprocess.TimeoutExpired as error:
        elapsed_s = time.monotonic() - start
        _store(record_path, _record_timeout(error, elapsed_s))
        raise
    except OSError as error:
        elapsed_s = time.monotonic() - start
        _store(record_path, _record_oserror(error, elapsed_s))
        raise
    elapsed_s = time.monotonic() - start
    if getattr(result, "returncode", None) != 0:
        entry = _record_exit_nonzero(result, elapsed_s)
    else:
        entry = _record_ok(result, elapsed_s)
    _store(record_path, entry)
    return result


def _record_timeout(
    error: subprocess.TimeoutExpired, elapsed_s: float
) -> dict[str, object] | None:
    return _child_record(
        reason=REASON_TIMEOUT,
        exit_code=None,
        exception_class=type(error).__name__,
        errno_value=None,
        elapsed_s=elapsed_s,
        stdout=error.stdout,
        stderr=error.stderr,
    )


def _record_oserror(error: OSError, elapsed_s: float) -> dict[str, object] | None:
    errno_value = error.errno if isinstance(error.errno, int) else None
    return _child_record(
        reason=REASON_OSERROR,
        exit_code=None,
        exception_class=type(error).__name__,
        errno_value=errno_value,
        elapsed_s=elapsed_s,
        stdout=None,
        stderr=None,
    )


def _record_exit_nonzero(result: Any, elapsed_s: float) -> dict[str, object] | None:
    return _child_record(
        reason=REASON_EXIT_NONZERO,
        exit_code=getattr(result, "returncode", None),
        exception_class=None,
        errno_value=None,
        elapsed_s=elapsed_s,
        stdout=getattr(result, "stdout", None),
        stderr=getattr(result, "stderr", None),
    )


def _record_ok(result: Any, elapsed_s: float) -> dict[str, object] | None:
    return _child_record(
        reason=REASON_OK,
        exit_code=getattr(result, "returncode", None),
        exception_class=None,
        errno_value=None,
        elapsed_s=elapsed_s,
        stdout=getattr(result, "stdout", None),
        stderr=getattr(result, "stderr", None),
    )


def _child_record(
    *,
    reason: str,
    exit_code: object,
    exception_class: str | None,
    errno_value: int | None,
    elapsed_s: float,
    stdout: object,
    stderr: object,
) -> dict[str, object]:
    return {
        "reason": reason,
        "exit_code": exit_code,
        "exception_class": exception_class,
        "errno": errno_value,
        "elapsed_s": elapsed_s,
        "stdout": _text(stdout),
        "stderr": _text(stderr),
    }


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return ""


def _store(record_path: Path, entry: dict[str, object] | None) -> None:
    if entry is not None:
        _append(record_path, entry)


def _append(path: Path, entry: dict[str, object]) -> None:
    child = {key: entry[key] for key in CHILD_KEYS}
    children = _load_children(path)
    children.append(child)
    _write_document(path, children)


def _load_children(path: Path) -> list[dict[str, object]]:
    if not path.is_file():
        return []
    value = json.loads(path.read_text(encoding="utf-8"))
    children = value["children"]
    if not isinstance(children, list):
        raise ValueError("verify_child_record_invalid")
    loaded: list[dict[str, object]] = []
    for child in children:
        if not isinstance(child, dict):
            raise ValueError("verify_child_record_invalid")
        loaded.append({key: child[key] for key in CHILD_KEYS})
    return loaded


def _write_document(path: Path, children: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name("." + path.name + ".tmp")
    payload = json.dumps({"children": children}, indent=2, allow_nan=False) + "\n"
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


def _read_children(record_path: Path) -> list[object] | None:
    if not record_path.is_file():
        return None
    try:
        value = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(value, dict):
        return None
    children = value.get("children")
    if not isinstance(children, list):
        return None
    return children
