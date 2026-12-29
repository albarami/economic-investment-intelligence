"""An open invented distribution; no scenario or real amounts are read."""

from __future__ import annotations

import ast
import copy
import json
import re
from dataclasses import FrozenInstanceError
from fractions import Fraction
from pathlib import Path
from statistics import mean, median

import pytest
from custodian.tests.repository_root import repository_root
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.open_pair import read_open_pair
from eii_custodian.worldgen.sealed import SealedWorldError

ROOT = repository_root(Path(__file__))
PAIR = ROOT / "custodian/worldgen/open_pair.json"


def document():
    return json.loads(PAIR.read_bytes())


def encode(value):
    return json.dumps(value).encode()


def test_t9_fixture_independent_expansion():
    pair = read_open_pair(PAIR.read_bytes())
    expanded = [
        [
            Fraction(row["amount"])
            for row in area["monthly_pay"]
            for _ in range(row["people"])
        ]
        for area in document()["areas"]
    ]
    assert len(expanded[0]) == len(expanded[1]) >= 1000
    assert mean(expanded[0]) == mean(expanded[1]) == pair.mean
    for area, values in zip(pair.areas, expanded, strict=True):
        assert area.population == len(values)
        assert area.mean == mean(values)
        assert area.median == median(values)
        assert area.share_under_half == Fraction(
            sum(value < pair.mean / 2 for value in values), len(values)
        )
    assert (
        pair.median_gap
        == abs(median(expanded[0]) - median(expanded[1]))
        >= pair.mean / 4
    )
    assert (
        pair.low_share_gap
        == abs(pair.areas[0].share_under_half - pair.areas[1].share_under_half)
        >= Fraction(1, 5)
    )
    with pytest.raises(FrozenInstanceError):
        pair.mean = Fraction(0)
    with pytest.raises(FrozenInstanceError):
        pair.areas[0].population = 0
    with pytest.raises(FrozenInstanceError):
        pair.areas[0].monthly_pay[0].people = 0


@pytest.mark.parametrize(
    "fault",
    [
        "cent",
        "count",
        "median",
        "share",
        "sizes",
        "third",
        "extra",
        "area_extra",
        "pay_extra",
        "name",
        "provenance",
        "note",
        "small",
        "amount_type",
        "decimals",
        "negative",
        "zero",
        "people_bool",
        "people_zero",
        "people_float",
        "empty",
        "areas_type",
        "pay_type",
        "duplicate_amount",
    ],
)
def test_t10_refusals(fault):
    value = copy.deepcopy(document())
    a, b = value["areas"]
    if fault == "cent":
        a["monthly_pay"][1]["amount"] = "1750.01"
    elif fault == "count":
        a["monthly_pay"][0]["people"] += 1
    elif fault == "median":
        b["monthly_pay"] = [
            dict(amount="100.00", people=400),
            dict(amount="700.00", people=200),
            dict(amount="2050.00", people=400),
        ]
    elif fault == "share":
        b["monthly_pay"] = [
            dict(amount="750.00", people=600),
            dict(amount="1375.00", people=400),
        ]
    elif fault == "sizes":
        for row in b["monthly_pay"]:
            row["people"] *= 2
    elif fault == "third":
        value["areas"].append(copy.deepcopy(a))
    elif fault == "extra":
        value["cell"] = "SYN-private-key"
    elif fault == "area_extra":
        a["company"] = "SYN-private-key"
    elif fault == "pay_extra":
        a["monthly_pay"][0]["person"] = "SYN-private-key"
    elif fault == "name":
        a["area"] = "SYN-private-key"
    elif fault == "provenance":
        value["provenance"] = "public"
    elif fault == "note":
        value["note"] = "SYN-private-key"
    elif fault == "small":
        for area in value["areas"]:
            for row in area["monthly_pay"]:
                row["people"] //= 10
    elif fault == "amount_type":
        a["monthly_pay"][0]["amount"] = 500
    elif fault == "decimals":
        a["monthly_pay"][0]["amount"] = "500.0"
    elif fault == "negative":
        a["monthly_pay"][0]["amount"] = "-500.00"
    elif fault == "zero":
        a["monthly_pay"][0]["amount"] = "0.00"
    elif fault == "people_bool":
        a["monthly_pay"][0]["people"] = True
    elif fault == "people_zero":
        a["monthly_pay"][0]["people"] = 0
    elif fault == "people_float":
        a["monthly_pay"][0]["people"] = 600.0
    elif fault == "empty":
        a["monthly_pay"] = []
    elif fault == "areas_type":
        value["areas"] = {}
    elif fault == "pay_type":
        a["monthly_pay"] = {}
    elif fault == "duplicate_amount":
        a["monthly_pay"].append(a["monthly_pay"][0])
    with pytest.raises(SealedWorldError) as caught:
        read_open_pair(encode(value))
    assert str(caught.value) == "WORLD_INPUT"
    assert caught.value.args == ("WORLD_INPUT",)
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert "SYN-private-key" not in repr(caught.value)


@pytest.mark.parametrize("body", [b"", b"[]", b'{"a":1,"a":2}', b"\xff", b"NaN", None])
def test_t10_malformed(body):
    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$"):
        read_open_pair(body)


@settings(max_examples=15, deadline=None)
@given(multiplier=st.integers(min_value=1, max_value=50), order=st.booleans())
def test_t9_scale_and_order(multiplier, order):
    value = document()
    for area in value["areas"]:
        for row in area["monthly_pay"]:
            row["people"] *= multiplier
        if order:
            area["monthly_pay"].reverse()
    pair = read_open_pair(encode(value))
    assert pair.mean == Fraction(1000)
    assert pair.areas[0].population == 1000 * multiplier
    assert pair.median_gap == 1100
    assert pair.low_share_gap == Fraction(2, 5)


def test_t11_no_identifiers_or_scenario_dependency():
    body = PAIR.read_bytes()
    assert re.search(rb"(?<!\d)(?:\d{8}|\d{11})(?!\d)", body) is None
    forbidden = {
        "cell",
        "place",
        "company",
        "person",
        "nationality",
        "gender",
        "month",
        "source",
        "mean",
        "median",
        "share",
    }

    def walk(value):
        if isinstance(value, dict):
            assert not (set(value) & forbidden)
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(document())
    folder = ROOT / "custodian/src/eii_custodian/worldgen"
    for path in folder.glob("*.py"):
        if path.name == "open_pair.py":
            continue
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert "open_pair" not in (node.module or "")
                assert all("open_pair" not in item.name for item in node.names)
            elif isinstance(node, ast.Import):
                assert all("open_pair" not in item.name for item in node.names)
    tree = ast.parse((folder / "open_pair.py").read_text())
    assert all(
        "scenario" not in (node.module or "")
        and all("scenario" not in item.name for item in node.names)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    )


def test_t9_odd_population():
    value = document()
    for area in value["areas"]:
        area["monthly_pay"].append(dict(amount="1000.00", people=1))
    pair = read_open_pair(encode(value))
    assert pair.mean == 1000
    assert pair.areas[0].population == pair.areas[1].population == 1001
    assert pair.areas[0].median == 500 and pair.areas[1].median == 1600


@pytest.mark.parametrize("kind", ["text", "mutable"])
def test_t10_bytes_only(kind):
    body = PAIR.read_bytes()
    value = body.decode() if kind == "text" else bytearray(body)
    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$"):
        read_open_pair(value)
