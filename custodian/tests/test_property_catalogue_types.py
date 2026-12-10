"""Publisher-declared property types; every record and identity is invented."""

from __future__ import annotations

import pickle
from pathlib import Path

import pytest
from custodian.tests.test_additions_property_venues import _deal, _property
from custodian.tests.test_property_sales_export import _export
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.property_venues import _deals
from eii_custodian.publicdata.fetch.checks import schema_failure
from eii_custodian.publicdata.fetch.registry import load_registry

# The complete column lists at base 6fc98ffd, including the unchanged numeric
# declarations that already admit the publisher's types. No count/period pins.
BASE_COLUMNS = {
    "prop_sales": (
        ("registration_date", "string"),
        ("encrypted_transaction_number", "string"),
        ("encrypted_parcel_number", "string"),
        ("sm_lbldy", "string"),
        ("municipality_name", "string"),
        ("sm_lmntq", "string"),
        ("district_name", "string"),
        ("nw_l_qr", "string"),
        ("property_type", "string"),
        ("lstkhdm", "string"),
        ("usage", "string"),
        ("area_square_meters", "integer"),
        ("share_area", "number"),
        ("price_per_square_foot", "number"),
        ("price_per_square_meter", "integer"),
        ("number_of_shares_2400", "number"),
        ("share_value", "number"),
        ("property_value", "integer"),
    ),
    "prop_resi_units/weekly-residential-units-sales-bulletin": (
        ("registration_date", "string"),
        ("encrypted_transaction_number", "string"),
        ("encrypted_parcel_number", "string"),
        ("sm_lbldy", "string"),
        ("municipality_name", "string"),
        ("sm_lmntq", "string"),
        ("district_name", "string"),
        ("nw_l_qr", "string"),
        ("property_type", "string"),
        ("area_square_meters", "integer"),
        ("price_per_square_meter", "integer"),
        ("property_value", "integer"),
    ),
}
CHANGED = {
    "prop_sales": {"price_per_square_meter"},
    "prop_resi_units/weekly-residential-units-sales-bulletin": {
        "area_square_meters",
        "price_per_square_meter",
    },
}


@pytest.mark.parametrize("key", tuple(BASE_COLUMNS))
def test_n1_only_three_catalogue_column_types_change(key: str) -> None:
    entry = next(entry for entry in load_registry() if entry.key == key)
    assert entry.columns == tuple(
        (name, "number" if name in CHANGED[key] else kind)
        for name, kind in BASE_COLUMNS[key]
    )


def test_n2_sales_float_passes_but_text_still_retypes() -> None:
    entry = next(entry for entry in load_registry() if entry.key == "prop_sales")
    url = "https://syn.example.invalid/export"
    assert schema_failure(entry, [_export(price_per_square_meter=1500.0)], url) is None
    failure = schema_failure(entry, [_export(price_per_square_meter="1500")], url)
    assert failure is not None
    assert failure.check == "schema_retyped"
    assert failure.expected == "price_per_square_meter:number"
    assert failure.observed == "string"


@pytest.mark.parametrize(
    "float_fields",
    [
        ("price_per_square_meter",),
        ("area_square_meters",),
        ("price_per_square_meter", "area_square_meters"),
    ],
)
def test_n3_integral_floats_keep_aggregate_bytes(
    tmp_path: Path, float_fields: tuple[str, ...]
) -> None:
    rows = [
        _deal(price_per_square_meter=1500),
        _deal(encrypted_parcel_number="SYN-PARCEL-B", price_per_square_meter=1500),
        _deal(encrypted_transaction_number="SYN-DEAL-B", price_per_square_meter=2500),
        _deal(encrypted_transaction_number="SYN-DEAL-C", price_per_square_meter=0),
    ]
    integral = _property(tmp_path / "ints", rows)
    floating = _property(
        tmp_path / "floats",
        [
            {
                name: float(value) if name in float_fields else value
                for name, value in row.items()
            }
            for row in rows
        ],
    )
    assert integral.rows == floating.rows
    assert pickle.dumps(integral) == pickle.dumps(floating)


@pytest.mark.parametrize("field", ["price_per_square_meter", "area_square_meters"])
@pytest.mark.parametrize(
    "value,reason",
    [
        (1.5, None),
        ("SYN-text", "measure_unparsed"),
        ("1500", "measure_unparsed"),
        ("", "measure_unparsed"),
        (None, "measure_unparsed"),
        (True, "measure_unparsed"),
        (float("nan"), "measure_unparsed"),
        (float("inf"), "measure_unparsed"),
        (float("-inf"), "measure_unparsed"),
    ],
)
def test_n4_residential_measure_refusals(
    tmp_path: Path, field: str, value: object, reason: str | None
) -> None:
    if reason is None:
        assert _property(tmp_path / "admitted", [_deal(**{field: value})]).rows
        past = 1.5001 if field == "area_square_meters" else 1.5000000000001
        with pytest.raises(AdditionError, match=r"^measure_precision$"):
            _property(tmp_path / "past", [_deal(**{field: past})])
        return
    with pytest.raises(AdditionError) as caught:
        _property(tmp_path / "refused", [_deal(**{field: value})])
    assert caught.value.name == reason


def _prepared_price(value: object) -> dict[str, object]:
    return {
        "_deal": "SYN-DEAL-A",
        "district_key": "syn_north",
        "municipality_code": "syn_coast",
        "period": "2025-08",
        "unit_type": "residential_unit",
        "price_per_square_meter": value,
    }


@pytest.mark.parametrize(
    "value,reason",
    [
        (1.5, None),
        ("SYN-text", "measure_unparsed"),
        ("1500", "measure_unparsed"),
        ("", "measure_unparsed"),
        (None, "measure_unparsed"),
        (True, "measure_unparsed"),
        (float("nan"), "measure_unparsed"),
        (float("inf"), "measure_unparsed"),
    ],
)
def test_n4_deals_measure_refusals(value: object, reason: str | None) -> None:
    if reason is None:
        assert _deals([_prepared_price(value)])[1] == 0
        with pytest.raises(AdditionError, match=r"^measure_precision$"):
            _deals([_prepared_price(1.5000000000001)])
        return
    with pytest.raises(AdditionError) as caught:
        _deals([_prepared_price(value)])
    assert caught.value.name == reason


@given(st.integers(min_value=1, max_value=10**12))
@example(1500)
def test_integral_price_representation_keeps_stored_integer(price: int) -> None:
    integral = _deals([_prepared_price(price)])
    floating = _deals([_prepared_price(float(price))])
    assert integral == floating
    assert pickle.dumps(integral) == pickle.dumps(floating)
    assert all(
        type(value) is int for prices in floating[0].values() for value in prices
    )
