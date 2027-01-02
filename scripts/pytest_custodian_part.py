"""Partition a suite's tests by a committed table or by SHA-256 of the module path."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest

PART_COUNTS = {"custodian": 10, "product": 8, "guards": 3}
TABLE_NAME = "custodian_part_table.json"
GUARDS_TABLE_NAME = "guards_part_table.json"
PRODUCT_TABLE_NAME = "product_part_table.json"
_TABLE_KEYS = frozenset({"format", "parts", "inputs", "modules"})
_INPUT_KEYS = frozenset({"name", "sha256"})
_TABLES = {
    "custodian": (TABLE_NAME, ("custodian", "tests"), "custodian/tests/"),
    "guards": (GUARDS_TABLE_NAME, ("scripts", "tests"), "scripts/tests/"),
    "product": (PRODUCT_TABLE_NAME, ("product", "tests"), "product/tests/"),
}


def pytest_addoption(parser: pytest.Parser) -> None:
    """An omitted option leaves the whole collection unchanged."""
    for suite, count in PART_COUNTS.items():
        help_text = (
            f"select {suite} part 1 to {count} by the committed module table, "
            "or by SHA-256 of the module path when the table lacks it"
        )
        parser.addoption(
            f"--{suite}-part",
            choices=tuple(str(part) for part in range(1, count + 1)),
            default=None,
            help=help_text,
        )


def module_part(path: str, count: int = PART_COUNTS["custodian"]) -> int:
    """Return the one-based part of a repository-relative POSIX module path."""
    digest = hashlib.sha256(path.encode("utf-8")).digest()
    return int.from_bytes(digest, "big") % count + 1


def _table_file() -> Path:
    return Path(__file__).resolve().parent / TABLE_NAME


def _guards_table_file() -> Path:
    return Path(__file__).resolve().parent / GUARDS_TABLE_NAME


def _product_table_file() -> Path:
    return Path(__file__).resolve().parent / PRODUCT_TABLE_NAME


def _shape_ok(parsed: object) -> bool:
    if not isinstance(parsed, dict) or set(parsed) != _TABLE_KEYS:
        return False
    inputs = parsed["inputs"]
    modules = parsed["modules"]
    if not isinstance(inputs, list) or not isinstance(modules, dict):
        return False
    for item in inputs:
        if not isinstance(item, dict) or set(item) != _INPUT_KEYS:
            return False
        if not isinstance(item["name"], str) or not isinstance(item["sha256"], str):
            return False
    return True


def _is_int(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, int)


def _path_issue(path: str, folder: tuple[str, str]) -> str | None:
    if not path.endswith(".py"):
        return "suffix"
    pieces = path.split("/")
    if len(pieces) < 3 or pieces[0] != folder[0] or pieces[1] != folder[1]:
        return "outside"
    if any(piece in ("", ".", "..") for piece in pieces):
        return "outside"
    return None


def _unique_pairs(table_name: str) -> Any:
    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise pytest.UsageError(f"{table_name} has a repeated key")
            result[key] = value
        return result

    return hook


def _load_modules(suite: str, path: Path) -> dict[str, int]:
    """Read one committed table, or refuse a missing or malformed one."""
    table_name, folder, folder_text = _TABLES[suite]
    if not path.is_file():
        raise pytest.UsageError(f"{table_name} is missing")
    try:
        parsed: object = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_pairs(table_name),
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise pytest.UsageError(f"{table_name} is not valid JSON") from exc
    if not _shape_ok(parsed):
        raise pytest.UsageError(f"{table_name} does not have the required shape")
    document = cast(dict[str, Any], parsed)
    format_value = document["format"]
    if not _is_int(format_value) or format_value != 1:
        raise pytest.UsageError(f"{table_name} format is not 1")
    parts = document["parts"]
    expected = PART_COUNTS[suite]
    if not _is_int(parts) or parts != expected:
        raise pytest.UsageError(
            f"{table_name} parts does not equal the {suite} part count"
        )
    assigned: dict[str, int] = {}
    for module, part in document["modules"].items():
        issue = _path_issue(str(module), folder)
        if issue == "suffix":
            raise pytest.UsageError(
                f"{table_name} names a module that does not end with .py"
            )
        if issue == "outside":
            raise pytest.UsageError(
                f"{table_name} names a module outside {folder_text}"
            )
        if not _is_int(part):
            raise pytest.UsageError(f"{table_name} names a part that is not an integer")
        if part < 1 or part > parts:
            raise pytest.UsageError(
                f"{table_name} names a part outside 1 to its part count"
            )
        assigned[str(module)] = part
    return assigned


def load_custodian_modules() -> dict[str, int]:
    """Read the committed table, or refuse a missing or malformed one."""
    return _load_modules("custodian", _table_file())


def load_guards_modules() -> dict[str, int]:
    """Read the committed guards table, or refuse a missing or malformed one."""
    return _load_modules("guards", _guards_table_file())


def load_product_modules() -> dict[str, int]:
    """Read the committed product table, or refuse a missing or malformed one."""
    return _load_modules("product", _product_table_file())


def _table_part(path: str, assigned: Mapping[str, int], count: int) -> int:
    """Look up a module in a validated mapping, then apply the hash fallback."""
    found = assigned.get(path)
    return found if found is not None else module_part(path, count)


def custodian_part(path: str, assigned: Mapping[str, int] | None = None) -> int:
    """Return the table part; batch oracles pass one freshly validated mapping."""
    mapping = load_custodian_modules() if assigned is None else assigned
    return _table_part(path, mapping, PART_COUNTS["custodian"])


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Keep whole modules together and report the other items as deselected."""
    chosen = [
        (suite, count, int(option))
        for suite, count in PART_COUNTS.items()
        if (option := config.getoption(f"{suite}_part")) is not None
    ]
    if not chosen:
        return
    if len(chosen) > 1:
        raise pytest.UsageError("only one part option may be given")
    suite, count, part = chosen[0]
    if suite == "custodian":
        assigned = load_custodian_modules()
    elif suite == "guards":
        assigned = load_guards_modules()
    else:
        assigned = load_product_modules()
    kept: list[pytest.Item] = []
    deselected: list[pytest.Item] = []
    for item in items:
        path = item.path.relative_to(config.rootpath).as_posix()
        selected = _table_part(path, assigned, count) == part
        (kept if selected else deselected).append(item)
    if not kept:
        raise pytest.UsageError(f"{suite} part {part} selected no tests")
    items[:] = kept
    if deselected:
        config.hook.pytest_deselected(items=deselected)
