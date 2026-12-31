"""Closed Part A manifest reader; sibling blocks stay with their owners."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import yaml

KEYS = frozenset(
    {
        "emp.dormant_share",
        "emp.financial_centre_jobs",
        "emp.pooled_spread",
        "emp.input_activity_mix",
    }
)
FLOW_KEYS = frozenset({"wage.joiner_rate", "wage.leaver_rate", "wage.mover_share"})


class WorldRefusal(ValueError):
    """Value-free closed refusal code."""


@dataclass(frozen=True)
class FlowRates:
    joiner: Fraction
    leaver: Fraction
    mover_share: Fraction
    sha256: str


@dataclass(frozen=True)
class Parameters:
    dormant_share: Decimal
    financial_centre_jobs: str
    pooled_spread: str
    sha256: str
    keys: frozenset[str] = KEYS


def _read_manifest(
    path: Path, keys: frozenset[str], closed_prefix: str | None
) -> dict[str, Any]:
    """Read the named entries. Under a closed prefix no other key may stand."""
    try:
        data = path.read_bytes()
        tree = yaml.compose(data)
        if isinstance(tree, yaml.MappingNode):
            seen = set()
            for node, _value in tree.value:
                if node.value in keys:
                    if node.value in seen:
                        raise WorldRefusal("duplicate_calibration")
                    seen.add(node.value)
        raw = yaml.safe_load(data)
    except WorldRefusal:
        raise
    except (OSError, ValueError, yaml.YAMLError):
        raise WorldRefusal("missing_calibration") from None
    if not isinstance(raw, dict):
        raise WorldRefusal("invalid_calibration")
    if closed_prefix is not None and any(
        str(key).startswith(closed_prefix) and key not in keys for key in raw
    ):
        raise WorldRefusal("unknown_calibration")
    if not keys <= raw.keys():
        raise WorldRefusal("missing_calibration")
    for key in sorted(keys):
        _check_entry(raw[key])
    return raw


def _check_entry(entry: Any) -> None:
    if not isinstance(entry, dict) or set(entry) - {
        "status",
        "value",
        "range",
        "sweep",
        "source_ids",
        "source_keys",
        "kind",
        "rule",
    }:
        raise WorldRefusal("invalid_calibration")
    if "source_keys" in entry and entry.get("status") != "ANCHORED":
        raise WorldRefusal("invalid_calibration")
    if entry.get("status") == "ASSUMED":
        if not {"value", "range", "sweep"} <= entry.keys():
            raise WorldRefusal("missing_calibration")
        bounds, sweep = entry["range"], entry["sweep"]
        if (
            not isinstance(bounds, list)
            or not bounds
            or not isinstance(sweep, list)
            or not sweep
        ):
            raise WorldRefusal("invalid_calibration")
        if any(value not in sweep for value in [bounds[0], bounds[-1], entry["value"]]):
            raise WorldRefusal("invalid_calibration")
    elif entry.get("status") == "ANCHORED":
        if not entry.get("source_ids"):
            raise WorldRefusal("missing_calibration")
    else:
        raise WorldRefusal("invalid_calibration")


def _digest(raw: dict[str, Any], keys: frozenset[str]) -> str:
    return hashlib.sha256(
        json.dumps(
            {key: raw[key] for key in sorted(keys)},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _in_its_range(entry: dict[str, Any], value: Fraction) -> bool:
    """An assumed value lies in the range that its own entry states."""
    if "range" not in entry:
        return True
    bounds = entry["range"]
    return Fraction(str(bounds[0])) <= value <= Fraction(str(bounds[-1]))


def read_flow_rates(path: Path) -> FlowRates:
    raw = _read_manifest(path, FLOW_KEYS, None)
    try:
        values = {
            key: Fraction(str(raw[key]["value"]))
            for key in ("wage.joiner_rate", "wage.leaver_rate", "wage.mover_share")
        }
        inside = all(
            0 <= value <= 1 and _in_its_range(raw[key], value)
            for key, value in values.items()
        )
    except (KeyError, ValueError, ArithmeticError):
        inside = False
    if not inside:
        raise WorldRefusal("invalid_calibration")
    return FlowRates(
        values["wage.joiner_rate"],
        values["wage.leaver_rate"],
        values["wage.mover_share"],
        _digest(raw, FLOW_KEYS),
    )


def read_parameters(path: Path) -> Parameters:
    raw = _read_manifest(path, KEYS, "emp.")
    if raw["emp.input_activity_mix"].get("value") != "lic_active" or raw[
        "emp.input_activity_mix"
    ].get("source_ids") != ["lic_active"]:
        raise WorldRefusal("input_reference")
    try:
        dormant = Decimal(str(raw["emp.dormant_share"]["value"]))
        if not dormant.is_finite() or not 0 <= dormant <= 1:
            raise WorldRefusal("dormant_share")
    except ArithmeticError:
        raise WorldRefusal("dormant_share") from None
    fc = raw["emp.financial_centre_jobs"]["value"]
    pooled = raw["emp.pooled_spread"]["value"]
    if fc != "excluded" or pooled not in ("activity_mix_then_licences", "licences"):
        raise WorldRefusal("closed_choice")
    return Parameters(dormant, fc, pooled, _digest(raw, KEYS))
