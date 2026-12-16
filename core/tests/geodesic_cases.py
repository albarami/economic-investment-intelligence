"""Test-only WGS 84 reference and exact reason checks for the geometry tests."""

import math
from collections.abc import Callable

# Official geographiclib 2.1 code page: Constants.WGS84_a and WGS84_f.
_EQUATORIAL_RADIUS_M = 6378137.0
_FLATTENING = 1.0 / 298.257223563


def zone_area_m2(south: float, north: float, west: float, east: float) -> float:
    """Ellipsoidal area of a meridian-and-parallel quadrilateral, in square metres.

    The integrand is the product of the meridional and prime-vertical radii
    times the cosine of latitude. Its antiderivative is closed.
    """
    eccentricity_sq = _FLATTENING * (2.0 - _FLATTENING)
    eccentricity = math.sqrt(eccentricity_sq)

    def primitive(latitude_deg: float) -> float:
        sine = math.sin(math.radians(latitude_deg))
        denominator = 1.0 - eccentricity_sq * sine * sine
        return sine / (2.0 * denominator) + math.atanh(eccentricity * sine) / (
            2.0 * eccentricity
        )

    delta_longitude = math.radians(east - west)
    scale = _EQUATORIAL_RADIUS_M * _EQUATORIAL_RADIUS_M * (1.0 - eccentricity_sq)
    return delta_longitude * scale * (primitive(north) - primitive(south))


def refusal(call: Callable[[], object]) -> str:
    """Expose an unexpected exception type at the reason assertion."""
    try:
        call()
    except ValueError as error:
        if len(error.args) == 1 and type(error.args[0]) is str:
            return error.args[0]
        raise
    except (IndexError, OverflowError, TypeError) as error:
        return type(error).__name__
    return "accepted"
