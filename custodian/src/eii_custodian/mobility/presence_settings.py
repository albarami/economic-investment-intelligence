"""Read three assumed settings of the presence steps (S4-T07, decision 0334)."""

from pathlib import Path

from eii_custodian.mobility.inputs import _document_after_guard, _lookup
from eii_custodian.mobility.models import AGE_BANDS, S1_UNWRITTEN, MobilityRefusal
from eii_custodian.mobility.visitors import _assumed

MIN_VENUES_KEY = "mob.hourly_shape_min_venues"
AGE_KEY = "mob.movement_age_bands"
AGE_CHOICE = "six_bands_from_15"
MULTIPLE_KEY = "mob.range_multiple"
# Check F21 leaves one venue out and still needs a pooled shape of two.
LEAST_VENUES = 3


def _whole(path: Path, blocked: frozenset[str], key: str, least: int) -> int:
    number = _assumed(_document_after_guard(path, blocked), key)
    if number.denominator != 1 or number < least:
        raise MobilityRefusal("missing_calibration")
    return int(number)


def read_min_venues(path: Path, *, refused_keys: frozenset[str] = S1_UNWRITTEN) -> int:
    """The least number of named venues for which a group has a pooled shape."""
    return _whole(path, refused_keys, MIN_VENUES_KEY, LEAST_VENUES)


def read_range_multiple(
    path: Path, *, refused_keys: frozenset[str] = S1_UNWRITTEN
) -> int:
    """How many sampling spreads each end of a presence range lies away."""
    return _whole(path, refused_keys, MULTIPLE_KEY, 1)


def read_age_bands(
    path: Path, *, refused_keys: frozenset[str] = S1_UNWRITTEN
) -> tuple[str, ...]:
    """The closed bands that the one allowed word names; any other word refuses."""
    found = _lookup(_document_after_guard(path, refused_keys), AGE_KEY)
    if (
        not isinstance(found, dict)
        or found.get("status") != "ASSUMED"
        or found.get("value") != AGE_CHOICE
        or found.get("range") != [AGE_CHOICE]
        or found.get("sweep") != [AGE_CHOICE]
    ):
        raise MobilityRefusal("missing_calibration")
    return AGE_BANDS
