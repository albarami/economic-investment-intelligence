"""Seeded bijection of the valid identifier domain; no attribute is an input."""

from __future__ import annotations

import math
from functools import cache
from typing import Any

from eii_custodian.conformance.constants import (
    BODY_LENGTH,
    CROCKFORD,
    DIGIT_RUN_MAXIMUM,
    LETTER_MINIMUM,
)
from eii_custodian.conformance.identifiers import classify
from eii_custodian.worldgen.employment.constants import PART_A_VERSION
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import seed_digest

ID_STREAMS = {
    "E": "establishment_ids",
    "L": "legal_ids",
    "P": "person_ids",
    "G": "standin_group_ids",
    # Salary files of the wage feed: a stream of its own, outside the December stock.
    "F": "wage_file_ids",
}


@cache
def _count(left: int, letters: int, run: int, first: str, varied: bool) -> int:
    if left == 0:
        return int(letters >= LETTER_MINIMUM and varied)
    total = 0
    for char in CROCKFORD:
        next_run = run + 1 if char.isdigit() else 0
        if next_run <= DIGIT_RUN_MAXIMUM:
            total += _count(
                left - 1,
                min(LETTER_MINIMUM, letters + int(char.isalpha())),
                next_run,
                first or char,
                varied or bool(first and char != first),
            )
    return total


def _unrank(rank: int, length: int) -> str:
    result = ""
    letters, run = 0, 0
    first = ""
    varied = False
    for left in reversed(range(length)):
        for char in CROCKFORD:
            next_run = run + 1 if char.isdigit() else 0
            if next_run > DIGIT_RUN_MAXIMUM:
                continue
            next_letters = min(LETTER_MINIMUM, letters + int(char.isalpha()))
            next_varied = varied or bool(first and char != first)
            count = _count(left, next_letters, next_run, first or char, next_varied)
            if rank >= count:
                rank -= count
            else:
                result += char
                letters, run, first, varied = (
                    next_letters,
                    next_run,
                    first or char,
                    next_varied,
                )
                break
        else:
            raise WorldRefusal("identifier_rank")
    return result


class IdentifierSequence:
    def __init__(self, seed: str, kind: str, state: dict[str, Any] | None = None):
        if kind not in ID_STREAMS:
            raise WorldRefusal("identifier_kind")
        self.kind = kind
        self.length = BODY_LENGTH[kind]
        self.domain = _count(self.length, 0, 0, "", False)
        self.seed_hash = seed_digest(seed, ID_STREAMS[kind]).hex()
        self.offset = (
            int.from_bytes(seed_digest(seed, ID_STREAMS[kind] + ":offset"), "big")
            % self.domain
        )
        self.multiplier = (
            int.from_bytes(seed_digest(seed, ID_STREAMS[kind] + ":multiplier"), "big")
            % self.domain
        )
        while math.gcd(self.multiplier, self.domain) != 1:
            self.multiplier = (self.multiplier + 1) % self.domain
        self.counter = 0
        if state is not None:
            if (
                set(state) != {"version", "seed_hash", "kind", "counter"}
                or state["version"] != PART_A_VERSION
                or state["kind"] != kind
                or state["seed_hash"] != self.seed_hash
            ):
                raise WorldRefusal("invalid_continuation")
            counter = state["counter"]
            if type(counter) is not int or not 0 <= counter <= self.domain:
                raise WorldRefusal("invalid_continuation")
            self.counter = counter

    def next(self) -> str:
        if self.counter >= self.domain:
            raise WorldRefusal("depleted_domain")
        rank = (self.multiplier * self.counter + self.offset) % self.domain
        value = "SYN-" + self.kind + "-" + _unrank(rank, self.length)
        if classify(self.kind, value) is not None:
            raise WorldRefusal("identifier_form")
        self.counter += 1
        return value

    def state(self) -> dict[str, Any]:
        return {
            "version": PART_A_VERSION,
            "seed_hash": self.seed_hash,
            "kind": self.kind,
            "counter": self.counter,
        }
