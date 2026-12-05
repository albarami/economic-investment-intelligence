"""Build the custodian module-to-part table from junit durations."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from typing import TypedDict


class TableError(Exception):
    """The junit inputs cannot build a part table."""


class InputRecord(TypedDict):
    """One junit file the table was built from."""

    name: str
    sha256: str


class PartTable(TypedDict):
    """The committed module-to-part document."""

    format: int
    parts: int
    inputs: list[InputRecord]
    modules: dict[str, int]


def module_from_classname(classname: str | None) -> str:
    """Map a junit classname to its repository-relative module path."""
    if not classname:
        raise TableError("classname has no test module component")
    parts = classname.split(".")
    for index, part in enumerate(parts):
        if part.startswith("test_") or part.endswith("_test"):
            return "/".join(parts[: index + 1]) + ".py"
    raise TableError("classname has no test module component")


def parse_time(value: str | None) -> Decimal:
    """Parse one testcase time as an exact decimal."""
    if value is None or value == "":
        raise TableError("testcase time is missing")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise TableError("testcase time is not a decimal") from exc
    if not number.is_finite():
        raise TableError("testcase time is not finite")
    if number < 0:
        raise TableError("testcase time is negative")
    return number


def _times_in_bytes(data: bytes) -> dict[str, Decimal]:
    """Sum testcase times in one junit document by module."""
    totals: dict[str, Decimal] = {}
    seen = False
    try:
        for _event, element in ET.iterparse(BytesIO(data), events=("end",)):
            if element.tag != "testcase":
                continue
            seen = True
            module = module_from_classname(element.get("classname"))
            totals[module] = totals.get(module, Decimal(0)) + parse_time(
                element.get("time")
            )
            element.clear()
    except ET.ParseError as exc:
        raise TableError("input is not junit XML") from exc
    if not seen:
        raise TableError("input has no testcase")
    return totals


def read_inputs(
    paths: Sequence[Path],
) -> tuple[dict[str, Decimal], list[InputRecord]]:
    """Sum module times across input files and record each file's sha256."""
    combined: dict[str, Decimal] = {}
    seen_in: set[str] = set()
    inputs: list[InputRecord] = []
    for path in paths:
        data = path.read_bytes()
        found = _times_in_bytes(data)
        for module in found:
            if module in seen_in:
                raise TableError("module appears in more than one input file")
        seen_in.update(found)
        for module, time in found.items():
            combined[module] = combined.get(module, Decimal(0)) + time
        inputs.append({"name": path.name, "sha256": hashlib.sha256(data).hexdigest()})
    return combined, inputs


def assign_parts(times: Mapping[str, Decimal], parts: int) -> dict[str, int]:
    """Place the longest module first, breaking ties by path then part number."""
    ordered = sorted(times.items(), key=lambda item: (-item[1], item[0]))
    totals = [Decimal(0)] * parts
    assigned: dict[str, int] = {}
    for path, time in ordered:
        index = min(range(parts), key=lambda number: (totals[number], number))
        totals[index] += time
        assigned[path] = index + 1
    return assigned


def refuse_empty_part(assignment: Mapping[str, int], parts: int) -> None:
    """Refuse an assignment that leaves a part with no module."""
    if set(assignment.values()) != set(range(1, parts + 1)):
        raise TableError("assignment has an empty part")


def build_table(paths: Sequence[Path], parts: int) -> PartTable:
    """Build the part table from junit files, or refuse the inputs."""
    if parts < 1:
        raise TableError("--parts is below 1")
    times, inputs = read_inputs(paths)
    if parts > len(times):
        raise TableError("--parts is greater than the module count")
    modules = assign_parts(times, parts)
    refuse_empty_part(modules, parts)
    return {"format": 1, "parts": parts, "inputs": inputs, "modules": modules}


def render_table(table: PartTable) -> str:
    """Render the table as canonical JSON with a final newline."""
    modules = table["modules"]
    payload = {
        "format": table["format"],
        "parts": table["parts"],
        "inputs": [
            {"name": item["name"], "sha256": item["sha256"]} for item in table["inputs"]
        ],
        "modules": {path: modules[path] for path in sorted(modules)},
    }
    return json.dumps(payload, ensure_ascii=True, indent=2) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Write the part table for ``--parts`` and the named junit files."""
    parser = argparse.ArgumentParser(description="Build the custodian part table.")
    parser.add_argument("--parts", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("junit", nargs="+", type=Path)
    args = parser.parse_args(None if argv is None else list(argv))
    try:
        text = render_table(build_table(args.junit, args.parts))
    except TableError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    args.output.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
