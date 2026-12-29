"""Closed, value-free, atomic custodian report projection (SYN-91, TST-265)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.schema_check import document_errors
from eii_custodian.worldgen.calibration.fit import (
    GAPS,
    WITHHELD,
    CalibrationFitError,
    FitCheckRow,
    FitGapRow,
    FitSummary,
    load_roster,
)


def report_document(value: object) -> dict[str, Any]:
    """Never convert/repr an unknown object, including nested objects or errors."""
    if type(value) is FitSummary:
        if type(value.checks) is not tuple or type(value.gaps) is not tuple:
            raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
        if any(type(row) is not FitCheckRow for row in value.checks) or any(
            type(row) is not FitGapRow for row in value.gaps
        ):
            raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
        value = {
            "checks": [
                {
                    "check_id": r.check_id,
                    "tolerance_ref": r.tolerance_ref,
                    "passed": r.passed,
                }
                for r in value.checks
            ],
            "gaps": [
                {"check_id": r.check_id, "gap_reason": r.gap_reason} for r in value.gaps
            ],
        }
    if type(value) is not dict or set(value) != {"checks", "gaps"}:
        raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
    registry = {e.check_id: e.tolerance_ref for e in load_roster()}
    seen: set[str] = set()
    projected: dict[str, Any] = {"checks": [], "gaps": []}
    for kind in ("checks", "gaps"):
        rows = value[kind]
        if type(rows) is not list:
            raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
        for row in rows:
            fields = (
                {"check_id", "tolerance_ref", "passed"}
                if kind == "checks"
                else {"check_id", "gap_reason"}
            )
            if (
                type(row) is not dict
                or any(type(key) is not str for key in row)
                or set(row) != fields
            ):
                raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
            check_id = row["check_id"]
            if (
                type(check_id) is not str
                or check_id not in registry
                or check_id in seen
            ):
                raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
            seen.add(check_id)
            if kind == "checks":
                if check_id in WITHHELD:
                    raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
                ref = row["tolerance_ref"]
                if (
                    not registry[check_id]
                    or type(ref) is not str
                    or ref != registry[check_id]
                    or type(row["passed"]) is not bool
                ):
                    raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
            elif type(row["gap_reason"]) is not str or row["gap_reason"] not in GAPS:
                raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
            projected[kind].append(dict(row))
    if seen != set(registry):
        raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
    try:
        path = repository_root() / "custodian/worldgen/calibration_fit.schema.json"
        schema = json.loads(path.read_bytes())
    except (OSError, ValueError):
        raise CalibrationFitError("FIT_INPUT") from None
    if document_errors(schema, projected):
        raise CalibrationFitError("FIT_REPORT_VALUE_LEAK")
    for rows in projected.values():
        rows.sort(key=lambda r: r["check_id"])
    return projected


def write_fit_report(destination: Path, value: object) -> None:
    """Validate fully before creating a sibling staging file or replacing a report."""
    temporary: str | None = None
    try:
        document = report_document(value)
        body = (
            json.dumps(
                document,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
                allow_nan=False,
            ).encode()
            + b"\n"
        )
        if destination.is_symlink() or not destination.parent.is_dir():
            raise CalibrationFitError("FIT_INPUT")
        with tempfile.NamedTemporaryFile(
            prefix="fit-stage-", dir=destination.parent, delete=False
        ) as stream:
            temporary = stream.name
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        temporary = None
    except CalibrationFitError:
        raise
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise CalibrationFitError("FIT_INPUT") from None
    finally:
        if temporary is not None:
            try:
                Path(temporary).unlink(missing_ok=True)
            except OSError:
                raise CalibrationFitError("FIT_INPUT") from None
