"""Invented hotel counts and export rows; no real classes or municipalities."""

from __future__ import annotations

import hashlib
import json
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from fractions import Fraction
from functools import cache

import pytest
from custodian.tests.visitor_fixtures import (
    HOTEL_SOURCE,
    chain_for,
    frame_for,
    hotel_row,
    hotel_rows,
    occupancy_chain,
    places_for,
    write_manifest,
)
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.mobility.models import S1_UNWRITTEN, MobilityRefusal
from eii_custodian.mobility.visitors import Projection, project_hotels, visitor_levels
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.series.parse import confirmed_rows
from eii_custodian.worldgen.calibration import hotel_figures

CLASSES = frozenset({"SYN-small", "SYN-large"})


@pytest.fixture
def entry():
    return hotel_entry()


@cache
def hotel_entry():
    return next(row for row in load_registry() if row.key == "hotel_segment")


def export_row(period, star_class, supply=100, demand=20):
    return {
        "segment": star_class,
        "date": period,
        "supply": supply,
        "demand": demand,
        # Deliberately unrelated to demand/supply. This figure is never an input.
        "occupancy_rate": 99.125,
        "average_daily_rate": 7.25,
        "revenue_per_available_room": 3.75,
        "sample_properties": 1,
        "sample_rooms": 2,
        "census_properties": 3,
        "census_rooms": 4,
    }


def export_rows():
    """Fifteen months: Jan 2031 to Mar 2032, with a different final month."""
    rows = []
    for index in range(15):
        year, month = divmod(index, 12)
        period = f"{2031 + year}-{month + 1:02d}"
        if index < 3:
            rows.append(export_row(period, "SYN-small", 2, 0))
            rows.append(export_row(period, "SYN-large", 1000, 900))
        elif index == 14:
            rows.append(export_row(period, "SYN-small", 2, 0))
            rows.append(export_row(period, "SYN-large", 200, 150))
        else:
            rows.append(export_row(period, "SYN-small", 2, 2))
            rows.append(export_row(period, "SYN-large"))
    return rows


def encoded(rows):
    body = json.dumps(rows, separators=(",", ":")).encode()
    return body, hashlib.sha256(body).hexdigest()


def occupancy(entry, rows=None, classes=CLASSES):
    body, digest = encoded(export_rows() if rows is None else rows)
    return hotel_figures.mean_hotel_occupancy(entry, body, digest, classes)


def projection(rows):
    body, digest = encoded(rows)
    chain = chain_for(hotel_rows(), HOTEL_SOURCE)
    return Projection(tuple(rows), replace(chain, payload=body, sha256=digest))


def test_municipal_shares_worked():
    rows = (
        hotel_row("SYN-alpha", "2030", "Hotels", 900),
        hotel_row("SYN-beta", "2030", "Hotel Apartments", 100),
        hotel_row("SYN-alpha", "2031", "Hotels", 1),
        hotel_row("SYN-alpha", "2031", "Hotel Apartments", 2),
        hotel_row("SYN-beta", "2031", "Hotels", 6),
        hotel_row("SYN-gamma", "2031", "Hotel Apartments", 3),
    )
    result = hotel_figures.municipal_hotel_shares(project_hotels(rows))
    assert result.year == "2031"
    assert result.shares == (
        ("SYN-alpha", Fraction(1, 4)),
        ("SYN-beta", Fraction(1, 2)),
        ("SYN-gamma", Fraction(1, 4)),
    )
    assert result.source_id == HOTEL_SOURCE
    assert result.sha256 == project_hotels(rows).chain.sha256
    with pytest.raises(FrozenInstanceError):
        result.year = "changed"


def test_shares_equal_existing_visitor_levels(tmp_path):
    hotels = project_hotels(hotel_rows())
    manifest = tmp_path / "invented.yaml"
    write_manifest(manifest, years=(2031,))
    levels = visitor_levels(
        hotels.chain,
        occupancy_chain("1/2"),
        manifest,
        frame_for(),
        places_for(),
        refused_keys=S1_UNWRITTEN
        - {"mob.rooms_per_hotel_facility", "mob.guests_per_occupied_room"},
        venue_keys=frozenset(),
    )
    assert hotel_figures.municipal_hotel_shares(hotels).shares == levels.supply_shares


