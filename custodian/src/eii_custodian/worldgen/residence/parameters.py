"""Closed homes calibration reader; values come only from the manifest."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType

import yaml

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.intake import at_door, exact, text

NUMERAL = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
SHARE_PREFIX = "res.labour_accommodation_share"
GROUPS = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "unmapped")
SHARE_KEYS = tuple(f"{SHARE_PREFIX}.{group}" for group in GROUPS)
KEYS = frozenset(
    {
        "pop.municipal_total",
        "pop.housing_split",
        "pop.housing_split_drift",
        "pop.labour_zone_weight",
        "pop.persons_per_small_gathering",
        "pop.persons_per_large_gathering",
        "pop.occupation_by_zone",
        "pop.residence_not_measured",
        "pop.within_zone_weight_source",
        "res.employers_per_accommodation",
        "res.accommodation_site_size",
        *SHARE_KEYS,
        "res.wage_sorting",
        "res.address_staleness",
    }
)
SIBLING_POP = frozenset({"pop.within_zone_weight_agesex", "pop.coverage_exclusions"})
ANCHORED = frozenset(
    {
        "pop.municipal_total",
        "pop.housing_split",
        "pop.labour_zone_weight",
        "pop.occupation_by_zone",
    }
)
ENTRY_FIELDS = frozenset(
    {
        "status",
        "value",
        "range",
        "sweep",
        "source_ids",
        "source_keys",
        "kind",
        "rule",
        "unit",
    }
)


@dataclass(frozen=True)
class HomesParameters:
    municipal_total: str
    housing_split: str
    housing_split_drift: str
    labour_zone_weight: str
    persons_per_small_gathering: str
    persons_per_large_gathering: str
    occupation_by_zone: str
    residence_not_measured: str
    employers_per_accommodation: str
    accommodation_site_size: str
    labour_accommodation_share: MappingProxyType[str, str]
    wage_sorting: str
    wage_sorting_range: tuple[str, str]
    address_staleness: str
    within_zone_weight_source: str
    sha256: str


def _load(path: Path) -> dict[str, object]:
    try:
        data = path.read_bytes()
        tree = yaml.compose(data)
        if isinstance(tree, yaml.MappingNode):
            seen: set[str] = set()
            for node, entry in tree.value:
                name = node.value
                if name in KEYS:
                    if name in seen or _repeats_a_field(entry):
                        raise WorldRefusal("duplicate_calibration")
                    seen.add(name)
        raw = yaml.safe_load(data)
    except WorldRefusal:
        raise
    except (OSError, ValueError, yaml.YAMLError):
        raise WorldRefusal("missing_calibration") from None
    if not isinstance(raw, dict):
        raise WorldRefusal("invalid_calibration")
    return raw


def _repeats_a_field(entry: yaml.Node) -> bool:
    """The loader would keep the last of two values without a word."""
    if not isinstance(entry, yaml.MappingNode):
        return False
    names = [str(node.value) for node, _value in entry.value]
    return len(set(names)) != len(names)


def _closed(raw: dict[str, object]) -> None:
    for key in raw:
        name = str(key)
        if name.startswith("res.") and name not in KEYS:
            raise WorldRefusal("unknown_calibration")
        if name.startswith("pop.") and name not in KEYS and name not in SIBLING_POP:
            raise WorldRefusal("unknown_calibration")
    if not KEYS <= raw.keys():
        raise WorldRefusal("missing_calibration")


def _entry(raw: dict[str, object], key: str) -> dict[str, object]:
    entry = raw[key]
    if not isinstance(entry, dict) or set(entry) - ENTRY_FIELDS:
        raise WorldRefusal("invalid_calibration")
    if "source_keys" in entry and key not in ANCHORED:
        raise WorldRefusal("invalid_calibration")
    if "value" not in entry:
        raise WorldRefusal("missing_calibration")
    if key in ANCHORED:
        if entry.get("status") != "ANCHORED" or not entry.get("source_ids"):
            raise WorldRefusal("missing_calibration")
    else:
        if entry.get("status") != "ASSUMED":
            raise WorldRefusal("invalid_calibration")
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
    return entry


def _text(entry: dict[str, object]) -> str:
    value = entry["value"]
    if not isinstance(value, str) or not value.strip():
        raise WorldRefusal("invalid_calibration")
    return value


def _numeral(value: object) -> Fraction:
    written = text(value)
    if NUMERAL.fullmatch(written) is None:
        raise ValueError
    return Fraction(written)


def sorting_target(bounds: Sequence[object], target: object) -> Fraction:
    """The target of a rank correlation, inside its two declared ends.

    An error of any kind says that the ends or the target are not of this form;
    the caller turns it into a code of its own.
    """
    low, high = map(_numeral, bounds)
    wanted = _numeral(target)
    if not -1 <= low <= wanted <= high <= 1:
        raise ValueError
    return wanted


def _sorting_range(entry: dict[str, object]) -> tuple[str, str]:
    """The declared lower and upper end, as the manifest writes them."""

    def read() -> tuple[str, str]:
        bounds = exact(entry["range"], list)
        sorting_target(bounds, entry["value"])
        low, high = bounds
        return low, high

    return at_door(read, "invalid_calibration")


def read_parameters(path: Path) -> HomesParameters:
    """Read every homes entry; an absent key refuses, with no default."""
    raw = _load(path)
    _closed(raw)
    values = {key: _text(_entry(raw, key)) for key in KEYS}
    sorting_range = _sorting_range(_entry(raw, "res.wage_sorting"))
    if values["pop.within_zone_weight_source"] not in {
        "constrained_2020",
        "agesex_collapsed",
    }:
        raise WorldRefusal("invalid_calibration")
    shares = MappingProxyType(
        {group: values[f"{SHARE_PREFIX}.{group}"] for group in GROUPS}
    )
    body = json.dumps(
        {key: raw[key] for key in sorted(KEYS)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return HomesParameters(
        municipal_total=values["pop.municipal_total"],
        housing_split=values["pop.housing_split"],
        housing_split_drift=values["pop.housing_split_drift"],
        labour_zone_weight=values["pop.labour_zone_weight"],
        persons_per_small_gathering=values["pop.persons_per_small_gathering"],
        persons_per_large_gathering=values["pop.persons_per_large_gathering"],
        occupation_by_zone=values["pop.occupation_by_zone"],
        residence_not_measured=values["pop.residence_not_measured"],
        employers_per_accommodation=values["res.employers_per_accommodation"],
        accommodation_site_size=values["res.accommodation_site_size"],
        labour_accommodation_share=shares,
        wage_sorting=values["res.wage_sorting"],
        wage_sorting_range=sorting_range,
        address_staleness=values["res.address_staleness"],
        within_zone_weight_source=values["pop.within_zone_weight_source"],
        sha256=hashlib.sha256(body).hexdigest(),
    )
