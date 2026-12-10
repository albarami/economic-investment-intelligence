"""The singles path shares the bulletin precision contract on invented rows."""

from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_property_survivors import _mappings, _parse, _resi, venue_deal

from eii_custodian.publicdata.additions import property_venues as venues
from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.property import bulletin

PRICE = 2.135791357913
AREA = 3.579


def test_exact_singles_deal(tmp_path: Path) -> None:
    row = venue_deal(price_per_square_meter=PRICE, area_square_meters=AREA)
    deal = bulletin._deal(row, "syn_north", "syn_coast", _mappings(tmp_path)[0])
    assert deal.area_m2.as_tuple() == Decimal(str(AREA)).as_tuple()
    assert deal.price.as_tuple() == Decimal(str(PRICE)).as_tuple()
    parsed = _parse([row], tmp_path / "frame", _mappings(tmp_path))
    assert parsed.deals == (deal,)


@pytest.mark.parametrize(
    "field,value",
    [
        ("area_square_meters", 3.5791),
        ("price_per_square_meter", 2.1357913579135),
    ],
)
def test_singles_one_place_past_refuses(
    tmp_path: Path, field: str, value: object
) -> None:
    with pytest.raises(AdditionError, match=r"^measure_precision$"):
        bulletin._deal(
            venue_deal(**{field: value}),
            "syn_north",
            "syn_coast",
            _mappings(tmp_path)[0],
        )


@pytest.mark.parametrize("field", ["property_value", "area_square_feet"])
def test_singles_integral_fields_still_refuse(tmp_path: Path, field: str) -> None:
    with pytest.raises(AdditionError, match=r"^measure_not_integral$"):
        bulletin._deal(
            venue_deal(**{field: 1.5}), "syn_north", "syn_coast", _mappings(tmp_path)[0]
        )


def test_sales_keeps_value_over_area(tmp_path: Path) -> None:
    row = _resi(property_value=195, area_square_meters=13, area_square_feet=None)
    deal = bulletin._deal(row, "syn_north", "syn_coast", _mappings(tmp_path)[1])
    assert deal.value == Decimal(195)
    assert deal.area_m2 == Decimal(13)
    assert deal.price == Decimal(15)


def test_scales_agree() -> None:
    assert (
        bulletin._MEASURE_SCALES
        == venues._PROPERTY_MEASURE_SCALES
        == {
            "price_per_square_meter": 12,
            "area_square_meters": 3,
        }
    )
