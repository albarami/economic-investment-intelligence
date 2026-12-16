"""Official-geography rows through apportion to a named drawn shape.

Invented fixtures only. No displayed numeral is asserted.
"""

from decimal import Decimal

from test_apportion import lineage

from eii_core.calc.apportion import Row, apportion

OFFICIAL_ONE = "invented_G1"
OFFICIAL_TWO = "invented_G2"
DRAWN_SHAPE = "invented_drawn_shape"


def _row(geography: str, metric: str, table: str) -> Row:
    return Row(
        geography,
        "official",
        table,
        metric,
        Decimal(8),
        Decimal(4),
        Decimal(1),
        lineage(),
        lineage(),
    )


def test_public_statistic_stays_on_its_official_geography() -> None:
    rows = (_row(OFFICIAL_ONE, "share", "pub_invented_share"),)
    result = apportion(rows, DRAWN_SHAPE)
    assert result.status == "UNBLENDED"
    assert result.evidence_status == ""
    assert result.area_shape == ""
    assert result.apportioned_from == ()
    assert result.originals[0].geography == OFFICIAL_ONE
    assert result.originals[0].geography_kind == "official"


def test_count_apportioned_to_the_drawn_shape_is_inferred() -> None:
    rows = (
        _row(OFFICIAL_ONE, "building_permits", "pub_building_permits"),
        _row(OFFICIAL_TWO, "building_permits", "pub_building_permits"),
    )
    result = apportion(rows, DRAWN_SHAPE)
    assert result.status == "APPORTIONED"
    assert result.evidence_status == "inferred"
    assert result.geography_kind == "area_shape"
    assert result.area_shape == DRAWN_SHAPE
    assert result.apportioned_from == (OFFICIAL_ONE, OFFICIAL_TWO)
    assert result.method == "area"
    assert result.method_version == "C18-v1"
    assert result.caveat == "apportioned_estimate"
    assert tuple(item.row.geography for item in result.contributions) == (
        OFFICIAL_ONE,
        OFFICIAL_TWO,
    )


def test_blank_drawn_shape_is_refused() -> None:
    rows = (_row(OFFICIAL_ONE, "building_permits", "pub_building_permits"),)
    result = apportion(rows, " ")
    assert result.status == "REFUSED"