def test_occupancy_worked(entry):
    # Eleven months: (2+20)/(2+100); final month: (0+150)/(2+200).
    # Totals are 392 occupied room-nights / 1324 available room-nights.
    result = occupancy(entry)
    assert result.value == Fraction(98, 331)
    assert type(result.value) is Fraction
    assert result.source_id == "hotel_segment"
    assert result.sha256 == encoded(export_rows())[1]
    with pytest.raises(FrozenInstanceError):
        result.value = Fraction(0)


def test_window_crosses_year_turn(entry):
    result = occupancy(entry)
    assert result.period_first == "2031-04"
    assert result.period_last == "2032-03"
    assert result.value == Fraction(98, 331)


def test_older_months_need_not_be_complete(entry):
    rows = export_rows()[5:]
    assert occupancy(entry, rows).value == Fraction(98, 331)


def test_order_independent(entry):
    original = occupancy(entry)
    reordered = occupancy(entry, list(reversed(export_rows())))
    assert reordered.value == original.value
    assert reordered.period_first == original.period_first
    assert reordered.period_last == original.period_last
    hotels = hotel_rows()
    assert (
        hotel_figures.municipal_hotel_shares(projection(tuple(reversed(hotels)))).shares
        == hotel_figures.municipal_hotel_shares(projection(hotels)).shares
    )


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"facility_type": "SYN-unknown"}, "unknown_enum"),
        ({"facility_count": -1}, "negative_count"),
        ({"facility_count": True}, "missing_calibration"),
        ({"period": "2031-01"}, "missing_calibration"),
        ({"publisher": ""}, "missing_calibration"),
    ],
)
def test_municipal_invalid_row(change, reason):
    rows = list(hotel_rows())
    rows[0] = {**rows[0], **change}
    with pytest.raises(MobilityRefusal, match=rf"^{reason}$"):
        hotel_figures.municipal_hotel_shares(projection(rows))


def test_municipal_empty():
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        hotel_figures.municipal_hotel_shares(projection(()))


def test_municipal_wrong_source():
    projected = projection(hotel_rows())
    projected = replace(projected, chain=replace(projected.chain, source_id="other"))
    with pytest.raises(MobilityRefusal, match=r"^wrong_source$"):
        hotel_figures.municipal_hotel_shares(projected)


def test_municipal_wrong_hash():
    projected = projection(hotel_rows())
    projected = replace(projected, chain=replace(projected.chain, sha256="cd" * 32))
    with pytest.raises(MobilityRefusal, match=r"^source_hash$"):
        hotel_figures.municipal_hotel_shares(projected)


def test_municipal_rows_differ_from_payload():
    projected = projection(hotel_rows())
    rows = ({**projected.rows[0], "facility_count": 777}, *projected.rows[1:])
    with pytest.raises(MobilityRefusal, match=r"^source_hash$"):
        hotel_figures.municipal_hotel_shares(replace(projected, rows=rows))


@pytest.mark.parametrize("period", ["2023", "2024"])
def test_municipal_zero_year(period):
    rows = tuple(
        {**row, "facility_count": 0} if row["period"] == period else row
        for row in hotel_rows()
    )
    with pytest.raises(MobilityRefusal, match=r"^zero_supply$"):
        hotel_figures.municipal_hotel_shares(projection(rows))


@pytest.mark.parametrize("field", ["key", "source_id"])
def test_occupancy_wrong_entry(entry, field):
    with pytest.raises(ValueError, match=r"^wrong_source$"):
        occupancy(replace(entry, **{field: "other"}))


def test_occupancy_wrong_hash(entry):
    body, _digest = encoded(export_rows())
    with pytest.raises(ValueError, match=r"^source_hash$"):
        hotel_figures.mean_hotel_occupancy(entry, body, "cd" * 32, CLASSES)


@pytest.mark.parametrize("body", [b"[", b"\xff"])
def test_occupancy_invalid_json(entry, body):
    with pytest.raises(ValueError, match=r"^source_json$"):
        hotel_figures.mean_hotel_occupancy(
            entry, body, hashlib.sha256(body).hexdigest(), CLASSES
        )


