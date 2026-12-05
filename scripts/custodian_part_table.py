"""Build the custodian module-to-part table from junit durations."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from decimal import (
    MAX_EMAX,
    MAX_PREC,
    MIN_EMIN,
    Context,
    Decimal,
    Inexact,
    InvalidOperation,
    Rounded,
    localcontext,
)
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


def _times_in_bytes(data: bytes) -> dict[str, list[Decimal]]:
    """Parse testcase seconds without performing context-sensitive arithmetic."""
    totals: dict[str, list[Decimal]] = {}
    seen = False
    try:
        for _event, element in ET.iterparse(BytesIO(data), events=("end",)):
            if element.tag != "testcase":
                continue
            seen = True
            module = module_from_classname(element.get("classname"))
            totals.setdefault(module, []).append(parse_time(element.get("time")))
            element.clear()
    except ET.ParseError as exc:
        raise TableError("input is not junit XML") from exc
    if not seen:
        raise TableError("input has no testcase")
    return totals


def _read_cases(
    paths: Sequence[Path],
) -> tuple[dict[str, list[Decimal]], list[InputRecord]]:
    """Read exact testcase seconds and record each file's sha256."""
    combined: dict[str, list[Decimal]] = {}
    seen_in: set[str] = set()
    inputs: list[InputRecord] = []
    for path in paths:
        data = path.read_bytes()
        found = _times_in_bytes(data)
        for module in found:
            if module in seen_in:
                raise TableError("module appears in more than one input file")
        seen_in.update(found)
        combined.update(found)
        inputs.append({"name": path.name, "sha256": hashlib.sha256(data).hexdigest()})
    return combined, inputs


def _exact_context(values: Sequence[Decimal]) -> Context:
    """Allow every seconds coefficient, aligned exponent and total carry exactly."""
    lowest = min((int(value.as_tuple().exponent) for value in values), default=0)
    lowest = min(0, lowest)  # Include the running totals' initial zero exponent.
    carry = len(str(max(1, len(values))))
    highest = max((value.adjusted() for value in values if value), default=0)
    highest = max(0, highest) + carry
    precision = highest - lowest + 1
    if precision > MAX_PREC or lowest < MIN_EMIN or highest > MAX_EMAX:
        raise TableError("testcase times exceed exact decimal context limits")
    return Context(
        prec=precision,
        Emin=lowest,
        Emax=highest,
        traps=[Inexact, Rounded, InvalidOperation],
    )


def _sum_times(cases: Mapping[str, list[Decimal]]) -> dict[str, Decimal]:
    """Sum seconds in the caller's sufficient exact context."""
    return {module: sum(values, Decimal(0)) for module, values in cases.items()}


def read_inputs(
    paths: Sequence[Path],
) -> tuple[dict[str, Decimal], list[InputRecord]]:
    """Sum module seconds exactly, independently of the ambient context."""
    cases, inputs = _read_cases(paths)
    with localcontext(_exact_context([time for row in cases.values() for time in row])):
        return _sum_times(cases), inputs


def _assign_parts(times: Mapping[str, Decimal], parts: int) -> dict[str, int]:
    # Stable path order breaks equal-time ties; comparison never rounds a Decimal.
    ordered = sorted(sorted(times.items()), key=lambda item: item[1], reverse=True)
    totals = [Decimal(0)] * parts  # seconds per part
    assigned: dict[str, int] = {}
    for path, time in ordered:
        index = min(range(parts), key=lambda number: (totals[number], number))
        totals[index] += time
        assigned[path] = index + 1
    return assigned


def assign_parts(times: Mapping[str, Decimal], parts: int) -> dict[str, int]:
    """Place the longest module first, breaking ties by path then part number."""
    with localcontext(_exact_context(list(times.values()))):
        return _assign_parts(times, parts)


def refuse_empty_part(assignment: Mapping[str, int], parts: int) -> None:
    """Refuse an assignment that leaves a part with no module."""
    if set(assignment.values()) != set(range(1, parts + 1)):
        raise TableError("assignment has an empty part")


def _build_table(
    paths: Sequence[Path], parts: int
) -> tuple[PartTable, dict[str, Decimal]]:
    if parts < 1:
        raise TableError("--parts is below 1")
    cases, inputs = _read_cases(paths)
    if parts > len(cases):
        raise TableError("--parts is greater than the module count")
    # One local context covers both testcase sums and all running part totals.
    with localcontext(_exact_context([time for row in cases.values() for time in row])):
        times = _sum_times(cases)
        modules = _assign_parts(times, parts)
    refuse_empty_part(modules, parts)
    return {"format": 1, "parts": parts, "inputs": inputs, "modules": modules}, times


def build_table(paths: Sequence[Path], parts: int) -> PartTable:
    """Build the part table from junit files, or refuse the inputs."""
    return _build_table(paths, parts)[0]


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
    parser.add_argument("--durations-output", type=Path)
    parser.add_argument("junit", nargs="+", type=Path)
    args = parser.parse_args(None if argv is None else list(argv))
    try:
        table, times = _build_table(args.junit, args.parts)
        text = render_table(table)
    except TableError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    args.output.write_text(text, encoding="utf-8")
    if args.durations_output is not None:
        evidence = {
            "inputs": table["inputs"],
            "seconds": {module: str(times[module]) for module in sorted(times)},
        }
        args.durations_output.write_text(
            json.dumps(evidence, ensure_ascii=True, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
