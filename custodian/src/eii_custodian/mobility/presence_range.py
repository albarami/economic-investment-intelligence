"""The future presence_count release writer is to call presence_ends."""

from dataclasses import InitVar, dataclass, field
from fractions import Fraction
from math import isqrt
from pathlib import Path

from eii_custodian.mobility.inputs import _document_after_guard
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.presence_settings import read_range_multiple
from eii_custodian.mobility.visitors import _assumed
from eii_custodian.privacy.rules_config import RulesRefusal, load_rules


@dataclass(frozen=True)
class PresenceRangeRules:
    """Frozen values constructed only from the run's configuration files."""

    manifest: InitVar[Path]
    rules: InitVar[Path]
    parameter_set: InitVar[str]
    multiple: int = field(init=False)
    penetration: Fraction = field(init=False)
    base: int = field(init=False)

    def __post_init__(self, manifest: Path, rules: Path, parameter_set: str) -> None:
        if type(parameter_set) is not str or parameter_set not in {"A", "B"}:
            raise MobilityRefusal("parameter_set")
        multiple = read_range_multiple(manifest)
        penetration = _assumed(_document_after_guard(manifest), "mob.panel_penetration")
        try:
            checked = load_rules(rules)
        except (RulesRefusal, ValueError, RecursionError):
            raise MobilityRefusal("gate_altered") from None
        base = int(
            checked.movement_base_a if parameter_set == "A" else checked.movement_base_b
        )
        object.__setattr__(self, "multiple", multiple)
        object.__setattr__(self, "penetration", penetration)
        object.__setattr__(self, "base", base)
        _check_rule_values(self)


def _check_rule_values(rules: PresenceRangeRules) -> None:
    if (
        type(rules.base) is not int
        or rules.base < 1
        or type(rules.multiple) is not int
        or rules.multiple < 1
        or type(rules.penetration) is not Fraction
        or not 0 < rules.penetration <= 1
    ):
        raise MobilityRefusal("invalid_presence_rules")


def read_presence_range_rules(
    manifest: Path, rules: Path, parameter_set: str
) -> PresenceRangeRules:
    """Read the manifest assumptions and the named set's admitted movement base."""
    return PresenceRangeRules(manifest, rules, parameter_set)


def presence_ends(estimate: int, rules: PresenceRangeRules) -> tuple[int, int]:
    """Outward whole-person bounds from a rounded estimate and frozen rules only."""
    if type(rules) is not PresenceRangeRules:
        raise MobilityRefusal("invalid_presence_rules")
    _check_rule_values(rules)
    if type(estimate) is not int or estimate < 0 or estimate % rules.base:
        raise MobilityRefusal("invalid_presence_estimate")
    nominal_factor = 1 / rules.penetration
    # Squared radius in rounding-base units; no approximate root enters an end.
    squared = estimate * nominal_factor * rules.multiple**2 / rules.base**2
    steps = isqrt(squared.numerator // squared.denominator)
    if steps**2 * squared.denominator < squared.numerator:
        steps += 1
    distance = steps * rules.base  # people, like the estimate and both ends
    return max(0, estimate - distance), estimate + distance
