"""Published asking rents side by side (MTH-128). Nothing is computed.

One source publishes, for each month, the median asking rent, the middle half
and the number of listings by area label and type of home. This module sets
the published figures of two or more area labels side by side, for one month
and one type of home, in the order asked.

An asked rent is never an achieved rent, a tenancy or a vacancy. The count is
a count of listings and never of homes. The groups overlap: all homes holds
every type, and the 2-bedroom group holds the furnished and the unfurnished
one. So no listing count is added to another, no mean and no median of medians
is made, no missing figure is filled from another group, month or file, and
there is no sum, no difference, no order by amount and no best area.

An area label is the publisher's own. Two spellings are two labels, and
nothing here says whether they are one place or two. Nobody has checked
whether one asked area lies inside another, so ``area_relation`` says
``not_reviewed``; the one reviewed case, the whole country, never stands
beside an area.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

HOME_TYPES = (
    "All homes",
    "Studio apartment",
    "1-bedroom apartment",
    "2-bedroom apartment",
    "2-bedroom apartment, furnished",
    "2-bedroom apartment, unfurnished",
    "3-bedroom apartment",
    "Apartment, 4+ bedrooms",
    "Villa",
)
RENT_BASIS = "median asking rent per month"
FACT_LABEL = "asking rents from listings"
COUNTRY = "country"
NOT_REVIEWED = "not_reviewed"
PUBLISHED = "published"
NO_PUBLISHED_FIGURE = "no_published_figure"
_FIGURES = (
    "rent_median_qar_month",
    "rent_low_qar_month",
    "rent_high_qar_month",
    "listing_count",
)
_SOURCE = ("source_key", "source_id")


class RentCompareError(ValueError):
    """The question is refused with one closed word. Nothing is returned."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class AreaFigures:
    """The published figures of one asked area label, or none of them.

    The three amounts are riyals a month, the median and the two ends of the
    middle half, each as it stands in its row. ``listing_count`` counts
    listings, never homes. Each figure keeps the source of its row.
    """

    area_label: str
    status: str
    rent_median_qar_month: Decimal | int | None
    rent_low_qar_month: Decimal | int | None
    rent_high_qar_month: Decimal | int | None
    listing_count: Decimal | int | None
    source_key: str | None
    source_id: str | None


@dataclass(frozen=True)
class RentComparison:
    """Published figures of one month and one type of home, side by side."""

    period: str
    home_type: str
    price_basis: str
    fact_label: str
    area_relation: str
    areas: tuple[AreaFigures, ...]


def compare_asking_rents(
    rows: Sequence[Mapping[str, object]],
    *,
    period: str,
    home_type: str,
    areas: Sequence[str],
) -> RentComparison:
    """Set the published figures of the asked area labels side by side.

    ``rows`` are rows of the table of asking rents, of any months. For each
    asked label, in the order asked, the result holds the row of the asked
    month and type of home as it stands, or ``no_published_figure``.

    Refused, in this order: ``areas_too_few``; ``area_repeated``;
    ``home_type_unknown``; ``country_unconfirmed`` when no row of the asked
    month, of any type of home, is marked ``country``; ``area_contains_other``
    when an asked label is marked ``country`` in any month of the rows, because
    a part is never compared with the whole; ``rows_repeated`` when two rows
    hold one area, month and type of home; ``row_invalid`` when an asked row has
    another label, no source, the source key of another month, or a figure that
    is no whole number above nought.
    """
    if isinstance(areas, str) or len(areas) < 2:
        raise RentCompareError("areas_too_few")
    if len(set(areas)) != len(areas):
        raise RentCompareError("area_repeated")
    if home_type not in HOME_TYPES:
        raise RentCompareError("home_type_unknown")
    marked = [row for row in rows if row["area_kind"] == COUNTRY]
    if not any(row["period"] == period for row in marked):
        raise RentCompareError("country_unconfirmed")
    if not {row["area_label"] for row in marked}.isdisjoint(areas):
        raise RentCompareError("area_contains_other")
    groups = [(row["area_label"], row["period"], row["home_type"]) for row in rows]
    if len(set(groups)) != len(groups):
        raise RentCompareError("rows_repeated")
    asked = {
        row["area_label"]: row
        for row in rows
        if row["period"] == period and row["home_type"] == home_type
    }
    return RentComparison(
        period=period,
        home_type=home_type,
        price_basis=RENT_BASIS,
        fact_label=FACT_LABEL,
        area_relation=NOT_REVIEWED,
        areas=tuple(_figures(area, asked.get(area)) for area in areas),
    )


def _figures(area: str, row: Mapping[str, object] | None) -> AreaFigures:
    """The figures of one asked label, each as it stands in its own row."""
    if row is None:
        return AreaFigures(
            area, NO_PUBLISHED_FIGURE, None, None, None, None, None, None
        )
    if row["fact_label"] != FACT_LABEL:
        raise RentCompareError("row_invalid")
    median, low, high, count = (_whole(row[name]) for name in _FIGURES)
    source_key, source_id = (_named(row.get(name)) for name in _SOURCE)
    if source_key.rpartition("/")[2] != row["period"]:
        raise RentCompareError("row_invalid")
    return AreaFigures(area, PUBLISHED, median, low, high, count, source_key, source_id)


def _whole(value: object) -> Decimal | int:
    """A published amount or count: a whole number above nought, unchanged."""
    if type(value) is int:
        if value > 0:
            return value
    elif (
        type(value) is Decimal
        and value.is_finite()
        and value > 0
        and value == value.to_integral_value()
    ):
        return value
    raise RentCompareError("row_invalid")


def _named(value: object) -> str:
    """The source of a figure: a text that holds more than blanks."""
    if type(value) is not str or value.strip() == "":
        raise RentCompareError("row_invalid")
    return value
