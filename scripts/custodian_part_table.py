"""Build whole-module test partitions from junit durations and optional run timings."""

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
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from typing import Any, TypedDict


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


def _evidence(text: str, name: str) -> Any:
    """Use the table loader's duplicate-key check only for product evidence."""
    from pytest import UsageError

    import pytest_custodian_part as plugin

    try:
        return json.loads(text, object_pairs_hook=plugin._unique_pairs(name))
    except UsageError as exc:
        raise ValueError(f"{name} repeated key") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name} invalid JSON") from exc


def _duration_cases(path: Path) -> tuple[dict[str, list[Decimal]], list[InputRecord]]:
    """Keep each previous module total as one input to the exact junit sum."""
    doc = _evidence(path.read_text(encoding="utf-8"), "durations")
    if (
        not isinstance(doc, dict)
        or set(doc) != {"inputs", "seconds"}
        or not isinstance(doc["inputs"], list)
        or any(
            not isinstance(item, dict)
            or set(item) != {"name", "sha256"}
            or not all(isinstance(v, str) for v in item.values())
            for item in doc["inputs"]
        )
        or not isinstance(doc["seconds"], dict)
        or not all(isinstance(v, str) for v in doc["seconds"].values())
    ):
        raise ValueError("durations required shape")
    return {m: [parse_time(v)] for m, v in doc["seconds"].items()}, doc["inputs"]


def _read_cases(
    paths: Sequence[Path],
    durations: Path | None = None,
) -> tuple[dict[str, list[Decimal]], list[InputRecord]]:
    """Read exact testcase seconds and record each file's sha256."""
    combined: dict[str, list[Decimal]] = {}
    inputs: list[InputRecord] = []
    if durations is not None:
        combined, inputs = _duration_cases(durations)
    for path in paths:
        data = path.read_bytes()
        found = _times_in_bytes(data)
        for module in found:
            if module in combined:
                raise TableError("module appears in more than one input file")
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
    *,
    durations: Path | None = None,
) -> tuple[dict[str, Decimal], list[InputRecord]]:
    """Sum module seconds exactly, independently of the ambient context."""
    cases, inputs = _read_cases(paths, durations)
    with localcontext(_exact_context([time for row in cases.values() for time in row])):
        return _sum_times(cases), inputs


def estimate_seconds(
    text: str, times: Mapping[str, Decimal], machine: str = "hosted"
) -> dict[str, Fraction]:
    """Scale seconds within each measured part. New modules keep their junit seconds."""
    document = _evidence(text, machine)
    if not isinstance(document, dict) or set(document) != {
        "format",
        "commit",
        "seconds",
        "modules",
    }:
        raise ValueError(f"{machine} required shape")
    if type(document["format"]) is not int or document["format"] != 1:
        raise ValueError(f"{machine} format is not 1")
    commit = document["commit"]
    if (
        not isinstance(commit, str)
        or len(commit) != 40
        or any(char not in "0123456789abcdef" for char in commit)
    ):
        raise ValueError(f"{machine} commit is not a full hash")
    seconds, modules = document["seconds"], document["modules"]
    if not isinstance(seconds, dict) or not isinstance(modules, dict) or not modules:
        raise ValueError(f"{machine} required shape")
    if any(type(part) is not int or part < 1 for part in modules.values()):
        raise ValueError(f"{machine} module part is not a positive integer")
    parts = set(modules.values())
    if max(parts) > len(seconds) or any(
        str(i) not in seconds for i in range(1, max(parts) + 1)
    ):
        raise ValueError(f"{machine} missing part")
    if set(seconds) != {str(part) for part in parts}:
        raise ValueError(f"{machine} part has no modules")
    totals = {part: Fraction() for part in parts}  # committed seconds per old part
    for module, part in modules.items():
        if module not in times:
            raise ValueError(f"{machine} module absent from durations: {module}")
        totals[part] += Fraction(times[module])
    if any(total <= 0 for total in totals.values()):
        raise ValueError(f"{machine} part duration is not positive")
    measured = {}
    for part, value in seconds.items():
        try:
            number = Decimal(value) if isinstance(value, str) else Decimal("NaN")
        except InvalidOperation:
            number = Decimal("NaN")
        if not number.is_finite() or number <= 0:
            raise ValueError(f"{machine} time is not a positive decimal")
        measured[int(part)] = Fraction(number)  # seconds per measured part
    return {
        module: Fraction(value) * measured[modules[module]] / totals[modules[module]]
        if module in modules
        else Fraction(value)
        for module, value in times.items()
    }


