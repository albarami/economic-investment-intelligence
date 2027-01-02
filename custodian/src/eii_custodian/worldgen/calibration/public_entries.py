"""Closed public computation candidates; COMPUTED deliberately remains empty."""

from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.series.year_figures import summer_rider_ratio
from eii_custodian.worldgen.calibration.arrivals_entry import visitor_arrivals
from eii_custodian.worldgen.calibration.computed import ComputedRow, CountedShapes
from eii_custodian.worldgen.calibration.hotel_figures import mean_hotel_occupancy
from eii_custodian.worldgen.calibration.hotel_shares import (
    HOTEL_KEY,
    MUNICIPALITY_CODES,
    UNIT,
    hotel_share_by_municipality,
)
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.calibration.month_shape import (
    MONTH_INDEX,
    MUSEUM_KEY,
    visitor_month_shape,
)
from eii_custodian.worldgen.calibration.month_shape import UNIT as MONTH_UNIT
from eii_custodian.worldgen.calibration.population_ages import (
    FEMALE_KEY,
    MALE_KEY,
    population_by_age_and_sex,
)
from eii_custodian.worldgen.calibration.population_ages import INDEX as AGE_SEX_INDEX
from eii_custodian.worldgen.calibration.population_ages import UNIT as PERSONS
from eii_custodian.worldgen.calibration.venue_hours import (
    MEMBERS as VENUE_MEMBERS,
)
from eii_custodian.worldgen.calibration.venue_hours import PARTS as VENUE_HOURS
from eii_custodian.worldgen.calibration.venue_hours import UNIT as VENUE_UNIT
from eii_custodian.worldgen.calibration.venue_hours import hourly_shape_by_category
from eii_custodian.worldgen.calibration.weather_profiles import (
    INDEX as SEASON_HOURS,
)
from eii_custodian.worldgen.calibration.weather_profiles import UNIT as DEGREES
from eii_custodian.worldgen.calibration.weather_profiles import (
    WEATHER_KEY,
    hourly_weather_by_season,
)
from eii_custodian.worldgen.calibration.weekly_hours import (
    SECTIONS,
    weekly_hours_by_section,
)
from eii_custodian.worldgen.calibration.weekly_hours import UNIT as HOURS_UNIT
from eii_custodian.worldgen.employment.constants import VENUE_SHAPE_MIN_VENUES


def _file(
    files: tuple[tuple[Entry, PublicAnchor], ...], complete_years: tuple[int, ...]
) -> tuple[Entry, PublicAnchor]:
    if type(files) is not tuple or len(files) != 1:
        raise ValueError("public_files")
    if type(complete_years) is not tuple or complete_years:
        raise ValueError("public_years")
    pair = files[0]
    try:
        entry, anchor = pair
    except (TypeError, ValueError):
        pass
    else:
        if (
            type(pair) is tuple
            and type(entry) is Entry
            and type(anchor) is PublicAnchor
        ):
            return entry, anchor
    raise ValueError("public_files")


def _star_classes(reviewed: bytes | None) -> frozenset[str]:
    """JSON-encoded array of unique, nonblank strings; no wrapper or other values.

    Matching is exact: labels are neither stripped nor normalised. The array
    must be nonempty; there is no default or inference from source rows.
    """
    if type(reviewed) is not bytes:
        raise ValueError("public_reviewed")
    try:
        labels = json_body(reviewed)
        if (
            type(labels) is list
            and labels
            and all(type(label) is str and label.strip() for label in labels)
            and len(set(labels)) == len(labels)
        ):
            return frozenset(labels)
    except (ValueError, RecursionError):
        pass
    raise ValueError("public_reviewed")


