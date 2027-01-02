"""Assumed vehicle-trip ratio from three calibration-manifest entries.

The ratio is computed here. The manifest holds the three assumed values and
not the ratio. A missing or unreadable entry refuses; nothing is filled in.
"""

from decimal import Decimal, InvalidOperation
from fractions import Fraction

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.traffic import CONVERSION_UNIT, VehicleConversion
from eii_custodian.worldgen.calibration.manifest import (
    Manifest,
    ManifestError,
    Parameter,
)

PT_SHARE = "mob.pt_share"
NO_VEHICLE_SHARE = "mob.no_vehicle_share"
PEOPLE_PER_VEHICLE = "mob.people_per_vehicle"


def vehicle_conversion(manifest: Manifest) -> VehicleConversion:
    """Return the one conversion the three assumed entries give.

    ratio = (1 - public-transport share - share without a vehicle)
    / people in a vehicle, as an exact fraction.
    """
    if type(manifest) is not Manifest:
        raise MobilityRefusal("missing_calibration")
    public = _assumed_number(manifest, PT_SHARE)
    walking = _assumed_number(manifest, NO_VEHICLE_SHARE)
    people = _assumed_number(manifest, PEOPLE_PER_VEHICLE)
    _share(public)
    _share(walking)
    if people < 1:
        raise MobilityRefusal("invalid_probability")
    if public + walking >= 1:
        raise MobilityRefusal("invalid_probability")
    # {1} - {share} - {share} = {share of vehicle trips among person trips}
    remaining = 1 - public - walking
    # {share} / {people/vehicle} = {vehicle-trip/person-trip}
    ratio = remaining / people
    return VehicleConversion(ratio, CONVERSION_UNIT)


def _assumed_number(manifest: Manifest, key: str) -> Fraction:
    """One ASSUMED numeric entry, inside the range its sweep ends give."""
    entry = _entry(manifest, key)
    if entry.status != "ASSUMED":
        raise MobilityRefusal("missing_calibration")
    number = _number(entry.value)
    _inside_sweep(entry, number)
    return number


def _entry(manifest: Manifest, key: str) -> Parameter:
    try:
        return manifest.parameter(key)
    except ManifestError:
        raise MobilityRefusal("missing_calibration") from None


def _number(value: object) -> Fraction:
    """A finite number as an exact fraction; text that is no number refuses."""
    if type(value) is bool or value is None:
        raise MobilityRefusal("missing_calibration")
    if type(value) is int:
        return Fraction(value)
    if type(value) is Decimal:
        if not value.is_finite():
            raise MobilityRefusal("missing_calibration")
        return Fraction(value)
    if type(value) is str:
        try:
            parsed = Decimal(value)
        except InvalidOperation:
            raise MobilityRefusal("missing_calibration") from None
        if not parsed.is_finite():
            raise MobilityRefusal("missing_calibration")
        return Fraction(parsed)
    raise MobilityRefusal("missing_calibration")


def _inside_sweep(entry: Parameter, number: Fraction) -> None:
    if not entry.sweep:
        raise MobilityRefusal("missing_calibration")
    bounds = tuple(_number(item) for item in entry.sweep)
    if number < min(bounds) or number > max(bounds):
        raise MobilityRefusal("invalid_probability")


def _share(value: Fraction) -> None:
    if value < 0 or value > 1:
        raise MobilityRefusal("invalid_probability")
