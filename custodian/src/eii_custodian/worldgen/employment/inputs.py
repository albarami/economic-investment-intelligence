"""Closed Part A manifest reader; sibling blocks stay with their owners."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml

KEYS = frozenset(
    {
        "emp.dormant_share",
        "emp.financial_centre_jobs",
        "emp.pooled_spread",
        "emp.input_activity_mix",
    }
)


class WorldRefusal(ValueError):
    """Value-free closed refusal code."""


@dataclass(frozen=True)
class Parameters:
    dormant_share: Decimal
    financial_centre_jobs: str
    pooled_spread: str
    sha256: str
    keys: frozenset[str] = KEYS


def read_parameters(path: Path) -> Parameters:
    try:
        data = path.read_bytes()
        tree = yaml.compose(data)
        if isinstance(tree, yaml.MappingNode):
            seen = set()
            for node, _value in tree.value:
                if node.value in KEYS:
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
    if any(str(key).startswith("emp.") and key not in KEYS for key in raw):
        raise WorldRefusal("unknown_calibration")
    if not KEYS <= raw.keys():
        raise WorldRefusal("missing_calibration")
    for key in KEYS:
        entry = raw[key]
        if not isinstance(entry, dict) or set(entry) - {
            "status",
            "value",
            "range",
            "sweep",
            "source_ids",
            "kind",
            "rule",
        }:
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
            if any(
                value not in sweep for value in [bounds[0], bounds[-1], entry["value"]]
            ):
                raise WorldRefusal("invalid_calibration")
        elif entry.get("status") == "ANCHORED":
            if not entry.get("source_ids"):
                raise WorldRefusal("missing_calibration")
        else:
            raise WorldRefusal("invalid_calibration")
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
    return Parameters(
        dormant,
        fc,
        pooled,
        hashlib.sha256(
            json.dumps(
                {key: raw[key] for key in sorted(KEYS)},
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest(),
    )
