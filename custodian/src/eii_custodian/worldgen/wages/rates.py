"""Wage realism rates from the checked calibration manifest."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from eii_custodian.worldgen.employment.inputs import (
    WorldRefusal,
    _digest,
    _in_its_range,
    _read_manifest,
)
from eii_custodian.worldgen.wages.spell_levels import LevelRates

REALISM_KEYS = frozenset(
    {
        "wage.employer_effect_sigma",
        "wage.flat_scale_share",
        "wage.heap_at_minimum",
        "wage.zero_pay_rate",
        "wage.late_filing_rate",
        "wage.nominal_drift",
    }
)
SHARE_KEYS = frozenset(
    {
        "wage.flat_scale_share",
        "wage.heap_at_minimum",
        "wage.zero_pay_rate",
        "wage.late_filing_rate",
        "wage.nominal_drift",
    }
)
SIGMA_KEY = "wage.employer_effect_sigma"


@dataclass(frozen=True, repr=False)
class WageRealismRates:
    """Level rates, months without pay, and late files; no month-part rates."""

    level: LevelRates
    zero_pay_rate: Fraction
    late_filing_rate: Fraction
    sha256: str


def _exact(entry: Mapping[str, object]) -> bool:
    """Whether each number of an entry came as text or as a whole number.

    The loader turns a decimal without quotes into a binary fraction, and its
    last digits are lost before anybody can compare them.
    """
    numbers = [entry["value"]]
    for name in ("range", "sweep"):
        listed = entry[name]
        if not isinstance(listed, list):
            return False
        numbers.extend(listed)
    return all(type(number) in (str, int) for number in numbers)


def read_wage_realism_rates(path: Path) -> WageRealismRates:
    """Read the six realism keys from the checked manifest.

    Gives a complete LevelRates, the rate of months without pay and the rate
    of late files, as Decimal and Fraction. Gives no WageRates (the month-part
    rates some plans call PartRates): those fields need keys of proposed
    decision 0242. A number stands there as quoted text; a whole number may
    stand without quotes, and any other unquoted number refuses.
    """
    raw = _read_manifest(path, REALISM_KEYS, None)
    sigma: Decimal | None = None
    shares: dict[str, Fraction] = {}
    try:
        for key in sorted(REALISM_KEYS):
            if raw[key].get("status") != "ASSUMED" or not _exact(raw[key]):
                raise WorldRefusal("invalid_calibration")
        sigma = Decimal(str(raw[SIGMA_KEY]["value"]))
        shares = {key: Fraction(str(raw[key]["value"])) for key in sorted(SHARE_KEYS)}
        inside = sigma.is_finite() and _in_its_range(raw[SIGMA_KEY], Fraction(sigma))
        inside = inside and all(
            0 <= value <= 1 and _in_its_range(raw[key], value)
            for key, value in shares.items()
        )
    except WorldRefusal:
        raise
    except (KeyError, ValueError, ArithmeticError):
        inside = False
    if not inside or sigma is None:
        raise WorldRefusal("invalid_calibration")
    level = LevelRates(
        employer_effect_sigma=sigma,
        flat_scale_share=shares["wage.flat_scale_share"],
        heap_at_minimum=shares["wage.heap_at_minimum"],
        nominal_drift=shares["wage.nominal_drift"],
    )
    return WageRealismRates(
        level,
        shares["wage.zero_pay_rate"],
        shares["wage.late_filing_rate"],
        _digest(raw, REALISM_KEYS),
    )
