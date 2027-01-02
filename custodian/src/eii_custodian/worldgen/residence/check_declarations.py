"""Written declarations of the ten residence checks of the fit.

Each sentence follows document 05 section 9, the residence contract of document 03 or
decision 0050, 0062, 0219 or 0243. No count, target or tolerance number is written here.
The shares of labour accommodation and of stale homes are drawn shares; their
declarations stand in `declared_shares.py`. Fit acceptance stays with S4-T12.
"""

from eii_custodian.worldgen.wages.check_declarations import PayCheckDeclaration

VERSION = "s4t03.homechecks.v1"
HOME_CHECK_IDS = (
    "F1",
    "F2",
    "F3",
    "F4",
    "F5",
    "F7",
    "F8",
    "F14",
    "F15",
    "UNKNOWN_HOUSING",
)
RESIDENTS = "every resident of the table of all residents, in whole people"
EXACT = "exact: the check passes only when every pair of counts is equal"


class HomeCheckDeclaration(PayCheckDeclaration):
    """One residence check: method, denominator and population, with no value."""


def _row(
    check_id: str,
    numerator: str,
    denominator: str,
    population: str,
    eligibility: str,
    comparison: str,
    *,
    method: str = "document05.section9",
    period: str = "2025-12",
    units: str = "people",
    estimator: str = "fixed_pack",
    tolerance_ref: str = "",
) -> HomeCheckDeclaration:
    return HomeCheckDeclaration(
        check_id=check_id,
        method=method,
        version=VERSION,
        numerator=numerator,
        denominator=denominator,
        population=population,
        period=period,
        units=units,
        estimator=estimator,
        eligibility=eligibility,
        comparison=comparison,
        tolerance_ref=tolerance_ref or f"document05.section9.{check_id}",
    )


def declare_home_checks() -> tuple[HomeCheckDeclaration, ...]:
    """Return the ten declarations in their closed order."""
    return (
        _row(
            "F1",
            "residents of the municipality",
            "none: whole people are compared, not a share",
            RESIDENTS,
            "every municipality of the published table; no resident is left out",
            f"{EXACT}; the target is the published number of residents of 2025",
        ),
        _row(
            "F2",
            "employed residents of the municipality, in every sector",
            "none: whole people are compared, not a share",
            RESIDENTS,
            "every municipality of the published table; employed residents only",
            f"{EXACT}; the target is the published number of employed residents of 2025",
        ),
        _row(
            "F3",
            "residents of the municipality in the housing class",
            "none: whole people are compared, not a share",
            RESIDENTS,
            (
                "every municipality and the three housing classes of the table of all "
                "residents, counted before any record gets the class unknown"
            ),
            (
                f"{EXACT}; the target is the published split of 2020, moved by the "
                "declared drift and put on the residents of 2025 in whole people; it "
                "comes from the table that sets the margins, so the check proves the "
                "arithmetic and is no independent check of the split"
            ),
        ),
        _row(
            "F4",
            "residents of the zone",
            "none: whole people are compared, not a share",
            RESIDENTS,
            "every zone of the frame",
            (
                f"{EXACT}; the target is the population of the zone scaled to the "
                "published residents of its municipality, in whole people"
            ),
        ),
        _row(
            "F5",
            "covered residents plus residents not measured in the municipality",
            "employed residents of the municipality",
            RESIDENTS,
            (
                "every municipality; the covered number is handed in by municipality "
                "and is never inferred for a zone; without it the check is a named gap"
            ),
            f"{EXACT}; the sum is compared with the recounted employed residents",
        ),
        _row(
            "F7",
            "employed residents of the zone in the occupation group",
            "all employed residents of the zone",
            "employed residents of the table of all residents, in every sector",
            (
                "zones with at least the least number of employed residents that "
                "document 05 sets; every occupation group, group zero included"
            ),
            (
                "the share in the zone against the share of the same group in the "
                "published census table of the zone for 2020, each difference within "
                "the tolerance named by tolerance_ref"
            ),
            units="shares",
        ),
        _row(
            "F8",
            "employed residents of the zone in the private sector",
            "all employed residents of the zone",
            "employed residents of the table of all residents, in every sector",
            (
                "the same zones as F7; every sector other than the private one is "
                "counted together"
            ),
            (
                "the private share in the zone against the private share in the "
                "published census table of the zone for 2020, each difference within "
                "the tolerance named by tolerance_ref"
            ),
            units="shares",
        ),
        _row(
            "F14",
            "accommodation sites with more employer groups than the declared limit",
            "every accommodation site with at least one person",
            "persons of the employment feed who live in labour accommodation",
            (
                "every site, counted again after the stale homes are set; the limit is "
                "read from res.employers_per_accommodation and is not written here"
            ),
            "exact: the check passes only when no site is over the limit",
            units="sites",
        ),
        _row(
            "F15",
            (
                "the monthly wage of each person in family housing, paired with the "
                "sale price of the home district"
            ),
            "the pairs of persons in family housing whose district has a price",
            "employed persons of the employment feed in family housing",
            (
                "one pair for each person; a district counts only when the source "
                "itself publishes its median price for the declared period; a district "
                "without one is left out and never filled in; a median that this "
                "project calculates is not a published one, so the check stays the "
                "named gap of decision 0243; the documents leave open whether this "
                "monthly wage is basic or net"
            ),
            (
                "the coefficient against res.wage_sorting, within the tolerance named "
                "by tolerance_ref; fewer than two different values on a side is no "
                "result"
            ),
            units="rank_correlation",
            estimator="spearman_average_ranks",
        ),
        _row(
            "UNKNOWN_HOUSING",
            (
                "rows with a resolved home, and apart from them rows with the housing "
                "class unknown"
            ),
            "all rows of the residence feed, the same for both shares",
            "persons of the employment feed, one row for each month with an open spell",
            (
                "every row of the feed; a row without a resolved home and a row with "
                "the class unknown both stay in the denominator"
            ),
            (
                "the resolved share is at least its threshold and the unknown share is "
                "below its own; both thresholds are read from the residence contract "
                "and are not written here"
            ),
            method="decision0050",
            period="every month of the residence feed",
            units="share",
            estimator="resolved_and_unknown",
            tolerance_ref="decision0050.items1-3",
        ),
    )
