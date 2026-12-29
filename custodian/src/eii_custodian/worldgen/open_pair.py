"""SYN-45: exact figures for the open invented pair, with no scenario access.

The world build still has to choose two distinct frame cells outside the
excluded cells and outside every plant, and place A and B there. This reader
neither chooses cells nor imports, accepts or constructs a sealed scenario.
Amounts are monthly pay, in the same invented currency unit; population counts
people and shares are dimensionless. All arithmetic uses exact fractions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from eii_custodian.worldgen.employment.constants import (
    AMOUNT_INTEGER_DIGITS,
    MEDIAN_DIVISOR,
    OPEN_PAIR_AMOUNT_PLACES,
    OPEN_PAIR_MEDIAN_DIVISOR,
    OPEN_PAIR_MIN_PEOPLE,
    OPEN_PAIR_SHARE_DIVISOR,
)
from eii_custodian.worldgen.sealed import json_object, refuse

NOTE = "This pair is invented and open and is no part of a sealed scenario."


@dataclass(frozen=True)
class PayAmount:
    amount: Fraction
    people: int


@dataclass(frozen=True)
class OpenArea:
    area: str
    monthly_pay: tuple[PayAmount, ...]
    population: int
    mean: Fraction
    median: Fraction
    share_under_half: Fraction


@dataclass(frozen=True)
class OpenPair:
    areas: tuple[OpenArea, OpenArea]
    mean: Fraction
    median_gap: Fraction
    low_share_gap: Fraction


def _pay_row(row: dict[str, Any]) -> PayAmount:
    if type(row) is not dict or set(row) != {"amount", "people"}:
        refuse()
    amount, people = row["amount"], row["people"]
    if (
        type(amount) is not str
        or re.fullmatch(
            rf"(?:0|[1-9][0-9]{{0,{AMOUNT_INTEGER_DIGITS - 1}}})\.[0-9]{{{OPEN_PAIR_AMOUNT_PLACES}}}",
            amount,
        )
        is None
        or type(people) is not int
        or people <= 0
    ):
        refuse()
    pay = Fraction(amount)
    if pay <= 0:
        refuse()
    return PayAmount(pay, people)


def _median(rows: tuple[PayAmount, ...], population: int) -> Fraction:
    # Zero-based middle ranks: for odd sizes they identify the same person.
    lower = (population - 1) // MEDIAN_DIVISOR
    upper = population // MEDIAN_DIVISOR
    count = 0
    observations = []
    for row in rows:
        for rank in (lower, upper):
            if count <= rank < count + row.people:
                observations.append(row.amount)
        count += row.people
    return sum(observations, Fraction()) / MEDIAN_DIVISOR


def _area(document: dict[str, Any], name: str) -> OpenArea:
    if (
        type(document) is not dict
        or set(document) != {"area", "monthly_pay"}
        or document["area"] != name
        or type(document["monthly_pay"]) is not list
        or not document["monthly_pay"]
    ):
        refuse()
    rows = tuple(
        sorted(
            (_pay_row(row) for row in document["monthly_pay"]),
            key=lambda row: row.amount,
        )
    )
    if len({row.amount for row in rows}) != len(rows):
        refuse()
    population = sum(row.people for row in rows)
    if population < OPEN_PAIR_MIN_PEOPLE:
        refuse()
    mean = sum((row.amount * row.people for row in rows), Fraction()) / population
    low_count = sum(row.people for row in rows if row.amount < mean / MEDIAN_DIVISOR)
    return OpenArea(
        name,
        rows,
        population,
        mean,
        _median(rows, population),
        Fraction(low_count, population),
    )


def read_open_pair(body: bytes) -> OpenPair:
    """Refuse malformed or alike markets with WORLD_INPUT; reveal no input."""
    failed = False
    pair: OpenPair | None = None
    try:
        if type(body) is not bytes:
            refuse()
        document = json_object(body, "WORLD_INPUT")
        if (
            set(document) != {"provenance", "note", "areas"}
            or document["provenance"] != "synthetic"
            or document["note"] != NOTE
            or type(document["areas"]) is not list
            or len(document["areas"]) != MEDIAN_DIVISOR
        ):
            refuse()
        a = _area(document["areas"][0], "A")
        b = _area(document["areas"][1], "B")
        if a.population != b.population or a.mean != b.mean:
            refuse()
        median_gap = abs(a.median - b.median)
        share_gap = abs(a.share_under_half - b.share_under_half)
        if median_gap < a.mean / OPEN_PAIR_MEDIAN_DIVISOR or share_gap < Fraction(
            1, OPEN_PAIR_SHARE_DIVISOR
        ):
            refuse()
        pair = OpenPair((a, b), a.mean, median_gap, share_gap)
    except Exception:
        failed = True
    if failed or pair is None:
        refuse()
    return pair
