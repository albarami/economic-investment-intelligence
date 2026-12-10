"""Exact prices, areas and computed medians; all inputs are invented."""

import pickle
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
from custodian.tests.test_additions_property_venues import (
    RECEIPT,
    _deal,
    _entry,
    _field_map,
    _frame,
    _property,
)
from custodian.tests.test_property_catalogue_types import _prepared_price
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.additions import build
from eii_custodian.publicdata.additions import property_venues as venues
from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.storage import write_parquet

PRICE = 2.135791357913
AREA = 3.579
PAST = {"price_per_square_meter": 2.1357913579135, "area_square_meters": 3.5791}


def test_exact_price_and_area_probe(tmp_path: Path) -> None:
    raw = [_deal(price_per_square_meter=PRICE, area_square_meters=AREA)]
    frame = _frame(tmp_path / "frame")
    names = venues.load_municipality_names(frame, {"syn_coast", "syn_inland"})
    districts = venues.read_csv(frame / "district_crosswalk.csv")
    prepared, _ = venues._prepare_property_rows(
        raw,
        names,
        districts,
        {"syn_north", "syn_inland"},
        {"Residential Unit": "residential_unit"},
    )
    kept = prepared[0]["price_per_square_meter"]
    assert type(kept) is Decimal
    assert kept.as_tuple() == Decimal(str(PRICE)).as_tuple()
    entry = _entry("prop_resi_units")
    parser = build.parsers()[entry.source_id]
    parsed = parser(entry, raw, RECEIPT, _field_map(), {"frame": frame})
    assert parsed.rows[0]["median_price"] == Decimal("2.14")


@pytest.mark.parametrize("field", tuple(PAST))
def test_one_place_past_refuses(tmp_path: Path, field: str) -> None:
    with pytest.raises(AdditionError, match=r"^measure_precision$"):
        _property(tmp_path / "frame", [_deal(**{field: PAST[field]})])


def test_fractional_deals_keep_digits() -> None:
    grouped, blocked = venues._deals([_prepared_price(PRICE)])
    assert blocked == 0
    price = next(iter(grouped.values()))[0]
    assert type(price) is Decimal
    assert price.as_tuple() == Decimal(str(PRICE)).as_tuple()


def test_whole_deals_keep_integer_pickles() -> None:
    integral = venues._deals([_prepared_price(13)])
    floating = venues._deals([_prepared_price(13.0)])
    assert integral == floating
    assert pickle.dumps(integral) == pickle.dumps(floating)
    assert all(
        type(value) is int for values in floating[0].values() for value in values
    )


@pytest.mark.parametrize("prices", [(13, 17), (2.135791357913, 2.135791357915)])
def test_different_exact_prices_block_deal(prices: tuple[object, object]) -> None:
    grouped, blocked = venues._deals([_prepared_price(price) for price in prices])
    assert blocked == 1
    assert all(values == [] for values in grouped.values())


@pytest.mark.parametrize(
    "prices,expected",
    [
        ((13, 17), "15.00"),
        ((2.135791357913, 2.135791357915), "2.14"),
    ],
)
def test_exact_inputs_keep_cent_median(tmp_path: Path, prices, expected: str) -> None:
    parsed = _property(
        tmp_path / "frame",
        [
            _deal(
                encrypted_transaction_number=f"SYN-DEAL-{index}",
                price_per_square_meter=price,
            )
            for index, price in enumerate(prices)
        ],
    )
    assert parsed.rows[0]["median_price"].as_tuple() == Decimal(expected).as_tuple()


def test_column_writer_keeps_cents(tmp_path: Path) -> None:
    parsed = _property(tmp_path / "frame", [_deal()])
    columns, _ = build._CATALOGUE["pub_property_resi"]
    assert dict(columns)["median_price"] == "DECIMAL(14,2)"
    path = tmp_path / "syn.parquet"
    write_parquet(
        path, columns, [tuple(row[name] for name, _ in columns) for row in parsed.rows]
    )
    with duckdb.connect() as connection:
        types = connection.execute(
            "DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]
        ).fetchall()
        assert (
            dict((row[0], row[1]) for row in types)["median_price"] == "DECIMAL(14,2)"
        )


@given(
    st.integers(min_value=1, max_value=999_999_999_999).filter(lambda n: n % 10 != 0)
)
def test_fractional_digit_preservation(digits: int) -> None:
    price = Decimal((0, tuple(map(int, str(digits))), -12))
    grouped, blocked = venues._deals([_prepared_price(price)])
    assert blocked == 0
    kept = next(iter(grouped.values()))[0]
    assert type(kept) is Decimal
    assert kept.as_tuple() == price.as_tuple()


@pytest.mark.parametrize("field", ["price_per_square_meter", "area_square_meters"])
@pytest.mark.parametrize("value", ["1.5", "1.5001", "1.5000000000001"])
def test_fractional_text_refuses_before_precision(
    tmp_path: Path, field: str, value: str
) -> None:
    with pytest.raises(AdditionError, match=r"^measure_unparsed$"):
        _property(tmp_path / "frame", [_deal(**{field: value})])


@pytest.mark.parametrize("value", ["1.5", "1.5000000000001"])
def test_prepared_fractional_text_refuses_before_precision(value: str) -> None:
    with pytest.raises(AdditionError, match=r"^measure_unparsed$"):
        venues._deals([_prepared_price(value)])
