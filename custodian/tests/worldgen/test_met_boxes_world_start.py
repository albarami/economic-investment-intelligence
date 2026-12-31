from __future__ import annotations

from fractions import Fraction

from custodian.tests.worldgen.test_open_pair_fixture import document, encode

from eii_custodian.worldgen.open_pair import read_open_pair


def test_open_pair_admits_median_gap_at_one_quarter_of_the_mean() -> None:
    value = document()
    a, b = value["areas"]
    a["monthly_pay"] = [
        dict(amount="400.00", people=300),
        dict(amount="500.00", people=300),
        dict(amount="1825.00", people=400),
    ]
    b["monthly_pay"] = [
        dict(amount="750.00", people=600),
        dict(amount="1375.00", people=400),
    ]

    pair = read_open_pair(encode(value))

    assert pair.mean == 1000
    assert pair.median_gap == 250
    assert pair.low_share_gap == Fraction(3, 10)


def test_open_pair_admits_low_share_gap_at_one_fifth() -> None:
    value = document()
    a, b = value["areas"]
    a["monthly_pay"] = [
        dict(amount="400.00", people=200),
        dict(amount="500.00", people=400),
        dict(amount="1800.00", people=400),
    ]
    b["monthly_pay"] = [
        dict(amount="900.00", people=600),
        dict(amount="1150.00", people=400),
    ]

    pair = read_open_pair(encode(value))

    assert pair.mean == 1000
    assert pair.median_gap == 400
    assert pair.low_share_gap == Fraction(1, 5)