@pytest.mark.parametrize("rows", [[], {}, [None]])
def test_occupancy_invalid_rows(entry, rows):
    with pytest.raises(ValueError, match=r"^source_rows$"):
        occupancy(entry, rows)


@pytest.mark.parametrize("classes", [frozenset(), frozenset({""})])
def test_occupancy_invalid_classes(entry, classes):
    with pytest.raises(ValueError, match=r"^star_classes$"):
        occupancy(entry, classes=classes)


@pytest.mark.parametrize("index", [0, 6])
def test_missing_month(entry, index):
    rows = export_rows()[6:]
    del rows[index : index + 2]
    with pytest.raises(ValueError, match=r"^incomplete_months$"):
        occupancy(entry, rows)


def test_missing_class(entry):
    rows = export_rows()
    del rows[6]
    with pytest.raises(ValueError, match=r"^incomplete_classes$"):
        occupancy(entry, rows)


@pytest.mark.parametrize("index", [0, 6])
def test_repeated_class(entry, index):
    rows = export_rows()
    rows.append(dict(rows[index]))
    with pytest.raises(ValueError, match=r"^duplicate_class$"):
        occupancy(entry, rows)


@pytest.mark.parametrize("index", [0, 6])
def test_unknown_class(entry, index):
    rows = export_rows()
    rows[index]["segment"] = "SYN-total"
    with pytest.raises(ValueError, match=r"^unknown_class$"):
        occupancy(entry, rows)


@pytest.mark.parametrize(
    "period",
    [
        "2031-13",
        "2031-00",
        "2031-1",
        "2031-01\n",
        "0000-01",
        "\uff12\uff10\uff13\uff11-01",
    ],
)
def test_malformed_month(entry, period):
    rows = export_rows()
    rows[0]["date"] = period
    with pytest.raises(ValueError, match=r"^invalid_month$"):
        occupancy(entry, rows)


@pytest.mark.parametrize("field", ["supply", "demand"])
@pytest.mark.parametrize("index", [0, 6])
def test_negative_counts(entry, field, index):
    rows = export_rows()
    rows[index][field] = -1
    with pytest.raises(ValueError, match=r"^negative_count$"):
        occupancy(entry, rows)


def test_demand_above_supply(entry):
    rows = export_rows()
    rows[6]["demand"] = 3
    with pytest.raises(ValueError, match=r"^demand_above_supply$"):
        occupancy(entry, rows)


def test_demand_above_supply_outside_window_neither_counts_nor_refuses(entry):
    rows = export_rows()
    rows[0]["demand"] = rows[0]["supply"] + 1
    result = occupancy(entry, rows)
    assert result.value == Fraction(98, 331)
    assert result.period_first == "2031-04"
    assert result.period_last == "2032-03"


def test_zero_supply(entry):
    rows = export_rows()
    for row in rows[6:]:
        row.update(supply=0, demand=0)
    with pytest.raises(ValueError, match=r"^zero_supply$"):
        occupancy(entry, rows)


@pytest.mark.parametrize("field,value", [("supply", True), ("demand", "1")])
def test_confirmed_field_types(entry, field, value):
    rows = export_rows()
    rows[0][field] = value
    with pytest.raises(ValueError, match=r"^source_schema$"):
        occupancy(entry, rows)


def test_confirmed_missing_field(entry):
    rows = export_rows()
    del rows[0]["sample_rooms"]
    with pytest.raises(ValueError, match=r"^source_schema$"):
        occupancy(entry, rows)


def test_exact_decimal_decode(entry, monkeypatch):
    original = confirmed_rows
    seen = []

    def checked(source, rows):
        seen.extend(row["average_daily_rate"] for row in rows)
        return original(source, rows)

    monkeypatch.setattr(hotel_figures, "confirmed_rows", checked, raising=False)
    assert occupancy(entry).value == Fraction(98, 331)
    assert seen == [Decimal("7.25")] * 30
    assert all(type(value) is Decimal for value in seen)