def hotel_occupancy(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> object:
    """Return occupied room-nights per available room-night, without rounding."""
    entry, anchor = _file(files, complete_years)
    classes = _star_classes(reviewed)
    try:
        return mean_hotel_occupancy(entry, anchor.payload, anchor.sha256, classes).value
    except ValueError:
        pass
    # Raise outside the handler so source text is absent even from the context.
    raise ValueError("public_computation")


def summer_discretionary_proxy(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> object:
    """Return the exact summer/year monthly-mean metro-rider ratio."""
    entry, anchor = _file(files, complete_years)
    if reviewed is not None:
        raise ValueError("public_reviewed")
    try:
        return summer_rider_ratio(entry, anchor.payload, anchor.sha256).ratio
    except ValueError:
        pass
    raise ValueError("public_computation")


PUBLIC_ENTRIES: tuple[ComputedRow, ...] = (
    # The lead has not read/reviewed the file's classes; no list is supplied here.
    ComputedRow(
        "mob.hotel_occupancy",
        "mean_hotel_occupancy",
        "v1",
        hotel_occupancy,
        ("hotel_segment",),
        ("S36",),
        "occupied room-nights per available room-night",
        "number",
        False,
    ),
    # Document 05 section 3.1: a proxy for discretionary-trip seasonality,
    # not a visitor count or visitor-share estimate; it scales trips per person.
    ComputedRow(
        "mob.summer_discretionary_proxy",
        "summer_rider_ratio",
        "v1",
        summer_discretionary_proxy,
        ("transit_monthly",),
        ("S15",),
        "July and August monthly mean per annual monthly mean",
        "number",
        False,
    ),
    # Still needs COMPUTED, a manifest declaration and a bound reviewed list
    # before any generator may read this figure. COMPUTED stays empty.
    ComputedRow(
        "mob.visitor_share_by_municipality",
        "municipal_hotel_shares",
        "v1",
        hotel_share_by_municipality,
        ("hotels_muni",),
        ("S39",),
        UNIT,
        ("municipality_code", MUNICIPALITY_CODES),
        False,
        (HOTEL_KEY,),
    ),
    # Decision 0314 gives the years; the manifest names them and code compares.
    ComputedRow(
        "mob.visitor_month_shape",
        "museum_month_shape",
        "v1",
        visitor_month_shape,
        ("visits_museum",),
        ("S37",),
        MONTH_UNIT,
        ("month", MONTH_INDEX),
        True,
        (MUSEUM_KEY,),
    ),
    # The list of names and sections is proposed; another maker reads it before use.
    ComputedRow(
        "mob.weekly_hours_by_activity",
        "weekly_hours_by_section",
        "v1",
        weekly_hours_by_section,
        ("work_hours_act",),
        ("S14",),
        HOURS_UNIT,
        ("isic_section", SECTIONS),
        False,
    ),
    ComputedRow(
        "mob.split_anchor.population_age_sex",
        "population_by_age_and_sex",
        "v1",
        population_by_age_and_sex,
        ("pop_muni_age_sex",),
        ("S1",),
        PERSONS,
        ("municipality_split", AGE_SEX_INDEX),
        False,
        (FEMALE_KEY, MALE_KEY),
    ),
    ComputedRow(
        "weather.hourly_profile_by_season",
        "hourly_weather_by_season",
        "v1",
        hourly_weather_by_season,
        ("weather_openmeteo",),
        ("S43",),
        DEGREES,
        ("season_hour", SEASON_HOURS),
        False,
        (WEATHER_KEY,),
    ),
    ComputedRow(
        "mob.hourly_shape_by_category",
        "pool_venue_shapes",
        "v1",
        hourly_shape_by_category,
        ("busy_besttime",),
        ("S41",),
        VENUE_UNIT,
        CountedShapes(
            "category_day",
            VENUE_MEMBERS,
            "hour",
            VENUE_HOURS,
            "venues",
            VENUE_SHAPE_MIN_VENUES,
        ),
        False,
    ),
    ComputedRow(
        "mob.split_anchor.visitor_arrivals",
        "visitor_arrivals",
        "v1",
        visitor_arrivals,
        ("visitors_markets",),
        ("S37",),
        "arrivals",
        "number",
        False,
    ),
)