def product_weights(
    hosted: Mapping[str, Fraction], local: Mapping[str, Fraction]
) -> dict[str, Fraction]:
    """Take the larger dimensionless share after normalising each run separately."""
    hosted_seconds = sum(hosted.values(), Fraction())
    local_seconds = sum(local.values(), Fraction())
    return {
        module: max(hosted[module] / hosted_seconds, local[module] / local_seconds)
        for module in hosted
    }


def measured_runs(
    times: Mapping[str, Decimal], hosted: Path, local: Path
) -> tuple[dict[str, Fraction], dict[str, Fraction]]:
    """Read both machines in the same order for generation and budget checks."""
    return (
        estimate_seconds(hosted.read_text(encoding="utf-8"), times),
        estimate_seconds(local.read_text(encoding="utf-8"), times, "local"),
    )


def _assign_parts[T: (Decimal, Fraction)](
    times: Mapping[str, T], parts: int, zero: T
) -> dict[str, int]:
    # Stable path order breaks ties for both exact seconds and weights.
    ordered = sorted(sorted(times.items()), key=lambda item: item[1], reverse=True)
    totals = [zero] * parts  # seconds or dimensionless weights per part
    assigned: dict[str, int] = {}
    for path, time in ordered:
        index = min(range(parts), key=lambda number: (totals[number], number))
        totals[index] += time
        assigned[path] = index + 1
    return assigned


def assign_parts(times: Mapping[str, Decimal], parts: int) -> dict[str, int]:
    """Place the longest module first, breaking ties by path then part number."""
    with localcontext(_exact_context(list(times.values()))):
        return _assign_parts(times, parts, Decimal(0))


def refuse_empty_part(assignment: Mapping[str, int], parts: int) -> None:
    """Refuse an assignment that leaves a part with no module."""
    if set(assignment.values()) != set(range(1, parts + 1)):
        raise TableError("assignment has an empty part")


def _build_table(
    paths: Sequence[Path],
    parts: int,
    product: Sequence[Path] | None = None,
    *,
    durations: Path | None = None,
) -> tuple[PartTable, dict[str, Decimal]]:
    if parts < 1:
        raise TableError("--parts is below 1")
    cases, inputs = _read_cases(paths, product[0] if product else durations)
    if parts > len(cases):
        raise TableError("--parts is greater than the module count")
    # One local context covers both testcase sums and all running part totals.
    with localcontext(_exact_context([time for row in cases.values() for time in row])):
        times = _sum_times(cases)
        if product is None:
            modules = _assign_parts(times, parts, Decimal(0))
        else:
            weights = product_weights(*measured_runs(times, product[1], product[2]))
            modules = _assign_parts(weights, parts, Fraction())
    refuse_empty_part(modules, parts)
    return {"format": 1, "parts": parts, "inputs": inputs, "modules": modules}, times


def build_table(
    paths: Sequence[Path], parts: int, *, product: tuple[Path, Path, Path] | None = None
) -> PartTable:
    """Build the part table from junit files, or refuse the inputs."""
    return _build_table(paths, parts, product)[0]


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
    input_evidence = parser.add_mutually_exclusive_group()
    input_evidence.add_argument(
        "--durations-input",
        type=Path,
        help="reuse recorded exact module seconds and input identities, without weighting",
    )
    input_evidence.add_argument(
        "--product-weights",
        type=Path,
        nargs=3,
        metavar=("DURATIONS", "HOSTED", "LOCAL"),
        help="weight by the larger run share, combining DURATIONS with any new junit files",
    )
    parser.add_argument("junit", nargs="*", type=Path)
    args = parser.parse_args(None if argv is None else list(argv))
    if not args.junit and args.product_weights is None and args.durations_input is None:
        parser.error("the following arguments are required: junit")
    try:
        table, times = _build_table(
            args.junit, args.parts, args.product_weights, durations=args.durations_input
        )
        text = render_table(table)
    except (TableError, ValueError) as exc:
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