@given(st.lists(st.integers(min_value=0, max_value=10000), min_size=3, max_size=3))
@example([0, 0, 0])
def test_share_partition(counts):
    rows = tuple(
        hotel_row(f"SYN-{index}", "2031", "Hotels", count + 1)
        for index, count in enumerate(counts)
    )
    result = hotel_figures.municipal_hotel_shares(projection(rows))
    assert sum((value for _code, value in result.shares), Fraction(0)) == 1
    assert all(Fraction(0) <= value <= 1 for _code, value in result.shares)


@given(
    st.lists(
        st.tuples(st.integers(1, 10000), st.integers(0, 10000)),
        min_size=24,
        max_size=24,
    )
)
def test_occupancy_bounds(counts):
    source = hotel_entry()
    rows = export_rows()[6:]
    for row, (supply, numerator) in zip(rows, counts, strict=True):
        row.update(supply=supply, demand=min(supply, numerator))
    result = occupancy(source, rows)
    assert Fraction(0) <= result.value <= 1


@pytest.mark.parametrize(
    "index,repeated",
    [
        (-1, b'"demand":149,"demand":150'),
        (-1, b'"demand":150,"demand":150'),
        (0, b'"demand":1,"demand":0'),
    ],
)
def test_occupancy_duplicate_json_field(entry, index, repeated):
    rows = export_rows()
    parts = [json.dumps(row, separators=(",", ":")).encode() for row in rows]
    field = f'"demand":{rows[index]["demand"]}'.encode()
    parts[index] = parts[index].replace(field, repeated, 1)
    body = b"[" + b",".join(parts) + b"]"
    with pytest.raises(ValueError, match=r"^source_json$") as caught:
        hotel_figures.mean_hotel_occupancy(
            entry, body, hashlib.sha256(body).hexdigest(), CLASSES
        )
    assert type(caught.value) is ValueError
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


def test_occupancy_deep_json_is_closed(entry):
    body = b"[" * 100000 + b'"SYN-deep-431"' + b"]" * 100000
    with pytest.raises((ValueError, RecursionError)) as caught:
        hotel_figures.mean_hotel_occupancy(
            entry, body, hashlib.sha256(body).hexdigest(), CLASSES
        )
    assert type(caught.value) is ValueError
    assert str(caught.value) == "source_json"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


@given(index=st.integers(0, 29), first=st.integers(0, 10000))
@example(index=0, first=0)
@example(index=29, first=150)
def test_occupancy_duplicate_json_generated(index, first):
    rows = export_rows()
    parts = [json.dumps(row, separators=(",", ":")).encode() for row in rows]
    field = f'"demand":{rows[index]["demand"]}'.encode()
    parts[index] = parts[index].replace(field, f'"demand":{first},'.encode() + field, 1)
    body = b"[" + b",".join(parts) + b"]"
    with pytest.raises(ValueError, match=r"^source_json$"):
        hotel_figures.mean_hotel_occupancy(
            hotel_entry(), body, hashlib.sha256(body).hexdigest(), CLASSES
        )


@pytest.mark.parametrize("constant", [b"NaN", b"Infinity", b"-Infinity"])
def test_occupancy_nonfinite_json_is_closed(entry, constant):
    body, _digest = encoded(export_rows())
    body = body.replace(b'"occupancy_rate":99.125', b'"occupancy_rate":' + constant, 1)
    with pytest.raises(ValueError, match=r"^source_json$") as caught:
        hotel_figures.mean_hotel_occupancy(
            entry, body, hashlib.sha256(body).hexdigest(), CLASSES
        )
    assert type(caught.value) is ValueError
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True


@pytest.mark.parametrize("reason", ["wrong_source", "source_hash", "star_classes"])
def test_occupancy_checks_precede_json(entry, reason):
    body = b"["
    digest = hashlib.sha256(body).hexdigest()
    classes = CLASSES
    if reason == "wrong_source":
        entry = replace(entry, key="SYN-other")
    elif reason == "source_hash":
        digest = "cd" * 32
    else:
        classes = frozenset()
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        hotel_figures.mean_hotel_occupancy(entry, body, digest, classes)
